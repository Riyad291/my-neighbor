"""Food pantries and soup kitchens near a ZIP code, without touching the network."""
from datetime import datetime
import time

from fastapi.testclient import TestClient
import pytest

import src.agent as agent_module
from src import pantries
from src.agent import BenefitsAgent
from src.demo import GuidedDemoModel
from src.web import create_app

NYC = pantries.NYC
THURSDAY_MORNING = datetime(2026, 12, 3, 10, 30, tzinfo=NYC)
THURSDAY_NIGHT = datetime(2026, 12, 3, 22, 30, tzinfo=NYC)


def row(name, lat, lon, zip_code, days=None, kind="FP", notes="", boro="MN", soup=None):
    data = {"program": name, "type_fp": kind if kind.startswith("FP") else None,
            "type_sk": kind if kind.startswith("SK") else None, "org_phone": "(212) 555-0100",
            "distadd": f"1 Test St, New York, {zip_code}", "distboro": boro, "distzip": int(zip_code),
            "dist_location_info": "BASEMENT", "fp_notes": notes, "sk_notes": "", "status": "Open",
            "lat": lat, "lon": lon}
    prefix = "fp" if kind.startswith("FP") else "sk"
    for day, (start, end) in (days or {}).items():
        data[f"{prefix}_{day}"] = "open"
        data[f"{prefix}_{day}_open1"], data[f"{prefix}_{day}_close1"] = start, end
    return data


ROWS = [
    row("NEAR PANTRY (FP)", 40.8116, -73.9531, "10027", {"fri": ("09:00 AM", "11:00 AM")}),
    row("OPEN NOW PANTRY", 40.8150, -73.9500, "10027", {"thu": ("10:00 AM", "04:00 PM")}),
    row("LATER TODAY KITCHEN", 40.8100, -73.9560, "10027", {"thu": ("05:00 PM", "07:00 PM")}, kind="SK"),
    row("SOMETIMES PANTRY", 40.8120, -73.9520, "10027", {"thu": ("11:00 AM", "01:00 PM")}, notes="1ST & 3RD THURSDAY ONLY"),
    row("FAR PANTRY", 40.5800, -74.1500, "10314", {"thu": ("09:00 AM", "05:00 PM")}, boro="SI"),
    {"program": "NO LOCATION", "lat": None, "lon": None, "status": "Open"},
]


@pytest.fixture(autouse=True)
def fake_city_list(monkeypatch):
    sites = [s for s in map(pantries.parse_site, ROWS) if s]
    monkeypatch.setattr(pantries, "_cache", {"sites": sites, "at": time.time()})
    return sites


def test_zip_codes_are_read_from_speech():
    assert pantries.find_zip("my zip is 1 0 0 2 7") == "10027"
    assert pantries.find_zip("11226") == "11226"
    assert pantries.find_zip("90210") is None             # not New York City
    assert pantries.find_zip("I make 12000 a year") is None
    assert pantries.find_borough("I'm in the Bronx") == "Bronx"


def test_parsing_hours_and_names(fake_city_list):
    assert len(fake_city_list) == 5                         # the row without a location is dropped
    near = fake_city_list[0]
    assert near["name"] == "Near Pantry"
    assert near["services"][0]["week"] == {4: [(540, 660)]}
    assert pantries._schedule(near["services"][0]["week"]) == "Fri 9 AM–11 AM"


def test_open_now_comes_first_then_later_today():
    result = pantries.find_food("10027", now=THURSDAY_MORNING)
    names = [p["name"] for p in result["places"]]
    assert names[0] == "Open Now Pantry"
    assert result["places"][0]["today"] == "Open now until 4 PM"
    assert "Far Pantry" not in names                         # Staten Island is too far
    sometimes = next(p for p in result["places"] if p["name"] == "Sometimes Pantry")
    assert "check which weeks" in sometimes["today"]
    kitchen = next(p for p in result["places"] if p["name"] == "Later Today Kitchen")
    assert kitchen["today"] == "Opens today at 5 PM"
    assert result["open_now"] == 1
    assert result["places"][0]["directions_url"].startswith("https://www.google.com/maps/dir/")


