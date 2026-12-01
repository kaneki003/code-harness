import os
from dotenv import load_dotenv
from pathlib import Path
from typing import Optional
load_dotenv()

DENY_LIST = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]

def check_deny_list(command: str) -> Optional[str]:
    for pattern in DENY_LIST:
        if pattern in command:
            return f"Command rejected: {pattern} is in deny list."
    return None

TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

PERMISSION_LIST = [
    {
        "tools": ["write", "edit"],
        "check": lambda args: not ((TEST_DIR / args.get("path","")).resolve().is_relative_to(TEST_DIR)),
        "message": "Writing outside work directory"
    },
    {
        "tools": ["bash"],
        "check": lambda args: any (kw in args.get("command","") for kw in ["rm ", "> /etc/", "chmod 777", "cp", "cat", "tee", "unlink"]),
        "message": "Potentially destructive command"
    }
]

def check_rules(tool_name: str, args: dict) -> Optional[str]:
    for rule in PERMISSION_LIST:
        if tool_name in rule["tools"] and rule["check"](args):
            return rule["message"]
    return None

def ask_user(tool_name: str, args: dict, reason: str) -> bool:
    print(f"\n\033[33m⚠  {reason}\033[0m")
    print(f"   Tool: {tool_name}({args})")
    choice = input("   Allow? [y/N] ").strip().lower()
    return choice in ("y", "yes")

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
    return None