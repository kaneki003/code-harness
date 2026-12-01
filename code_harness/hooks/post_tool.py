def large_output_hook(tool, output):
    """PostToolUse: warn on large outputs"""
    if len(str(output)) > 100000:
        print(f"\033[33m[HOOK] ⚠ Large output from {tool.name}: {len(str(output))} chars\033[0m")
    return None