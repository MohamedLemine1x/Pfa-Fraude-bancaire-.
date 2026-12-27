"""Primitives de securite : hachage, jetons, sessions, verrouillage, sanitisation."""


import pytest

from src.api import security as sec


# ── Hachage des mots de passe ────────────────────────────────
def test_bcrypt_sale_chaque_hachage():
    a, b = sec.hash_password("MotDePasse123!"), sec.hash_password("MotDePasse123!")
    assert a != b, "deux hachages identiques : le sel n'est pas applique"
    assert sec.verify_password("MotDePasse123!", a)
    assert not sec.verify_password("MauvaisMotDePasse", a)


def test_comptes_par_defaut():
    """Les profils initiaux existent, actifs, avec leur role.

    Ce test comparait auparavant `.env` a l'empreinte en base. Il etait rouge
    en permanence, et **a juste titre selon ses propres termes** : une
    reinitialisation faite depuis l'interface change l'empreinte sans toucher au
    fichier. Mais cette divergence est le comportement attendu, `.env` ne
    portant qu'un mot de passe d'amorcage. Un test rouge pour un comportement
    correct use la confiance dans toute la suite.

    La verification utile pour la personne qui se connecte est devenue un
    diagnostic a la demande, `python -m src.verifier_env`. Ce test porte
    desormais sur ce qui doit etre vrai en toute circonstance.
    """
    from src.db.user_store import PROFILS_INITIAUX

    for profil in PROFILS_INITIAUX:
        compte = sec._USERS.get(profil["username"])
        assert compte, f"profil initial absent du registre : {profil['username']}"
        assert compte["role"] == profil["role"]
        assert compte["active"], f"{profil['username']} desactive"

    assert sec._USERS["client"]["account"], "le client doit etre rattache a un compte"
    assert sec._USERS["analyst"]["analyst_name"], (
        "l'analyste doit porter le nom sous lequel les alertes lui sont assignees"
    )


def test_l_amorcage_n_ecrase_jamais_un_mot_de_passe_existant():
    """L'invariant qui rend `.env` inoffensif une fois les comptes crees.

    Si l'amorcage reecrivait les empreintes a chaque demarrage, toute
    reinitialisation faite par un administrateur serait annulee au prochain
    lancement de l'API -- en silence, et sans que rien ne l'explique. C'est la
    seule chose que `.env` ne doit surtout pas pouvoir faire, et elle n'etait
    verifiee nulle part.
    """
    import tempfile
    from pathlib import Path

    from src.db.user_store import PROFILS_INITIAUX, UserStore

    with tempfile.TemporaryDirectory() as dossier:
        base = Path(dossier) / "registre.db"

        # Empreintes factices : ce test porte sur la reecriture, pas sur bcrypt,
        # et un hachage reel par compte le ralentirait sans rien prouver de plus.
        store = UserStore(base, hacher=lambda mdp: f"empreinte::{mdp}")
        assert set(store.all()) >= {p["username"] for p in PROFILS_INITIAUX}

        store.set_password_hash("client", "empreinte::change-par-l-administrateur")
        avant = store.get("client")["password_hash"]

        # Second demarrage sur la meme base, comme un redemarrage de l'API.
        UserStore(base, hacher=lambda mdp: f"empreinte::{mdp}")
        apres = UserStore(base).get("client")["password_hash"]

        assert apres == avant == "empreinte::change-par-l-administrateur", (
            "l'amorcage a reecrit un mot de passe deja defini : toute "
            "reinitialisation serait annulee au redemarrage"
        )


def test_le_diagnostic_env_rapporte_sans_rien_divulguer():
    """`verifier_env` doit nommer l'etat, jamais la valeur."""
    import os

    from src.verifier_env import etat_des_comptes

    lignes = etat_des_comptes()
    assert lignes, "aucun compte rapporte"
    for username, role, etat in lignes:
        assert role in ("admin", "responsable", "analyst", "client")
        assert ("concorde" in etat or "DIVERGE" in etat
                or "aucune variable" in etat), f"etat non reconnu : {etat}"
        valeur = os.getenv(f"FRAUDSCORE_PWD_{username.upper()}")
        if valeur:
            assert valeur not in etat, "le diagnostic divulgue le mot de passe"


# ── Jetons JWT ───────────────────────────────────────────────
def test_access_token_valide():
    payload = sec.decode_access_token(sec.create_access_token("admin", "admin"))
    assert payload["sub"] == "admin" and payload["role"] == "admin"


def test_refresh_refuse_la_ou_un_access_est_attendu():
    with pytest.raises(Exception):
        sec.decode_access_token(sec.create_refresh_token("admin"))


