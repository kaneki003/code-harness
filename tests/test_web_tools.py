import json
from unittest.mock import Mock

import httpx
import pytest
from ddgs.exceptions import DDGSException

from tests.fake import FakeClient, FakeMessage, tool_call


@pytest.fixture
def search(harness, monkeypatch):
    from code_harness.tools import web_search

    ddgs = Mock()
    monkeypatch.setattr(web_search, "DDGS", ddgs)
    return ddgs.return_value.text


@pytest.fixture
def web(harness, monkeypatch):
    from code_harness.tools import web_fetch

    def resolve(host, *args, **kwargs):
        address = "127.0.0.1" if host == b"local.test" else "1.1.1.1"
        return [(None, None, None, "", (address, 443))]

    monkeypatch.setattr(web_fetch.socket, "getaddrinfo", resolve)
    send = Mock()
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", send)
    return send


@pytest.mark.parametrize("agent", ["main", "subagent", "stream"])
def test_web_tools_reach_model_and_return_results(harness, search, web, monkeypatch, agent):
    main, _ = harness
    from code_harness import config
    from code_harness.tools.subagent import spawn_subagent
    from tests.fake_stream import FakeStreamClient, chunk, frag

    monkeypatch.delenv("HARNESS_ALLOW_NETWORK", raising=False)
    search.return_value = [
        {"title": "Z", "href": "https://z.test/", "body": "第一"},
        {"title": "A", "href": "https://a.test/", "body": "Second"},
    ]
    web.return_value = httpx.Response(200, html="""
        <html><body><nav>Menu</nav><main><article><h1>Documentation</h1>
        <p>The first section describes how to install the command line interface.</p>
        <p>The last section explains how to run it in your own workspace.</p>
        </article></main><script>hidden()</script></body></html>
    """)
    calls = [tool_call("web_search", {"query": "docs"}, "s"),
             tool_call("web_fetch", {"url": "https://other.test/"}, "f")]
    if agent == "stream":
        monkeypatch.setenv("HARNESS_STREAM", "1")
        fragments = [frag(i, c.id, c.function.name, c.function.arguments)
                     for i, c in enumerate(calls)]
        config.client = FakeStreamClient([[chunk(tool_calls=fragments)], [chunk("done")]])
    else:
        config.client = FakeClient([FakeMessage(tool_calls=calls), FakeMessage("done")])
    if agent == "subagent":
        assert spawn_subagent("look up docs") == "done"
    else:
        main.agent_loop([{"role": "user", "content": "look up docs"}])

    first, second = config.client.requests
    schemas = {t["function"]["name"]: t["function"]["parameters"] for t in first["tools"]}
    assert schemas["web_search"]["required"] == ["query"]
    assert schemas["web_fetch"]["required"] == ["url"]
    assert schemas["web_search"]["properties"]["max_results"] == {
        "type": "integer", "minimum": 1, "maximum": 10, "default": 5,
    }
    for name in ("web_search", "web_fetch"):
        assert schemas[name]["additionalProperties"] is False
        assert ("run_in_background" in schemas[name]["properties"]) == (agent != "subagent")
    results = {m["tool_call_id"]: m["content"] for m in second["messages"] if m["role"] == "tool"}
    search.assert_called_once_with("docs", max_results=5)
    assert json.loads(results["s"]) == [
        {"rank": 1, "title": "Z", "url": "https://z.test/", "snippet": "第一"},
        {"rank": 2, "title": "A", "url": "https://a.test/", "snippet": "Second"},
    ]
    web.assert_called_once()
    assert "first section" in results["f"] and "last section" in results["f"]
    assert "<p>" not in results["f"] and "hidden()" not in results["f"]


def test_search_limits_and_snippet_split(search):
    from code_harness.tools.web_search import run_web_search
    from code_harness.context_management.tokenizer import count_tokens

    hit = {"title": "Test", "href": "https://example.org", "body": " head" * 300 + " tail" * 300}
    search.return_value = [hit] * 11
    for limit in (1, 10):
        results = json.loads(run_web_search("test", limit))
        search.assert_called_with("test", max_results=limit)
        assert [r["rank"] for r in results] == list(range(1, limit + 1))
        snippet = results[0]["snippet"]
        assert count_tokens(snippet) <= 256
        assert snippet.count("head") == 191 and snippet.count("tail") == 63

    hit["body"] = "🌏 नमस्ते" * 200
    assert "�" not in json.loads(run_web_search("test", 1))[0]["snippet"]


