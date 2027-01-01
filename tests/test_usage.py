from types import SimpleNamespace as NS

from tests.fake import FakeClient, FakeMessage
from tests.fake_stream import FakeStreamClient, chunk, frag


def test_usage_toggle_and_help(harness, monkeypatch, capsys):
    main, _ = harness
    monkeypatch.delenv("HARNESS_USAGE", raising=False)
    monkeypatch.delenv("HARNESS_CONTEXT", raising=False)
    assert main.ui.usage_enabled()
    assert main.ui.context_enabled()
    main._handle_slash("/help", [])
    help_text = capsys.readouterr().out
    assert "/usage [on|off]" in help_text
    assert "/context [on|off]" in help_text
    monkeypatch.setenv("HARNESS_USAGE", "1")
    monkeypatch.setenv("HARNESS_CONTEXT", "1")
    main._handle_slash("/usage", [])
    assert not main.ui.usage_enabled()
    assert main.ui.context_enabled()
    main._handle_slash("/usage maybe", [])
    assert "Usage: /usage [on|off]" in capsys.readouterr().out
    assert not main.ui.usage_enabled()
    main._handle_slash("/usage on", [])
    assert main.ui.usage_enabled()
    main._handle_slash("/context", [])
    assert not main.ui.context_enabled()
    assert main.ui.usage_enabled()
    main._handle_slash("/context maybe", [])
    assert "Usage: /context [on|off]" in capsys.readouterr().out
    assert not main.ui.context_enabled()
    main._handle_slash("/context on", [])
    assert main.ui.context_enabled()


def test_usage_footer_across_prompts(harness, monkeypatch):
    main, _ = harness
    from code_harness import config, sandbox

    monkeypatch.setenv("HARNESS_USAGE", "1")
    monkeypatch.setenv("HARNESS_CONTEXT", "1")
    monkeypatch.setenv("HARNESS_STREAM", "1")
    monkeypatch.setenv("HARNESS_MEMORY", "0")
    monkeypatch.setattr(sandbox, "check_available", lambda: None)
    queries = iter(["first", "/usage off", "second", "/context off", "third", "/usage", "fourth", "/exit"])
    monkeypatch.setattr(main.ui, "make_prompt_session", lambda: NS(prompt=lambda _: next(queries)))
    output = []
    monkeypatch.setattr(main.ui, "info", output.append)
    usage = NS(total_tokens=43_235, completion_tokens_details=NS(reasoning_tokens=45))
    config.client = FakeStreamClient([
        [chunk(tool_calls=[frag(0, "c1", "glob", '{"pattern":"*"}')]),
         chunk(empty=True, usage=NS(total_tokens=500))],
        [chunk("one"), chunk(empty=True, usage=usage)],
        [chunk("two"), chunk(empty=True, usage=NS(total_tokens=10))],
        [chunk("three"), chunk(empty=True, usage=NS(total_tokens=20))],
        [chunk("four"), chunk(empty=True, usage=NS(total_tokens=30))],
    ])
    main.run_interactive()
    first, second, third, fourth = [line for line in output if line.startswith("took ")]
    assert first.endswith("context 43,190/256,000 (16.9%) · usage 43,735 · session 43,735")
    assert second.endswith("context 10/256,000 (0.0%)")
    assert "usage" not in second and "session" not in second
    assert " · " not in third
    assert fourth.endswith("usage 30 · session 43,795")
    assert "context" not in fourth


def test_context_unavailable_after_compaction_or_missing_usage(harness, monkeypatch, tmp_path):
    main, _ = harness
    from code_harness import config
    from code_harness.context_management import summary_history

    monkeypatch.setenv("HARNESS_USAGE", "1")
    monkeypatch.setenv("HARNESS_CONTEXT", "1")
    monkeypatch.setattr(summary_history, "TRANSCRIPT_DIR", tmp_path / "transcripts")
    monkeypatch.setattr(summary_history, "COMPACTION_THRESHOLD", 2)
    config.client = FakeClient([FakeMessage("answer")])
    assert main.agent_loop([{"role": "user", "content": "question"}]) is None
    assert main.ui.format_footer(1, 0, 2, None, 256_000) == (
        "took 1.0s · context unavailable · usage unavailable · session 2"
    )
