# Architecture

Status: **decided** (Shai, 2026-12-21: all recommendations, marked ★). Logged in [DECISIONS.md](DECISIONS.md) as D-015 to D-020. Each section keeps the options that were considered, so the tradeoffs stay visible.

## System overview

```
 Browser (chat page, mic button)
        │  question text            ▲ streamed answer + "what I did" steps
        ▼                           │
 Web server  ──►  Agent loop  ──►  LLM (picks tools, writes the answer)
                     │  ▲
       tool call     ▼  │  tool result: numbers + source + period + definitions + caveats
                 Tools (plain Python, deterministic)
                     │
     ┌───────────────┼──────────────────────┐
  Scoring module   Snapshot tables (data/)   Live API tool (data.bts.gov Socrata)
  (unit tested)    built by fetch script     labelled "live" in answers
```

**The line between code and AI:**

| Done by deterministic code | Done by the LLM |
|---|---|
| Every number: KPIs, scores, ranks, shares, growth | Reading the question and choosing the tool and its arguments |
| Region lists ("New England" = CT, MA, ME, NH, RI, VT), airport code lookup | Resolving loose wording ("LA" → LAX), and saying so |
| Definitions and thresholds (3,000 mi, weights) as defaults | Changing a parameter on a follow-up ("ignore delays" → delay weight 0) |
| Caveats that follow from the data (missing data, small sample, on-time covers US carriers only) | Writing the explanation in plain language, with the table and caveats from the tool |
| Source and period labels on every result | Context that is not in our data (e.g. SFO fog), which it must label as such |

Rule for the LLM: **it never computes or invents a number.** Every number in an answer must come from a tool result. The eval (step 6) checks that automatically.

---

## A. Agent loop **[DECIDED: D-015]**

| | ★ A1. Hand-written loop | A2. SDK Tool Runner | A3. Framework (LangGraph / LangChain) | A4. Anthropic Managed Agents |
|---|---|---|---|---|
| What | About 80 lines: call the Messages API, run any tool calls, send results back, repeat until the model answers. | The Anthropic SDK's helper runs the same loop for you. | A graph/agent framework runs the loop. | Anthropic hosts the loop and a sandbox. |
| Visible to the reviewer | Every step is in our code. | Loop is hidden in the SDK. | Lots of framework code to read through. | Loop runs off our machine. |
| Our hooks (log each step to the UI, cap tool calls, eval traces) | Trivial. | Possible via hooks. | Possible, more concepts. | Through an event stream. |
| Risk | Little. | Beta API. | Extra dependency and learning curve for a 1-day build. | Beta, bills session time, our data tools still run on our side. |

**Why A1:** the loop is small, and it is the part the reviewer most wants to see. It also makes it easy to stream "what I did" steps to the UI and to record traces for the eval.

## B. LLM **[DECIDED: D-016]**

| | ★ B1. Claude Opus 5.5 | B2. Claude Sonnet 5.5 | B3. Claude Haiku 5.5 | B4. OpenAI or other |
|---|---|---|---|---|
| Price (input / output per 1M tokens) | $4 / $20 | $2 / $10 | $0.10 / $0.50 | n/a |
| Fit | Strongest at choosing the right tools and sticking to the data. | Very good, faster. | Cheap, weaker at multi-step reasoning and caveats. | Would also work, but I know Claude's tool use best. |

**Why B1:** a typical question is around 10k to 20k tokens, so B1 costs about 5 to 10 cents per question, and the quality of tool choice and caveats matters more than that cost here. The model name is one setting in `.env` (`AGENT_MODEL`), so switching is one line.

**Why Claude and not another provider:** the examiners expect no specific provider, only a reason (2026-12-23).
- **It fits the job.** The LLM here picks tools, fills in their arguments and explains the results. Claude's Messages API supports tool use and streaming directly, which is all the hand-written loop (D-015) needs, with no framework.
- **I know it best.** In a build of about one day, familiar tool-use behaviour saves more time than comparing providers would.
- **The choice carries little risk.** Every number comes from our own tested code (D-017), so the provider affects wording and tool choice, not the scores.

**Limits of this reasoning:** I did not benchmark other providers. The eval (step 6) tests whether Claude picks the right tools and sticks to the data. Changing the Claude model is one line; changing provider means rewriting the LLM client and the loop's message format, but not the tools or the scoring.

## C. Tool shape **[DECIDED: D-017]**

| | ★ C1. Task tools | C2. One SQL tool | C3. Task tools + read-only SQL fallback |
|---|---|---|---|
| What | One tool per kind of question: `find_airports`, `rank_expansion_candidates`, `compare_congestion`, `long_haul_share`, `demand_pressure`, `airport_profile`, `live_bts_query`. | The LLM writes SQL over the snapshot tables. | C1, plus a SQL tool for questions no task tool covers. |
| Numbers are deterministic and tested | Yes. | No, the LLM writes the analysis. | Yes for C1 tools; SQL answers flagged as ad hoc. |
| Flexibility | Only what the tools cover. | Very high. | High. |
| Effort | Medium. | Low, but hard to make trustworthy. | Medium plus a little. |

