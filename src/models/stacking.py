"""Stacking ensemble: combine XGBoost + LightGBM + RF via a meta-learner."""

from __future__ import annotations

import logging
import time

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier, StackingClassifier
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

log = logging.getLogger(__name__)


def build_stacking_model(scale_pos_weight: float = 1.0) -> StackingClassifier:
    """Build a 3-model stacking ensemble with logistic regression meta-learner."""
    base_estimators = [
        ("xgboost", XGBClassifier(
            scale_pos_weight=scale_pos_weight,
            eval_metric="aucpr",
            max_depth=6,
            learning_rate=0.1,
            n_estimators=300,
            subsample=0.8,
            colsample_bytree=0.8,
            tree_method="hist",
            random_state=42,
            n_jobs=-1,
        )),
        ("lightgbm", LGBMClassifier(
            is_unbalance=True,
            metric="average_precision",
            n_estimators=300,
            max_depth=6,
            learning_rate=0.1,
            subsample=0.8,
            colsample_bytree=0.8,
            verbose=-1,
            random_state=42,
            n_jobs=-1,
        )),
        ("random_forest", RandomForestClassifier(
            n_estimators=200,
            max_depth=12,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ]

    meta_learner = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=42,
    )

    return StackingClassifier(
        estimators=base_estimators,
        final_estimator=meta_learner,
        cv=3,
        stack_method="predict_proba",
        passthrough=False,
        n_jobs=-1,
    )


def train_stacking(
    X_train: np.ndarray,
    y_train: np.ndarray,
) -> StackingClassifier:
    neg, pos = int((y_train == 0).sum()), int((y_train == 1).sum())
    spw = neg / max(pos, 1)

    log.info("Training Stacking ensemble (%d samples, scale_pos_weight=%.0f) ...",
             X_train.shape[0], spw)
    t0 = time.time()

    model = build_stacking_model(scale_pos_weight=spw)
    model.fit(X_train, y_train)

    log.info("Stacking ensemble trained in %.1fs", time.time() - t0)
    return model
