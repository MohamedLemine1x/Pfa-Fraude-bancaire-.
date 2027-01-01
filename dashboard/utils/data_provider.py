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


def texte(valeur) -> str:
    """Champ texte d'une alerte, vide s'il manque.

    Les alertes arrivent de l'API en DataFrame : depuis pandas 3, un champ NULL
    (analyste non assigne, commentaire absent) y vaut NaN, qui est "vrai" :
    `valeur or ""` renvoyait donc NaN au lieu d'une chaine.
    """
    return "" if valeur is None or valeur != valeur else str(valeur)
RISK_BG = {"ELEVE": "#fde8e8", "MODERE": "#fdf8ef", "FAIBLE": "#f0f9f1"}


def model_available() -> bool:
    return _MODEL_PATH.exists() and _SAMPLE_PATH.exists()



API_URL = os.getenv("FRAUDSCORE_API_URL", "http://localhost:8010")


class JetonExpire(Exception):
    """L'API a repondu 401 : le jeton d'acces a expire ou a ete revoque."""


def _appel(chemin: str, jeton: str) -> dict:
    r = requests.get(f"{API_URL}{chemin}",
                     headers={"Authorization": f"Bearer {jeton}"}, timeout=30)
    if r.status_code == 401:
        # Exception dediee plutot que raise_for_status() : l'appelant sait ainsi
        # qu'un renouvellement suffit. st.cache_data ne met pas d'exception en
        # cache, l'appel suivant repartira donc bien vers l'API.
        raise JetonExpire(chemin)
    r.raise_for_status()
    return r.json()


def _avec_renouvellement(appel):
    """Execute `appel(role, compte, jeton)`, en renouvelant le jeton une fois.

    Le jeton d'acces expire au bout de 15 minutes alors qu'une session de
    travail dure bien davantage. Sur un 401, on l'echange contre un nouveau via
    le jeton de rafraichissement, puis on rejoue la requete une seule fois. Si
    le renouvellement echoue, la session est close proprement plutot que de
    laisser la page tomber en erreur.
    """
    from utils.auth import logout, refresh_api_token

    role, compte, jeton = _contexte()
    try:
        return appel(role, compte, jeton)
    except JetonExpire:
        nouveau = refresh_api_token()
        if not nouveau:
            logout("Votre session a expiré. Merci de vous reconnecter.")
        return appel(role, compte, nouveau)


def _ecriture_csrf() -> requests.Session:
    """Session HTTP portant le cookie et l'en-tete CSRF.

    Le middleware CSRF de l'API rejette toute ecriture sans ce double jeton.
    Le dashboard l'omettait : ses PATCH recevaient un 403, si bien que ni la
    reponse du client ni les decisions de l'analyste n'atteignaient la base.
    """
    http = requests.Session()
    csrf = http.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]
    http.headers["X-CSRF-Token"] = csrf
    return http


@st.cache_data(ttl=120, show_spinner=False)
def _transactions_api(role: str, compte: str, _jeton: str) -> pd.DataFrame:
    """Cache par (role, compte) : deux roles ne partagent jamais un cache.

    Le jeton est prefixe d'un underscore pour que Streamlit ne l'inclue pas
    dans la cle de cache — sinon chaque reconnexion invaliderait tout.
    """
    d = _appel("/api/transactions?limit=20000", _jeton)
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
    d = _appel("/api/alerts?limit=5000", _jeton)
    return pd.DataFrame(d["alerts"])


def _sans_perimetre_nominatif(role: str) -> bool:
    """Le role n'a-t-il aucun dossier a instruire ?

    L'API refuse les lignes nominatives a l'administrateur (403). On s'arrete
    ici plutot que de provoquer ce refus a chaque rendu : l'ecran qui en a
    besoin passe par get_alert_stats(), qui ne rend que des agregats.
    """
    from src.api.authz import peut_voir_donnees_globales

    return not peut_voir_donnees_globales(role) and role != "client"


def _contexte() -> tuple[str, str, str]:
    from utils.auth import api_token, current_user

    u = current_user() or {}
    return u.get("role", ""), u.get("account", ""), api_token()


def get_transactions() -> pd.DataFrame:
    """Transactions du perimetre de l'utilisateur, servies par l'API.

    Le dashboard ne lit plus les fichiers directement : l'autorisation est
    appliquee une seule fois, cote serveur (section 14.12 du rapport).
    """
    role, _, jeton = _contexte()
    if not jeton or _sans_perimetre_nominatif(role):
        return pd.DataFrame()
    return _avec_renouvellement(_transactions_api)


