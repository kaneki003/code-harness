import os
import time
import json
from pathlib import Path
from config import MODEL, client

TRANSCRIPT_DIR = Path(os.getenv("TRANSCRIPT_DIR", "transcripts"))
RECENT_TURNS_TO_KEEP = 3

def summarize_history(messages):
    conversation = json.dumps(messages, default=str)[:80000]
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

def write_transcript(messages):
    TRANSCRIPT_DIR.mkdir(exist_ok=True, parents=True)
    path = TRANSCRIPT_DIR / f"transcript_{int(time.time())}.jsonl"
    with path.open("w") as f:
        for msg in messages: f.write(json.dumps(msg, default=str) + "\n")
    return path

def compact_history(messages):
    print("[Context Compact]")
    write_transcript(messages)

    user_indices = [
        index for index, message in enumerate(messages)
        if message.get("role") == "user"
    ]
    if not user_indices:
        boundary = len(messages)
    elif len(user_indices) > RECENT_TURNS_TO_KEEP:
        boundary = user_indices[-RECENT_TURNS_TO_KEEP]
    else:
        boundary = user_indices[0]

    tool_call_ranges = []
    for request_index, message in enumerate(messages):
        if message.get("role") != "assistant" or not message.get("tool_calls"):
            continue
        tool_call_ids = {
            call.get("id")
            for call in message["tool_calls"]
            if isinstance(call, dict) and call.get("id")
        }
        for result_index in range(request_index + 1, len(messages)):
            result = messages[result_index]
            if (
                result.get("role") == "tool"
                and result.get("tool_call_id") in tool_call_ids
            ):
                tool_call_ranges.append((request_index, result_index))

    while True:
        earlier_boundary = min(
            (request_index for request_index, result_index in tool_call_ranges
             if request_index < boundary <= result_index),
            default=boundary,
        )
        if earlier_boundary == boundary:
            break
        boundary = earlier_boundary

    older_messages = [
        message for message in messages[:boundary]
        if message.get("role") != "system"
    ]
    recent_messages = [
        message for message in messages[boundary:]
        if message.get("role") != "system"
    ]

    compacted = []
    if older_messages:
        summary = summarize_history(older_messages)
        compacted.append({"role": "user", "content": f"[Compacted]\n\n{summary}"})
    return compacted + recent_messages
