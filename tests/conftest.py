"""Configuration commune aux tests FraudScore."""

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
    """Client HTTP authentifie contre l'API, ou skip si elle ne tourne pas."""
    import requests

    if not _service_up(f"{API_URL}/health"):
        pytest.skip(f"API non demarree sur {API_URL}")

    class Client:
        def __init__(self):
            self.http = requests.Session()

        def _csrf(self) -> str:
            return self.http.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]

        def post(self, path, json=None, token=None, methode="POST"):
            headers = {"X-CSRF-Token": self._csrf()}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            return self.http.request(methode, f"{API_URL}{path}", json=json,
                                     headers=headers, timeout=10)

        def get(self, path, token=None):
            headers = {"Authorization": f"Bearer {token}"} if token else {}
            return self.http.get(f"{API_URL}{path}", headers=headers, timeout=10)

        def login(self, user: str) -> str:
            r = self.post("/api/auth/login", {"username": user, "password": COMPTES[user]})
            assert r.status_code == 200, f"connexion {user} refusee : {r.status_code} {r.text}"
            return r.json()["access_token"]

    return Client()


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
