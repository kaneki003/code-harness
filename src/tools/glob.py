import os
from pathlib import Path
from dotenv import load_dotenv
import glob as g

load_dotenv()
TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

def run_glob(pattern: str) -> str:
    try:
        result = []
        search_pattern = str(TEST_DIR / pattern)
        for match in g.glob(search_pattern, recursive=True):
            match_path = Path(match).resolve()
            if match_path.is_relative_to(TEST_DIR):
                result.append(str(match_path.relative_to(TEST_DIR)))
        return "\n".join(result) if result else f"(no matches found)"
    except Exception as e:
        return f"Error: {e}"