# Airport Investment Intelligence Agent

A chat agent that helps airport investment analysts find US airports where terminal and capacity expansion is most likely to pay off. It answers questions with public aviation data, deterministic scoring, and clear reasoning.

> Work in progress. This repo is built step by step, and the history is part of the deliverable.

## Documents
- [Spec](docs/SPEC.md): problem, user, definitions, scope, examiner answers.
- [Decision log](docs/DECISIONS.md): every design decision and why.
- [Data sources](docs/DATA.md): which public data feeds each metric, and why.
- [Scoring](docs/SCORING.md): KPIs, formulas, weights and missing-data rules for the expansion score and each metric.
- [Architecture](docs/ARCHITECTURE.md): agent loop, tools, LLM, chat UI and voice, and where AI is used.

## Data snapshot
Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest               # loader and scoring tests, no network needed
uv run airport-fetch-data   # download the public files and rebuild data/
```

## Plan
1. Spec
2. Data sources
3. Scoring design
4. Architecture
5. Build: data loaders, scoring + tests, agent tools ← next, chat UI, voice (bonus)
6. Evaluation
7. Design doc and delivery
8. Optional: hosted demo, so reviewers can try it from a link
