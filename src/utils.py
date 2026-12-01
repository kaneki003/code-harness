import os
from dotenv import load_dotenv
from pathlib import Path
load_dotenv()

TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

def safe_path(p: str) -> Path:
    path = (TEST_DIR / p).resolve()

    if not path.is_relative_to(TEST_DIR):
        raise ValueError(f"Path escapes test directory: {p}")
    return path