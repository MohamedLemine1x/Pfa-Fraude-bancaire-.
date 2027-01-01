"""Authentification reelle du dashboard FraudScore.

Reutilise les primitives de src/api/security.py (hachage bcrypt, sessions avec
timeout idle/absolu, protection brute force, sanitisation) pour proteger les
pages Streamlit.

Les comptes sont persistes en base (src/db/user_store.py) et leurs mots de
passe amorces depuis .env, ignore par git : aucun secret dans le depot.
"""

from __future__ import annotations

import os
import logging
import re
import sys
import time
from datetime import datetime
# L'URL est interpolee dans un attribut HTML : elle est echappee, meme si elle
# ne vient que de notre propre configuration et d'un chemin de page connu.
from html import escape
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st

log = logging.getLogger(__name__)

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
# Marque une sortie voulue : la reconnexion repart alors de l'accueil, et non
# de la page quittee. Hors de _AUTH_KEYS, pour survivre a _clear_auth_state.
_K_SORTIE = "auth_sortie_voulue"

_K_ACCT = "auth_account"
_K_ANALYST = "auth_analyst_name"
_K_TOKEN = "auth_api_token"
_K_REFRESH = "auth_api_refresh"
_AUTH_KEYS = (_K_SID, _K_USER, _K_ROLE, _K_LOGIN_AT, _K_LAST, _K_ACCT, _K_ANALYST,
              _K_TOKEN, _K_REFRESH)

ROLE_LABELS = {
    "admin": "Administrateur",
    "responsable": "Responsable cellule fraude",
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
    # Les jetons API remis au dashboard survivaient a la deconnexion : seule la
    # session Streamlit etait detruite, et le jeton de rafraichissement restait
    # utilisable 24 h. On les revoque cote serveur avant d'oublier.
    _revoquer_jetons_api()
    sid = st.session_state.get(_K_SID)
    if sid:
        # La deconnexion depuis le dashboard n'etait pas tracee, alors que celle
        # passant par l'API l'etait : le journal etait donc incomplet.
        ip, _ = _fingerprint()
        audit("deconnexion", acteur=st.session_state.get(_K_USER, ""), ip=ip,
              details={"origine": "dashboard"})
        destroy_session(sid)
    _clear_auth_state()
    # Se deconnecter est un depart volontaire : ramener ensuite l'utilisateur
    # sur la page qu'il vient de quitter n'a pas de sens, et ferait atterrir
    # un collegue qui se connecte ensuite sur l'ecran du precedent.
    st.session_state[_K_SORTIE] = True
    if notice:
        st.session_state[_K_MSG] = notice
    st.rerun()


API_URL = os.getenv("FRAUDSCORE_API_URL", "http://localhost:8010")


def _revoquer_jetons_api() -> None:
    """Deconnexion cote API : jeton d'acces et jetons de rafraichissement du compte.

    Un jeton d'acces expire est d'abord renouvele, faute de quoi l'API refuserait
    la deconnexion elle-meme. Une API injoignable n'empeche pas de se deconnecter
    du dashboard : l'echec est seulement trace.
    """
    jeton = st.session_state.get(_K_TOKEN, "")
    for _ in range(2):
        if not jeton:
            return
        try:
            http = requests.Session()
            csrf = http.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]
            r = http.post(f"{API_URL}/api/auth/logout", timeout=5,
                          headers={"X-CSRF-Token": csrf, "Authorization": f"Bearer {jeton}"})
        except (requests.RequestException, ValueError, KeyError) as e:
            log.warning("Déconnexion API impossible : %s", e)
            return
        if r.status_code != 401:
            return
        jeton = refresh_api_token()


def _nettoyer_url_jeton() -> None:
    """Retire `?t=` de l'URL en remplacant l'entree d'historique courante.

    `st.query_params.clear()` **empile** une entree au lieu de remplacer la
    courante. L'historique contenait donc deux entrees pointant sur la meme
    page : `/?t=<jeton>` puis `/`. Le premier appui sur le bouton Retour du
    navigateur ne faisait alors rien de visible — il revenait sur l'URL du
    jeton, qui affiche exactement le meme ecran. Le bouton paraissait casse.

    `history.replaceState` reecrit l'entree courante sans en creer : le jeton
    disparait de l'URL, et Retour sort du dashboard comme attendu. Le script
    s'execute dans une iframe de composant, d'ou `window.parent`.
    """
    import streamlit.components.v1 as components

    # Le conteneur est sorti du flux par GLOBAL_CSS (.st-key-url-sans-jeton) :
    # meme a hauteur nulle il compte pour un enfant du bloc vertical et
    # decalait le titre de 16 px au premier chargement. La regle vit dans la
    # feuille globale et non ici, car un st.markdown ajouterait lui aussi un
    # enfant au flux. `display:none` empecherait l'iframe d'executer le script.
    with st.container(key="url-sans-jeton"):
        components.html(
            """
            <script>
            const u = new URL(window.parent.location.href);
            if (u.searchParams.has('t')) {
                u.searchParams.delete('t');
                window.parent.history.replaceState(null, '', u.toString());
            }
            </script>
            """,
            height=0,
        )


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
        _nettoyer_url_jeton()
        st.session_state[_K_MSG] = "API injoignable : merci de vous reconnecter."
        return

    _nettoyer_url_jeton()
    if resp.status_code != 200:
        st.session_state[_K_MSG] = "Lien de connexion expiré : merci de vous reconnecter."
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
            "Session expirée (inactivité de plus de "
            f"{SESSION_IDLE_TIMEOUT // 60} min ou durée maximale de "
            f"{SESSION_ABSOLUTE_TIMEOUT // 3600} h atteinte). Merci de vous reconnecter."
        )

    _rediriger_vers_connexion(page)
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
        f"Accès refusé : cette page est réservée au rôle {labels}. "
        f"Vous êtes connecté en tant que {user['username']} ({user['role_label']})."
    )
    st.switch_page("app.py")


