from utils import safe_path
from typing import Optional

def run_read(path: str, limit: Optional[int] = None) -> str:
    try:
        lines = safe_path(path).read_text().splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"Line reading limit reached...{len(lines)}-{limit} extra lines"]
        return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"