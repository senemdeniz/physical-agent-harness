import json, os
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama",
)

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
    {"role": "system", "content": "You are a helpful engineer working on a Linux machine. Use your tools to solve the task."},
    {"role": "user", "content": "Hi, How are you?"},
]

response = client.chat.completions.create(
    model="qwen3.5:9b",
    messages=messages,
    tools=tools,
)

message = response.choices[0].message
print("Model text:", message.content)
print("Tool calls:")
for tool_call in message.tool_calls or []:
    print(" -", tool_call.function.name, json.loads(tool_call.function.arguments))
print("Tokens:", response.usage.prompt_tokens, "in,", response.usage.completion_tokens, "out")