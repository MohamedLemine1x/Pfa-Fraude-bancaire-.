"""Communication entre le front React et l'API.

Ces tests couvrent le *contrat d'appel* entre `frontend/src/api/client.js` et
`src/api/main.py` : l'adresse appelee, les origines autorisees, les en-tetes
transmis, les chemins invoques, et ce que voit l'utilisateur quand l'API ne
repond pas. Ils existent parce que trois pannes de ce contrat ont ete vecues et
qu'aucun test ne les aurait vues :

1. « Failed to fetch » : `localhost` resolu en IPv6 alors qu'uvicorn n'ecoutait
   qu'en IPv4 (rapport, section 30).
2. Une erreur CORS trompeuse a la place du vrai code, l'intergiciel CORS etant
   court-circuite par un rejet CSRF, 401 ou 429 (section 13).
3. Un cookie CSRF ecarte parce que la page et l'API n'etaient pas sur le meme
   hote, `SameSite=strict` les tenant pour deux sites.

Les tests statiques tournent sans service : ils lisent les sources. Les tests
marques `api` interrogent l'API reelle et sont sautes si elle est arretee.
"""

import re
from pathlib import Path

import pytest
import requests

from conftest import API_URL, ROOT, _service_up

FRONT = ROOT / "frontend" / "src"
CLIENT_JS = (FRONT / "api" / "client.js").read_text(encoding="utf-8")

# Origines des pages qui appellent l'API en navigateur. Le serveur de
# developpement Vite est joignable sous les deux noms de la boucle locale ;
# l'utilisateur ouvre l'un ou l'autre sans y penser.
ORIGINES_DU_FRONT = ("http://localhost:5173", "http://127.0.0.1:5173")

# Les trois seuls en-tetes que `client.js` pose. Toute addition doit etre
# ajoutee ici *et* a `allow_headers`, sinon le navigateur refuse la requete
# au preflight sans que l'API soit meme atteinte.
ENTETES_DU_FRONT = ("Content-Type", "Authorization", "X-CSRF-Token")


@pytest.fixture(scope="module")
def api_anonyme():
    """Session HTTP sans authentification : le contrat de transport se verifie
    avant toute connexion."""
    if not _service_up(f"{API_URL}/health"):
        pytest.skip(f"API non demarree sur {API_URL}")
    with requests.Session() as s:
        yield s


def _options_cors():
    import src.api.main as m

    for mw in m.app.user_middleware:
        if mw.cls.__name__ == "CORSMiddleware":
            return mw.kwargs
    pytest.fail("CORSMiddleware absent de la pile")


def _hotes_de_confiance():
    import src.api.main as m

    for mw in m.app.user_middleware:
        if mw.cls.__name__ == "TrustedHostMiddleware":
            return mw.kwargs["allowed_hosts"]
    pytest.fail("TrustedHostMiddleware absent de la pile")


# ── 1. L'adresse appelee ─────────────────────────────────────

def test_le_front_appelle_lhote_de_la_page():
    """L'adresse de base suit `window.location.hostname` au lieu d'etre ecrite
    en dur. Une page servie sur 127.0.0.1 appelle donc 127.0.0.1, ce qui evite
    a la fois l'ecart IPv4/IPv6 et le rejet du cookie CSRF inter-sites."""
    assert "window.location.hostname" in CLIENT_JS
    en_dur = re.findall(r"[\"'`]https?://(?:localhost|127\.0\.0\.1)[^\"'`]*", CLIENT_JS)
    assert en_dur == [], f"adresse ecrite en dur dans client.js : {en_dur}"


def test_ladresse_de_lapi_reste_surchargeable():
    """`VITE_API_URL` doit rester prioritaire pour deployer l'API ailleurs que
    sur la machine qui sert la page."""
    assert "import.meta.env.VITE_API_URL ||" in CLIENT_JS


def test_les_deux_noms_de_la_boucle_locale_sont_des_hotes_de_confiance():
    """`TrustedHostMiddleware` repondait 400 « Invalid host header » a une
    requete adressee a [::1], que le navigateur tente en premier sur macOS."""
    hotes = _hotes_de_confiance()
    for hote in ("localhost", "127.0.0.1", "::1"):
        assert hote in hotes, f"{hote} absent des hotes de confiance : {hotes}"


# ── 2. Les origines et les en-tetes ──────────────────────────

@pytest.mark.parametrize("origine", ORIGINES_DU_FRONT)
def test_lorigine_du_front_est_declaree(origine):
    from src.api.security import ALLOWED_ORIGINS

    assert origine in ALLOWED_ORIGINS


