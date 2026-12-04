import json
import time
from code_harness import config
from code_harness.config import WORKSPACE_DIR

from code_harness.tools.tool_registry import TOOLS
from code_harness.hooks.hooks_registry import register_default_hooks, trigger_hook
from code_harness.skills.skills_registry import build_skill_catalog
from code_harness.context_management.pre_processing import pre_processing
from code_harness.context_management.summary_history import COMPACTION_BUDGET, compact_history
from code_harness.memory.memory_manager import build_memory_catalog, extract_new_memories, consolidate_memories
from code_harness.concurrency.dispatch import dispatch_tool_call
from code_harness.llm import chat_completion, stream_completion
from code_harness.streaming import stream_enabled
from code_harness.tracing import begin_run, end_run, log_event
from code_harness import ui
from code_harness.reasoning import REASONING_FIELDS, extract_reasoning, thinking_enabled
from code_harness.concurrency.background_task import (
    collect_background_results,
    has_background_tasks,
    wait_for_background_tasks,
)

try:
    import readline
    readline.parse_and_bind('set bind-tty-special-chars off')
    readline.parse_and_bind('set input-meta on')
    readline.parse_and_bind('set output-meta on')
    readline.parse_and_bind('set convert-meta off')
except ImportError:
    print("Error in setting up typing interface")
    pass

SYSTEM_MESSAGE = ""
SYSTEM_PROMPT_LIMIT = 12_000
SKILL_CATALOG_LIMIT = 3_000
MEMORY_CATALOG_LIMIT = 4_000
SUMMARY_RESERVE = 9_000


def _cap_prompt_text(text, limit):
    text = str(text)
    if len(text) <= limit:
        return text
    marker = "\n[Section shortened to fit the context budget.]"
    return text[:max(0, limit - len(marker))] + marker


def _request_size(messages):
    return len(json.dumps(
        {"messages": messages, "tools": TOOLS},
        default=str,
        ensure_ascii=False,
    ))


def _history_budget(system_message):
    system = {"role": "system", "content": system_message}
    remaining = CONTEXT_LIMIT - _request_size([system]) - SUMMARY_RESERVE
    return max(0, min(COMPACTION_BUDGET, remaining))

def memory_enabled() -> bool:
    import os
    return os.getenv("HARNESS_MEMORY") == "1"

def build_system(messages):
    SKILL_CATALOG = _cap_prompt_text(build_skill_catalog(), SKILL_CATALOG_LIMIT)
    MEMORY_CATALOG = _cap_prompt_text(
        build_memory_catalog(messages) if memory_enabled() else "",
        MEMORY_CATALOG_LIMIT,
    )

    prompt = (f"""
    You are a coding agent operating in: {WORKSPACE_DIR}.

    Rules:
    - For greetings and simple questions, respond directly without using bash.
    - Use tools only when the user's request requires inspecting or modifying files,
    running commands, or performing other local actions.
    - For multi-step work, use create_task to plan tasks with dependencies.
    - Use claim_task when starting a task and complete_task when it is finished.
    - For coding tasks, inspect only the files necessary to complete the task.
    - Your exploration scope to the file system is strictly limited to {WORKSPACE_DIR}.Any query/command/request beyond that will not be processed.
    - Full tool-output paths are the only read exception; use the shown path to inspect saved results.
    - Do not explore the entire file system unless explicitly asked or necessary.
    - After receiving sufficient command output, stop using tools and answer the user.
    - Use run_in_background=true only when explicitly choosing background execution.
    - Use check to inspect background jobs and wait to receive their results.
    - Do not finish while background jobs are still running.
    - Never repeat a command unless necessary to make progress.
    - Keep responses concise.
    - {SKILL_CATALOG}
    - {MEMORY_CATALOG}
    """)
    return _cap_prompt_text(prompt, SYSTEM_PROMPT_LIMIT)

CONTEXT_LIMIT = 50_000
rounds_since_todo = 0

