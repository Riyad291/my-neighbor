"""Libraries, free computers and public restrooms near a ZIP code, without touching the network."""
from datetime import datetime
import time

import pytest

from src import places
from src.catalog import search_programs
from src.demo import place_kind

THURSDAY = datetime(2026, 12, 3, 10, 30, tzinfo=places.NYC)


def center(name, lat, lon, agency, thu="10:00 AM - 6:00 PM", year="2026", **extra):
    return {"location_name": name, "latitude": str(lat), "longitude": str(lon), "oversight_agency": agency,
            "full_location_address": f"1 Test St, New York, NY 10027", "borough_name": "Manhattan",
            "thu_open": thu, "calendar_year": year, "wifi": "Y", "full_location_phone_number": "212-555-0100",
            **extra}


COMPUTERS = [
    center("Near Library", 40.8116, -73.9531, "New York Public Library"),
    center("Senior Center", 40.8110, -73.9535, "Department for the Aging", target_population="Older Adults"),
    center("Community Center", 40.8150, -73.9500, "Department of Youth and Community Development"),
    center("Far Library", 40.5800, -74.1500, "New York Public Library"),
    center("Old Library", 40.8116, -73.9531, "New York Public Library", year="2024"),
    center("Digital Van", 40.8116, -73.9531, "NYCHA", full_location_address="Mobile - rotates sites"),
]
RESTROOMS = [
    {"facility_name": "Near Park", "latitude": "40.8100", "longitude": "-73.9560", "operator": "NYC Parks",
     "location_type": "Park", "hours_of_operation": "8am-4pm", "accessibility": "Fully Accessible",
     "changing_stations": '"Yes"'},
    {"facility_name": "No Location", "latitude": None, "longitude": None},
]


@pytest.fixture(autouse=True)
def fake_city_lists(monkeypatch):
    monkeypatch.setattr(places, "_cache", {"places": None, "at": 0.0})
    loaded = places.load_places(fetch=lambda: (COMPUTERS, RESTROOMS))
    monkeypatch.setattr(places, "_cache", {"places": loaded, "at": time.time()})
    return loaded


def test_parsing_skips_vans_old_years_and_rows_without_a_location(fake_city_lists):
    names = [p["name"] for p in fake_city_lists["computers"]]
    assert names == ["Near Library", "Senior Center", "Community Center", "Far Library"]
    assert [r["name"] for r in fake_city_lists["restroom"]] == ["Near Park"]
    assert fake_city_lists["restroom"][0]["details"] == ["Fully Accessible", "Changing station: Yes"]


def test_libraries_nearest_first_with_todays_hours():
    found = places.find_places("library", zip_code="10027", now=THURSDAY)
    assert [p["name"] for p in found["places"]] == ["Near Library", "Far Library"]
    assert found["places"][0]["today"] == "Today: 10:00 AM - 6:00 PM"
    assert found["near"] == "ZIP code 10027"


def test_places_only_for_older_adults_come_after_open_ones_nearby():
    found = places.find_places("computers", zip_code="10027", now=THURSDAY)
    names = [p["name"] for p in found["places"]]
    assert names.index("Community Center") < names.index("Senior Center")
    senior = next(p for p in found["places"] if p["name"] == "Senior Center")
    assert senior["details"][0] == "Serves older adults"


def test_restrooms_and_bad_places():
    found = places.find_places("restroom", borough="Manhattan", now=THURSDAY)
    assert found["places"][0]["name"] == "Near Park"
    assert "40.81" in found["places"][0]["directions_url"]
    with pytest.raises(ValueError):
        places.find_places("restroom", zip_code="90210")
    with pytest.raises(ValueError):
        places.find_places("gym", zip_code="10027")


def test_unreachable_open_data_is_reported(monkeypatch):
    monkeypatch.setattr(places, "_cache", {"places": None, "at": 0.0})
    def down():
        raise OSError("offline")
    with pytest.raises(places.PlacesUnavailable):
        places.load_places(fetch=down)


def test_what_people_ask_for():
    assert place_kind("I really need a bathroom") == "restroom"
    assert place_kind("is there a library near me") == "library"
    assert place_kind("where can I get free wifi") == "computers"
    assert place_kind("I need help paying rent") is None


def test_each_borough_gets_its_own_library():
    assert search_programs("I live in Queens and want books")[0]["id"] == "queens_library_card"
    assert search_programs("library card in the Bronx")[0]["id"] == "nypl_card"
    assert "brooklyn_library" not in [p["id"] for p in search_programs("I need an ID card")]


def test_guided_conversation_lists_libraries_near_a_zip_code():
    from tests.test_guided_interview import agent
    bot = agent()
    assert "ZIP code or borough" in bot.reply("is there a library near me")
    reply = bot.reply("10027")
    assert "Near Library" in reply
    nearby = bot.snapshot()["nearby"]
    assert nearby["kind"] == "library" and nearby["places"][0]["name"] == "Near Library"


def test_guided_conversation_asks_where_for_a_restroom_first():
    from tests.test_guided_interview import agent
    bot = agent()
    assert "ZIP code" in bot.reply("I need a bathroom")
    assert "Near Park" in bot.reply("Manhattan")
