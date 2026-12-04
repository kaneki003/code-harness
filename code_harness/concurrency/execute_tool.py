import time

from code_harness.hooks.hooks_registry import trigger_hook
from code_harness.context_management.pre_processing import limit_tool_output
from code_harness.tracing import log_tool_result

def execute_tool_call(block, tool_call_id, tool_input: dict) -> str:
    from code_harness.tools.tool_registry import TOOL_HANDLERS

    tool_name = block.name
    started_at = time.perf_counter()
    error_message = None
    try:
        tool_input = dict(tool_input)
        tool_input.pop("run_in_background", None)
        handler = TOOL_HANDLERS.get(tool_name)
        if not callable(handler):
            output = f"Tool '{tool_name} is not available"
            error_message = output
        else:
            permission_denied = trigger_hook("PreToolUse", block)

            if permission_denied:
                output = "Permission Denied"
                error_message = output
            else:
                output = handler(**tool_input)
                trigger_hook("PostToolUse", block, output)
                error_message = None
        result = limit_tool_output(output, tool_call_id)
    except Exception as caught:
        result = f"Tool '{tool_name}' failed: {type(caught).__name__}: {caught}"
        output = result
        error_message = result
    log_tool_result(
        tool_name,
        time.perf_counter() - started_at,
        output,
        error=error_message,
    )
    return result
