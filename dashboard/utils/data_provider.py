"""Provide transaction and alert data to the dashboard.

If a trained model and processed sample exist, serve real scored data.
Otherwise fall back to mock_data for demo mode.
Alerts are persisted in SQLite so they survive Streamlit refreshes.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

_BASE = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_BASE))

import numpy as np
import pandas as pd

from src.logging_config import setup_logging

setup_logging()
log = logging.getLogger(__name__)

_MODELS_DIR = _BASE / "models"
_PROCESSED_DIR = _BASE / "data" / "processed"
_SAMPLE_PATH = _PROCESSED_DIR / "dashboard_sample.parquet"
_MODEL_PATH = _MODELS_DIR / "best_model.joblib"

from src.db.database import AlertDatabase

_db = AlertDatabase(_BASE / "data" / "alerts.db")


RISK_COLOR = {"ELEVE": "#ef4444", "MODERE": "#f59e0b", "FAIBLE": "#22c55e"}
RISK_BG = {"ELEVE": "#fef2f2", "MODERE": "#fffbeb", "FAIBLE": "#f0fdf4"}


def model_available() -> bool:
    return _MODEL_PATH.exists() and _SAMPLE_PATH.exists()


_TX: pd.DataFrame | None = None
_AL: pd.DataFrame | None = None


def _load_real_data() -> pd.DataFrame:
    log.info("Loading real data from %s", _SAMPLE_PATH.name)
    df = pd.read_parquet(_SAMPLE_PATH)

    for col in df.select_dtypes("category").columns:
        df[col] = df[col].cat.remove_unused_categories()

    expected = [
        "id", "step", "timestamp", "type", "amount",
        "nameOrig", "nameDest", "oldbalanceOrg", "newbalanceOrig",
        "oldbalanceDest", "newbalanceDest", "isFraud", "ml_score", "risk_level",
    ]
    for col in expected:
        if col not in df.columns:
            if col == "id":
                df["id"] = [f"TX-{i}" for i in range(len(df))]
            elif col == "timestamp":
                from datetime import datetime, timedelta
                base = datetime(2024, 1, 1)
                df["timestamp"] = df["step"].apply(lambda s: base + timedelta(hours=int(s)))
            elif col == "risk_level":
                df["risk_level"] = pd.cut(
                    df["ml_score"],
                    bins=[-0.01, 0.50, 0.80, 1.01],
                    labels=["FAIBLE", "MODERE", "ELEVE"],
                ).astype(str)
            else:
                df[col] = 0

    df["step"] = df["step"].astype("int64")
    df["isFraud"] = df["isFraud"].astype("int64")
    for c in ["amount", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest", "ml_score"]:
        if c in df.columns:
            df[c] = df[c].astype("float64")

    log.info("Loaded %d transactions (%.1f MB)", len(df), df.memory_usage(deep=True).sum() / 1e6)
    return df[expected].copy()


def _build_alerts(df: pd.DataFrame) -> pd.DataFrame:
    suspicious = df[df["risk_level"].isin(["ELEVE", "MODERE"])].copy()
    n = len(suspicious)
    if n == 0:
        return pd.DataFrame()

    rng = np.random.default_rng(42)
    statuses = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
    probs = np.array([0.45, 0.25, 0.20, 0.10])
    analysts = ["A.Benali", "S.Ould", "F.Mansouri", None]

    alerts = suspicious[["id", "risk_level", "amount", "nameOrig", "nameDest",
                          "ml_score", "type", "step", "timestamp"]].rename(
        columns={"id": "tx_id"}).reset_index(drop=True)
    alerts.insert(0, "alert_id", [f"ALT-{1000 + i}" for i in range(n)])
    alerts["status"] = rng.choice(statuses, size=n, p=probs / probs.sum())
    alerts["analyst"] = rng.choice(analysts, size=n)
    alerts["comment"] = ""
    return alerts


def get_transactions() -> pd.DataFrame:
    global _TX
    if _TX is None:
        if model_available():
            log.info("Mode ML actif — chargement des données réelles")
            _TX = _load_real_data()
        else:
            log.info("Mode démo — génération de données simulées")
            from utils.mock_data import generate_transactions
            _TX = generate_transactions(400)
    return _TX.copy()


def get_alerts() -> pd.DataFrame:
    global _AL
    if _AL is not None:
        return _AL.copy()

    if model_available() and _db.count_alerts() == 0:
        log.info("No alerts in DB — seeding from transactions")
        alerts_df = _build_alerts(get_transactions())
        _db.insert_alerts(alerts_df.to_dict("records"))
        log.info("Seeded %d alerts into database", len(alerts_df))

    if _db.count_alerts() > 0:
        _AL = pd.DataFrame(_db.get_alerts(limit=5000))
        log.info("Loaded %d alerts from database", len(_AL))
    else:
        _AL = _build_alerts(get_transactions())
        log.info("Generated %d alerts (mock mode)", len(_AL))

    return _AL.copy()


def update_alert(alert_id: str, updates: dict) -> bool:
    global _AL
    result = _db.update_alert(alert_id, updates)
    if result:
        _AL = None
    return result


def get_alert_stats() -> dict:
    return _db.get_stats()
