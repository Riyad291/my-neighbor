# Work ownership for the December 14 showcase

The current application connects the interface, catalog, agent tools, and
historical engine. These are proposed task boundaries, not assignments sent to
anyone. Every teammate should deliver code or reviewed evidence through a
branch and explain their own contribution.

| Owner | Work | Reviewable deliverable |
| --- | --- | --- |
| Riyad | Agent/backend and integration | Explain src/agent.py and src/web.py; test a fictional live conversation; resolve actual integration failures |
| Data teammate | Source and household preparation | Review the seven catalog entries; record official sources and review dates; implement PUMS mapping with documented missing fields |
| Model/evaluation teammate | Baseline and experiment | Fixed held-out household set; expected/reference results; missed-benefit rate, unsupported recommendations, turns and latency; then a stopping-policy experiment |
| Interface/demo teammate | Usability and presentation | Try the interface with users, record friction, improve it, prepare a short demo video and backup examples |

## Small first deliveries

- Data: review SNAP, Cash Assistance, and One Shot Deal entries and propose any
  wording corrections with source links. Do not implement unsupported thresholds.
- Evaluation: specify ten fictional test conversations, including unknown
  income, explicit zero, corrected facts, unsupported topics, and tool failure.
- Interface: complete a desktop/mobile walkthrough and report three concrete
  usability findings; prepare a 60–90 second demo outline.
- Riyad: run the app locally and trace one browser message through the HTTP
  handler, agent loop, tool dispatch, validated state, and result rendering.

## Claims to establish before showcasing

“Works in a scripted demo,” “passes automated tests,” “extracts real user facts
reliably,” and “matches official program rules” are different claims. Measure
them separately. Do not describe the existing 2025 calculator as current-year
screening or claim that fewer questions have already been demonstrated.

A learned stopping policy remains a stretch goal. Do not delay the working
baseline, source verification or the live conversational evaluation for it.
