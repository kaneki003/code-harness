import os
from dotenv import load_dotenv
from pathlib import Path
import yaml
load_dotenv()

MEMORY_DIR = Path(os.getenv("MEMORY_DIR"))
MEMORY_REGISTRY: list[dict] = []

def build_registry():
	MEMORY_REGISTRY.clear()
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
        memories.append(f"- name: {memory['name']}, content: {content_limit}")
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
          remaining_length -= len(content)
          if remaining_length <= 0:
                break
    return "\n".join(memories) if memories else ""
