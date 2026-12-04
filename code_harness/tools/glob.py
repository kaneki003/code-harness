import os
from pathlib import Path
import glob as g
from code_harness.config import WORKSPACE_DIR

def run_glob(pattern: str) -> str:
    try:
        result = []
        search_pattern = str(WORKSPACE_DIR / pattern)
        for match in g.glob(search_pattern, recursive=True):
            match_path = Path(match).resolve()
            if match_path.is_relative_to(WORKSPACE_DIR):
                result.append(str(match_path.relative_to(WORKSPACE_DIR)))
        return "\n".join(result) if result else f"(no matches found)"
    except Exception as e:
        return f"Error: {e}"