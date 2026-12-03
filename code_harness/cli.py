"""Command-line entry point: the `harness` command."""
import os
import argparse
import getpass
import sys
from pathlib import Path

from code_harness import __version__, settings

def _first_run_setup() -> None:
    print("First-time setup. Values are saved to", settings.CONFIG_FILE)
    base_url = input("Provider base URL [https://api.openai.com/v1]: ").strip() \
        or "https://api.openai.com/v1"
    model = input("Model name (e.g. gpt-4o-mini): ").strip()
    api_key = getpass.getpass("API key (input hidden): ").strip()
    if not (model and api_key):
        sys.exit("Model and API key are required. Run `harness --setup` to retry.")
    settings.save_config(api_key, base_url, model)
    print("Saved.\n")

def _env_is_complete() -> bool:
    return all(os.environ.get(k) for k in ("API_KEY", "BASE_URL", "MODEL"))

def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="harness", description="A small coding agent.")
    p.add_argument("--workspace", default=".", help="folder the agent may work in (default: current folder)")
    p.add_argument("--model", help="override the saved model name")
    p.add_argument("--base-url", help="override the saved provider URL")
    p.add_argument("--setup", action="store_true", help="re-run first-time setup")
    p.add_argument("--version", action="version", version=f"harness {__version__}")
    p.add_argument("--memory", action="store_true", help="remember things between sessions (costs extra model calls)")
    args = p.parse_args(argv)

    workspace = Path(args.workspace).expanduser().resolve()
    if not workspace.is_dir():
        sys.exit(f"Workspace is not a folder: {workspace}")
    problem = settings.workspace_problem(workspace)
    if problem:
        sys.exit(problem)

    if args.setup or not (settings.load_config() or _env_is_complete()):
        if not sys.stdin.isatty():
            sys.exit("No settings found. Run `harness --setup` in a terminal, "
                     "or set API_KEY, BASE_URL and MODEL.")
        try:
            _first_run_setup()
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nSetup cancelled.")

    cfg = settings.resolve(workspace, args.model, args.base_url)
    missing = [k for k in ("api_key", "base_url", "model") if not cfg.get(k)]
    if missing:
        sys.exit(f"Missing settings: {', '.join(missing)}. Run `harness --setup`.")

    settings.apply_env(workspace, cfg)          # must come BEFORE the import below
    if args.memory:
        os.environ["HARNESS_MEMORY"] = "1"
    from code_harness.main import run_interactive
    run_interactive()

if __name__ == "__main__":
    main()
