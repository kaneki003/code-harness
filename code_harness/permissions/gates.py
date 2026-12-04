import os
from pathlib import Path
from typing import Optional

from code_harness.config import WORKSPACE_DIR

DENY_LIST = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]

def check_deny_list(command: str) -> Optional[str]:
    for pattern in DENY_LIST:
        if pattern in command:
            return f"Command rejected: {pattern} is in deny list."
    return None

PERMISSION_LIST = [
    {
        "tools": ["write", "edit"],
        "check": lambda args: not ((WORKSPACE_DIR / args.get("path","")).resolve().is_relative_to(WORKSPACE_DIR)),
        "message": "Writing outside work directory"
    },
    {
        "tools": ["bash"],
        "check": lambda args: any (kw in args.get("command","") for kw in ["rm ", "> /etc/", "chmod 777", "unlink"]),
        "message": "Potentially destructive command"
    }
]

def check_rules(tool_name: str, args: dict) -> Optional[str]:
    for rule in PERMISSION_LIST:
        if tool_name in rule["tools"] and rule["check"](args):
            return rule["message"]
    return None

def ask_user(tool_name: str, args: dict, reason: str) -> bool:
    from code_harness import ui
    return ui.confirm(reason, tool_name, args)

_SESSION_ALWAYS = {"on": False}

def approve_change(tool_name: str, args: dict) -> bool:
    import threading
    if os.getenv("HARNESS_AUTO_APPROVE") == "1" or _SESSION_ALWAYS["on"]:
        return True
    if threading.current_thread() is not threading.main_thread():
        return False                      # a background thread cannot ask the user
    from code_harness import ui
    from code_harness.utils import safe_path
    try:
        path = safe_path(args.get("path", ""), write=True)
    except ValueError:
        return True                       # the tool itself refuses with a clear message
    try:
        old = path.read_text() if path.exists() else ""
    except Exception:
        old = ""
    if tool_name == "write":
        new = args.get("content", "")
    else:
        new = old.replace(args.get("old_text", ""), args.get("new_text", ""), 1)
    answer = ui.confirm_change(args.get("path", ""), old, new)
    if answer == "a":
        _SESSION_ALWAYS["on"] = True
    return answer in ("y", "a")

def check_permission(tool) -> Optional[str]:
    tool_name = tool.name
    import json
    
    args = json.loads(tool.arguments)
    if(tool_name == "bash"):
        if check_deny_list(args.get("command","")):
            return "Deny list content found in the command"
    reason = check_rules(tool_name, args)
    if reason and not ask_user(tool_name, args, reason):
        return "Permission denied by the user"
    if tool_name in ("write", "edit") and not reason and not approve_change(tool_name, args):
        return "Permission denied by the user"
    return None
