"""Renforcements de securite et d'architecture (section 14.9 du rapport)."""

import time

import pandas as pd
import pytest

from src.api import authz, security as sec


# ── 1. Source unique des regles d'autorisation ───────────────
def test_pages_declarees_une_seule_fois():
    assert authz.roles_autorises("6_Supervision") == ("admin",)
    assert authz.roles_autorises("2_Alertes") == ("analyst", "responsable")
    assert authz.roles_autorises("8_Mes_Alertes") == ("client",)
    # Le pilotage expose la charge nominative de l'equipe : il est ferme a
    # l'analyste, qui n'a pas a consulter le rendement de ses collegues.
    assert authz.roles_autorises("10_Pilotage") == ("responsable",)


def test_page_inconnue_fermee_par_defaut():
    """Ajouter un ecran sans l'y declarer le ferme, au lieu de l'ouvrir."""
    assert authz.roles_autorises("9_Page_Oubliee") == ()


def _jeu():
    return pd.DataFrame({
        "nameOrig": ["C1", "C2", "C3"],
        "nameDest": ["C9", "C1", "C8"],
        "amount": [10.0, 20.0, 30.0],
    })


# L'administrateur ne figure plus parmi les roles d'analyse : il ne recoit
# aucune ligne nominative, comme un role inconnu.
@pytest.mark.parametrize("role,attendu", [
    ("admin", 0), ("analyst", 3), ("responsable", 3), ("client", 2),
])
def test_filtrage_par_role(role, attendu):
    assert len(authz.filtrer_transactions(_jeu(), role, "C1")) == attendu


def test_client_sans_compte_ne_voit_rien():
    assert authz.filtrer_transactions(_jeu(), "client", "").empty


def test_role_inconnu_ne_voit_rien():
    assert authz.filtrer_transactions(_jeu(), "visiteur", "C1").empty


def test_alerte_d_un_tiers_invisible():
    alerte = {"nameOrig": "C7", "nameDest": "C8"}
    assert authz.alerte_visible(alerte, "analyst")
    assert not authz.alerte_visible(alerte, "client", "C1")
    assert authz.alerte_visible({"nameOrig": "C1", "nameDest": "C8"}, "client", "C1")


# ── 2. Persistance des etats de securite ─────────────────────
def test_revocation_persistee_entre_instances():
    """Un nouveau magasin voit la revocation : elle survit au redemarrage."""
    from src.db.security_store import SecurityStore

    sec.revoke_token("jti-test-persistance", time.time() + 600)
    assert SecurityStore().is_revoked("jti-test-persistance")


def test_jeton_revoque_purge_apres_expiration():
    from src.db.security_store import SecurityStore

    s = SecurityStore()
    s.revoke("jti-perime", time.time() - 1)
    s.purge_revoked()
    assert not s.is_revoked("jti-perime")


def test_identifiants_stockes_haches():
    """Ni l'IP ni le compte ne sont stockes en clair."""
    import sqlite3
    from src.db.security_store import _DEFAULT_DB

    sec.clear_login_attempts("203.0.113.77", "compte-temoin")
    sec.record_failed_login("203.0.113.77", "compte-temoin")
    lignes = [str(r) for r in sqlite3.connect(_DEFAULT_DB).execute(
        "SELECT * FROM login_attempts")]
    assert not any("203.0.113.77" in l or "compte-temoin" in l for l in lignes)
    sec.clear_login_attempts("203.0.113.77", "compte-temoin")


# ── 3. Verrouillage par compte, et non par IP seule ──────────
def test_verrouillage_par_compte_resiste_a_la_distribution():
    """Une tentative par adresse ne declenche aucun verrou IP, mais le compte
    vise doit finir par etre protege."""
    cible = "compte-cible-test"
    sec.clear_login_attempts("0.0.0.0", cible)
    for i in range(sec.MAX_LOGIN_ATTEMPTS):
        ip = f"198.51.100.{i}"
        sec.clear_login_attempts(ip)
        sec.record_failed_login(ip, cible)
        assert not sec.is_login_locked(ip), "une seule tentative ne doit pas verrouiller l'IP"
    assert sec.is_login_locked("198.51.100.200", cible), "le compte doit etre verrouille"
    sec.clear_login_attempts("198.51.100.200", cible)
    for i in range(sec.MAX_LOGIN_ATTEMPTS):
        sec.clear_login_attempts(f"198.51.100.{i}")


def test_proxy_non_fiable_par_defaut():
    """Sans proxy declare, un en-tete transmis ne doit pas etre cru."""
    assert sec.TRUST_PROXY is False


# ── 4. Journal d'audit persiste ──────────────────────────────
def test_audit_enregistre_et_relu():
    from src.db.security_store import SecurityStore

    sec.audit("action_temoin", acteur="mohamed", cible="analyst", ip="10.0.0.1",
              details={"champ": "valeur"})
    entrees = SecurityStore().audit_entries(50, "action_temoin")
    assert entrees and entrees[0]["acteur"] == "mohamed"
    assert "valeur" in entrees[0]["details"]


