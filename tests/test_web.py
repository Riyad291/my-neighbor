"""HTTP boundaries and a complete demo conversation, without paid API calls."""
from fastapi.testclient import TestClient
import pytest

from src.agent import BenefitsAgent
from src.catalog import search_programs
from src.demo import GuidedDemoModel, SCENARIOS
from src.web import create_app, COOKIE


@pytest.fixture
def app():
    return create_app(agent_factory=lambda: BenefitsAgent(GuidedDemoModel(), screen=lambda profile: {
        "likely_eligible": ["snap"], "could_not_confirm": [], "undetermined": [],
        "year": 2025, "engine_version": "TEST DOUBLE", "limitations": ["Test only"]}), mode="demo")


def test_demo_conversation_then_historical_screening(app):
    with TestClient(app) as client:
        initial = client.get("/api/session")
        assert initial.status_code == 200
        assert "HttpOnly" in initial.headers["set-cookie"]
        reply = client.post("/api/chat", json={"message": SCENARIOS[0]["text"]})
        assert reply.status_code == 200
        data = reply.json()
        assert data["answers"]["adults.0.employment_income"] == 24000
        assert data["missing"] == []
        assert "snap" in [p["id"] for p in data["programs"]]
        assert all(p["status"] == "Worth exploring" for p in data["programs"])
        # Every answer is known, so the interviewer runs the calculator without being asked.
        assert data["screening"]["year"] == 2025 and data["screen_calls"] == 1
        assert "may qualify" in data["messages"][-1]["text"]
        screened = client.post("/api/chat", json={"message": "Run the historical screening."}).json()
        assert screened["screening"]["year"] == 2025
        assert screened["screen_calls"] == 1          # same facts: cached, not recalculated


def test_clients_are_isolated_and_reset_clears_facts(app):
    with TestClient(app) as alice, TestClient(app) as bob:
        alice.post("/api/chat", json={"message": SCENARIOS[1]["text"]})
        assert bob.get("/api/session").json()["answers"] == {"state": "NY"}
        reset = alice.post("/api/reset").json()
        assert reset["answers"] == {"state": "NY"} and reset["messages"] == []
        assert reset["programs"] == []


@pytest.mark.parametrize("text", ["", "   ", "x"*4001])
def test_invalid_messages_are_rejected(app, text):
    with TestClient(app) as client:
        assert client.post("/api/chat", json={"message": text}).status_code == 422


def test_cross_origin_mutations_are_rejected(app):
    with TestClient(app) as client:
        assert client.post("/api/chat", json={"message":"food"},
                           headers={"Origin":"https://another.example"}).status_code == 403


def test_busy_session_cannot_reset_or_accept_another_turn(app):
    with TestClient(app) as client:
        client.get("/api/session")
        session = app.state.sessions[client.cookies.get(COOKIE)]
        session.lock.acquire()
        try:
            assert client.post("/api/reset").status_code == 409
            assert client.post("/api/chat", json={"message":"food"}).status_code == 409
        finally:
            session.lock.release()


def test_failed_model_restores_conversation():
    class Broken:
        def respond(self, messages, tools):
            raise RuntimeError("secret-sensitive-error")
    app = create_app(agent_factory=lambda: BenefitsAgent(Broken()), mode="demo")
    with TestClient(app) as client:
        failed=client.post("/api/chat", json={"message":"hello"})
        assert failed.status_code == 502
        assert "secret-sensitive-error" not in failed.text
        session=client.get("/api/session").json()
        assert session["messages"] == [] and session["turns"] == 0


def test_correction_does_not_display_stale_screening(app):
    with TestClient(app) as client:
        client.post("/api/chat", json={"message":SCENARIOS[0]["text"]})
        client.post("/api/chat", json={"message":"Run the historical screening."})
        updated=client.post("/api/chat", json={"message":SCENARIOS[1]["text"]}).json()
        # New facts: the old result is never shown; the interviewer recalculates.
        assert updated["screen_calls"] == 2 and updated["answers"]["n_children"] == 0


def test_search_is_topic_discovery_without_claimed_eligibility():
    matches=search_programs("rent eviction heat")
    assert "one_shot_deal" in [p["id"] for p in matches]
    assert "heap" in [p["id"] for p in matches]
    official = ("https://access.nyc.gov/", "https://www.nyc.gov/", "https://nyc988.cityofnewyork.us/",
                "https://www.schools.nyc.gov/", "https://www.bklynlibrary.org/", "https://www.culturepass.nyc/",
                "https://cityparksfoundation.org/",
                # nonprofits' and federal/state agencies' own sites
                "https://housingcourtanswers.org/", "https://legalaidnyc.org/", "https://www.coalitionforthehomeless.org/",
                "https://www.cityharvest.org/", "https://www.foodbanknyc.org/", "https://www.metcouncil.org/",
                "https://www.citymeals.org/", "https://www.glwd.org/", "https://www.safehorizon.org/",
                "https://www.liveon-ny.org/", "https://www.medicare.gov/", "https://www.justicecenter.ny.gov/")
    assert all(p["source_url"].startswith(official) for p in matches)
    assert search_programs("quantum mechanics") == []


def test_no_catalog_match_is_reported_honestly(app):
    with TestClient(app) as client:
        result=client.post("/api/chat", json={"message":"quantum mechanics"}).json()
        assert result["programs"] == []
        assert "couldn't match" in result["messages"][-1]["text"]


def test_frontend_and_config_do_not_expose_credentials(app):
    with TestClient(app) as client:
        config=client.get("/api/config").json()
        assert config["mode"] == "demo" and "key" not in config
        html=client.get("/")
        assert html.status_code == 200
        assert "Life happens" in html.text
        assert "frame-ancestors 'none'" in html.headers["content-security-policy"]
        assert client.get("/assets/app.js").status_code == 200


def test_voice_only_interface_is_served(app):
    with TestClient(app) as client:
        response=client.get("/")
        html=response.text
        assert "Let’s find your support" in html
        assert 'id="orb"' in html
        assert "<textarea" not in html          # voice only: no typed chat box
        script=client.get("/assets/app.js")
        assert script.status_code == 200 and "SpeechRecognition" in script.text
        # Speech is handled in the browser; the page still connects only to its own server.
        assert "connect-src 'self'" in response.headers["content-security-policy"]
