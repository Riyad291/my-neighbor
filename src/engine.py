"""Thin wrapper over PolicyEngine. This is the only place that talks to it.

Three things this module exists to handle, all learned from measurement:

1. Importing policyengine_us takes ~39 s. We import at module load so a web
   process pays it at boot, never inside a request.
2. A warm simulation costs ~1.13 s for eight programs. We cache by profile
   hash, because that is the difference between a usable request path and not.
3. Individual programs raise (heap needs inputs we do not collect). One bad
   program must never fail the whole determination.
"""
from dataclasses import dataclass
from functools import lru_cache
import logging

from policyengine_us import Simulation  # ~39 s. Deliberately at import time.

from .schema import HouseholdProfile, Person

log = logging.getLogger(__name__)

YEAR = 2025

PROGRAMS = [
    "snap", "medicaid", "eitc", "ctc", "wic",
    "tanf", "free_school_meals", "aca_ptc",
]


@dataclass
class Determination:
    amounts: dict[str, float]
    eligible: dict[str, bool]
    undetermined: list[str]
    engine_version: str

    def likely(self) -> list[str]:
        return [p for p, ok in self.eligible.items() if ok]


def to_situation(p: HouseholdProfile) -> dict:
    """HouseholdProfile -> PolicyEngine situation dict."""
    people, members = {}, []
    for i, a in enumerate(p.adults):
        k = f"adult{i}"
        people[k] = {
            "age": {YEAR: a.age},
            "employment_income": {YEAR: a.employment_income},
            "self_employment_income": {YEAR: a.self_employment_income},
            "social_security": {YEAR: a.social_security},
        }
        members.append(k)
    for j, c in enumerate(p.children):
        k = f"child{j}"
        people[k] = {"age": {YEAR: c.age}}
        members.append(k)

    # Married adults share a marital unit; everyone else gets their own.
    if p.is_married and len(p.adults) >= 2:
        marital = {"m0": {"members": ["adult0", "adult1"]}}
        rest = members[2:]
    else:
        marital, rest = {}, members
    for i, m in enumerate(rest):
        marital[f"m_{m}"] = {"members": [m]}

    return {
        "people": people,
        "families": {"f": {"members": members}},
        "tax_units": {"t": {"members": members}},
        "spm_units": {"s": {"members": members}},
        "marital_units": marital,
        "households": {"h": {"members": members,
                             "state_name": {YEAR: p.state}}},
    }


def _version() -> str:
    from importlib.metadata import version
    return version("policyengine-us")


@lru_cache(maxsize=4096)
def _compute(canonical: str) -> Determination:
    import json
    d = json.loads(canonical)
    prof = HouseholdProfile(
        adults=[Person(**a) for a in d["adults"]],
        children=[Person(**c) for c in d["children"]],
        state=d["state"], is_married=d["is_married"], rent=d["rent"],
    )
    sim = Simulation(situation=to_situation(prof))
    amounts, undetermined = {}, []
    for prog in PROGRAMS:
        try:
            amounts[prog] = float(sim.calculate(prog, YEAR).sum())
        except Exception as exc:            # one program must not sink the rest
            log.warning("program %s undetermined: %s", prog, exc)
            undetermined.append(prog)
    return Determination(
        amounts=amounts,
        eligible={k: v > 0 for k, v in amounts.items()},
        undetermined=undetermined,
        engine_version=_version(),
    )


def determine(profile: HouseholdProfile) -> Determination:
    """Compute eligibility. Raises ValueError if the profile is incomplete —
    the caller is responsible for finishing the interview first."""
    errs = profile.errors()
    if errs:
        raise ValueError(f"incomplete profile: {'; '.join(errs)}")
    return _compute(profile.canonical())


def cache_stats():
    return _compute.cache_info()
