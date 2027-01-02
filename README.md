# code-harness

**A coding agent for your terminal that you can read and understand in an afternoon.**

Point it at a folder and tell it what you want. It reads, edits and runs code for you, with shell commands in a sandbox, every file change shown as a diff first, and any OpenAI-compatible model behind it.

![Code Harness terminal demo showing task planning, diff approval, and sub-agent delegation](docs/demo.gif)

---

## Install

Requires Python 3.11+. macOS and Linux (Windows: use WSL2).

```bash
# Linux only: the command sandbox needs bubblewrap
sudo apt install bubblewrap            # Debian/Ubuntu

pipx install git+https://github.com/kaneki003/code-harness
# or: uv tool install git+https://github.com/kaneki003/code-harness
```

Check it worked: `harness --version`.

## Quick start

```bash
cd your-project
harness
```

The first run asks for three things and saves them privately (`~/.code-harness/config.toml`, mode 0600):

| Asked | Example |
|---|---|
| Provider base URL (any OpenAI-compatible API) | `https://api.openai.com/v1`, or a local server such as `http://localhost:11434/v1` |
| Model name | `gpt-4o-mini` |
| API key (hidden while typing) | `sk-...` |

Then type a request in plain English. `/help` lists commands. `Ctrl+D` quits.

---

## What you get

| | |
|---|---|
| **Safe by default** | Commands run in a sandbox: your home folder is hidden, `.env*` files read as empty, `.git` is read-only, the network is off. If the sandbox cannot start, commands are disabled rather than run unprotected. |
| **You approve changes** | Every `write` and `edit` shows a coloured diff and waits for `y` / `n` / `a` (always, this session). Risky shell commands ask too. |
| **Live feedback** | A spinner with elapsed seconds, the answer streamed as it is written, optional reasoning display, and a footer with time taken and tokens used. |
| **Bring your own model** | Change model, provider URL or key any time, from the shell or inside the chat. Works with OpenAI, OpenRouter, Together, Ollama, vLLM and anything else that speaks the OpenAI chat API. |
| **Web access** | Ask the agent or a sub-agent to search the web or read a public page directly. Both tools are enabled by default. |
| **Long sessions survive** | When the conversation grows too big it is compacted automatically, keeping the newest tool results and the current task. Large tool outputs are saved to a file and replaced by a preview. |
| **Plans as a task graph** | Multi-step work is tracked as tasks with dependencies, claimed and completed one by one. |
| **Sub-agents and background jobs** | Delegate a side question to a sub-agent with its own limited tool set, or run a slow command in the background and check on it later. |
| **Skills** | Drop a `SKILL.md` into `~/.code-harness/skills/<name>/` and the agent can load it on demand. |
| **Optional memory** | Use `--memory` or `/memory on` to remember facts between sessions in the same workspace. Automatic saves run in the background. Off by default because it costs extra model calls. |

---

## Commands

### In the chat

| Command | What it does |
|---|---|
| `/help` | list commands |
| `/new` (or `/clear`) | start a fresh conversation |
| `/model [NAME]` | show the model, or switch to `NAME` (takes effect on the next request, and is saved) |
| `/config` | show model, provider URL, masked key, workspace, memory state |
| `/key` | change the API key (hidden prompt, saved) |
| `/stream on\|off` | show the answer as it is written (default on) |
| `/usage [on\|off]` | toggle prompt and session token totals (default on) |
| `/context [on\|off]` | toggle context window usage and percentage (default on) |
| `/thinking on\|off` | show the model's reasoning when the provider sends it |
| `/memory on\|off` | turn memory use and saving on or off for this session. Turning it off discards pending updates and keeps saved memories. |
| `/memory` | list saved memories; `/memory clear` deletes them (asks first) |
| `/exit` | quit |

**Keys.** `Ctrl+C` stops the task that is running and discards that half-finished request. At the prompt, press `Ctrl+C` twice within two seconds to quit, or press `Ctrl+D`. (Terminals never pass `Cmd` shortcuts to programs, so there is no Cmd binding.)

The footer shows **context** from the last main agent call, **usage** for the current prompt including memory selection, and **session** usage since launch. Background memory extraction and consolidation count toward the session total as they finish. After compaction the context count is unavailable until the next API response. Both toggles work independently. Turning both off leaves elapsed time visible. Accounting and compaction stay active.

### In your shell

| Command | What it does |
|---|---|
| `harness` | start in the current folder |
| `harness --workspace PATH` | work in another folder |
| `harness --model NAME` / `--base-url URL` | override the saved setting for this run |
| `harness --memory` | turn memory on for this run |
| `harness --no-stream` | print each answer only when it is complete |
| `harness --setup` | run first-time setup again |
| `harness config show` | show saved settings (key masked as `****abcd`) |
| `harness config set model NAME` | change the model |
| `harness config set base-url URL` | change the provider (warns about plain `http://` to a remote host) |
| `harness config set api-key` | change the key (hidden prompt; never taken from the command line, so it stays out of shell history) |
| `harness config unset api-key` | remove the saved key |

---

## Configuration

Settings are resolved in this order, first match wins: **command-line flag, then environment variable, then `~/.code-harness/config.toml`.**

