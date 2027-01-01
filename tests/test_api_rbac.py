"""Matrice d'autorisation de l'API.

Ces tests garantissent que le cloisonnement par role vit cote serveur et non
seulement dans l'interface : un client authentifie ne doit atteindre aucune
donnee globale, meme en appelant l'API directement.

L'application est portee en memoire par `TestClient` : aucun service n'a besoin
d'etre demarre, et le code eprouve est toujours celui du depot (voir la fixture
`api` dans conftest.py).
"""

import pytest

# Endpoints fermes au client : ils exposent le dispositif, pas ses donnees.
ENDPOINTS_GLOBAUX = ["/model/info"]
# Endpoints ouverts a tous mais filtres selon le role.
ENDPOINTS_FILTRES = ["/alerts?limit=5", "/stats", "/transactions?limit=5"]


@pytest.fixture(scope="module")
def jetons(api):
    """Un jeton par role, forge sans passer par le mot de passe.

    Ces tests eprouvent l'autorisation, pas l'authentification : les faire
    dependre de `.env` les rendait solidaires d'un detail sans rapport (voir
    `_Client.jeton`)."""
    return {r: api.jeton(r)
            for r in ("mohamed", "analyst", "responsable", "client")}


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


def _dossier_ouvert_du_client(api, jetons):
    """Alerte du client encore ouverte : sur un dossier clos, l'API refuse
    desormais la reponse (409), ce qui n'est pas l'objet de ces tests."""
    for a in api.get("/alerts?limit=50", token=jetons["client"]).json()["alerts"]:
        if a["status"] in ("EN_ATTENTE", "EN_COURS"):
            return a
    pytest.skip("aucun dossier ouvert pour le client de demonstration")


def test_dashboard_ecrit_avec_le_jeton_csrf(api_http, api, jetons):
    """update_alert() du dashboard doit franchir le middleware CSRF.

    Il envoyait ses PATCH sans jeton CSRF : 403 systematique, et ni la
    contestation du client ni la decision de l'analyste n'etaient enregistrees.
    """
    import utils.data_provider as dp

    depart = _dossier_ouvert_du_client(api, jetons)
    sienne = depart["alert_id"]
    try:
        r = dp._ecriture_csrf().patch(f"{dp.API_URL}/alerts/{sienne}",
                                      json={"client_response": "reconnue"},
                                      headers={"Authorization": f"Bearer {jetons['client']}"},
                                      timeout=10)
        assert r.status_code == 200
    finally:
        # Etat de depart retabli : sans cela la suite efface la contestation de
        # demonstration, et les tests qui en ont besoin se contentent de sauter.
        api.post(f"/alerts/{sienne}",
                 {"client_response": depart.get("client_response") or ""},
                 token=jetons["client"], methode="PATCH")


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
    depart = _dossier_ouvert_du_client(api, jetons)
    sienne = depart["alert_id"]
    try:
        assert api.post(f"/alerts/{sienne}", {"client_response": "reconnue"},
                        token=jetons["client"], methode="PATCH").status_code == 200
        assert api.post(f"/alerts/{sienne}", {"status": "FAUX_POSITIF"},
                        token=jetons["client"], methode="PATCH").status_code == 403
    finally:
        # Ce test ecrasait la contestation de demonstration et ne la retablissait
        # pas : chaque execution de la suite effacait le cas le plus parlant du
        # produit, et privait d'objet les tests qui ont besoin d'une
        # contestation ouverte.
        api.post(f"/alerts/{sienne}",
                 {"client_response": depart.get("client_response") or ""},
                 token=jetons["client"], methode="PATCH")


@pytest.mark.parametrize("endpoint", ENDPOINTS_GLOBAUX + ENDPOINTS_FILTRES)
@pytest.mark.parametrize("role", ["analyst", "responsable"])
def test_analystes_autorises(api, jetons, endpoint, role):
    if endpoint == "/model/info" and not api.get("/health").json().get("model_loaded"):
        pytest.skip("aucun modele entraine charge : /model/info repond 503 a juste titre")
    assert api.get(endpoint, token=jetons[role]).status_code == 200