def test_jeton_revoque_rejete():
    token = sec.create_access_token("admin", "admin")
    sec.revoke_access_token(token)
    with pytest.raises(Exception):
        sec.decode_access_token(token)


def test_refresh_revoque_rejete():
    """Sans ce controle, la rotation du refresh token est purement declarative."""
    # Un compte du registre : celui d'un compte inconnu est refuse d'emblee.
    token = sec.create_refresh_token("analyst")
    sec.revoke_token(sec.decode_refresh_token(token)["jti"])
    with pytest.raises(Exception):
        sec.decode_refresh_token(token)


# ── Sessions ─────────────────────────────────────────────────
def test_session_valide_puis_detruite():
    sid = sec.create_session("analyst", "10.0.0.1", "navigateur-test")
    assert sec.validate_session(sid, "10.0.0.1", "navigateur-test")
    sec.destroy_session(sid)
    assert sec.validate_session(sid, "10.0.0.1", "navigateur-test") is None


def test_session_invalidee_si_user_agent_change():
    """Protection contre le vol de session."""
    sid = sec.create_session("analyst", "10.0.0.1", "navigateur-test")
    assert sec.validate_session(sid, "10.0.0.1", "AUTRE-navigateur") is None


def test_session_expire_apres_inactivite(monkeypatch):
    sid = sec.create_session("analyst", "10.0.0.1", "navigateur-test")
    monkeypatch.setattr(sec, "SESSION_IDLE_TIMEOUT", 0)
    assert sec.validate_session(sid, "10.0.0.1", "navigateur-test") is None


# ── Verrouillage anti-force brute ────────────────────────────
def test_verrouillage_a_la_cinquieme_tentative():
    ip = "203.0.113.42"
    sec.clear_login_attempts(ip)
    for _ in range(sec.MAX_LOGIN_ATTEMPTS - 1):
        sec.record_failed_login(ip)
    assert not sec.is_login_locked(ip), "verrouillage declenche trop tot"
    sec.record_failed_login(ip)
    assert sec.is_login_locked(ip)
    assert sec.get_lockout_remaining(ip) > 0
    sec.clear_login_attempts(ip)
    assert not sec.is_login_locked(ip)


# ── Remise de session React -> Streamlit ─────────────────────
def test_handoff_usage_unique():
    token = sec.create_handoff_token("admin")
    assert sec.consume_handoff_token(token) == "admin"
    assert sec.consume_handoff_token(token) is None, "le jeton doit etre a usage unique"


def test_handoff_inexistant():
    assert sec.consume_handoff_token("jeton-invente") is None


def test_handoff_expire(monkeypatch):
    monkeypatch.setattr(sec, "HANDOFF_TTL", -1)
    assert sec.consume_handoff_token(sec.create_handoff_token("admin")) is None


# ── Sanitisation ─────────────────────────────────────────────
@pytest.mark.parametrize("charge", ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>"])
def test_sanitize_bloque_xss(charge):
    with pytest.raises(Exception):
        sec.sanitize_input(charge)


# ── En-tetes ─────────────────────────────────────────────────
def test_huit_entetes_de_securite():
    attendus = {"X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy",
                "Permissions-Policy", "Content-Security-Policy"}
    assert attendus <= set(sec.SECURITY_HEADERS)


def test_chaque_entete_de_securite_est_explique():
    """L'ecran de supervision affiche ce que chaque en-tete empeche, et non sa
    valeur brute : une CSP de neuf directives ne disait rien a qui la lisait.

    Un en-tete ajoute sans explication serait affiche muet, ou disparaitrait de
    la liste des protections selon le sens du defaut. Les deux dictionnaires
    doivent donc porter exactement les memes cles.
    """
    assert set(sec.SECURITY_HEADERS) == set(sec.SECURITY_HEADERS_ROLE), (
        "sans explication : "
        f"{sorted(set(sec.SECURITY_HEADERS) - set(sec.SECURITY_HEADERS_ROLE))} ; "
        "explique mais jamais pose : "
        f"{sorted(set(sec.SECURITY_HEADERS_ROLE) - set(sec.SECURITY_HEADERS))}"
    )
    assert all(v.strip() for v in sec.SECURITY_HEADERS_ROLE.values())


# ── Administration d'un compte ───────────────────────────────
def test_la_liste_des_roles_couvre_les_roles_declares():
    """L'ecran d'administration proposait une liste de roles ecrite a la main,
    restee a trois entrees apres l'ajout du responsable : selectionner ce compte
    plantait la page, et le role etait inattribuable. La liste part desormais de
    `authz.ROLES`, qui doit couvrir tous les roles ayant des droits."""
    from src.api import authz

    declares = set(authz.ROLES)
    avec_ecrans = {r for roles in authz.ACCES_PAGES.values() for r in roles}
    avec_actions = {r for roles in authz.ACCES_ACTIONS.values() for r in roles}
    manquants = (avec_ecrans | avec_actions) - declares
    assert not manquants, f"roles ayant des droits mais absents de ROLES : {manquants}"


def test_chaque_role_a_un_libelle_lisible():
    """La liste deroulante affiche les libelles : un role sans libelle y
    apparaitrait sous son identifiant technique."""
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))
    from utils.auth import ROLE_LABELS
    from src.api import authz

    assert set(authz.ROLES) <= set(ROLE_LABELS), (
        f"sans libelle : {sorted(set(authz.ROLES) - set(ROLE_LABELS))}"
    )


