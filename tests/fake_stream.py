"""A scripted fake client that streams. Each script entry is a list of chunks (one model call)."""
from types import SimpleNamespace as NS


def chunk(content=None, tool_calls=None, reasoning=None, usage=None, empty=False):
    delta = NS(content=content, tool_calls=tool_calls, reasoning_content=reasoning)
    return NS(choices=[] if empty else [NS(delta=delta)], usage=usage)


def frag(index, id=None, name=None, arguments=None):
    return NS(index=index, id=id, function=NS(name=name, arguments=arguments))


class FakeStreamClient:
    def __init__(self, script, reject_stream_options=False, fail_with=None):
        self.script, self.requests = list(script), []
        self.reject_stream_options, self.fail_with = reject_stream_options, fail_with
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        if request.get("stream"):
            if self.fail_with is not None:
                raise self.fail_with
            if self.reject_stream_options and "stream_options" in request:
                error = Exception("unknown parameter stream_options")
                error.status_code = 400
                raise error
            return iter(self.script.pop(0))
        # non-streaming request (the fallback path)
        from tests.fake import FakeMessage
        return NS(choices=[NS(message=FakeMessage(content="fallback answer"))],
                  usage=NS(prompt_tokens=1, completion_tokens=1, total_tokens=2))