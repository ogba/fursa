# How the work flows

## From a tender to a decision

```mermaid
flowchart LR
  A[Find a tender] --> B[Read the requirements]
  B --> C[Compare with our company]
  B --> D[Find the law that applies]
  C --> E[Check the profit]
  D --> E
  E --> F[Recommendation]
  F --> G{Manager decides}
  G -->|Approve| H[Prepare the bid]
  G -->|Reject| I[Close the file]
  G -->|Look again| C
  H --> J[Report]
  I --> J
```

The picture groups the work. The agent chooses its own order, and skips what a tender does not need.

## Who does what

```mermaid
sequenceDiagram
  actor Analyst
  participant Fursa
  actor Manager
  Analyst->>Fursa: Analyze this tender
  Fursa->>Fursa: Checks the company, the law and the profit
  Fursa->>Fursa: Compares its answer with the evidence
  Fursa-->>Analyst: Recommendation with reasons
  Analyst->>Manager: Send for a decision
  opt The manager wants to know more
    Manager->>Fursa: Asks a question
    Fursa-->>Analyst: Updated recommendation
    Analyst->>Manager: Send it again
  end
  Manager-->>Analyst: Approved or rejected
```

## How Fursa reaches each answer

```mermaid
flowchart TD
  A{Are the requirements known and clear?} -->|No| Q[Ask for more information]
  A -->|Yes| B{Do we meet all of them?}
  B -->|Yes| D{Is the margin high enough?}
  B -->|No| C{May a partner cover the gap?}
  C -->|No| N[Don't bid]
  C -->|Yes| P{Is the margin high enough?}
  P -->|Yes| BP[Bid with a partner]
  D -->|Yes| BID[Bid]
  D -->|No| R{Can another way to deliver, or a small price rise, fix it?}
  P -->|No| R
  R -->|Another way fixes it| BID2[Bid, that way]
  R -->|A small price rise fixes it| RP[Raise the price]
  R -->|Neither| N
```

The built-in rules follow this picture. The AI model may take another path, but fixed checks stop an answer that breaks these rules.

## The life of an evaluation

```mermaid
stateDiagram-v2
  [*] --> Analyzing
  Analyzing --> ReadyToSend: finished
  Analyzing --> Stopped: a problem
  Stopped --> Analyzing: Continue
  ReadyToSend --> WaitingForManager: sent
  WaitingForManager --> Approved
  WaitingForManager --> Rejected
  WaitingForManager --> Analyzing: look again
  Approved --> [*]
  Rejected --> [*]
```
