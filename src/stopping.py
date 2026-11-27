"""Baseline policy. Replace this interface only after evaluating a trained model."""
from dataclasses import dataclass
from typing import Protocol
from .interview import InterviewState


@dataclass(frozen=True)
class StopDecision:
    ready: bool
    missing: list[str]
    reason: str


class StoppingPolicy(Protocol):
    def decide(self, state: InterviewState) -> StopDecision: ...


class CompleteQuestionnaire:
    def decide(self, state: InterviewState) -> StopDecision:
        missing = state.missing()
        return StopDecision(not missing, missing,
                            "Ask all required fields; no learned early stopping yet.")
