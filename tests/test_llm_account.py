from tests.fake import FakeClient, FakeMessage


def test_tokens_are_counted_per_call(harness):
    main, ws = harness
    from code_harness import config, llm
    config.client = FakeClient([FakeMessage(content="a")])
    before = llm.SESSION_TOKENS["total"]
    llm.chat_completion("t", model="m", messages=[{"role": "user", "content": "x"}], tools=[])
    assert llm.SESSION_TOKENS["total"] == before + 2          # the fake reports 2 tokens


def test_account_never_raises_on_garbage(harness):
    main, ws = harness
    import time
    from code_harness import llm
    llm.account("t", "m", time.perf_counter(), object())
    llm.account("t", "m", time.perf_counter(), None, error="boom")