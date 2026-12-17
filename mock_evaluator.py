import asyncio, base64, json, os, subprocess
import websockets

WORKDIR = os.path.realpath("workspace")

TASK = (
    "The file beams.csv lists simply supported beams with uniformly distributed loads. "
    "For each beam, compute the maximum bending moment M = w * L^2 / 8 in kN*m, "
    "keeping three decimal places. "
    "Write a short calculation report to report.md: the formula, the units, and a table of results."
)

def inside_workspace(path):
    full = os.path.realpath(os.path.join(WORKDIR, path))
    if full == WORKDIR or full.startswith(WORKDIR + os.sep):
        return full
    return None

def ask(question):
    return input(question + " [y/N] ").strip().lower() == "y"

def handle_exec(message):
    print(f"\nHarness wants to run: {message['command']}")
    if not ask("Run it?"):
        return {"exit_code": 1, "output": "Refused by the evaluator.", "truncated": False, "timed_out": False}
    result = subprocess.run(message["command"], shell=True, cwd=WORKDIR,
                            capture_output=True, text=True, timeout=60)
    output = result.stdout + result.stderr
    print(output)
    return {"exit_code": result.returncode, "output": output, "truncated": False, "timed_out": False}

def handle_read_file(message):
    print(f"\nHarness reads: {message['path']}")
    path = inside_workspace(message["path"])
    if path is None:
        return {"ok": False, "error": "the path is outside the workspace"}
    if not os.path.isfile(path):
        return {"ok": False, "error": "no such file"}
    with open(path, "rb") as f:
        data = f.read()
    return {"ok": True, "content_b64": base64.b64encode(data).decode("ascii"),
            "size": len(data), "truncated": False}

def handle_write_file(message):
    data = base64.b64decode(message["content_b64"])
    print(f"\nHarness wants to write {len(data)} bytes to: {message['path']}")
    print("-----")
    print(data.decode("utf-8", "replace")[:800])
    print("-----")
    path = inside_workspace(message["path"])
    if path is None:
        return {"ok": False, "error": "the path is outside the workspace"}
    if not ask("Write it?"):
        return {"ok": False, "error": "Refused by the evaluator."}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return {"ok": True, "size": len(data)}

HANDLERS = {"exec": handle_exec, "read_file": handle_read_file, "write_file": handle_write_file}
# ★ Mesaj türü → onu işleyen fonksiyon. Harness'teki run_tool fikrinin değerlendirici tarafındaki karşılığı.

async def main():
    async with websockets.connect("ws://localhost:8765", ping_interval=None) as ws:
        await ws.send(json.dumps({
            "type": "task", "protocol": 1, "session": "test1",
            "instruction": TASK,
            "workdir": WORKDIR, "limits": {}, "mcp_servers": []
        }))
        async for raw in ws:
            message = json.loads(raw)
            if message["type"] in HANDLERS:
                reply = HANDLERS[message["type"]](message)
                await ws.send(json.dumps({"type": "result", "id": message["id"], **reply}))
                # ★ **reply: reply sözlüğündeki bütün alanları bu mesaja ekle.
            elif message["type"] == "done":
                print("\nTask finished. Final message:\n" + message["final_message"])
                break

asyncio.run(main())