from code_harness import config
from code_harness.config import WORKSPACE_DIR
from code_harness.concurrency.dispatch import dispatch_tool_call
from code_harness.context_management.pre_processing import pre_processing
from code_harness.context_management.summary_history import compact_context
from code_harness.hooks.hooks_registry import trigger_hook
from code_harness.llm import chat_completion, is_context_error
from code_harness.reasoning import assistant_history
from code_harness.skills.skills_registry import build_skill_catalog

SUB_SKILL_CATALOG = build_skill_catalog()

SYSTEM_MESSAGE = f"""
You are a coding subagent operating in: {WORKSPACE_DIR}.

{SUB_SKILL_CATALOG}
Rules:
- Complete the task you were given, then return a concise summary. 
- Use tools only when the user's request requires inspecting or modifying files,
  running commands, or performing other local actions.
- For coding tasks, inspect only the files necessary to complete the task.
- Your exploration scope to the file system is strictly limited to {WORKSPACE_DIR}.Any query/command/request beyond that will not be processed.
- Do not explore the entire file system unless explicitly asked or necessary.
- Never repeat a command unless necessary to make progress.
- Keep responses concise.
"""

SUB_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a shell command",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"}
                },
                "required": ["command"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read",
            "description": "Read file contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "limit": {"type": "integer"}
                },
                "required": ["path"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write",
            "description": "Write content in a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"}
                },
                "required": ["path", "content"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "edit",
            "description": "Edit content in a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_text": {"type": "string"},
                    "new_text": {"type": "string"}
                },
                "required": ["path", "old_text", "new_text"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "glob",
            "description": "Search for files matching the pattern.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                },
                "required": ["pattern"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "skill",
            "description": "Give the content corresponding the skill",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string"}
                },
                "required": ["skill_name"],
                "additionalProperties": False
            }
        }
    }
]

SUB_TOOL_NAMES = frozenset(
    tool["function"]["name"] for tool in SUB_TOOLS
)


def _subagent_completion(messages):
    return chat_completion(
        "subagent",
        model=config.MODEL,
        messages=messages,
        tools=SUB_TOOLS,
    )


def spawn_subagent(description: str):
    """Spawn a subagent with fresh messages[], return summary only."""
    print(f"\n\033[35m[Subagent spawned]\033[0m")
    messages = [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": description},
    ]

    for _ in range(30):
        pre_processing(messages)
        try:
            response = _subagent_completion(messages)
        except Exception as error:
            if not is_context_error(error) or len(messages) <= 2:
                raise
            compact_context(messages)
            response = _subagent_completion(messages)

        compact_context(messages, response)
        response = response.choices[0].message
        saved = assistant_history(response)
        messages.append(saved)
        if not response.tool_calls:
            trigger_hook("Stop", messages)
            result = saved["content"]
            break

        for tool_call in response.tool_calls:
            output = dispatch_tool_call(
                tool_call,
                allowed_tools=SUB_TOOL_NAMES,
                foreground_only=True,
                agent="subagent",
            )
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": output
            })
    else:
        result = "Subagent turn limit reached before a final answer."

    print(f"\033[35m[Subagent done]\033[0m")
    return result
