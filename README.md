# Neighbor: NYC benefits navigator

Neighbor helps New Yorkers find free help from the city, the state and
nonprofits by talking instead of filling out forms. You tap the 8-bit
neighbor and describe your situation out loud. Neighbor replies in text and shows cards for
programs that may help. Same-day help, such as a food pantry tonight, is listed
before programs you apply for and wait on, such as SNAP.

Neighbor is built for New York City, so it assumes everyone lives in New York
and never asks.

This is a CUNY Tech Prep research prototype. It suggests programs and
estimates eligibility, and it never tells anyone they are not eligible.

## Run it

You need Python 3.12; the pinned packages in `requirements-tested.txt` require it.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-tested.txt
python -m src.web
```

Open **http://127.0.0.1:8000** in Chrome, Edge or Safari and allow the
microphone. Firefox has no speech recognition, and the microphone only works
on `localhost` or HTTPS.

The two trained models (`data/ml/model.joblib` and `data/ml/needs.joblib`) are
committed, so the app is ready after installing. After you add training data,
retrain (see Machine learning below) and commit the updated model files.

### Put it online (Render)

The repo includes a `Dockerfile` and a `render.yaml` blueprint for Render's free
plan. On render.com, choose **New → Blueprint**, connect this GitHub repo, and
apply. Render builds the app and gives it a public HTTPS link; every push to
`main` redeploys it.

The free plan has 512 MB of memory, and PolicyEngine needs about 1 GB, so
`render.yaml` sets `NEIGHBOR_LOW_MEMORY=1`. That turns off only the optional
eligibility questions; talking, program cards and nearby places all work. The
free plan also sleeps after about 15 minutes without visitors, so the first
visit after that takes about a minute. Run the app locally for the full version.

### How the conversation runs

`src/demo.py` runs the conversation with built-in rules, while the machine
learning models below decide which programs to show and which question to ask
next. The conversation is handled on this server, not by an outside AI service. During
the optional eligibility questions it understands short answers (counts, ages,
yes/no and money amounts) rather than long explanations.

## What Neighbor does

### Programs that may help

The catalog has 103 free or low-cost programs and services:

- **62 government and public library programs written by hand**
  (`src/catalog.py`), paraphrased from official pages in December 2026.
  Examples: SNAP, Medicaid, Fair Fares, Access-A-Ride, Culture Pass, free tax
  prep and older adult centers. Exact income limits and dates are left out
  because they change.
- **Library cards for all three library systems:** New York Public Library
  (Manhattan, the Bronx, Staten Island), Brooklyn Public Library and Queens
  Public Library, from the city's guide to library cards
  (https://www.nyc.gov/assets/dycd/downloads/pdf/Library_Card_doc_final.pdf).
  Brooklyn Public Library's free computers and Wi-Fi, adult classes (English,
  HSE/GED) and Business & Career Center come from its own website. The NYPL
  and Queens websites block automated reading, so only the city's guide was
  used for them.
- **10 nonprofits** (also in `src/catalog.py`): City Harvest, Food Bank For
  NYC, Met Council, Citymeals on Wheels, God's Love We Deliver, Legal Aid
  Society, Housing Court Answers, Coalition for the Homeless, Safe Horizon and
  LiveOn NY.
- **31 city programs imported** from NYC Open Data's Benefits and Programs
  dataset (`data/city_programs.json`, built by
  `python -m scripts.import_city_programs`). Only programs with a live ACCESS
  NYC page are kept. Examples: EITC, Child Tax Credit, Unemployment Insurance,
  Section 8, NYCHA, Homebase, FHEPS, STAR and Lifeline.

Each card says who the program is for, what it costs, how to get it, and
whether it is **same-day help** (walk in, call, pick up) or **apply, then
wait**. A card is a suggestion, never an eligibility decision.

If you start talking about something new, the cards update. You don't need to
start a new conversation.

### Food near you

When someone needs food now, Neighbor asks for a ZIP code or borough (never a
street address) and lists the nearest food pantries and soup kitchens.

- **Order:** places open now or later today come first. Late at night,
  Neighbor shows what opens soonest.
- **Each card:** today's status, weekly hours, notes such as "1st & 3rd Friday
  only", a phone number and directions.

The list comes from the city's **Food Help NYC** map
(https://finder.nyc.gov/foodhelp/, about 535 sites) and is refreshed every six
hours (`src/pantries.py`). Neighbor downloads the whole list and sorts it on
the server, so the ZIP code is never sent anywhere.

ZIP code locations come from the Census Bureau's 2020 ZIP code file
(`data/nyc_zip_centroids.json`, built by `scripts/build_zip_centroids.py`). If
the city's list can't be reached, Neighbor says so and points to 311.

### Libraries, free computers and public restrooms

Ask for a library, a computer or Wi-Fi, or a bathroom, then say a ZIP code or
borough, and Neighbor lists the five closest places with today's hours,
details, a phone number, a website and directions (`src/places.py`).

- **Libraries and free computers:** NYC Open Data's Citywide Public Computer
  Centers (https://data.cityofnewyork.us/d/sejx-2gn3), about 510 places,
  including over 200 public library branches. Places only for older adults
  are listed after open-to-all places at about the same distance. Mobile vans
  without a fixed address are left out.
- **Public restrooms:** NYC Open Data's Public Restrooms
  (https://data.cityofnewyork.us/d/i7jb-7jku), about 1,000 that are listed as
  operational.

Both lists are downloaded whole and refreshed every 12 hours, so the ZIP code
is never sent anywhere. If NYC Open Data can't be reached, Neighbor says so
and points to 311.

### Optional eligibility questions

After showing programs, Neighbor offers to ask a few questions. It goes ahead
only if the person says yes.

- **One question at a time:** the interview continues until every required
  answer is known. Then the PolicyEngine calculator estimates eligibility for
  eight benefits: SNAP, Medicaid, EITC, Child Tax Credit, WIC, TANF, free school
  meals and ACA health subsidies.
- **Vague answers get a follow-up:** for example, an amount with no period
  ("per month, or per year?") or an hourly wage ("how many hours a week?").
- **Declined questions are skipped:** Neighbor never fills in a guess.

## Machine learning

Both models run on the server and are trained in rounds. Each round is tested
on examples it never trained on, and a new model replaces the saved one only if
it scores better.

### Need matching: what is the person asking for?

`src/ml/needs.py` reads what someone says ("my grandfather can't walk
anymore") and ranks the programs that fit. It works in three steps:

1. **Reading the words:** TF-IDF on words and short letter sequences (which
   copes with typos) feeds a logistic regression classifier.
2. **Blending:** the model's ranking is combined with weighted keyword search.
3. **Urgency:** when the need sounds urgent ("tonight", "nothing to eat"),
   same-day help moves up.

It learns from:

- the catalog text, including the city's full official program descriptions;
- everyday phrasings in `data/needs/phrases.json`;
- **80 composite real-life stories** (`data/needs/stories.jsonl`).

The stories are based on hardships that published reporting documents among
working-class and low-income New Yorkers and retired older adults. Sources are
listed in `data/needs/sources.json`. The stories were written for this project;
no posts from Reddit or elsewhere were copied.

```bash
python -m scripts.train_needs
```

Half the stories are for learning; the other half are a final exam. Results
are in `reports/needs_report.md`. On the exam, the right program appears in the
top three 95% of the time, against 88% for keyword search alone. We wrote the
exam stories ourselves, so real users will likely score lower. To teach the
model more, add stories, retrain, and commit the updated `data/ml/needs.joblib`
(Render uses the committed file; it doesn't retrain).

### Eligibility: which question to ask next

The rest of `src/ml/` is a second model. For each of the eight benefits, it
predicts the chance that PolicyEngine would call a household likely eligible,
**from partial answers**. Unknown answers stay unknown; they are never treated
as zero. It is used for two things:

- **Choosing the next question:** for each unanswered topic, the model imagines
  plausible answers and measures how much its prediction would move. The topic
  that could change the outcome most is asked next.
- **A running estimate:** Neighbor may say a program "looks promising so far".
  It never says a program is unlikely, and the final result always comes from
  PolicyEngine on complete answers.

```bash
python -m scripts.train_model              # 4 rounds; runs PolicyEngine (~20 min)
python -m scripts.train_model --rounds 0   # rebuild from saved labels (~1 min)
```

Training works like this:

1. **Labelling:** PolicyEngine labels fictional households, generated by
   `src/ml/simulate.py` plus the original `data/synthetic.csv`. No real
   people's data is used.
2. **Learning:** gradient-boosted trees with calibrated probabilities, trained on
   each household and on "mid-conversation" versions with answers missing.
3. **Testing:** a fixed exam set measures accuracy, calibration and *missed
   benefits*: eligible programs the model would have called unlikely if it
   stopped early.
4. **Active learning:** the script generates new households, picks the ones the
   model is least sure about, has PolicyEngine label them, and trains again.

Results are in `reports/model_report.md`. The labelled households
(`data/ml/*.jsonl`) are committed. Because the households are invented, the
results show how well the model imitates the calculator, not real-world
accuracy.

## Look and feel

The neighbor is a pixel-art character drawn on a canvas (`web/sprite.js`). It
looks at you while idle, listens when tapped, and mouths its reply as the text
appears (there is no sound). Each new conversation brings a neighbor with a
different look, because New York is home to people from everywhere. Behind it,
an 8-bit New York street (`web/city.js`) with taxis, buses and people walking
changes with each new conversation too.

## Privacy

- **Speech:** recognition happens in the browser (Web Speech API, in
  `web/app.js`). Chrome sends the audio to Google's speech service; the server
  only receives the text.
- **Conversations:** kept in server memory for up to one hour. There is no
  database.
- **Location:** only a ZIP code or borough, never a street address, and it
  is used on this server to sort places by distance.
- **Personal details:** no names, documents or Social Security numbers are
  needed. Use made-up details while testing.

## Limits

- This is a research prototype, not an official eligibility decision. The
  agency running each program decides.
- The calculator uses **2025 rules** (`policyengine-us` 2.140.3), so estimates
  may not match this year's income limits.
- It assumes one family filing taxes together.
- Rent, disability, pregnancy and children's income are asked about but not yet
  passed to the calculator.
- City and nonprofit programs are suggested by topic; their own eligibility
  rules aren't checked.
- Speech recognition can mishear numbers such as income or rent.

## Tests

```bash
python -m pytest tests/ -q     # about 107 tests, under 1 min
```

`policyengine-us` is pinned to **2.140.3**. Version 1.771.2 is broken: it
imports `spm_calculator.forecast`, which doesn't exist in any published
`spm-calculator`. Installing `policyengine-us-data` pulls in that broken
version, so don't install it. Re-run the tests after any dependency change.

## Project layout

```
src/web.py          Web server: routes and in-memory sessions
src/agent.py        Conversation loop, tools, limits shown to users
src/demo.py         Conversation rules (the interviewer)
src/llm.py          Optional AI-model adapter, not used by default
src/catalog.py      Program catalog and search
src/pantries.py     Food pantries and soup kitchens near a ZIP code
src/places.py       Libraries, free computers and restrooms near a ZIP code
src/engine.py       PolicyEngine wrapper (2025 rules)
src/schema.py       Household profile shared by the interview and the engine
src/interview.py    Validated interview answers
src/questions.py    Interview questions grouped into topics
src/stopping.py     Fixed or model-chosen question order
src/cli.py          Terminal version (python -m src.cli --demo)
src/ml/             Need-matching model and eligibility model
web/                Browser interface (HTML, CSS, JavaScript, pixel art)
docs/               System design diagram (open in excalidraw.com)
scripts/            Training, data import and data-building scripts
data/               Imported programs, ZIP locations, stories, training data
reports/            Latest training results for both models
tests/              Automated tests
Dockerfile          Container build used by Render (or any Docker host)
render.yaml         Render blueprint: free plan, low-memory mode
```

## Calculator speed

PolicyEngine 2.140.3, one CPU core, eight programs:

| Step | Time |
|---|---|
| Loading the library | 38.9 s (done once when the server starts) |
| First household | 6.4 s |
| Later households (median) | 1.13 s |

That's why the calculator runs **once per conversation**, after all answers
are in, instead of after every message.
