# code-harness

A small, readable coding agent for your terminal. Around 2,500 lines of Python, no framework.
It reads and edits files in one folder, runs shell commands in a sandbox, plans multi-step work
as a task graph, keeps long sessions alive by compacting history, and remembers things between sessions.

Demo: not recorded yet.

## Install

macOS (Seatbelt is built in) and Linux (bubblewrap required). Native Windows is not supported;
Windows users should use WSL2.

Linux (Debian/Ubuntu):

    sudo apt install bubblewrap

Install with uv or pipx:

    uv tool install code-harness       # or: pipx install code-harness
    # Until published on PyPI:
    uv tool install git+https://github.com/kaneki003/code-harness

## Use

    cd your-project
    harness

First run asks for three things: provider base URL (any OpenAI-compatible API), model name, API key.
They are saved in `~/.code-harness/config.toml` (readable only by you). Re-run setup with `harness --setup`.

Options: `harness --workspace PATH --model NAME --base-url URL`

In the chat: `/help`, `/model`, `/memory` (list; `/memory clear` deletes), `/clear`, `/exit`. Ctrl+C stops the current task.

## Safety model (read this)

- Shell commands run inside Seatbelt on macOS or bubblewrap on Linux: the home folder is hidden, writes are limited to the workspace and a private temp folder, and the environment does not include your API key. Network access is denied by default; `HARNESS_ALLOW_NETWORK=1` explicitly enables it. If the sandbox cannot start, commands are disabled.
- File tools (read/write/edit/glob) are restricted to the workspace.
- Risky-looking commands ask for confirmation.
- **Not safe:** your prompts, file contents the agent reads, and memory summaries are sent to your model provider. Do not point it at secrets.
- This is a learning project and has not been security-audited. Run it on code you can afford to lose; use git.

## Known limits

- macOS and Linux only. No streaming output yet. No undo yet.
- Memory makes extra model calls (relevance selection each turn, extraction after each answer).
- Tested with scripted fake models; real provider/model testing details are not disclosed yet.

## How it works

| Area | Where |
|---|---|
| Agent loop, slash commands | `code_harness/main.py` |
| Tools (bash, read, write, edit, glob, tasks, subagent) | `code_harness/tools/` |
| Sandbox | `code_harness/sandbox.py` |
| Context compaction (keeps long sessions inside the limit) | `code_harness/context_management/` |
| Memory | `code_harness/memory/` |
| Task DAG | `code_harness/tools/todo.py` |
| Background jobs | `code_harness/concurrency/` |

## Development

    pip install -e ".[dev]"
    python -m pytest -q                 # fake-model tests, no API key needed
    python tests/e2e_pty.py             # end-to-end test of the real command

## License

MIT
