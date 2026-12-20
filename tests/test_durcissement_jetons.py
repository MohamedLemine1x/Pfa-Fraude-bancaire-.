"""Durcissement issu de l'audit de securite (rapport, section 32).

Cinq defauts avaient ete constates en service, chacun reproduit ici avant d'etre
corrige :

1. Un jeton d'acces restait pleinement valable apres la desactivation du compte,
   sa retrogradation ou le changement de son mot de passe — quinze minutes
   durant.
2. Un mot de passe de plus de 72 octets faisait repondre 500 a
   `/api/auth/login`, sans authentification prealable.
3. La connexion revelait l'existence d'un compte par son temps de reponse :
   4 ms pour un compte inconnu, 172 ms pour un compte connu.
4. Le double-submit CSRF acceptait n'importe quelle valeur presentee des deux
   cotes a la fois.
5. Le registre de limitation de debit n'etait jamais purge.

Les tests travaillent sur un registre factice : aucun compte reel n'est modifie.
"""

import time

import pytest
from fastapi.testclient import TestClient

import src.api.security as sec


# ── Registre factice ─────────────────────────────────────────

class RegistreFactice:
    """Meme surface que `RegistreUtilisateurs`, en memoire."""

    def __init__(self, comptes: dict):
        self.comptes = comptes

    def get(self, username, defaut=None):
        return self.comptes.get(username, defaut)

    def __getitem__(self, username):
        return self.comptes[username]

    def __contains__(self, username):
        return username in self.comptes


def _compte(role="analyst", active=True, invalide_avant=0.0):
    return {"username": "essai", "role": role, "active": active,
            "account": "", "analyst_name": "", "password_hash": "x",
            "jetons_invalides_avant": invalide_avant}


@pytest.fixture
def registre(monkeypatch):
    """Substitue le registre : les tests n'approchent aucun compte reel."""
    faux = RegistreFactice({"essai": _compte()})
    monkeypatch.setattr(sec, "_USERS", faux)
    return faux


def _jeton(role="analyst", emis_il_y_a=0.0):
    """Charge utile d'un jeton d'acces, telle que `_create_token` la produit."""
    return {"sub": "essai", "role": role, "type": "access",
            "iat": time.time() - emis_il_y_a, "jti": "j1"}


# ══ 1. Le jeton est reconfronte au registre ══════════════════

def test_un_jeton_valide_rend_le_compte(registre):
    assert sec.compte_du_jeton(_jeton()) == {"user_id": "essai", "role": "analyst"}


def test_un_compte_inconnu_est_refuse(registre):
    registre.comptes.clear()
    with pytest.raises(sec.HTTPException) as e:
        sec.compte_du_jeton(_jeton())
    assert e.value.status_code == 401


def test_un_compte_desactive_est_refuse(registre):
    """Le defaut le plus grave : `set_user_active(False)` fermait les sessions du
    dashboard mais n'atteignait pas le jeton d'acces de l'API."""
    registre.comptes["essai"]["active"] = False
    with pytest.raises(sec.HTTPException) as e:
        sec.compte_du_jeton(_jeton())
    assert e.value.status_code == 401
    assert "active" in e.value.detail


def test_le_role_vient_du_registre_pas_du_jeton(registre):
    """Un responsable retrograde en client gardait, jeton en main, la lecture des
    296 alertes nominatives. Le role rendu est celui du registre."""
    registre.comptes["essai"]["role"] = "client"
    assert sec.compte_du_jeton(_jeton(role="responsable"))["role"] == "client"


def test_un_jeton_anterieur_a_une_modification_est_refuse(registre):
    registre.comptes["essai"]["jetons_invalides_avant"] = time.time()
    with pytest.raises(sec.HTTPException) as e:
        sec.compte_du_jeton(_jeton(emis_il_y_a=60))
    assert e.value.status_code == 401
    assert "predates" in e.value.detail


def test_un_jeton_posterieur_a_la_modification_passe(registre):
    """L'invalidation ne doit pas atteindre les jetons emis apres : sinon un
    changement de mot de passe deconnecterait aussi celui qui vient de le
    changer."""
    registre.comptes["essai"]["jetons_invalides_avant"] = time.time() - 60
    assert sec.compte_du_jeton(_jeton())["role"] == "analyst"


