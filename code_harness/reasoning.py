"""Reasoning text support. Field names differ between providers."""
import os

REASONING_FIELDS = ("reasoning_content", "reasoning", "reasoning_details")

def extract_reasoning(message) -> str:
    for field in ("reasoning_content", "reasoning"):
        value = getattr(message, field, None)
        if isinstance(value, str) and value.strip():
            return value
    return ""

def thinking_enabled() -> bool:
    return os.getenv("HARNESS_THINKING") == "1"