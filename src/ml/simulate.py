"""Fictional household generator. Produces complete, valid interview answers.

The proportions are invented for variety, not taken from Census data. They are
deliberately broad: several earners, self-employment, Social Security, children
with jobs, disability, pregnancy. Real ACS PUMS households (src/pums.py) can
replace this generator later without changing anything downstream.
"""
import random


def _money(rng, low, high):
    return float(round(rng.uniform(low, high), -1))


def sample_answers(rng: random.Random, n_adults=None, n_children=None) -> dict:
    na = n_adults or rng.choices([1, 2, 3], [0.50, 0.40, 0.10])[0]
    nc = rng.choices([0, 1, 2, 3, 4], [0.45, 0.22, 0.18, 0.10, 0.05])[0] if n_children is None else n_children
    a = {"state": "NY", "n_adults": na, "n_children": nc,
         "is_married": na >= 2 and rng.random() < 0.6,
         "rent": _money(rng, 700, 3500) if rng.random() < 0.75 else 0.0}

    senior_household = rng.random() < 0.2
    for i in range(na):
        p = f"adults.{i}."
        age = rng.randint(65, 92) if senior_household else rng.randint(19, 64)
        if i and rng.random() < 0.3:                     # e.g. a grown child or a grandparent
            age = rng.randint(19, 30) if rng.random() < 0.5 else rng.randint(55, 90)
        disabled = rng.random() < 0.08
        works = rng.random() < (0.15 if age >= 65 else 0.35 if disabled else 0.72)
        wage = 0.0
        if works:
            low, high = rng.choices([(1000, 15000), (15000, 35000), (35000, 70000), (70000, 160000)],
                                    [0.22, 0.35, 0.28, 0.15])[0]
            wage = _money(rng, low, high)
        ss = 0.0
        if age >= 65 and rng.random() < 0.9:
            ss = _money(rng, 8000, 32000)
        elif disabled and rng.random() < 0.6:
            ss = _money(rng, 6000, 18000)
        a |= {p + "age": age, p + "employment_income": wage,
              p + "self_employment_income": _money(rng, 2000, 45000) if rng.random() < 0.1 else 0.0,
              p + "social_security": ss, p + "is_disabled": disabled,
              p + "is_pregnant": 19 <= age <= 44 and rng.random() < 0.06}

    for i in range(nc):
        p = f"children.{i}."
        age = rng.randint(0, 18)
        job = age >= 15 and rng.random() < 0.15
        a |= {p + "age": age, p + "employment_income": _money(rng, 1000, 10000) if job else 0.0,
              p + "self_employment_income": 0.0,
              p + "social_security": _money(rng, 3000, 9000) if rng.random() < 0.02 else 0.0,
              p + "is_disabled": rng.random() < 0.04,
              p + "is_pregnant": age >= 15 and rng.random() < 0.01}
    return a
