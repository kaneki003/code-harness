from typing import Optional
rounds_since_todo = 0

def run_todo_nag(tools) -> Optional[str]:
    global rounds_since_todo
    for tool in tools:
        if tool.function.name == "run_todo_write":
            rounds_since_todo = 0
            return None
    rounds_since_todo += 1
    if(rounds_since_todo>=3):
        return "<reminder>Update your todos.</reminder>"