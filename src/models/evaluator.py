from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    confusion_matrix,
)

log = logging.getLogger(__name__)


def find_optimal_threshold(y_true: np.ndarray, y_proba: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, y_proba)
    with np.errstate(divide="ignore", invalid="ignore"):
        f1_scores = 2 * precision * recall / (precision + recall)
    f1_scores = np.nan_to_num(f1_scores)
    return float(thresholds[np.argmax(f1_scores)])


def evaluate_model(
    model,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    model_name: str,
) -> dict:
    y_proba = model.predict_proba(X_test)[:, 1]
    y_true = np.asarray(y_test)
    threshold = find_optimal_threshold(y_true, y_proba)
    y_pred = (y_proba >= threshold).astype(int)

    tn, fp, fn, tp = confusion_matrix(y_true, y_pred).ravel()

    result = {
        "model": model_name,
        "auc_pr": float(average_precision_score(y_true, y_proba)),
        "auc_roc": float(roc_auc_score(y_true, y_proba)),
        "f1": float(f1_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred)),
        "recall": float(recall_score(y_true, y_pred)),
        "threshold": threshold,
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn),
    }
    log.info("%s — AUC-PR=%.4f  AUC-ROC=%.4f  F1=%.4f  P=%.4f  R=%.4f  threshold=%.3f  TP=%d FP=%d FN=%d TN=%d",
             model_name, result["auc_pr"], result["auc_roc"], result["f1"],
             result["precision"], result["recall"], threshold, tp, fp, fn, tn)
    return result


def compare_models(results: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(results)
    df = df.sort_values("auc_pr", ascending=False).reset_index(drop=True)
    return df
