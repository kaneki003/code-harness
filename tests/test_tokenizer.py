import json

import tiktoken


def test_one_encoding_across_models(harness, monkeypatch):
    from code_harness.context_management.tokenizer import count_tokens

    text = "print('नमस्ते 🌏')\n<|endoftext|>"
    expected = len(tiktoken.get_encoding("o200k_base").encode_ordinary(text))
    for model in ("gpt-4", "gpt-4o", "other/provider"):
        monkeypatch.setenv("HARNESS_MODEL", model)
        assert count_tokens(text) == expected


def test_tool_preview_includes_marker_and_path_in_budget(harness, tmp_path, monkeypatch):
    from code_harness.context_management import pre_processing
    from code_harness.context_management.tokenizer import count_tokens

    monkeypatch.setattr(pre_processing, "TOOL_RESULTS_DIR", tmp_path)
    short = " hello" * 4000
    assert count_tokens(short) == 4000
    assert pre_processing.limit_tool_output(short, "tool") == short
    assert not list(tmp_path.glob("*.txt"))

    full = "start" + "🌏 नमस्ते <|endoftext|>" * 1000 + "end"
    preview = pre_processing.limit_tool_output(full, "tool")
    saved, = tmp_path.glob("*.txt")
    assert preview.startswith("start") and preview.endswith(f"end\n[Full output saved at: {saved}]")
    assert count_tokens(preview) <= 4000 and "�" not in preview
    assert pre_processing.limit_tool_output(preview, "tool") == preview
    assert saved.read_text() == full


def test_summary_chunks_keep_unicode_and_fit_after_json_escaping(harness):
    from code_harness.context_management import summary_history as history

    text = '🌏 नमस्ते "a"\\b\n' * 100
    message = {"role": "user", "content": text}
    chunks = history._message_chunks([message], max_tokens=100)
    assert len(chunks) > 1
    assert all(history._message_size(chunk) <= 100 for chunk in chunks)
    assert "".join(chunk[0]["content"].split("\n", 1)[1] for chunk in chunks) == text


def test_summary_and_retention_use_local_tokens(harness, tmp_path, monkeypatch):
    from code_harness.context_management import summary_history as history
    from code_harness.context_management.tokenizer import count_tokens

    monkeypatch.setattr(history, "TRANSCRIPT_DIR", tmp_path)
    assert history.COMPACTION_BUDGET == 76_800
    assert history.SUMMARY_CHUNK_TOKENS == 128_000
    summary = history._bound_summary("start" + " hello" * 5000 + "end")
    assert summary.startswith("start") and summary.endswith("end")
    assert count_tokens(summary) <= 4000

    messages = [{"role": "user", "content": "first"},
                {"role": "assistant", "content": " hello" * 500},
                {"role": "user", "content": "last"}]
    assert history.compact_history(messages, budget=600) == messages


def test_compacted_tool_arguments_remain_valid_json(harness):
    from code_harness.context_management import summary_history as history

    args = {"path": "demo.py", "content": "print('🌏')\n" * 1000}
    call = {"id": "c1", "type": "function",
            "function": {"name": "write", "arguments": json.dumps(args)}}
    request = {"role": "assistant", "tool_calls": [call]}
    result = {"role": "tool", "tool_call_id": "c1", "content": "ok"}
    trimmed, output = history._compact_tool_pair(request, "c1", result, 1000)
    saved = json.loads(trimmed["function"]["arguments"])
    assert saved["path"] == "demo.py" and "�" not in saved["content"]
    assert trimmed["id"] == output["tool_call_id"]
    assert history._message_size({**request, "tool_calls": [trimmed]}) + history._message_size(output) <= 1000
