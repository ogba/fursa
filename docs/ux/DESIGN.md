# Design notes

## What was hard to use before

| Problem | What we did |
|---|---|
| A tender and its result were on two pages | One page per tender, with tabs |
| The answer sat next to a technical log | A summary you can read in ten seconds. The log has its own tab |
| Nobody could see how the work goes | A workflow picture for every tender. Each step opens |
| Words like "tool", "run" and "offline rules" were everywhere | Business words. Technical details are hidden until you ask |
| "Fit 69%" looked like a chance of winning | Words such as "Matches our work", with an explanation |
| The manager's work was hidden in a list | A "Pending decisions" page with a counter |
| Approve and Reject did not say what they do | Each choice explains what happens next |
| English only | English and Arabic, with a real right-to-left layout |

## Pages

```mermaid
flowchart LR
  O[Overview] --> E[Explore tenders] --> T[One tender]
  O --> M[My evaluations] --> T
  O --> P[Pending decisions] --> T
  T --> R[Report]
  O --> RS[Reports] --> R
  O --> C[Company profile]
  O -.-> X[Guided demo, How it works, System monitoring, Settings]
```

## Rules we follow

1. One main button per page.
2. Say the answer first, then the reasons, then the details.
3. Show only what really happened. Every step in the workflow comes from a saved event. There is no invented progress or percentage.
4. Never use colour alone. Add an icon and a word.
5. Keep the law and the tender documents in their own words and language. Mark what the agent wrote.
6. Say clearly when data is simulated.

## Where things are

| To change | Open |
|---|---|
| Colours and sizes | the top of [style.css](../../frontend/src/style.css) |
| Arabic text | [ar.ts](../../frontend/src/ar.ts). The build stops if a sentence has no translation |
| Business words for statuses and decisions | [words.ts](../../frontend/src/words.ts) |
| How events become workflow steps | [journey.ts](../../frontend/src/lib/journey.ts) |
| The tabs of a tender | [tender/](../../frontend/src/tender) |
| The other pages | [pages/](../../frontend/src/pages) |
