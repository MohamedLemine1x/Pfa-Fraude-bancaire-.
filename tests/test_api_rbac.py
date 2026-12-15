"""Matrice d'autorisation de l'API.

Ces tests garantissent que le cloisonnement par role vit cote serveur et non
seulement dans l'interface : un client authentifie ne doit atteindre aucune
donnee globale, meme en appelant l'API directement.

Necessite l'API demarree : python3 -m uvicorn src.api.main:app --port 8010
"""

import pytest

# Endpoints fermes au client : ils exposent le dispositif, pas ses donnees.
ENDPOINTS_GLOBAUX = ["/model/info"]
# Endpoints ouverts a tous mais filtres selon le role.
ENDPOINTS_FILTRES = ["/alerts?limit=5", "/stats", "/transactions?limit=5"]


@pytest.fixture(scope="module")
def jetons(api):
    return {r: api.login(r) for r in ("mohamed", "analyst", "client")}


# ── Authentification ─────────────────────────────────────────
def test_endpoint_protege_refuse_sans_jeton(api):
    assert api.get("/stats").status_code == 401


def test_jeton_malforme_refuse(api):
    assert api.get("/stats", token="abc.def.ghi").status_code == 401


def test_remise_de_session_fournit_un_jeton_renouvelable(api, jetons):
    """Le dashboard recoit un jeton de rafraichissement et peut l'echanger.

    Sans lui, le jeton d'acces expirait au bout de 15 minutes et toutes les
    pages du dashboard tombaient en erreur (TODO 2).
    """
    remise = api.post("/api/auth/handoff", token=jetons["analyst"]).json()["handoff_token"]
    session = api.post("/api/auth/handoff/consume", {"token": remise}).json()
    assert session["refresh_token"]

    paire = api.post("/api/auth/refresh", {"refresh_token": session["refresh_token"]})
    assert paire.status_code == 200
    assert api.get("/stats", token=paire.json()["access_token"]).status_code == 200
    # Rotation : le jeton deja echange ne doit plus servir.
    assert api.post("/api/auth/refresh",
                    {"refresh_token": session["refresh_token"]}).status_code == 401


def test_dashboard_ecrit_avec_le_jeton_csrf(api, jetons):
    """update_alert() du dashboard doit franchir le middleware CSRF.

    Il envoyait ses PATCH sans jeton CSRF : 403 systematique, et ni la
    contestation du client ni la decision de l'analyste n'etaient enregistrees.
    """
    import utils.data_provider as dp

    sienne = api.get("/alerts?limit=1", token=jetons["client"]).json()["alerts"][0]["alert_id"]
    r = dp._ecriture_csrf().patch(f"{dp.API_URL}/alerts/{sienne}",
                                  json={"client_response": "reconnue"},
                                  headers={"Authorization": f"Bearer {jetons['client']}"},
                                  timeout=10)
    assert r.status_code == 200


def test_me_renvoie_role_et_compte(api, jetons):
    data = api.get("/api/auth/me", token=jetons["client"]).json()
    assert data["role"] == "client"
    assert data["account"], "le front a besoin du compte rattache pour router le client"


# ── Autorisation par role ────────────────────────────────────
@pytest.mark.parametrize("endpoint", ENDPOINTS_GLOBAUX)
def test_client_refuse_sur_les_donnees_globales(api, jetons, endpoint):
    assert api.get(endpoint, token=jetons["client"]).status_code == 403


@pytest.mark.parametrize("endpoint", ENDPOINTS_FILTRES)
def test_endpoints_filtres_servent_moins_au_client(api, jetons, endpoint):
    """Le client est servi, mais sur son seul perimetre : strictement moins que
    l'analyste. C'est le filtrage de src/api/authz.py, applique cote serveur."""
    r_client = api.get(endpoint, token=jetons["client"])
    r_analyste = api.get(endpoint, token=jetons["analyst"])
    assert r_client.status_code == 200 and r_analyste.status_code == 200
    total = lambda r: r.json().get("total", r.json().get("total_transactions", 0))
    assert 0 <= total(r_client) < total(r_analyste)


def test_client_ne_voit_que_ses_alertes(api, jetons):
    compte = api.get("/api/auth/me", token=jetons["client"]).json()["account"]
    for a in api.get("/alerts?limit=50", token=jetons["client"]).json()["alerts"]:
        assert compte in (a["nameOrig"], a["nameDest"])


def test_client_ne_modifie_que_sa_reponse(api, jetons):
    """Le PATCH acceptait toute modification de tout appelant authentifie."""
    sienne = api.get("/alerts?limit=1", token=jetons["client"]).json()["alerts"][0]["alert_id"]
    assert api.post(f"/alerts/{sienne}", {"client_response": "reconnue"},
                    token=jetons["client"], methode="PATCH").status_code == 200
    assert api.post(f"/alerts/{sienne}", {"status": "FAUX_POSITIF"},
                    token=jetons["client"], methode="PATCH").status_code == 403


@pytest.mark.parametrize("endpoint", ENDPOINTS_GLOBAUX + ENDPOINTS_FILTRES)
@pytest.mark.parametrize("role", ["mohamed", "analyst"])
def test_analystes_autorises(api, jetons, endpoint, role):
    if endpoint == "/model/info" and not api.get("/health").json().get("model_loaded"):
        pytest.skip("aucun modele entraine charge : /model/info repond 503 a juste titre")
    assert api.get(endpoint, token=jetons[role]).status_code == 200


