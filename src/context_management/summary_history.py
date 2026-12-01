import os
import time
import json
from pathlib import Path
from config import MODEL, client

TRANSCRIPT_DIR = Path(os.getenv("TRANSCRIPT_DIR", "transcripts"))
COMPACTION_BUDGET = 25_000
SUMMARY_CHUNK_CHARS = 40_000


def _summarize_chunk(messages):
    conversation = json.dumps(messages, default=str)
    prompt = ("Summarize this coding-agent conversation so work can continue.\n"
              "Preserve: 1. current goal, 2. key findings/decisions, 3. files read/changed, "
              "4. remaining work, 5. user constraints.\nBe compact but concrete.\n\n" + conversation)
    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000
    )
    return (
        response.choices[0].message.content or ""
    ).strip() or "(empty summary)"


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
        serialized = json.dumps(message, default=str)
        if len(serialized) + 2 <= max_chars:
            if current and current_size + len(serialized) + 1 > max_chars:
                flush()
            current.append(message)
            current_size += len(serialized) + 1
            continue

        flush()
        content = message.get("content")
        metadata = {key: value for key, value in message.items() if key != "content"}
        overhead = len(json.dumps(metadata, default=str)) + 100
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
    chunks = _message_chunks(messages)
    if not chunks:
        return "(empty summary)"

    summaries = [_summarize_chunk(chunk) for chunk in chunks]
    while len(summaries) > 1:
        summary_messages = [
            {"role": "user", "content": summary}
            for summary in summaries
        ]
        chunks = _message_chunks(summary_messages)
        if len(chunks) >= len(summaries):
            raise RuntimeError("History summaries did not shrink during consolidation")
        summaries = [_summarize_chunk(chunk) for chunk in chunks]
    return summaries[0]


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
    return len(json.dumps(message, default=str))


def compact_history(messages):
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
    selected_pairs = {}
    used = sum(
        _message_size(conversation[index])
        for index in protected_conversation_indices
    )
    units, request_pairs, result_pairs = _conversation_units(conversation)
    for unit in reversed(units):
        if not unit["retainable"]:
            break
        if "index" in unit:
            if unit["index"] in selected_messages:
                continue
        elif unit["call_id"] in selected_pairs.get(unit["request_index"], set()):
            continue
        if used + unit["size"] > COMPACTION_BUDGET:
            break
        if "index" in unit:
            selected_messages.add(unit["index"])
        else:
            selected_pairs.setdefault(unit["request_index"], set()).add(unit["call_id"])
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
                call for call in message.get("tool_calls", [])
                if isinstance(call, dict) and call.get("id") in retained_call_ids
            ]
            if retained_calls:
                compacted.append({**message, "tool_calls": retained_calls})
        elif index in result_pairs:
            request_index, call_id = result_pairs[index]
            if call_id in selected_pairs.get(request_index, set()):
                compacted.append(message)
        elif index in selected_messages:
            compacted.append(message)
    return compacted
