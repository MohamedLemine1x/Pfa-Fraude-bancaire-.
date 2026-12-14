"""Temporal cross-validation for fraud detection models."""

from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score, f1_score, precision_recall_curve

log = logging.getLogger(__name__)


def temporal_cv(
    X: np.ndarray,
    y: np.ndarray,
    steps: np.ndarray,
    model_factory,
    n_splits: int = 5,
) -> dict:
    """Walk-forward temporal cross-validation.

    Splits data by time (steps) into expanding train windows
    with a fixed-size test window. This prevents future leakage.

    Returns per-fold and averaged metrics.
    """
    unique_steps = np.sort(np.unique(steps))
    n_steps = len(unique_steps)
    test_size = n_steps // (n_splits + 1)

    fold_results = []

    for fold in range(n_splits):
        test_start_idx = (fold + 1) * test_size
        test_end_idx = min(test_start_idx + test_size, n_steps)
        if test_end_idx > n_steps:
            break

        train_step_max = unique_steps[test_start_idx - 1]
        test_step_min = unique_steps[test_start_idx]
        test_step_max = unique_steps[min(test_end_idx - 1, n_steps - 1)]

        train_mask = steps <= train_step_max
        test_mask = (steps >= test_step_min) & (steps <= test_step_max)

        X_tr, y_tr = X[train_mask], y[train_mask]
        X_te, y_te = X[test_mask], y[test_mask]

        if y_te.sum() == 0 or y_tr.sum() == 0:
            log.warning("Fold %d skipped — no fraud in train or test", fold + 1)
            continue

        t0 = time.time()
        model = model_factory()
        model.fit(X_tr, y_tr)
        y_proba = model.predict_proba(X_te)[:, 1]

        precision, recall, thresholds = precision_recall_curve(y_te, y_proba)
        with np.errstate(divide="ignore", invalid="ignore"):
            f1s = 2 * precision * recall / (precision + recall)
        f1s = np.nan_to_num(f1s)
        best_thresh = float(thresholds[np.argmax(f1s)])
        y_pred = (y_proba >= best_thresh).astype(int)

        fold_result = {
            "fold": fold + 1,
            "train_size": int(train_mask.sum()),
            "test_size": int(test_mask.sum()),
            "train_fraud_pct": float(y_tr.mean() * 100),
            "test_fraud_pct": float(y_te.mean() * 100),
            "auc_pr": float(average_precision_score(y_te, y_proba)),
            "auc_roc": float(roc_auc_score(y_te, y_proba)),
            "f1": float(f1_score(y_te, y_pred)),
            "time_s": round(time.time() - t0, 1),
        }
        fold_results.append(fold_result)
        log.info("Fold %d/%d — train=%d test=%d AUC-PR=%.4f F1=%.4f (%.1fs)",
                 fold + 1, n_splits, fold_result["train_size"], fold_result["test_size"],
                 fold_result["auc_pr"], fold_result["f1"], fold_result["time_s"])

    df = pd.DataFrame(fold_results)
    summary = {
        "n_folds": len(fold_results),
        "auc_pr_mean": float(df["auc_pr"].mean()),
        "auc_pr_std": float(df["auc_pr"].std()),
        "auc_roc_mean": float(df["auc_roc"].mean()),
        "auc_roc_std": float(df["auc_roc"].std()),
        "f1_mean": float(df["f1"].mean()),
        "f1_std": float(df["f1"].std()),
        "folds": fold_results,
    }
    log.info("CV summary — AUC-PR=%.4f±%.4f  F1=%.4f±%.4f",
             summary["auc_pr_mean"], summary["auc_pr_std"],
             summary["f1_mean"], summary["f1_std"])
    return summary
