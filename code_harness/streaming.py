"""Streaming support: rebuild one normal response from a stream of chunks."""
import os
from types import SimpleNamespace

from code_harness.reasoning import assistant_history


class _StreamMessage(SimpleNamespace):
    def model_dump(self, exclude_none=True):
        return assistant_history(self)


def stream_enabled() -> bool:
    return os.getenv("HARNESS_STREAM", "1") != "0"


def assemble(chunks, on_text=None, on_reasoning=None):
    text, reasoning, calls, usage = [], [], {}, None
    has_details = False
    for chunk in chunks:
        chunk_usage = getattr(chunk, "usage", None)
        if chunk_usage is not None:
            usage = chunk_usage                      # usually only in the very last chunk
        choices = getattr(chunk, "choices", None) or []
        if not choices:
            continue                                 # the usage-only chunk has no choices
        delta = getattr(choices[0], "delta", None)
        if delta is None:
            continue

        if getattr(delta, "reasoning_details", None) or getattr(delta, "thinking", None):
            has_details = True
        thought = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
        if isinstance(thought, str) and thought:
            reasoning.append(thought)
            if on_reasoning:
                on_reasoning(thought)

        piece = getattr(delta, "content", None)
        if isinstance(piece, str) and piece:
            text.append(piece)
            if on_text:
                on_text(piece)

        for fragment in getattr(delta, "tool_calls", None) or []:
            index = getattr(fragment, "index", None)
            slot = calls.setdefault(index if index is not None else len(calls),
                                    {"id": "", "name": "", "arguments": ""})
            if getattr(fragment, "id", None):
                slot["id"] = fragment.id
            function = getattr(fragment, "function", None)
            if function is not None:
                if getattr(function, "name", None) and not slot["name"]:
                    slot["name"] = function.name     # the name arrives once, do not repeat it
                if getattr(function, "arguments", None):
                    slot["arguments"] += function.arguments

    tool_calls = [
        SimpleNamespace(
            id=slot["id"] or f"call_{position}",
            type="function",
            function=SimpleNamespace(name=slot["name"], arguments=slot["arguments"] or "{}"),
        )
        for position, (_, slot) in enumerate(sorted(calls.items()))
    ]
    message = _StreamMessage(
        role="assistant",
        content="".join(text) or None,
        tool_calls=tool_calls or None,
        reasoning_content="".join(reasoning) or None,
        has_reasoning_details=has_details,
    )
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)