@pytest.mark.parametrize("entete", ENTETES_DU_FRONT)
def test_chaque_entete_envoye_par_le_front_est_autorise(entete):
    autorises = [h.lower() for h in _options_cors()["allow_headers"]]
    assert entete.lower() in autorises


def test_aucun_entete_du_front_nest_oublie_dans_la_liste():
    """Garde-fou contre la derive : un `X-...` ajoute a client.js sans etre
    declare ici passerait inapercu jusqu'au premier essai en navigateur."""
    poses = {h.lower() for h in re.findall(r"[\"'](X-[A-Za-z-]+)[\"']", CLIENT_JS)}
    declares = {h.lower() for h in ENTETES_DU_FRONT}
    assert poses <= declares, f"en-tetes non declares : {sorted(poses - declares)}"


# ── 3. Les chemins appeles existent ──────────────────────────

def _chemins_appeles_par_le_front() -> set[str]:
    chemins: set[str] = set()
    for fichier in FRONT.rglob("*.js*"):
        for chemin in re.findall(r"[\"'](/api/[a-zA-Z0-9/_-]+)[\"']",
                                 fichier.read_text(encoding="utf-8")):
            chemins.add(chemin)
    return chemins


def test_le_front_appelle_bien_des_chemins_connus():
    """Sanity check du collecteur lui-meme : s'il ne trouvait plus rien, le
    test suivant passerait a vide."""
    chemins = _chemins_appeles_par_le_front()
    assert "/api/auth/login" in chemins and len(chemins) >= 6


def test_chaque_chemin_appele_par_le_front_existe_sur_lapi():
    """Un chemin renomme cote API et oublie cote front ne se voit qu'a
    l'execution, en 404, sur l'ecran concerne."""
    import src.api.main as m

    exposes = {getattr(r, "path", None) for r in m.app.routes}
    manquants = sorted(_chemins_appeles_par_le_front() - exposes)
    assert manquants == [], f"appeles par le front mais absents de l'API : {manquants}"


# ── 4. Ce que voit l'utilisateur quand l'API est arretee ─────

def test_lechec_reseau_est_explique_en_francais():
    """`fetch` ne rejette que si la requete n'aboutit pas du tout. Son message,
    « Failed to fetch », remontait tel quel a l'ecran : en anglais et sans dire
    quoi faire. Les deux points d'entree reseau doivent le remplacer."""
    attendu = "Le serveur ne repond pas (${BASE}). Verifiez que l'API est demarree."
    assert CLIENT_JS.count(attendu) == 2, (
        "les deux chemins reseau (request et ensureCsrf) doivent expliquer la panne")
    assert "Failed to fetch" not in CLIENT_JS.split("//")[0]


def test_lechec_reseau_nomme_ladresse_injoignable():
    """Le message cite `${BASE}` : sans l'adresse, l'utilisateur ne peut pas
    distinguer une API arretee d'une API lancee sur un autre hote."""
    for bloc in re.findall(r"Le serveur ne repond pas \(([^)]*)\)", CLIENT_JS):
        assert bloc == "${BASE}"


def test_lechec_reseau_porte_le_statut_zero():
    """Statut 0 : aucune reponse HTTP n'a eu lieu. Le distinguer d'un 500 evite
    que l'ecran propose de reessayer la connexion."""
    assert re.search(r"Verifiez que l'API est demarree\.`,\s*0,", CLIENT_JS)


# ── 5. Le transport, contre l'API reelle ─────────────────────

@pytest.mark.parametrize("origine", ORIGINES_DU_FRONT)
def test_preflight_accepte_lorigine_du_front(api_anonyme, origine):
    r = api_anonyme.options(f"{API_URL}/api/auth/login", timeout=5, headers={
        "Origin": origine,
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-csrf-token",
    })
    assert r.status_code == 200, r.text
    assert r.headers.get("access-control-allow-origin") == origine
    assert r.headers.get("access-control-allow-credentials") == "true"
    permis = r.headers.get("access-control-allow-headers", "").lower()
    assert "x-csrf-token" in permis and "content-type" in permis


def test_preflight_refuse_une_origine_inconnue(api_anonyme):
    """Sans quoi n'importe quelle page du web pourrait poster vers l'API avec
    les cookies de l'utilisateur."""
    r = api_anonyme.options(f"{API_URL}/api/auth/login", timeout=5, headers={
        "Origin": "http://evil.example",
        "Access-Control-Request-Method": "POST",
    })
    assert r.headers.get("access-control-allow-origin") != "http://evil.example"


