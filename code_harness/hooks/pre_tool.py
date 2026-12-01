def log_hook(tool):
    """PreToolUse: logs tool being used"""
    print(f"[HOOK] {tool.name}(...)")