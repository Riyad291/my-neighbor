"""Label households with PolicyEngine, in parallel.

Each worker process imports PolicyEngine once (tens of seconds), then labels
households at roughly one per second. Keep one Labeler open for a whole run so
that start-up cost is paid once. Labels are 1 (likely eligible), 0 (not
confirmed) or None (the engine could not determine that program).

Scripts using this must start under `if __name__ == "__main__":`, because
worker processes re-import the calling module.
"""
from multiprocessing import get_context
import os

PROGRAMS = ["snap", "medicaid", "eitc", "ctc", "wic", "tanf", "free_school_meals", "aca_ptc"]


def label_one(answers: dict) -> dict:
    from ..engine import determine          # imported inside the worker
    from ..interview import InterviewState
    state = InterviewState()
    state.update(answers)
    result = determine(state.profile())
    return {p: (int(result.eligible[p]) if p in result.eligible else None) for p in PROGRAMS}


def _warm(_):
    from .. import engine  # noqa: F401  (pays the import cost up front)
    return os.getpid()


class Labeler:
    def __init__(self, workers: int | None = None):
        self.workers = workers or max(1, (os.cpu_count() or 2) - 2)
        self.pool = None

    def __enter__(self):
        if self.workers > 1:
            self.pool = get_context("spawn").Pool(self.workers)
            self.pool.map(_warm, range(self.workers))
        return self

    def __exit__(self, *exc):
        if self.pool:
            self.pool.close()
            self.pool.join()

    def label(self, households: list[dict]) -> list[dict]:
        if not self.pool:
            return [label_one(h) for h in households]
        return self.pool.map(label_one, households, chunksize=max(1, len(households) // (self.workers * 4)))
