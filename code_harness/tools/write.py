from code_harness.utils import safe_path

def run_write(path: str, content: str) -> str:
    try:
        file_path = safe_path(path, write=True)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content)
        return f"Wrote {len(content)} to {file_path}"
    except Exception as e:
        return f"Error: {e}"