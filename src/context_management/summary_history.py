import os
import time
import json
from pathlib import Path
from config import MODEL, client

TRANSCRIPT_DIR = Path(os.getenv("TRANSCRIPT_DIR", "transcripts"))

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
    summary = summarize_history(messages)
    return {"role": "user", "content": f"[Compacted]\n\n{summary}"}
