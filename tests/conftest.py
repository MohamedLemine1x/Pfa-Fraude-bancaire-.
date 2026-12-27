"""Configuration commune aux tests FraudScore."""

# Python 3.9 evalue les annotations a la definition : `str | None` y
# echouerait sans ce report.
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dashboard"))

API_URL = "http://localhost:8010"
STREAMLIT_URL = "http://localhost:8501"

def _mot_de_passe(user: str) -> str:
    """Lu depuis .env comme le fait l'application : aucun secret dans les tests."""
    from src.db.user_store import mot_de_passe_amorce

    return mot_de_passe_amorce(user)


# Valeurs d'amorcage de `.env`. Elles ne valent **que** pour un compte jamais
# reinitialise depuis l'interface : le registre est la seule reference. Ne s'en
# servir que pour verifier qu'aucune n'apparait dans le code source
# (`test_aucun_mot_de_passe_dans_le_code`), jamais pour se connecter.
COMPTES = {u: _mot_de_passe(u) for u in ("mohamed", "analyst", "client", "responsable")}


def _service_up(url: str) -> bool:
    import requests

    try:
        requests.get(url, timeout=2)
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def api_requise():
    """Skip si l'API ne tourne pas : pour les ecrans qui chargent des donnees.

    Les tests de refus n'en ont pas besoin, le controle d'acces ayant lieu
    avant tout chargement ; ils restent donc executes en integration continue.
    """
    if not _service_up(f"{API_URL}/health"):
        pytest.skip(f"API non demarree sur {API_URL}")


@pytest.fixture(scope="session")
def api():
    """Client authentifie contre l'application, portee en memoire.

    Ces tests interrogeaient un serveur lance a cote. Deux consequences, toutes
    deux constatees :

    1. **En integration continue, aucun service ne tourne** : les 87 tests
       concernes etaient ignores en silence, et le workflow restait vert en
       prouvant un quart de moins qu'il n'y paraissait.
    2. **Le serveur pouvait porter un autre code que les sources.** C'est arrive
       deux fois : un correctif etait verifie contre un processus demarre avant
       lui.

    `TestClient` porte l'application dans le processus de test : le code
    eprouve est toujours celui du depot, et rien n'a besoin d'etre demarre. Le
    gestionnaire de contexte declenche le cycle de vie (base, modele), sans quoi
    `/alerts` et `/stats` repondraient 500.

    Les tests qui eprouvent le *transport* lui-meme — preflight CORS reel,
    resolution IPv4/IPv6, API joignable — gardent un vrai serveur et la fixture
    `api_http` ci-dessous : TestClient n'ouvre aucune socket.
    """
    from fastapi.testclient import TestClient

    from src.api.main import app

    with TestClient(app, base_url="http://localhost") as http:
        yield _Client(http, prefixe="")


@pytest.fixture(scope="session")
def api_http():
    """Client contre un serveur reellement lance, ou skip. Pour les seuls tests
    de transport, que TestClient ne peut pas eprouver."""
    import requests

    if not _service_up(f"{API_URL}/health"):
        pytest.skip(f"API non demarree sur {API_URL}")
    with requests.Session() as s:
        yield _Client(s, prefixe=API_URL)


