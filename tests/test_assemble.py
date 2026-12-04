from types import SimpleNamespace as NS

from code_harness.streaming import assemble


def chunk(content=None, tool_calls=None, reasoning=None, usage=None, empty=False):
    delta = NS(content=content, tool_calls=tool_calls, reasoning_content=reasoning)
    return NS(choices=[] if empty else [NS(delta=delta)], usage=usage)


def frag(index, id=None, name=None, arguments=None):
    return NS(index=index, id=id, function=NS(name=name, arguments=arguments))


def test_text_is_joined_and_reported_piece_by_piece():
    seen = []
    resp = assemble([chunk("Hel"), chunk("lo"), chunk(" world")], on_text=seen.append)
    msg = resp.choices[0].message
    assert msg.content == "Hello world" and msg.tool_calls is None
    assert seen == ["Hel", "lo", " world"]
    assert msg.model_dump() == {"role": "assistant", "content": "Hello world"}


def test_tool_call_fragments_are_glued_in_order():
    chunks = [
        chunk(tool_calls=[frag(0, id="call_a", name="write", arguments='{"path": "a.t')]),
        chunk(tool_calls=[frag(0, arguments='xt", "content": "hi"}')]),
        chunk(tool_calls=[frag(1, id="call_b", name="glob", arguments='{"pattern": "*"}')]),
    ]
    msg = assemble(chunks).choices[0].message
    assert [c.id for c in msg.tool_calls] == ["call_a", "call_b"]
    assert msg.tool_calls[0].function.name == "write"
    assert msg.tool_calls[0].function.arguments == '{"path": "a.txt", "content": "hi"}'
    dumped = msg.model_dump()
    assert dumped["tool_calls"][1]["function"]["name"] == "glob"
    assert "content" not in dumped                    # no text, only tool calls


def test_name_repeated_in_every_fragment_is_not_doubled():
    chunks = [chunk(tool_calls=[frag(0, id="x", name="read", arguments="{")]),
              chunk(tool_calls=[frag(0, name="read", arguments="}")])]
    assert assemble(chunks).choices[0].message.tool_calls[0].function.name == "read"


def test_missing_id_and_empty_arguments_get_defaults():
    msg = assemble([chunk(tool_calls=[frag(0, name="check")])]).choices[0].message
    assert msg.tool_calls[0].id == "call_0"
    assert msg.tool_calls[0].function.arguments == "{}"


def test_usage_only_chunk_with_no_choices():
    usage = NS(prompt_tokens=3, completion_tokens=4, total_tokens=7)
    resp = assemble([chunk("hi"), chunk(empty=True, usage=usage)])
    assert resp.usage.total_tokens == 7


def test_reasoning_is_reported_and_kept_separate():
    seen = []
    resp = assemble([chunk(reasoning="think "), chunk(reasoning="more"), chunk("answer")], on_reasoning=seen.append)
    msg = resp.choices[0].message
    assert seen == ["think ", "more"]
    assert msg.reasoning_content == "think more" and msg.content == "answer"
    assert "reasoning_content" not in msg.model_dump()


def test_empty_stream_still_gives_a_valid_message():
    msg = assemble([]).choices[0].message
    assert msg.model_dump() == {"role": "assistant", "content": ""}