# ── Separation des pouvoirs de l'administrateur ──────────────
@pytest.mark.parametrize("endpoint", ["/alerts?limit=5", "/transactions?limit=5"])
def test_admin_refuse_sur_les_lignes_nominatives(api, jetons, endpoint):
    """L'administrateur exploite la plateforme, il n'instruit aucun dossier.

    Lire toutes les transactions nominatives ET pouvoir purger le journal
    d'audit permettrait d'effacer la trace de ce qui a ete consulte.
    """
    assert api.get(endpoint, token=jetons["mohamed"]).status_code == 403


@pytest.mark.parametrize("endpoint", ["/stats", "/model/info"])
def test_admin_garde_les_agregats_et_le_dispositif(api, jetons, endpoint):
    """La frontiere passe entre le dispositif et les donnees : il conserve les
    agregats et la description du modele, dont il a besoin pour surveiller la
    plateforme."""
    if endpoint == "/model/info" and not api.get("/health").json().get("model_loaded"):
        pytest.skip("aucun modele entraine charge")
    assert api.get(endpoint, token=jetons["mohamed"]).status_code == 200


def test_admin_ne_modifie_aucun_dossier(api, jetons):
    alerte = api.get("/alerts?limit=1", token=jetons["analyst"]).json()["alerts"][0]
    r = api.post(f"/alerts/{alerte['alert_id']}", {"comment": "x"},
                 token=jetons["mohamed"], methode="PATCH")
    assert r.status_code == 403


# ── Ce qui appartient en propre au responsable ───────────────
def _alerte_contestee_ouverte(api, jetons) -> str:
    alertes = api.get("/alerts?limit=5000", token=jetons["analyst"]).json()["alerts"]
    for a in alertes:
        if (a.get("client_response") or "").strip() == "contestee" \
                and a["status"] in ("EN_ATTENTE", "EN_COURS"):
            return a["alert_id"]
    pytest.skip("aucune alerte contestee et ouverte dans le jeu de demonstration")


def test_l_analyste_s_attribue_un_dossier_mais_ne_reaffecte_pas(api, jetons):
    """Prendre un dossier a son nom est a la portee de tout analyste ; le donner
    a quelqu'un d'autre est l'acte de repartir la charge."""
    alerte = api.get("/alerts?limit=1", token=jetons["analyst"]).json()["alerts"][0]
    aid = alerte["alert_id"]
    assert api.post(f"/alerts/{aid}", {"analyst": "A.Benali"},
                    token=jetons["analyst"], methode="PATCH").status_code == 200
    assert api.post(f"/alerts/{aid}", {"analyst": "S.Ould"},
                    token=jetons["analyst"], methode="PATCH").status_code == 403
    assert api.post(f"/alerts/{aid}", {"analyst": "S.Ould"},
                    token=jetons["responsable"], methode="PATCH").status_code == 200
    # Etat de depart retabli : ce test ne doit pas abimer les donnees de demo.
    api.post(f"/alerts/{aid}", {"analyst": alerte.get("analyst") or "A.Benali"},
             token=jetons["responsable"], methode="PATCH")


def test_seul_le_responsable_clot_un_dossier_conteste(api, jetons):
    """L'analyste qui a instruit n'arbitre pas la contestation de sa propre
    decision : la cloture revient au responsable."""
    aid = _alerte_contestee_ouverte(api, jetons)
    depart = api.get(f"/alerts/{aid}", token=jetons["analyst"]).json()

    assert api.post(f"/alerts/{aid}", {"status": "CONFIRME"},
                    token=jetons["analyst"], methode="PATCH").status_code == 403
    # Commenter reste permis : seule la cloture est reservee.
    assert api.post(f"/alerts/{aid}", {"comment": "avis transmis au responsable"},
                    token=jetons["analyst"], methode="PATCH").status_code == 200
    assert api.post(f"/alerts/{aid}", {"status": "CONFIRME"},
                    token=jetons["responsable"], methode="PATCH").status_code == 200

    api.post(f"/alerts/{aid}", {"status": depart["status"],
                                "comment": depart.get("comment") or ""},
             token=jetons["responsable"], methode="PATCH")


