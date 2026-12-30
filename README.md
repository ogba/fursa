# Fursa فرصة

Fursa helps a Saudi technology company answer one question: **should we bid for this government tender?**

Saudi agencies publish thousands of tenders on Etimad. Someone has to read each one, check certificates and staff, read the procurement law, and work out the profit. A wrong "yes" costs weeks. A missed tender costs a contract.

An AI agent does the reading and the checking. Code confirms its answer. A manager makes the decision.

## Start

You need Docker and `make`.

```bash
make setup        # first time: builds, downloads the tenders, trains the model, starts the app
```

Open http://localhost:8080. To use OpenAI, put your key in `.env` as `OPENAI_API_KEY` and run `make demo`.

| Command | What it does |
|---|---|
| `make demo` | Start the app, and pick up changes in `.env` |
| `make reset-demo` | Put the demo back to its starting point |
| `make test` | Run all tests |
| `make stop` | Stop, and keep the data |

Without a key the app still works, using simple written rules in place of the AI model. The *Activity and evidence* tab says which one made a recommendation.

The screens are in English and Arabic. New here? Read the [user guide](docs/ux/USER_GUIDE.md), or press *Guided demo* in the app.

![The answer for one tender](docs/ux/pictures/summary.png)

## How it works

```mermaid
flowchart LR
  T[Tender] --> A[Agent thinks]
  A -->|picks tools| B[Tools]
  B -->|results| A
  A -->|recommendation| C[Code checks it]
  C -->|problems| A
  C -->|passed| M[Manager decides]
  M -->|look again| A
  M --> H[Approved or rejected]
```

1. **The model reads.** It picks tools one step at a time: read the tender, search the law, check certificates, staff and projects, look for a partner, calculate the profit.
2. **Code checks.** Every claim is compared with the tool results. A quote must match the law word for word. A bid below the minimum margin is sent back.
3. **A person decides.** The agent has no tool to submit a bid, send a message or change company data.

| Part | Built with | File |
|---|---|---|
| Agent loop and approval | LangGraph, checkpoints in PostgreSQL | [agent.py](backend/app/agent.py) |
| AI model | OpenAI Responses API | [brains.py](backend/app/brains.py) |
| The agent's instructions | A text file you can edit | [instructions.md](data/instructions.md) |
| Tools | Plain Python functions | [tools.py](backend/app/tools.py) |
| Checks on the answer | Plain Python, no AI | [checks.py](backend/app/checks.py) |
| Law search | Qdrant, meaning and exact words together | [rag.py](backend/app/rag.py) |
| Prediction model | pandas and scikit-learn | [ml.py](backend/app/ml.py) |
| API and live updates | FastAPI, server-sent events | [main.py](backend/app/main.py) |
| Screens | React and TypeScript | [frontend/src](frontend/src), [design notes](docs/ux/DESIGN.md) |

## Settings

Everything you may want to change is in [`.env.example`](.env.example): the model, timeouts, legal limits, search size, prices and ports. The company and the demo stories are JSON files in [`data/demo`](data/demo).

## What is real and what is not

| Real | Fictional |
|---|---|
| 11,735 tender listings from Etimad | The company, its people, costs and certificates |
| The 2019 and 2026 procurement laws and their regulations | The partners |
| The training data and the accuracy numbers | The requirement documents, marked "Simulated" in the app |

Sources: [etimad-tender-titles](https://huggingface.co/datasets/chaliasif/etimad-tender-titles) (CC BY 4.0), [Umm Al-Qura](https://uqn.gov.sa), the Bureau of Experts, the Ministry of Finance and the Ministry of Investment.

## Two choices worth explaining

**Two laws at once.** A new procurement law starts on 2 January 2027. Tenders published before that stay under the 2019 law. Under the old rules one subcontractor may take 30% of the work. Under the new rules all of them together may take 50%. So using the wrong law gives the wrong answer. The app picks the law from the publish date.

**What the prediction model predicts.** It predicts the real sector of a tender from its title. Agencies often choose the wrong one: firewall licences filed under "Equipment", for example. It does not predict who will win. Public data has no bidders or prices, so that number would be made up.

On 1,053 tenders it never saw, it is right 68% of the time across 19 sectors. Always guessing the most common sector gives 20%. The *System monitoring* page shows the same score for each later week.

## Limits

- The requirement documents are simulated, because the public data has titles and no files.
- The Analyst and Manager switch is for the demo. It is not security. Put the app behind your company's sign-in before real use.
- One copy of the app at a time. More copies would need a shared job queue.
- Scanned PDFs need text recognition first.
- This is not legal advice.
