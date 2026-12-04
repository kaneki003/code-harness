import threading
from typing import Optional
from .execute_tool import execute_tool_call

_bg_counter = 0
background_tasks: dict[str, dict] = {}
background_results: dict[str, str] = {}
background_lock = threading.Lock()
background_condition = threading.Condition(background_lock)


def _format_notification(bg_id: str, task: dict, output: str) -> str:
    return (
        f"<task_notification>\n"
        f"  <task_id>{bg_id}</task_id>\n"
        f"  <status>completed</status>\n"
        f"  <tool_name>{task['tool_name']}</tool_name>\n"
        f"  <arguments>{task['arguments']}</arguments>\n"
        f"  <summary>{output}</summary>\n"
        f"</task_notification>"
    )


def start_background_task(block, tool_call_id, tool_input: dict) -> str:
    """Run a tool in a daemon thread and return its background task ID."""
    global _bg_counter
    with background_condition:
        _bg_counter += 1
        bg_id = f"bg_{_bg_counter:04d}"
        background_tasks[bg_id] = {
            "tool_use_id": tool_call_id,
            "tool_name": block.name,
            "arguments": block.arguments,
            "status": "running",
        }

    def worker():
        try:
            result = execute_tool_call(block, tool_call_id, tool_input)
        except Exception as error:
            result = f"Background task failed: {type(error).__name__}: {error}"
        with background_condition:
            if bg_id in background_tasks:          # may have been cancelled meanwhile
                background_tasks[bg_id]["status"] = "completed"
                background_results[bg_id] = result
            background_condition.notify_all()

    thread = threading.Thread(target=worker, daemon=True)
    try:
        thread.start()
    except Exception:
        with background_condition:
            background_tasks.pop(bg_id, None)
        raise
    return bg_id

def cancel_background_tasks() -> None:
    """Forget all background tasks (used on exit). Running threads are daemons and die with the program."""
    with background_condition:
        background_tasks.clear()
        background_results.clear()
        background_condition.notify_all()

def has_background_tasks() -> bool:
    with background_lock:
        return bool(background_tasks)

def check_background_tasks(task_id: Optional[str] = None) -> str:
    """Report background task states without consuming their results."""
    with background_lock:
        if task_id is not None:
            if task_id not in background_tasks:
                return f"No background task found with ID {task_id}."
            task_ids = [task_id]
        else:
            task_ids = list(background_tasks)

        if not task_ids:
            return "No background tasks."

        return "\n".join(
            f"{bg_id}: {background_tasks[bg_id]['status']} "
            f"({background_tasks[bg_id]['tool_name']})"
            for bg_id in task_ids
        )


def wait_for_background_tasks(task_id: Optional[str] = None) -> str:
    """Wait for one task or all tasks, then return and consume their results."""
    with background_condition:
        if task_id is not None and task_id not in background_tasks:
            return f"No background task found with ID {task_id}."

        task_ids = [task_id] if task_id is not None else list(background_tasks)
        if not task_ids:
            return "No background tasks to wait for."

        while any(
            background_tasks[bg_id]["status"] == "running"
            for bg_id in task_ids
        ):
            background_condition.wait()

        notifications = []
        for bg_id in task_ids:
            task = background_tasks.pop(bg_id, None)
            if task is None:
                continue
            output = background_results.pop(bg_id, "")
            notifications.append(_format_notification(bg_id, task, output))
        return "\n".join(notifications)


def wait_background_tasks(task_id: Optional[str] = None) -> str:
    """Tool handler for waiting on a background task."""
    return wait_for_background_tasks(task_id)


def collect_background_results() -> list[str]:
    """Collect completed task notifications without waiting."""
    with background_condition:
        ready_ids = [
            bg_id for bg_id, task in background_tasks.items()
            if task["status"] == "completed"
        ]
        notifications = []
        for bg_id in ready_ids:
            task = background_tasks.pop(bg_id)
            output = background_results.pop(bg_id, "")
            notifications.append(_format_notification(bg_id, task, output))
        return notifications
