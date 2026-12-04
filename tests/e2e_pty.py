"""End-to-end smoke test of the installed `harness` command. Run: python tests/e2e_pty.py"""
import os, shutil, subprocess, sys, tempfile, time
import pexpect
tmp = tempfile.mkdtemp(); proj = os.path.join(tmp, "proj"); os.mkdir(proj)
env = dict(os.environ, HARNESS_HOME=os.path.join(tmp, "home"), TERM="xterm", HARNESS_AUTO_APPROVE="1")
for k in ("HARNESS_API_KEY", "HARNESS_MODEL", "HARNESS_BASE_URL"): env.pop(k, None)
server = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(__file__), "fake_server.py"), "8765"])
time.sleep(1)
try:
    c = pexpect.spawn("harness", ["--workspace", proj], env=env, encoding="utf-8", timeout=30)
    c.expect("Provider base URL"); c.sendline("http://127.0.0.1:8765/v1")
    c.expect("Model name"); c.sendline("fake-model")
    c.expect("API key"); c.sendline("sk-secret-abcdefghij")
    c.expect("harness>"); c.sendline("make hello.txt")
    c.expect("All done"); c.expect("took"); c.expect("harness>")
    assert open(os.path.join(proj, "hello.txt")).read() == "hi", "file not written"
    c.sendline("/help"); c.expect("Ctrl\\+C"); c.expect("harness>")
    c.sendcontrol("d"); c.expect(pexpect.EOF)
    cfg = os.path.join(tmp, "home", "config.toml")
    assert oct(os.stat(cfg).st_mode & 0o777) == "0o600", "config not private"
    assert os.listdir(proj) == ["hello.txt"], os.listdir(proj)   # no clutter in the project
    print("E2E OK")
finally:
    server.kill(); shutil.rmtree(tmp, ignore_errors=True)