def test_un_refus_porte_quand_meme_len_tete_cors(api_anonyme):
    """Une ecriture sans jeton CSRF est refusee ; la reponse doit tout de meme
    porter `Access-Control-Allow-Origin`, sinon le navigateur masque le vrai
    code derriere une erreur CORS."""
    origine = ORIGINES_DU_FRONT[0]
    r = api_anonyme.post(f"{API_URL}/api/auth/login", timeout=5,
                         headers={"Origin": origine},
                         json={"username": "client", "password": "faux"})
    assert r.status_code == 403, f"attendu un refus CSRF, recu {r.status_code}"
    assert r.headers.get("access-control-allow-origin") == origine


def test_le_jeton_csrf_arrive_par_cookie_et_par_corps(api_anonyme):
    """Double-submit : l'API pose le cookie *et* rend le jeton, le front devant
    renvoyer le second dans l'en-tete."""
    r = api_anonyme.get(f"{API_URL}/api/csrf-token", timeout=5)
    assert r.status_code == 200
    jeton = r.json()["csrf_token"]
    assert jeton and r.cookies.get("fraudguard_csrf") == jeton


def test_une_ecriture_munie_des_deux_jetons_nest_plus_refusee(api_anonyme):
    """Le parcours complet du front : lire le jeton, le renvoyer en en-tete.
    Un identifiant inconnu doit alors donner 401 — plus 403.

    Cet echec compte dans le verrou anti-force brute, partage par toute la
    suite via `data/security.db` : il est annule en sortie, sans quoi cinq
    executions suffiraient a bloquer les connexions des autres tests.
    """
    from src.api.security import clear_login_attempts

    jeton = api_anonyme.get(f"{API_URL}/api/csrf-token", timeout=5).json()["csrf_token"]
    try:
        r = api_anonyme.post(f"{API_URL}/api/auth/login", timeout=5,
                             headers={"X-CSRF-Token": jeton,
                                      "Origin": ORIGINES_DU_FRONT[0]},
                             json={"username": "compte_inexistant",
                                   "password": "mot_de_passe_invalide"})
        assert r.status_code != 403, "le jeton CSRF n'a pas ete accepte"
        assert r.status_code == 401, r.text
    finally:
        for ip in ("127.0.0.1", "::1"):
            clear_login_attempts(ip, "compte_inexistant")


def test_lhote_qui_sert_lapi_est_accepte_sans_400(api_anonyme):
    """Verifie sur la famille d'adresses reellement en ecoute : une API
    joignable qui repondrait 400 « Invalid host header » rendrait au navigateur
    une panne indistinguable d'un serveur arrete."""
    r = api_anonyme.get(f"{API_URL}/health", timeout=5)
    assert r.status_code == 200, r.text


# ── Convention de nommage des routes ────────────────────────

# `/health` est volontairement hors convention : une sonde de disponibilite se
# place a la racine par usage, et tout ce qui l'interroge — orchestrateur,
# repartiteur de charge — l'attend la.
HORS_CONVENTION = {"/health"}


def test_toute_route_documentee_vit_sous_api():
    """Les chemins etaient melanges : `/alerts` et `/stats` a cote de
    `/api/auth/login` et `/api/admin/audit`. Rien ne disait lequel choisir en
    ajoutant une route, et le front devait connaitre les deux formes.

    Les anciens chemins repondent toujours, en alias hors schema, pour ne pas
    casser un client existant. Ce test porte sur ce qui est documente, donc sur
    ce qu'une nouvelle route adoptera.
    """
    from src.api.main import app

    documentees = {
        r.path for r in app.routes if getattr(r, "include_in_schema", False)
    }
    hors = sorted(c for c in documentees - HORS_CONVENTION
                  if not c.startswith("/api/"))
    assert not hors, (
        f"routes documentees hors de /api : {hors}. Declarez le chemin sous "
        "/api/ et gardez l'ancien en alias `include_in_schema=False`."
    )


@pytest.mark.parametrize("ancien", [
    "/alerts", "/stats", "/transactions", "/model/info", "/predict",
])
def test_les_anciens_chemins_repondent_toujours(ancien):
    """Un alias retire sans transition casse un client deja deploye."""
    from src.api.main import app

    chemins = {r.path for r in app.routes}
    assert ancien in chemins, f"alias {ancien} supprime sans transition"
    assert f"/api{ancien}" in chemins, f"chemin canonique /api{ancien} absent"


def test_l_alias_et_le_chemin_canonique_rendent_la_meme_chose(api):
    """Sans quoi l'alias serait un piege : present, mais divergent."""
    jeton = api.jeton("analyst")
    canonique = api.get("/api/stats", token=jeton)
    alias = api.get("/stats", token=jeton)
    assert canonique.status_code == alias.status_code == 200
    assert canonique.json() == alias.json()
