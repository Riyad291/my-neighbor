"""How the model tests itself, on households it never trained on.

1. Accuracy with full answers (AUC, accuracy, Brier score) per program.
2. Accuracy with partial answers (what it knows mid-conversation): log loss.
3. Calibration: when it says 80%, is it right ~80% of the time? (ECE)
4. Simulated interviews: ask topics one at a time, in the fixed order or the
   model's chosen order, and stop as soon as the model is confident. Measure
   topics asked, and how often a truly eligible program was predicted "no"
   at that point (missed benefits: the failure this project exists to prevent).
"""
import random

import numpy as np

from ..questions import FIXED_ORDER, STRUCTURAL, group_fields, open_groups
from .features import featurize, random_partial, reveal
from .label import PROGRAMS


def _label_matrix(labels):
    return np.array([[np.nan if l[p] is None else l[p] for p in PROGRAMS] for l in labels], dtype=float)


def _ece(p, y, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    total, error = len(p), 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        inside = (p >= lo) & ((p < hi) | (hi == 1))
        if inside.any():
            error += inside.sum() / total * abs(p[inside].mean() - y[inside].mean())
    return float(error)


def simulate_interviews(model, households: list[dict], learned: bool):
    """Ask topics one at a time until the model is confident or nothing is left.
    All households advance together so each step is one batched model call.
    Returns (topics asked, predictions at the moment each stopped)."""
    asked = [list(STRUCTURAL) for _ in households]
    final = [None] * len(households)
    active = list(range(len(households)))
    while active:
        answers = [reveal(households[i], asked[i]) for i in active]
        probabilities = model.predict(answers)
        still = []
        for k, i in enumerate(active):
            if not open_groups(answers[k]) or model.is_confident(probabilities[k]):
                final[i] = probabilities[k]
            else:
                still.append(k)
        if learned and still:
            rankings = model.rank_groups_many([answers[k] for k in still])
            for k, ranking in zip(still, rankings):
                asked[active[k]].append(ranking[0][0])
        else:
            for k in still:
                remaining = open_groups(answers[k])
                asked[active[k]].append(next(g for g in FIXED_ORDER if g in remaining))
        active = [active[k] for k in still]
    return [len(a) for a in asked], final


def evaluate(model, households, labels, seed=123, interviews=400) -> dict:
    Y = _label_matrix(labels)
    report = {"test_households": len(households), "programs": {}}

    # 1. full answers
    P_full = model.predict(households)
    from sklearn.metrics import roc_auc_score
    for j, program in enumerate(PROGRAMS):
        keep = ~np.isnan(Y[:, j])
        y, p = Y[keep, j], P_full[keep, j]
        entry = {"positive_rate": round(float(y.mean()), 3),
                 "accuracy": round(float(((p >= 0.5) == y).mean()), 3),
                 "brier": round(float(((p - y) ** 2).mean()), 4)}
        if len(set(y.tolist())) == 2:
            entry["auc"] = round(float(roc_auc_score(y, p)), 3)
        report["programs"][program] = entry

    # 2 + 3. partial answers and calibration (same fixed snapshots every round)
    rng = random.Random(seed)
    partials, owners = [], []
    for i, full in enumerate(households):
        for _ in range(4):
            partials.append(random_partial(full, rng))
            owners.append(i)
    P_part = model.predict(partials)
    Y_part = Y[owners]
    keep = ~np.isnan(Y_part)
    p, y = np.clip(P_part[keep], 1e-6, 1 - 1e-6), Y_part[keep]
    report["partial_log_loss"] = round(float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean()), 4)
    report["partial_brier"] = round(float(((p - y) ** 2).mean()), 4)
    report["calibration_error"] = round(_ece(p, y), 4)
    report["full_brier"] = round(float(np.nanmean((P_full - Y) ** 2)), 4)

    # 4. simulated interviews
    rng = random.Random(seed + 1)
    chosen = rng.sample(range(len(households)), min(interviews, len(households)))
    full_topics = [sum(1 for g in FIXED_ORDER if group_fields(g, households[i])) for i in chosen]
    for name, learned in (("fixed_order", False), ("learned_order", True)):
        topics, stopped = simulate_interviews(model, [households[i] for i in chosen], learned)
        truth = Y[chosen]
        known = ~np.isnan(truth)
        stopped = np.array(stopped)
        eligible, ineligible = (truth == 1) & known, (truth == 0) & known
        report[name] = {"avg_topics_asked": round(float(np.mean(topics)), 2),
                        "missed_benefit_rate": round(float((eligible & (stopped < 0.5)).sum() / max(eligible.sum(), 1)), 4),
                        "false_hope_rate": round(float((ineligible & (stopped >= 0.5)).sum() / max(ineligible.sum(), 1)), 4)}
    report["full_questionnaire_topics"] = round(float(np.mean(full_topics)), 2)
    return report
