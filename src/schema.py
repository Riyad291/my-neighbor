"""The household profile: the one shared contract in this project.

Everything codes against this. The LLM proposes updates to it, the stopping
model scores it, the engine consumes it. It is a plain dataclass on purpose —
no framework, no magic, easy to print in a failing test.

`provenance` is the part that matters for a real deployment: it separates what
the user told us from what we assumed, so the UI can show its work and so a
determination can be reconstructed without storing anything.
"""
from dataclasses import dataclass, field, asdict
from typing import Literal, Optional
import json, hashlib

Source = Literal["user", "inferred", "default"]


@dataclass
class Prov:
    source: Source
    turn: int = 0
    verbatim: str = ""


@dataclass
class Person:
    age: Optional[int] = None
    employment_income: float = 0.0
    self_employment_income: float = 0.0
    social_security: float = 0.0
    is_disabled: bool = False
    is_pregnant: bool = False

    def known(self) -> bool:
        return self.age is not None


@dataclass
class HouseholdProfile:
    adults: list[Person] = field(default_factory=list)
    children: list[Person] = field(default_factory=list)
    state: str = "NY"
    is_married: bool = False
    rent: float = 0.0
    provenance: dict[str, Prov] = field(default_factory=dict)

    # ---- validation -------------------------------------------------
    def errors(self) -> list[str]:
        """Return reasons this profile cannot be sent to the engine."""
        e = []
        if not self.adults:
            e.append("no adults")
        for i, p in enumerate(self.adults + self.children):
            if p.age is None:
                e.append(f"person {i} has no age")
            elif not (0 <= p.age <= 120):
                e.append(f"person {i} age out of range: {p.age}")
            if p.employment_income < 0:
                e.append(f"person {i} negative income")
        for i, c in enumerate(self.children):
            if c.age is not None and c.age >= 19:
                e.append(f"child {i} is {c.age}; move to adults")
        if self.is_married and len(self.adults) < 2:
            e.append("married but fewer than 2 adults")
        return e

    def complete(self) -> bool:
        return not self.errors()

    # ---- identity ---------------------------------------------------
    def canonical(self) -> str:
        """Stable string for cache keys. Provenance is deliberately excluded:
        two profiles with the same facts get the same determination."""
        d = asdict(self)
        d.pop("provenance", None)
        return json.dumps(d, sort_keys=True, separators=(",", ":"))

    def cache_key(self) -> str:
        return hashlib.sha256(self.canonical().encode()).hexdigest()[:16]

    # ---- feature view for the stopping model ------------------------
    def features(self) -> dict:
        """Flat view with explicit missingness. NaN means 'not asked yet' —
        the model must be able to tell that apart from a real zero."""
        import math
        nan = math.nan
        inc = sum(p.employment_income + p.self_employment_income
                  for p in self.adults + self.children) if self.adults else nan
        ages = [p.age for p in self.adults if p.age is not None]
        kid_ages = [c.age for c in self.children if c.age is not None]
        return {
            "n_adults": len(self.adults) if self.adults else nan,
            "n_children": len(self.children),
            "total_income": inc,
            "min_adult_age": min(ages) if ages else nan,
            "max_adult_age": max(ages) if ages else nan,
            "min_child_age": min(kid_ages) if kid_ages else nan,
            "any_disabled": float(any(p.is_disabled for p in self.adults)),
            "any_pregnant": float(any(p.is_pregnant for p in self.adults)),
            "is_married": float(self.is_married),
            "rent": self.rent,
        }
