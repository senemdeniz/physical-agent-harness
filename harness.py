import asyncio, json, os
import websockets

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

    commands = ["ls -la", "python --version", "nonexistent_command"]
    summary = ""
    for command in commands:
        result = await call({"type": "exec", "command": command})
        summary += f"$ {command}  (exit code {result['exit_code']})\n{result['output']}\n"

    await ws.send(json.dumps({"type": "done", "final_message": summary}))

async def main():
    port = int(os.environ.get("PORT", 8765))
    async with websockets.serve(solve_task, "0.0.0.0", port, ping_interval=None):
        print(f"Harness listening on port {port}...")
        await asyncio.Future()

asyncio.run(main())