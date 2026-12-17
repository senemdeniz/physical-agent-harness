# physical-agent-harness

A small AI agent harness I'm building from scratch to understand how agents actually work under the hood.

This is a personal learning project. The plan is to build it in two stages:

1. **Engineering agent:** an agent that reads project files, runs calculations, and writes reports (structural, civil, mechanical tasks).
2. **Robotics agent:** the same core harness, moved into a physics simulation where the world doesn't wait for the model to think.

The protocol is inspired by Google's [Physical-Engineering's Last Exam (PLE)](https://github.com/google-research/ple) benchmark. I'm not using its tasks; I write my own small test tasks instead.

---

## How it works

Three parts talk to each other:

```
mock_evaluator.py  <-- WebSocket -->  harness.py  <-- HTTP -->  Ollama (local model)
   (the "box")                        (the manager)              (the brain)
```

- **The evaluator** owns the environment. It sends a task, runs commands, reads and writes files inside `workspace/`, and asks me before anything runs.
- **The harness** sits in the middle. It asks the model what to do next, turns the model's tool calls into requests for the evaluator, and feeds the results back.
- **The model** decides what to do, but it can't touch anything directly. It can only ask.

The model and the evaluator never talk to each other. Everything goes through the harness.

### The agent loop

```
1. ask the model            -> ask_model(messages)
2. no tool calls?           -> that's the final answer, stop
3. save the model's request -> messages.append(assistant ...)
4. run the tool             -> run_tool(...)
5. save the result          -> messages.append(tool ...)
   repeat (at most MAX_TURNS times)
```

The `messages` list is the agent's memory. The model re-reads the whole list every turn.

### Tools

| Tool | What it does | Protocol message |
|---|---|---|
| `bash` | Runs a shell command in `workspace/` | `exec` |
| `read_file` | Reads a file | `read_file` |
| `write_file` | Creates or overwrites a file | `write_file` |

### Protocol messages

| Message | Direction | Meaning |
|---|---|---|
| `task` | evaluator -> harness | here's your task |
| `exec`, `read_file`, `write_file` | harness -> evaluator | please do this |
| `result` | evaluator -> harness | answer to a request (matched by `id`) |
| `done` | harness -> evaluator | finished, here's the final answer |

---

## Files

| File | What it is |
|---|---|
| `harness.py` | The agent itself |
| `mock_evaluator.py` | A fake evaluator for local testing |
| `workspace/beams.csv` | Data for the first test task |
| `async_demo.py` | async/await warm-up exercise |
| `model_test.py` | First single call to the model |
| `agent_loop_local.py` | First agent loop, before it was connected to the harness |

The last three are learning steps. I kept them to show how the project grew.

---

## Running it

You need Python 3.12 and [Ollama](https://ollama.com).

```bash
# 1. get a local model
ollama pull qwen3.5:9b

# 2. set up the environment (once)
python -m venv .venv
source .venv/bin/activate
python -m pip install websockets openai
```

Then open two terminals (run `source .venv/bin/activate` in both):

```bash
# terminal 1: start the harness (it keeps running)
python harness.py

# terminal 2: send it a task
python mock_evaluator.py
```

The evaluator asks before running each command or writing each file. Type `y` to allow.

To try a different task, change `TASK` in `mock_evaluator.py`. The harness doesn't need a restart for that.

### The first task

`workspace/beams.csv` lists three simply supported beams. The agent has to compute the maximum bending moment for each one (`M = w * L^2 / 8`) and write a short report to `workspace/report.md`.

Expected results: B1 = 56.250, B2 = 50.625, B3 = 72.000 kN·m.

---

## What I learned so far

**About the code**

- **async/await:** a blocking call (`time.sleep`, `input`, a sync API call) freezes the whole program. That's why the harness uses `AsyncOpenAI`.
- **Matching by id:** every request gets an `id`, and the answer comes back with the same `id`.
- **Tool calling:** the model only *asks* to run a tool. Running it is the harness's job.
- **Separate responsibilities:** the loop doesn't know how tools work; `run_tool` does. Adding a tool doesn't touch the loop.
- **Robustness:** bad arguments go back to the model as error messages, temporary errors are retried (2 s, 5 s, 10 s), and the harness *always* sends `done`, even when something breaks.

**About agents**

- The same task can take a different path every run (`find` once, `ls -la` the next). One run doesn't tell you much.
- When I refused a command, the model tried the same idea three different ways instead of asking why. Agents get stuck like this, which is why a turn limit matters.
- One sentence in the system prompt can change behavior a lot. "Compute with code, not by hand" made it use Python; "read it back to check it" made it verify its own report.
- Small mistakes slip through when the answer looks reasonable. With `:.2f` the model reported 50.62 instead of 50.625, and nothing flagged it.

---

## Known limitations

- `bash` can still leave `workspace/` (for example `cat ../harness.py`). Real isolation needs a container.
- No context management. Long tasks could overflow the model's context window.
- Long tool outputs aren't trimmed.
- No time budget for tasks.
- Only one test task, and no automatic scoring yet.
- The only verification is the model checking its own work.

---

## Roadmap

- [x] WebSocket protocol, model-free harness, mock evaluator
- [x] First model call with tool calling
- [x] Agent loop connected to the harness
- [x] Sandbox folder, `read_file` / `write_file`, error handling and retries
- [ ] More test tasks (unit traps, multiple files, missing data) and automatic scoring
- [ ] Planner -> worker -> verifier
- [ ] Stage 2: a simple physics simulation and real-time control