@pytest.mark.parametrize("role,attendu", [("mohamed", 200), ("analyst", 403), ("client", 403)])
def test_endpoint_admin(api, jetons, role, attendu):
    assert api.get("/api/admin/sessions", token=jetons[role]).status_code == attendu


def test_alerte_d_un_tiers_invisible_au_client(api, jetons):
    """404 et non 403 : un 403 confirmerait l'existence de la ressource."""
    premiere = api.get("/alerts?limit=1", token=jetons["analyst"]).json()["alerts"][0]
    assert api.get(f"/alerts/{premiere['alert_id']}", token=jetons["client"]).status_code == 404
    assert api.get(f"/alerts/{premiere['alert_id']}", token=jetons["analyst"]).status_code == 200


# ── Cycle de vie du jeton ────────────────────────────────────
def test_jeton_invalide_apres_deconnexion(api):
    token = api.login("analyst")
    assert api.get("/stats", token=token).status_code == 200
    assert api.post("/api/auth/logout", token=token).status_code == 200
    assert api.get("/stats", token=token).status_code == 401, \
        "le jeton reste valable apres deconnexion"


def test_refresh_non_rejouable(api):
    from conftest import COMPTES
    r = api.post("/api/auth/login",
                 {"username": "analyst", "password": COMPTES["analyst"]})
    refresh = r.json()["refresh_token"]
    assert api.post("/api/auth/refresh", {"refresh_token": refresh}).status_code == 200
    assert api.post("/api/auth/refresh", {"refresh_token": refresh}).status_code == 401


# ── Remise de session ────────────────────────────────────────
def test_handoff_usage_unique(api, jetons):
    token = api.post("/api/auth/handoff", token=jetons["mohamed"]).json()["handoff_token"]
    assert api.post("/api/auth/handoff/consume", {"token": token}).status_code == 200
    assert api.post("/api/auth/handoff/consume", {"token": token}).status_code == 401


def test_handoff_exige_authentification(api):
    assert api.post("/api/auth/handoff").status_code in (401, 403)


# ── En-tetes et CORS ─────────────────────────────────────────
def test_entetes_de_securite_presents(api):
    entetes = {k.lower() for k in api.get("/health").headers}
    assert {"x-content-type-options", "x-frame-options",
            "content-security-policy", "referrer-policy"} <= entetes


def test_cors_refuse_origine_inconnue(api):
    import requests
    from conftest import API_URL

    r = requests.options(f"{API_URL}/api/auth/login", timeout=5, headers={
        "Origin": "http://evil.com", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


# ── Tracabilite des acces ────────────────────────────────────
def _dernieres(api, jetons, action, n=5):
    """Journal lu aupres du serveur teste, et non dans le dossier local : la
    lecture directe du fichier echouait des que l'API tournait ailleurs."""
    r = api.get(f"/api/admin/audit?limit={n}&action={action}", token=jetons["mohamed"])
    assert r.status_code == 200
    return r.json()["entries"]


def test_consultation_transactions_tracee(api, jetons):
    """Acces a des donnees financieres nominatives : qui consulte quoi."""
    api.get("/transactions?limit=3", token=jetons["analyst"])
    e = _dernieres(api, jetons, "consultation_transactions")[0]
    assert e["acteur"] == "analyst" and '"perimetre": "global"' in e["details"]


def test_consultation_client_porte_son_perimetre(api, jetons):
    compte = api.get("/api/auth/me", token=jetons["client"]).json()["account"]
    api.get("/transactions?limit=3", token=jetons["client"])
    e = _dernieres(api, jetons, "consultation_transactions")[0]
    assert e["acteur"] == "client" and compte in e["details"]


def test_consultation_alerte_unitaire_tracee(api, jetons):
    aid = api.get("/alerts?limit=1", token=jetons["analyst"]).json()["alerts"][0]["alert_id"]
    api.get(f"/alerts/{aid}", token=jetons["analyst"])
    assert _dernieres(api, jetons, "consultation_alerte")[0]["cible"] == aid


def test_tentative_refusee_tracee(api, jetons):
    """Une consultation hors perimetre laisse une trace : c'est le signal utile."""
    autre = [a["alert_id"] for a in api.get("/alerts?limit=50", token=jetons["analyst"]).json()["alerts"]
             if a["nameOrig"] != "C803116137" and a["nameDest"] != "C803116137"][0]
    assert api.get(f"/alerts/{autre}", token=jetons["client"]).status_code == 404
    assert _dernieres(api, jetons, "consultation_refusee")[0]["acteur"] == "client"


def test_connexion_et_deconnexion_tracees(api, jetons):
    token = api.login("analyst")
    assert _dernieres(api, jetons, "login_reussi")[0]["acteur"] == "analyst"
    api.post("/api/auth/logout", token=token)
    assert _dernieres(api, jetons, "deconnexion")[0]["acteur"] == "analyst"


def test_echec_de_connexion_trace_avec_motif(api, jetons):
    api.post("/api/auth/login", {"username": "analyst", "password": "MauvaisMotDePasse1"})
    e = _dernieres(api, jetons, "login_echoue")[0]
    assert e["cible"] == "analyst" and "mot de passe" in e["details"]
