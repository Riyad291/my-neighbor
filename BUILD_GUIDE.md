# Agent foundation: learn by running it

## Browser application added

Follow the web setup at the top of README.md and run `python -m src.web`.
The HTML/CSS/JavaScript interface is served by FastAPI from the same origin.
There is no separate frontend build or Node requirement for local use.

The browser sends messages to `POST /api/chat`; Python obtains the agent for
that browser's opaque session cookie, executes `reply()`, and returns the
transcript plus confirmed facts and retrieved program cards. `POST /api/reset`
clears the conversation. Sessions are kept in memory with a one-hour idle
expiry checked on subsequent session requests. This single-process development
server is not a horizontally scaled production deployment. PolicyEngine's
separate in-process calculation cache can outlive an individual chat session.

`GET /api/config` reports demo/live mode but never returns the API key.
Without credentials, `GuidedDemoModel` is a deterministic substitute: exact
sample household messages create sample facts, and other messages search topic
keywords. It does not understand arbitrary household details. The UI labels
this mode throughout; it is not evidence of live model quality.

With local Anthropic API credentials and a model name, restart the server to
activate the real adapter. Messages and tool results then go to Anthropic.
No real-credential LLM calls were made during development.

### Additional files to understand

| File | What it owns |
| --- | --- |
| src/catalog.py | Seven source-linked summaries; deterministic keyword retrieval, not RAG or eligibility |
| src/demo.py | Fictional scenarios and the explicit no-key demo model |
| src/web.py | HTTP validation, session isolation, per-session locking, error recovery |
| web/app.js | Sends chat requests and renders facts, cards and historical results |
| web/index.html / style.css | Accessible structure and responsive styling |
| tests/test_web.py | HTTP/session boundaries and the demo's end-to-end data flow |

The seven summaries link to official ACCESS NYC pages and were reviewed on
November 26, 2026. They deliberately omit numerical eligibility thresholds and
current application-window claims. Future refreshes belong to the Data track.
The agent's `search_programs` tool searches this catalog; it does not browse the
web dynamically. Application links are rendered directly from the catalog.

Browser QA covered loading a fictional household, source-linked program cards,
directory category filtering, explanations, and the historical-screening flow.
Session isolation, retry recovery, stale-result invalidation, and cross-origin
request rejection are tested through HTTP. Real Claude extraction and
government-rule completeness still require evaluation.

This adds a terminal agent to the existing NYC Benefits Navigator repository.
The source snapshot is AlNaheyan/nyc-benefit-agent at commit
`e0c4a80527b906c2c20db0071e26a5aefe59c993`; the original remote was read only.
It uses Claude because that matches your recent tool-calling tutorial.
The model adapter is small enough to replace later.

## Run first, then read

Run `python3 -m src.cli --demo`. This is a **scripted** test of the agent loop:
the model substitute requests an income update, tries screening, receives
missing fields, then asks for ages. No real eligibility result is generated.

Read these files in this order:

| File | Responsibility | What to explain in an interview |
| --- | --- | --- |
| src/interview.py | Validate answers and track missing information | Why an unknown income cannot become zero |
| src/stopping.py | Fixed questionnaire baseline and policy interface | What the baseline is and how a learned policy would be evaluated |
| src/agent.py | Execute allowed tools and repeat model calls | Why a tool call is a request your Python code executes |
| src/llm.py | Call the Claude API | How messages, tool definitions and results reach the model |
| src/cli.py | Terminal input, output and reset | How a CLI wraps reusable application logic |
| tests/test_agent.py | Scripted-model boundary tests | How to test the loop without API costs |

The pre-existing schema and engine remain the shared contract. The agent wraps
them rather than replacing them. All person income is annual; rent is monthly.

The ZIP includes `agent-foundation.patch` for applying only these changes to a
clean checkout of that snapshot. Review `git status` in your own checkout first,
then run `git apply --check /path/to/agent-foundation.patch` followed by
`git apply /path/to/agent-foundation.patch`. Keep your own API keys in `.env`.

## Trace one real conversation

1. CLI calls `agent.reply(user_text)`.
2. The agent adds that text to message history and sends history plus tools.
3. Claude may return `update_household` with facts extracted from the text.
4. Python validates the entire patch before updating any field. Unanswered
   fields remain absent, including false/zero values until explicitly supplied.
5. Python returns a matching `tool_result`; Claude can ask another question.
6. `screen_benefits` checks the stopping policy AND the required-field guard.
7. Once all baseline answers are known, the adapter calls the existing engine.
8. Claude explains the returned results with the stated limitations.

The stopping decision checks readiness. It is different from the inner agent
loop limit, which prevents endless tool calls in one conversational turn.

Screening the same facts is cached per conversation; changing an answer causes
recalculation. An invalid patch changes nothing. A failed engine call is not
cached as success. Provenance records the user turn associated with an update;
it does not prove the LLM extracted that update correctly. Extraction quality
needs separate evaluation with realistic conversations.

## What teammates can add without blocking you

| Track | Input | Output / extension point |
| --- | --- | --- |
| Data | Synthetic rows now; Census source later | Validated profiles and an explicit missingness mask |
| Model | Masked profiles and full-profile reference results | A class implementing `decide(state) -> StopDecision` |
| Agent | User messages and tool results | This loop; later replace terminal with a web interface |
| Evaluation | Fixed test households and recorded conversations | Missed-benefit rate, unsupported recommendations, questions, latency and cost |

You do not need to train Claude on Census rows to run this version. Household
rows can train a separate stopping/uncertainty model. Group train/test splits by
original household **before** generating masked copies to avoid leakage.

The trained policy is deliberately unable to send missing fields straight to
the current engine. Meaningful early stopping needs a separate validated
partial-information prediction path or an engine contract that supports
unknowns, plus measured thresholds. Do not fill unanswered fields with zero
just to make an early-stopping demo work. The baseline asks every modeled field;
it is not yet an optimized question-selection algorithm.

## What this version does not establish

- No model has been trained, calibrated, or compared with the baseline yet.
- No Census mapping or NYC-only rules were implemented in this change.
- Engine rules are fixed to 2025; contemporary benefit coverage is unverified.
- The inherited wrapper ignores rent, disability, pregnancy, and children's
  income and puts all people into one tax unit. Those are known modeling gaps.
- Unit tests with fake model responses verify orchestration, not real Claude
  extraction quality or the correctness of government eligibility decisions.
- Prompt instructions discourage fabricated results, but the final free-text
  response is still model-generated. Add end-to-end factuality tests before
  treating this as a user-facing benefits service.

## Continue learning through changes

First, run the demo and read `BenefitsAgent.reply()`. Next, run live chat using a
fictional family and inspect how `update_household` and `get_state` interact.
Then add a useful improvement, such as an explicit household-confirmation step
before calculation, with a test proving it works. You should be able to explain
the data flow and your own changes before describing the project in interviews.

Reference: https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls
