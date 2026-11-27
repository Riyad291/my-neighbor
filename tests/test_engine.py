"""Golden tests. Run these before and after any dependency change.

If these fail, every number downstream is wrong, so fail loudly here.
"""
import math, pytest
from src.schema import HouseholdProfile, Person
from src.engine import determine, to_situation, PROGRAMS


def single_parent_low_income():
    return HouseholdProfile(adults=[Person(age=35, employment_income=22000)],
                            children=[Person(age=4)])


def high_income_single():
    return HouseholdProfile(adults=[Person(age=40, employment_income=180000)])


def test_validation_catches_missing_age():
    p = HouseholdProfile(adults=[Person()])
    assert any("age" in e for e in p.errors())


def test_validation_catches_adult_in_children():
    p = HouseholdProfile(adults=[Person(age=40)], children=[Person(age=25)])
    assert any("move to adults" in e for e in p.errors())


def test_incomplete_profile_refuses_to_compute():
    with pytest.raises(ValueError):
        determine(HouseholdProfile(adults=[Person()]))


def test_low_income_parent_qualifies_for_snap():
    d = determine(single_parent_low_income())
    assert d.eligible["snap"], d.amounts
    assert d.amounts["snap"] > 0


def test_high_income_does_not_qualify_for_snap():
    d = determine(high_income_single())
    assert not d.eligible["snap"], d.amounts


def test_all_programs_resolve_or_are_flagged():
    d = determine(single_parent_low_income())
    assert set(d.amounts) | set(d.undetermined) == set(PROGRAMS)
    assert not any(math.isnan(v) for v in d.amounts.values())


def test_cache_key_ignores_provenance():
    from src.schema import Prov
    a = single_parent_low_income()
    b = single_parent_low_income()
    b.provenance["age"] = Prov(source="user", turn=2, verbatim="I'm 35")
    assert a.cache_key() == b.cache_key()


def test_married_builds_one_marital_unit():
    p = HouseholdProfile(adults=[Person(age=30, employment_income=30000),
                                 Person(age=31)], is_married=True)
    s = to_situation(p)
    shared = [u for u in s["marital_units"].values() if len(u["members"]) == 2]
    assert len(shared) == 1


def test_features_mark_unasked_as_nan():
    f = HouseholdProfile().features()
    assert math.isnan(f["n_adults"]) and math.isnan(f["total_income"])


def test_agent_routes_confirmed_profile_to_real_engine():
    from src.agent import BenefitsAgent
    from src.cli import DemoModel
    agent = BenefitsAgent(DemoModel())
    agent.state.update({
        "state": "NY", "n_adults": 1, "n_children": 0,
        "is_married": False, "rent": 0,
        "adults.0.age": 40, "adults.0.employment_income": 180000,
        "adults.0.self_employment_income": 0, "adults.0.social_security": 0,
        "adults.0.is_disabled": False, "adults.0.is_pregnant": False,
    })
    result = agent.execute("screen_benefits", {})
    assert result["year"] == 2025
    assert "snap" in result["could_not_confirm"]
    assert result["limitations"]

