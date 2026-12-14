import json, subprocess
from openai import OpenAI

client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:9b"

tools = [{
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a bash command and return its output.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
}]

messages = [
    {"role": "system", "content": "You are a helpful engineer working on a Linux machine. Use your tools to solve the task. When you are done, reply with a short final answer and no tool calls."},
    {"role": "user", "content": "Which Python files are in this folder, and how many lines does each one have?"},
]

for turn in range(10):
    response = client.chat.completions.create(model=MODEL, messages=messages, tools=tools)
    message = response.choices[0].message

    if not message.tool_calls:
        print("\nFINAL ANSWER:\n" + (message.content or ""))
        break

    messages.append({
        "role": "assistant",
        "content": message.content or "",
        "tool_calls": [
            {"id": tc.id, "type": "function",
             "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
            for tc in message.tool_calls
        ],
    })

    for tool_call in message.tool_calls:
        command = json.loads(tool_call.function.arguments)["command"]
        print(f"\n[turn {turn}] model wants to run: {command}")
        if input("Run it? [y/N] ").strip().lower() != "y":
            output = "The user refused to run this command."
        else:
            result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=60)
            output = result.stdout + result.stderr
        print(output)
        messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": output})
else:
    print("Stopped: too many turns.")