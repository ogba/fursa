<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/datarobot-dark.svg">
    <img src="docs/images/datarobot-light.svg" alt="DataRobot" width="260">
  </picture>
</p>

<h1 align="center">Fursa</h1>

<p align="center">An AI agent that helps a company decide which tenders to bid for.</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/tenders-dark.png">
  <img src="docs/images/tenders-light.png" alt="The first page: the tenders that need a decision now">
</picture>

## What it does

Before a company bids for a tender, it has to know if it can win the work and earn from it. Fursa does this first check:

1. **Reads** the tender document and finds the mandatory requirements.
2. **Checks** the company: certificates, people, past projects and partners.
3. **Calculates** the cost, the profit and the chance to win.
4. **Recommends** one of five answers: bid, bid with a partner, raise the price, don't bid, or ask questions first.

A person makes the final decision. You can follow every step of the agent, and chat with it about the result. The screens are in English and Arabic.

> The bidding company, its rules, its past bids and the six example tenders are made for this demo. The organisations named in the example tenders did not write or publish them, and have no link to this project. Their logos belong to them.
>
> The Etimad section on the first page shows an idea. Fursa does not collect tenders from Etimad yet.

## Screens

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/etimad-dark.png">
  <img src="docs/images/etimad-light.png" alt="A tender goes from Etimad to Fursa, the agent checks it, and you decide">
</picture>

The idea behind Fursa: a tender comes in, the agent checks it, and you decide. The link to Etimad is a preview.

| | |
|---|---|
| ![An example tender with its document](docs/images/tender.png) | ![The advice, with the chat beside it](docs/images/recommendation.png) |
| **Tender.** The document, the main facts, and one button to start the agent. | **Recommendation.** The advice, the numbers behind it, and a chat about the tender. |
| ![The walkthrough of a tender](docs/images/walkthrough.png) | ![The profit in the walkthrough](docs/images/profit.png) |
| **Walkthrough.** One question on each slide, and the advice at the end. | **Profit.** Where the money goes, and the margin of each way to do the work. |

![The steps of the agent](docs/images/execution.png)

**Execution.** Each step of the agent, with a replay.

## Run it

You need [Docker](https://docs.docker.com/get-docker/). In the project folder, run:

```bash
docker compose up --build --wait
```

Then open **http://localhost:8080**. The first start takes a few minutes, because it downloads everything it needs.

This works without any key: simple built-in rules do the thinking.

### Use the AI model

The AI model and the chat need an OpenAI key. Create the settings file, write your key after `OPENAI_API_KEY=`, and run the same command again:

```bash
cp .env.example .env
```

This file also turns on [Langfuse](https://langfuse.com), which records every step of the agent, at http://localhost:3000. The login is in `.env`.

### Other commands

| Command | What it does |
|---|---|
| `docker compose down` | Stop everything and keep the data |
| `make reset-demo` | Delete all evaluations and uploads, and start fresh |
| `make test` | Run all tests |

## How it works

```mermaid
flowchart LR
    A[Tender] --> B[Think]
    B --> C[Use tools]
    C --> B
    B --> D[Check the answer]
    D -->|wrong| B
    D -->|correct| E[You decide]
    E -->|look again| B
```

The AI model chooses the next step. Plain code runs the tools, calculates the numbers, and compares the answer with what the tools found. A wrong answer goes back to the agent.

| Part | Built with |
|---|---|
| Agent | LangGraph, OpenAI |
| Tools | MCP server |
| API | Python, FastAPI |
| Screens | React, TypeScript, Tailwind CSS |
| Data and search | PostgreSQL, Qdrant |
| Chance to win | scikit-learn |
| Tracing | Langfuse |
