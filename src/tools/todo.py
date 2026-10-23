CURRENT_TODOS: list[dict] = []

def _normalize_todos(todos):
    if isinstance(todos, str):
        import json
        import ast
        try:
            todos = json.loads(todos)
        except json.JSONDecodeError:
            try:
                todos = ast.literal_eval(todos)
            except (SyntaxError, ValueError):
                return None, "Error: todos must be a list or JSON array string"

        for i, t in enumerate(todos):
                if not isinstance(t, dict):
                    return None, f"Error: todos[{i}] must be an object"
                if "content" not in t or "status" not in t:
                    return None, f"Error: todos[{i}] missing 'content' or 'status'"
                if t["status"] not in ("pending", "in_progress", "completed"):
                    return None, f"Error: todos[{i}] has invalid status '{t['status']}'"
        return todos, None
    return todos, None    

def run_todo_write(todos) -> str:
    global CURRENT_TODOS
    todos, error = _normalize_todos(todos)
    if error:
        return error
    CURRENT_TODOS = todos
    lines = ["\n\033[33m## Current Tasks\033[0m"]
    for t in CURRENT_TODOS:
        icon = {"pending": " ", "in_progress": "\033[36m▸\033[0m", "completed": "\033[32m✓\033[0m"}[t["status"]]
        lines.append(f"  [{icon}] {t['content']}")
    print("\n".join(lines))
    return f"Updated {len(CURRENT_TODOS)} tasks"
