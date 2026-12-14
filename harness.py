import asyncio, json, os
import websockets
from openai import AsyncOpenAI

client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:9b"
MAX_TURNS = 10

SYSTEM_PROMPT = (
    "You are a helpful engineer working on a Linux machine. "
    "Use your tools to solve the task. "
    "When you are done, reply with a short final answer and no tool calls."
)

TOOLS = [{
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

async def solve_task(ws):
    task = json.loads(await ws.recv())
    print("Task received:", task["instruction"])

    counter = 0

    async def call(request):
        nonlocal counter
        counter += 1
        request["id"] = str(counter)
        await ws.send(json.dumps(request))
        while True:
            message = json.loads(await ws.recv())
            if message.get("type") == "result" and message.get("id") == request["id"]:
                return message

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task["instruction"]},
    ]
    final_answer = "No answer: the agent ran out of turns."

    for turn in range(MAX_TURNS):
        response = await client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)
        message = response.choices[0].message

        if not message.tool_calls:
            final_answer = message.content or ""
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
            print(f"[turn {turn}] running: {command}")
            result = await call({"type": "exec", "command": command})
            output = f"exit code {result['exit_code']}\n{result['output']}"
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": output})

    await ws.send(json.dumps({"type": "done", "final_message": final_answer}))

async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(solve_task, "0.0.0.0", port, ping_interval=None):
        print(f"Harness listening on port {port}...")
        await asyncio.Future()

asyncio.run(main())