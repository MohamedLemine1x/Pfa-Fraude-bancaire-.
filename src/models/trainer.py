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
    X_val: pd.DataFrame | None = None,
    y_val: pd.Series | None = None,
    params: dict | None = None,
) -> XGBClassifier:
    neg, pos = int((y == 0).sum()), int((y == 1).sum())
    defaults = {
        "scale_pos_weight": neg / max(pos, 1),
        "eval_metric": "aucpr",
        "max_depth": 6,
        "learning_rate": 0.1,
        "n_estimators": 500,
        "early_stopping_rounds": 30,
        "subsample": 0.8,
        "colsample_bytree": 0.8,
        "tree_method": "hist",
        "random_state": 42,
        "n_jobs": -1,
    }
    if params:
        defaults.update(params)
    if X_val is None or y_val is None:
        defaults.pop("early_stopping_rounds", None)
    log.info("Training XGBoost (%d samples, %d features, scale_pos_weight=%.0f) ...",
             X.shape[0], X.shape[1], defaults["scale_pos_weight"])
    t0 = time.time()
    model = XGBClassifier(**defaults)
    fit_kw = {}
    if X_val is not None and y_val is not None:
        fit_kw["eval_set"] = [(X_val, y_val)]
        fit_kw["verbose"] = False
    model.fit(X, y, **fit_kw)
    best = getattr(model, "best_iteration", defaults.get("n_estimators"))
    log.info("XGBoost trained in %.1fs (%d trees, best_iteration=%s)", time.time() - t0, model.n_estimators, best)
    return model


def train_lightgbm(
    X: pd.DataFrame,
    y: pd.Series,
    X_val: pd.DataFrame | None = None,
    y_val: pd.Series | None = None,
    params: dict | None = None,
) -> LGBMClassifier:
    defaults = {
        "is_unbalance": True,
        "metric": "average_precision",
        "n_estimators": 500,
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
    fit_kw = {}
    if X_val is not None and y_val is not None:
        fit_kw["eval_set"] = [(X_val, y_val)]
        fit_kw["callbacks"] = [_lgbm_early_stopping(30)]
    model.fit(X, y, **fit_kw)
    best = getattr(model, "best_iteration_", defaults.get("n_estimators"))
    log.info("LightGBM trained in %.1fs (best_iteration=%s)", time.time() - t0, best)
    return model


def _lgbm_early_stopping(rounds: int):
    from lightgbm import early_stopping
    return early_stopping(stopping_rounds=rounds, verbose=False)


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
