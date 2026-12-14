"""Authentification reelle du dashboard FraudScore.

Reutilise les primitives de src/api/security.py (hachage bcrypt, sessions avec
timeout idle/absolu, protection brute force, sanitisation) pour proteger les
pages Streamlit.

Les comptes sont persistes en base (src/db/user_store.py) et leurs mots de
passe amorces depuis .env, ignore par git : aucun secret dans le depot.
"""

from __future__ import annotations

import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
import streamlit as st

# Meme pattern que utils/data_provider.py : la racine du projet doit etre dans
# sys.path pour pouvoir importer le package src.
_BASE = Path(__file__).resolve().parent.parent.parent
if str(_BASE) not in sys.path:
    sys.path.insert(0, str(_BASE))

from src.api.security import (  # noqa: E402
    SESSION_ABSOLUTE_TIMEOUT,
    SESSION_IDLE_TIMEOUT,
    cleanup_expired_sessions,
    create_session,
    destroy_session,
    audit,
    validate_session,
)

# ── Cles de session_state ──
_K_SID = "auth_session_id"
_K_USER = "auth_username"
_K_ROLE = "auth_role"
_K_LOGIN_AT = "auth_login_at"
_K_LAST = "auth_last_activity"
_K_FP = "auth_fingerprint"
_K_MSG = "auth_notice"
_K_REFUS = "auth_refus"

_K_ACCT = "auth_account"
_K_ANALYST = "auth_analyst_name"
_K_TOKEN = "auth_api_token"
_K_REFRESH = "auth_api_refresh"
_AUTH_KEYS = (_K_SID, _K_USER, _K_ROLE, _K_LOGIN_AT, _K_LAST, _K_ACCT, _K_ANALYST,
              _K_TOKEN, _K_REFRESH)

ROLE_LABELS = {
    "admin": "Administrateur",
    "analyst": "Analyste fraude",
    "client": "Client",
}

# Valeurs de repli : Streamlit execute le script cote serveur, st.context n'est
# pas garanti presente a chaque rerun (callbacks, fragments). Or
# validate_session() compare le hash du user-agent a chaque rerun : si la valeur
# change, la session est invalidee a tort. On resout le fingerprint UNE fois et
# on le memorise dans st.session_state pour qu'il reste identique entre
# create_session() et tous les validate_session() suivants.
_FALLBACK_IP = "127.0.0.1"
_FALLBACK_UA = "streamlit-dashboard"



def _fingerprint() -> tuple[str, str]:
    """Retourne (ip, user_agent) stable pour toute la session navigateur."""
    cached = st.session_state.get(_K_FP)
    if cached:
        return cached

    ip, ua = _FALLBACK_IP, _FALLBACK_UA
    try:
        ctx = st.context
        headers = getattr(ctx, "headers", None) or {}
        ua = headers.get("user-agent") or _FALLBACK_UA
        ip = getattr(ctx, "ip_address", None) or _FALLBACK_IP
    except Exception:  # pragma: no cover - contexte absent hors rerun normal
        pass

    fp = (str(ip), str(ua))
    st.session_state[_K_FP] = fp
    return fp


def _clear_auth_state() -> None:
    for key in _AUTH_KEYS:
        st.session_state.pop(key, None)


# ═══════════════════════════════════════════════════════════
#  API publique
# ═══════════════════════════════════════════════════════════

def current_user() -> dict | None:
    """Utilisateur connecte : username, role, heure de connexion, derniere activite."""
    if not st.session_state.get(_K_SID):
        return None
    username = st.session_state.get(_K_USER, "")
    role = st.session_state.get(_K_ROLE, "analyst")
    return {
        "username": username,
        "role": role,
        "role_label": ROLE_LABELS.get(role, role.capitalize()),
        "initials": (username[:2] or "??").upper(),
        "account": st.session_state.get(_K_ACCT, ""),
        "analyst_name": st.session_state.get(_K_ANALYST, ""),
        "login_at": st.session_state.get(_K_LOGIN_AT, 0.0),
        "last_activity": st.session_state.get(_K_LAST, 0.0),
    }


def logout(notice: str | None = None) -> None:
    """Detruit la session serveur, nettoie st.session_state et relance la page."""
    sid = st.session_state.get(_K_SID)
    if sid:
        # La deconnexion depuis le dashboard n'etait pas tracee, alors que celle
        # passant par l'API l'etait : le journal etait donc incomplet.
        ip, _ = _fingerprint()
        audit("deconnexion", acteur=st.session_state.get(_K_USER, ""), ip=ip,
              details={"origine": "dashboard"})
        destroy_session(sid)
    _clear_auth_state()
    if notice:
        st.session_state[_K_MSG] = notice
    st.rerun()


