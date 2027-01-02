import importlib, os, sys
from pathlib import Path
import pytest

@pytest.fixture
def harness(tmp_path, monkeypatch):
    """Fresh harness bound to a temp workspace. Returns (main_module, workspace)."""
    ws = tmp_path / "ws"; ws.mkdir()
    monkeypatch.setenv("HARNESS_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HARNESS_AUTO_APPROVE", "1")
    monkeypatch.setenv("HARNESS_STREAM", "0")
    monkeypatch.setenv("HARNESS_MEMORY", "0")
    for name in [m for m in sys.modules if m == "code_harness" or m.startswith("code_harness.")]:
        del sys.modules[name]
    from code_harness import settings
    settings.apply_env(ws, {"api_key": "sk-test-123456", "base_url": "http://x", "model": "m"})
    import code_harness.main as main
    from code_harness.concurrency.memory_worker import shutdown_memory_workers
    yield main, ws
    shutdown_memory_workers()
