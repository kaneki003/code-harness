import json
import threading
from types import SimpleNamespace as NS

import pytest

from tests.fake import FakeClient, FakeMessage


def record(name):
    return {"name": name, "description": name, "type": "project", "content": f"Fact {name}"}


def response(data):
    return NS(choices=[NS(message=FakeMessage(json.dumps(data)))])


def test_maintenance_saves_before_consolidation_without_blocking_main_agent(harness, monkeypatch):
    main, _ = harness
    from code_harness import config
    from code_harness.concurrency.background_task import has_background_tasks
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory import memory_manager as manager, memory_registry as registry
    from code_harness.tools.memory import create_memory, list_memories

    main._handle_slash("/memory on", [])
    registry.add_memories([record(str(i)) for i in range(31)])
    config.client = FakeClient([FakeMessage("Answer")])
    extracting, consolidating = threading.Event(), threading.Event()
    finish_extraction, finish_consolidation = threading.Event(), threading.Event()
    prompts = {}
    workers = []

    def complete(purpose, **request):
        if purpose == "memory_selection":
            return response([0])
        workers.append(threading.current_thread())
        prompts[purpose] = request["messages"][0]["content"]
        if purpose == "memory_extraction":
            extracting.set()
            finish_extraction.wait(5)
            return response([{**record("automatic"), "scope": "persistent"},
                             {**record("automatic"), "scope": "persistent"},
                             {**record("temporary"), "scope": "current_task"}])
        consolidating.set()
        finish_consolidation.wait(5)
        return response([record("merged")])

    monkeypatch.setattr(manager, "chat_completion", complete)
    history = [{"role": "user", "content": "current question"}]
    try:
        main.agent_loop(history)
        assert extracting.wait(2)
        assert not consolidating.is_set() and not has_background_tasks()
        assert "Fact 0" in history[0]["content"]
        history[1]["content"] = "different question"
        finish_extraction.set()
        assert consolidating.wait(2)
        assert workers[0] is workers[1] and workers[0] is not threading.current_thread()
        assert (registry.MEMORY_DIR / "automatic.md").is_file()
        assert prompts["memory_consolidation"].count("Fact automatic") == 1
        assert "Fact temporary" not in prompts["memory_consolidation"]
        assert json.loads(create_memory(**record("manual")))["status"] == "created"
    finally:
        finish_extraction.set()
        finish_consolidation.set()
    wait_for_memory_jobs(timeout=5)
    assert "current question" in prompts["memory_extraction"]
    assert "different question" not in prompts["memory_extraction"]
    assert "Persistent memory is enabled" not in prompts["memory_extraction"]
    registry.build_registry()
    assert sorted(m["name"] for m in json.loads(list_memories())) == ["manual", "merged"]


@pytest.mark.parametrize("command", ["/memory off", "/memory clear"])
@pytest.mark.parametrize("existing, pause_at", [
    (0, "memory_extraction"), (31, "memory_extraction"), (31, "memory_consolidation"),
])
def test_stale_jobs_cannot_restore_memories(harness, monkeypatch, command, existing, pause_at):
    main, _ = harness
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory import memory_manager as manager, memory_registry as registry

    main._handle_slash("/memory on", [])
    registry.add_memories([record(str(i)) for i in range(existing)])
    monkeypatch.setattr(main.ui, "confirm", lambda *args: True)
    paused, release = threading.Event(), threading.Event()
    calls = []

    def complete(purpose, **request):
        calls.append(purpose)
        if purpose != pause_at:
            return response([])
        paused.set()
        release.wait(5)
        return response([{**record("stale"), "scope": "persistent"}])

    monkeypatch.setattr(manager, "chat_completion", complete)
    try:
        manager.schedule_memory_maintenance({"content": "hello"}, {"content": "hi"})
        assert paused.wait(2)
        main._handle_slash(command, [])
        main._handle_slash("/memory on", [])
        registry.add_memories([record("fresh")])
    finally:
        release.set()
    wait_for_memory_jobs(timeout=5)
    assert calls[-1] == pause_at
    registry.build_registry()
    names = {m["name"] for m in registry.memory_snapshot()}
    expected = {str(i) for i in range(existing)} if command == "/memory off" else set()
    assert names == expected | {"fresh"}