API_URL = os.getenv("FRAUDSCORE_API_URL", "http://localhost:8010")


def _consume_handoff() -> None:
    """Reprend une session ouverte dans le front React.

    Le front redirige vers ?t=<jeton>. Le jeton est a usage unique et valable
    60 s ; il est consomme cote serveur puis retire de l'URL, afin de ne pas
    rester dans l'historique du navigateur.
    """
    token = st.query_params.get("t")
    if not token or st.session_state.get(_K_SID):
        return

    try:
        http = requests.Session()
        csrf = http.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]
        resp = http.post(
            f"{API_URL}/api/auth/handoff/consume",
            json={"token": token},
            headers={"X-CSRF-Token": csrf},
            timeout=5,
        )
    except requests.RequestException:
        st.query_params.clear()
        st.session_state[_K_MSG] = "API injoignable : merci de vous reconnecter."
        return

    st.query_params.clear()
    if resp.status_code != 200:
        st.session_state[_K_MSG] = "Lien de connexion expire : merci de vous reconnecter."
        return

    data = resp.json()
    ip, ua = _fingerprint()
    st.session_state[_K_SID] = create_session(data["username"], ip, ua)
    st.session_state[_K_USER] = data["username"]
    st.session_state[_K_ROLE] = data["role"]
    st.session_state[_K_ACCT] = data.get("account", "")
    st.session_state[_K_ANALYST] = data.get("analyst_name", "")
    st.session_state[_K_TOKEN] = data.get("access_token", "")
    st.session_state[_K_REFRESH] = data.get("refresh_token", "")
    st.session_state[_K_LOGIN_AT] = time.time()
    st.session_state[_K_LAST] = time.time()


def require_auth(role: str | tuple[str, ...] | None = None,
                 page: str | None = None) -> dict:
    """A appeler au debut de chaque page, avant tout chargement de donnees.

    Revalide la session existante (idle 30 min / absolu 8 h). Si aucune session
    valide, affiche le formulaire de connexion puis arrete le script.

    `role` restreint la page a ce role (ou a ces roles). Le controle est fait ici
    et pas seulement
    en masquant le lien dans la sidebar : sans cela un analyste atteindrait la
    page en tapant son URL directement.
    """
    _consume_handoff()

    sid = st.session_state.get(_K_SID)
    if sid:
        ip, ua = _fingerprint()
        session = validate_session(sid, ip, ua)
        if session:
            st.session_state[_K_LAST] = session["last_activity"]
            cleanup_expired_sessions()
            user = current_user()
            if page:
                # Les roles admis viennent de src/api/authz.py, partage avec
                # l'API : une page inconnue y est fermee par defaut.
                from src.api.authz import roles_autorises
                allowed = roles_autorises(page)
            else:
                allowed = (role,) if isinstance(role, str) else role
            if allowed and user["role"] not in allowed:
                _deny(user, allowed)
            refus = st.session_state.pop(_K_REFUS, None)
            if refus:
                st.warning(refus, icon=":material/block:")
            return user
        # Session expiree ou invalidee cote serveur
        _clear_auth_state()
        st.session_state[_K_MSG] = (
            "Session expiree (inactivite de plus de "
            f"{SESSION_IDLE_TIMEOUT // 60} min ou duree maximale de "
            f"{SESSION_ABSOLUTE_TIMEOUT // 3600} h atteinte). Merci de vous reconnecter."
        )

    _rediriger_vers_connexion()
    st.stop()


def _deny(user: dict, needed: tuple[str, ...]) -> None:
    """Page reservee a un autre role.

    On redirige vers l'accueil du role plutot que d'afficher un cul-de-sac : le
    cas le plus frequent est une connexion depuis l'URL d'une page restreinte,
    ou l'utilisateur se retrouverait bloque sur un ecran d'erreur. Le motif du
    refus est reporte et affiche sur la page d'accueil.
    """
    labels = " ou ".join(ROLE_LABELS.get(r, r) for r in needed)
    st.session_state[_K_REFUS] = (
        f"Acces refuse : cette page est reservee au role {labels}. "
        f"Vous etes connecte en tant que {user['username']} ({user['role_label']})."
    )
    st.switch_page("app.py")


# ═══════════════════════════════════════════════════════════
#  Formulaire de connexion
# ═══════════════════════════════════════════════════════════

REACT_URL = os.getenv("FRAUDSCORE_REACT_URL", "http://localhost:5173")