def agent_loop(messages: list):
    started_at = time.perf_counter()
    ui.reset_stream_state()
    turns = 0
    reason = "completed"
    begin_run()
    try:
        SYSTEM_MESSAGE = _cap_prompt_text(build_system(messages), SYSTEM_PROMPT_LIMIT)
        system = {"role": "system", "content": SYSTEM_MESSAGE}
        if messages and messages[0]["role"] == "system":
            messages[0] = system
        else:
            messages.insert(0, system)
        while True:
            pre_processing(messages)
            size_before = _request_size(messages)
            if size_before > CONTEXT_LIMIT:
                compacted_history = compact_history(
                    messages,
                    budget=_history_budget(SYSTEM_MESSAGE),
                )
                messages[:] = [
                    {"role": "system", "content": SYSTEM_MESSAGE},
                    *compacted_history,
                ]
                log_event(
                    "compaction",
                    size_before=size_before,
                    size_after=_request_size(messages),
                )

            turns += 1
            reasoning_shown = False
            if stream_enabled():
                with ui.StreamPrinter(thinking_enabled()) as printer:
                    response = stream_completion(
                        "main_agent",
                        on_text=printer.text,
                        on_reasoning=printer.reasoning,
                        model=config.MODEL,
                        messages=messages,
                        tools=TOOLS,
                    )
                reasoning_shown = printer.reasoning_shown
            else:
                with ui.thinking():
                    response = chat_completion(
                        "main_agent",
                        model=config.MODEL,
                        messages=messages,
                        tools=TOOLS
                    )
            response = response.choices[0].message
            reasoning = extract_reasoning(response)
            if reasoning and thinking_enabled() and not reasoning_shown:
                ui.reasoning(reasoning)
            saved = response.model_dump(exclude_none=True)
            for field in REASONING_FIELDS:
                saved.pop(field, None)
            messages.append(saved)
            if not response.tool_calls:
                if has_background_tasks():
                    notifications = wait_for_background_tasks()
                    if notifications:
                        messages.append({"role": "user", "content": notifications})
                        continue
                trigger_hook("Stop", messages)
                if memory_enabled():
                    extract_new_memories(messages)
                    consolidate_memories(messages)
                return

            for tool_call in response.tool_calls:
                output = dispatch_tool_call(tool_call)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": output
                })

            bg_notifications = collect_background_results()
            if bg_notifications:
                messages.extend(
                    {"role": "user", "content": notification}
                    for notification in bg_notifications
                )

            TodoNag = trigger_hook("TodoNag", response.tool_calls)
            if TodoNag:
                messages.append({"role": "user", "content": TodoNag})
    except KeyboardInterrupt:
        reason = "interrupted"
        raise
    except Exception:
        reason = "error"
        raise
    finally:
        end_run(
            reason=reason,
            turns=turns,
            duration=time.perf_counter() - started_at,
        )

HELP = """Commands:
  /help            show this help
  /model [NAME]    show the model, or switch to NAME (saved)
  /config          show model, provider URL, masked key, workspace
  /key             change the API key (hidden prompt)
  /stream on|off   show the answer as it is written (default on)
  /thinking        on|off show the model's reasoning when the provider sends it
  /memory          list saved memories   (/memory clear  deletes them)
  /clear, /new     forget this conversation
  /exit            quit (also Ctrl+D)
Ctrl+C stops a running task. At the prompt, press Ctrl+C twice (or Ctrl+D) to quit."""

