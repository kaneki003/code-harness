"""All terminal output/input helpers (rich + prompt_toolkit)."""
import difflib
import json
import os
import re

from rich.console import Console
from rich.markdown import Markdown
from rich.markup import escape
from rich.syntax import Syntax

console = Console()
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")

def strip_controls(text) -> str:
    """Remove terminal control characters (ESC, BEL, ...). Keeps tab and newline."""
    return _CONTROL_CHARS.sub("", str(text))

def clean(text) -> str:
    """Make untrusted text safe for console.print: no control characters, no rich markup."""
    return escape(strip_controls(text))

class _Elapsed:
    """Re-rendered by rich on every refresh, so the seconds count up by themselves."""
    def __init__(self):
        import time
        self.t0 = time.monotonic()

    def __rich__(self):
        import time
        from rich.text import Text
        return Text(f"thinking… {time.monotonic() - self.t0:.0f}s", style="dim")

def thinking():
    """Use as `with ui.thinking():` around a model call."""
    return console.status(_Elapsed(), spinner="dots")

_STREAM = {"last_chars": 0}

def reset_stream_state() -> None:
    _STREAM["last_chars"] = 0

def last_stream_chars() -> int:
    """How many answer characters the most recent model call printed live."""
    return _STREAM["last_chars"]

class StreamPrinter:
    """Use as `with ui.StreamPrinter(show_reasoning) as p:` and pass p.text / p.reasoning as callbacks."""
    def __init__(self, show_reasoning: bool = False):
        self.show_reasoning = show_reasoning
        self.text_chars = 0
        self.reasoning_shown = False
        self._started = False
        self._mode = None
        self._status = console.status(_Elapsed(), spinner="dots")

    def __enter__(self):
        self._status.start()
        return self

    def _begin(self, mode):
        if not self._started:
            self._status.stop()
            self._started = True
        if self._mode is not None and self._mode != mode:
            console.print()                      # new line when switching between reasoning and answer
        self._mode = mode

    def text(self, piece: str) -> None:
        piece = strip_controls(piece)
        if not piece:
            return
        self._begin("text")
        self.text_chars += len(piece)
        console.print(piece, end="", markup=False, highlight=False, soft_wrap=True)

    def reasoning(self, piece: str) -> None:
        piece = strip_controls(piece)
        if not (self.show_reasoning and piece):
            return
        self._begin("reasoning")
        self.reasoning_shown = True
        console.print(piece, end="", style="dim italic", markup=False, highlight=False, soft_wrap=True)

    def __exit__(self, *exc):
        self._status.stop()
        if self._mode is not None:
            console.print()                      # finish the last line
        _STREAM["last_chars"] = self.text_chars
        return False

def reasoning(text: str) -> None:
    console.print(f"[dim italic]💭 {clean(text.strip())}[/dim italic]")

def info(text: str) -> None:
    console.print(f"[dim]{clean(text)}[/dim]")

def error(text: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {clean(text)}")

def tool_line(name: str, arguments: str) -> None:
    """One line per tool call, e.g.  ▸ bash  ls -la"""
    try:
        args = json.loads(arguments)
    except Exception:
        args = {}
    summary = (args.get("command") or args.get("path") or args.get("pattern")
               or args.get("query") or args.get("url") or args.get("name") or "")
    console.print(f"[cyan]▸ {clean(name)}[/cyan] [dim]{clean(str(summary)[:100])}[/dim]")

def show_diff(path: str, old: str, new: str) -> None:
    diff = "\n".join(difflib.unified_diff(
        old.splitlines(), new.splitlines(), f"a/{path}", f"b/{path}", lineterm=""))
    if diff:
        console.print(Syntax(strip_controls(diff), "diff", theme="ansi_dark"))

def answer(text: str) -> None:
    console.print(Markdown(strip_controls(text) or "(no answer)"))

def confirm(reason: str, tool_name: str, args: dict) -> bool:
    console.print(f"\n[yellow]⚠ {clean(reason)}[/yellow]")
    console.print(clean(f"  {tool_name}: {json.dumps(args, ensure_ascii=False)[:300]}"))
    try:
        return console.input(escape("  Allow? [y/N] ")).strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False

def usage_enabled() -> bool:
    return os.getenv("HARNESS_USAGE", "1") != "0"

def context_enabled() -> bool:
    return os.getenv("HARNESS_CONTEXT", "1") != "0"

def format_footer(seconds: float, request_tokens: int, session_tokens: int,
                  context_tokens: int | None, context_limit: int) -> str:
    parts = [f"took {seconds:.1f}s"]
    if context_enabled():
        if context_tokens is None:
            parts.append("context unavailable")
        else:
            parts.append(f"context {context_tokens:,}/{context_limit:,} ({context_tokens / context_limit:.1%})")
    if usage_enabled():
        usage = f"{request_tokens:,}" if request_tokens else "unavailable"
        session = f"{session_tokens:,}" if session_tokens else "unavailable"
        parts.extend([f"usage {usage}", f"session {session}"])
    return " · ".join(parts)

def confirm_change(path: str, old: str, new: str) -> str:
    """Show the diff and return "y", "n" or "a" (always, for this session)."""
    console.print(f"\n[yellow]⚠ Change to {clean(path)}[/yellow]")
    show_diff(path, old, new)
    try:
        answer = console.input(escape("  Apply? [y]es / [n]o / [a]lways this session: ")).strip().lower()
    except (EOFError, KeyboardInterrupt, OSError):
        return "n"
    return {"y": "y", "yes": "y", "a": "a", "always": "a"}.get(answer, "n")

def make_prompt_session():
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import FileHistory
    from code_harness import settings
    settings.HOME.mkdir(parents=True, exist_ok=True)
    return PromptSession(history=FileHistory(str(settings.HOME / "prompt_history")))
