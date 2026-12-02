from code_harness.utils import ProtectedPathError, safe_path
from code_harness.context_management.pre_processing import tool_result_path
from typing import Optional


def _readable_path(path: str):
    try:
        return safe_path(path)
    except ProtectedPathError:
        raise
    except ValueError:
        return tool_result_path(path)


def run_read(
    path: str,
    limit: Optional[int] = None,
    start_line: int = 1,
    start_char: int = 0,
    char_limit: Optional[int] = None,
) -> str:
    try:
        if start_line < 1:
            raise ValueError("start_line must be at least 1")
        if start_char < 0:
            raise ValueError("start_char cannot be negative")
        if char_limit is not None and char_limit < 0:
            raise ValueError("char_limit cannot be negative")

        lines = _readable_path(path).read_text(encoding="utf-8").splitlines()
        start_index = start_line - 1
        end_index = start_index + limit if limit else len(lines)
        selected = "\n".join(lines[start_index:end_index])
        if limit and end_index < len(lines):
            selected += f"\nLine reading limit reached...{len(lines) - end_index} extra lines"
        if start_char or char_limit is not None:
            end_char = start_char + char_limit if char_limit is not None else None
            selected = selected[start_char:end_char]
        return selected
    except Exception as e:
        return f"Error: {e}"