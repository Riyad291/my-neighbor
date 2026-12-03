"""Teach Neighbor to match real-life problems to programs, and test it.

    python -m scripts.train_needs

Real-life stories (data/needs/stories.jsonl) are split in two: odd-numbered
stories are for learning and tuning, even-numbered stories are a final exam the
model never trains on. Rounds:

  0. Keyword search alone (the baseline).
  1. Model trained only on the catalog's own words; blend settings tuned on
     the learning stories.
  2. Model that also learns from the learning stories (scored by 5-fold
     cross-validation, so it is never graded on a story it studied).

A round is kept only if it beats the previous champion on the learning
stories. The exam score is reported for every round. The shipped model
(data/ml/needs.joblib) is the champion's recipe retrained on all stories.
Add stories to data/needs/stories.jsonl and run again: it keeps learning.
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "reports" / "needs_report.md"
HISTORY = ROOT / "data" / "ml" / "needs_history.json"
WEIGHTS = (0.2, 0.3, 0.4, 0.6, 0.8, 1.0)
BONUSES = (0.25,)   # a rule, not tuned: when the need is urgent, same-day help comes first


def log(*parts):
    print(*parts, file=sys.stderr, flush=True)


def rank_ids(items, model):
    from src.catalog import search_programs
    return [[p["id"] for p in search_programs(s["text"], limit=8, model=model)] for s in items]


def objective(metrics):
    """One number to compare rounds: finding something useful in the top 3 matters most."""
    urgent = metrics["urgent_same_day_at_3"] or 0.0
    return round(0.5 * metrics["hit_at_3"] + 0.3 * metrics["recall_at_5"] + 0.1 * metrics["mrr"] + 0.1 * urgent, 4)


def tune(model, items, by_id):
    """Pick the blend weight and urgency bonus that do best on `items`."""
    from src.ml.needs import score_rankings
    best = None
    for weight in WEIGHTS:
        for bonus in BONUSES:
            model.weight, model.urgent_bonus = weight, bonus
            score = objective(score_rankings(rank_ids(items, model), items, by_id))
            if best is None or score > best[0]:
                best = (score, weight, bonus)
    model.weight, model.urgent_bonus = best[1], best[2]
    return best


def cross_validated(base_texts, base_labels, dev, by_id, folds=5, seed=0):
    """Train on catalog + 4/5 of the learning stories, score the held-out 1/5."""
    from src.ml.needs import NeedModel, story_examples, score_rankings
    order = dev[:]
    random.Random(seed).shuffle(order)
    rankings, ordered, settings = [], [], []
    for k in range(folds):
        held = order[k::folds]
        taught = [s for s in order if s not in held]
        texts, labels = story_examples(taught)
        model = NeedModel.fit(base_texts + texts, base_labels + labels)
        settings.append(tune(model, taught, by_id)[1:])
        rankings += rank_ids(held, model)
        ordered += held
    weight = sorted(w for w, _ in settings)[folds // 2]
    bonus = sorted(b for _, b in settings)[folds // 2]
    return score_rankings(rankings, ordered, by_id), weight, bonus


def main():
    from src.catalog import PROGRAMS
    from src.ml.needs import NeedModel, catalog_examples, score_rankings, split, stories, story_examples, MODEL_PATH
    by_id = {p["id"]: p for p in PROGRAMS}
    every = stories()
    unknown = sorted({pid for s in every for pid in s["helpful"]} - set(by_id))
    if unknown:
        raise SystemExit(f"stories.jsonl names programs that are not in the catalog: {unknown}")
    dev, test = split(every)
    log(f"{len(PROGRAMS)} programs; {len(dev)} learning stories, {len(test)} exam stories")
    base_texts, base_labels = catalog_examples(PROGRAMS)
    rounds = []

    # Round 0: keywords only.
    rounds.append({"round": 0, "name": "Keyword search", "learning": score_rankings(rank_ids(dev, None), dev, by_id),
                   "exam": score_rankings(rank_ids(test, None), test, by_id), "recipe": None})

    # Round 1: catalog words only.
    log("Round 1: training on the catalog's own words…")
    model = NeedModel.fit(base_texts, base_labels)
    _, weight, bonus = tune(model, dev, by_id)
    models = {0: None, 1: model}
    rounds.append({"round": 1, "name": "Model, catalog words", "learning": score_rankings(rank_ids(dev, model), dev, by_id),
                   "exam": score_rankings(rank_ids(test, model), test, by_id),
                   "recipe": {"stories": False, "weight": weight, "urgent_bonus": bonus}})

    # Round 2: also learns from real-life stories.
    log("Round 2: learning from real-life stories (5-fold cross-validation)…")
    learning, weight, bonus = cross_validated(base_texts, base_labels, dev, by_id)
    texts, labels = story_examples(dev)
    model = NeedModel.fit(base_texts + texts, base_labels + labels, weight=weight, urgent_bonus=bonus)
    models[2] = model
    rounds.append({"round": 2, "name": "Model + learned from stories", "learning": learning,
                   "exam": score_rankings(rank_ids(test, model), test, by_id),
                   "recipe": {"stories": True, "weight": weight, "urgent_bonus": bonus}})

    champion = rounds[0]
    for r in rounds:
        r["objective"] = objective(r["learning"])
        r["kept"] = r is rounds[0] or r["objective"] > champion["objective"] + 0.005
        if r["kept"]:
            champion = r
        log(f"  round {r['round']} {r['name']}: learning {r['objective']}, exam hit@3 {r['exam']['hit_at_3']}, "
            f"recall@5 {r['exam']['recall_at_5']}{'  <- kept' if r['kept'] else ''}")

    recipe = champion["recipe"]
    if recipe is None:
        MODEL_PATH.unlink(missing_ok=True)
        log("Keywords stayed best; no model shipped.")
    else:
        texts, labels = story_examples(every) if recipe["stories"] else ([], [])
        final = NeedModel.fit(base_texts + texts, base_labels + labels,
                              weight=recipe["weight"], urgent_bonus=recipe["urgent_bonus"])
        final.save(MODEL_PATH)
        trained_on = f"the catalog and all {len(every)} stories" if recipe["stories"] else "the catalog"
        log(f"Shipped round {champion['round']}'s recipe, trained on {trained_on} -> {MODEL_PATH.relative_to(ROOT)}")

    # What the champion still gets wrong on the exam, for people to fix.
    chosen = models[champion["round"]]
    misses = []
    for story, ids in zip(test, rank_ids(test, chosen)):
        if not set(story["helpful"]) & set(ids[:3]):
            misses.append((story, ids[:3]))
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(rounds, indent=1))
    write_report(rounds, champion, misses, by_id, len(PROGRAMS), len(dev), len(test))
    log(f"Report: {REPORT.relative_to(ROOT)}")


def write_report(rounds, champion, misses, by_id, n_programs, n_dev, n_test):
    REPORT.parent.mkdir(exist_ok=True)
    pct = lambda v: "–" if v is None else f"{v:.0%}"
    lines = ["# Need matching: training report", "",
             "Generated by `python -m scripts.train_needs`. The model learns which programs fit a problem",
             "described in everyday words. It is tested on real-life stories: composites of hardships",
             "documented in published reporting on New Yorkers (sources in `data/needs/sources.json`).",
             f"{n_programs} programs; {n_dev} stories for learning, {n_test} for the final exam (never trained on",
             "before the exam is scored).", "",
             "| Round | Approach | Learning score | Exam: useful program in top 3 | Exam: helpful programs in top 5 | Exam: MRR | Exam: urgent → same-day help in top 3 | Kept |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rounds:
        e = r["exam"]
        lines.append(f"| {r['round']} | {r['name']} | {r['objective']} | {pct(e['hit_at_3'])} | {pct(e['recall_at_5'])} | "
                     f"{e['mrr']} | {pct(e['urgent_same_day_at_3'])} | {'yes' if r['kept'] else 'no'} |")
    lines += ["", f"Champion: round {champion['round']} ({champion['name']}).", "",
              "## Exam stories it still misses (nothing helpful in the top 3)", ""]
    if not misses:
        lines.append("None.")
    for story, top in misses:
        lines.append(f"- \"{story['text']}\" — expected {', '.join(story['helpful'][:3])}; "
                     f"got {', '.join(top) or 'nothing'}")
    lines += ["", "## How to read this", "",
              "- **Learning score** decides which round is kept (0.5 × top-3 hit + 0.3 × top-5 recall + 0.1 × MRR + 0.1 × urgent).",
              "  Round 2 is scored by cross-validation, so it is never graded on a story it studied.",
              "- **Exam** numbers come from stories no round trained on, so they show how it does on new problems.",
              "- Caveat: the stories, the everyday phrases and the code were written by the same developer, who saw",
              "  earlier exam misses before writing the phrases, so exam scores may be somewhat optimistic.",
              "- To teach it more, add stories to `data/needs/stories.jsonl` (id, text, helpful program ids, urgent) and rerun."]
    REPORT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
