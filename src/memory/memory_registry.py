import os
import re
from dotenv import load_dotenv
from pathlib import Path
import yaml
load_dotenv()

MEMORY_DIR = Path(os.getenv("MEMORY_DIR"))
MEMORY_REGISTRY: list[dict] = []

def build_registry():
    MEMORY_REGISTRY.clear()
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    for memory_file in MEMORY_DIR.glob("*.md"):
        text = memory_file.read_text(encoding="utf-8")
        metadata = {}
        content = text

        if text.startswith("---"):
            front_matter = text.split("---", 2)
            if len(front_matter) == 3:
                metadata = yaml.safe_load(front_matter[1]) or {}
                content = front_matter[2].lstrip("\n")

        MEMORY_REGISTRY.append({
            "slug": memory_file.stem,
            "name": metadata.get("name", memory_file.stem),
            "description": metadata.get("description", ""),
            "type": metadata.get("type", ""),
            "content": content
        })

def list_registry() -> str:
    memories = []
    for i, memory in enumerate(MEMORY_REGISTRY):
        memories.append(f"- index: {i}, name: {memory['name']}, description: {memory['description']}, type: {memory['type']}")
    return "\n".join(memories) if memories else ""

def list_registry_content(content_limit: int) -> str:
    memories = []
    for memory in MEMORY_REGISTRY:
        content = memory["content"][:content_limit]
        content_limit -= len(content)
        memories.append(f"- name: {memory['name']}, content: {content}")
        if content_limit <= 0:
            break
    return "\n".join(memories) if memories else ""

def selected_memories(indices: list, content_limit: int) -> str:
    memories = []
    remaining = content_limit
    for index in indices:
        memory = MEMORY_REGISTRY[index]
        content = memory['content'][:remaining]
        memories.append(f"name: {memory['name']}, content: {content}")
        remaining -= len(content)
        if remaining <= 0:
            break
    return "\n".join(memories) if memories else ""

def create_markdown(memory):
    metadata = {
        "name": memory.get("name", ""),
        "description": memory.get("description", ""),
        "type": memory.get("type", ""),
    }
    front_matter = yaml.safe_dump(metadata, sort_keys=False).strip()
    content = memory.get("content", "").rstrip()
    return f"---\n{front_matter}\n---\n{content}\n"


def _memory_slug(memory: dict) -> str:
    value = memory.get("name") or "memory"
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return slug or "memory"

def add_memories(new_memories: list[dict]):
    for memory in new_memories:
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
        slug = _memory_slug(memory)
        path = MEMORY_DIR / f"{slug}.md"
        counter = 2
        while path.exists():
            path = MEMORY_DIR / f"{slug}-{counter}.md"
            counter += 1

        path.write_text(create_markdown(memory), encoding="utf-8")
        MEMORY_REGISTRY.append(memory)

def remove_memories():
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    for memory_file in MEMORY_DIR.glob("*.md"):
        memory_file.unlink()
    MEMORY_REGISTRY.clear()