| Variable | Meaning |
|---|---|
| `HARNESS_API_KEY`, `HARNESS_BASE_URL`, `HARNESS_MODEL` | provider settings. If all three are set, first-run setup is skipped (handy for scripts and CI). |
| `HARNESS_HOME` | settings folder (default `~/.code-harness`) |
| `HARNESS_MEMORY=1` | same as `--memory` |
| `HARNESS_STREAM=0` | same as `--no-stream` |
| `HARNESS_USAGE=0` | hide prompt and session token totals (same as `/usage off`) |
| `HARNESS_CONTEXT=0` | hide context window usage (same as `/context off`) |
| `HARNESS_THINKING=1` | show reasoning (same as `/thinking on`) |
| `HARNESS_AUTO_APPROVE=1` | skip the diff and approval prompt for `write` / `edit` (for scripts and tests only) |
| `HARNESS_ALLOW_NETWORK=1` | let sandboxed commands use the network (off by default). This setting only applies to shell commands. |
| `HARNESS_TRACE_FILE=path.jsonl` | write one JSON line per model call, tool call and compaction (keys and tokens are redacted) |
| `HARNESS_READ_PATHS=/a:/b` | extra read-only paths inside the macOS sandbox |

The names `MODEL`, `API_KEY` and `BASE_URL` are deliberately **not** read: they are too common in people's shells.

Per-project state (memory, task files, saved tool outputs, transcripts) lives in `~/.code-harness/projects/<folder>-<hash>/`, never inside your project.

---

## Safety model (read this)

Harness is built so that a confused or manipulated model cannot easily hurt you. It is **not** a guarantee.

**Shell commands** run through `bash -c` inside an OS sandbox: bubblewrap on Linux, Seatbelt (`sandbox-exec`) on macOS.

- The whole filesystem is read-only, except the workspace and a private temp folder.
- Your home folder is hidden. The environment is cleared, so your API key is not visible to commands.
- `.env`, `.env.local` and similar files are replaced by empty files; `.env.example` stays readable.
- `.git` is read-only, so a command cannot rewrite history.
- The network is off unless `HARNESS_ALLOW_NETWORK=1`.
- Commands have no keyboard input (they cannot hang waiting for you), a 120 s timeout, and are killed as a whole process group on timeout, `Ctrl+C` and exit.
- If the sandbox cannot start, **commands are refused**; harness never falls back to running unprotected.

**File tools** (`read`, `write`, `edit`, `glob`) run in Python, so they have their own guards: paths must stay inside the workspace (symlinks are resolved first), `.env*` files cannot be read or written, and `.git` cannot be modified (it can be read).

**Web tools** run outside the shell sandbox. Search queries go to search providers through DDGS. Fetch requests go to the requested site and up to five redirects. Each destination must resolve to public addresses and use HTTP or HTTPS without embedded credentials. Keep sensitive information out of queries and URLs. Treat page contents as untrusted.

**Approval.** `write` and `edit` always show a diff first. Shell commands containing things like `rm `, `chmod 777` or writes to `/etc` ask for confirmation, and `sudo`, `shutdown` or `rm -rf /` are refused outright. Background tasks cannot prompt, so they cannot write files.

**Workspace guard.** Harness refuses to run in your home folder, in a parent of it, or inside its own settings folder, because the workspace is where the agent may read and write.

**Output hygiene.** Anything that came from the model or a file is stripped of terminal control characters and printed without markup, so a malicious reply cannot move your cursor or inject formatting.

**What is NOT protected**

- Your prompts, the files the agent reads, and tool output are sent to your model provider. Do not point harness at folders containing secrets other than `.env*` files.
- Approved edits are real edits. Use git.
- Harness has not been security-audited. Treat it like any tool that runs code on your behalf.

---

## How it works

One loop: send the conversation to the model, run the tools it asks for, add the results, repeat until it answers.

```mermaid
flowchart TD
    U[You type a request] --> H[Prompt hooks]
    H --> L[Agent loop]
    L --> M[Model call, streamed]
    M --> C{Reached 230,400 tokens?}
    C -- yes --> S[Compact earlier history]
    C -- no --> D{Tool calls?}
    S --> D
    D -- no --> A[Answer, time and tokens]
    D -- yes --> P[Permission check<br/>diff + y/n for write and edit]
    P --> T[Dispatch tool]
    T --> B[bash in the sandbox]
    T --> F[read / write / edit / glob<br/>workspace only]
    T --> W[web_search / web_fetch]
    T --> K[task graph, sub-agent, skills]
    B --> R[Result into history]
    F --> R
    W --> R
    K --> R
    R --> L
```

