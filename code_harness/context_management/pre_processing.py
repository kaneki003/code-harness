import os
import hashlib
from pathlib import Path
import re

from code_harness.context_management.tokenizer import truncate_text

TOOL_OUTPUT_LIMIT = 4_000
DEFAULT_TOOL_RESULTS_DIR = Path(__file__).resolve().parents[2] / "tool_results"
TOOL_RESULTS_DIR = Path(
    os.getenv("HARNESS_TOOL_RESULTS_DIR", str(DEFAULT_TOOL_RESULTS_DIR))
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


def limit_tool_output(output, tool_call_id, max_tokens=TOOL_OUTPUT_LIMIT):
    output = str(output)
    # A byte-pair encoding cannot use more tokens than input bytes.
    if len(output.encode("utf-8")) <= max_tokens:
        return output

    filename = hashlib.sha256(str(tool_call_id).encode("utf-8")).hexdigest()
    path = (TOOL_RESULTS_DIR / f"{filename}.txt").resolve()
    preview = truncate_text(
        output,
        max_tokens,
        marker="\n...[output preview truncated]...\n",
        suffix=f"\n[Full output saved at: {path}]",
    )
    if preview != output:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(output, encoding="utf-8")
    return preview


def tool_result_budget(messages: list, max_tokens=TOOL_OUTPUT_LIMIT):
    for message in messages:
        if message.get("role") == "tool":
            message["content"] = limit_tool_output(
                message.get("content", ""),
                message.get("tool_call_id", ""),
                max_tokens=max_tokens,
            )
    return messages

def pre_processing(messages):
    messages[:] = tool_result_budget(messages)