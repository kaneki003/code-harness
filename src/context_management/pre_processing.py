import os
import hashlib
from dotenv import load_dotenv
from pathlib import Path
import re
load_dotenv()

TOOL_OUTPUT_LIMIT = 10_000
DEFAULT_TOOL_RESULTS_DIR = Path(__file__).resolve().parents[2] / "tool_results"
TOOL_RESULTS_DIR = Path(
    os.getenv("TOOL_RESULTS_DIR", str(DEFAULT_TOOL_RESULTS_DIR))
).expanduser()


def tool_result_path(path):
    result_dir = TOOL_RESULTS_DIR.resolve()
    result_path = Path(path).expanduser().resolve()
    if (
        result_path.parent != result_dir
        or re.fullmatch(r"[0-9a-f]{64}\.txt", result_path.name) is None
    ):
        raise ValueError("Only harness tool-result files can be read outside the workspace")
    return result_path


def limit_tool_output(output, tool_call_id, max_chars=TOOL_OUTPUT_LIMIT):
    output = str(output)
    if len(output) <= max_chars:
        return output

    filename = hashlib.sha256(str(tool_call_id).encode("utf-8")).hexdigest()
    path = (TOOL_RESULTS_DIR / f"{filename}.txt").resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(output, encoding="utf-8")

    marker = "\n...[output preview truncated]...\n"
    path_marker = f"\n[Full output saved at: {path}]"
    preview_size = max_chars - len(marker) - len(path_marker)
    if preview_size < 0:
        raise ValueError("Tool output preview limit is too small to include its read path")
    start_size = (preview_size + 1) // 2
    end_size = preview_size // 2
    preview = output[:start_size]
    if end_size:
        preview += marker + output[-end_size:]
    preview += path_marker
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