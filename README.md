# NYC Benefits Navigator

## Start the web application

The browser version is **Neighbor**: you speak, it replies in text and shows
cards for free and low-cost NYC programs, each with who it's for. It can
optionally interview you and run the 2025 PolicyEngine calculator.

From this project's folder, using Python 3.12:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-tested.txt
python -m scripts.train_model --rounds 0     # build the question-order model (~1 min)
python -m scripts.train_needs                # build the need-matching model (~1 min)
python -m src.web
```

Open **http://127.0.0.1:8000** in Chrome, Edge or Safari and allow the
microphone. No Node installation is required. Without model credentials the
app labels itself **Guided demo**: a rule-based interviewer
(`src/demo.py`) handles short answers without an LLM.

For open-ended AI conversation, copy `.env.example` to `.env`, set
`ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` using your own Anthropic API account,
then restart the server. Never put an API key in the browser or commit `.env`.
A subscription to ChatGPT or Claude chat does not itself configure API access.
The live adapter is implemented but has not been tested with a real credential.

### Talk, read the reply

You speak to Neighbor; it answers in text. Tap the bubble, describe your
situation, then tap the bubble again to stop. Only then is what you said
sent. The microphone never reopens on its own. The bubble reacts to your
voice while listening and spins while thinking. Captions show what you said
and Neighbor's reply.

Neighbor first shows programs that may help, as cards. Each card says **who
it's for** (the general requirements), what it costs and how to get it, so
people can check for themselves without sharing personal details. Neighbor
then offers to ask a few questions to estimate eligibility; that interview
only happens if the person says yes.

The catalog has 98 free or low-cost programs and services in three parts:

- **57 hand-written government programs** (`src/catalog.py`), paraphrased from official
  pages on December 2, 2026: SNAP, Medicaid, Fair Fares, Access-A-Ride, food
  pantries, library cards, Culture Pass, free tax prep, legal help, older adult
  centers and more. Exact income limits and dates are left out because they change.
- **10 nonprofits** (also in `src/catalog.py`), from their own sites: City Harvest, Food Bank For NYC,
  Met Council, Citymeals on Wheels, God's Love We Deliver, Legal Aid Society,
  Housing Court Answers, Coalition for the Homeless, Safe Horizon and LiveOn NY.
- **31 more city programs imported** from the city's official dataset
  (`data/city_programs.json`, built by `python -m scripts.import_city_programs`
  from NYC Open Data's Benefits and Programs dataset; only programs with a live
  ACCESS NYC page are kept): EITC, Child Tax Credit, Unemployment Insurance,
  Section 8, NYCHA, Homebase, FHEPS, senior and disabled homeowner tax breaks,
  STAR, Adult Protective Services, the Home Care Services Program, Lifeline and more.

Every program is marked **Same-day help** (walk in, call, pick up: pantries,
shelters, hotlines) or **Apply, then wait** (SNAP, Section 8, tax credits). Cards
show it, and Neighbor names same-day help first. For example, food tonight
comes from a pantry while a SNAP application is processed.

### Matching real-life problems to programs (machine learning)

`src/ml/needs.py` is a second model: it reads what someone says ("my
grandfather can't walk anymore") and ranks the programs that help. It blends a
TF-IDF + logistic regression model with weighted keywords, and when the need is
urgent ("tonight", "nothing to eat") same-day help moves up.

It learns from the catalog (names, descriptions, the city's full official
text and everyday phrases in `data/needs/phrases.json`) and is tested on **80
real-life stories** (`data/needs/stories.jsonl`). These are composites of
hardships that published reporting documents among working-class and
low-income New Yorkers and retired older adults (sources in
`data/needs/sources.json`: Robin Hood/Columbia Poverty Tracker, City Limits,
Gothamist, CBS New York, NYC Aging, the Comptroller, HRA and Legal Aid).
They're written for this project. No posts from Reddit or elsewhere were copied:
Reddit's data terms don't allow training models on its posts without
permission, and those posts are real people's private hardships.

`python -m scripts.train_needs` trains in rounds. Half the stories are for
learning; the other half are an exam that no round trains on. A round is kept
only if it does better on the learning stories. Results are in
`reports/needs_report.md`. To teach it more, add stories and run it again.

### Food today: pantries and soup kitchens near you

When someone needs food, Neighbor asks for a ZIP code or borough (never a
street address) and lists the nearest food pantries and soup kitchens.
Places that are **open now** or **open later today** come first; at night it
shows what opens soonest. Each card has today's status, weekly hours,
notes such as "1st & 3rd Friday only", a phone number and directions.

The list comes live from the city's **Food Help NYC** map
(https://finder.nyc.gov/foodhelp/, HRA's Emergency Food Assistance Program,
about 535 sites) and is refreshed every six hours (`src/pantries.py`). Neighbor
downloads the whole list and sorts it on the server, so the ZIP code is never
sent to the city or anyone else. ZIP code locations come from the Census
Bureau's 2020 ZIP code file (`data/nyc_zip_centroids.json`, rebuilt by
`scripts/build_zip_centroids.py`). If the city's list can't be reached,
Neighbor says so and points to 311.

Speech recognition is in `web/app.js` and uses the browser's Web Speech API. It works
in Chrome, Edge and Safari but not Firefox. The microphone only works on
`localhost` or HTTPS. Chrome sends the audio to Google's speech service to
transcribe it; the server only receives the resulting text. Speech
recognition can mishear numbers such as income or rent.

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

Use Python 3.12 (the pinned versions in requirements-tested.txt need it):

    python3.12 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-tested.txt
    python -m pytest tests/ -q           # ~70 tests, ~1 min

`policyengine-us` is pinned to **2.140.3**. Version 1.771.2 is broken — it
imports `spm_calculator.forecast`, which does not exist in any published
`spm-calculator`. Installing `policyengine-us-data` pulls that broken version.
Do not install it. Re-run the tests after any dependency change.

## Layout

    src/schema.py      HouseholdProfile — the shared contract.   [done]
    src/engine.py      PolicyEngine wrapper, cached, preloaded.  [done]
    src/pums.py        ACS PUMS -> profiles.                     [YOURS]
    src/stopping.py    Fixed order + learned (model) question order.
    src/questions.py   The interview as topics (groups of fields).
    src/ml/            Eligibility model: features, simulator, labelling,
                       training, self-evaluation.
    scripts/train_model.py      Learn / self-test / active-learning loop.
    data/ml/                    Labelled households (train + fixed exam).
    reports/model_report.md     Latest training results.
    src/agent.py       Conversation loop and validated tools.   [implemented]
    src/catalog.py     Program catalog, search (model + keywords).
    src/ml/needs.py    Need-matching model: words -> programs.
    scripts/import_city_programs.py   Pull the city's official program dataset.
    scripts/train_needs.py      Train / self-test the need-matching model.
    data/city_programs.json     Imported city programs.
    data/needs/                 Real-life stories, everyday phrases, sources.
    reports/needs_report.md     Need-matching results.
    src/pantries.py    Food pantries / soup kitchens near a ZIP (live city list).
    src/demo.py        Rule-based interviewer used without an API key.
    src/web.py         HTTP routes, isolated in-memory sessions.
    web/               Browser interface (HTML, CSS, JavaScript).
    scripts/make_synthetic.py   Fallback labeled data.           [done]
    tests/test_engine.py        Golden tests.                    [done]
    data/synthetic.csv          400 labeled households.          [done]

## The eligibility model (machine learning)

`src/ml/` trains a model that predicts, for each of the eight programs, the
chance PolicyEngine would call a household likely eligible, **from partial
answers**: what a conversation knows before it is finished. Unknown answers
stay NaN; they are never treated as zero.

It is used for two things:

- **Choosing the next question.** For each topic not yet asked, the model
  imagines plausible answers and measures how much its prediction would move.
  The topic that could change the outcome most is asked next. Topics the
  calculator ignores (rent, pregnancy, disability) sink to the end by
  themselves.
- **A running estimate.** The bot may say a program "looks promising so far".
  It never says a program is unlikely, and the final answer always comes from
  PolicyEngine on complete answers. The model cannot skip required questions.

### How it learns and tests itself

    python -m scripts.train_model              # 4 rounds; uses PolicyEngine (~20 min)
    python -m scripts.train_model --rounds 0   # rebuild the model from saved labels (~1 min)

1. **Teacher.** PolicyEngine labels fictional households (from
   `src/ml/simulate.py` and the original `data/synthetic.csv`).
2. **Learn.** Gradient-boosted trees with calibrated probabilities, trained on
   each household plus random "mid-conversation" versions of it.
3. **Test itself** on a fixed exam set it never trains on: accuracy, AUC,
   calibration, and simulated interviews that stop when the model is
   confident, counting topics asked and *missed benefits* (eligible programs
   it would have called unlikely).
4. **Keep or reject.** The new model replaces the saved one only if it beats
   it on the exam.
5. **Find its weak spots (active learning).** It imagines thousands of new
   households, picks the ones it is least sure about, gets PolicyEngine to
   label them, and goes back to step 2.

Results go to `reports/model_report.md`. The labelled data (`data/ml/*.jsonl`)
is committed; the model file is not (`*.joblib` is ignored), so after cloning
run the `--rounds 0` command once. Without a model file the app uses the
fixed question order. The households are invented, so the results show how
well the model imitates the 2025 calculator, not real-world accuracy.

## How the bot gathers information

The bot keeps asking until every required answer is known, one question at a
time, then runs the calculator without being asked. If an answer is vague it
asks a follow-up: an amount with no period ("per month, or per year?"), an
hourly wage ("how many hours a week?"), a list of ages that doesn't match the
number of children. If someone declines a question, the bot skips it and says
the calculator can't run without it. It never fills in a guess.

Without an API key, `src/demo.py` does this with simple rules: it understands
counts, ages, yes/no and money amounts in answer to the question it just
asked, but not open-ended stories. With an API key, Claude does the same
interview under the rules in `src/agent.py`. Both go through the same
validated tools, and both follow the model's question order.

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

