import os
from dotenv import load_dotenv
from pathlib import Path
load_dotenv()

PERSIST_THRESHOLD = 2000
MESSAGES_COUNT_THRESHOLD = 50
TOOL_RESULTS_DIR = Path(os.getenv("TOOL_RESULTS_DIR"))


_is_tool_request = lambda message: message.get("role", "") == "assistant" and bool(message.get("tool_calls"))
_is_tool_result = lambda message: message.get("role", "") == "tool"

# L3: toolRequestBudget - persist large results to the disk
def _persists_large_output(message):
    output = message.get("content", "")
    if len(str(output)) <= PERSIST_THRESHOLD:
        return output
    
    TOOL_RESULTS_DIR.mkdir(parents= True, exist_ok= True)
    path = TOOL_RESULTS_DIR / f"{message.get('tool_call_id', '')}.txt"
    if not path.exists(): path.write_text(output)

    return f"<persisted-output>\nFull output: {path}\nPreview:\n{output[:2000]}\n</persisted-output>"    

def tool_result_budget(messages: list, max_bytes=200_000):
    total = 0
    results = []
    for i, message in enumerate(reversed(messages)):
        if _is_tool_result(message):
            siz = len(str(message.get("content", "")))
            results.append((siz, len(messages) - i - 1))
            total += siz

    if total <= max_bytes:
        return messages
    
    results.sort(reverse=True)
    for result in results:
        if total <= max_bytes:
            break
        messages[result[1]]["content"] = _persists_large_output(messages[result[1]])
        total -= result[0]
        total += len(str(messages[result[1]]["content"]))
    return messages

# L1: snip_compact - trimming messages from middle
def snip_compact(messages: list):
    if len(messages) <= MESSAGES_COUNT_THRESHOLD:
        return messages
    head = 3
    tail = len(messages) - (MESSAGES_COUNT_THRESHOLD - 3)
    if _is_tool_request(messages[head-1]):
        while _is_tool_result(messages[head]) and head < tail:
            head += 1
    if _is_tool_result(messages[tail]) and _is_tool_request(messages[tail-1]):
        tail -= 1
    snipped = tail - head
    placeholder = [{"role": "user", "content": f"[snipped {snipped} messages from conversation middle]"}]
    return messages[:head] + placeholder + messages[tail:]

def pre_processing(messages):
    messages[:] = tool_result_budget(messages)
    messages[:] = snip_compact(messages)