def test_renouvellement_refuse_a_un_compte_inconnu(api):
    """Le renouvellement relisait le role en base, mais retombait sur "analyst"
    quand le compte n'existait plus : un compte supprime obtenait le perimetre
    d'analyse. Il verifie desormais l'existence et l'activite du compte.
    """
    jeton = sec.create_refresh_token("compte_supprime")
    r = api.post("/api/auth/refresh", {"refresh_token": jeton})
    assert r.status_code == 401, r.text


# ── Fin de session : deconnexion, desactivation, role ────────
@pytest.fixture
def compte_temporaire():
    """Compte jetable : les revocations testees ici ne touchent aucun compte reel."""
    import secrets

    nom = f"test_tmp_{secrets.token_hex(4)}"
    sec._users.create(nom, "empreinte-factice", "analyst", analyst_name="T.Test")
    yield nom
    sec._users.delete(nom)


def _appelant(jeton):
    """get_current_user, tel que FastAPI l'appelle pour un jeton Bearer."""
    import asyncio

    from fastapi.security import HTTPAuthorizationCredentials

    cred = HTTPAuthorizationCredentials(scheme="Bearer", credentials=jeton)
    return asyncio.run(sec.get_current_user(request=None, credentials=cred))


def _refuse(appel):
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as e:
        appel()
    return e.value.status_code


def test_refresh_refuse_apres_deconnexion_du_compte(compte_temporaire):
    """Le jeton de rafraichissement survivait a la deconnexion : il permettait
    d'obtenir de nouveaux acces pendant 24 h."""
    acces = sec.create_access_token(compte_temporaire, "analyst")
    refresh = sec.create_refresh_token(compte_temporaire)
    sec.decode_refresh_token(refresh)

    sec.revoquer_rafraichissements(compte_temporaire)

    assert _refuse(lambda: sec.decode_refresh_token(refresh)) == 401
    # Un jeton emis juste apres, dans la meme seconde, reste valable.
    sec.decode_refresh_token(sec.create_refresh_token(compte_temporaire))
    # Les jetons d'acces d'autres sessions expirent d'eux-memes (15 min).
    assert _appelant(acces).user_id == compte_temporaire


def test_compte_desactive_perd_l_acces(compte_temporaire):
    """Un compte desactive gardait son acces tant que son jeton n'avait pas expire."""
    acces = sec.create_access_token(compte_temporaire, "analyst")
    refresh = sec.create_refresh_token(compte_temporaire)
    assert _appelant(acces).user_id == compte_temporaire

    sec.set_user_active(compte_temporaire, False)
    assert _refuse(lambda: _appelant(acces)) == 401
    assert _refuse(lambda: sec.decode_refresh_token(refresh)) == 401

    # Reactive, il doit se reconnecter : ses anciens jetons ne revivent pas.
    sec.set_user_active(compte_temporaire, True)
    assert _refuse(lambda: _appelant(acces)) == 401
    assert _refuse(lambda: sec.decode_refresh_token(refresh)) == 401
    assert _appelant(sec.create_access_token(compte_temporaire, "analyst")).role == "analyst"


def test_le_role_vient_du_registre_et_non_du_jeton(compte_temporaire):
    """Le role inscrit dans le jeton ne fait pas foi : un role retire restait actif."""
    assert _appelant(sec.create_access_token(compte_temporaire, "admin")).role == "analyst"

    ancien = sec.create_access_token(compte_temporaire, "analyst")
    sec.set_user_role(compte_temporaire, "client")
    assert _refuse(lambda: _appelant(ancien)) == 401
    assert _appelant(sec.create_access_token(compte_temporaire, "client")).role == "client"


def test_jeton_d_un_compte_inconnu_refuse():
    """Une signature valide pour un compte absent du registre (supprime, ou nom
    invente) ne donne aucun acces, et aucun rafraichissement."""
    assert _refuse(lambda: _appelant(sec.create_access_token("compte_inexistant", "admin"))) == 401
    assert _refuse(lambda: sec.decode_refresh_token(
        sec.create_refresh_token("compte_inexistant"))) == 401
