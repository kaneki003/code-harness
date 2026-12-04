import openai
import pytest

from tests.fake_stream import FakeStreamClient, chunk

USAGE = None

def _error(cls, status=None):
    e = cls.__new__(cls)
    Exception.__init__(e, "boom")
    if status is not None:
        e.status_code = status
    return e

def _call(llm, client, pieces=None):
    from code_harness import config
    config.client = client
    return llm.stream_completion("t", on_text=(pieces.append if pieces is not None else None),
                                 model="m", messages=[{"role": "user", "content": "x"}], tools=[])

def test_streams_and_reports_pieces(harness):
    main, ws = harness
    from code_harness import llm
    pieces = []
    client = FakeStreamClient([[chunk("Hel"), chunk("lo")]])
    resp = _call(llm, client, pieces)
    assert pieces == ["Hel", "lo"]
    assert resp.choices[0].message.content == "Hello"
    assert client.requests[0]["stream"] is True
    assert client.requests[0]["stream_options"] == {"include_usage": True}

def test_retries_without_stream_options_when_rejected(harness):
    main, ws = harness
    from code_harness import llm
    client = FakeStreamClient([[chunk("ok")]], reject_stream_options=True)
    resp = _call(llm, client)
    assert resp.choices[0].message.content == "ok"
    assert "stream_options" in client.requests[0] and "stream_options" not in client.requests[1]

def test_falls_back_to_normal_request_when_streaming_is_unsupported(harness):
    main, ws = harness
    from code_harness import llm
    client = FakeStreamClient([], fail_with=_error(openai.APIStatusError, 501))
    resp = _call(llm, client)
    assert resp.choices[0].message.content == "fallback answer"
    assert client.requests[-1].get("stream") is None

def test_real_problems_are_not_hidden(harness):
    main, ws = harness
    from code_harness import llm
    for error in (_error(openai.APIStatusError, 401), _error(openai.APIStatusError, 429),
                  _error(openai.APIConnectionError)):
        client = FakeStreamClient([], fail_with=error)
        with pytest.raises(type(error)):
            _call(llm, client)
        assert len(client.requests) == 1             # no fallback request

def test_tokens_are_counted_from_the_stream(harness):
    main, ws = harness
    from types import SimpleNamespace as NS
    from code_harness import llm
    usage = NS(prompt_tokens=3, completion_tokens=4, total_tokens=7)
    before = llm.SESSION_TOKENS["total"]
    _call(llm, FakeStreamClient([[chunk("hi"), chunk(empty=True, usage=usage)]]))
    assert llm.SESSION_TOKENS["total"] == before + 7
