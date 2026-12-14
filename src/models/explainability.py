"""SHAP-based model explainability for fraud detection."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


def compute_shap_values(
    model,
    X: np.ndarray | pd.DataFrame,
    feature_names: list[str],
    max_samples: int = 1000,
) -> dict:
    """Compute SHAP values for a trained model.

    Returns a dict with shap_values, expected_value, and feature_names.
    """
    import shap

    if isinstance(X, pd.DataFrame):
        X_arr = X.values.astype(np.float32)
    else:
        X_arr = X.astype(np.float32)

    if X_arr.shape[0] > max_samples:
        rng = np.random.default_rng(42)
        idx = rng.choice(X_arr.shape[0], max_samples, replace=False)
        X_sample = X_arr[idx]
    else:
        X_sample = X_arr
        idx = np.arange(X_arr.shape[0])

    log.info("Computing SHAP values on %d samples ...", X_sample.shape[0])

    model_type = type(model).__name__
    if model_type in ("XGBClassifier", "LGBMClassifier"):
        explainer = shap.TreeExplainer(model)
    elif model_type == "RandomForestClassifier":
        explainer = shap.TreeExplainer(model)
    elif model_type == "StackingClassifier":
        background = shap.sample(X_sample, min(100, len(X_sample)))
        explainer = shap.KernelExplainer(model.predict_proba, background)
    else:
        background = shap.sample(X_sample, min(100, len(X_sample)))
        explainer = shap.KernelExplainer(model.predict_proba, background)

    shap_values = explainer.shap_values(X_sample)

    if isinstance(shap_values, list):
        shap_values = shap_values[1]

    expected_value = explainer.expected_value
    if isinstance(expected_value, (list, np.ndarray)):
        expected_value = float(expected_value[1]) if len(expected_value) > 1 else float(expected_value[0])

    log.info("SHAP computed — shape=%s", shap_values.shape)
    return {
        "shap_values": shap_values,
        "expected_value": expected_value,
        "feature_names": feature_names,
        "X_sample": X_sample,
        "sample_indices": idx,
    }


def shap_global_importance(shap_result: dict) -> pd.DataFrame:
    """Compute global feature importance from SHAP values (mean |SHAP|)."""
    vals = np.abs(shap_result["shap_values"])
    importance = pd.DataFrame({
        "feature": shap_result["feature_names"],
        "mean_abs_shap": vals.mean(axis=0),
        "std_shap": vals.std(axis=0),
    }).sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
    return importance


def shap_single_explanation(
    shap_result: dict,
    idx: int,
) -> dict:
    """Get SHAP explanation for a single prediction (for waterfall plots)."""
    sv = shap_result["shap_values"][idx]
    features = shap_result["feature_names"]
    x_vals = shap_result["X_sample"][idx]

    contributions = sorted(
        zip(features, sv, x_vals),
        key=lambda t: abs(t[1]),
        reverse=True,
    )
    return {
        "expected_value": shap_result["expected_value"],
        "contributions": [
            {"feature": f, "shap_value": float(s), "feature_value": float(v)}
            for f, s, v in contributions
        ],
    }


def save_shap_summary(
    shap_result: dict,
    output_dir: str | Path,
) -> Path:
    """Save global SHAP importance to JSON for the dashboard."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    importance = shap_global_importance(shap_result)

    data = {
        "expected_value": float(shap_result["expected_value"]),
        "features": [
            {k: float(v) if isinstance(v, (np.floating, np.integer)) else v for k, v in row.items()}
            for row in importance.to_dict("records")
        ],
    }

    path = output_dir / "shap_summary.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

    np.save(output_dir / "shap_values.npy", shap_result["shap_values"])
    np.save(output_dir / "shap_X_sample.npy", shap_result["X_sample"])

    log.info("SHAP summary saved to %s", path)
    return path
