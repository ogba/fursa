"""The prediction model: how likely are we to win this tender?

It is a logistic regression from scikit-learn: a simple model that is easy to explain.
It learns from 600 mock past bids (data/past_bids). The data is invented, so the number shows
how the method works. It says nothing about a real market.

    data/past_bids/past_bids.csv -> get_trained_model() -> predict_win_chance() -> 63%

The number is information for the manager. It does not change the decision, and the guardrails don't use it.
"""

from functools import cache
from typing import NamedTuple

import pandas as pd
from sklearn.compose import make_column_transformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ..config import settings
from ..tracing import trace_steps

NUMERIC_COLUMNS = ["value_millions", "similar_projects", "margin_pct", "partner"]


class TrainedWinModel(NamedTuple):
    """The model, and two facts about it. A NamedTuple is a small group of values with names."""

    pipeline: Pipeline
    score_on_unseen_bids: float  # how good it is on bids it never saw (ROC AUC): 0.5 is guessing, 1 is perfect
    number_of_bids: int


@cache  # train once, in under a second, and then keep the model in memory. That is why the cache is here
def get_trained_model() -> TrainedWinModel:
    """Learn from the past bids. setup.py calls this at the start, so the first prediction is fast."""
    # Step 1: Read the past bids
    past_bids = pd.read_csv(settings().data_dir / "past_bids" / "past_bids.csv")

    # Step 2: Keep 25% of the bids for the test. The model must not see them while it learns
    training_bids, test_bids = train_test_split(past_bids, test_size=0.25, random_state=1, stratify=past_bids["won"])

    # Step 3: Prepare the columns. A model needs numbers of a similar size:
    # the field ("AI", "Cloud") becomes yes/no columns, and the numbers get the same scale
    prepare_columns = make_column_transformer(
        (OneHotEncoder(handle_unknown="ignore"), ["field"]),
        (StandardScaler(), NUMERIC_COLUMNS),
    )

    # Step 4: Learn
    pipeline = make_pipeline(prepare_columns, LogisticRegression())
    # It learns the relation between the facts of a bid and the outcome: "won" is 0 or 1
    pipeline.fit(training_bids, training_bids["won"])

    # Step 5: Test it on the bids it never saw
    # [:, 1] takes the second column. The model gives two chances for each bid: [lost, won]
    predicted_chances = pipeline.predict_proba(test_bids)[:, 1]
    score_on_unseen_bids = round(roc_auc_score(test_bids["won"], predicted_chances), 2)
    return TrainedWinModel(pipeline, score_on_unseen_bids, len(past_bids))


def predict_win_chance(
    tender_field: str, contract_value: float, similar_project_count: int, margin_pct: float, with_partner: bool
) -> dict:
    """The chance to win one tender. The predict_win_chance tool uses this.

    Example: predict_win_chance("AI", 3_000_000, 4, 20, False)["win_chance_pct"] is a number from 0 to 100
    """
    # Step 1: Put the facts in the same columns as the past bids
    trained_model = get_trained_model()
    model_input = {
        "field": tender_field,
        "value_millions": contract_value / 1_000_000,
        "similar_projects": similar_project_count,
        "margin_pct": margin_pct,
        "partner": int(with_partner),
    }

    # Step 2: Ask the model
    # [0, 1] takes row 0 (we ask about one tender) and column 1 (the chance of "won")
    win_chance = float(trained_model.pipeline.predict_proba(pd.DataFrame([model_input]))[0, 1])

    trace_steps.record_prediction(
        model_input, win_chance, trained_model.score_on_unseen_bids, trained_model.number_of_bids
    )
    return {
        "win_chance_pct": round(win_chance * 100),
        "similar_projects": similar_project_count,
        "learned_from": f"{trained_model.number_of_bids} mock past bids",
        "score_on_unseen_bids": trained_model.score_on_unseen_bids,
    }