def test_at_night_the_soonest_opening_is_shown():
    result = pantries.find_food("10027", now=THURSDAY_NIGHT)
    assert result["open_now"] == 0
    assert result["places"][0]["name"] == "Near Pantry"
    assert result["places"][0]["today"] == "Next open tomorrow at 9 AM"


def test_borough_search_and_bad_input():
    result = pantries.find_food(borough="Staten Island", now=THURSDAY_MORNING)
    assert result["places"][0]["name"] == "Far Pantry"
    with pytest.raises(ValueError):
        pantries.find_food("90210")
    with pytest.raises(ValueError):
        pantries.find_food()


def test_unreachable_list_uses_stale_copy_or_reports_it(monkeypatch, fake_city_list):
    def offline():
        raise OSError("no network")
    monkeypatch.setattr(pantries, "_cache", {"sites": fake_city_list, "at": 0.0})
    assert pantries.load_sites(fetch=offline) == fake_city_list
    monkeypatch.setattr(pantries, "_cache", {"sites": None, "at": 0.0})
    with pytest.raises(pantries.FoodSitesUnavailable):
        pantries.load_sites(fetch=offline)


def chat(lines, now=THURSDAY_MORNING, monkeypatch=None):
    real = pantries.find_food
    monkeypatch.setattr(agent_module, "find_food", lambda z=None, b=None: real(z, b, now=now))
    agent = BenefitsAgent(GuidedDemoModel())
    return agent, [agent.reply(line) for line in lines]


def test_demo_offers_food_nearby_then_lists_places(monkeypatch):
    agent, replies = chat(["I need groceries right now", "1 0 0 2 7"], monkeypatch=monkeypatch)
    assert "ZIP code or borough" in replies[0]
    assert "Open Now Pantry" in replies[1] and "open now until 4 PM" in replies[1]
    assert "call ahead" in replies[1]
    assert agent.snapshot()["food"]["places"]
    assert "zip" not in str(agent.state.snapshot()["answers"]).lower()   # never stored as a household fact


def test_demo_finds_food_from_first_sentence_and_handles_unsure(monkeypatch):
    agent, replies = chat(["I'm hungry and I live in the Bronx"], monkeypatch=monkeypatch)
    assert agent.snapshot()["food"]["near"] == "Bronx"
    assert agent.snapshot()["programs"]                        # SNAP and friends too
    agent, replies = chat(["I need food", "yes", "I'm not sure", "Manhattan"], monkeypatch=monkeypatch)
    assert "Which borough" in replies[2]
    assert agent.snapshot()["food"]["near"] == "Manhattan"


def test_demo_at_night_points_to_311(monkeypatch):
    _, replies = chat(["I need food now in 10027"], now=THURSDAY_NIGHT, monkeypatch=monkeypatch)
    assert "Nothing near you is open right now" in replies[0] and "311" in replies[0]


def test_declining_food_moves_on_to_the_interview_offer(monkeypatch):
    agent, replies = chat(["I need food", "no", "yes"], monkeypatch=monkeypatch)
    assert "quick questions" in replies[1]
    assert "one question at a time" in replies[2]
    assert agent.snapshot()["food"] is None


def test_unreachable_list_is_reported_honestly(monkeypatch):
    monkeypatch.setattr(pantries, "_cache", {"sites": None, "at": 0.0})
    monkeypatch.setattr(agent_module, "find_food", lambda z=None, b=None: pantries.find_food(
        z, b, sites=pantries.load_sites(fetch=lambda: (_ for _ in ()).throw(OSError()))))
    agent = BenefitsAgent(GuidedDemoModel())
    reply = agent.reply("I need food in 10027")
    assert "311" in reply and "couldn't reach" in reply


def test_food_cards_reach_the_browser(monkeypatch):
    real = pantries.find_food
    monkeypatch.setattr(agent_module, "find_food", lambda z=None, b=None: real(z, b, now=THURSDAY_MORNING))
    client = TestClient(create_app(agent_factory=lambda: BenefitsAgent(GuidedDemoModel()), mode="demo"))
    data = client.post("/api/chat", json={"message": "I need food near 10027"}).json()
    assert data["food"]["places"][0]["name"] == "Open Now Pantry"
    page = client.get("/").text
    assert 'id="food"' in page and "finder.nyc.gov/foodhelp" in page
