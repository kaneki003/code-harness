def test_env_file_is_protected(harness):
    main, ws = harness
    from code_harness.tools.read import run_read
    from code_harness.tools.write import run_write
    (ws / ".env").write_text("SECRET=1")
    (ws / ".env.example").write_text("EXAMPLE=1")
    assert "Refusing" in run_read(".env") and "SECRET" not in run_read(".env")
    assert "EXAMPLE" in run_read(".env.example")
    assert "Refusing" in run_write(".env", "x")
    assert (ws / ".env").read_text() == "SECRET=1"


def test_git_cannot_be_written_but_can_be_read(harness):
    main, ws = harness
    from code_harness.tools.edit import run_edit
    from code_harness.tools.read import run_read
    from code_harness.tools.write import run_write
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("original")
    assert "original" in run_read(".git/config")
    assert "Refusing" in run_write(".git/config", "changed")
    assert "Refusing" in run_edit(".git/config", "original", "changed")
    assert (ws / ".git" / "config").read_text() == "original"


def test_link_to_env_is_refused(harness):
    main, ws = harness
    from code_harness.tools.read import run_read
    (ws / ".env").write_text("SECRET=1")
    (ws / "innocent.txt").symlink_to(ws / ".env")
    assert "SECRET" not in run_read("innocent.txt")