"""Which question to ask next, and whether the interview is finished.

Two policies share one interface:
- CompleteQuestionnaire: the baseline. Topics in a fixed order.
- LearnedQuestionnaire: the trained model (src/ml) picks the topic whose
  answer could change the predicted outcome most, and reports its running
  estimate and whether it is already confident.

Neither can end the interview early: screen_benefits still requires every
answer (the engine's input contract). The learned policy changes the ORDER and
offers a provisional estimate; reports/model_report.md measures how much
earlier it could stop, which is the evidence needed before allowing that.
"""
from dataclasses import dataclass, field
from functools import lru_cache
import logging
from pathlib import Path
from typing import Optional, Protocol

from .interview import InterviewState
from .questions import TOPICS, missing_in, open_groups

log = logging.getLogger(__name__)
MODEL_PATH = Path(__file__).resolve().parent.parent / "data" / "ml" / "model.joblib"


@dataclass(frozen=True)
class StopDecision:
    ready: bool
    missing: list[str]
    reason: str
    next_topic: Optional[str] = None          # e.g. "wages"
    ask_about: Optional[str] = None           # plain-language hint for the next question
    next_fields: list = field(default_factory=list)
    estimate: Optional[dict] = None           # program -> model probability (learned only)
    confident: bool = False


class StoppingPolicy(Protocol):
    def decide(self, state: InterviewState) -> StopDecision: ...


def _decision(state, topic, reason, **extra):
    missing = state.missing()
    if topic is None:
        return StopDecision(not missing, missing, reason, **extra)
    return StopDecision(False, missing, reason, next_topic=topic, ask_about=TOPICS[topic],
                        next_fields=missing_in(topic, state.answers), **extra)


class CompleteQuestionnaire:
    def decide(self, state: InterviewState) -> StopDecision:
        topics = open_groups(state.answers)
        return _decision(state, topics[0] if topics else None,
                         "Fixed question order; every answer is required before screening.")


class LearnedQuestionnaire:
    """Model-guided order. Use load_policy() rather than building this directly."""

    def __init__(self, model):
        self.model = model

    def decide(self, state: InterviewState) -> StopDecision:
        estimate = self.model.estimate(state.answers)
        confident = self.model.is_confident(list(estimate.values()))
        ranking = self.model.rank_groups(state.answers)
        topic = ranking[0][0] if ranking else None
        reason = ("Model-chosen order: this topic could change the estimate most. "
                  "Every answer is still required before screening.")
        return _decision(state, topic, reason, estimate=estimate, confident=confident)


@lru_cache(maxsize=1)
def load_policy() -> StoppingPolicy:
    """The trained model if one exists (python -m scripts.train_model), else the baseline.
    Loaded once per process; the policy holds no per-conversation state."""
    if MODEL_PATH.exists():
        try:
            from .ml.model import EligibilityModel
            policy = LearnedQuestionnaire(EligibilityModel.load(MODEL_PATH))
            log.info("Using the learned question order from %s", MODEL_PATH)
            return policy
        except Exception:                       # e.g. a model saved by another scikit-learn version
            log.exception("Could not load %s; using the fixed questionnaire", MODEL_PATH)
    return CompleteQuestionnaire()