def test_threshold_crossing_and_queued_turn_order_at_shutdown(harness, monkeypatch):
    main, _ = harness
    from code_harness.concurrency.memory_worker import shutdown_memory_workers
    from code_harness.memory import memory_manager as manager, memory_registry as registry

    main._handle_slash("/memory on", [])
    registry.add_memories([record(str(i)) for i in range(30)])
    calls = []

    def complete(purpose, **request):
        calls.append(purpose)
        if purpose == "memory_extraction":
            if len(calls) > 1:
                return response([])
            return response([{**record("new"), "scope": "persistent"}])
        return response([record("merged")])

    monkeypatch.setattr(manager, "chat_completion", complete)
    manager.schedule_memory_maintenance({"content": "hello"}, {"content": "hi"})
    manager.schedule_memory_maintenance({"content": "next"}, {"content": "done"})
    shutdown_memory_workers()
    assert calls == ["memory_extraction", "memory_consolidation", "memory_extraction"]
    assert [m["name"] for m in registry.memory_snapshot()] == ["merged"]


def test_consolidation_preserves_records_outside_prompt_budget(harness, monkeypatch):
    main, _ = harness
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory import memory_manager as manager, memory_registry as registry

    main._handle_slash("/memory on", [])
    large = {**record("large"), "content": "a" * 51_000}
    registry.add_memories([large] + [record(str(i)) for i in range(30)])

    def complete(purpose, **request):
        if purpose == "memory_extraction":
            return response([])
        assert "name: large" not in request["messages"][0]["content"]
        return response([record("merged")])

    monkeypatch.setattr(manager, "chat_completion", complete)
    manager.schedule_memory_maintenance({"content": "hello"}, {"content": "hi"})
    wait_for_memory_jobs(timeout=5)
    assert {m["content"] for m in registry.memory_snapshot()} == {large["content"], "Fact merged"}


@pytest.mark.parametrize("failure", ["memory_extraction", "memory_consolidation"])
def test_invalid_results_preserve_existing_memories_and_worker_recovers(harness, monkeypatch, failure):
    main, _ = harness
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory import memory_manager as manager, memory_registry as registry

    main._handle_slash("/memory on", [])
    initial = [record(str(i)) for i in range(31)]
    registry.add_memories(initial)

    calls = []

    def fail(purpose, **request):
        calls.append(purpose)
        if purpose == failure == "memory_extraction":
            raise RuntimeError("offline")
        return response([])

    monkeypatch.setattr(manager, "chat_completion", fail)
    manager.schedule_memory_maintenance({}, {})
    wait_for_memory_jobs(timeout=5)
    assert registry.memory_snapshot() == initial
    assert calls[-1] == failure

    def recover(purpose, **request):
        if purpose == "memory_extraction":
            return response([{**record("saved"), "scope": "persistent"}])
        return response([record("merged"), record("saved")])

    monkeypatch.setattr(manager, "chat_completion", recover)
    manager.schedule_memory_maintenance({}, {})
    wait_for_memory_jobs(timeout=5)
    assert {m["name"] for m in registry.memory_snapshot()} == {"merged", "saved"}


def test_selection_uses_original_snapshot(harness, monkeypatch):
    main, _ = harness
    from code_harness.memory import memory_manager as manager, memory_registry as registry

    main._handle_slash("/memory on", [])
    registry.add_memories([record("original")])

    def select(*args, **kwargs):
        registry.replace_memories([record("replacement")])
        return response([0, -1, 99])

    monkeypatch.setattr(manager, "chat_completion", select)
    prompt = main.build_system([{"role": "user", "content": "what do you remember?"}])
    assert "Fact original" in prompt and "Fact replacement" not in prompt


def test_maintenance_usage_is_session_only(harness, monkeypatch, tmp_path):
    from code_harness import llm, tracing

    trace = tmp_path / "trace.jsonl"
    monkeypatch.setattr(tracing, "TRACE_FILE", str(trace))
    tracing.begin_run()
    for purpose in ("memory_selection", "main_agent", "memory_extraction", "memory_consolidation"):
        llm.account(purpose, "m", 0, NS(total_tokens=10))
    tracing.end_run("completed", 1, 1.0)
    assert llm.token_totals() == (20, 40)
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    assert len([e for e in events if e["event"] == "model_call"]) == 4
    assert events[-1]["total_tokens"] == 20