@pytest.mark.parametrize("role,attendu", [("mohamed", 200), ("analyst", 403), ("client", 403)])
def test_endpoint_admin(api, jetons, role, attendu):
    assert api.get("/api/admin/sessions", token=jetons[role]).status_code == attendu


def test_alerte_d_un_tiers_invisible_au_client(api, jetons):
    """404 et non 403 : un 403 confirmerait l'existence de la ressource."""
    # La premiere alerte venue pouvait appartenir au client lui-meme : le test
    # dependait alors de l'ordre des donnees. On cherche celle d'un tiers.
    compte = api.get("/api/auth/me", token=jetons["client"]).json()["account"]
    tiers = next(a for a in api.get("/alerts?limit=200", token=jetons["analyst"]).json()["alerts"]
                 if compte not in (a["nameOrig"], a["nameDest"]))
    assert api.get(f"/alerts/{tiers['alert_id']}", token=jetons["client"]).status_code == 404
    assert api.get(f"/alerts/{tiers['alert_id']}", token=jetons["analyst"]).status_code == 200


# ── Cycle de vie du jeton ────────────────────────────────────
def test_jeton_invalide_apres_deconnexion(api, compte_connexion):
    nom, mdp = compte_connexion
    token = api.login(nom, mdp)
    assert api.get("/stats", token=token).status_code == 200
    assert api.post("/api/auth/logout", token=token).status_code == 200
    assert api.get("/stats", token=token).status_code == 401, \
        "le jeton reste valable apres deconnexion"


def test_refresh_non_rejouable(api, compte_connexion):
    nom, mdp = compte_connexion
    r = api.post("/api/auth/login", {"username": nom, "password": mdp})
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


