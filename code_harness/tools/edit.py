from code_harness.utils import safe_path

def run_edit(path: str, old_text: str, new_text: str) -> str:
    if not old_text:
        return "Error: old_text cannot be empty"
    try:
        file_path = safe_path(path, write=True)
        text = file_path.read_text()
        matches = 0
        search_from = 0
        while True:
            match_at = text.find(old_text, search_from)
            if match_at == -1:
                break
            matches += 1
            search_from = match_at + 1
        if matches == 0:
            return f"Content is not found in {path}"
        if matches > 1:
            return (
                f"Found {matches} matches in {path}; provide more surrounding "
                "text to identify a unique edit target."
            )
        file_path.write_text(text.replace(old_text,new_text,1))
        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"