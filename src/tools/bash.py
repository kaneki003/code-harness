import os
import subprocess
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command detected"
    try:
        r = subprocess.run(command, shell=True, cwd=TEST_DIR,
                            capture_output=True, text=True, timeout=120)
        out = (r.stdout+r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Execution took too long to respond"
    except (FileNotFoundError, OSError) as e:
        return f"Error: {e}"