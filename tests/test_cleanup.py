import threading
import time
from types import SimpleNamespace

import pytest

from code_harness import sandbox as sb


def _works():
    try:
        sb.check_available.cache_clear()
        sb.check_available()
        return True
    except sb.SandboxUnavailable:
        return False


needs_sandbox = pytest.mark.skipif(not _works(), reason="OS sandbox cannot start here")


@needs_sandbox
def test_command_waiting_for_input_returns_fast(tmp_path):
    t0 = time.time()
    r = sb.run_sandboxed("read x; echo got:[$x]", tmp_path.resolve(), timeout=15)
    assert time.time() - t0 < 10
    assert "got:[]" in r.stdout


@needs_sandbox
def test_kill_all_stops_running_commands(tmp_path):
    t = threading.Thread(target=lambda: sb.run_sandboxed("sleep 60", tmp_path.resolve(), timeout=90))
    t.start()
    for _ in range(50):
        if sb._LIVE:
            break
        time.sleep(0.1)
    assert sb._LIVE
    sb.kill_all()
    t.join(10)
    assert not t.is_alive()
    assert not sb._LIVE


def test_worker_survives_cancel(harness, monkeypatch):
    main, ws = harness
    from code_harness.concurrency import background_task as bt
    gate = threading.Event()
    errors = []
    monkeypatch.setattr(threading, "excepthook", lambda args: errors.append(args))
    monkeypatch.setattr(bt, "execute_tool_call", lambda *a, **k: (gate.wait(5), "done")[1])
    bt.start_background_task(SimpleNamespace(name="x", arguments="{}"), "id1", {})
    bt.cancel_background_tasks()
    gate.set()
    time.sleep(0.4)
    assert errors == []
    assert not bt.has_background_tasks()