"""Settings read at call time from the environment."""
import os
from pathlib import Path

from openai import OpenAI

WORKSPACE_DIR = Path(os.getenv("HARNESS_WORKSPACE")).resolve()

_cache = {"key": None, "client": None}

def get_client():
    """Return an OpenAI client for the CURRENT API_KEY and BASE_URL (rebuilt if they changed)."""
    key = (os.getenv("HARNESS_API_KEY"), os.getenv("HARNESS_BASE_URL"))
    if _cache["key"] != key:
        _cache["client"] = OpenAI(base_url=key[1], api_key=key[0], max_retries=5, timeout=120)
        _cache["key"] = key
    return _cache["client"]


def __getattr__(name):
    env_names = {"API_KEY": "HARNESS_API_KEY", "MODEL": "HARNESS_MODEL", "BASE_URL": "HARNESS_BASE_URL"}
    if name in env_names:
        return os.getenv(env_names[name])
    if name == "client":
        return get_client()
    raise AttributeError(f"module 'code_harness.config' has no attribute {name!r}")