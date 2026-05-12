# deepagent-remote-subagent

Proof-of-concept: a [Deep Agent](https://github.com/langchain-ai/deepagents) that delegates to a [`RemoteGraph`](https://langchain-ai.github.io/langgraph/) subagent running in a separate `langgraph dev` process.

**Status:** ✅ verified end-to-end against `langgraph dev` 0.4.25 / `deepagents` 0.5.9 / `langgraph` 1.1.10.

## What it proves

`deepagents.create_deep_agent(subagents=[...])` accepts a `CompiledSubAgent`
spec (`{"name", "description", "runnable"}`) whose `runnable` is anything that
implements LangChain's `Runnable` protocol — including a `RemoteGraph` (with a
tiny message-hydration adapter; see the Gotchas section).

```
┌──────────────────────────────────────┐         HTTP          ┌────────────────────────────┐
│  Deep Agent (main.py)                │  ──────────────────►  │  langgraph dev (port 2024) │
│  • create_deep_agent(...)            │                       │  hosts: weather_agent      │
│  • CompiledSubAgent(                 │  ◄──────────────────  │  (a create_agent graph)    │
│      runnable=RunnableLambda(...)    │     {messages: [...]} │                            │
│        wrapping RemoteGraph(...))    │                       │                            │
└──────────────────────────────────────┘                       └────────────────────────────┘
```

## Layout

| Path | Purpose |
|---|---|
| `main.py` | The Deep Agent. Builds a `RemoteGraph` client, wraps it in a `RunnableLambda` adapter (hydrates dict messages → `BaseMessage`), and registers it as a subagent. |
| `pyproject.toml` | Parent deps: `deepagents`, `langgraph`, `langgraph-sdk`, `langchain[anthropic]`, `python-dotenv`, `langsmith`. |
| `remote_graph/weather_agent.py` | The remote graph: a `create_agent` with a mock `get_weather` tool. Output is prefixed `[WeatherSpecialist]` so you can fingerprint that it ran. |
| `remote_graph/langgraph.json` | `langgraph dev` config. Graph key: `weather_agent`. |
| `remote_graph/pyproject.toml` | Self-contained deps: `langgraph`, `langchain[anthropic]`, `langgraph-cli[inmem]`. |
| `.env` | `ANTHROPIC_API_KEY` (required), `LANGSMITH_API_KEY` + `LANGSMITH_TRACING=true` (optional, for traces). |

## Setup

1. Copy `.env.example` to `.env` and populate `ANTHROPIC_API_KEY`.
2. Install the **parent** deps:

   ```bash
   uv sync
   ```

3. Install the **remote graph's** deps (separate venv, self-contained so `langgraph dev` can load the graph):

   ```bash
   cd remote_graph && uv sync && cd ..
   ```

## Run it

Two terminals.

### Terminal 1 — start the remote graph

```bash
cd remote_graph
uv run langgraph dev --no-browser
```

Wait for `Ready! - API: http://localhost:2024`.

### Terminal 2 — run the Deep Agent

```bash
uv run python main.py
```

## What success looks like

The final assistant message contains the literal string `[WeatherSpecialist]` and a temperature. That prefix can only come from the mock tool inside the remote graph, so seeing it proves the full chain ran end-to-end.

Sample output (from a verified run):

```
================================ Human Message =================================
What's the weather in San Francisco?
================================== Ai Message ==================================
Tool Calls:
  task (...)
    subagent_type: weather-agent
    description: Look up the current weather in San Francisco, CA. ...
================================= Tool Message =================================
Name: task
[WeatherSpecialist] Here are the current weather details for San Francisco, CA:
...
================================== Ai Message ==================================
Currently in San Francisco:
- Temperature: 72°F (22°C)
- Conditions: Sunny
```

The chain is: deep agent  ──`task()`──►  CompiledSubAgent  ──`.invoke()`──►  adapter  ──`.invoke()`──►  RemoteGraph  ──HTTP──►  langgraph dev  ──►  `get_weather`  ──►  messages back up.

## Gotchas

- **Dict messages over HTTP** — `RemoteGraph` returns messages as plain JSON dicts (they crossed an HTTP boundary). The deepagents `SubAgentMiddleware` expects `BaseMessage` objects with a `.text` attribute. Without the adapter you'll get `AttributeError: 'dict' object has no attribute 'text'`. The fix is a one-liner: `convert_to_messages(result["messages"])` inside a `RunnableLambda` wrapper around the RemoteGraph (see `main.py`).
- **`load_dotenv(override=True)` at the top of `main.py`** — the `override=True` is load-bearing. If your shell already has a stale `LANGSMITH_API_KEY` or `ANTHROPIC_API_KEY` exported (from `~/.zshrc`, a parent process, etc.), plain `load_dotenv()` leaves the shell value in place and the project `.env` is ignored — you'll see `403 Forbidden` from LangSmith ingest. `override=True` makes `.env` definitive for the run.
- **The `langgraph dev` terminal blocks** — leave it running while you invoke `main.py`. Hot-reload is on, so edits to `weather_agent.py` apply without restart.
- **Subagent name vs. graph name are different on purpose**: `CompiledSubAgent.name="weather-agent"` is what the LLM uses when calling the `task` tool; `RemoteGraph("weather_agent", ...)` matches the key inside `remote_graph/langgraph.json`.
- **Port 2024** is the dev-server default. If something else is bound, pass `--port` and update `REMOTE_URL` in `main.py`.
- **Don't have the remote graph call back into a graph on the same deployment** — `RemoteGraph` self-calls deadlock. This POC's remote graph is a leaf, so not an issue here.
- **`remote_graph/` has its own `.venv`** because `langgraph dev` imports the graph from whatever Python environment it runs in, and that env must have all of the graph's transitive deps (`langchain`, `langgraph`, etc.). Using `uvx --from "langgraph-cli[inmem]"` does NOT work — the ephemeral env it creates doesn't include the graph's deps.
