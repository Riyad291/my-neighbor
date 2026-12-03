"""Need matching: from what someone says ("my grandfather can't walk") to the
programs that help. A second model, separate from the eligibility model.

Training text comes from the catalog itself (names, descriptions, who it's
for, keywords) turned into everyday sentences, plus real-life stories
(data/needs/stories.jsonl) once they have been used for learning. The final
ranking blends the model with the keyword search, and when the need is urgent
("tonight", "nothing to eat") help you can get the same day moves up.
"""
import json
import random
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
STORIES = ROOT / "data" / "needs" / "stories.jsonl"
MODEL_PATH = ROOT / "data" / "ml" / "needs.joblib"

URGENT = re.compile(r"\b(now|today|tonight|right away|immediately|asap|emergency|nothing to eat|"
                    r"no food|nowhere|shut ?off|cut off|kicked out|evict\w*|hungry|starving|"
                    r"haven.?t eaten|in danger|hits? me|unsafe)\b", re.I)
WHO = ["I", "my mom", "my dad", "my grandmother", "my grandfather", "my wife", "my husband", "my son",
       "my daughter", "my neighbor", "my family", "we", "my sister", "my uncle", "my aunt"]
FRAMES = ["{who} need help with {a}", "{who} can't afford {a}", "is there help for {a} and {b}",
          "{who} is struggling with {a}", "where can {who} get {a}", "{a}", "{a} {b}", "help with {a} {b} {c}",
          "I'm worried about {a}", "{who} needs {a} because of {b}", "looking for {a} in new york city",
          "{who} has a problem with {a}", "any program for {a}", "{c} {a}"]


def stories():
    return [json.loads(line) for line in STORIES.read_text().splitlines() if line.strip()]


def split(all_stories):
    """Odd-numbered stories tune and teach the model; even-numbered ones are the final exam."""
    dev = [s for s in all_stories if int(s["id"][1:]) % 2 == 1]
    test = [s for s in all_stories if int(s["id"][1:]) % 2 == 0]
    return dev, test


PHRASES = ROOT / "data" / "needs" / "phrases.json"
OPENERS = ["", "hi, ", "I'm a single mom and ", "I'm 70 and ", "I'm retired and ", "I work full time but ",
           "my family is struggling and ", "I'm disabled and ", "I just moved to the city and ", "my parents are old and "]


def catalog_examples(programs, per_program=12, seed=0):
    """Training sentences per program: its own card text, the full official text
    when there is one, everyday phrases (data/needs/phrases.json) said a few
    different ways, and a few short keyword sentences."""
    rng = random.Random(seed)
    phrases = json.loads(PHRASES.read_text())["phrases"] if PHRASES.exists() else {}
    texts, labels = [], []
    for program in programs:
        mine = [program["name"], program["description"], program["who"]]
        mine += [s for s in re.split(r"(?<=[.!?])\s+", program.get("text", "")) if len(s.split()) >= 4]
        for phrase in phrases.get(program["id"], []):
            mine += [phrase] + [rng.choice(OPENERS) + phrase for _ in range(3)]
        words = program["keywords"].split()
        for _ in range(per_program):
            a, b, c = (rng.choice(words) for _ in range(3))
            mine.append(rng.choice(FRAMES).format(who=rng.choice(WHO), a=a, b=b, c=c))
        texts += mine
        labels += [program["id"]] * len(mine)
    return texts, labels


def story_examples(items, copies=3):
    texts, labels = [], []
    for story in items:
        for program in story["helpful"]:
            texts += [story["text"]] * copies
            labels += [program] * copies
    return texts, labels


class NeedModel:
    """TF-IDF (words + character pieces) and logistic regression over programs."""

    def __init__(self, pipeline, classes, weight, urgent_bonus):
        self.pipeline, self.classes = pipeline, list(classes)
        self.weight, self.urgent_bonus = weight, urgent_bonus

    @classmethod
    def fit(cls, texts, labels, weight=0.6, urgent_bonus=0.25, C=8.0):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline, make_union
        features = make_union(
            TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english"),
            TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2))
        pipeline = make_pipeline(features, LogisticRegression(C=C, max_iter=3000))
        pipeline.fit(texts, labels)
        return cls(pipeline, pipeline.classes_, weight, urgent_bonus)

    def probabilities(self, text):
        return dict(zip(self.classes, self.pipeline.predict_proba([text])[0]))

    def rank(self, text, programs, keyword_scores):
        """[(score, program)] best first. keyword_scores: {id: weighted keyword score}."""
        probs = self.probabilities(text)
        top_p = max(probs.values()) or 1.0
        top_k = max(keyword_scores.values(), default=0) or 1.0
        urgent = bool(URGENT.search(text))
        scored = []
        for program in programs:
            p = probs.get(program["id"], 0.0) / top_p
            k = keyword_scores.get(program["id"], 0.0) / top_k
            score = self.weight * p + (1 - self.weight) * k
            if urgent and program.get("speed") == "today" and score > 0.2:
                score += self.urgent_bonus
            # Something must connect the words to the program: a keyword, or a confident model.
            # With no topic words at all ("hmm let me think"), only a confident model counts.
            floor = 0.04 if keyword_scores else 0.3
            if k > 0 or probs.get(program["id"], 0.0) >= floor:
                scored.append((score, program))
        scored.sort(key=lambda pair: -pair[0])
        return scored

    def save(self, path=MODEL_PATH):
        import joblib
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path=MODEL_PATH):
        import joblib
        return joblib.load(path)


# ---------- measuring
def score_rankings(ranked_ids, items, by_id):
    """ranked_ids: one list of program ids per story, best first."""
    hit3, recall5, mrr, urgent_hits, urgent_n = [], [], [], [], 0
    for ids, story in zip(ranked_ids, items):
        good = set(story["helpful"])
        hit3.append(bool(good & set(ids[:3])))
        recall5.append(len(good & set(ids[:5])) / min(len(good), 5))
        first = next((i for i, pid in enumerate(ids) if pid in good), None)
        mrr.append(0.0 if first is None else 1.0 / (first + 1))
        same_day_help = {pid for pid in good if by_id[pid].get("speed") == "today"}
        if story.get("urgent") and same_day_help:      # only where same-day help exists
            urgent_n += 1
            urgent_hits.append(any(pid in good and by_id[pid].get("speed") == "today" for pid in ids[:3]))
    return {"stories": len(items), "hit_at_3": round(float(np.mean(hit3)), 3),
            "recall_at_5": round(float(np.mean(recall5)), 3), "mrr": round(float(np.mean(mrr)), 3),
            "urgent_same_day_at_3": round(float(np.mean(urgent_hits)), 3) if urgent_n else None}
