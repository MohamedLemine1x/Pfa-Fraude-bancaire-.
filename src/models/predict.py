from __future__ import annotations

import pandas as pd

from src.preprocessing.features import engineer_features
from src.graph.features import merge_graph_features


def predict_fraud(
    model,
    df: pd.DataFrame,
    threshold: float,
    feature_columns: list[str],
    graph_features: pd.DataFrame | None = None,
) -> pd.DataFrame:
    result = df.copy()

    result = engineer_features(result)

    if graph_features is not None:
        result = merge_graph_features(result, graph_features)

    missing = [c for c in feature_columns if c not in result.columns]
    for c in missing:
        result[c] = 0.0

    X = result[feature_columns]
    probas = model.predict_proba(X)[:, 1]

    result["ml_score"] = probas
    result["risk_level"] = pd.cut(
        probas,
        bins=[0, 0.3, 0.7, 1.0],
        labels=["Faible", "Moyen", "Élevé"],
        include_lowest=True,
    )

    return result
