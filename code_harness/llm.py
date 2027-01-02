import threading
import time
from typing import Any

from code_harness import config
from code_harness.reasoning import has_reasoning
from code_harness.tracing import log_event, record_model_usage


SESSION_TOKENS = {"total": 0, "foreground": 0}
_TOKEN_LOCK = threading.Lock()


def token_totals():
    with _TOKEN_LOCK:
        return SESSION_TOKENS["foreground"], SESSION_TOKENS["total"]


def _usage_field(usage, name):
    return usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None)


def _token_count(usage, name):
    value = _usage_field(usage, name)
    return value if isinstance(value, int) and value >= 0 else None


def _usage_numbers(usage):
    input_tokens = _token_count(usage, "prompt_tokens")
    output_tokens = _token_count(usage, "completion_tokens")
    total_tokens = _token_count(usage, "total_tokens")
    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens
    return input_tokens, output_tokens, total_tokens


def context_tokens(response):
    """Count the tokens from this call that carry over to the next prompt."""
    usage = getattr(response, "usage", None)
    prompt, _, total = _usage_numbers(usage)
    if total is None:
        return prompt

    details = _usage_field(usage, "completion_tokens_details")
    reasoning = _token_count(details, "reasoning_tokens")
    if reasoning is None:
        reasoning = _token_count(usage, "reasoning_tokens")
    if reasoning is not None:
        return max(prompt or 0, total - reasoning)

    # Without a breakdown, wait for the next prompt to count the visible answer.
    choices = getattr(response, "choices", None)
    if choices and has_reasoning(getattr(choices[0], "message", None)):
        return prompt
    return total


def account(purpose: str, model, started_at: float, usage, error=None, **extra) -> None:
    """Count tokens for the session and write one trace line. Never raises."""
    try:
        input_tokens, output_tokens, total_tokens = _usage_numbers(usage)
    except Exception:
        input_tokens = output_tokens = total_tokens = None
    try:
        maintenance = purpose in ("memory_extraction", "memory_consolidation")
        with _TOKEN_LOCK:
            SESSION_TOKENS["total"] += total_tokens or 0
            if not maintenance:
                SESSION_TOKENS["foreground"] += total_tokens or 0
        if not maintenance:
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
        account(purpose, model, started_at, getattr(response, "usage", None), error,
                context_tokens=context_tokens(response))


def _status(error):
    return getattr(error, "status_code", None)


def is_context_error(error):
    if getattr(error, "code", None) == "context_length_exceeded":
        return True
    if _status(error) not in (400, 422):
        return False
    message = str(error).lower()
    return "maximum context length" in message or "context_length_exceeded" in message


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
        if is_context_error(error) or _status(error) not in (400, 422):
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
        if shown["any"] or is_context_error(error) or _is_real_problem(error):
            account(purpose, model, started_at, None, f"{type(error).__name__}: {error}", streamed=True)
            raise
        return chat_completion(purpose, **request)      # streaming not usable here: normal request
    account(purpose, model, started_at, response.usage, context_tokens=context_tokens(response),
            streamed=True, first_piece_seconds=shown["first"])
    return response
