from .background_task import start_background_task
from .execute_task import execute_task

def is_slow_operation(tool_name:str, tool_input: dict) -> bool:
    """Fallback heuristic: commands likely to take > 30s."""
    if tool_name != "bash":
        return False
    cmd = tool_input.get("command", "").lower()
    slow_keywords = ["install", "build", "test", "deploy", "compile",
                     "docker build", "pip install", "npm install",
                     "cargo build", "pytest", "make"]
    return any(kw in cmd for kw in slow_keywords)

def should_run_background(tool_name: str, tool_input: dict) -> bool:
    """Model explicit request takes priority; fallback to heuristic."""
    if "run_in_background" in tool_input:
        return tool_input["run_in_background"] is True
    return is_slow_operation(tool_name, tool_input)

def start_task(tool_call) -> str:
    import json
    block = tool_call.function
    tool_call_id = tool_call.id
    tool_name = block.name
    tool_input = json.loads(block.arguments)
    if should_run_background(tool_name, tool_input):
        bg_id = start_background_task(block, tool_call_id)
        return (f"[Background task {bg_id} started] "
                f"Result will be available when complete.")
    else:
        return execute_task(block, tool_call_id)