| Area | Where |
|---|---|
| Entry point, settings, first run | `cli.py`, `settings.py`, `config.py` |
| Agent loop and slash commands | `main.py` |
| Model calls, streaming, token accounting | `llm.py`, `streaming.py`, `tracing.py` |
| Terminal output, spinner, diffs, prompts | `ui.py`, `errors.py`, `reasoning.py` |
| Tools (`bash`, `read`, `write`, `edit`, `glob`, `web_search`, `web_fetch`) | `tools/` |
| Tool dispatch, background jobs, memory worker | `concurrency/` |
| Sandbox | `sandbox.py` |
| Permissions | `permissions/gates.py`, `utils.py` |
| Hooks (prompt, pre/post tool, stop, to-do nag) | `hooks/` |
| Context compaction and large-output handling | `context_management/` |
| Task graph | `tools/todo.py` |
| Sub-agent | `tools/subagent.py` |
| Skills | `skills/`, `tools/load_skill.py` |
| Memory selection, storage and tools | `memory/`, `tools/memory.py` |

**Web search and fetch.** Both agents can call either tool independently. The main agent can also run them in the background.

- `web_search(query, max_results=5)` accepts 1–10 results. It returns a JSON array with `rank`, `title`, `url` and `snippet` for each hit. Ranks follow DDGS order, starting at 1 for the top result. Snippets over 256 tokens keep 75% of the available tokens from the start and 25% from the end. If the array exceeds the tool output budget, the lowest-ranked results are dropped to keep the JSON intact.
- `web_fetch(url)` downloads a page with HTTPX and extracts readable text from HTML using Trafilatura. It also accepts plain text. It does not run JavaScript. Downloads over 20 MB are rejected. Long extractions are saved in full for `read` as described below.

**Context management.** Each agent compacts history when the latest API call reaches 230,400 tokens (90% of the 256,000-token window). It subtracts reported reasoning tokens from the total. If reasoning is present without a separate count, it uses the prompt count alone. If usage is missing, it skips the check. When the provider rejects a request for exceeding its context window, the agent compacts earlier history and retries once.

For local estimates, every provider shares the same `tiktoken` encoding, `o200k_base`. The first use downloads and caches the encoding. Switching models reuses it. These estimates can differ from the provider's counts.

Compaction budgets 76,800 tokens for recent history and summarises older messages in chunks of up to 128,000 tokens. It preserves the system prompt, the first and latest user requests and the newest tool call with its result. Summaries and tool previews each have a 4,000-token cap. The preview includes a path the agent can `read` to retrieve the full output.

**Streaming.** Text appears as the provider sends it. Tool calls that arrive in fragments are reassembled before they run. If a provider rejects `stream_options` the request is retried without it; if streaming is unsupported it falls back to a normal request. Real errors (bad key, rate limit, no network) are shown, not hidden by the fallback. Streamed answers print as plain text; `/stream off` gives rendered Markdown.

**Memory** (opt-in). With memory on, try “Remember that I prefer pytest” or “What do you remember about this project?” The main agent gets two tools.

- `create_memory(name, description, type, content)` saves an explicit request immediately. The type is `user`, `feedback`, `project` or `reference`. Repeated content is saved once.
- `list_memories()` returns the full active records for this workspace as JSON. Large lists use the usual saved tool output. The terminal command `/memory` lists filenames.

Before each turn, the harness selects relevant memories for the system prompt. It skips this model call when the registry is empty. After each answer, one background worker extracts and saves durable facts, then consolidates the updated registry if it contains more than 30 records. The worker processes turns in order. You can start another prompt immediately, so a recent automatic save may still be pending.

Turning memory off hides both tools. Turning it off or clearing memory prevents pending updates from writing back. These commands leave the current conversation intact. On normal exit, the harness waits for pending memory work to finish.

**Tracing.** `HARNESS_TRACE_FILE` records every model call (model, duration, tokens, time to first piece), tool result and compaction as JSON lines, with keys redacted.

---

## Troubleshooting

| You see | Do this |
|---|---|
| `API key rejected` | `harness config set api-key`, or `/key` inside the chat |
| `Model or URL not found` | `harness config show`, then fix with `config set model` / `config set base-url` |
| `Cannot reach the provider` | check the base URL and your network |
| `Commands are DISABLED: ...` | the sandbox cannot start. Linux: install `bubblewrap` (on Ubuntu 24.04 you may also need `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`) |
| `... is your home folder or contains it` | run `harness` inside a project folder, or pass `--workspace` |
| `No settings found` (in a script) | set `HARNESS_API_KEY`, `HARNESS_BASE_URL`, `HARNESS_MODEL` |
| Garbled or missing streamed text with one provider | `/stream off` (or `--no-stream`) |
| Tokens show `unavailable` | the provider sends no usage while streaming; harmless |
| No reasoning shown with `/thinking on` | your provider uses a field name harness does not know yet, or sends no reasoning |

---

## Honest limits

- Linux is tested in CI. The macOS sandbox is newer and has had less testing.
- No per-request turn or time limit yet: a looping model can keep spending tokens until you press `Ctrl+C`.
- No undo. Use git.
- Streamed answers are plain text (no Markdown rendering while streaming).
- Windows is only supported through WSL2.
- A learning project that grew up. Expect rough edges.

## Development

```bash
git clone https://github.com/kaneki003/code-harness && cd code-harness
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q          # uses a scripted fake model: no API key, no cost
python tests/e2e_pty.py      # drives the real `harness` command in a pseudo-terminal
```

Tests never call a real model. CI (Ubuntu, with bubblewrap) runs both commands on every push.

## License

MIT
