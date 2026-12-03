from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier

log = logging.getLogger(__name__)


def train_xgboost(
    X: pd.DataFrame,
    y: pd.Series,
    params: dict | None = None,
) -> XGBClassifier:
    neg, pos = int((y == 0).sum()), int((y == 1).sum())
    defaults = {
        "scale_pos_weight": neg / max(pos, 1),
        "eval_metric": "aucpr",
        "max_depth": 6,
        "learning_rate": 0.1,
        "n_estimators": 300,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "tree_method": "hist",
        "random_state": 42,
        "n_jobs": -1,
    }
    if params:
        defaults.update(params)
    log.info("Training XGBoost (%d samples, %d features, scale_pos_weight=%.0f) ...",
             X.shape[0], X.shape[1], defaults["scale_pos_weight"])
    t0 = time.time()
    model = XGBClassifier(**defaults)
    model.fit(X, y)
    log.info("XGBoost trained in %.1fs", time.time() - t0)
    return model


def train_lightgbm(
    X: pd.DataFrame,
    y: pd.Series,
    params: dict | None = None,
) -> LGBMClassifier:
    defaults = {
        "is_unbalance": True,
        "metric": "average_precision",
        "n_estimators": 300,
        "max_depth": 6,
        "learning_rate": 0.1,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "verbose": -1,
        "random_state": 42,
        "n_jobs": -1,
    }
    if params:
        defaults.update(params)
    log.info("Training LightGBM (%d samples, %d features) ...", X.shape[0], X.shape[1])
    t0 = time.time()
    model = LGBMClassifier(**defaults)
    model.fit(X, y)
    log.info("LightGBM trained in %.1fs", time.time() - t0)
    return model


def train_random_forest(
    X: pd.DataFrame,
    y: pd.Series,
) -> RandomForestClassifier:
    log.info("Training RandomForest (%d samples, %d features) ...", X.shape[0], X.shape[1])
    t0 = time.time()
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X, y)
    log.info("RandomForest trained in %.1fs", time.time() - t0)
    return model
