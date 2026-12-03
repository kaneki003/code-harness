"""Settings read at call time from the environment."""
import os
from pathlib import Path

from openai import OpenAI

TEST_DIR = Path(os.getenv("TEST_DIR")).resolve()

_cache = {"key": None, "client": None}

def get_client():
    """Return an OpenAI client for the CURRENT API_KEY and BASE_URL (rebuilt if they changed)."""
    key = (os.getenv("API_KEY"), os.getenv("BASE_URL"))
    if _cache["key"] != key:
        _cache["client"] = OpenAI(base_url=key[1], api_key=key[0], max_retries=5, timeout=120)
        _cache["key"] = key
    return _cache["client"]


def __getattr__(name):
    if name in ("API_KEY", "MODEL", "BASE_URL"):
        return os.getenv(name)
    if name == "client":
        return get_client()
    raise AttributeError(f"module 'code_harness.config' has no attribute {name!r}")