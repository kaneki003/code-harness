import os
import hashlib
from dotenv import load_dotenv
from pathlib import Path
from utils import safe_path
load_dotenv()

TOOL_OUTPUT_LIMIT = 10_000
TOOL_RESULTS_DIR = Path(os.getenv("TOOL_RESULTS_DIR", "tool_results"))


def limit_tool_output(output, tool_call_id, max_chars=TOOL_OUTPUT_LIMIT):
    output = str(output)
    if len(output) <= max_chars:
        return output

    filename = hashlib.sha256(str(tool_call_id).encode("utf-8")).hexdigest()
    path = safe_path(str(TOOL_RESULTS_DIR / f"{filename}.txt"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(output, encoding="utf-8")

    marker = f"\n...[truncated; full output saved at {path}]...\n"
    preview_size = max(0, max_chars - len(marker))
    start_size = (preview_size + 1) // 2
    end_size = preview_size // 2
    preview = output[:start_size]
    if end_size:
        preview += marker + output[-end_size:]
    else:
        preview += marker[:max_chars - len(preview)]
    return preview


def tool_result_budget(messages: list, max_bytes=TOOL_OUTPUT_LIMIT):
    for message in messages:
        if message.get("role") == "tool":
            message["content"] = limit_tool_output(
                message.get("content", ""),
                message.get("tool_call_id", ""),
                max_chars=max_bytes,
            )
    return messages

def pre_processing(messages):
    messages[:] = tool_result_budget(messages)