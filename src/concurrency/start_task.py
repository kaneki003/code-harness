from .background_task import start_background_task
from .execute_task import execute_task

def should_run_background(_tool_name: str, tool_input: dict) -> bool:
    """Run in the background only when explicitly requested."""
    return tool_input.get("run_in_background") is True

def start_task(tool_call, allowed_tools=None, foreground_only=False) -> str:
    import json

    block = tool_call.function
    tool_call_id = tool_call.id
    tool_name = block.name
    if allowed_tools is not None and tool_name not in allowed_tools:
        return f"Tool '{tool_name}' is not available"
    try:
        tool_input = json.loads(block.arguments)
    except (json.JSONDecodeError, TypeError) as error:
        return f"Tool '{tool_name}' failed: invalid JSON arguments: {error}"
    if not isinstance(tool_input, dict):
        return f"Tool '{tool_name}' failed: arguments must be a JSON object"

    if not foreground_only and should_run_background(tool_name, tool_input):
        bg_id = start_background_task(block, tool_call_id, tool_input)
        return (f"[Background task {bg_id} started] "
                f"Result will be available when complete.")
    else:
        return execute_task(block, tool_call_id, tool_input)
