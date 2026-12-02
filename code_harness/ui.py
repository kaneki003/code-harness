"""All terminal output/input helpers (rich + prompt_toolkit)."""
import difflib
import json
import os
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.syntax import Syntax

console = Console()

def info(text: str) -> None:
    console.print(f"[dim]{text}[/dim]")

def error(text: str) -> None:
    console.print(f"[bold red]Error:[/bold red] {text}")

def tool_line(name: str, arguments: str) -> None:
    """One line per tool call, e.g.  ▸ bash  ls -la"""
    try:
        args = json.loads(arguments)
    except Exception:
        args = {}
    summary = args.get("command") or args.get("path") or args.get("pattern") or ""
    console.print(f"[cyan]▸ {name}[/cyan] [dim]{str(summary)[:100]}[/dim]")

def show_diff(path: str, old: str, new: str) -> None:
    diff = "\n".join(difflib.unified_diff(
        old.splitlines(), new.splitlines(), f"a/{path}", f"b/{path}", lineterm=""))
    if diff:
        console.print(Syntax(diff, "diff", theme="ansi_dark"))

def answer(text: str) -> None:
    console.print(Markdown(text or "(no answer)"))

def confirm(reason: str, tool_name: str, args: dict) -> bool:
    console.print(f"\n[yellow]⚠ {reason}[/yellow]")
    console.print(f"  {tool_name}: {json.dumps(args, ensure_ascii=False)[:300]}")
    try:
        return console.input("  Allow? [y/N] ").strip().lower() in ("y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False

def make_prompt_session():
    from prompt_toolkit import PromptSession
    from prompt_toolkit.history import FileHistory
    from code_harness import settings
    settings.HOME.mkdir(parents=True, exist_ok=True)
    return PromptSession(history=FileHistory(str(settings.HOME / "prompt_history")))
