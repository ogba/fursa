"""The prediction model: how likely are we to win this tender?

It learns from 600 mock past bids (data/past_bids.csv). The data is invented, so the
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

from .config import settings

NUMBERS = ["value_millions", "similar_projects", "margin_pct", "partner"]


@cache
def model():
    """Train once, in under a second. Returns the model, its score on bids it never saw, and the number of bids."""
    bids = pd.read_csv(settings().data_dir / "past_bids.csv")
    learn, test = train_test_split(bids, test_size=0.25, random_state=1, stratify=bids["won"])
    pipe = make_pipeline(make_column_transformer((OneHotEncoder(handle_unknown="ignore"), ["field"]), (StandardScaler(), NUMBERS)), LogisticRegression())
    pipe.fit(learn, learn["won"])
    return pipe, round(roc_auc_score(test["won"], pipe.predict_proba(test)[:, 1]), 2), len(bids)


def win_chance(field: str, value: float, similar_projects: int, margin_pct: float, partner: bool) -> dict:
    pipe, score, bids = model()
    row = pd.DataFrame([{"field": field, "value_millions": value / 1_000_000, "similar_projects": similar_projects, "margin_pct": margin_pct, "partner": int(partner)}])
    columns, line = pipe[0], pipe[1]
    pushes = dict(zip(columns.get_feature_names_out(), columns.transform(row)[0] * line.coef_[0]))
    effect = {name: float(pushes[f"standardscaler__{name}"]) for name in NUMBERS}
    return {
        "win_chance_pct": round(float(pipe.predict_proba(row)[0, 1]) * 100),
        "helps": [name for name, push in sorted(effect.items(), key=lambda x: -x[1]) if push > 0.1],
        "hurts": [name for name, push in sorted(effect.items(), key=lambda x: x[1]) if push < -0.1],
        "similar_projects": similar_projects, "learned_from": f"{bids} mock past bids", "score_on_unseen_bids": score,
    }
