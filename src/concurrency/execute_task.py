from tools.tool_registry import TOOLS, TOOL_HANDLERS
from hooks.hooks_registry import trigger_hook

def execute_task(block, tool_call_id) -> str:
    import json
    tool_name = block.name
    tool_input = json.loads(block.arguments)
    try:
        tool_input.pop("run_in_background", None)
        handler = TOOL_HANDLERS.get(tool_name)
        if not callable(handler):
            output = f"Tool '{tool_name} is not available"
        else:
            permission_denied = trigger_hook("PreToolUse", block)

            if permission_denied:
                output = "Permission Denied"
            else:
                output = handler(**tool_input)
                trigger_hook("PostToolUse", block, output)
        return output
    except Exception as error:
        return f"Tool '{tool_name}' failed: {type(error).__name__}: {error}"
