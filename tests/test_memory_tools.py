import json

import pytest

from tests.fake import FakeClient, FakeMessage, tool_call
from tests.fake_stream import FakeStreamClient, chunk, frag


PREFERENCE = {
    "name": "Python --- formatting",
    "description": "Preferred formatter",
    "type": "user",
    "content": "Use Black on Python files.",
}


@pytest.mark.parametrize("streaming", [False, True])
def test_memory_tools_reach_main_agent_and_persist(harness, monkeypatch, streaming):
    main, _ = harness
    from code_harness import config
    from code_harness.concurrency.memory_worker import wait_for_memory_jobs
    from code_harness.memory.memory_registry import build_registry, MEMORY_DIR
    from code_harness.tools.memory import list_memories
    from code_harness.tools.subagent import SUB_TOOL_NAMES

    main._handle_slash("/memory on", [])
    monkeypatch.setenv("HARNESS_STREAM", "1" if streaming else "0")
    if streaming:
        config.client = FakeStreamClient([
            [chunk(tool_calls=[frag(0, "save", "create_memory", json.dumps(PREFERENCE))])],
            [chunk(tool_calls=[frag(0, "list", "list_memories", "{}")])],
            [chunk("Saved.")],
        ])
    else:
        config.client = FakeClient([
            FakeMessage(tool_calls=[tool_call("create_memory", PREFERENCE, "save")]),
            FakeMessage(tool_calls=[tool_call("list_memories", {}, "list")]),
            FakeMessage("Saved."),
        ])
    history = [{"role": "user", "content": "Remember my formatter and show all memories."}]
    main.agent_loop(history)
    wait_for_memory_jobs(timeout=3)
    tools = {t["function"]["name"]: t["function"] for t in config.client.requests[0]["tools"]}
    assert set(tools["create_memory"]["parameters"]["required"]) == set(PREFERENCE)
    assert tools["list_memories"]["parameters"]["properties"] == {}
    assert not {"create_memory", "list_memories"} & SUB_TOOL_NAMES
    results = [json.loads(m["content"]) for m in history if m["role"] == "tool"]
    assert results == [{"status": "created", "name": PREFERENCE["name"]}, [PREFERENCE]]
    assert len(list(MEMORY_DIR.glob("*.md"))) == 1
    build_registry()
    assert json.loads(list_memories())[0]["content"].strip() == PREFERENCE["content"]


def test_disabled_tools_refuse_direct_calls_and_preserve_saved_files(harness):
    main, _ = harness
    from code_harness.tools.memory import create_memory, list_memories

    main._handle_slash("/memory on", [])
    assert json.loads(list_memories()) == []
    assert json.loads(create_memory(**PREFERENCE))["status"] == "created"
    assert json.loads(create_memory(**PREFERENCE))["status"] == "already_saved"
    for invalid in ({"name": " "}, {"description": None}, {"content": ""}, {"type": "unknown"}):
        assert create_memory(**{**PREFERENCE, **invalid}).startswith("Error:")
    main._handle_slash("/memory off", [])
    assert "/memory on" in list_memories()
    assert "/memory on" in create_memory(**PREFERENCE)
    main._handle_slash("/memory on", [])
    assert json.loads(list_memories()) == [PREFERENCE]


def test_list_memories_full_output_available_for_read(harness):
    main, _ = harness
    from code_harness.concurrency.dispatch import dispatch_tool_call
    from code_harness.context_management.pre_processing import TOOL_RESULTS_DIR
    from code_harness.tools.memory import create_memory
    from code_harness.tools.read import run_read

    main._handle_slash("/memory on", [])
    record = {**PREFERENCE, "content": "fact " * 5000 + "end"}
    create_memory(**record)
    preview = dispatch_tool_call(tool_call("list_memories", {}))
    saved, = TOOL_RESULTS_DIR.glob("*.txt")
    assert str(saved) in preview
    assert json.loads(run_read(str(saved))) == [record]
