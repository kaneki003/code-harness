"""Run shell commands inside an OS sandbox.

macOS: Seatbelt (`sandbox-exec`).      Linux: bubblewrap (`bwrap`).

Rules (both platforms): no network, writes only in the workspace and a private
temp folder, the user's home folder is unreadable, the environment is empty (no API key).
Fail closed: if the sandbox cannot start, commands are NOT run.
"""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

SAFE_PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
MAC_PATH = "/opt/homebrew/bin:/opt/homebrew/sbin:" + SAFE_PATH

class SandboxUnavailable(RuntimeError):
    pass

def backend() -> str:
    if sys.platform == "darwin":
        return "seatbelt"
    if sys.platform.startswith("linux"):
        return "bwrap"
    raise SandboxUnavailable(
        f"no sandbox for platform '{sys.platform}'. Supported: macOS, Linux (Windows: use WSL2).")

_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}

def secret_files(workspace, limit: int = 2000) -> list[Path]:
    """`.env*` files (not `.env.example`) inside the workspace. Only files that exist
    when a command starts are found, and at most `limit` files are examined."""
    found, seen = [], 0
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in files:
            seen += 1
            if seen > limit:
                return found
            if name.startswith(".env") and name != ".env.example":
                found.append(Path(root) / name)
    return found

# ---------------------------------------------------------------- macOS (Seatbelt)

def _sbpl(path) -> str:
    """Quote a path for a Seatbelt profile."""
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'

def _variants(path) -> list[str]:
    """A path and its real path. On macOS /tmp and /var are symlinks, and Seatbelt
    matches the REAL path (/private/tmp, /private/var), so we list both."""
    p = Path(path)
    out = [str(p)]
    real = str(p.resolve())
    if real not in out:
        out.append(real)
    return out

def build_seatbelt_profile(workspace, tmpdir, home, extra_read=(), allow_network=False) -> str:
    """Return the Seatbelt profile text. Pure function (testable on any OS).

    Rule order matters: in Seatbelt the LAST matching rule wins. So we
    allow reads broadly, THEN deny the home folder, THEN re-allow the workspace.
    """
    lines = ["(version 1)", "(deny default)", '(import "system.sb")',
             "(allow process-fork)", "(allow process-exec*)",
             "(allow signal (target same-sandbox))", "(allow sysctl-read)",
             "(allow file-read*)"]
    for hp in _variants(home) + ["/Users"]:                   # hide the user's files
        lines.append(f"(deny file-read* (subpath {_sbpl(hp)}))")
    lines.append("(allow file-read-metadata)")               # lets cd/stat walk through parent folders
    for ws in _variants(workspace):
        lines.append(f"(allow file-read* file-write* (subpath {_sbpl(ws)}))")
    # The LAST matching rule wins, so these deny rules must stay after the allow rule above.
    for ws in _variants(workspace):
        if (Path(ws) / ".git").is_dir():
            lines.append(f"(deny file-write* (subpath {_sbpl(Path(ws) / '.git')}))")
    for secret in secret_files(workspace):
        for variant in _variants(secret):
            lines.append(f"(deny file-read* file-write* (literal {_sbpl(variant)}))")
    for t in _variants(tmpdir):
        lines.append(f"(allow file-read* file-write* (subpath {_sbpl(t)}))")
    for extra in extra_read:
        for e in _variants(extra):
            lines.append(f"(allow file-read* (subpath {_sbpl(e)}))")
    lines.append('(allow file-write* (literal "/dev/null"))')
    lines.append("(allow network*)" if allow_network else "(deny network*)")
    if os.environ.get("HARNESS_SEATBELT_MACH_LOOKUP") == "1":   # troubleshooting switch (weakens isolation)
        lines.append("(allow mach-lookup)")
    return "\n".join(lines) + "\n"

def _extra_read_paths() -> list[str]:
    raw = os.environ.get("HARNESS_READ_PATHS", "")
    return [p for p in raw.split(":") if p]

def _seatbelt_argv(command, workspace, tmpdir, allow_network):
    profile = build_seatbelt_profile(workspace, tmpdir, Path.home(), _extra_read_paths(), allow_network)
    if os.environ.get("HARNESS_SANDBOX_DEBUG") == "1":
        print(profile, file=sys.stderr)
    env = {"PATH": MAC_PATH, "HOME": str(tmpdir), "TMPDIR": str(tmpdir),
           "LANG": "en_US.UTF-8", "TERM": "dumb"}
    return ["sandbox-exec", "-p", profile, "/bin/bash", "-c", command], env

# ---------------------------------------------------------------- Linux (bubblewrap)

