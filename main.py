import os
import subprocess
from dotenv import load_dotenv
from openai import OpenAI

try:
    import readline
    readline.parse_and_bind('set bind-tty-special-chars off')
    readline.parse_and_bind('set input-meta on')
    readline.parse_and_bind('set output-meta on')
    readline.parse_and_bind('set convert-meta off')
except ImportError:
    print("Error in setting up typing interface")
    pass

load_dotenv()
API_KEY = os.getenv("API_KEY")
MODEL = os.getenv("MODEL")
SYSTEM_MESSAGE = f"""
You are a coding agent operating in: {os.getcwd()}.

Rules:
- For greetings and simple questions, respond directly without using bash.
- Use bash only when the user's request requires inspecting or modifying files,
  running commands, or performing other local actions.
- For coding tasks, inspect only the files necessary to complete the task.
- Do not explore the entire repository unless explicitly asked.
- After receiving sufficient command output, stop using tools and answer the user.
- Never repeat a command unless necessary to make progress.
- Keep responses concise.
"""

client = OpenAI(
    base_url= "https://openrouter.ai/api/v1",
    api_key= API_KEY
)

TOOLS = [{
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
}]

def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command detected"
    try:
        r = subprocess.run(command, shell=True, cwd=os.getcwd(),
                            capture_output=True, text=True, timeout=120)
        out = (r.stdout+r.stderr).strip()
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: Execution took too long to respond"
    except (FileNotFoundError, OSError) as e:
        return f"Error: {e}"

def agent_loop(messages: list):
    while True:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            extra_body={"reasoning": {"enabled": True}},
            tools=TOOLS
        )
        response = response.choices[0].message
        messages.append(response.model_dump(exclude_none=True))

        if not response.tool_calls:
            return

        for tool_call in response.tool_calls:
            if tool_call.function.name == "bash":
                import json

                args = json.loads(tool_call.function.arguments)
                command = args["command"]

                print(f"\033[33m$ {command}\033[0m")
                output = run_bash(command)
                print(output[:200])

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": output
                })

if __name__ == "__main__":
    print("s01: Agent Loop")
    history = [{
        "role": "system",
        "content": SYSTEM_MESSAGE
    }]
    while True:
        try:
            query = input("\033[36ms01 >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            break
        if query.strip().lower() in ("q", "exit", ""):
            break
        history.append({"role": "user", "content": query})
        agent_loop(history)
        # Print the model's final text response
        response_content = history[-1]["content"]
        print(response_content)
        print()