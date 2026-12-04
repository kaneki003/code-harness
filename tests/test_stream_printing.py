from code_harness import ui


def test_text_is_printed_without_markup_or_escape_codes(capsys):
    with ui.StreamPrinter() as p:
        p.text("hello [bold]not markup[/bold] ")
        p.text("\x1b[31mred\x07")
    out = capsys.readouterr().out
    assert "[bold]not markup[/bold]" in out
    assert "\x1b" not in out and "\x07" not in out
    assert ui.last_stream_chars() == p.text_chars > 0


def test_reasoning_hidden_unless_enabled(capsys):
    with ui.StreamPrinter(show_reasoning=False) as p:
        p.reasoning("secret thoughts")
        p.text("answer")
    out = capsys.readouterr().out
    assert "secret thoughts" not in out and "answer" in out
    assert p.reasoning_shown is False


def test_reasoning_shown_when_enabled(capsys):
    with ui.StreamPrinter(show_reasoning=True) as p:
        p.reasoning("idea")
        p.text("answer")
    out = capsys.readouterr().out
    assert "idea" in out and "answer" in out and p.reasoning_shown


def test_nothing_printed_means_zero_chars():
    ui.reset_stream_state()
    with ui.StreamPrinter():
        pass
    assert ui.last_stream_chars() == 0