# ── 5. Cookies et HTTPS ──────────────────────────────────────
def test_cookies_secure_suivent_l_environnement():
    """Secure est lie a HTTPS : faux en developpement, vrai en production."""
    assert sec.COOKIES_SECURE == (sec.IS_PRODUCTION or False)


# ── 6. Integrite du journal d'audit ──────────────────────────
def _copie_journal(tmp_path):
    """Travaille sur une copie : les tests ne doivent pas abimer le vrai journal."""
    import shutil
    from src.db.security_store import _DEFAULT_DB, SecurityStore

    cible = tmp_path / "audit.db"
    shutil.copy(_DEFAULT_DB, cible)
    return SecurityStore(cible), cible


def test_journal_scelle_est_intact(tmp_path):
    magasin, _ = _copie_journal(tmp_path)
    magasin.audit("essai_integrite", acteur="test")
    assert magasin.verifier_integrite()["intacte"]


def test_modification_detectee(tmp_path):
    """Un administrateur ne peut pas reecrire discretement une entree."""
    import sqlite3

    magasin, chemin = _copie_journal(tmp_path)
    magasin.audit("essai_integrite", acteur="test")
    c = sqlite3.connect(chemin)
    cible = c.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
    c.execute("UPDATE audit_log SET acteur = 'autre' WHERE id = ?", (cible,))
    c.commit()
    r = magasin.verifier_integrite()
    assert not r["intacte"] and r["rupture"] == cible
    assert r["motif"] == "contenu modifie"


def test_suppression_detectee(tmp_path):
    import sqlite3

    magasin, chemin = _copie_journal(tmp_path)
    for i in range(3):
        magasin.audit("essai_integrite", acteur=f"test{i}")
    c = sqlite3.connect(chemin)
    ids = [r[0] for r in c.execute("SELECT id FROM audit_log ORDER BY id DESC LIMIT 3")]
    c.execute("DELETE FROM audit_log WHERE id = ?", (ids[1],))
    c.commit()
    r = magasin.verifier_integrite()
    assert not r["intacte"] and r["motif"] == "chainon manquant ou reordonne"


def test_purge_rescelle_et_consigne(tmp_path):
    """Une purge rompt forcement la chaine : elle la rescelle et se consigne."""
    magasin, _ = _copie_journal(tmp_path)
    magasin.audit("essai_integrite", acteur="test")
    n = magasin.purger_audit(retention_jours=0)
    assert n > 0
    assert magasin.verifier_integrite()["intacte"]
    dernieres = magasin.audit_entries(5)
    jalon = [e for e in dernieres if e["action"] == "purge_journal"]
    assert jalon and str(n) in jalon[0]["details"]


# ── 7. Registre d'utilisateurs persiste, sans secret dans le code ────
def test_aucun_mot_de_passe_dans_le_code():
    """Le depot ne doit plus contenir d'identifiant en clair."""

    from conftest import COMPTES, ROOT

    fichiers = [f for d in ("src", "dashboard") for f in (ROOT / d).rglob("*.py")]
    for mdp in COMPTES.values():
        for f in fichiers:
            assert mdp not in f.read_text(encoding="utf-8"), f"{mdp} present dans {f}"


def test_comptes_lus_depuis_la_base():
    from src.db.user_store import UserStore

    comptes = UserStore().all()
    assert {"mohamed", "analyst", "client"} <= set(comptes)
    assert comptes["client"]["account"] and comptes["analyst"]["analyst_name"]


def test_modification_de_compte_persistee(tmp_path):
    """Changer un role doit survivre au processus, et non vivre en memoire."""
    from src.db.user_store import UserStore

    base = tmp_path / "u.db"
    a = UserStore(base, hacher=lambda m: "h:" + m)
    a.set_role("analyst", "admin")
    assert UserStore(base).get("analyst")["role"] == "admin"


# ── 8. Limitation de debit par utilisateur ───────────────────
def test_cle_de_debit_distingue_les_utilisateurs():
    """Derriere un proxy partage, un plafond par IP devient collectif."""
    from starlette.requests import Request

    from src.api.security import cle_de_debit, create_access_token

    def requete(entetes):
        brut = [(k.lower().encode(), v.encode()) for k, v in entetes.items()]
        return Request({"type": "http", "headers": brut, "client": ("10.0.0.1", 1)})

    anonyme = cle_de_debit(requete({}))
    un = cle_de_debit(requete({"Authorization": f"Bearer {create_access_token('u1', 'analyst')}"}))
    deux = cle_de_debit(requete({"Authorization": f"Bearer {create_access_token('u2', 'analyst')}"}))
    assert anonyme.startswith("ip:")
    assert un == "user:u1" and deux == "user:u2" and un != deux


def test_jeton_invalide_retombe_sur_l_adresse():
    from starlette.requests import Request

    from src.api.security import cle_de_debit

    r = Request({"type": "http", "client": ("10.0.0.2", 1),
                 "headers": [(b"authorization", b"Bearer nimportequoi")]})
    assert cle_de_debit(r) == "ip:10.0.0.2"