def test_cors_refuse_origine_inconnue(api_http):
    """Sur un vrai serveur : un preflight ne traverse pas TestClient."""
    r = api_http.http.options(f"{api_http._prefixe}/api/auth/login", timeout=5, headers={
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


def test_connexion_et_deconnexion_tracees(api, jetons, compte_connexion):
    nom, mdp = compte_connexion
    token = api.login(nom, mdp)
    assert _dernieres(api, jetons, "login_reussi")[0]["acteur"] == nom
    api.post("/api/auth/logout", token=token)
    assert _dernieres(api, jetons, "deconnexion")[0]["acteur"] == nom


def test_echec_de_connexion_trace_avec_motif(api, jetons, compte_connexion):
    nom, _ = compte_connexion
    api.post("/api/auth/login", {"username": nom, "password": "MauvaisMotDePasse1"})
    e = _dernieres(api, jetons, "login_echoue")[0]
    assert e["cible"] == nom and "mot de passe" in e["details"]


# ── Corrections du diagnostic complet (rapport, section 27) ──
def test_refresh_refuse_apres_deconnexion(api, compte_connexion):
    """Le jeton de rafraichissement survivait au logout : il donnait de
    nouveaux acces pendant 24 h."""
    nom, mdp = compte_connexion
    r = api.post("/api/auth/login", {"username": nom, "password": mdp})
    acces, refresh = r.json()["access_token"], r.json()["refresh_token"]
    assert api.post("/api/auth/logout", token=acces).status_code == 200
    assert api.post("/api/auth/refresh", {"refresh_token": refresh}).status_code == 401


def _dossier_d_un_collegue(api, jetons):
    """Dossier ouvert, non conteste, assigne a un autre analyste que l'appelant."""
    moi = api.get("/api/auth/me", token=jetons["analyst"]).json()["analyst_name"]
    for a in api.get("/alerts?limit=5000", token=jetons["analyst"]).json()["alerts"]:
        if (a["status"] in ("EN_ATTENTE", "EN_COURS") and a.get("analyst")
                and a["analyst"] != moi and a.get("client_response") != "contestee"):
            return a, moi
    pytest.skip("aucun dossier ouvert assigne a un autre analyste")


def test_analyste_ne_prend_pas_le_dossier_d_un_collegue(api, jetons):
    """Mettre son nom, ou vider le champ puis se l'attribuer : deux chemins qui
    contournaient la reaffectation, reservee au responsable."""
    a, moi = _dossier_d_un_collegue(api, jetons)
    url = f"/alerts/{a['alert_id']}"
    try:
        for valeur in (moi, ""):
            r = api.post(url, {"analyst": valeur}, token=jetons["analyst"], methode="PATCH")
            assert r.status_code == 403, f"analyst={valeur!r} accepte"
    finally:
        api.post(url, {"analyst": a["analyst"]}, token=jetons["responsable"], methode="PATCH")


def test_analyste_commente_le_dossier_d_un_collegue(api, jetons):
    """Le formulaire renvoie l'analyste affiche : ce n'est pas une
    reaffectation, et le commentaire etait refuse en bloc."""
    a, _ = _dossier_d_un_collegue(api, jetons)
    url = f"/alerts/{a['alert_id']}"
    corps = {"status": a["status"], "analyst": a["analyst"], "comment": "Avis (test)"}
    try:
        r = api.post(url, corps, token=jetons["analyst"], methode="PATCH")
        assert r.status_code == 200 and r.json()["comment"] == "Avis (test)"
    finally:
        api.post(url, {"comment": a.get("comment") or ""}, token=jetons["analyst"],
                 methode="PATCH")


def test_valeurs_inconnues_refusees(api, jetons):
    """Statut ou reponse hors des valeurs connues : 422, rien n'est ecrit."""
    alerte = api.get("/alerts?limit=1", token=jetons["analyst"]).json()["alerts"][0]
    r = api.post(f"/alerts/{alerte['alert_id']}", {"status": "XYZ"},
                 token=jetons["analyst"], methode="PATCH")
    assert r.status_code == 422

    siennes = api.get("/alerts?limit=50", token=jetons["client"]).json()["alerts"]
    if not siennes:
        pytest.skip("aucune alerte pour le client de demonstration")
    r = api.post(f"/alerts/{siennes[0]['alert_id']}", {"client_response": "peut-etre"},
                 token=jetons["client"], methode="PATCH")
    assert r.status_code == 422


def test_reponse_client_refusee_sur_un_dossier_clos(api, jetons):
    """L'espace client masquait les boutons d'un dossier clos ; l'API, elle,
    acceptait encore la reponse."""
    siennes = api.get("/alerts?limit=50", token=jetons["client"]).json()["alerts"]
    closes = [a for a in siennes if a["status"] in ("CONFIRME", "FAUX_POSITIF")]
    if not closes:
        pytest.skip("aucun dossier clos pour le client de demonstration")
    r = api.post(f"/alerts/{closes[0]['alert_id']}", {"client_response": "contestee"},
                 token=jetons["client"], methode="PATCH")
    assert r.status_code == 409


# ── Application sans donnees ni modele (integration continue) ──
@pytest.mark.parametrize("role", ["client", "analyst"])
def test_stats_repond_sans_echantillon(api, jetons, monkeypatch, role):
    """Echantillon absent : `/stats` levait KeyError 'nameOrig', donc 500."""
    import pandas as pd
    import src.api.main as m

    monkeypatch.setattr(m, "_sample_cache", pd.DataFrame())
    monkeypatch.setattr(m, "_sample_stats", {"total": 0, "fraud": 0})
    r = api.get("/stats", token=jetons[role])
    assert r.status_code == 200 and r.json()["total_transactions"] == 0


def test_client_refuse_sur_le_modele_meme_absent(api, jetons, monkeypatch):
    """Le role est juge avant la disponibilite : 403, et non 503."""
    from src.api.main import app

    monkeypatch.setattr(app.state, "service", None)
    assert api.get("/model/info", token=jetons["client"]).status_code == 403
    assert api.get("/model/info", token=jetons["analyst"]).status_code == 503
