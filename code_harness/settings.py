"""Settings: where state lives and how config reaches the rest of the code.

Imports only the standard library, so it is safe to import before anything else.
"""
import hashlib
import os
import tomllib
from pathlib import Path

HOME = Path(os.environ.get("HARNESS_HOME", "~/.code-harness")).expanduser()
CONFIG_FILE = HOME / "config.toml"

def load_config() -> dict:
    """Return saved settings (api_key, base_url, model), or {} if none."""
    try:
        with CONFIG_FILE.open("rb") as f:
            return tomllib.load(f)
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return {}

def _toml_str(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

def save_config(api_key: str, base_url: str, model: str) -> None:
    """Write config.toml readable only by the current user (mode 0600)."""
    HOME.mkdir(parents=True, exist_ok=True)
    os.chmod(HOME, 0o700)
    body = (
        f"api_key = {_toml_str(api_key)}\n"
        f"base_url = {_toml_str(base_url)}\n"
        f"model = {_toml_str(model)}\n"
    )
    fd = os.open(CONFIG_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(body)
    os.chmod(CONFIG_FILE, 0o600)

def update_config(**fields) -> dict:
    """Change only the given fields (api_key, base_url, model) in the saved config."""
    cfg = load_config()
    cfg.update({k: v for k, v in fields.items() if v is not None})
    save_config(cfg.get("api_key", ""), cfg.get("base_url", ""), cfg.get("model", ""))
    return cfg

def mask_key(key) -> str:
    if not key:
        return "(not set)"
    return "****" + key[-4:] if len(key) > 8 else "****"

def check_base_url(url: str) -> str | None:
    """Return a problem description, or None if the URL looks usable."""
    if not (url.startswith("http://") or url.startswith("https://")):
        return "The URL must start with http:// or https://"
    return None

def project_state_dir(workspace: Path) -> Path:
    """Per-project folder: ~/.code-harness/projects/<name>-<hash>/"""
    digest = hashlib.sha256(str(workspace).encode()).hexdigest()[:8]
    return HOME / "projects" / f"{workspace.name or 'root'}-{digest}"

def workspace_problem(workspace: Path) -> str | None:
    """Return the reason this folder must not be a workspace, or None if it is fine."""
    workspace = Path(workspace).resolve()
    home = Path.home().resolve()
    state = HOME.resolve()
    if home.is_relative_to(workspace):
        return f"{workspace} is your home folder or contains it. Choose a project folder."
    if state.is_relative_to(workspace) or workspace.is_relative_to(state):
        return f"{workspace} overlaps harness's settings folder {state}. Choose a project folder."
    return None

def resolve(workspace: Path, model=None, base_url=None) -> dict:
    """Merge CLI flags > environment variables > config file."""
    saved = load_config()
    return {
        "api_key": os.environ.get("HARNESS_API_KEY") or saved.get("api_key"),
        "base_url": base_url or os.environ.get("HARNESS_BASE_URL") or saved.get("base_url"),
        "model": model or os.environ.get("HARNESS_MODEL") or saved.get("model"),
    }

def apply_env(workspace: Path, cfg: dict) -> None:
    """Set the environment variables the rest of the code reads at import time.

    MUST run before importing code_harness.main (or anything that imports config).
    """
    state = project_state_dir(workspace)
    values = {
        "HARNESS_API_KEY": cfg["api_key"],
        "HARNESS_BASE_URL": cfg["base_url"],
        "HARNESS_MODEL": cfg["model"],
        "HARNESS_WORKSPACE": str(workspace),
        "HARNESS_MEMORY_DIR": str(state / "memory"),
        "HARNESS_TODOS_DIR": str(state / "todos"),
        "HARNESS_TOOL_RESULTS_DIR": str(state / "tool_results"),
        "HARNESS_TRANSCRIPT_DIR": str(state / "transcripts"),
        "HARNESS_SKILL_DIR": str(HOME / "skills"),
    }
    for key, value in values.items():
        os.environ[key] = value
    for key in ("HARNESS_MEMORY_DIR", "HARNESS_TODOS_DIR", "HARNESS_TOOL_RESULTS_DIR", "HARNESS_TRANSCRIPT_DIR"):
        Path(values[key]).mkdir(parents=True, exist_ok=True)
