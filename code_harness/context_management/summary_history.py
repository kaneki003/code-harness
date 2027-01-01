import os
import time
import json
import copy
from pathlib import Path
from code_harness import config
from openai import APIError
from code_harness.llm import chat_completion
from code_harness.reasoning import answer_text

TRANSCRIPT_DIR = Path(os.getenv("HARNESS_TRANSCRIPT_DIR", "transcripts"))
COMPACTION_BUDGET = 25_000
SUMMARY_CHUNK_CHARS = 40_000
MAX_SUMMARY_CHARS = 4_000


def _bound_summary(summary):
    max_chars = min(MAX_SUMMARY_CHARS, max(1, SUMMARY_CHUNK_CHARS // 5))
    if len(summary) <= max_chars:
        return summary
    marker = "\n...[summary shortened]...\n"
    available = max(0, max_chars - len(marker))
    start_size = (available + 1) // 2
    end_size = available // 2
    if not end_size:
        return summary[:max_chars]
    return summary[:start_size] + marker + summary[-end_size:]


def _summarize_chunk(messages):
    conversation = json.dumps(messages, default=str, ensure_ascii=False)
    prompt = ("Summarize this coding-agent conversation so work can continue.\n"
              "Preserve: 1. current goal, 2. key findings/decisions, 3. files read/changed, "
              "4. remaining work, 5. user constraints.\nBe compact but concrete.\n\n" + conversation)
    response = chat_completion(
        "history_summary",
        model=config.MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000
    )
    summary = answer_text(response.choices[0].message.content).strip() or "(empty summary)"
    return _bound_summary(summary)


def _message_chunks(messages, max_chars=SUMMARY_CHUNK_CHARS):
    chunks = []
    current = []
    current_size = 2

    def flush():
        nonlocal current, current_size
        if current:
            chunks.append(current)
            current = []
            current_size = 2

    for message in messages:
        serialized = json.dumps(message, default=str, ensure_ascii=False)
        if len(serialized) + 2 <= max_chars:
            if current and current_size + len(serialized) + 1 > max_chars:
                flush()
            current.append(message)
            current_size += len(serialized) + 1
            continue

        flush()
        content = message.get("content")
        metadata = {key: value for key, value in message.items() if key != "content"}
        overhead = len(json.dumps(metadata, default=str, ensure_ascii=False)) + 100
        if isinstance(content, str) and overhead < max_chars:
            part_size = max(1, max_chars - overhead)
            parts = [
                content[offset:offset + part_size]
                for offset in range(0, len(content), part_size)
            ]
            for index, part in enumerate(parts, start=1):
                chunks.append([{
                    **metadata,
                    "content": f"[part {index}/{len(parts)} of oversized message]\n{part}",
                }])
        else:
            part_size = max(1, max_chars - 100)
            parts = [
                serialized[offset:offset + part_size]
                for offset in range(0, len(serialized), part_size)
            ]
            for index, part in enumerate(parts, start=1):
                chunks.append([{
                    "role": "context_fragment",
                    "content": f"[part {index}/{len(parts)} of oversized message]\n{part}",
                }])

    flush()
    return chunks


def summarize_history(messages):
    try:
        chunks = _message_chunks(messages)
        if not chunks:
            return "(empty summary)"

        summaries = [
            _bound_summary(_summarize_chunk(chunk))
            for chunk in chunks
        ]
        while len(summaries) > 1:
            summary_messages = [
                {"role": "user", "content": summary}
                for summary in summaries
            ]
            chunks = _message_chunks(summary_messages)
            if len(chunks) >= len(summaries):
                return _bound_summary("\n".join(summaries))
            summaries = [
                _bound_summary(_summarize_chunk(chunk))
                for chunk in chunks
            ]
        return summaries[0]
    except APIError as error:
        print(f"[History summarization failed: {type(error).__name__}]")
        return "[History summary unavailable; older conversation context may be incomplete.]"


def write_transcript(messages):
    TRANSCRIPT_DIR.mkdir(exist_ok=True, parents=True)
    path = TRANSCRIPT_DIR / f"transcript_{int(time.time())}.jsonl"
    with path.open("w") as f:
        for msg in messages:
            f.write(json.dumps(msg, default=str) + "\n")
    return path


def _is_tool_request(message):
    return message.get("role") == "assistant" and bool(message.get("tool_calls"))


def _tool_call_ids(message):
    return [
        call.get("id")
        for call in message.get("tool_calls", [])
        if isinstance(call, dict) and call.get("id")
    ]


def _conversation_units(messages):
    request_pairs = {}
    result_pairs = {}
    for request_index, message in enumerate(messages):
        if not _is_tool_request(message):
            continue
        call_ids = _tool_call_ids(message)
        pairs = {}
        for result_index in range(request_index + 1, len(messages)):
            result = messages[result_index]
            if result.get("role") == "tool":
                call_id = result.get("tool_call_id")
                if call_id in call_ids and call_id not in pairs:
                    pairs[call_id] = result_index
        request_pairs[request_index] = pairs
        for call_id, result_index in pairs.items():
            result_pairs[result_index] = (request_index, call_id)

    units = []
    for request_index, pairs in request_pairs.items():
        message = messages[request_index]
        for call_id, result_index in pairs.items():
            request = {
                **message,
                "tool_calls": [
                    call for call in message["tool_calls"]
                    if isinstance(call, dict) and call.get("id") == call_id
                ],
            }
            units.append({
                "request_index": request_index,
                "call_id": call_id,
                "result_index": result_index,
                "size": _message_size(request) + _message_size(messages[result_index]),
                "retainable": True,
            })

    paired_indices = {
        index for index, pairs in request_pairs.items() if pairs
    }
    paired_indices.update(result_pairs)
    for index, message in enumerate(messages):
        if index in paired_indices:
            continue
        units.append({
            "index": index,
            "size": _message_size(message),
            "retainable": message.get("role") != "tool" and not _is_tool_request(message),
            "newest_index": index,
        })

    units.sort(
        key=lambda unit: unit.get("result_index", unit.get("newest_index", -1))
    )
    return units, request_pairs, result_pairs


def _is_internal_user_message(message):
    if message.get("role") != "user":
        return False
    content = message.get("content", "")
    return isinstance(content, str) and content.lstrip().startswith(
        ("[Compacted]", "<reminder>", "<task_notification>")
    )


def _message_size(message):
    return len(json.dumps(message, default=str, ensure_ascii=False))


def _truncate_text(text, max_chars):
    if len(text) <= max_chars:
        return text
    if max_chars <= 0:
        return ""
    marker = "\n...[truncated in compacted history]...\n"
    available = max_chars - len(marker)
    if available <= 0:
        return text[:max_chars]
    start_size = (available + 1) // 2
    end_size = available // 2
    if not end_size:
        return text[:max_chars]
    return text[:start_size] + marker + text[-end_size:]


def _truncate_json_strings(value, max_chars):
    if isinstance(value, str):
        if len(value) <= 256:
            return value
        return _truncate_text(value, max(256, max_chars))
    if isinstance(value, list):
        return [_truncate_json_strings(item, max_chars) for item in value]
    if isinstance(value, dict):
        return {
            key: _truncate_json_strings(item, max_chars)
            for key, item in value.items()
        }
    return value


def _max_string_length(value):
    if isinstance(value, str):
        return len(value) if len(value) > 256 else 0
    if isinstance(value, (list, tuple)):
        return max((_max_string_length(item) for item in value), default=0)
    if isinstance(value, dict):
        return max((_max_string_length(item) for item in value.values()), default=0)
    return 0


def _compact_tool_pair(message, call_id, result, budget):
    call = copy.deepcopy(next(
        call for call in message["tool_calls"]
        if isinstance(call, dict) and call.get("id") == call_id
    ))
    request = {**message, "tool_calls": [call]}
    compacted_result = copy.deepcopy(result)
    function = call.get("function", {})
    arguments_text = str(function.get("arguments") or "")
    try:
        arguments = json.loads(arguments_text)
    except (json.JSONDecodeError, TypeError):
        arguments = None

    original_result = str(compacted_result.get("content", ""))
    result_limit = min(len(original_result), max(256, budget // 2))
    argument_limit = (
        _max_string_length(arguments)
        if arguments is not None
        else len(arguments_text)
    )
    force_empty_arguments = False

    def apply_limits():
        if force_empty_arguments:
            function["arguments"] = "{}"
        elif arguments is not None:
            function["arguments"] = json.dumps(
                _truncate_json_strings(arguments, argument_limit),
                ensure_ascii=False,
                separators=(",", ":"),
            )
        else:
            function["arguments"] = _truncate_text(arguments_text, argument_limit)
        compacted_result["content"] = _truncate_text(original_result, result_limit)

    apply_limits()
    while _message_size(request) + _message_size(compacted_result) > budget:
        excess = _message_size(request) + _message_size(compacted_result) - budget
        current_arguments = function.get("arguments", "")
        if argument_limit:
            argument_limit = max(0, argument_limit - max(1, excess))
        elif arguments is not None and not force_empty_arguments:
            force_empty_arguments = True
        elif len(current_arguments) and arguments is None:
            argument_limit = max(0, len(current_arguments) - max(1, excess))
        elif compacted_result.get("content"):
            result_limit = max(0, result_limit - max(1, excess))
        else:
            break
        apply_limits()

    return call, compacted_result


def compact_history(messages, budget=COMPACTION_BUDGET):
    print("[Context Compact]")
    write_transcript(messages)

    non_system_indices = [
        index for index, message in enumerate(messages)
        if message.get("role") != "system"
    ]
    user_indices = [
        index for index in non_system_indices
        if messages[index].get("role") == "user"
        and not _is_internal_user_message(messages[index])
    ]
    protected_indices = set()
    if user_indices:
        protected_indices.add(user_indices[0])
        protected_indices.add(user_indices[-1])

    conversation = [messages[index] for index in non_system_indices]
    original_indices = {
        conversation_index: message_index
        for conversation_index, message_index in enumerate(non_system_indices)
    }
    protected_conversation_indices = {
        index for index, original_index in original_indices.items()
        if original_index in protected_indices
    }

    selected_messages = set(protected_conversation_indices)
    used = sum(
        _message_size(conversation[index])
        for index in protected_conversation_indices
    )
    units, request_pairs, result_pairs = _conversation_units(conversation)
    selected_pairs = {}
    selected_pair_messages = {}
    newest_pair = max(
        (unit for unit in units if "request_index" in unit),
        key=lambda unit: unit["result_index"],
        default=None,
    )
    if newest_pair is not None:
        request_index = newest_pair["request_index"]
        call_id = newest_pair["call_id"]
        result_index = newest_pair["result_index"]
        pair_budget = max(0, budget - used)
        call, result = _compact_tool_pair(
            conversation[request_index],
            call_id,
            conversation[result_index],
            pair_budget,
        )
        selected_pairs.setdefault(request_index, set()).add(call_id)
        selected_pair_messages[(request_index, call_id)] = (call, result)
        used += _message_size({
            **conversation[request_index],
            "tool_calls": [call],
        }) + _message_size(result)

    for unit in reversed(units):
        if not unit["retainable"]:
            break
        if "index" in unit:
            if unit["index"] in selected_messages:
                continue
        elif newest_pair and (
            unit["request_index"] == newest_pair["request_index"]
            and unit["call_id"] == newest_pair["call_id"]
        ):
            continue
        elif unit["call_id"] in selected_pairs.get(unit["request_index"], set()):
            continue
        if used + unit["size"] > budget:
            break
        if "index" in unit:
            selected_messages.add(unit["index"])
        else:
            selected_pairs.setdefault(unit["request_index"], set()).add(unit["call_id"])
            request_index = unit["request_index"]
            call_id = unit["call_id"]
            selected_pair_messages[(request_index, call_id)] = (
                copy.deepcopy(next(
                    call for call in conversation[request_index]["tool_calls"]
                    if isinstance(call, dict) and call.get("id") == call_id
                )),
                copy.deepcopy(conversation[unit["result_index"]]),
            )
        used += unit["size"]

    omitted = []
    for index, message in enumerate(conversation):
        if index in request_pairs:
            retained_call_ids = selected_pairs.get(index, set())
            omitted_calls = [
                call for call in message.get("tool_calls", [])
                if not isinstance(call, dict) or call.get("id") not in retained_call_ids
            ]
            if omitted_calls:
                omitted.append({**message, "tool_calls": omitted_calls})
        elif index in result_pairs:
            request_index, call_id = result_pairs[index]
            if call_id not in selected_pairs.get(request_index, set()):
                omitted.append(message)
        elif index not in selected_messages:
            omitted.append(message)

    summary = summarize_history(omitted) if omitted else None
    compacted = []
    summary_inserted = False
    for index, message in enumerate(conversation):
        if index in request_pairs:
            retained_call_ids = selected_pairs.get(index, set())
            omitted_calls = [
                call for call in message.get("tool_calls", [])
                if not isinstance(call, dict) or call.get("id") not in retained_call_ids
            ]
            is_omitted = bool(omitted_calls)
        elif index in result_pairs:
            request_index, call_id = result_pairs[index]
            is_omitted = call_id not in selected_pairs.get(request_index, set())
        else:
            is_omitted = index not in selected_messages

        if summary is not None and is_omitted and not summary_inserted:
            compacted.append({"role": "user", "content": f"[Compacted]\n\n{summary}"})
            summary_inserted = True
        if index in request_pairs:
            retained_call_ids = selected_pairs.get(index, set())
            retained_calls = [
                selected_pair_messages[(index, call_id)][0]
                for call_id in _tool_call_ids(message)
                if call_id in retained_call_ids
            ]
            if retained_calls:
                compacted.append({**message, "tool_calls": retained_calls})
        elif index in result_pairs:
            request_index, call_id = result_pairs[index]
            if call_id in selected_pairs.get(request_index, set()):
                compacted.append(
                    selected_pair_messages[(request_index, call_id)][1]
                )
        elif index in selected_messages:
            compacted.append(message)
    return compacted
