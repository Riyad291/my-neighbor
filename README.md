# NYC Benefits Navigator

Conversational benefits eligibility for New Yorkers. A slot-filling agent over
a deterministic rules engine, with a learned stopping policy.

The LLM asks and explains. The engine decides. Nothing is stored.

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
    src/stopping.py    Partial profile -> P(eligible).           [YOURS]
    src/agent.py       The conversation loop.                    [YOURS]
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
