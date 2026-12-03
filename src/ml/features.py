"""Answers (possibly partial) -> one numeric row for the model.

NaN means "not known yet". It is never replaced with zero: a household whose
income we have not asked about is different from one with no income, and the
model has to learn that difference. Each aggregate is NaN unless every part of
it is known (total income needs every person's income).
"""
import math
import random

from ..questions import FIXED_ORDER, STRUCTURAL, group_fields

NAN = math.nan
FEATURES = ["n_adults", "n_children", "household_size", "min_adult_age", "max_adult_age",
            "n_seniors", "min_child_age", "n_under_5", "n_under_19_school", "is_married",
            "wages", "self_employment", "social_security", "child_income", "total_income",
            "income_per_person", "any_disabled", "any_pregnant", "rent"]


def _all_known(answers, fields):
    return all(f in answers for f in fields)


def _sum(answers, fields):
    return float(sum(answers[f] for f in fields)) if _all_known(answers, fields) else NAN


def featurize(answers: dict) -> list[float]:
    row = dict.fromkeys(FEATURES, NAN)
    if "n_adults" in answers and "n_children" in answers:
        na, nc = answers["n_adults"], answers["n_children"]
        row |= {"n_adults": na, "n_children": nc, "household_size": na + nc}
        adult_ages = group_fields("adult_ages", answers)
        if _all_known(answers, adult_ages):
            ages = [answers[f] for f in adult_ages]
            row |= {"min_adult_age": min(ages), "max_adult_age": max(ages),
                    "n_seniors": sum(a >= 65 for a in ages)}
        child_ages = group_fields("child_ages", answers)
        if _all_known(answers, child_ages):
            ages = [answers[f] for f in child_ages]
            row |= {"min_child_age": min(ages) if ages else -1,   # -1: known to have no children
                    "n_under_5": sum(a < 5 for a in ages),
                    "n_under_19_school": sum(5 <= a < 19 for a in ages)}
        for group in ("wages", "self_employment", "social_security", "child_income"):
            row[group] = _sum(answers, group_fields(group, answers))
        parts = [row[g] for g in ("wages", "self_employment", "social_security", "child_income")]
        if not any(math.isnan(p) for p in parts):
            row["total_income"] = sum(parts)
            row["income_per_person"] = row["total_income"] / (na + nc)
        for group, name in (("disability", "any_disabled"), ("pregnancy", "any_pregnant")):
            fields = group_fields(group, answers)
            values = [answers[f] for f in fields if f in answers]
            row[name] = 1.0 if any(values) else (0.0 if len(values) == len(fields) else NAN)
    if "is_married" in answers:
        row["is_married"] = float(answers["is_married"])
    if "rent" in answers:
        row["rent"] = float(answers["rent"])
    return [row[name] for name in FEATURES]


def reveal(full: dict, groups) -> dict:
    """The answers a conversation would have after asking only these groups."""
    groups = set(groups)
    if "household" not in groups:
        groups &= set(STRUCTURAL)   # nothing per-person is askable before the counts
    return {f: full[f] for g in groups for f in group_fields(g, full) if f in full}


def random_partial(full: dict, rng: random.Random) -> dict:
    """A random mid-conversation snapshot, for training on partial information."""
    keep = rng.random()
    groups = [g for g in FIXED_ORDER if rng.random() < keep]
    if rng.random() < 0.85:
        groups += ["household"]
    return reveal(full, groups)
