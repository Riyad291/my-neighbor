"""The catalog data and the need-matching model, without network access."""
import json
from pathlib import Path

import pytest

from src.catalog import BY_ID, PROGRAMS, search_programs, with_age_words
from src.ml.needs import NeedModel, catalog_examples, score_rankings, split, stories, story_examples
from src.demo import spoken_list

ROOT = Path(__file__).resolve().parent.parent


def test_every_program_is_complete_and_labelled():
    ids = [p["id"] for p in PROGRAMS]
    assert len(ids) == len(set(ids)), "duplicate program ids"
    for p in PROGRAMS:
        assert p["name"] and p["description"] and p["who"] and p["cost"] and p["how"], p["id"]
        assert p["source_url"].startswith("https://"), p["id"]
        assert p["speed"] in ("today", "apply"), p["id"]
    assert sum(p["speed"] == "today" for p in PROGRAMS) >= 15
    assert sum(p.get("provider") == "Nonprofit" for p in PROGRAMS) >= 10


def test_imported_city_programs_link_to_access_nyc_and_skip_duplicates():
    data = json.loads((ROOT / "data" / "city_programs.json").read_text())
    assert data["programs"], "run python -m scripts.import_city_programs"
    urls = [p["source_url"] for p in PROGRAMS]
    assert len(urls) == len(set(urls)), "a program appears twice"
    assert all(p["source_url"].startswith("https://access.nyc.gov/programs/") for p in data["programs"])


def test_stories_and_phrases_name_real_programs():
    every = stories()
    assert len(every) >= 80
    for story in every:
        assert story["helpful"] and set(story["helpful"]) <= set(BY_ID), story["id"]
        assert story["source"] in json.loads((ROOT / "data" / "needs" / "sources.json").read_text())["sources"]
    phrases = json.loads((ROOT / "data" / "needs" / "phrases.json").read_text())["phrases"]
    assert set(phrases) <= set(BY_ID)
    dev, test = split(every)
    assert not {s["id"] for s in dev} & {s["id"] for s in test}


def test_ages_add_meaning():
    assert with_age_words("the subway is too expensive and I'm 68").endswith("senior")
    assert with_age_words("my son is 16").endswith("teen")
    assert with_age_words("I have 3 kids") == "I have 3 kids"


def test_scoring_counts_hits_recall_and_same_day_help():
    items = [{"id": "s1", "helpful": ["snap", "community_food_connection"], "urgent": True},
             {"id": "s2", "helpful": ["culture_pass"], "urgent": False}]
    metrics = score_rankings([["community_food_connection", "wic"], ["wic", "snap", "heap", "culture_pass"]],
                             items, BY_ID)
    assert metrics["hit_at_3"] == 0.5
    assert metrics["mrr"] == pytest.approx((1 + 0.25) / 2)
    assert metrics["urgent_same_day_at_3"] == 1.0


@pytest.fixture(scope="module")
def small_model():
    texts, labels = catalog_examples(PROGRAMS, per_program=4)
    more, more_labels = story_examples(stories()[:20], copies=1)
    return NeedModel.fit(texts + more, labels + more_labels, weight=0.4)


def test_model_finds_the_right_kind_of_help(small_model):
    ids = [p["id"] for p in search_programs("my grandfather needs a wheelchair and can't walk", model=small_model)]
    assert {"medicare_equipment", "access_a_ride", "traid"} & set(ids[:3])
    assert search_programs("hmm let me think", model=small_model) == []


def test_urgent_needs_put_same_day_help_first(small_model):
    top = search_programs("I need food right now, we have nothing to eat tonight", model=small_model)[:3]
    assert any(p["speed"] == "today" for p in top)


def test_replies_say_same_day_help_first():
    programs = [BY_ID["snap"], BY_ID["food_bank_nyc"], BY_ID["wic"], BY_ID["city_harvest"]]
    text = spoken_list(programs)
    assert text.startswith("Help you can get today: Food Bank For New York City and City Harvest")
    assert "Programs you apply for, which take longer: SNAP and WIC" in text
