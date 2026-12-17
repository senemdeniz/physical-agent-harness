import asyncio, json, subprocess
import websockets

WORKDIR = "workspace"

TASK = (
    "The file beams.csv lists simply supported beams with uniformly distributed loads. "
    "For each beam, compute the maximum bending moment M = w * L^2 / 8 in kN*m. "
    "Report the result for every beam."
)

async def main():
    async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
        await ws.send(json.dumps({
            "type": "task", "protocol": 1, "session": "test1",
            "instruction": TASK,
            "workdir": WORKDIR, "limits": {}, "mcp_servers": []
        }))
        async for raw in ws:
            message = json.loads(raw)
            if message["type"] == "exec":
                print(f"\nHarness wants to run: {message['command']}")
                if input("Run it? [y/N] ").strip().lower() == "y":
                    result = subprocess.run(message["command"], shell=True, cwd=WORKDIR,
                                            capture_output=True, text=True, timeout=60)
                    # ★ cwd=WORKDIR: komut proje klasöründe değil, workspace/ içinde çalışır.
                    exit_code, output = result.returncode, result.stdout + result.stderr
                else:
                    exit_code, output = 1, "Refused by the evaluator."
                print(output)
                await ws.send(json.dumps({
                    "type": "result", "id": message["id"],
                    "exit_code": exit_code, "output": output,
                    "truncated": False, "timed_out": False
                }))
            elif message["type"] == "done":
                print("\nTask finished. Final message:\n" + message["final_message"])
                break

asyncio.run(main())