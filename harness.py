import asyncio, base64, json, os
import websockets
from openai import AsyncOpenAI

client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
MODEL = "qwen3.5:9b"
MAX_TURNS = 15

SYSTEM_PROMPT = (
    "You are a careful engineer working on a Linux machine. "
    "Use your tools to solve the task. Compute with code, not by hand. "
    "If the task asks for a file, write it with write_file, then read it back to check it. "
    "When you are done, reply with a short final answer and no tool calls."
)
# ★ İki yeni kural: hesabı kodla yap; dosya yazdıysan geri okuyup kontrol et.

def tool(name, description, params):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {p: {"type": "string"} for p in params},
                "required": list(params),
            },
        },
    }

TOOLS = [
    tool("bash", "Run a bash command in the task folder and return its exit code and output.", ["command"]),
    tool("read_file", "Read a text file and return its content.", ["path"]),
    tool("write_file", "Create or overwrite a text file with the given content.", ["path", "content"]),
]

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

    async def run_tool(name, args):
        if name == "bash":
            result = await call({"type": "exec", "command": args["command"]})
            return f"exit code {result['exit_code']}\n{result['output']}"

        if name == "read_file":
            result = await call({"type": "read_file", "path": args["path"]})
            if not result["ok"]:
                return f"error: {result.get('error', 'cannot read the file')}"
            return base64.b64decode(result["content_b64"]).decode("utf-8", "replace")  

        if name == "write_file":
            data = base64.b64encode(args["content"].encode("utf-8")).decode("ascii")
            result = await call({"type": "write_file", "path": args["path"],
                                 "content_b64": data, "append": False})
            if not result["ok"]:
                return f"error: {result.get('error', 'cannot write the file')}"
            return f"wrote {result['size']} bytes to {args['path']}"

        return f"error: there is no tool named {name}"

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
            name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)
            print(f"[turn {turn}] {name}: {args.get('command') or args.get('path')}")
            # ★ Artık sadece komutu değil, araç adını ve dosya yolunu da yazdırıyoruz.
            output = await run_tool(name, args)
            # ★ Tek satır: hangi araç olursa olsun run_tool halleder.
            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": output})

    await ws.send(json.dumps({"type": "done", "final_message": final_answer}))

async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(solve_task, "0.0.0.0", port, ping_interval=None):
        print(f"Harness listening on port {port}...")
        await asyncio.Future()

asyncio.run(main())