def get_alerts() -> pd.DataFrame:
    role, _, jeton = _contexte()
    if not jeton or _sans_perimetre_nominatif(role):
        return pd.DataFrame()
    return _avec_renouvellement(_alertes_api)


def champs_modifies(ligne, saisie: dict) -> dict:
    """Champs d'un formulaire dont la valeur differe de celle de l'alerte.

    Le formulaire de la page Alertes renvoyait tous ses champs, y compris
    l'analyste affiche : l'API y voyait une reaffectation et refusait tout
    l'enregistrement, si bien qu'un analyste ne pouvait pas commenter le
    dossier d'un collegue.
    """
    return {k: v for k, v in saisie.items()
            if texte(v).strip() != texte(ligne.get(k)).strip()}


def _motif_refus(r: requests.Response) -> str:
    """Motif lisible d'un refus de l'API, erreurs de validation comprises."""
    try:
        detail = r.json().get("detail", "")
    except ValueError:
        detail = ""
    if isinstance(detail, list):  # erreurs de validation (422)
        detail = "; ".join(str(d.get("msg", d)) if isinstance(d, dict) else str(d)
                           for d in detail)
    return str(detail or f"code {r.status_code}")


def update_alert(alert_id: str, updates: dict) -> bool:
    """Mise a jour via l'API : elle seule decide si l'appelant en a le droit."""
    return modifier_alerte(alert_id, updates)[0]


def modifier_alerte(alert_id: str, updates: dict) -> tuple[bool, str]:
    """Comme update_alert, avec le motif du refus a afficher a l'utilisateur.

    La page Alertes n'affichait que "refusee par l'API" : l'analyste ne savait
    pas si le dossier etait conteste, reserve au responsable ou mal saisi.
    """
    if not _contexte()[2]:
        return False, "session sans jeton d'accès, reconnectez-vous"

    def _patch(role: str, compte: str, jeton: str) -> requests.Response:
        r = _ecriture_csrf().patch(f"{API_URL}/api/alerts/{alert_id}", json=updates,
                                   headers={"Authorization": f"Bearer {jeton}"}, timeout=15)
        if r.status_code == 401:
            raise JetonExpire(f"/api/alerts/{alert_id}")
        return r

    try:
        r = _avec_renouvellement(_patch)
    except requests.RequestException as e:
        log.warning("API injoignable pour %s : %s", alert_id, e)
        return False, "API injoignable"
    if r.status_code == 200:
        _alertes_api.clear()
        return True, ""
    motif = _motif_refus(r)
    log.warning("Mise à jour refusée (%s) pour %s : %s", r.status_code, alert_id, motif)
    return False, motif


@st.cache_data(ttl=30, show_spinner=False)
def _accuses_api(role: str, compte: str, _jeton: str) -> set[str]:
    return set(_appel("/api/notifications/reads", _jeton).get("lues", []))


def get_notifications_lues() -> set[str]:
    """Notifications deja lues par l'utilisateur, selon l'API.

    L'etat de lecture etait conserve dans st.session_state : il disparaissait
    au moindre rechargement de page. Il est desormais persiste en base, par
    compte, et c'est l'API qui en decide le perimetre.
    """
    if not _contexte()[2]:
        return set()
    try:
        return _avec_renouvellement(_accuses_api)
    except requests.RequestException as e:
        # L'API injoignable ne doit pas vider la cloche : on considere tout
        # comme non lu plutot que de faire tomber la page.
        log.warning("Accusés de lecture indisponibles : %s", e)
        return set()


def marquer_notifications(lues: dict[str, str] | None = None,
                          non_lues: list[str] | None = None) -> bool:
    """Enregistre des accuses de lecture. `lues` associe notif_key -> alert_id."""
    if not _contexte()[2] or not (lues or non_lues):
        return False
    corps = {"lues": lues or {}, "non_lues": non_lues or []}

    def _post(role: str, compte: str, jeton: str) -> requests.Response:
        r = _ecriture_csrf().post(f"{API_URL}/api/notifications/reads", json=corps,
                                  headers={"Authorization": f"Bearer {jeton}"}, timeout=15)
        if r.status_code == 401:
            raise JetonExpire("/api/notifications/reads")
        return r

    try:
        r = _avec_renouvellement(_post)
    except requests.RequestException as e:
        log.warning("API injoignable pour les accusés de lecture : %s", e)
        return False
    if r.status_code == 200:
        _accuses_api.clear()
        return True
    log.warning("Accusés de lecture refusés (%s)", r.status_code)
    return False


def get_alert_stats() -> dict:
    """Statistiques servies par l'API, donc deja restreintes au perimetre."""
    if not _contexte()[2]:
        return {}
    return _avec_renouvellement(lambda role, compte, jeton: _appel("/api/stats", jeton))