# ═══════════════════════════════════════════════════════════
#  Formulaire de connexion
# ═══════════════════════════════════════════════════════════

REACT_URL = os.getenv("FRAUDSCORE_REACT_URL", "http://localhost:5173")


def chemin_page(page: str | None) -> str:
    """Chemin URL Streamlit d'une page, deduit de son nom de fichier.

    Streamlit retire le prefixe numerique : `9_IA_Metrics.py` est servi sur
    `/IA_Metrics`. On le reconstruit ici plutot que de lire l'URL courante, qui
    n'est pas accessible de maniere stable cote serveur.
    """
    if not page or page == "app":
        return "/"
    return "/" + re.sub(r"^\d+_", "", page)


def libelle_page(page: str | None) -> str:
    """Nom lisible d'une page, pour l'annoncer a l'utilisateur."""
    if not page or page == "app":
        return "Tableau de bord"
    return re.sub(r"^\d+_", "", page).replace("_", " ")


def url_connexion_react(retour: str) -> str:
    """URL de l'ecran de connexion React, portant la page de retour.

    Depuis l'accueil — ou apres une deconnexion voulue — aucun parametre n'est
    ajoute : l'URL reste propre et React repart de la racine.
    """
    if not retour or retour == "/":
        return REACT_URL
    return f"{REACT_URL}/?retour={quote(retour, safe='/')}"


def _rediriger_vers_connexion(page: str | None = None) -> None:
    """Renvoie vers l'ecran de connexion React.

    Le dashboard portait son propre formulaire, ce qui obligeait a maintenir
    deux ecrans de connexion identiques. L'authentification est desormais
    assuree par React seul ; Streamlit s'y rabat quand aucune session n'est
    valide (rechargement de page, session expiree).

    La page d'origine est transmise a React en parametre `retour`, pour y
    ramener l'utilisateur apres sa reconnexion. Sans cela, recharger
    `/IA_Metrics` renvoyait toujours sur le tableau de bord, et il fallait
    renaviguer a la main.
    """
    notice = st.session_state.pop(_K_MSG, "")
    message = notice or "Votre session n&rsquo;est plus valide."
    sortie_voulue = st.session_state.pop(_K_SORTIE, False)
    retour = "/" if sortie_voulue else chemin_page(page)
    url_connexion = url_connexion_react(retour)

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
        .redir-retour { text-align:center; font-size:12px; color:#9a938b; margin-top:10px; }
        .redir-retour b { color:#6b6560; font-weight:700; }
        .redir-bouton {
            display:flex; align-items:center; justify-content:center; gap:7px;
            background:linear-gradient(135deg,#d4b050,#b8942e);
            border-radius:10px; min-height:42px; text-decoration:none;
            box-shadow:0 2px 8px rgba(201,168,76,0.28);
            color:#fff; font-weight:700; font-size:14px;
            font-family:'Inter',system-ui,sans-serif;
        }
        .redir-bouton:hover { filter:brightness(1.06); text-decoration:none; }
        .redir-bouton:visited, .redir-bouton:active { color:#fff; }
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
        'Reconnectez-vous pour reprendre votre travail.</div></div>'
    )
    st.markdown(html_logo, unsafe_allow_html=True)

    # Streamlit execute ses composants dans une iframe en bac a sable, sans
    # droit de navigation : une redirection automatique y est bloquee. On
    # presente donc un bouton, qui a l'avantage d'etre toujours fiable.
    gauche, centre, droite = st.columns([0.9, 1.4, 0.9])
    with centre:
        # Ancre brute, et non `st.link_button` : **celui-ci ouvre toujours un
        # nouvel onglet**, sa documentation le dit en toutes lettres (« a new
        # tab will be opened [...] This will create a new session »). Apres une
        # deconnexion, l'utilisateur se retrouvait donc avec deux onglets : le
        # nouveau sur React, et l'ancien reste sur le dashboard, dont la session
        # Streamlit continue d'occuper une connexion et son etat cote serveur
        # tant que l'onglet n'est pas ferme a la main.
        #
        # Une ancre posee par `st.markdown` vit dans le document principal et
        # non dans une iframe de composant, mais la retirer du bouton ne suffit
        # pas : le composant React qui rend les liens du markdown impose
        # `target: cible || "_blank"`, donc une ancre sans cible repart elle
        # aussi dans un nouvel onglet. Il faut une cible explicite, que ce
        # `||` conserve telle quelle. D'ou `target="_self"`, verifie par un
        # clic reel dans un navigateur (voir rapport, section 44).
        st.markdown(
            f'<a class="redir-bouton" target="_self"'
            f' href="{escape(url_connexion, quote=True)}">'
            '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="#fff"'
            ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>'
            '<polyline points="10 17 15 12 10 7"/><line x1="15" y1="12" x2="3" y2="12"/>'
            '</svg>Se connecter</a>',
            unsafe_allow_html=True,
        )
        if retour != "/":
            # Annoncer la destination : l'utilisateur quitte le dashboard pour
            # un autre service, et doit savoir qu'il y reviendra au bon endroit.
            st.markdown(
                f'<div class="redir-retour">Vous serez ramené à '
                f'<b>{libelle_page(page)}</b></div>',
                unsafe_allow_html=True,
            )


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
