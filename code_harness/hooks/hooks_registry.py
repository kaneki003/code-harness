from .user_prompt_submit import context_inject_hook
from .pre_tool import log_hook
from .post_tool import large_output_hook
from .stop import summary_hook
from code_harness.permissions.gates import check_permission
from .todo_nag import run_todo_nag

HOOKS = {
    "UserPromptSubmit": [],
    "PreToolUse": [],
    "PostToolUse": [],
    "Stop": [],
    "TodoNag": []
}


def register_hook(event: str, callback):
    if event not in HOOKS:
        raise ValueError(f"Unknown hook event: {event}")
    HOOKS[event].append(callback)


def trigger_hook(event: str, *args):
    if event not in HOOKS:
        raise ValueError(f"Unknown hook event: {event}")
    for callback in HOOKS[event]:
        result = callback(*args)
        if result is not None:
            return result
    return None


def register_default_hooks():
    """Register the hooks provided by the application."""
    defaults = {
        "UserPromptSubmit": (context_inject_hook,),
        "PreToolUse": (log_hook, check_permission),
        "PostToolUse": (large_output_hook,),
        "Stop": (summary_hook,),
        "TodoNag": (run_todo_nag,)
    }
    for event, callbacks in defaults.items():
        for callback in callbacks:
            if callback not in HOOKS[event]:
                register_hook(event, callback)