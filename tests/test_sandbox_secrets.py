import pytest

from code_harness import sandbox as sb


def _sandbox_works():
    try:
        sb.check_available.cache_clear()
        sb.check_available()
        return True
    except sb.SandboxUnavailable:
        return False


needs_sandbox = pytest.mark.skipif(not _sandbox_works(), reason="OS sandbox cannot start here")


@pytest.fixture
def ws(tmp_path):
    w = (tmp_path / "ws").resolve()
    (w / "sub").mkdir(parents=True)
    (w / ".git").mkdir()
    (w / ".git" / "config").write_text("original")
    (w / ".env").write_text("TOP=SECRET1")
    (w / "sub" / ".env.local").write_text("NESTED=SECRET2")
    (w / ".env.example").write_text("EXAMPLE=ok")
    return w


def test_secret_files_finds_env_but_not_example(ws):
    names = sorted(p.name for p in sb.secret_files(ws))
    assert names == [".env", ".env.local"]


def test_seatbelt_profile_protects_git_and_env(ws, tmp_path):
    profile = sb.build_seatbelt_profile(ws, tmp_path, "/Users/someone")
    assert f'(deny file-write* (subpath "{ws / ".git"}"))' in profile
    assert f'(deny file-read* file-write* (literal "{ws / ".env"}"))' in profile
    assert profile.index("(allow file-read* file-write* (subpath") < profile.index("(deny file-write* (subpath")


@needs_sandbox
def test_env_files_read_as_empty(ws):
    out = sb.run_sandboxed("cat .env sub/.env.local; cat .env.example", ws, timeout=20).stdout
    assert "SECRET1" not in out and "SECRET2" not in out
    assert "EXAMPLE=ok" in out


@needs_sandbox
def test_git_directory_is_read_only(ws):
    r = sb.run_sandboxed("echo changed > .git/config", ws, timeout=20)
    assert r.returncode != 0
    assert (ws / ".git" / "config").read_text() == "original"