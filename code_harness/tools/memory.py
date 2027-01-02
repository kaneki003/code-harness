import json

from code_harness.memory.memory_manager import MEMORY_TYPES
from code_harness.memory.memory_registry import (
    MEMORY_LOCK, add_memories, memory_enabled, memory_snapshot,
)

MEMORY_OFF = "Error: Memory is off. The user can enable it with /memory on."


def create_memory(name: str, description: str, type: str, content: str) -> str:
    with MEMORY_LOCK:
        if not memory_enabled():
            return MEMORY_OFF
        if type not in MEMORY_TYPES:
            return f"Error: type must be one of {', '.join(MEMORY_TYPES)}"
        if not all(isinstance(s, str) and s.strip() for s in (name, description, content)):
            return "Error: name, description and content must be non-empty strings"

        memory = {
            "name": name.strip(),
            "description": description.strip(),
            "type": type,
            "content": content.strip(),
        }
        try:
            added = add_memories([memory])
        except OSError as error:
            return f"Error: {error}"
        if not added:
            return json.dumps({"status": "already_saved"})
        return json.dumps({"status": "created", "name": memory["name"]}, ensure_ascii=False)


def list_memories() -> str:
    with MEMORY_LOCK:
        if not memory_enabled():
            return MEMORY_OFF
        records = memory_snapshot()
    fields = ("name", "description", "type", "content")
    return json.dumps([{key: m[key] for key in fields} for m in records], ensure_ascii=False, indent=2)
