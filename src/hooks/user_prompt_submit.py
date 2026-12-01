import os
from dotenv import load_dotenv
from pathlib import Path
from typing import Optional
load_dotenv()

TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

def context_inject_hook(query: str):
    """Inject current working directory info into every prompt."""
    print(f"\033[90m[HOOK] UserPromptSubmit: working in {TEST_DIR}\033[0m")
    return None