**Why C1:** the assignment asks for deterministic scoring and explained reasoning. Task tools are unit tested, and each returns its own source, period, definitions and caveats, so the answer can't lose them. C3 is a good stretch if time is left.

Draft tool list (arguments in brackets):
- `find_airports(region | state | name)`: resolve names, codes and regions to airports.
- `rank_expansion_candidates(airports | region, weights?, top_n?)`: the D-006 score with its parts.
- `compare_congestion(airports)`: D-003 KPIs side by side.
- `long_haul_share(airport, threshold_miles=3000)`: D-004, passenger and cargo split.
- `demand_pressure(airport)`: D-005 indicator plus its drivers (fullest routes, growth gap).
- `airport_profile(airport)`: size, growth, runways, all KPIs on one card.
- `live_bts_query(airport, months)`: latest monthly totals from data.bts.gov, labelled live.

## D. Chat UI and voice **[DECIDED: D-018]**

| | D1. Streamlit | ★ D2. FastAPI + one HTML page | D3. Gradio |
|---|---|---|---|
| Chat + tables | Built in, very fast. | We write a small page (about 200 lines), tables as Markdown. | Built in. |
| Voice | Mic widget exists, but speech-to-text needs another API key or a local Whisper model. | Browser's built-in Web Speech API: speech-to-text and read-aloud, no key, no cost. Works in Chrome, Edge, Safari; not Firefox. | Audio in/out built in, still needs a speech-to-text model. |
| Show "what I did" steps live | Possible, awkward with streaming. | Natural with server-sent events. | Possible. |
| Looks like a real product | Looks like a Streamlit demo. | Our own look. | Looks like a Gradio demo. |

**Why D2:** voice comes almost for free, and the backend is a clean API the eval and a CLI can also call. If time gets tight, D1 is the fallback (same agent code, different front end).

## E. Stack and data format **[DECIDED: D-019]**

★ Python 3.12, `uv` for setup, official `anthropic` SDK, `pandas` for loaders and scoring, snapshot tables as **Parquet** (small, typed) in `data/`, `pydantic` for tool argument schemas, FastAPI for the server, `pytest` for tests. Alternative: DuckDB for SQL over the tables, only needed if we pick C2 or C3.

## F. Conversation state and follow-ups **[DECIDED: D-020]**

★ Keep the full conversation (messages + tool calls + results) in server memory per browser session. Follow-ups work because the model sees earlier tool calls and their arguments: "now do Texas" re-calls the same tool with a new region, "ignore delays" re-calls it with new weights. No database. Lost on server restart, which is fine for a screening tool demo.

## Planned repo layout

```
src/airport_agent/
  data/        loaders for snapshot tables, fetch script (D-007)
  scoring/     KPIs and the expansion score (step 3), pure functions
  tools/       one module per tool, returns a Result(numbers, source, period, definitions, caveats)
  agent/       loop.py, prompts.py, llm client
  server/      FastAPI app, static/ chat page
data/          committed snapshot (Parquet) + README with source and date
tests/         scoring and tool tests
eval/          questions, expected facts, runner (step 6)
```

## How one question flows

1. The page sends the question to `POST /chat` with a session id; the server opens a server-sent-events stream back.
2. The loop sends the system prompt, the tool definitions and the session's history to the LLM.
3. The LLM answers with tool calls. The loop validates the arguments (pydantic), runs the tools, and streams a short step to the page ("Ranked 11 New England airports").
4. Tool results go back to the LLM. Steps 2 to 4 repeat, capped at 8 tool rounds.
5. The LLM writes the answer: direct answer first, table, source and period, definitions, caveats (SPEC section 6). It streams to the page; the voice button can read it aloud.
6. The whole turn (question, tool calls, results, answer) is saved as a trace for the eval (step 6).

## Error handling

- A tool that fails returns an error result, not an exception; the LLM tells the user what is missing instead of guessing.
- The live tool (`live_bts_query`) has a short timeout. If data.bts.gov is down, the answer uses the snapshot and says so.
- An unknown airport or region returns the closest matches from `find_airports` so the LLM can ask a clarifying question.

## Where AI is used (for the design doc)

- **LLM:** understanding the question, choosing tools and arguments, follow-up handling, writing the explanation, labelling outside context.
- **Not AI:** data loading, every KPI, the score and ranking, region membership, caveats derived from data. All unit tested.
- **AI in the build process** (Claude as a coding assistant) is described separately in the "How I worked" section of the README.
