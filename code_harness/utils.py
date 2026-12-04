import os
from pathlib import Path
from code_harness.config import WORKSPACE_DIR


class ProtectedPathError(ValueError):
    """The path is inside the workspace but harness refuses to touch it."""


def safe_path(p: str, write: bool = False) -> Path:
    path = (WORKSPACE_DIR / p).resolve()
    if not path.is_relative_to(WORKSPACE_DIR):
        raise ValueError(f"Path escapes test directory: {p}")
    if path.name.startswith(".env") and path.name != ".env.example":
        raise ProtectedPathError(f"Refusing to touch a secrets file: {p}")
    if write and ".git" in path.relative_to(WORKSPACE_DIR).parts:
        raise ProtectedPathError(f"Refusing to modify .git: {p}")
    return path