class _Client:
    """Meme surface pour les deux transports : `TestClient` et `requests`."""

    def __init__(self, http, prefixe: str) -> None:
        self.http = http
        self._prefixe = prefixe

    def _url(self, path: str) -> str:
        return f"{self._prefixe}{path}"

    def _csrf(self) -> str:
        return self.http.get(self._url("/api/csrf-token")).json()["csrf_token"]

    def post(self, path, json=None, token=None, methode="POST"):
        headers = {"X-CSRF-Token": self._csrf()}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return self.http.request(methode, self._url(path), json=json, headers=headers)

    def get(self, path, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return self.http.get(self._url(path), headers=headers)

    def jeton(self, user: str) -> str:
        """Jeton d'acces pour ce compte, sans passer par le mot de passe.

        Les tests d'autorisation eprouvent qui a le droit de quoi, pas la
        verification du mot de passe. Les faire dependre de `.env` les rendait
        solidaires d'un detail sans rapport : une reinitialisation faite depuis
        l'interface desynchronisait `.env` et **45 tests tombaient en 429**, le
        verrou anti-force brute s'ajoutant a l'echec initial (sections 29.4 et
        35.6). Le role vient du registre a chaque requete depuis la section
        27.2 : un jeton forge ici vaut exactement celui qu'une connexion
        rendrait.

        Les quelques tests qui eprouvent la connexion elle-meme appellent
        `login`, sur un compte jetable.
        """
        from src.api.security import _USERS, create_access_token

        compte = _USERS.get(user)
        assert compte, f"compte absent du registre : {user}"
        return create_access_token(user, compte["role"])

    def login(self, user: str, mot_de_passe: str) -> str:
        """Connexion reelle. Reservee aux tests qui eprouvent l'authentification.

        Le mot de passe est **exige** : il valait auparavant `COMPTES[user]`,
        c'est-a-dire la valeur de `.env`. Un compte reinitialise depuis
        l'interface faisait alors echouer la connexion, et cinq echecs
        verrouillaient le compte pour quinze minutes -- la suite se punissait
        elle-meme d'une divergence sans rapport. Les tests de connexion passent
        desormais par un compte jetable dont ils fixent le mot de passe.
        """
        r = self.post("/api/auth/login",
                      {"username": user, "password": mot_de_passe})
        assert r.status_code == 200, f"connexion {user} refusee : {r.status_code} {r.text}"
        return r.json()["access_token"]


def compte_du_registre(role: str, user: str) -> str:
    """Compte reel portant le jeton API d'une session de test.

    L'API verifie desormais que le compte du jeton existe et reste actif. Les
    tests nomment l'administrateur `admin`, le registre `mohamed` : le jeton est
    donc emis au nom du compte initial de ce role.
    """
    from src.db.user_store import PROFILS_INITIAUX

    if any(p["username"] == user for p in PROFILS_INITIAUX):
        return user
    return next(p["username"] for p in PROFILS_INITIAUX if p["role"] == role)


@pytest.fixture(scope="session")
def compte_connexion():
    """Compte jetable avec un mot de passe connu, pour eprouver la connexion.

    Les tests d'authentification se connectaient en `analyst`, avec le mot de
    passe lu dans `.env`. Une reinitialisation faite depuis l'interface — ce que
    l'application permet et que l'on a fait deux fois — desynchronisait les deux
    et rougissait la suite, pour une raison etrangere au code teste. Un compte
    cree et detruit par la session ne depend de rien.
    """
    import secrets

    from src.api.security import _users, hash_password

    nom = f"test_auth_{secrets.token_hex(4)}"
    mdp = f"MdpDeTest{secrets.token_hex(6)}"
    _users.create(nom, hash_password(mdp), "analyst", analyst_name="T.Test")
    try:
        yield nom, mdp
    finally:
        _users.delete(nom)
        from src.api.security import clear_login_attempts
        for ip in ("127.0.0.1", "::1", "localhost", "testclient"):
            clear_login_attempts(ip, nom)


@pytest.fixture
def session_streamlit():
    """Prepare un st.session_state authentifie pour AppTest."""
    from src.api.security import create_session, create_access_token

    def _make(at, role: str, user: str, account: str = ""):
        sid = create_session(user, "127.0.0.1", "streamlit-dashboard")
        for cle, valeur in {
            "auth_session_id": sid,
            "auth_username": user,
            "auth_role": role,
            "auth_account": account,
            "auth_login_at": time.time(),
            "auth_last_activity": time.time(),
            "auth_fingerprint": ("127.0.0.1", "streamlit-dashboard"),
            # Le dashboard lit ses donnees via l'API : il lui faut un jeton.
            "auth_api_token": create_access_token(compte_du_registre(role, user), role),
        }.items():
            at.session_state[cle] = valeur
        return at

    return _make


# AppTest ne resout pas st.page_link("app.py") hors du vrai runtime multipage.
# On tolere uniquement cet artefact de harnais ; toute autre exception echoue.
ARTEFACTS_HARNAIS = ("url_pathname", "Could not find page")


def exceptions_reelles(at):
    return [e for e in at.exception
            if not any(h in str(e.message) for h in ARTEFACTS_HARNAIS)]
