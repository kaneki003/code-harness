"""All terminal output/input helpers (rich + prompt_toolkit)."""
import difflib
import json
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
    summary = args.get("command") or args.get("path") or args.get("pattern") or ""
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

def format_footer(seconds: float, request_tokens: int, session_tokens: int) -> str:
    tokens = f"tokens {request_tokens:,}" if request_tokens else "tokens: unavailable"
    return f"took {seconds:.1f}s · {tokens} (session {session_tokens:,})"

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
