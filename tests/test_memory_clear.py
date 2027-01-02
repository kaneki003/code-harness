def _seed(ws_home):
    import os
    from pathlib import Path
    mem = Path(os.environ["HARNESS_MEMORY_DIR"]); mem.mkdir(parents=True, exist_ok=True)
    (mem / "a.md").write_text("x")
    return mem


def test_clear_cancelled(harness, monkeypatch):
    main, ws = harness
    from code_harness import ui
    mem = _seed(ws)
    monkeypatch.setattr(ui, "confirm", lambda *a, **k: False)
    main._handle_slash("/memory clear", [])
    assert (mem / "a.md").exists()


def test_clear_confirmed(harness, monkeypatch):
    main, ws = harness
    from code_harness import ui
    from code_harness.memory.memory_registry import build_registry, list_registry
    mem = _seed(ws)
    build_registry()
    assert list_registry()
    monkeypatch.setattr(ui, "confirm", lambda *a, **k: True)
    main._handle_slash("/memory clear", [])
    assert not (mem / "a.md").exists()
    assert not list_registry()


def test_new_clears_history(harness):
    main, ws = harness
    h = [{"role": "user", "content": "x"}]
    main._handle_slash("/new", h)
    assert h == []
