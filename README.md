# NYC Benefits Navigator

## Start the web application

The first browser version is **Neighbor**, a chat interface over the Python
agent. It offers seven reviewed program summaries, official next-step links,
confirmed household facts, a program directory, and optional 2025 screening.

From this project's folder, using Python 3.11 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt -r requirements.txt
python -m src.web
```

Open **http://127.0.0.1:8000**. No Node installation is required for this route.
Without model credentials, the app clearly labels itself **Guided demo**:
sample households and keyword-based program discovery work without an LLM.
The optional historical calculator uses the actual installed PolicyEngine.

For open-ended AI conversation, copy `.env.example` to `.env`, set
`ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` using your own Anthropic API account,
then restart the server. Never put an API key in the browser or commit `.env`.
A subscription to ChatGPT or Claude chat does not itself configure API access.
The live adapter is implemented but has not been tested with a real credential.

Program discovery is separate from screening: a topic match says **Worth
exploring**, never that someone qualifies. The historical calculator remains
fixed to 2025 with the inherited modeling limitations listed below.

See [BUILD_GUIDE.md](BUILD_GUIDE.md) for the walkthrough and
[TEAM_TASKS.md](TEAM_TASKS.md) for work that teammates can own.

Conversational benefits eligibility for New Yorkers. A slot-filling agent over
a deterministic rules engine, with a learned stopping policy.

The LLM asks and explains. The engine calculates. Conversation state stays in
process memory; live chat sends messages to Anthropic. The existing rules
engine also keeps an in-process cache. There is no database in this prototype.

## Run the agent foundation

Start with the scripted offline demonstration (no key or installation needed):

    python3 -m src.cli --demo

This exercises the real tool loop and missing-answer guard using a scripted
model. It does **not** call an LLM or calculate benefit results.

For live chat, use Python 3.11+ in a virtual environment:

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install -r requirements.txt -r requirements-agent.txt
    cp .env.example .env

Fill ANTHROPIC_API_KEY and ANTHROPIC_MODEL in .env with your own API account
settings, then run `python3 -m src.cli`. A ChatGPT subscription does not provide
an Anthropic API key. Use fictional profiles while developing. `/reset` clears
the agent's conversation; `/quit` ends the CLI. No API key is needed for tests.

    python3 -m pytest tests/test_agent.py -q
    python3 -m pytest tests/ -q

Read [BUILD_GUIDE.md](BUILD_GUIDE.md) for the code walkthrough and extension
points. Live API behavior has not been verified with an account credential.

### Screening limitations

The inherited wrapper is fixed to **2025** and assumes one family/tax unit. It
does not forward rent, disability, pregnancy or children's income into its
PolicyEngine situation. Collecting those answers does not fix that mapping.
NYC-only programs are not implemented. Results are research screening outputs,
not an official determination or verified current-year eligibility.

## Setup

    pip install -r requirements.txt
    python3 -m pytest tests/ -q          # 9 tests, ~40s

`policyengine-us` is pinned to **2.140.3**. Version 1.771.2 is broken — it
imports `spm_calculator.forecast`, which does not exist in any published
`spm-calculator`. Installing `policyengine-us-data` pulls that broken version.
Do not install it. Re-run the tests after any dependency change.

## Layout

    src/schema.py      HouseholdProfile — the shared contract.   [done]
    src/engine.py      PolicyEngine wrapper, cached, preloaded.  [done]
    src/pums.py        ACS PUMS -> profiles.                     [YOURS]
    src/stopping.py    Fixed questionnaire + policy interface. [baseline]
    src/agent.py       Conversation loop and validated tools.   [implemented]
    src/catalog.py     Reviewed program summaries and retrieval.
    src/demo.py        Explicitly scripted sample/demo model.
    src/web.py         HTTP routes, isolated in-memory sessions.
    web/               Browser interface (HTML, CSS, JavaScript).
    scripts/make_synthetic.py   Fallback labeled data.           [done]
    tests/test_engine.py        Golden tests.                    [done]
    data/synthetic.csv          400 labeled households.          [done]

## Division of work

Written already because it is the interface everyone else codes against:
the profile schema, the engine wrapper, the tests, and a fallback dataset.

Yours, because these are the parts that teach and the parts an interviewer
will ask you to explain:

- **PUMS mapping** (`src/pums.py`) — real data engineering. The file lists
  the variable map and six traps that have ruined people's results before.
- **Stopping model** (`src/stopping.py`) — mask fields, train, report
  calibration not just AUC.
- **Agent loop** (`src/agent.py`) — write it without a framework. Fifteen
  lines of loop, then tools, then state. If you can't explain every line, you
  can't defend it in the room.

## Measured

PolicyEngine 2.140.3, single core, eight programs:

| | |
|---|---|
| module import | 38.9 s — preload at boot, never in a request |
| first simulation | 6.4 s |
| warm median | 1.13 s |
| throughput | 0.9 households / sec / core |

So: 10,000 labeled households is ~3 single-core hours. Parallelise across
cores. And the engine is called **once per conversation**, never per turn —
that is what the stopping model is for.

## The rule that overrides everything

There is no "not eligible" output. The system returns *likely eligible* or
*we could not confirm — it is worth applying*. An eligible person who is
discouraged from applying is the failure this project exists to prevent.

