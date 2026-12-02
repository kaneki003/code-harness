"""A scripted fake OpenAI client so tests need no API key or credits."""
import json
from types import SimpleNamespace as NS

def tool_call(name, args, id="call_1"):
    return NS(id=id, type="function", function=NS(name=name, arguments=json.dumps(args)))

class FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content, self.tool_calls = content, tool_calls
    def model_dump(self, exclude_none=True):
        d = {"role": "assistant"}
        if self.content is not None: d["content"] = self.content
        if self.tool_calls:
            d["tool_calls"] = [{"id": t.id, "type": "function",
                "function": {"name": t.function.name, "arguments": t.function.arguments}} for t in self.tool_calls]
        return d

class FakeClient:
    """script: list of FakeMessage returned in order; consumed only by main-agent calls; helper calls get '[]'."""
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.chat = NS(completions=NS(create=self._create))
    def _create(self, **request):
        self.requests.append(json.loads(json.dumps(request, default=str)))
        # Main-agent calls pass `tools`; memory/summary helper calls do not -> answer "[]".
        if "tools" in request and self.script:
            msg = self.script.pop(0)
        else:
            msg = FakeMessage(content="[]")
        return NS(choices=[NS(message=msg)], usage=NS(prompt_tokens=1, completion_tokens=1, total_tokens=2))
