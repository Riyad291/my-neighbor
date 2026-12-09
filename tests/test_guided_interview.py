"""The no-key interviewer keeps asking until it has every answer, and the
learned model behaves sensibly. No PolicyEngine and no API calls."""
import math
import random

import pytest

from src.agent import BenefitsAgent
from src.catalog import search_programs
from src.demo import GuidedDemoModel, parse_count, parse_money, parse_yes_no, words_to_digits
from src.interview import InterviewState
from src.ml.features import FEATURES, featurize, reveal
from src.ml.label import PROGRAMS
from src.ml.model import EligibilityModel
from src.ml.simulate import sample_answers
from src.questions import FIXED_ORDER, open_groups
from src.stopping import CompleteQuestionnaire, LearnedQuestionnaire


def fake_screen(profile):
    return {"likely_eligible": ["snap"], "could_not_confirm": [], "undetermined": [],
            "year": 2025, "engine_version": "TEST DOUBLE", "limitations": []}


def agent(policy=None):
    return BenefitsAgent(GuidedDemoModel(), screen=fake_screen, policy=policy)


def talk(bot, *lines):
    return [bot.reply(line) for line in lines][-1]


# ---------- understanding spoken answers
@pytest.mark.parametrize("text, expected", [
    ("$2,000 a month", (2000, 12, False)), ("24k a year", (24000, 1, False)),
    ("two thousand five hundred a month", (2500, 12, False)), ("about 1500", (1500, None, False)),
    ("15 an hour", (15, None, True)), ("nothing", (0, None, False)), ("I don't work", (0, None, False)),
    ("800 every two weeks", (800, 26, False)), ("hmm", None)])
def test_money(text, expected):
    assert parse_money(text) == expected


@pytest.mark.parametrize("text, expected", [("two", 2), ("3 kids", 3), ("no one", 0), ("none", 0),
                                            ("just me", 1), ("no, just one", 1), ("me and my wife", None)])
def test_counts(text, expected):
    assert parse_count(text, adults=True) == expected


def test_yes_no_and_words():
    assert parse_yes_no("yeah she does") is True and parse_yes_no("I don't think so") is False
    assert parse_yes_no("maybe") is None
    assert words_to_digits("forty-two and twenty") == "42 and 20"


# ---------- the interview keeps going until nothing is missing
def test_asks_until_complete_then_screens_once():
    bot = agent()
    first = bot.reply("help with rent")
    assert "Cash Assistance" in [p["name"] for p in bot.snapshot()["programs"]]
    assert "who it's for" in first and first.endswith("?")
    assert bot.state.answers == {"state": "NY"}       # nothing personal asked yet
    assert "adults" in bot.reply("yes")               # opted in: the interview starts (no "do you live in New York?")
    reply = talk(bot, "1", "0", "34", "no", "$1,500 a month", "no", "no", "no", "no")
    assert "rent" in reply and bot.screen_calls == 0           # rent still missing: keeps asking
    reply = bot.reply("1200")
    assert bot.state.missing() == [] and bot.screen_calls == 1
    assert "SNAP" in reply and "not eligible" not in reply
    assert bot.state.answers["adults.0.employment_income"] == 18000


def test_vague_amount_gets_a_follow_up_question():
    bot = agent()
    talk(bot, "help with rent", "yes", "1", "0", "40", "no")
    assert "per month, or per year" in bot.reply("about 2000")
    assert "adults.0.employment_income" not in bot.state.answers
    bot.reply("per year")
    assert bot.state.answers["adults.0.employment_income"] == 2000


def test_hourly_pay_asks_for_hours():
    bot = agent()
    talk(bot, "help with rent", "yes", "1", "0", "40", "no")
    assert "hours a week" in bot.reply("15 an hour")
    bot.reply("20")
    assert bot.state.answers["adults.0.employment_income"] == 15 * 20 * 52


def test_unclear_answer_is_asked_again_and_nothing_is_guessed():
    bot = agent()
    talk(bot, "help with rent", "yes")
    reply = bot.reply("hmm let me think")
    assert "didn't catch" in reply and "adults" in reply
    assert "n_adults" not in bot.state.answers


def test_a_yes_leads_to_person_by_person_questions():
    bot = agent(CompleteQuestionnaire())
    # fixed order: adults, children, two ages, married, two wages, self-employment
    reply = talk(bot, "help with rent", "yes", "2", "0", "40", "70", "yes", "none", "0", "no")
    assert "Social Security" in reply
    reply = bot.reply("yes")                       # "Does anyone get Social Security?" -> yes
    assert "How much do you get from Social Security" in reply
    reply = bot.reply("0")
    assert "the second adult get from Social Security" in reply
    bot.reply("$1,200 a month")
    assert bot.state.answers["adults.1.social_security"] == 14400


def test_married_with_one_adult_rechecks_household_size():
    bot = agent()
    talk(bot, "help with rent", "yes", "1", "0", "40")
    assert "How many adults" in bot.reply("yes")
    bot.reply("2")
    assert bot.state.answers["n_adults"] == 2 and "is_married" not in bot.state.answers