def _rediriger_vers_connexion() -> None:
    """Renvoie vers l'ecran de connexion React.

    Le dashboard portait son propre formulaire, ce qui obligeait a maintenir
    deux ecrans de connexion identiques. L'authentification est desormais
    assuree par React seul ; Streamlit s'y rabat quand aucune session n'est
    valide (rechargement de page, session expiree).
    """
    notice = st.session_state.pop(_K_MSG, "")
    message = notice or "Votre session n&rsquo;est plus valide."

    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"] { display: none !important; }
        [data-testid="stMainBlockContainer"] { max-width: 520px; padding-top: 12vh; }
        .redir { text-align:center; font-family:'Inter',system-ui,sans-serif; }
        .redir-logo { width:58px; height:58px; border-radius:16px; margin:0 auto 14px;
                      background:linear-gradient(135deg,#d4b050 0%,#b8942e 55%,#9a7a1c 100%);
                      display:flex; align-items:center; justify-content:center;
                      box-shadow:0 4px 14px rgba(201,168,76,0.35); }
        .redir-nom { font-size:27px; font-weight:800; color:#1a1a1a; letter-spacing:-0.6px; }
        .redir-nom em { font-style:normal; color:#b8942e; }
        .redir-txt { font-size:13px; color:#6b6560; margin-top:14px; }
        a[data-testid="stBaseLinkButton-primary"] {
            background:linear-gradient(135deg,#d4b050,#b8942e) !important;
            border:none !important; border-radius:10px !important;
            min-height:42px; box-shadow:0 2px 8px rgba(201,168,76,0.28) !important;
        }
        a[data-testid="stBaseLinkButton-primary"] :is(p,span,div) {
            color:#fff !important; font-weight:700 !important; font-size:14px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    html_logo = (
        '<div class="redir"><div class="redir-logo">'
        '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#fff"'
        ' stroke-width="1.9" stroke-linecap="round">'
        '<path d="M5.64 18.36A9 9 0 1 1 18.36 18.36" opacity=".5"/>'
        '<circle cx="18.36" cy="18.36" r="1.7" fill="#fff" stroke="none"/>'
        '<path d="M15.1 8.6c0-1.5-1.4-2.3-3.1-2.3s-3.1.8-3.1 2.2c0 3 6.4 1.9 6.4 5'
        ' 0 1.5-1.5 2.3-3.3 2.3s-3.2-.8-3.2-2.2" stroke-width="2.2"/></svg></div>'
        '<div class="redir-nom">Fraud<em>Score</em></div>'
        f'<div class="redir-txt">{message}<br>'
        'Authentification sur l&rsquo;ecran de connexion FraudScore.</div></div>'
    )
    st.markdown(html_logo, unsafe_allow_html=True)

    # Streamlit execute ses composants dans une iframe en bac a sable, sans
    # droit de navigation : une redirection automatique y est bloquee. On
    # presente donc un bouton, qui a l'avantage d'etre toujours fiable.
    gauche, centre, droite = st.columns([1, 1.1, 1])
    with centre:
        st.link_button("Aller a la page de connexion", REACT_URL,
                       icon=":material/login:", width="stretch", type="primary")


def fmt_time(ts: float) -> str:
    """Horodatage court (HH:MM) pour l'affichage sidebar."""
    if not ts:
        return "--:--"
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def api_token() -> str:
    """Jeton porte a chaque appel a l'API par data_provider.

    Il provient desormais exclusivement de la remise de session : le dashboard
    n'authentifie plus personne lui-meme.
    """
    return st.session_state.get(_K_TOKEN, "")


def refresh_api_token() -> str:
    """Echange le jeton de rafraichissement contre une nouvelle paire.

    Appele par data_provider sur un 401. L'API fait tourner le jeton de
    rafraichissement (l'ancien est revoque) : les deux jetons sont donc
    remplaces. Renvoie le nouveau jeton d'acces, ou "" en cas d'echec.
    """
    jeton = st.session_state.get(_K_REFRESH, "")
    if not jeton:
        return ""
    try:
        http = requests.Session()
        csrf = http.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]
        resp = http.post(
            f"{API_URL}/api/auth/refresh",
            json={"refresh_token": jeton},
            headers={"X-CSRF-Token": csrf},
            timeout=5,
        )
    except requests.RequestException:
        return ""
    if resp.status_code != 200:
        return ""
    data = resp.json()
    st.session_state[_K_TOKEN] = data["access_token"]
    st.session_state[_K_REFRESH] = data["refresh_token"]
    return data["access_token"]
