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

CONFIG_USAGE = """usage:
  harness config show
  harness config set model NAME
  harness config set base-url URL
  harness config set api-key          (asks with a hidden prompt)
  harness config unset api-key"""

def _config_command(args: list) -> None:
    if not args or args == ["show"]:
        cfg = settings.load_config()
        print(f"file:     {settings.CONFIG_FILE}")
        print(f"base-url: {cfg.get('base_url') or '(not set)'}")
        print(f"model:    {cfg.get('model') or '(not set)'}")
        print(f"api-key:  {settings.mask_key(cfg.get('api_key'))}")
        return
    if args[0] == "set" and len(args) >= 2:
        what = args[1]
        if what == "model" and len(args) == 3:
            settings.update_config(model=args[2])
        elif what == "base-url" and len(args) == 3:
            problem = settings.check_base_url(args[2])
            if problem:
                sys.exit(problem)
            if args[2].startswith("http://") and not any(h in args[2] for h in ("localhost", "127.0.0.1")):
                print("Warning: http:// sends your key unencrypted. Use https:// for remote providers.")
            settings.update_config(base_url=args[2])
        elif what == "api-key" and len(args) == 2:
            key = getpass.getpass("API key (input hidden): ").strip()
            if not key:
                sys.exit("No key entered. Nothing changed.")
            settings.update_config(api_key=key)
        else:
            sys.exit(CONFIG_USAGE)
        print("Saved.")
        return
    if args == ["unset", "api-key"]:
        settings.update_config(api_key="")
        print("API key removed.")
        return
    sys.exit(CONFIG_USAGE)

def _env_is_complete() -> bool:
    return all(os.environ.get(k) for k in ("API_KEY", "BASE_URL", "MODEL"))

def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "config":
        return _config_command(argv[1:])
    p = argparse.ArgumentParser(prog="harness", description="A small coding agent.")
    p.add_argument("--workspace", default=".", help="folder the agent may work in (default: current folder)")
    p.add_argument("--model", help="override the saved model name")
    p.add_argument("--base-url", help="override the saved provider URL")
    p.add_argument("--setup", action="store_true", help="re-run first-time setup")
    p.add_argument("--version", action="version", version=f"harness {__version__}")
    p.add_argument("--no-stream", action="store_true", help="print the answer only when it is complete")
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
                     "or set HARNESS_API_KEY, HARNESS_BASE_URL and HARNESS_MODEL.")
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
    if args.no_stream:
        os.environ["HARNESS_STREAM"] = "0"
    from code_harness.main import run_interactive
    try:
        run_interactive()
    except KeyboardInterrupt:
        sys.exit(130)
    finally:
        from code_harness import sandbox, ui
        from code_harness.concurrency.background_task import cancel_background_tasks
        from code_harness.concurrency.memory_worker import has_pending_memory_jobs, shutdown_memory_workers
        cancel_background_tasks()
        sandbox.kill_all()
        if has_pending_memory_jobs():
            ui.info("Finishing pending memory updates before exit.")
        shutdown_memory_workers()

if __name__ == "__main__":
    main()
