"""Reasoning text support. Field names differ between providers."""
import os
import re

_THOUGHT = re.compile(r"^\s*<(think|thinking|reasoning)>.*?(?:</\1>|\Z)\s*", re.I | re.S)


def has_reasoning(message) -> bool:
    """Detect reasoning even when the provider omits the token breakdown."""
    fields = ("reasoning_content", "reasoning", "reasoning_details", "thinking", "has_reasoning_details")
    if any(getattr(message, field, None) for field in fields):
        return True
    content = getattr(message, "content", None)
    if isinstance(content, list):
        return any(
            (part.get("type") if isinstance(part, dict) else getattr(part, "type", None))
            in ("thinking", "reasoning", "redacted_thinking")
            for part in content
        )
    return isinstance(content, str) and bool(_THOUGHT.match(content))


def answer_text(content) -> str:
    """Remove reasoning blocks and leading thought tags, leaving examples in prose alone."""
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                if part.get("type") == "text":
                    parts.append(part["text"])
            elif getattr(part, "type", None) == "text":
                parts.append(part.text)
        content = "\n".join(parts)
    text = content or ""
    while match := _THOUGHT.match(text):
        text = text[match.end():]
    return text


def assistant_history(message) -> dict:
    """Only replay the answer and function calls, never provider reasoning metadata."""
    saved = {"role": "assistant"}
    content = answer_text(message.content)
    if content or not message.tool_calls:
        saved["content"] = content
    if message.tool_calls:
        saved["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.function.name, "arguments": call.function.arguments},
            }
            for call in message.tool_calls
        ]
    return saved


def extract_reasoning(message) -> str:
    for field in ("reasoning_content", "reasoning"):
        value = getattr(message, field, None)
        if isinstance(value, str) and value.strip():
            return value
    return ""

def thinking_enabled() -> bool:
    return os.getenv("HARNESS_THINKING") == "1"
