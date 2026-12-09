"""Validated interview state. An absent answer is different from zero or False."""
from dataclasses import dataclass, field
import math
import re

from .schema import HouseholdProfile, Person, Prov

PERSON_FIELDS = tuple(Person.__dataclass_fields__)
HOUSEHOLD_FIELDS = ("state", "n_adults", "n_children", "is_married", "rent")
PERSON_PATH = re.compile(r"^(adults|children)\.(0|[1-9][0-9]*)\.([a-z_]+)$")


def _new_york() -> dict:
    """Neighbor is built for New York City, so every user is taken to live in New York."""
    return {"state": "NY"}


@dataclass
class InterviewState:
    answers: dict = field(default_factory=_new_york)
    provenance: dict = field(default_factory=lambda: {
        "state": Prov(source="default", verbatim="Neighbor serves New York City")})
    turn: int = 0

    def missing(self) -> list[str]:
        fields = list(HOUSEHOLD_FIELDS)
        for group, count in (("adults", "n_adults"), ("children", "n_children")):
            for i in range(self.answers.get(count, 0)):
                fields.extend(f"{group}.{i}.{name}" for name in PERSON_FIELDS)
        return [name for name in fields if name not in self.answers]

    def snapshot(self) -> dict:
        return {"answers": self.answers.copy(), "missing": self.missing()}

    def update(self, updates: dict, verbatim: str = "") -> None:
        """Validate the ENTIRE patch before changing state; counts precede people."""
        if not isinstance(updates, dict) or not updates:
            raise ValueError("updates must be a nonempty object")
        candidate = self.answers | updates
        for name, value in updates.items():
            match = PERSON_PATH.fullmatch(name)
            if name not in HOUSEHOLD_FIELDS and not match:
                raise ValueError(f"unknown field: {name}")
            leaf = match[3] if match else name
            if match:
                group, index = match[1], int(match[2])
                count = "n_adults" if group == "adults" else "n_children"
                size = candidate.get(count)
                if type(size) is not int or not 0 <= index < size:
                    raise ValueError(f"confirm {count} before updating {name}")
                if leaf not in PERSON_FIELDS:
                    raise ValueError(f"unknown person field: {leaf}")
            if leaf == "state":
                if value != "NY":
                    raise ValueError("this prototype supports state='NY' only")
            elif leaf in ("is_married", "is_disabled", "is_pregnant"):
                if type(value) is not bool:
                    raise ValueError(f"{name} must be true or false")
            elif leaf in ("age", "n_adults", "n_children"):
                low, high = (1, 10) if leaf == "n_adults" else (0, 20) if leaf == "n_children" else (0, 120)
                if type(value) is not int or not low <= value <= high:
                    raise ValueError(f"{name} must be an integer between {low} and {high}")
                if leaf == "age" and match[1] == "children" and value >= 19:
                    raise ValueError("people aged 19 or older belong in adults")
                if leaf == "age" and match[1] == "adults" and value < 19:
                    raise ValueError("this schema groups people aged 19+ as adults")
            elif type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite nonnegative number")
        if candidate.get("is_married") and candidate.get("n_adults", 0) < 2:
            raise ValueError("married requires at least two adults in this prototype")
        # If household size shrinks, discard answers for removed members.
        removed = []
        for name in candidate:
            match = PERSON_PATH.fullmatch(name)
            if match and int(match[2]) >= candidate.get("n_" + match[1], 0):
                removed.append(name)
        for name in removed:
            del candidate[name]
        self.answers = candidate
        self.provenance = {k: v for k, v in self.provenance.items() if k in candidate}
        for name in updates:
            if name in candidate:
                self.provenance[name] = Prov(source="user", turn=self.turn, verbatim=verbatim)

    def profile(self) -> HouseholdProfile:
        missing = self.missing()
        if missing:
            raise ValueError("missing answers: " + ", ".join(missing))
        def people(group):
            return [Person(**{name: self.answers[f"{group}.{i}.{name}"]
                              for name in PERSON_FIELDS})
                    for i in range(self.answers["n_" + group])]
        return HouseholdProfile(
            adults=people("adults"), children=people("children"),
            state=self.answers["state"], is_married=self.answers["is_married"],
            rent=self.answers["rent"], provenance=self.provenance.copy(),
        )
