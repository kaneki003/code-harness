from .bash import run_bash
from .edit import run_edit
from .glob import run_glob
from .read import run_read
from .web_search import run_web_search
from .web_fetch import run_web_fetch
from .memory import create_memory, list_memories
from .write import run_write
from .todo import get_task, list_tasks, create_task, claim_task, complete_task
from .subagent import spawn_subagent
from .load_skill import load_skill
from code_harness.concurrency.background_task import check_background_tasks, wait_background_tasks
from code_harness.memory.memory_manager import MEMORY_TYPES
from code_harness.memory.memory_registry import memory_enabled

MEMORY_TOOLS = {"create_memory", "list_memories"}


def available_tools():
    if memory_enabled():
        return TOOLS
    return [tool for tool in TOOLS if tool["function"]["name"] not in MEMORY_TOOLS]

TOOL_HANDLERS = {
    "bash": run_bash,
    "edit": run_edit,
    "read": run_read,
    "write": run_write,
    "glob": run_glob,
    "web_search": run_web_search,
    "web_fetch": run_web_fetch,
    "create_memory": create_memory,
    "list_memories": list_memories,
    "create_task": create_task,
    "get_task": get_task,
    "list_tasks": list_tasks,
    "claim_task": claim_task,
    "complete_task": complete_task,
    "sub_agent": spawn_subagent,
    "skill": load_skill,
    "check": check_background_tasks,
    "wait": wait_background_tasks,
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": (
                "Run a shell command. Set run_in_background=true only when "
                "execution should continue separately; use check or wait to manage it."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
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
            "description": (
                "Read workspace files or full tool outputs at paths printed by the harness. "
                "Use start_line and limit for line ranges, or "
                "start_char and char_limit to inspect a character range within those lines."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "limit": {"type": "integer"},
                    "start_line": {"type": "integer"},
                    "start_char": {"type": "integer"},
                    "char_limit": {"type": "integer"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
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
                    "content": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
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
                    "new_text": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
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
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["pattern"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web. Each JSON result includes rank (1 is highest), title, URL and snippet. "
                "Use web_fetch to read a full page."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_results": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 10,
                        "default": 5,
                    },
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["query"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_fetch",
            "description": (
                "Fetch a public HTTP(S) URL and extract the page's readable text. "
                "For large pages, use read on the saved full output."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["url"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_memory",
            "description": (
                "Save a durable fact for future sessions in this workspace when the user "
                "explicitly asks you to remember it. Never store secrets."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Short name for the memory."},
                    "description": {"type": "string", "description": "Summary for future recall."},
                    "type": {"type": "string", "enum": list(MEMORY_TYPES)},
                    "content": {"type": "string", "description": "The fact to remember."},
                },
                "required": ["name", "description", "type", "content"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_memories",
            "description": (
                "List all active memories for this workspace with their full contents as JSON. "
                "Use read on the saved output for large lists."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Create a new task with optional blockedBy dependencies.",
            "parameters": {
                "type": "object",
                "properties": {
                    "subject": {
                        "type": "string",
                    },
                    "description": {
                        "type": "string",
                    },
                    "blockedBy": {
                        "type": "array",
                        "items": {
                            "type": "string"
                        }
                    },
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["subject"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_task",
            "description": "Get full details of a specific task by ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                    },
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["task_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "list_tasks",
            "description": "List all tasks with status, owner, and dependencies.",
            "parameters": {
                "type": "object",
                "properties": {
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": [],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "claim_task",
            "description": "Claim a pending task. Sets owner, changes status to in_progress.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                    },
                    "owner": {
                        "type": "string",
                    },
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["task_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "complete_task",
            "description": "Complete an in-progress task. Reports unblocked downstream tasks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "string",
                    },
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["task_id"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "sub_agent",
            "description": "Spawn a subagent with a pre-defined task",
            "parameters": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["description"],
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
                    "skill_name": {"type": "string"},
                    "run_in_background": {
                        "type": "boolean",
                        "description": "Run this tool in the background when true.",
                    },
                },
                "required": ["skill_name"],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check",
            "description": "Check the status of background tasks without waiting. Optionally provide a task ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                },
                "required": [],
                "additionalProperties": False
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "wait",
            "description": "Wait for one background task, or all background tasks, and return their results.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "string"},
                },
                "required": [],
                "additionalProperties": False
            }
        }
    }
]
