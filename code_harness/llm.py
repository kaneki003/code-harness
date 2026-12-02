import time
from typing import Any

from code_harness import config
from code_harness.tracing import log_event, record_model_usage


SESSION_TOKENS = {"total": 0}


def chat_completion(purpose: str, **request: Any):
    model = request.get("model", config.MODEL)
    started_at = time.perf_counter()
    response = None
    error = None
    try:
        response = config.client.chat.completions.create(**request)
        return response
    except Exception as caught:
        error = f"{type(caught).__name__}: {caught}"
        raise
    finally:
        duration = time.perf_counter() - started_at
        input_tokens = None
        output_tokens = None
        total_tokens = None
        try:
            usage = getattr(response, "usage", None)
            input_tokens = getattr(usage, "prompt_tokens", None)
            output_tokens = getattr(usage, "completion_tokens", None)
            usage_total = getattr(usage, "total_tokens", None)
            if usage_total is not None:
                total_tokens = usage_total
            elif (
                total_tokens is None
                and input_tokens is not None
                and output_tokens is not None
            ):
                total_tokens = input_tokens + output_tokens
        except Exception:
            pass
        try:
            SESSION_TOKENS["total"] += total_tokens or 0
            record_model_usage(total_tokens)
        except Exception:
            pass
        try:
            log_event(
                "model_call",
                purpose=purpose,
                model=model,
                duration=duration,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                error=error,
            )
        except Exception:
            pass