def test_search_keeps_json_valid_with_oversized_results(search):
    from code_harness.tools.web_search import run_web_search
    from code_harness.context_management.pre_processing import limit_tool_output

    hit = {"title": "Test", "href": "https://example.org/" + "a1" * 500, "body": "ok"}
    search.return_value = [hit] * 10
    results = json.loads(limit_tool_output(run_web_search("test", 10), "s"))
    assert 0 < len(results) < 10 and all(r["url"] == hit["href"] for r in results)


def test_search_errors_and_no_hits(search):
    from code_harness.tools.web_search import run_web_search

    for limit in (0, 11, True, 1.5, "5", None):
        assert run_web_search("docs", limit).startswith("Error:")
    assert run_web_search("  ").startswith("Error:")
    search.assert_not_called()
    search.side_effect = DDGSException("No results found.")
    assert json.loads(run_web_search("docs")) == []
    search.side_effect = DDGSException("rate limited")
    assert "Error: rate limited" == run_web_search("docs")


def test_fetch_redirects_and_private_destinations(web):
    from code_harness.tools.web_fetch import run_web_fetch

    for url in ("file:///tmp/x", "http://user:pass@site.test/", "https://local.test/"):
        assert run_web_fetch(url).startswith("Error:")
    web.assert_not_called()
    web.side_effect = [
        httpx.Response(302, headers={"location": "/next"}),
        httpx.Response(301, headers={"location": "https://local.test/"}),
    ]
    assert "public" in run_web_fetch("https://site.test/")
    assert web.call_count == 2
    last = web.call_args.args[0]
    assert str(last.url) == "https://1.1.1.1/next"
    assert last.headers["host"] == last.extensions["sni_hostname"] == "site.test"


def test_fetch_errors(web, monkeypatch):
    from code_harness.tools import web_fetch

    monkeypatch.setattr(web_fetch, "MAX_PAGE_BYTES", 50)
    web.side_effect = [
        httpx.ReadTimeout("timed out"),
        httpx.Response(404),
        httpx.Response(200, content=b"image", headers={"content-type": "image/png"}),
        httpx.Response(200, html="<html><body></body></html>"),
        httpx.Response(200, text="x" * 51),
    ]
    for reason in ("timed out", "404", "content type", "No readable content", "download limit"):
        error = web_fetch.run_web_fetch("https://site.test")
        assert error.startswith("Error:") and reason in error


@pytest.mark.parametrize("html", [True, False])
def test_fetch_full_output_is_readable(web, html):
    from code_harness.concurrency.dispatch import dispatch_tool_call
    from code_harness.context_management.pre_processing import TOOL_RESULTS_DIR
    from code_harness.tools.read import run_read

    text = "first" + " word" * 3000 + "\nmiddle\n" + "word " * 3000 + "last"
    if html:
        paragraphs = "".join(f"<p>{line}</p>" for line in text.splitlines())
        web.return_value = httpx.Response(200, html=f"<html><body><article>{paragraphs}</article></body></html>")
    else:
        web.return_value = httpx.Response(200, text=text)
    preview = dispatch_tool_call(tool_call("web_fetch", {"url": "https://site.test"}))
    saved, = TOOL_RESULTS_DIR.glob("*.txt")
    assert str(saved) in preview and "middle" not in preview
    assert saved.read_text() == text
    assert run_read(str(saved), start_line=2, limit=1).startswith("middle")


def test_background_web_calls(search, web):
    from code_harness.concurrency.background_task import wait_for_background_tasks
    from code_harness.concurrency.dispatch import dispatch_tool_call

    search.return_value = [{"title": "Docs", "href": "https://docs.test/", "body": "Result"}]
    web.return_value = httpx.Response(200, text="Page contents")
    for name, args in [("web_search", {"query": "docs"}), ("web_fetch", {"url": "https://site.test"})]:
        call = tool_call(name, {**args, "run_in_background": True}, name)
        assert "Background task" in dispatch_tool_call(call)
    output = wait_for_background_tasks()
    assert '"snippet": "Result"' in output and "Page contents" in output
