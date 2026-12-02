from code_harness import ui

def log_hook(tool):
    """PreToolUse: show what the agent is about to do."""
    ui.tool_line(tool.name, tool.arguments)