def _bwrap_base_args(workspace: Path, allow_network: bool) -> list[str]:
    args = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/tmp", "--tmpfs", "/home", "--tmpfs", "/root",
            "--tmpfs", "/mnt", "--tmpfs", "/media"]
    real_home = Path(os.path.expanduser("~"))
    if str(real_home) not in ("/", "/home", "/root"):
        args += ["--tmpfs", str(real_home)]
    args += ["--bind", str(workspace), str(workspace)]     # AFTER the tmpfs lines so it stays visible
    git_dir = Path(workspace) / ".git"
    if git_dir.is_dir():
        args += ["--ro-bind", str(git_dir), str(git_dir)]  # commands cannot change git history
    for secret in secret_files(workspace):
        args += ["--ro-bind", "/dev/null", str(secret)]    # .env files read as empty
    args += ["--unshare-pid", "--unshare-ipc", "--unshare-uts", "--die-with-parent", "--new-session"]
    if not allow_network:
        args.append("--unshare-net")
    args += ["--clearenv", "--setenv", "PATH", SAFE_PATH, "--setenv", "HOME", "/tmp",
             "--setenv", "LANG", "C.UTF-8", "--setenv", "TERM", "dumb", "--chdir", str(workspace)]
    return args

def _bwrap_argv(command, workspace, allow_network):
    return _bwrap_base_args(workspace, allow_network) + ["bash", "-c", command], None

# ---------------------------------------------------------------- shared

@lru_cache(maxsize=1)
def check_available() -> None:
    """Raise SandboxUnavailable with a human-readable reason, else return None."""
    which = backend()
    if which == "seatbelt":
        if not shutil.which("sandbox-exec"):
            raise SandboxUnavailable("`sandbox-exec` not found (it ships with macOS in /usr/bin).")
        tmp = tempfile.mkdtemp(prefix="harness-check-")
        try:
            argv, env = _seatbelt_argv("true", Path(tmp), Path(tmp), False)
            r = subprocess.run(argv, capture_output=True, env=env, timeout=10)
        except Exception as e:
            raise SandboxUnavailable(f"sandbox self-test failed: {e}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        if r.returncode != 0:
            raise SandboxUnavailable(
                "sandbox-exec cannot start (if harness is running INSIDE another sandbox, "
                "such as another coding agent's terminal, nested sandboxes are refused): "
                + r.stderr.decode(errors="replace").strip()[:300])
        return
    if not shutil.which("bwrap"):
        raise SandboxUnavailable(
            "bubblewrap (bwrap) is not installed. `sudo apt install bubblewrap` (Debian/Ubuntu) "
            "or `sudo dnf install bubblewrap` (Fedora).")
    try:
        r = subprocess.run(_bwrap_base_args(Path("/tmp"), False) + ["true"], capture_output=True, timeout=10)
    except Exception as e:
        raise SandboxUnavailable(f"sandbox self-test failed: {e}")
    if r.returncode != 0:
        raise SandboxUnavailable("bubblewrap is installed but cannot start (user namespaces may be "
                                 "disabled): " + r.stderr.decode(errors="replace").strip()[:300])

_LIVE: set = set()          # process-group ids of commands that are running right now

def kill_all() -> None:
    """Kill every sandboxed command that is still running."""
    for pid in list(_LIVE):
        try:
            os.killpg(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    _LIVE.clear()

def _run_killing_group(argv, env, timeout, cwd):
    """Run argv; on timeout or Ctrl+C kill the WHOLE process group, not just the top process."""
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            stdin=subprocess.DEVNULL,
                            env=env, cwd=str(cwd), start_new_session=True)
    _LIVE.add(proc.pid)
    try:
        out, err = proc.communicate(timeout=timeout)
    except BaseException:                       # TimeoutExpired, KeyboardInterrupt, anything
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        raise
    finally:
        _LIVE.discard(proc.pid)
    return subprocess.CompletedProcess(argv, proc.returncode, out, err)

def run_sandboxed(command: str, workspace: Path, timeout: int = 120, allow_network: bool = False):
    """Run `command` with bash -c inside the sandbox. Returns subprocess.CompletedProcess."""
    check_available()
    workspace = Path(workspace)
    if backend() == "seatbelt":
        tmpdir = Path(tempfile.mkdtemp(prefix="harness-tmp-")).resolve()
        try:
            argv, env = _seatbelt_argv(command, workspace, tmpdir, allow_network)
            return _run_killing_group(argv, env, timeout, workspace)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    argv, env = _bwrap_argv(command, workspace, allow_network)
    return _run_killing_group(argv, env, timeout, workspace)