def test_declined_question_is_skipped_and_never_filled():
    bot = agent()
    talk(bot, "help with rent", "yes", "1", "0", "40", "no")
    reply = bot.reply("I'd rather not say")
    assert "skip" in reply and "adults.0.employment_income" not in bot.state.answers
    reply = talk(bot, "no", "no", "no", "no", "1000")
    assert bot.screen_calls == 0 and "can't run the calculator" in reply


# ---------- the model
def test_features_keep_unknown_apart_from_zero():
    full = sample_answers(random.Random(3), n_adults=1, n_children=0)
    nothing = dict(zip(FEATURES, featurize({})))
    assert all(math.isnan(v) for v in nothing.values())
    partial = dict(zip(FEATURES, featurize(reveal(full, ["household"]))))
    assert partial["n_adults"] == 1 and math.isnan(partial["wages"])
    zero = dict(full, **{"adults.0.employment_income": 0.0})
    assert dict(zip(FEATURES, featurize(zero)))["wages"] == 0.0


def test_simulated_households_are_valid_interviews():
    rng = random.Random(0)
    for _ in range(200):
        state = InterviewState()
        state.update(sample_answers(rng))
        assert state.missing() == [] and state.profile().complete()


@pytest.fixture(scope="module")
def toy_model():
    """Learns a made-up rule (low wages -> eligible) from 300 households."""
    rng = random.Random(1)
    houses = [sample_answers(rng) for _ in range(300)]
    labels = [{p: int(sum(v for k, v in h.items() if k.endswith("employment_income")) < 30000)
               if p == "snap" else 0 for p in PROGRAMS} for h in houses]
    return EligibilityModel.fit(houses, labels, snapshots=4)


def test_model_learns_and_asks_about_what_matters_first(toy_model):
    poor = {"state": "NY", "n_adults": 1, "n_children": 0, "adults.0.employment_income": 5000.0}
    rich = dict(poor, **{"adults.0.employment_income": 150000.0})
    assert toy_model.estimate(poor)["snap"] > 0.8 > 0.2 > toy_model.estimate(rich)["snap"]
    ranking = toy_model.rank_groups({"state": "NY", "n_adults": 1, "n_children": 0})
    assert ranking[0][0] == "wages"                    # the only thing that decides the made-up rule
    assert {g for g, _ in ranking} == set(open_groups({"state": "NY", "n_adults": 1, "n_children": 0}))


def test_learned_policy_orders_questions_but_cannot_skip_screening_inputs(toy_model):
    bot = agent(LearnedQuestionnaire(toy_model))
    talk(bot, "help with rent", "yes", "1")
    assert "earn" in bot.reply("0")                    # wages asked straight after household size
    decision = bot.policy.decide(bot.state)
    assert decision.estimate and decision.next_topic in FIXED_ORDER
    assert bot.execute("screen_benefits", {})["status"] == "needs_information"


def test_saying_no_to_questions_keeps_everything_private():
    bot = agent()
    bot.reply("I need help paying my bills")
    reply = bot.reply("no thanks")
    assert "No problem" in reply and bot.state.answers == {"state": "NY"}
    assert "Culture Pass" in bot.reply("free museum")       # a new request is a new search
    assert bot.state.answers == {"state": "NY"}


def test_every_card_lists_who_it_is_for():
    from src.catalog import PROGRAMS
    for program in PROGRAMS:
        assert program["who"] and program["cost"] and program["how"]
        assert program["source_url"].startswith("https://")


# ---------- new requests refresh the screen
def test_a_new_request_replaces_the_cards():
    bot = agent()
    bot.reply("help paying rent")
    assert "rent_freeze" in [p["id"] for p in bot.snapshot()["programs"]]
    bot.reply("free museum")
    assert [p["id"] for p in bot.snapshot()["programs"]] == ["culture_pass"]


def test_changing_the_subject_mid_interview_switches_topic_and_keeps_answers():
    bot = agent()
    talk(bot, "help paying rent", "yes")                 # interview started
    reply = bot.reply("my grandfather needs a wheelchair, he has trouble walking")
    ids = [p["id"] for p in bot.snapshot()["programs"]]
    assert ids[0] in ("medicare_equipment", "access_a_ride") and "rent_freeze" not in ids
    assert reply.endswith("Would you like that?")
    assert bot.state.answers == {"state": "NY"}


def test_specific_words_outrank_broad_ones():
    ids = [p["id"] for p in search_programs(
        "my grandfather needs a wheelchair he recently was has been disabled and is having struggles "
        "walking without some sort of mobility")]
    assert set(ids[:3]) == {"medicare_equipment", "access_a_ride", "traid"}
    assert "rent_freeze" not in ids and "mta_reduced_fare" not in ids


def test_low_memory_server_never_offers_eligibility_questions(monkeypatch):
    from fastapi.testclient import TestClient
    import src.web as web
    monkeypatch.setenv("NEIGHBOR_LOW_MEMORY", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    client = TestClient(web.create_app())
    reply = client.post("/api/chat", json={"message": "I lost my job and need help with rent"}).json()
    text = reply["messages"][-1]["text"]
    assert reply["programs"] and "quick questions" not in text
    text = client.post("/api/chat", json={"message": "yes"}).json()["messages"][-1]["text"]
    assert "aren't available in this online version" in text
