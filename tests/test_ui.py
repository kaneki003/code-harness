from code_harness import ui


def test_brackets_do_not_crash(capsys):
    ui.tool_line("bash", '{"command": "echo [/oops] done"}')
    ui.error("bad [/x] thing")
    ui.info("see [/x]")
    out = capsys.readouterr().out
    assert "[/oops]" in out and "[/x]" in out


def test_control_characters_are_removed(capsys):
    ui.tool_line("bash", '{"command": "echo \\u001b]0;pwned\\u0007"}')
    ui.info("bell \x07 and escape \x1b[31m")
    assert "\x1b" not in capsys.readouterr().out


def test_clean_keeps_normal_text():
    assert ui.strip_controls("a\tb\nc") == "a\tb\nc"
    assert "hello" in ui.clean("hello")