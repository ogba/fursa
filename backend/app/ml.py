"""The prediction model: which business sector is a tender really in?

Etimad agencies choose a category by hand and often choose badly, so good
opportunities hide in the wrong place. This model reads the Arabic title and the
agency name and gives a probability for each sector. "Fit" is the total
probability of the sectors our company works in.

It does not predict who will win. Public data has no bidders or prices, so a
"win probability" would be made up.
"""

import json
from functools import cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score
from sklearn.pipeline import make_pipeline

from .config import settings

VERSION = "sector-1"


def model_path() -> Path:
    return settings().state_dir / f"{VERSION}.joblib"


def card_path() -> Path:
    return settings().state_dir / f"{VERSION}.json"


def text_of(frame: pd.DataFrame) -> pd.Series:
    return frame["title"].fillna("") + " | " + frame["agency"].fillna("")


def confidence_error(model, texts, truth) -> float:
    """How far stated confidence is from real accuracy, on average. 0 is perfect."""
    chances = model.predict_proba(texts)
    sure, right = chances.max(axis=1), model.classes_[chances.argmax(axis=1)] == truth.to_numpy()
    bins = np.minimum((sure * 10).astype(int), 9)
    return float(sum(abs(sure[bins == b].mean() - right[bins == b].mean()) * (bins == b).mean() for b in set(bins)))


def train(frames: dict[str, pd.DataFrame]) -> dict:
    """Train on tenders up to 13 October 2026, then test on later weeks it never saw."""
    fit_on, held_out = frames["train"], frames["test"]
    model = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, max_features=120_000),
        LogisticRegression(C=12, max_iter=400, class_weight=None),
    )
    model.fit(text_of(fit_on), fit_on["sector"])
    baseline = DummyClassifier().fit(text_of(fit_on), fit_on["sector"])

    def scores(name: str, frame: pd.DataFrame) -> dict:
        texts, truth = text_of(frame), frame["sector"]
        guess = model.predict(texts)
        return {
            "period": name, "rows": len(frame),
            "accuracy": round(accuracy_score(truth, guess), 3),
            "macro_f1": round(f1_score(truth, guess, average="macro", zero_division=0), 3),
            "baseline": round(accuracy_score(truth, baseline.predict(texts)), 3),
            "it_share": round(float((truth == "it_software").mean()), 3),
        }

    it_truth = held_out["sector"] == "it_software"
    it_guess = model.predict(text_of(held_out)) == "it_software"
    card = {
        "version": VERSION, "algorithm": "TF-IDF on letter groups, then logistic regression",
        "trained_on": len(fit_on), "sectors": sorted(model.classes_),
        "held_out": scores("Held-out test", held_out),
        "confidence_error": round(confidence_error(model, text_of(held_out), held_out["sector"]), 3),
        "it_precision": round(float((it_truth & it_guess).sum() / max(it_guess.sum(), 1)), 3),
        "it_recall": round(float((it_truth & it_guess).sum() / it_truth.sum()), 3),
        "weekly": [scores(name, frame) for name, frame in sorted(frames.items()) if name[0].isdigit()],
    }
    settings().state_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path())
    card_path().write_text(json.dumps(card, indent=1))
    return card


@cache
def load():
    return joblib.load(model_path())


def card() -> dict:
    return json.loads(card_path().read_text())


def predict(titles: list[str], agencies: list[str]) -> list[dict[str, float]]:
    """Probability of every sector, for each tender."""
    chances = load().predict_proba([f"{t} | {a}" for t, a in zip(titles, agencies)])
    return [dict(zip(load().classes_, map(float, row))) for row in chances]


def top(chances: dict[str, float], n: int = 3) -> dict[str, float]:
    return {k: round(v, 3) for k, v in sorted(chances.items(), key=lambda kv: -kv[1])[:n]}


def fit(chances: dict[str, float], company_sectors: list[str]) -> float:
    return round(sum(chances.get(s, 0) for s in company_sectors), 3)
