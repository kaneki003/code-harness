"""Tiny OpenAI-compatible server for end-to-end tests. Usage: python fake_server.py PORT"""
import json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer

def completion_body(message, usage, stream):
    base = {"id": "x", "created": 0, "model": "m"}
    if stream:
        base["object"] = "chat.completion.chunk"
        for index, call in enumerate(message.get("tool_calls") or []):
            call["index"] = index
        chunks = [
            {**base, "choices": [{"index": 0, "delta": message}]},
            {**base, "choices": [], "usage": usage},
        ]
        data = "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks)
        return "text/event-stream", (data + "data: [DONE]\n\n").encode()
    body = {**base, "object": "chat.completion", "usage": usage,
            "choices": [{"index": 0, "finish_reason": "stop", "message": message}]}
    return "application/json", json.dumps(body).encode()

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        msgs = req.get("messages", [])
        if "tools" not in req:
            msg = {"role": "assistant", "content": "[]"}
        elif any(m["role"] == "tool" for m in msgs):
            msg = {"role": "assistant", "content": "All done: created hello.txt"}
        else:
            msg = {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function",
                   "function": {"name": "write", "arguments": json.dumps({"path": "hello.txt", "content": "hi"})}}]}
        usage = {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}
        content_type, body = completion_body(msg, usage, req.get("stream"))
        self.send_response(200); self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
