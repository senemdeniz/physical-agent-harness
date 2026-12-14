import asyncio, json, subprocess
import websockets

async def main():
    async with websockets.connect("ws://localhost:8765") as ws:
        await ws.send(json.dumps({
            "type": "task", "protocol": 1, "session": "test1",
            "instruction": "List the files in this folder.",
            "workdir": ".", "limits": {}, "mcp_servers": []
        }))
        async for raw in ws:
            message = json.loads(raw)
            print("From harness:", message["type"])
            if message["type"] == "exec":
                result = subprocess.run(message["command"], shell=True,
                                        capture_output=True, text=True)
                await ws.send(json.dumps({
                    "type": "result", "id": message["id"],
                    "exit_code": result.returncode,
                    "output": result.stdout + result.stderr,
                    "truncated": False, "timed_out": False
                }))
            elif message["type"] == "done":
                print("Task finished. Final message:\n" + message["final_message"])
                break

asyncio.run(main())