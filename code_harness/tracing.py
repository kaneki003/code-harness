import json
import os
import re
import threading
from pathlib import Path

TRACE_FILE = os.getenv("HARNESS_TRACE_FILE")
_LOCK = threading.Lock()
_RUN_ACTIVE = False
_RUN_TOTAL_TOKENS = 0
_RUN_USAGE_COMPLETE = True
_PREVIEW_LIMIT = 200


_TOKEN_RE = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9\-]{10,}|Bearer\s+[A-Za-z0-9._\-]{16,})")


def _redact(value):
    if isinstance(value, str):
        api_key = os.getenv("HARNESS_API_KEY")
        if api_key:
            value = value.replace(api_key, "[REDACTED]")
        return _TOKEN_RE.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact(item) for item in value)
    if isinstance(value, dict):
        return {
            _redact(key): _redact(item)
            for key, item in value.items()
        }
    return value


def log_event(event: str, **fields):
    if not TRACE_FILE:
        return
    try:
        record = _redact({"event": event, **fields})
        line = json.dumps(record, ensure_ascii=False, default=str)
        api_key = os.getenv("HARNESS_API_KEY")
        if api_key:
            line = line.replace(api_key, "[REDACTED]")
        path = Path(TRACE_FILE).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with _LOCK:
            with path.open("a", encoding="utf-8") as trace_file:
                trace_file.write(line + "\n")
    except Exception:
        return


def log_tool_result(name: str, duration: float, output, error=None):
    try:
        text = str(output)
        log_event(
            "tool_result",
            name=name,
            duration=duration,
            size=len(text),
            error=error,
            preview=text[:_PREVIEW_LIMIT],
        )
    except Exception:
        return


def begin_run():
    global _RUN_ACTIVE, _RUN_TOTAL_TOKENS, _RUN_USAGE_COMPLETE
    if not TRACE_FILE:
        return
    with _LOCK:
        _RUN_ACTIVE = True
        _RUN_TOTAL_TOKENS = 0
        _RUN_USAGE_COMPLETE = True


def record_model_usage(total_tokens):
    global _RUN_TOTAL_TOKENS, _RUN_USAGE_COMPLETE
    if not TRACE_FILE:
        return
    with _LOCK:
        if not _RUN_ACTIVE:
            return
        if total_tokens is None:
            _RUN_USAGE_COMPLETE = False
        else:
            _RUN_TOTAL_TOKENS += total_tokens


def end_run(reason: str, turns: int, duration: float):
    global _RUN_ACTIVE
    if not TRACE_FILE:
        return
    with _LOCK:
        total_tokens = _RUN_TOTAL_TOKENS if _RUN_USAGE_COMPLETE else None
        _RUN_ACTIVE = False
    log_event(
        "run_end",
        reason=reason,
        turns=turns,
        total_tokens=total_tokens,
        duration=duration,
    )
