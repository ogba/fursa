# Fursa فرصة

Fursa helps a company answer one question: **should we bid for this tender?**

An AI agent reads the tender, checks our people, papers and costs, and gives advice. You watch every step, and you decide.

The first tenders in the list are real public documents, with the logo from the file. Our company, the rules, the partners and the past bids are invented. So are the six practice tenders.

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

1. **Choose** a tender from the list, or use your own PDF or text file. Three real ones are ready in `tenders-to-upload`.
2. **Watch the agent.** You see where it is, which tool it calls, why, and what it found.
3. **Decide.** Agree, disagree, or ask it to look again.

**History** keeps every analysis. Open the result, see how the agent got there, play it again, or analyse again. In **Our company** you can make people busy or change the money rules, and see the advice change.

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
- **Real tenders** often have no numbered requirements and no budget. The agent copies the requirements out of the document, and code checks that the words are really there. Then it plans a team, and a tool works out our price.
- **The checks** are plain code. They compare the answer with what the tools found. A wrong answer goes back to the agent.

The tools only read, calculate and list requirements. They can't send a bid or write to anyone.

## Where is what

| File in `backend/app` | What is in it |
|---|---|
| `agent.py` | the graph |
| `brains.py`, `offline.py` | who thinks: the AI model, or the built-in rules |
| `tools.py` | the ten tools |
| `store.py` | the files: text, pages, logo, requirements |
| `mcp_server.py`, `mcp_client.py` | both sides of MCP |
| `answer.py` | the answer and its checks |
| `tracing.py` | Langfuse |
| `rag.py`, `predict.py` | search, and the prediction model |
| `runs.py`, `main.py` | runs, and the API |

The screens are in `frontend/src`. The company, the tenders and the agent's instructions are in `data`. The links to the original documents are in `data/real_tenders.json`. `data/make_documents.py` makes the PDF files of the practice tenders. Settings are in `.env`; see `.env.example`.

## Limits

- The built-in rules only understand simple sentences, like the ones in the practice tenders. For a real tender, use an OpenAI key. What they can't read becomes "not clear".
- The passwords in `compose.yaml` and `.env.example` are for your own computer. Change them before you put this on a server.
- With a key, the text of a tender goes to OpenAI: the first pages when you upload it, and all of it when you start the agent.
- A scanned document without text does not work.
- There is no login.