def _handle_slash(command, history):
    import os, shutil
    from pathlib import Path
    from code_harness import ui, settings
    parts = command.split()
    name = parts[0]
    if name == "/help":
        ui.console.print(HELP)
    elif name == "/model":
        if len(parts) > 1:
            os.environ["HARNESS_MODEL"] = parts[1]
            settings.update_config(model=parts[1])
            ui.info(f"Model set to {parts[1]} (saved).")
        else:
            ui.console.print(ui.clean(f"model: {config.MODEL}\nworkspace: {WORKSPACE_DIR}"))
    elif name == "/config":
        ui.console.print(ui.clean(
            f"model:     {config.MODEL}\n"
            f"base-url:  {config.BASE_URL}\n"
            f"api-key:   {settings.mask_key(config.API_KEY)}\n"
            f"workspace: {WORKSPACE_DIR}\n"
            f"memory:    {'on' if memory_enabled() else 'off'}"))
    elif name == "/key":
        import getpass
        key = getpass.getpass("New API key (input hidden): ").strip()
        if key:
            os.environ["HARNESS_API_KEY"] = key
            settings.update_config(api_key=key)
            ui.info("API key updated (saved).")
        else:
            ui.info("Cancelled.")
    elif name in ("/clear", "/new"):
        history.clear()
        ui.info("Conversation cleared.")
    elif name == "/memory":
        mem = Path(os.environ["HARNESS_MEMORY_DIR"])
        files = sorted(p for p in mem.rglob("*") if p.is_file()) if mem.exists() else []
        if len(parts) > 1 and parts[1] == "clear":
            if not files:
                ui.info("No memories to delete.")
                return
            if not ui.confirm(f"Delete {len(files)} memory file(s)?", "/memory clear", {}):
                ui.info("Cancelled.")
                return
            shutil.rmtree(mem, ignore_errors=True)
        else:
            ui.console.print(ui.clean("\n".join(str(f.relative_to(mem)) for f in files) or "(no memories)"))
    elif name == "/stream":
        if len(parts) == 2 and parts[1] in ("on", "off"):
            os.environ["HARNESS_STREAM"] = "1" if parts[1] == "on" else "0"
            ui.info(f"Streaming {parts[1]}.")
        else:
            ui.error("Usage: /stream on|off")
    elif name == "/thinking":
        if len(parts) == 2 and parts[1] in ("on", "off"):
            os.environ["HARNESS_THINKING"] = "1" if parts[1] == "on" else "0"
            ui.info(f"Reasoning display {parts[1]}.")
        else:
            ui.error("Usage: /thinking on|off")
    else:
        ui.error(f"Unknown command {name}. Try /help")

CTRL_C_WINDOW = 2.0   # seconds within which a second Ctrl+C quits

def ctrl_c_should_quit(last_press, now, window=CTRL_C_WINDOW) -> bool:
    return last_press is not None and (now - last_press) <= window

def run_interactive():
    from code_harness import llm, sandbox
    from code_harness.errors import friendly_error
    register_default_hooks()
    banner = ui.clean(f"model={config.MODEL}  workspace={WORKSPACE_DIR}")
    ui.console.print(f"[bold]Code Harness[/bold]  {banner}")
    try:
        sandbox.check_available()
    except sandbox.SandboxUnavailable as e:
        ui.error(f"Commands are DISABLED: {e}")
    ui.info("Type /help for commands. Ctrl+C stops a task; press it twice at the prompt to quit.")
    session = ui.make_prompt_session()
    history = []
    last_ctrl_c = None
    while True:
        try:
            query = session.prompt("harness> ").strip()
            last_ctrl_c = None
        except KeyboardInterrupt:
            now = time.monotonic()
            if ctrl_c_should_quit(last_ctrl_c, now):
                break
            last_ctrl_c = now
            ui.info("Press Ctrl+C again to quit (or type /exit).")
            continue
        except EOFError:
            break
        if not query:
            continue
        if query.startswith("/"):
            if query.split()[0] == "/exit":
                break
            _handle_slash(query, history)
            continue
        keep = len(history)
        started = time.perf_counter()
        tokens_before = llm.SESSION_TOKENS["total"]
        trigger_hook("UserPromptSubmit", query)
        history.append({"role": "user", "content": query})
        try:
            agent_loop(history)
        except KeyboardInterrupt:
            del history[keep:]          # drop the half-finished turn so history stays valid
            ui.info("Interrupted. That request was discarded.")
            continue
        except Exception as e:
            del history[keep:]
            ui.error(friendly_error(e))
            continue
        if ui.last_stream_chars() == 0:
                    ui.answer(history[-1].get("content", ""))
        total = llm.SESSION_TOKENS["total"]
        ui.info(ui.format_footer(time.perf_counter() - started, total - tokens_before, total))
