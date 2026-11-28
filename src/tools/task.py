from config import client, MODEL, TEST_DIR
from hooks.hooks_registry import trigger_hook
from skills.skills_registry import build_skill_catalog

SUB_SKILL_CATALOG = build_skill_catalog()

SYSTEM_MESSAGE = f"""
You are a coding subagent operating in: {TEST_DIR}.

{SUB_SKILL_CATALOG}
Rules:
- Complete the task you were given, then return a concise summary. 
- Use tools only when the user's request requires inspecting or modifying files,
  running commands, or performing other local actions.
- For coding tasks, inspect only the files necessary to complete the task.
- Your exploration scope to the file system is strictly limited to {TEST_DIR}.Any query/command/request beyond that will not be processed.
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

def extract_text(content) -> str:
    """Extract text from message content blocks."""
    if not isinstance(content, list):
        return str(content)
    return "\n".join(getattr(b, "text", "") for b in content if getattr(b, "type", None) == "text")

def spawn_subagent(description: str):
    """Spawn a subagent with fresh messages[], return summary only."""
    from .tool_registry import TOOL_HANDLERS

    print(f"\n\033[35m[Subagent spawned]\033[0m")
    messages = [
        {"role": "system", "content": SYSTEM_MESSAGE},
        {"role": "user", "content": description},
    ]

    for _ in range(30): #Hard limit
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=SUB_TOOLS
        )
        response = response.choices[0].message
        messages.append(response.model_dump(exclude_none=True))
        if not response.tool_calls:
            trigger_hook("Stop", messages)
            break

        for tool_call in response.tool_calls:
            tool_name = tool_call.function.name
            handler = TOOL_HANDLERS.get(tool_name)
            if callable(handler):
                import json
                args = json.loads(tool_call.function.arguments)
    
                # PreToolUse Hook
                response = trigger_hook("PreToolUse", tool_call.function)
                if response:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": "Permission Denied"
                    })
                    continue                    
    
                output = handler(**args)
    
                # PostToolUse Hook
                trigger_hook("PostToolUse", tool_call.function, output)
    
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": output
                })

    result = messages[-1]["content"]
    if not result:
        for msg in reversed(messages):
            if msg["role"] == "assistant":
                result = extract_text(msg["content"])
                if result:
                    break
        if not result:
            result = "Subagent stopped after 30 turns without final answer."
    print(f"\033[35m[Subagent done]\033[0m")
    return result
