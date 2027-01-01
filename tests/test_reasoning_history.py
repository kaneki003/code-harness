from types import SimpleNamespace

from openai.types.chat import ChatCompletionMessage

from tests.fake import FakeClient, FakeMessage
from tests.fake_stream import FakeStreamClient, chunk


def tool_response():
    return ChatCompletionMessage(
        role="assistant",
        content="<think>private plan</think>",
        reasoning_content="private plan",
        reasoning_details=[{"text": "private plan"}],
        thinking="private plan",
        tool_calls=[{
            "id": "call_1",
            "type": "function",
            "function": {"name": "glob", "arguments": '{"pattern":"*"}'},
        }],
    )


def test_only_tool_call_replayed_even_when_thinking_visible(harness, monkeypatch, capsys):
    main, _ = harness
    from code_harness import config

    monkeypatch.setenv("HARNESS_THINKING", "1")
    response = tool_response()
    config.client = FakeClient([response, FakeMessage("done")])
    history = [{"role": "user", "content": "list files"}]
    main.agent_loop(history)

    assert capsys.readouterr().out.count("private plan") == 1
    expected = {"role": "assistant", "tool_calls": response.model_dump(exclude_none=True)["tool_calls"]}
    assert config.client.requests[1]["messages"][2] == history[2] == expected


def test_streamed_thought_tags_split_across_chunks(harness, monkeypatch):
    main, _ = harness
    from code_harness import config

    monkeypatch.setenv("HARNESS_STREAM", "1")
    config.client = FakeStreamClient([[
        chunk("<thi"), chunk("nk>private\nplan</think>\n"), chunk("Use the <think> tag."),
    ]])
    history = [{"role": "user", "content": "q"}]
    main.agent_loop(history)
    assert history[-1] == {"role": "assistant", "content": "Use the <think> tag."}


def test_subagent_replays_and_returns_only_public_content(harness):
    from code_harness import config
    from code_harness.tools.subagent import spawn_subagent

    config.client = FakeClient([tool_response(), FakeMessage([
        {"type": "thinking", "thinking": "private plan"},
        {"type": "text", "text": "done"},
    ])])
    assert spawn_subagent("list files") == "done"
    assert "private plan" not in str(config.client.requests[1]["messages"])


def test_summary_keeps_only_answer_text(harness, monkeypatch):
    from code_harness.context_management import summary_history

    message = FakeMessage("<thinking>private plan</thinking>\nSummary")
    response = SimpleNamespace(choices=[SimpleNamespace(message=message)])
    monkeypatch.setattr(summary_history, "chat_completion", lambda *args, **kwargs: response)
    assert summary_history._summarize_chunk([]) == "Summary"
