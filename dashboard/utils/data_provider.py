"""Acces aux donnees du dashboard, par l'API.

Le dashboard lisait auparavant le parquet et SQLite directement, ce qui
obligeait a redefinir le cloisonnement par role de son cote. Tout passe
desormais par FastAPI : l'autorisation est appliquee a un seul endroit, et le
dashboard ne voit que ce que l'API accepte de lui servir.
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
import requests
import streamlit as st

from src.logging_config import setup_logging

setup_logging()
log = logging.getLogger(__name__)

_MODELS_DIR = _BASE / "models"
_PROCESSED_DIR = _BASE / "data" / "processed"
_SAMPLE_PATH = _PROCESSED_DIR / "dashboard_sample.parquet"
_MODEL_PATH = _MODELS_DIR / "best_model.joblib"


RISK_COLOR = {"ELEVE": "#c53030", "MODERE": "#c9a84c", "FAIBLE": "#48bb78"}
RISK_BG = {"ELEVE": "#fde8e8", "MODERE": "#fdf8ef", "FAIBLE": "#f0f9f1"}


def model_available() -> bool:
    return _MODEL_PATH.exists() and _SAMPLE_PATH.exists()



API_URL = os.getenv("FRAUDSCORE_API_URL", "http://localhost:8010")


def _appel(chemin: str, jeton: str) -> dict:
    r = requests.get(f"{API_URL}{chemin}",
                     headers={"Authorization": f"Bearer {jeton}"}, timeout=30)
    r.raise_for_status()
    return r.json()


@st.cache_data(ttl=120, show_spinner=False)
def _transactions_api(role: str, compte: str, _jeton: str) -> pd.DataFrame:
    """Cache par (role, compte) : deux roles ne partagent jamais un cache.

    Le jeton est prefixe d'un underscore pour que Streamlit ne l'inclue pas
    dans la cle de cache — sinon chaque reconnexion invaliderait tout.
    """
    d = _appel("/transactions?limit=20000", _jeton)
    df = pd.DataFrame(d["transactions"])
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        for c in ["amount", "oldbalanceOrg", "newbalanceOrig",
                  "oldbalanceDest", "newbalanceDest", "ml_score"]:
            if c in df.columns:
                df[c] = df[c].astype("float64")
        df["step"] = df["step"].astype("int64")
        df["isFraud"] = df["isFraud"].astype("int64")
    return df


@st.cache_data(ttl=60, show_spinner=False)
def _alertes_api(role: str, compte: str, _jeton: str) -> pd.DataFrame:
    d = _appel("/alerts?limit=5000", _jeton)
    return pd.DataFrame(d["alerts"])


def _contexte() -> tuple[str, str, str]:
    from utils.auth import api_token, current_user

    u = current_user() or {}
    return u.get("role", ""), u.get("account", ""), api_token()


def get_transactions() -> pd.DataFrame:
    """Transactions du perimetre de l'utilisateur, servies par l'API.

    Le dashboard ne lit plus les fichiers directement : l'autorisation est
    appliquee une seule fois, cote serveur (section 14.12 du rapport).
    """
    role, compte, jeton = _contexte()
    if not jeton:
        return pd.DataFrame()
    return _transactions_api(role, compte, jeton)


def get_alerts() -> pd.DataFrame:
    role, compte, jeton = _contexte()
    if not jeton:
        return pd.DataFrame()
    return _alertes_api(role, compte, jeton)


def update_alert(alert_id: str, updates: dict) -> bool:
    """Mise a jour via l'API : elle seule decide si l'appelant en a le droit."""
    role, compte, jeton = _contexte()
    if not jeton:
        return False
    r = requests.patch(f"{API_URL}/alerts/{alert_id}", json=updates,
                       headers={"Authorization": f"Bearer {jeton}"}, timeout=15)
    if r.status_code == 200:
        _alertes_api.clear()
        return True
    log.warning("Mise a jour refusee (%s) pour %s", r.status_code, alert_id)
    return False


def get_alert_stats() -> dict:
    """Statistiques servies par l'API, donc deja restreintes au perimetre."""
    role, compte, jeton = _contexte()
    return _appel("/stats", jeton) if jeton else {}
