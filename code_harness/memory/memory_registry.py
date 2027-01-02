import os
import re
import shutil
import tempfile
import threading
from pathlib import Path
import yaml

MEMORY_DIR = Path(os.getenv("HARNESS_MEMORY_DIR"))
MEMORY_REGISTRY: list[dict] = []
MEMORY_LOCK = threading.RLock()


def memory_enabled() -> bool:
    return os.getenv("HARNESS_MEMORY") == "1"


def memory_snapshot() -> list[dict]:
    # Records are appended or replaced, never mutated by the writers.
    with MEMORY_LOCK:
        return MEMORY_REGISTRY.copy()


def build_registry():
    MEMORY_REGISTRY.clear()
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    for memory_file in MEMORY_DIR.glob("*.md"):
        text = memory_file.read_text(encoding="utf-8")
        metadata = {}
        content = text

        if text.startswith("---\n"):
            header, delimiter, body = text[4:].partition("\n---\n")
            if delimiter:
                metadata = yaml.safe_load(header) or {}
                content = body.strip("\n")

        MEMORY_REGISTRY.append({
            "slug": memory_file.stem,
            "name": metadata.get("name", memory_file.stem),
            "description": metadata.get("description", ""),
            "type": metadata.get("type", ""),
            "content": content
        })

def list_registry(records=None) -> str:
    if records is None:
        records = memory_snapshot()
    memories = []
    for i, memory in enumerate(records):
        memories.append(f"- index: {i}, name: {memory['name']}, description: {memory['description']}, type: {memory['type']}")
    return "\n".join(memories) if memories else ""

def catalog_batch(records, content_limit: int):
    """Fit whole records in the prompt and keep any omitted ones for the caller."""
    entries = []
    omitted = []
    remaining = content_limit
    for memory in records:
        entry = (
            f"- name: {memory['name']}, description: {memory['description']}, "
            f"type: {memory['type']}, content: {memory['content']}"
        )
        if len(entry) > remaining:
            omitted.append(memory)
            continue
        entries.append(entry)
        remaining -= len(entry) + 1
    return "\n".join(entries), omitted

def selected_memories(indices: list, content_limit: int, records=None) -> str:
    if records is None:
        records = memory_snapshot()
    memories = []
    remaining = content_limit
    for index in indices:
        if not 0 <= index < len(records):
            continue
        memory = records[index]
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

def unique_memories(new_memories, existing=()):
    """An explicit save and automatic extraction can return the same fact."""
    seen = {m["content"].strip() for m in existing}
    for memory in new_memories:
        content = memory["content"].strip()
        if content and content not in seen:
            seen.add(content)
            yield memory


def add_memories(new_memories: list[dict]) -> list[dict]:
    with MEMORY_LOCK:
        added = list(unique_memories(new_memories, MEMORY_REGISTRY))
        for memory in added:
            MEMORY_DIR.mkdir(parents=True, exist_ok=True)
            slug = _memory_slug(memory)
            path = MEMORY_DIR / f"{slug}.md"
            counter = 2
            while path.exists():
                path = MEMORY_DIR / f"{slug}-{counter}.md"
                counter += 1

            path.write_text(create_markdown(memory), encoding="utf-8")
            MEMORY_REGISTRY.append(memory)
        return added


def replace_memories(new_memories: list[dict]):
    with MEMORY_LOCK:
        _replace_memories(new_memories)


def _replace_memories(new_memories: list[dict]):
    if not new_memories:
        raise ValueError("Refusing to replace the memory registry with an empty list")

    MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix=".memory-stage-", dir=MEMORY_DIR.parent))
    existing_files = list(MEMORY_DIR.glob("*.md"))
    existing_names = {path.name for path in existing_files}
    previous_registry = list(MEMORY_REGISTRY)
    backup_dir = None

    try:
        staged_files = []
        used_names = set()
        for memory in new_memories:
            slug = _memory_slug(memory)
            filename = f"{slug}.md"
            counter = 2
            while filename in used_names:
                filename = f"{slug}-{counter}.md"
                counter += 1
            used_names.add(filename)
            staged_path = stage_dir / filename
            staged_path.write_text(create_markdown(memory), encoding="utf-8")
            staged_files.append(staged_path)

        if existing_files:
            backup_root = MEMORY_DIR / "backups"
            backup_root.mkdir(parents=True, exist_ok=True)
            backup_dir = Path(
                tempfile.mkdtemp(prefix="consolidation-", dir=backup_root)
            )
            for path in existing_files:
                shutil.copy2(path, backup_dir / path.name)

        for staged_path in staged_files:
            os.replace(staged_path, MEMORY_DIR / staged_path.name)
        for path in existing_files:
            if path.name not in used_names:
                path.unlink()
        build_registry()
    except Exception:
        for path in MEMORY_DIR.glob("*.md"):
            if path.name not in existing_names:
                path.unlink()
        if backup_dir is not None:
            for path in existing_files:
                backup_path = backup_dir / path.name
                if backup_path.exists():
                    restore_path = stage_dir / f"restore-{path.name}"
                    shutil.copy2(backup_path, restore_path)
                    os.replace(restore_path, path)
        MEMORY_REGISTRY[:] = previous_registry
        raise
    finally:
        shutil.rmtree(stage_dir)


def remove_memories():
    with MEMORY_LOCK:
        if MEMORY_DIR.exists():
            shutil.rmtree(MEMORY_DIR)
        MEMORY_REGISTRY.clear()

build_registry()
