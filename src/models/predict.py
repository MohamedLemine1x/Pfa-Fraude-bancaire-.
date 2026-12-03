from __future__ import annotations

import pandas as pd

from src.preprocessing.features import engineer_features, apply_frequency_features, compute_frequency_features
from src.graph.features import merge_graph_features


def predict_fraud(
    model,
    df: pd.DataFrame,
    threshold: float,
    feature_columns: list[str],
    graph_features: pd.DataFrame | None = None,
    freq_maps: dict | None = None,
) -> pd.DataFrame:
    result = df.copy()

    if freq_maps is not None:
        result = apply_frequency_features(result, freq_maps)
    elif any(c in feature_columns for c in ("orig_tx_count", "orig_avg_amount", "dest_tx_count", "dest_avg_amount")):
        result = apply_frequency_features(result, compute_frequency_features(result))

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
        bins=[-0.01, 0.50, 0.80, 1.01],
        labels=["FAIBLE", "MODERE", "ELEVE"],
    ).astype(str)

    return result
