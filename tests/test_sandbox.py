import os, shutil, subprocess, sys, time, pytest

from code_harness import sandbox as _sb

def _sandbox_works():
    try:
        _sb.check_available.cache_clear()
        _sb.check_available()
        return True
    except _sb.SandboxUnavailable:
        return False

works = pytest.mark.skipif(not _sandbox_works(), reason="OS sandbox missing or cannot start here")

# ---- pure tests: run on every OS, need no sandbox -----------------------------------

def test_seatbelt_profile_text(tmp_path):
    ws = tmp_path / "my ws"; ws.mkdir()
    tmp = tmp_path / "tmp"; tmp.mkdir()
    p = _sb.build_seatbelt_profile(ws, tmp, "/Users/someone")
    assert p.startswith("(version 1)\n(deny default)")
    assert f'(allow file-read* file-write* (subpath "{ws}"))' in p
    assert '(deny file-read* (subpath "/Users/someone"))' in p
    assert "(deny network*)" in p and "(allow network*)" not in p
    # order matters: the deny for home must come BEFORE the workspace allow
    assert p.index('(deny file-read* (subpath "/Users/someone"))') < p.index(f'(subpath "{ws}")')
    assert "(allow network*)" in _sb.build_seatbelt_profile(ws, tmp, "/Users/x", allow_network=True)

def test_seatbelt_profile_escapes_quotes(tmp_path):
    p = _sb.build_seatbelt_profile(tmp_path, tmp_path, '/Users/a"b')
    assert '/Users/a\\"b' in p

def test_seatbelt_profile_extra_read(tmp_path):
    p = _sb.build_seatbelt_profile(tmp_path, tmp_path, "/Users/x", extra_read=["/Users/x/.pyenv"])
    assert '(allow file-read* (subpath "/Users/x/.pyenv"))' in p

# ---- real sandbox tests: macOS (Seatbelt) or Linux (bwrap) --------------------------

@pytest.fixture
def bash(harness, tmp_path):
    main, ws = harness
    from code_harness.tools.bash import run_bash
    return run_bash, ws, tmp_path

@works
def test_runs_in_workspace(bash):
    run, ws, _ = bash
    assert os.path.realpath(run("pwd")) == os.path.realpath(ws)
    run("echo hi > a.txt")
    assert (ws / "a.txt").read_text().strip() == "hi"

@works
def test_cannot_write_outside_workspace(bash):
    run, ws, tmp = bash
    run(f"echo x > {tmp}/outside.txt; echo rc=$?")
    assert not (tmp / "outside.txt").exists()

@works
def test_cannot_read_home_secrets(bash):
    run, ws, tmp = bash
    secret = os.path.join(os.path.expanduser("~"), ".code-harness-test-secret")
    with open(secret, "w") as f:
        f.write("TOPSECRET")
    try:
        assert "TOPSECRET" not in run(f"cat {secret}")
    finally:
        os.remove(secret)

@works
def test_no_api_key_in_env(bash):
    run, *_ = bash
    out = run("env; cat /proc/self/environ 2>/dev/null | tr '\\0' '\\n'")
    assert "sk-test-123456" not in out and "HARNESS_API_KEY" not in out

@works
def test_network_is_off(bash):
    run, *_ = bash
    out = run("(exec 3<>/dev/tcp/1.1.1.1/53) 2>&1; echo rc=$?")
    assert "rc=0" not in out
    assert any(w in out for w in ("not permitted", "unreachable", "Network")), out   # denied for the RIGHT reason

@works
def test_timeout_kills_children(bash, monkeypatch):
    run, ws, _ = bash
    orig = _sb.run_sandboxed
    import code_harness.tools.bash as bash_mod
    monkeypatch.setattr(bash_mod, "run_sandboxed",
                        lambda c, w, timeout=120, allow_network=False: orig(c, w, timeout=2, allow_network=allow_network))
    token = f"31.{os.getpid()}{int(time.time()) % 1000}"        # unique per run: no other process can match it
    assert "too long" in run(f"sleep {token} & sleep {token}")
    left = "?"
    for _ in range(30):                      # processes need a moment to finish dying
        left = subprocess.run(["pgrep", "-f", f"sleep {token}"], capture_output=True, text=True).stdout.strip()
        if not left:
            break
        time.sleep(0.1)
    assert left == "", f"leftover processes: {left}"

def test_fails_closed_without_sandbox(bash, monkeypatch):
    run, *_ = bash
    _sb.check_available.cache_clear()
    monkeypatch.setattr(_sb.shutil, "which", lambda name: None)
    out = run("echo should-not-run")
    _sb.check_available.cache_clear()
    assert "sandbox unavailable" in out
