"""The prediction model: how likely are we to win this tender?

It learns from 600 mock past bids (data/past_bids). The data is invented, so the
number shows how the method works. It says nothing about a real market.
"""

from functools import cache

import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ..config import settings
from ..tracing import recorder

NUMBERS = ["value_millions", "similar_projects", "margin_pct", "partner"]


@cache
def model():
    """Train once, in under a second. Returns the model, its score on bids it never saw, and the number of bids."""
    bids = pd.read_csv(settings().data_dir / "past_bids" / "past_bids.csv")
    learn, test = train_test_split(bids, test_size=0.25, random_state=1, stratify=bids["won"])
    pipe = make_pipeline(
        make_column_transformer((OneHotEncoder(handle_unknown="ignore"), ["field"]), (StandardScaler(), NUMBERS)),
        LogisticRegression(),
    )
    pipe.fit(learn, learn["won"])
    return pipe, round(roc_auc_score(test["won"], pipe.predict_proba(test)[:, 1]), 2), len(bids)


def win_chance(field: str, value: float, similar_projects: int, margin_pct: float, partner: bool) -> dict:
    pipe, score, bids = model()
    facts = {
        "field": field,
        "value_millions": value / 1_000_000,
        "similar_projects": similar_projects,
        "margin_pct": margin_pct,
        "partner": int(partner),
    }
    chance = float(pipe.predict_proba(pd.DataFrame([facts]))[0, 1])
    recorder.note(
        recorder.titled("ML prediction", f"{chance:.0%} chance to win"),
        "span",
        facts,
        {
            "win_probability": round(chance, 4),
            "predicted_class": "won" if chance >= 0.5 else "lost",
            "confidence_in_that_class": round(max(chance, 1 - chance), 4),
        },
        metadata={
            "model": "logistic regression (scikit-learn)",
            "learned_from": f"{bids} mock past bids, 75% to learn and 25% to test",
            "roc_auc_on_unseen_bids": score,
        },
    )
    return {
        "win_chance_pct": round(chance * 100),
        "similar_projects": similar_projects,
        "learned_from": f"{bids} mock past bids",
        "score_on_unseen_bids": score,
    }
