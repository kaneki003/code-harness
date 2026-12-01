from typing import Optional
rounds_since_todo = 0
TASK_UPDATE_TOOLS = {"create_task", "claim_task", "complete_task"}

def run_todo_nag(tools) -> Optional[str]:
    global rounds_since_todo
    for tool in tools:
        if tool.function.name in TASK_UPDATE_TOOLS:
            rounds_since_todo = 0
            return None
    rounds_since_todo += 1
    if(rounds_since_todo>=3):
        rounds_since_todo = 0
        return "<reminder>Update your task list.</reminder>"