def test_purge_periodique_du_journal(monkeypatch):
    """La purge existait sans etre appelee : elle tourne desormais au demarrage
    de l'API puis a intervalle regulier, avec la retention configuree."""
    import asyncio
    import src.api.main as m
    from src.db.database import AlertDatabase

    appels = []
    monkeypatch.setattr(m, "purger_audit", lambda j: appels.append(j) or 0)
    monkeypatch.setattr(m, "AUDIT_RETENTION_JOURS", 30)

    async def deux_tours():
        tache = asyncio.create_task(
            m._purger_audit_periodiquement(AlertDatabase(), intervalle_s=0.01)
        )
        await asyncio.sleep(0.05)
        tache.cancel()

    asyncio.run(deux_tours())
    assert len(appels) >= 2 and set(appels) == {30}


def test_purge_desactivee_si_retention_nulle(monkeypatch):
    import asyncio
    import src.api.main as m

    appels = []
    monkeypatch.setattr(m, "purger_audit", lambda j: appels.append(j) or 0)
    monkeypatch.setattr(m, "AUDIT_RETENTION_JOURS", 0)
    from src.db.database import AlertDatabase

    asyncio.run(m._purger_audit_periodiquement(AlertDatabase(), intervalle_s=0.01))
    assert appels == []


# ── Un artefact de modele, un seul lecteur ───────────────────
@pytest.mark.parametrize("artefact", ["cv_results.json", "model_comparison.csv"])
def test_un_artefact_de_modele_n_est_lu_que_par_un_module(artefact):
    """Ces deux fichiers etaient lus par l'ecran Explicabilite ET par IA Metrics,
    qui en presentaient les memes chiffres sous deux formes. Seul IA Metrics les
    signale comme anterieurs a la correction de fuite (section 15), donc seul
    IA Metrics doit les lire : un second lecteur reintroduirait une presentation
    sans cet avertissement.
    """
    from conftest import ROOT

    # `src/train_pipeline.py` les ecrit : c'est leur producteur, pas un lecteur.
    attendu = ["dashboard/utils/ml_metrics.py", "src/train_pipeline.py"]
    lecteurs = sorted(
        # as_posix : sous Windows, relative_to rend des barres inverses.
        f.relative_to(ROOT).as_posix()
        for d in ("src", "dashboard")
        for f in (ROOT / d).rglob("*.py")
        if artefact in f.read_text(encoding="utf-8")
    )
    assert lecteurs == attendu, f"{artefact} cite par {lecteurs}"


# ── Valeurs admises par l'API ────────────────────────────────
@pytest.mark.parametrize("champ,valeur", [("status", "XYZ"), ("client_response", "peut-etre")])
def test_valeur_inconnue_refusee_par_le_schema(champ, valeur):
    """N'importe quelle chaine etait enregistree ; un statut inconnu faisait
    ensuite tomber le formulaire de la page Alertes."""
    from pydantic import ValidationError

    from src.api.schemas import AlertUpdate

    with pytest.raises(ValidationError):
        AlertUpdate(**{champ: valeur})


def test_valeurs_connues_acceptees_par_le_schema():
    from src.api.schemas import AlertUpdate

    assert AlertUpdate(status="FAUX_POSITIF", client_response="").client_response == ""
    assert AlertUpdate(client_response="contestee").status is None


def test_format_des_journaux_ecrit_par_toute_console():
    """« │ » n'existe pas en cp1252 : chaque ligne de journal du dashboard etait
    perdue sous Windows sur une erreur d'encodage."""
    from src.logging_config import LOG_FORMAT

    LOG_FORMAT.encode("cp1252")


# ── Fidelite des doubles de test ─────────────────────────────
#
# La confirmation de reinitialisation n'a jamais fonctionne, et quarante-deux
# tests ne l'ont pas vu : le double `RegistreFactice` portait une methode
# `set_password_hash` que la vraie facade n'a pas (rapport, section 35.3). Le
# code appelant ecrivait donc dans le registre, ce qui passait en test et levait
# `AttributeError` en service.
#
# Un double doit refleter la **surface** de ce qu'il remplace, et non celle dont
# le code appelant aurait besoin : sinon il ne valide plus l'integration, il la
# masque. Ce garde-fou ferme la categorie, pas seulement l'instance.

DOUBLES = [
    ("test_reset_mdp", "RegistreFactice"),
    ("test_durcissement_jetons", "RegistreFactice"),
]


@pytest.mark.parametrize("module,classe", DOUBLES)
def test_un_double_n_offre_rien_que_l_objet_reel_n_ait_pas(module, classe):
    import importlib

    from src.db.user_store import RegistreUtilisateurs

    double = getattr(importlib.import_module(module), classe)
    surface = {m for m in dir(double) if not m.startswith("_")}
    reelle = {m for m in dir(RegistreUtilisateurs) if not m.startswith("_")}

    en_trop = surface - reelle
    assert not en_trop, (
        f"{module}.{classe} offre {sorted(en_trop)}, que RegistreUtilisateurs "
        "n'a pas : un test peut passer sur un comportement impossible en service."
    )
