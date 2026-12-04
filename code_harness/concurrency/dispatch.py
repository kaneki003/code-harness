import time
from .background_task import start_background_task
from .execute_tool import execute_tool_call
from code_harness.tracing import log_event, log_tool_result

def should_run_background(tool_input: dict) -> bool:
    """Run in the background only when explicitly requested."""
    return tool_input.get("run_in_background") is True

def dispatch_tool_call(
    tool_call,
    allowed_tools=None,
    foreground_only=False,
    agent="main",
) -> str:
    import json

    started_at = time.perf_counter()
    block = tool_call.function
    tool_call_id = tool_call.id
    tool_name = block.name
    log_event(
        "tool_call",
        agent=agent,
        name=tool_name,
        arguments=block.arguments,
    )

    def failed_result(output):
        log_tool_result(
            tool_name,
            time.perf_counter() - started_at,
            output,
            error=output,
        )
        return output

    if allowed_tools is not None and tool_name not in allowed_tools:
        return failed_result(f"Tool '{tool_name}' is not available")
    try:
        tool_input = json.loads(block.arguments)
    except (json.JSONDecodeError, TypeError) as error:
        return failed_result(
            f"Tool '{tool_name}' failed: invalid JSON arguments: {error}"
        )
    if not isinstance(tool_input, dict):
        return failed_result(
            f"Tool '{tool_name}' failed: arguments must be a JSON object"
        )

    if not foreground_only and should_run_background(tool_input):
        try:
            bg_id = start_background_task(block, tool_call_id, tool_input)
        except Exception as error:
            output = f"Tool '{tool_name}' failed: {type(error).__name__}: {error}"
            log_tool_result(
                tool_name,
                time.perf_counter() - started_at,
                output,
                error=output,
            )
            raise
        return (f"[Background task {bg_id} started] "
                f"Result will be available when complete.")
    else:
        return execute_tool_call(block, tool_call_id, tool_input)
