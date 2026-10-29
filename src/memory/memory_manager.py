from config import client, MODEL
from memory_registry import list_registry, selected_memories
import json

RELEVANT_CONTENT_LIMIT = 50_000
CONVERSATIONAL_LIMIT = 3

# Retriveing relevant memories based on user messages
def recent_user_messages(messages) -> str:
    recent_messages = []
    conversational_limit = CONVERSATIONAL_LIMIT
    for message in reversed(messages):
        if message.role == "user":
            recent_messages.append(message.content)
            conversational_limit -= 1
        if conversational_limit == 0:
            break
    return "-\n".join(recent_messages) if recent_messages else ""

def _extract_indices(response) -> list:
    content = response.choices[0].message.content
    indices = json.loads(content)
    return [index for index in indices if isinstance(index, int)]


def extract_relevant_memories(messages) -> str:
    request = recent_user_messages(messages)
    memories_catalog = list_registry()

    prompt = (
        "Select memory records that are relevant to the current user request. "
        "Return only a JSON array of catalog indices, such as [0, 2]. "
        "Return [] when none are relevant.\n\n"
        f"Current request:\n{request}\n\nMemory catalog:\n{memories_catalog[:12000]}"
    )

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages
        )
        indices = _extract_indices(response)
        return selected_memories(indices, RELEVANT_CONTENT_LIMIT)
    except:
        return f"Unexpected error occurred while discovering relevant memories"

def build_system(messages) -> str:
    relevant_memories = extract_relevant_memories(messages)
    return f"Some suggestive guidelines while doing this task:\n{relevant_memories}"