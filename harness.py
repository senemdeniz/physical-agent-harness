import asyncio, base64, json, os
import openai
import websockets
from openai import AsyncOpenAI

client = AsyncOpenAI(base_url="http://localhost:11434/v1", api_key="ollama", max_retries=0)
MODEL = "qwen3.5:9b"
MAX_TURNS = 15
RETRY_WAITS = [2, 5, 10]

RETRYABLE = (openai.APIConnectionError, openai.APITimeoutError,
             openai.RateLimitError, openai.InternalServerError)

SYSTEM_PROMPT = (
    "You are a careful engineer working on a Linux machine. "
    "Use your tools to solve the task. Compute with code, not by hand. "
    "If the task asks for a file, write it with write_file, then read it back to check it. "
    "When you are done, reply with a short final answer and no tool calls."
)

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

def parse_args(raw):
    try:
        args = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        return None, f"error: the arguments are not valid JSON ({exc}). Send the call again."
    if not isinstance(args, dict):
        return None, "error: the arguments must be a JSON object. Send the call again."
    return args, None

async def ask_model(messages):
    for wait in RETRY_WAITS:
        try:
            return await client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)
        except RETRYABLE as exc:
            print(f"  model call failed ({type(exc).__name__}); retrying in {wait} s...")
            await asyncio.sleep(wait)
    return await client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)

async def run_agent(instruction, run_tool):
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": instruction},
    ]
    for turn in range(MAX_TURNS):
        response = await ask_model(messages)
        message = response.choices[0].message

        if not message.tool_calls:
            return message.content or ""

        calls = []
        for tc in message.tool_calls:
            args, error = parse_args(tc.function.arguments)
            calls.append((tc, args, error))

        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function",
                 "function": {"name": tc.function.name,
                              "arguments": json.dumps(args) if args is not None else "{}"}}
                for tc, args, error in calls
            ],
        })

        for tc, args, error in calls:
            if error:
                output = error
            else:
                print(f"[turn {turn}] {tc.function.name}: {args.get('command') or args.get('path')}")
                output = await run_tool(tc.function.name, args)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": output})

    return "No answer: the agent ran out of turns."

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
        try:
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
        except KeyError as exc:
            return f"error: the call to {name} is missing the argument {exc}. Send the call again."

    try:
        final_answer = await run_agent(task["instruction"], run_tool)
    except Exception as exc:
        final_answer = f"The harness stopped early because of an error: {type(exc).__name__}: {exc}"
        print("ERROR:", final_answer)

    await ws.send(json.dumps({"type": "done", "final_message": final_answer}))

async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(solve_task, "0.0.0.0", port, ping_interval=None):
        print(f"Harness listening on port {port}...")
        await asyncio.Future()

asyncio.run(main())