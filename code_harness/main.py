import json
import time
from code_harness.config import MODEL, TEST_DIR

from code_harness.tools.tool_registry import TOOLS
from code_harness.hooks.hooks_registry import register_default_hooks, trigger_hook
from code_harness.skills.skills_registry import build_skill_catalog
from code_harness.context_management.pre_processing import pre_processing
from code_harness.context_management.summary_history import COMPACTION_BUDGET, compact_history
from code_harness.memory.memory_manager import build_memory_catalog, extract_new_memories, consolidate_memories
from code_harness.concurrency.start_task import start_task
from code_harness.llm import chat_completion
from code_harness.tracing import begin_run, end_run, log_event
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

def build_system(messages):
    SKILL_CATALOG = _cap_prompt_text(build_skill_catalog(), SKILL_CATALOG_LIMIT)
    MEMORY_CATALOG = _cap_prompt_text(
        build_memory_catalog(messages),
        MEMORY_CATALOG_LIMIT,
    )

    prompt = (f"""
    You are a coding agent operating in: {TEST_DIR}.

    Rules:
    - For greetings and simple questions, respond directly without using bash.
    - Use tools only when the user's request requires inspecting or modifying files,
    running commands, or performing other local actions.
    - For multi-step work, use create_task to plan tasks with dependencies.
    - Use claim_task when starting a task and complete_task when it is finished.
    - For coding tasks, inspect only the files necessary to complete the task.
    - Your exploration scope to the file system is strictly limited to {TEST_DIR}.Any query/command/request beyond that will not be processed.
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
            response = chat_completion(
                "main_agent",
                model=MODEL,
                messages=messages,
                tools=TOOLS
            )
            response = response.choices[0].message
            messages.append(response.model_dump(exclude_none=True))
            if not response.tool_calls:
                if has_background_tasks():
                    notifications = wait_for_background_tasks()
                    if notifications:
                        messages.append({"role": "user", "content": notifications})
                        continue
                trigger_hook("Stop", messages)
                extract_new_memories(messages)
                consolidate_memories(messages)
                return

            for tool_call in response.tool_calls:
                output = start_task(tool_call)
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
    except Exception:
        reason = "error"
        raise
    finally:
        end_run(
            reason=reason,
            turns=turns,
            duration=time.perf_counter() - started_at,
        )

if __name__ == "__main__":
    register_default_hooks()
    print("Code Harness")
    history = []
    while True:
        try:
            query = input("\033[36ms01 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        trigger_hook("UserPromptSubmit", query)
        history.append({"role": "user", "content": query})
        agent_loop(history)
        # Print the model's final text response
        response_content = history[-1]["content"]
        print(response_content)
        print()
