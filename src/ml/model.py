"""The eligibility model: P(likely eligible | answers so far), one per program.

Algorithm: gradient-boosted trees (scikit-learn HistGradientBoostingClassifier),
which handle "not known yet" (NaN) natively, wrapped in probability calibration
so that "0.9" really means right about 9 times in 10.

The model also ranks which question to ask next. For each topic not yet asked,
it imagines plausible answers (from the household simulator), predicts with
each, and measures how much its predictions move. A topic whose answer could
change the outcome a lot is worth asking first; one that cannot change
anything (the engine ignores it) can wait.
"""
from dataclasses import dataclass, field
import hashlib
import json
import random

import numpy as np

from ..questions import STRUCTURAL, group_fields, open_groups
from .features import FEATURES, featurize, random_partial
from .label import PROGRAMS
from .simulate import sample_answers

LOW, HIGH = 0.05, 0.95     # "confident" means every program is below LOW or above HIGH
IMAGINED_ANSWERS = 24


@dataclass
class EligibilityModel:
    estimators: dict = field(default_factory=dict)   # program -> fitted classifier or constant float
    info: dict = field(default_factory=dict)

    # ---------- training ----------
    @classmethod
    def fit(cls, households: list[dict], labels: list[dict], seed: int = 0, snapshots: int = 8):
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.ensemble import HistGradientBoostingClassifier

        rng = random.Random(seed)
        rows, owners = [], []
        for index, full in enumerate(households):
            for partial in [full] + [random_partial(full, rng) for _ in range(snapshots)]:
                rows.append(featurize(partial))
                owners.append(index)
        X, owners = np.array(rows, dtype=float), np.array(owners)

        estimators = {}
        for program in PROGRAMS:
            y_house = np.array([np.nan if l[program] is None else l[program] for l in labels], dtype=float)
            y = y_house[owners]
            keep = ~np.isnan(y)
            classes = set(y[keep].tolist())
            if len(classes) < 2 or min((y[keep] == c).sum() for c in classes) < 6:
                estimators[program] = float(y[keep].mean()) if keep.any() else 0.5
                continue
            base = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.07, max_leaf_nodes=15,
                                                  l2_regularization=1.0, random_state=seed)
            model = CalibratedClassifierCV(base, method="sigmoid", cv=3)
            model.fit(X[keep], y[keep].astype(int))
            estimators[program] = model
        return cls(estimators, {"households": len(households), "rows": len(rows),
                                "features": FEATURES, "seed": seed})

    # ---------- prediction ----------
    def predict_rows(self, rows) -> np.ndarray:
        X = np.array(rows, dtype=float).reshape(-1, len(FEATURES))
        out = np.empty((len(X), len(PROGRAMS)))
        for j, program in enumerate(PROGRAMS):
            est = self.estimators[program]
            out[:, j] = est if isinstance(est, float) else est.predict_proba(X)[:, 1]
        return out

    def predict(self, answers_list: list[dict]) -> np.ndarray:
        return self.predict_rows([featurize(a) for a in answers_list])

    def estimate(self, answers: dict) -> dict:
        return dict(zip(PROGRAMS, self.predict([answers])[0].round(3).tolist()))

    @staticmethod
    def is_confident(probabilities) -> bool:
        p = np.asarray(probabilities)
        return bool(np.all((p <= LOW) | (p >= HIGH)))

    # ---------- choosing the next question ----------
    def rank_groups(self, answers: dict) -> list[tuple[str, float]]:
        """Open topics, most useful first, with how much each could move the estimate."""
        return self.rank_groups_many([answers])[0]

    def rank_groups_many(self, answers_list: list[dict]) -> list[list[tuple[str, float]]]:
        """rank_groups for many conversations at once, in one model call."""
        rankings, batch, layout = [], [], []
        for answers in answers_list:
            groups = open_groups(answers)
            structural = [g for g in groups if g in STRUCTURAL]
            if structural or not groups:      # counts first: nothing else can be asked yet
                rankings.append([(g, float("inf")) for g in structural])
                layout.append(None)
                continue
            seed = int(hashlib.sha256(json.dumps(answers, sort_keys=True).encode()).hexdigest()[:8], 16)
            rng = random.Random(seed)
            imagined = [sample_answers(rng, answers["n_adults"], answers["n_children"])
                        for _ in range(IMAGINED_ANSWERS)]
            start = len(batch)
            for group in groups:
                for other in imagined:
                    filled = dict(answers)
                    filled.update({f: other[f] for f in group_fields(group, answers) if f not in answers})
                    batch.append(filled)
            rankings.append(None)
            layout.append((groups, start))
        if batch:
            p = self.predict(batch)
            for i, entry in enumerate(layout):
                if entry is None:
                    continue
                groups, start = entry
                block = p[start:start + len(groups) * IMAGINED_ANSWERS]
                value = block.reshape(len(groups), IMAGINED_ANSWERS, len(PROGRAMS)).var(axis=1).mean(axis=1)
                rankings[i] = sorted(zip(groups, value.tolist()), key=lambda item: -item[1])
        return rankings

    # ---------- storage ----------
    def save(self, path):
        import joblib
        joblib.dump(self, path)

    @staticmethod
    def load(path) -> "EligibilityModel":
        import joblib
        return joblib.load(path)
