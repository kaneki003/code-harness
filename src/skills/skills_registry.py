import os
import yaml
from dotenv import load_dotenv
from pathlib import Path
load_dotenv()

SKILL_REGISTRY: dict[str, dict] = {}
SKILL_DIR = Path(os.getenv("SKILL_DIR"))

def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Parse YAML frontmatter from SKILL.md. Returns (meta, body)."""
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    try:
        meta = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError:
        meta = {}
    return meta, parts[2].strip()

def _scan_skills():
    if not SKILL_DIR.exists():
        return
    else: 
        for d in sorted(SKILL_DIR.iterdir()):
            if not d.is_dir():
                continue
            manifest = d / "SKILL.md"
            if manifest.exists():
                raw = manifest.read_text()
                meta, body = _parse_frontmatter(raw)
                name = meta.get("name", d.name)
                desc = meta.get("description", raw.split("\n")[0].lstrip("#").strip())
                SKILL_REGISTRY[name] = {"name": name, "description": desc, "content": raw}

def _list_skills() -> str:
        return "\n".join(f"- **{s['name']}**: {s['description']}" for s in SKILL_REGISTRY.values())

def build_skill_catalog() -> str:
    _scan_skills()
    catalog = _list_skills()
    return (
        f"Skills available:\n{catalog}\n"
        "Use load_skill tool to get full details when needed.\n"
    )
