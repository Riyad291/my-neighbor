"""Train the eligibility model in rounds: learn, test itself, find its weak
spots, get those labelled by PolicyEngine, and learn again.

    python -m scripts.train_model                  # 4 rounds of 200 new households
    python -m scripts.train_model --rounds 0       # retrain from saved labels only
                                                   # (fast; no PolicyEngine needed)

Every round:
  1. Train a challenger on all labelled households so far.
  2. Test it on a fixed exam set it never trains on (data/ml/test.jsonl).
  3. Keep it (data/ml/model.joblib) only if it beats the current champion.
  4. Active learning: imagine thousands of new households, pick those the
     model is least sure about (plus some random ones), label them with
     PolicyEngine and add them to the training data.

Outputs: data/ml/train.jsonl and test.jsonl (labelled households, committed),
data/ml/model.joblib (the model, not committed: rebuild with --rounds 0),
data/ml/history.json and reports/model_report.md.
"""
import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "ml"
TRAIN, TEST = DATA / "train.jsonl", DATA / "test.jsonl"
MODEL, HISTORY = DATA / "model.joblib", DATA / "history.json"
REPORT = ROOT / "reports" / "model_report.md"


def log(*parts):
    print(*parts, file=sys.stderr, flush=True)


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def append(path, records):
    with path.open("a") as handle:
        for record in records:
            handle.write(json.dumps(record, sort_keys=True) + "\n")


def from_synthetic_csv():
    """The original 400 labelled households (data/synthetic.csv) in interview form.
    make_synthetic.py puts all wages, Social Security and disability on the first
    adult, and nothing else, so the answers can be rebuilt exactly."""
    import pandas as pd
    from src.ml.label import PROGRAMS
    records = []
    for _, row in pd.read_csv(ROOT / "data" / "synthetic.csv").iterrows():
        na, nc = int(row.n_adults), int(row.n_children)
        a = {"state": "NY", "n_adults": na, "n_children": nc,
             "is_married": bool(row.is_married), "rent": float(row.rent)}
        for group, ages in (("adults", json.loads(row.adult_ages)), ("children", json.loads(row.child_ages))):
            for i, age in enumerate(ages):
                first = group == "adults" and i == 0
                a |= {f"{group}.{i}.age": int(age),
                      f"{group}.{i}.employment_income": float(row.total_income) if first else 0.0,
                      f"{group}.{i}.self_employment_income": 0.0,
                      f"{group}.{i}.social_security": float(row.social_security) if first else 0.0,
                      f"{group}.{i}.is_disabled": bool(row.any_disabled) and first,
                      f"{group}.{i}.is_pregnant": False}
        labels = {p: (None if pd.isna(row[f"elig_{p}"]) else int(row[f"elig_{p}"])) for p in PROGRAMS}
        records.append({"answers": a, "labels": labels, "origin": "synthetic_csv", "round": 0})
    return records


def train_and_test(train, test, seed):
    from src.ml.evaluate import evaluate
    from src.ml.model import EligibilityModel
    started = time.time()
    model = EligibilityModel.fit([r["answers"] for r in train], [r["labels"] for r in train], seed=seed)
    trained = time.time() - started
    report = evaluate(model, [r["answers"] for r in test], [r["labels"] for r in test])
    report["train_households"] = len(train)
    report["train_seconds"] = round(trained, 1)
    return model, report


def better(new, old):
    """Promote on a clear gain in mid-conversation accuracy, or on fewer missed
    benefits (eligible programs called unlikely) without losing accuracy."""
    if old is None:
        return True
    loss_new, loss_old = new["partial_log_loss"], old["partial_log_loss"]
    missed_new = new["learned_order"]["missed_benefit_rate"]
    missed_old = old["learned_order"]["missed_benefit_rate"]
    return loss_new < loss_old - 0.002 or (loss_new <= loss_old + 0.001 and missed_new <= missed_old - 0.005)


def pick_uncertain(model, rng, batch, pool_size):
    """Uncertainty sampling. Scored on FULL answers: with partial answers some
    program is always near 50/50 because of what is unknown, which says
    nothing about where the model itself is weak."""
    from src.ml.simulate import sample_answers
    pool = [sample_answers(rng) for _ in range(pool_size)]
    p = model.predict(pool)
    doubt = np.minimum(p, 1 - p).sum(axis=1)      # summed over programs: 0 = sure of everything
    focused = int(batch * 0.75)
    order = np.argsort(-doubt)
    chosen = list(order[:focused]) + rng.sample(list(order[focused:]), batch - focused)
    return [pool[i] for i in chosen], [round(float(doubt[i]), 3) for i in order[:focused]]


