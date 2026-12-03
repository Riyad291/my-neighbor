"""The interview, as groups of related fields: one group is one topic to ask about.

Both the bot and the machine learning model plan in groups, because a person
answers "does anyone get Social Security?" once, not once per household member.
Location and household size come first: every other group depends on the counts.
"""
from .interview import HOUSEHOLD_FIELDS, PERSON_FIELDS

INCOME_FIELDS = ("employment_income", "self_employment_income", "social_security")

# Order used by the fixed questionnaire (the baseline the learned order must beat).
FIXED_ORDER = ["location", "household", "adult_ages", "child_ages", "married", "wages",
               "self_employment", "social_security", "child_income", "disability",
               "pregnancy", "rent"]
STRUCTURAL = ("location", "household")   # always asked first, never reordered

TOPICS = {   # plain-language hint for the live model; the demo has its own wording
    "location": "whether they live in New York",
    "household": "how many adults (19+) and children (under 19) live in the home",
    "adult_ages": "each adult's age",
    "child_ages": "each child's age",
    "married": "whether two adults in the home are married to each other",
    "wages": "each adult's yearly earnings from a job, before taxes",
    "self_employment": "self-employment or gig income for each adult",
    "social_security": "Social Security received by each adult",
    "child_income": "any income the children have (job, self-employment, Social Security)",
    "disability": "whether anyone in the home has a disability",
    "pregnancy": "whether anyone in the home is pregnant",
    "rent": "monthly rent (zero if none)",
}


def _people(group, answers):
    return range(answers.get("n_" + group, 0)) if isinstance(answers.get("n_" + group), int) else range(0)


def group_fields(name: str, answers: dict) -> list[str]:
    """Every field that belongs to a group, given the counts known so far."""
    adults = [f"adults.{i}" for i in _people("adults", answers)]
    children = [f"children.{i}" for i in _people("children", answers)]
    per = lambda people, leaf: [f"{p}.{leaf}" for p in people]
    return {
        "location": ["state"],
        "household": ["n_adults", "n_children"],
        "adult_ages": per(adults, "age"),
        "child_ages": per(children, "age"),
        "married": ["is_married"],
        "wages": per(adults, "employment_income"),
        "self_employment": per(adults, "self_employment_income"),
        "social_security": per(adults, "social_security"),
        "child_income": [f for leaf in INCOME_FIELDS for f in per(children, leaf)],
        "disability": per(adults + children, "is_disabled"),
        "pregnancy": per(adults + children, "is_pregnant"),
        "rent": ["rent"],
    }[name]


def group_of(field: str) -> str:
    for name in FIXED_ORDER:
        if field in group_fields(name, {"n_adults": 10, "n_children": 20}):
            return name
    raise KeyError(field)


def missing_in(name: str, answers: dict) -> list[str]:
    return [f for f in group_fields(name, answers) if f not in answers]


def open_groups(answers: dict) -> list[str]:
    """Groups with unanswered fields that can be asked now, in fixed order."""
    counts_known = "n_adults" in answers and "n_children" in answers
    return [g for g in FIXED_ORDER
            if (g in STRUCTURAL or counts_known) and missing_in(g, answers)]


# Sanity check at import: every interview field belongs to exactly one group.
_all = {"n_adults": 2, "n_children": 2}
_grouped = [f for g in FIXED_ORDER for f in group_fields(g, _all)]
_expected = list(HOUSEHOLD_FIELDS) + [f"{grp}.{i}.{leaf}" for grp in ("adults", "children")
                                       for i in range(2) for leaf in PERSON_FIELDS]
assert sorted(_grouped) == sorted(_expected), "question groups and interview fields disagree"
