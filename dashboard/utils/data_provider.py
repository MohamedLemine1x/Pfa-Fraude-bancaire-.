"""Provide transaction and alert data to the dashboard.

If a trained model and processed sample exist, serve real scored data.
Otherwise fall back to mock_data for demo mode.
Alerts are persisted in SQLite so they survive Streamlit refreshes.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

_BASE = Path(__file__).resolve().parent.parent.parent
_MODELS_DIR = _BASE / "models"
_PROCESSED_DIR = _BASE / "data" / "processed"
_SAMPLE_PATH = _PROCESSED_DIR / "dashboard_sample.parquet"
_MODEL_PATH = _MODELS_DIR / "best_model.joblib"

sys.path.insert(0, str(_BASE))
from src.db.database import AlertDatabase

_db = AlertDatabase(_BASE / "data" / "alerts.db")


RISK_COLOR = {"ELEVE": "#ef4444", "MODERE": "#f59e0b", "FAIBLE": "#22c55e"}
RISK_BG = {"ELEVE": "#fef2f2", "MODERE": "#fffbeb", "FAIBLE": "#f0fdf4"}


def model_available() -> bool:
    return _MODEL_PATH.exists() and _SAMPLE_PATH.exists()


_TX: pd.DataFrame | None = None
_AL: pd.DataFrame | None = None


def _load_real_data() -> pd.DataFrame:
    df = pd.read_parquet(_SAMPLE_PATH)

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

    return df[expected].copy()


def _build_alerts(df: pd.DataFrame) -> pd.DataFrame:
    suspicious = df[df["risk_level"].isin(["ELEVE", "MODERE"])].copy()
    statuses = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
    weights = [0.45, 0.25, 0.20, 0.10]
    rng = np.random.default_rng(42)

    rows = []
    for i, (_, tx) in enumerate(suspicious.iterrows()):
        rows.append({
            "alert_id": f"ALT-{1000 + i}",
            "tx_id": tx["id"],
            "risk_level": tx["risk_level"],
            "amount": tx["amount"],
            "nameOrig": tx["nameOrig"],
            "nameDest": tx["nameDest"],
            "ml_score": tx["ml_score"],
            "type": tx["type"],
            "step": tx["step"],
            "timestamp": tx["timestamp"],
            "status": rng.choice(statuses, p=[w / sum(weights) for w in weights]),
            "analyst": rng.choice(["A.Benali", "S.Ould", "F.Mansouri", None]),
            "comment": "",
        })
    return pd.DataFrame(rows)


def get_transactions() -> pd.DataFrame:
    global _TX
    if _TX is None:
        if model_available():
            _TX = _load_real_data()
        else:
            from utils.mock_data import generate_transactions
            _TX = generate_transactions(400)
    return _TX.copy()


def get_alerts() -> pd.DataFrame:
    global _AL
    if _AL is not None:
        return _AL.copy()

    if model_available() and _db.count_alerts() == 0:
        alerts_df = _build_alerts(get_transactions())
        _db.insert_alerts(alerts_df.to_dict("records"))

    if _db.count_alerts() > 0:
        _AL = pd.DataFrame(_db.get_alerts(limit=5000))
    else:
        _AL = _build_alerts(get_transactions())

    return _AL.copy()


def update_alert(alert_id: str, updates: dict) -> bool:
    global _AL
    result = _db.update_alert(alert_id, updates)
    if result:
        _AL = None
    return result


def get_alert_stats() -> dict:
    return _db.get_stats()
