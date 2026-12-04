import time
from typing import Any

from code_harness import config
from code_harness.tracing import log_event, record_model_usage


SESSION_TOKENS = {"total": 0}


def _usage_numbers(usage):
    input_tokens = getattr(usage, "prompt_tokens", None)
    output_tokens = getattr(usage, "completion_tokens", None)
    total_tokens = getattr(usage, "total_tokens", None)
    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens
    return input_tokens, output_tokens, total_tokens


def account(purpose: str, model, started_at: float, usage, error=None, **extra) -> None:
    """Count tokens for the session and write one trace line. Never raises."""
    try:
        input_tokens, output_tokens, total_tokens = _usage_numbers(usage)
    except Exception:
        input_tokens = output_tokens = total_tokens = None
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
            duration=time.perf_counter() - started_at,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            error=error,
            **extra,
        )
    except Exception:
        pass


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
        account(purpose, model, started_at, getattr(response, "usage", None), error)


def _status(error):
    return getattr(error, "status_code", None)

def _is_real_problem(error) -> bool:
    """Errors a plain request would hit too: do not hide them behind a fallback."""
    import openai
    if isinstance(error, openai.APIConnectionError):
        return True
    return isinstance(error, openai.APIStatusError) and _status(error) not in (400, 422, 501)

def _open_stream(request):
    client = config.client
    try:
        return client.chat.completions.create(**request, stream=True, stream_options={"include_usage": True})
    except Exception as error:
        if _status(error) not in (400, 422):
            raise
        return client.chat.completions.create(**request, stream=True)   # provider dislikes stream_options

def stream_completion(purpose: str, on_text=None, on_reasoning=None, **request: Any):
    """Like chat_completion, but calls on_text / on_reasoning as pieces arrive."""
    from code_harness.streaming import assemble

    model = request.get("model", config.MODEL)
    started_at = time.perf_counter()
    shown = {"any": False, "first": None}

    def watch(callback):
        def inner(piece):
            shown["any"] = True
            if shown["first"] is None:
                shown["first"] = time.perf_counter() - started_at
            if callback:
                callback(piece)
        return inner

    try:
        response = assemble(_open_stream(request), watch(on_text), watch(on_reasoning))
    except Exception as error:
        if shown["any"] or _is_real_problem(error):
            account(purpose, model, started_at, None, f"{type(error).__name__}: {error}", streamed=True)
            raise
        return chat_completion(purpose, **request)      # streaming not usable here: normal request
    account(purpose, model, started_at, response.usage, None,
            streamed=True, first_piece_seconds=shown["first"])
    return response