from hooks.hooks_registry import trigger_hook
from context_management.pre_processing import limit_tool_output

def execute_task(block, tool_call_id, tool_input: dict) -> str:
    from tools.tool_registry import TOOL_HANDLERS

    tool_name = block.name
    try:
        tool_input = dict(tool_input)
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
        return limit_tool_output(output, tool_call_id)
    except Exception as error:
        return f"Tool '{tool_name}' failed: {type(error).__name__}: {error}"