@pytest.mark.parametrize("operation", ["set_role", "set_active", "set_password_hash"])
def test_chaque_modification_invalide_les_jetons(tmp_path, operation):
    """Les trois operations qui changent ce qu'un jeton atteste doivent poser
    l'horodatage, sans quoi le controle precedent ne se declenche jamais."""
    from src.db.user_store import UserStore

    store = UserStore(tmp_path / "u.db", hacher=lambda m: f"h:{m}")
    avant = store.get("analyst")["jetons_invalides_avant"]
    valeur = {"set_role": "client", "set_active": False,
              "set_password_hash": "h:neuf"}[operation]
    getattr(store, operation)("analyst", valeur)
    assert store.get("analyst")["jetons_invalides_avant"] > avant


def test_la_colonne_est_ajoutee_a_une_base_existante(tmp_path):
    """Migration : les bases deja en service n'ont pas la colonne."""
    import sqlite3

    chemin = tmp_path / "ancienne.db"
    with sqlite3.connect(chemin) as conn:
        conn.execute("CREATE TABLE users (username TEXT PRIMARY KEY, "
                     "password_hash TEXT NOT NULL, role TEXT NOT NULL, "
                     "account TEXT, analyst_name TEXT, active INTEGER, "
                     "created_at REAL, updated_at REAL)")
        conn.execute("INSERT INTO users VALUES ('ancien', 'h', 'analyst', "
                     "'', '', 1, 0, 0)")

    from src.db.user_store import UserStore

    store = UserStore(chemin, hacher=lambda m: f"h:{m}")
    assert store.get("ancien")["jetons_invalides_avant"] == 0


# ══ 2. Longueur du mot de passe ══════════════════════════════

def test_un_mot_de_passe_trop_long_est_faux_pas_une_erreur():
    """`verify_password` levait `ValueError` au-dela de 72 octets : la connexion
    repondait 500, sans authentification prealable."""
    empreinte = sec.hash_password("mot_de_passe_valide")
    assert sec.verify_password("A" * 73, empreinte) is False
    assert sec.verify_password("A" * 128, empreinte) is False


def test_hacher_un_mot_de_passe_trop_long_est_refuse_clairement():
    with pytest.raises(ValueError, match="72 octets"):
        sec.hash_password("A" * 73)


def test_la_borne_se_compte_en_octets_pas_en_caracteres():
    """Un accent occupe deux octets en UTF-8 : 40 caracteres accentues en font
    80, et bcrypt les refuse."""
    from src.api.reset_mdp import valider_mot_de_passe

    assert valider_mot_de_passe("e" * 72) is None
    assert "octets" in valider_mot_de_passe("e" * 73)
    assert "octets" in valider_mot_de_passe("é" * 40)


def test_la_politique_refuse_toujours_le_trop_court():
    from src.api.reset_mdp import valider_mot_de_passe

    assert "minimum" in valider_mot_de_passe("court")


# ══ 3. Connexion a temps constant ════════════════════════════

def test_un_compte_inexistant_coute_le_meme_temps_quun_compte_connu():
    """Sans verification factice, l'ecart etait d'un facteur 40 : il suffisait de
    chronometrer la reponse pour dresser la liste des comptes."""
    empreinte = sec.hash_password("mot_de_passe_valide")

    def duree(arg):
        debut = time.perf_counter()
        sec.verifier_a_temps_constant("tentative", arg)
        return time.perf_counter() - debut

    connu, inconnu = duree(empreinte), duree(None)
    assert max(connu, inconnu) < 3 * min(connu, inconnu), (
        f"ecart trop visible : connu {connu*1000:.0f} ms, inconnu {inconnu*1000:.0f} ms")


def test_la_verification_factice_repond_toujours_faux():
    assert sec.verifier_a_temps_constant("nimporte quoi", None) is False


def test_la_verification_reste_juste():
    empreinte = sec.hash_password("le_bon_mot_de_passe")
    assert sec.verifier_a_temps_constant("le_bon_mot_de_passe", empreinte) is True
    assert sec.verifier_a_temps_constant("un_autre_mot_de_passe", empreinte) is False


