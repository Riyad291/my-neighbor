"""Meaningful boundary and loop tests; no paid API calls."""
import json
import math
import pytest

from src.agent import BenefitsAgent
from src.cli import DemoModel
from src.interview import InterviewState
from src.stopping import StopDecision


def complete_answers():
    return {"state": "NY", "n_adults": 1, "n_children": 0,
            "is_married": False, "rent": 1000,
            "adults.0.age": 35, "adults.0.employment_income": 24000,
            "adults.0.self_employment_income": 0, "adults.0.social_security": 0,
            "adults.0.is_disabled": False, "adults.0.is_pregnant": False}


def test_known_zero_is_different_from_unanswered_income():
    state = InterviewState()
    state.update({"n_adults": 1, "adults.0.age": 35})
    assert "adults.0.employment_income" in state.missing()
    with pytest.raises(ValueError):
        state.profile()
    state.update({"adults.0.employment_income": 0})
    assert "adults.0.employment_income" not in state.missing()


@pytest.mark.parametrize("patch", [
    {"n_adults": True}, {"n_adults": 1, "adults.0.age": 2},
    {"rent": -1}, {"rent": math.nan}, {"rent": math.inf},
    {"is_married": "false"}, {"adults.9.age": 30},
    {"state": "CA"}, {"invented": 1},
])
def test_invalid_patch_is_atomic(patch):
    state = InterviewState()
    state.update({"state": "NY"})
    with pytest.raises(ValueError):
        state.update(patch)
    assert state.answers == {"state": "NY"}


def test_removed_member_answers_do_not_return_when_household_grows():
    state = InterviewState()
    state.update({"n_adults": 2, "adults.1.age": 30})
    state.update({"n_adults": 1})
    state.update({"n_adults": 2})
    assert "adults.1.age" in state.missing()
    assert "adults.1.age" not in state.provenance


def test_complete_profile_preserves_provenance():
    state = InterviewState(turn=3)
    state.update(complete_answers(), "fictional household")
    profile = state.profile()
    assert profile.adults[0].employment_income == 24000
    assert profile.provenance["rent"].turn == 3
    assert not profile.errors()


def test_partial_profile_never_reaches_engine_even_with_eager_policy():
    class Eager:
        def decide(self, state):
            return StopDecision(True, [], "pretend learned model")
    def forbidden(profile):
        pytest.fail("engine must not receive an incomplete profile")
    agent = BenefitsAgent(DemoModel(), screen=forbidden, policy=Eager())
    assert agent.execute("screen_benefits", {})["status"] == "needs_information"


def test_same_profile_screens_once_and_correction_recomputes():
    calls = []
    def screen(profile):
        calls.append(profile)
        return {"demo": True}
    agent = BenefitsAgent(DemoModel(), screen=screen)
    agent.execute("update_household", {"updates": complete_answers()})
    agent.execute("screen_benefits", {})
    agent.execute("screen_benefits", {})
    assert len(calls) == 1
    agent.execute("update_household", {"updates": {"adults.0.employment_income": 30000}})
    agent.execute("screen_benefits", {})
    assert len(calls) == 2


def test_demo_runs_tool_loop_and_pairs_results_with_calls():
    agent = BenefitsAgent(DemoModel())
    assert "$24,000" in agent.reply("fictional user")
    assert agent.state.answers["adults.0.employment_income"] == 24000
    for i, message in enumerate(agent.messages):
        if message["role"] == "assistant":
            ids = [b["id"] for b in message["content"] if b["type"] == "tool_use"]
            if ids:
                assert [b["tool_use_id"] for b in agent.messages[i+1]["content"]] == ids


def test_unknown_tool_returns_error_and_loop_can_recover():
    class BadTool:
        count = 0
        def respond(self, messages, tools):
            self.count += 1
            if self.count == 1:
                return {"content": [{"type": "tool_use", "id": "bad", "name": "exec",
                                     "input": {}}]}
            assert messages[-1]["content"][0]["is_error"]
            return {"content": [{"type": "text", "text": "Recovered"}]}
    assert BenefitsAgent(BadTool()).reply("hi") == "Recovered"


def test_tool_loop_is_bounded():
    class Repeater:
        def respond(self, messages, tools):
            return {"content": [{"type": "tool_use", "id": str(len(messages)),
                                 "name": "get_state", "input": {}}]}
    agent = BenefitsAgent(Repeater(), max_steps=2)
    assert "limit" in agent.reply("hi")
    assert len(agent.messages) == 5


def test_multiple_calls_in_one_response_all_get_results():
    class ParallelCalls:
        count = 0
        def respond(self, messages, tools):
            self.count += 1
            if self.count == 1:
                return {"content": [
                    {"type": "tool_use", "id": "a", "name": "get_state", "input": {}},
                    {"type": "tool_use", "id": "b", "name": "get_state", "input": {}},
                ]}
            assert [b["tool_use_id"] for b in messages[-1]["content"]] == ["a", "b"]
            return {"content": [{"type": "text", "text": "ok"}]}
    assert BenefitsAgent(ParallelCalls()).reply("hi") == "ok"


def test_failed_engine_can_be_retried():
    count = 0
    def screen(profile):
        nonlocal count
        count += 1
        if count == 1:
            raise RuntimeError("engine startup failure")
        return {"ok": True}
    agent = BenefitsAgent(DemoModel(), screen=screen)
    agent.state.update(complete_answers())
    with pytest.raises(RuntimeError):
        agent.execute("screen_benefits", {})
    assert agent.execute("screen_benefits", {}) == {"ok": True}


def test_successful_screening_flows_back_to_model():
    class FullInterview:
        count = 0
        def respond(self, messages, tools):
            self.count += 1
            if self.count == 1:
                return {"content": [{"type": "tool_use", "id": "save",
                    "name": "update_household", "input": {"updates": complete_answers()}}]}
            if self.count == 2:
                return {"content": [{"type": "tool_use", "id": "screen",
                    "name": "screen_benefits", "input": {}}]}
            result = json.loads(messages[-1]["content"][0]["content"])
            assert result == {"likely_eligible": ["demo_program"]}
            return {"content": [{"type": "text", "text": "Fictional test result received."}]}
    agent = BenefitsAgent(FullInterview(), screen=lambda profile: {
        "likely_eligible": ["demo_program"]})
    assert agent.reply("fictional complete household") == "Fictional test result received."


def test_truncated_tool_request_is_not_executed():
    class Truncated:
        def respond(self, messages, tools):
            return {"stop_reason": "max_tokens", "content": [{
                "type": "tool_use", "id": "cut", "name": "update_household",
                "input": {"updates": complete_answers()}}]}
    agent = BenefitsAgent(Truncated())
    with pytest.raises(RuntimeError, match="truncated"):
        agent.reply("hi")
    assert agent.state.answers == {"state": "NY"}            # only the New York default
