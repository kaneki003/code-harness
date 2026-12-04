import os
import subprocess
from pathlib import Path

from code_harness.sandbox import SandboxUnavailable, run_sandboxed
from code_harness.config import WORKSPACE_DIR

def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command detected"
    try:
        r = run_sandboxed(command, WORKSPACE_DIR, timeout=120,
                          allow_network=os.getenv("HARNESS_ALLOW_NETWORK") == "1")
        out = (r.stdout + r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except SandboxUnavailable as e:
        return f"Error: command not run, sandbox unavailable. {e}"
    except subprocess.TimeoutExpired:
        return "Error: Execution took too long to respond"
    except (FileNotFoundError, OSError) as e:
        return f"Error: {e}"
