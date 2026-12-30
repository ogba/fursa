# Fursa فرصة

Fursa helps a company answer one question: **should we bid for this tender?**

An AI agent reads the tender, checks our people, papers and costs, and gives advice. You watch every step, and you decide.

All data is mock data: the tenders, the rules, the company and the past bids.

## Start

You need Docker and `make`.

```
make setup
```

The first start downloads about 3 GB. Then open:

- the app: http://localhost:8080
- Langfuse: http://localhost:3000 (login: `demo@fursa.example`, password: `fursa-local`)

It works without an OpenAI key: simple built-in rules pick the next step, and everything else is the same. To use an AI model, put `OPENAI_API_KEY` in `.env` and run `make demo`.

| Command | What it does |
|---|---|
| `make demo` | start, or pick up changes in `.env` |
| `make reset-demo` | delete all runs and start fresh |
| `make test` | run the tests |
| `make stop` | stop, and keep the data |

## Use it

1. **Choose** a tender from the list, or use your own text or PDF file.
2. **Watch the agent.** You see where it is, which tool it calls, why, and what it found.
3. **Decide.** Agree, disagree, or ask it to look again.

**History** keeps every analysis. Open the result, see how the agent got there, play it again, or analyse again. In **Our company** you can make people busy and see the advice change.

## How it works

```
You  →  the agent (LangGraph)  →  the tools (MCP server)  →  PostgreSQL, Qdrant
                  ↓
        the record (Langfuse)
```

The agent is a small graph:

```
think → use tools → think → ... → check the answer → you decide
  ↑                                      |                |
  +---------- the answer is wrong -------+                |
  +---------- "look again" -------------------------------+
```

- **LangGraph** runs the steps and saves the place after each one. If the server stops, press Continue.
- **MCP** connects the agent to its tools. The tools run in their own container. The agent asks the server which tools exist.
- **Langfuse** records each step, how long it took, the model's cost, and your decision.
- **Search** in the rules uses meaning and exact words together.
- **The prediction model** (scikit-learn) learned the chance to win from 600 mock past bids.
- **The checks** are plain code. They compare the answer with what the tools found. A wrong answer goes back to the agent.

The tools only read and calculate. They can't send a bid or write to anyone.

## Where is what

| File in `backend/app` | What is in it |
|---|---|
| `agent.py` | the graph |
| `brains.py`, `offline.py` | who thinks: the AI model, or the built-in rules |
| `tools.py` | the nine tools |
| `mcp_server.py`, `mcp_client.py` | both sides of MCP |
| `answer.py` | the answer and its checks |
| `tracing.py` | Langfuse |
| `rag.py`, `predict.py` | search, and the prediction model |
| `runs.py`, `main.py` | runs, and the API |

The screens are in `frontend/src`. The mock data and the agent's instructions are in `data`. Settings are in `.env`; see `.env.example`.

## Limits

- The built-in rules only understand simple sentences, like the ones in the mock documents. What they can't read becomes "not clear".
- The passwords in `compose.yaml` and `.env.example` are for your own computer. Change them before you put this on a server.
- There is no login.