# ══ 4. Double-submit signe ═══════════════════════════════════

def test_un_jeton_csrf_emis_par_le_serveur_est_valide():
    assert sec.csrf_token_valide(sec.generate_csrf_token())


@pytest.mark.parametrize("forge", [
    "valeur-choisie-par-lattaquant",
    "graine.0000000000000000000000000000000000000000",
    "sans-point",
    "",
])
def test_un_jeton_csrf_forge_est_rejete(forge):
    """Le double-submit classique accepte toute valeur presentee des deux cotes :
    qui peut ecrire le cookie — un sous-domaine compromis, un intermediaire sur
    une liaison en clair — forge la paire. La signature l'en empeche."""
    assert sec.csrf_token_valide(forge) is False


def test_un_jeton_csrf_altere_est_rejete():
    jeton = sec.generate_csrf_token()
    altere = jeton[:-1] + ("0" if jeton[-1] != "0" else "1")
    assert sec.csrf_token_valide(altere) is False


# ══ 5. Le registre de debit reste borne ══════════════════════

def test_la_purge_retire_les_entrees_de_debit_perimees():
    sec._rate_store["ip:198.51.100.7"] = [time.time() - sec.RATE_LIMIT_WINDOW - 10]
    sec._rate_store["ip:198.51.100.8"] = [time.time()]
    sec.purge_security_stores()
    assert "ip:198.51.100.7" not in sec._rate_store
    assert "ip:198.51.100.8" in sec._rate_store
    sec._rate_store.pop("ip:198.51.100.8", None)


# ══ Bout en bout, sur l'application elle-meme ════════════════
#
# TestClient porte l'application en memoire : ces tests valent pour le code
# courant, sans dependre de l'API lancee a cote ni de son redemarrage.

# TestClient se presente sous l'adresse "testclient". Les deux tests qui
# provoquent un refus de connexion alimentent donc ce compteur, partage par
# toute la suite via `data/security.db` : sans remise a zero, quelques
# executions suffisaient a verrouiller l'adresse et a faire echouer ces tests
# eux-memes en 429 (c'est la panne de la section 28.5, vue depuis un test).
_IP_TESTCLIENT = "testclient"
_COMPTES_SOLLICITES = ("compte_inexistant", "essai")


def _remettre_a_zero():
    for compte in _COMPTES_SOLLICITES:
        sec.clear_login_attempts(_IP_TESTCLIENT, compte)


@pytest.fixture
def client():
    from src.api.main import app

    _remettre_a_zero()
    try:
        yield TestClient(app, base_url="http://127.0.0.1")
    finally:
        _remettre_a_zero()


def _entetes_csrf(client):
    jeton = client.get("/api/csrf-token").json()["csrf_token"]
    return {"X-CSRF-Token": jeton}


def test_connexion_avec_un_mot_de_passe_de_73_octets_ne_casse_plus(client):
    r = client.post("/api/auth/login", headers=_entetes_csrf(client),
                    json={"username": "compte_inexistant", "password": "A" * 73})
    assert r.status_code == 401, r.text


def test_une_paire_csrf_forgee_est_refusee(client):
    client.cookies.set("fraudguard_csrf", "valeur-forgee")
    r = client.post("/api/auth/login", headers={"X-CSRF-Token": "valeur-forgee"},
                    json={"username": "compte_inexistant", "password": "A" * 12})
    assert r.status_code == 403


def test_le_jeton_dun_compte_desactive_est_refuse_par_lapi(client, registre):
    from src.api.security import create_access_token

    jeton = create_access_token("essai", "analyst")
    entetes = {"Authorization": f"Bearer {jeton}"}
    assert client.get("/api/auth/me", headers=entetes).status_code == 200

    registre.comptes["essai"]["active"] = False
    assert client.get("/api/auth/me", headers=entetes).status_code == 401


def test_lapi_annonce_le_role_du_registre(client, registre):
    """Le front route selon ce que rend /api/auth/me : il doit voir la
    retrogradation sans attendre une reconnexion."""
    from src.api.security import create_access_token

    jeton = create_access_token("essai", "responsable")
    registre.comptes["essai"]["role"] = "client"
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {jeton}"})
    assert r.status_code == 200 and r.json()["role"] == "client"