def write_report(history, champion_round):
    REPORT.parent.mkdir(exist_ok=True)
    champ = next(h for h in history if h["round"] == champion_round)
    lines = ["# Eligibility model: training report", "",
             "Generated by `python -m scripts.train_model`. Labels come from PolicyEngine",
             "(2025 rules) on fictional households; this measures how well the model imitates",
             "the engine, not real-world eligibility.", "",
             "## Rounds", "",
             "| Round | Train households | Partial log loss | Calibration error | Missed benefits (learned order) | Topics asked (learned / fixed / all) | Kept |",
             "|---|---|---|---|---|---|---|"]
    for h in history:
        lines.append(f"| {h['round']} | {h['train_households']} | {h['partial_log_loss']} | {h['calibration_error']} | "
                     f"{h['learned_order']['missed_benefit_rate']:.1%} | {h['learned_order']['avg_topics_asked']} / "
                     f"{h['fixed_order']['avg_topics_asked']} / {h['full_questionnaire_topics']} | {'yes' if h['promoted'] else 'no'} |")
    lines += ["", f"## Champion (round {champion_round}), per program, full answers", "",
              "| Program | Positive rate | Accuracy | AUC | Brier |", "|---|---|---|---|---|"]
    for program, m in champ["programs"].items():
        lines.append(f"| {program} | {m['positive_rate']:.0%} | {m['accuracy']:.1%} | {m.get('auc', '–')} | {m['brier']} |")
    lines += ["", "## How to read this", "",
              "- **Partial log loss**: error when only some answers are known (lower is better). A round is kept if this clearly improves,\n  or if missed benefits drop by half a point or more without this getting worse.",
              "- **Calibration error**: gap between stated confidence and actual hit rate (0 is perfect).",
              "- **Missed benefits**: share of truly eligible programs the model called unlikely when it stopped early.",
              "  The app still runs PolicyEngine on complete answers, so this is the cost an early stop *would* have.",
              "- **Topics asked**: question topics until the model was confident, choosing order itself vs the fixed order,",
              "  against every applicable topic. Fewer topics with a low missed-benefit rate is the goal."]
    REPORT.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--batch", type=int, default=200, help="new households labelled per round")
    parser.add_argument("--test", type=int, default=400, help="size of the fixed exam set")
    parser.add_argument("--pool", type=int, default=4000, help="imagined households to choose from")
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    from src.ml.label import Labeler
    from src.ml.model import EligibilityModel
    from src.ml.simulate import sample_answers

    need_engine = args.rounds > 0 or not TEST.exists() or not TRAIN.exists()
    labeler = Labeler(args.workers) if need_engine else None
    if labeler:
        log(f"Starting {labeler.workers} PolicyEngine workers (loading takes a little while)…")
        labeler.__enter__()
    try:
        if not TEST.exists():
            rng = random.Random(10_000 + args.seed)
            houses = [sample_answers(rng) for _ in range(args.test)]
            log(f"Labelling the fixed exam set: {len(houses)} households…")
            append(TEST, [{"answers": h, "labels": l, "origin": "exam", "round": 0}
                          for h, l in zip(houses, labeler.label(houses))])
        if not TRAIN.exists():
            seed_records = from_synthetic_csv()
            check = random.Random(args.seed).sample(seed_records, 12)
            agree = sum(r["labels"] == l for r, l in zip(check, labeler.label([r["answers"] for r in check])))
            log(f"Self-check: re-labelled 12 rows of data/synthetic.csv; {agree}/12 match the stored labels.")
            rng = random.Random(20_000 + args.seed)
            houses = [sample_answers(rng) for _ in range(args.batch)]
            log(f"Labelling {len(houses)} random starter households…")
            append(TRAIN, seed_records + [{"answers": h, "labels": l, "origin": "random", "round": 0}
                                          for h, l in zip(houses, labeler.label(houses))])

        history = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
        first = (history[-1]["round"] + 1) if history else 0
        champion = next((h for h in reversed(history) if h["promoted"]), None)
        test = read(TEST)
        if champion and MODEL.exists():
            from src.ml.evaluate import evaluate
            champion = evaluate(EligibilityModel.load(MODEL), [r["answers"] for r in test],
                                [r["labels"] for r in test]) | {"round": champion["round"]}
        elif champion:
            champion = None   # model file missing (fresh checkout): retrain counts as new champion

        for step in range(args.rounds + 1):
            number = first + step
            train = read(TRAIN)
            log(f"\nRound {number}: training on {len(train)} households, testing on {len(test)}…")
            model, report = train_and_test(train, test, args.seed + number)
            report["round"] = number
            report["promoted"] = better(report, champion)
            log(f"  partial log loss {report['partial_log_loss']}  calibration error {report['calibration_error']}")
            log(f"  topics until confident: learned {report['learned_order']['avg_topics_asked']}, fixed "
                f"{report['fixed_order']['avg_topics_asked']}, all {report['full_questionnaire_topics']}; "
                f"missed benefits {report['learned_order']['missed_benefit_rate']:.1%}")
            if report["promoted"]:
                model.save(MODEL)
                champion = report
                log("  -> better than the champion; saved")
            else:
                log("  -> not better; kept the previous model")
            history.append(report)
            HISTORY.write_text(json.dumps(history, indent=1))
            if step == args.rounds:
                break
            rng = random.Random(30_000 + number + args.seed)
            houses, doubt = pick_uncertain(model, rng, args.batch, args.pool)
            log(f"  labelling {len(houses)} new households (most uncertain doubt {doubt[0]:.2f}, "
                f"least {doubt[-1]:.2f} of the chosen)…")
            append(TRAIN, [{"answers": h, "labels": l, "origin": "active", "round": number + 1}
                           for h, l in zip(houses, labeler.label(houses))])
        write_report(history, champion["round"])
        log(f"\nChampion: round {champion['round']}. Report: {REPORT.relative_to(ROOT)}")
    finally:
        if labeler:
            labeler.__exit__(None, None, None)


if __name__ == "__main__":
    main()
