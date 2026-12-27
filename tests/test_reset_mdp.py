"""Reinitialisation du mot de passe par code a six chiffres (section 28).

Ces tests n'utilisent aucun compte reel : le registre est un double en memoire,
de sorte que la suite ne modifie jamais un mot de passe du depot. C'est aussi ce
qui permet de verifier le plafond d'essais et l'expiration sans attendre.
"""

from __future__ import annotations

import time

import pytest

from src.api import reset_mdp as R


class RegistreFactice:
    """Juste ce dont le service a besoin : lire un compte, poser une empreinte."""

    def __init__(self, comptes: dict) -> None:
        self.comptes = comptes

    def get(self, username):
        return self.comptes.get(username)

    # Volontairement aucune methode d'ecriture : `RegistreUtilisateurs` n'en a
    # pas non plus. Le double en portait une, et c'est ce qui a laisse passer
    # la panne — le service ecrivait dans le registre, ce que la vraie facade
    # refuse. L'ecriture passe desormais par `enregistrer`.


@pytest.fixture
def service():
    registre = RegistreFactice({
        "client": {"role": "client", "active": True},
        "client2": {"role": "client", "active": True},
        "inactif": {"role": "client", "active": False},
        "analyst": {"role": "analyst", "active": True},
        "responsable": {"role": "responsable", "active": True},
        "mohamed": {"role": "admin", "active": True},
    })
    fermees = []
    ecrits = {}

    def enregistrer(username, mot_de_passe):
        if username not in registre.comptes:
            return False
        ecrits[username] = mot_de_passe
        return True

    s = R.ServiceReinitialisation(
        registre, enregistrer=enregistrer,
        fermer_sessions=lambda u: fermees.append(u) or 1,
    )
    s.registre, s.fermees, s.ecrits = registre, fermees, ecrits
    return s


BON_MDP = "MotDePasseSolide1"


# ── Qui y a droit ────────────────────────────────────────────
def test_le_client_obtient_un_code(service):
    r = service.demander("client")
    assert r.accepte and r.code and len(r.code) == R.CODE_CHIFFRES
    assert r.code.isdigit()


@pytest.mark.parametrize("compte", ["analyst", "responsable", "mohamed"])
def test_les_comptes_internes_n_y_ont_pas_droit(service, compte):
    """Ces comptes accedent aux donnees de tous les clients : la recuperation en
    libre-service, sur un canal non verifie, ne convient pas a ce niveau d'acces.
    Ils passent par l'ecran Supervision, donc par un collegue identifie."""
    r = service.demander(compte)
    assert not r.accepte and r.code is None


def test_un_compte_desactive_n_obtient_pas_de_code(service):
    assert not service.demander("inactif").accepte


def test_un_compte_inconnu_n_obtient_pas_de_code(service):
    assert not service.demander("personne").accepte


def test_le_motif_de_refus_ne_sort_pas_du_service(service):
    """Le motif sert au journal et au terminal. L'API doit repondre la meme
    chose dans tous les cas, sinon la page devient un annuaire des comptes et
    revele le role de chacun."""
    for compte in ("personne", "analyst", "inactif"):
        r = service.demander(compte)
        assert r.code is None, "aucun code ne doit filtrer vers l'appelant"


# ── Le code lui-meme ─────────────────────────────────────────
def test_le_code_n_est_jamais_conserve_en_clair(service):
    code = service.demander("client").code
    stocke = service._demandes["client"]
    assert code not in stocke.empreinte
    assert len(stocke.empreinte) == 64


def test_deux_comptes_n_ont_pas_la_meme_empreinte_pour_un_meme_code(service):
    """L'empreinte est salee par le compte : un code valide pour l'un ne doit
    pas pouvoir servir a l'autre, et six chiffres ne doivent pas se retrouver
    par une table precalculee."""
    assert R._empreinte("123456", "client") != R._empreinte("123456", "client2")


def test_une_nouvelle_demande_remplace_la_precedente(service):
    premier = service.demander("client").code
    service._demandes["client"].cree_a -= R.DELAI_ENTRE_DEMANDES + 1
    second = service.demander("client").code
    assert second and premier != second
    assert service.confirmer("client", premier, BON_MDP).accepte is False
    assert service.confirmer("client", second, BON_MDP).accepte is True


def test_les_demandes_rapprochees_sont_refusees(service):
    assert service.demander("client").accepte
    r = service.demander("client")
    assert not r.accepte and "rapprochee" in r.motif


# ── Confirmation ─────────────────────────────────────────────
def test_le_bon_code_change_le_mot_de_passe(service):
    code = service.demander("client").code
    r = service.confirmer("client", code, BON_MDP)
    assert r.accepte
    assert service.ecrits["client"] == BON_MDP


def test_les_sessions_sont_fermees_apres_le_changement(service):
    """Changer le mot de passe sans fermer les sessions laisserait une session
    volee active : c'est souvent la raison meme du changement."""
    code = service.demander("client").code
    service.confirmer("client", code, BON_MDP)
    assert service.fermees == ["client"]


def test_le_code_ne_sert_qu_une_fois(service):
    code = service.demander("client").code
    assert service.confirmer("client", code, BON_MDP).accepte
    assert not service.confirmer("client", code, "AutreMotDePasse1").accepte


def test_un_code_expire_est_refuse(service):
    code = service.demander("client").code
    service._demandes["client"].expire_a = time.time() - 1
    r = service.confirmer("client", code, BON_MDP)
    assert not r.accepte and "expire" in r.motif
    assert "client" not in service._demandes


def test_le_plafond_d_essais_detruit_le_code(service):
    """Un million de combinaisons se parcourt en quelques minutes : sans
    plafond, le code ne protege rien."""
    code = service.demander("client").code
    for _ in range(R.MAX_TENTATIVES):
        assert not service.confirmer("client", "000000", BON_MDP).accepte
    assert "client" not in service._demandes
    # Meme le bon code ne sert plus : il faut en redemander un.
    assert not service.confirmer("client", code, BON_MDP).accepte


def test_le_nombre_d_essais_restants_est_annonce(service):
    service.demander("client")
    r = service.confirmer("client", "000000", BON_MDP)
    assert "restant" in r.motif


def test_le_code_d_un_autre_compte_ne_vaut_rien(service):
    code = service.demander("client").code
    service.demander("client2")
    assert not service.confirmer("client2", code, BON_MDP).accepte


def test_sans_demande_aucune_confirmation(service):
    r = service.confirmer("client", "123456", BON_MDP)
    assert not r.accepte and "aucun code" in r.motif


def test_un_compte_devenu_ineligible_est_refuse_a_la_confirmation(service):
    """Le compte a pu etre desactive entre la demande et la confirmation."""
    code = service.demander("client").code
    service.registre.comptes["client"]["active"] = False
    r = service.confirmer("client", code, BON_MDP)
    assert not r.accepte and "ineligible" in r.motif
    assert "client" not in service.ecrits


def test_le_code_tolere_les_espaces_autour(service):
    code = service.demander("client").code
    assert service.confirmer("client", f"  {code} ", BON_MDP).accepte


# ── Politique de mot de passe ────────────────────────────────
@pytest.mark.parametrize("mdp", ["court", "a" * 11, ""])
def test_un_mot_de_passe_trop_court_est_refuse(mdp):
    assert R.valider_mot_de_passe(mdp)


def test_les_espaces_de_bord_sont_refuses():
    assert R.valider_mot_de_passe(" MotDePasseSolide1 ")


def test_un_mot_de_passe_conforme_passe():
    assert R.valider_mot_de_passe(BON_MDP) is None


def test_un_mot_de_passe_refuse_ne_consomme_pas_le_code(service):
    """Une faute de frappe sur le nouveau mot de passe ne doit pas obliger a
    redemander un code : le refus porte sur le choix, pas sur l'identite."""
    code = service.demander("client").code
    assert not service.confirmer("client", code, "court").accepte
    assert service._demandes["client"].tentatives == 0
    assert service.confirmer("client", code, BON_MDP).accepte


# ── Entretien ────────────────────────────────────────────────
def test_les_codes_expires_sont_purges(service):
    service.demander("client")
    service.demander("client2")
    assert service.en_attente() == 2
    for d in service._demandes.values():
        d.expire_a = time.time() - 1
    assert service.en_attente() == 0


# ── Couche HTTP ──────────────────────────────────────────────
#
# Le chemin nominal (confirmation reussie) n'est pas rejoue ici : il changerait
# pour de bon le mot de passe du compte `client`, et le mot de passe d'amorcage
# de `.env` ne repasserait pas la politique de douze caracteres, donc la
# procedure de demonstration serait irrecuperable (cf. section 27.4). Il est
# couvert par les tests du service, qui travaillent sur un registre factice.

COMPTES_INTERNES = ["analyst", "responsable", "mohamed"]


# L'API voit 127.0.0.1 ou ::1 selon l'interface sur laquelle elle ecoute : les
# compteurs sont indexes sur cette adresse, on nettoie donc les deux formes.
# « testclient » est l'adresse que presente TestClient, sous laquelle
# l'application est desormais portee (conftest.py). Sans elle, les compteurs
# de reinitialisation restaient verrouilles et ces tests repondaient 429.
BOUCLES_LOCALES = ("127.0.0.1", "::1", "localhost", "testclient")


def _remettre_a_zero():
    from src.api import security as sec

    for ip in BOUCLES_LOCALES:
        for compte in ["client", "inconnu", *COMPTES_INTERNES]:
            sec.clear_reset_attempts(ip, compte)
            sec.clear_login_attempts(ip, compte)


@pytest.fixture
def ip_propre():
    """Compteurs de reinitialisation remis a zero avant et apres."""
    _remettre_a_zero()
    yield
    _remettre_a_zero()


@pytest.mark.parametrize("compte", ["client", "inconnu", *COMPTES_INTERNES])
def test_la_demande_repond_la_meme_chose_pour_tout_compte(api, ip_propre, compte):
    """Annoncer « compte inconnu » ferait de cette page un annuaire des comptes,
    et « reserve aux clients » revelerait le role de chacun."""
    r = api.post("/api/auth/reset/request", {"username": compte})
    assert r.status_code == 200
    assert r.json()["message"], "la reponse doit etre identique, pas vide"


def test_toutes_les_reponses_de_demande_sont_identiques(api, ip_propre):
    reponses = {
        api.post("/api/auth/reset/request", {"username": c}).json()["message"]
        for c in ["client", "inconnu", *COMPTES_INTERNES]
    }
    assert len(reponses) == 1, f"reponses distinctes : {reponses}"


@pytest.mark.parametrize("compte", COMPTES_INTERNES)
def test_aucun_code_n_est_emis_pour_un_compte_interne(api, ip_propre, compte):
    """La reponse est identique, mais aucun code n'existe : la confirmation le
    montre sans rien dire du compte."""
    api.post("/api/auth/reset/request", {"username": compte})
    r = api.post("/api/auth/reset/confirm",
                 {"username": compte, "code": "123456",
                  "new_password": "MotDePasseSolide1"})
    assert r.status_code == 400
    assert "aucun code" in r.json()["detail"]


def test_le_refus_est_le_meme_pour_un_compte_interne_et_un_compte_inconnu(api, ip_propre):
    def refus(compte):
        api.post("/api/auth/reset/request", {"username": compte})
        return api.post("/api/auth/reset/confirm",
                        {"username": compte, "code": "123456",
                         "new_password": "MotDePasseSolide1"}).json()["detail"]

    assert refus("analyst") == refus("inconnu")


def test_un_mot_de_passe_hors_politique_est_refuse_par_l_api(api, ip_propre):
    api.post("/api/auth/reset/request", {"username": "client"})
    r = api.post("/api/auth/reset/confirm",
                 {"username": "client", "code": "000000", "new_password": "court"})
    assert r.status_code == 400 and "12 caracteres" in r.json()["detail"]


def test_un_code_errone_est_refuse_et_decompte(api, ip_propre):
    api.post("/api/auth/reset/request", {"username": "client"})
    r = api.post("/api/auth/reset/confirm",
                 {"username": "client", "code": "000000",
                  "new_password": "MotDePasseSolide1"})
    assert r.status_code == 400
    assert "essai" in r.json()["detail"]


def test_les_refus_de_reset_ne_verrouillent_pas_la_connexion(api, ip_propre):
    """La page partageait le compteur de la connexion : cinq saisies refusees y
    fermaient l'acces au dashboard pour quinze minutes, a l'auteur comme a toute
    personne derriere la meme adresse.

    Le test visait le compte `client` et son mot de passe de `.env`. Il tombait
    donc des qu'une reinitialisation desynchronisait les deux — ce qui est
    arrive — en signalant un verrou la ou il n'y avait qu'un mot de passe
    different. Un compte client jetable ne depend de rien.
    """
    import secrets

    from src.api import security as sec

    nom = f"test_reset_{secrets.token_hex(4)}"
    mdp = f"MdpDeTest{secrets.token_hex(6)}"
    sec._users.create(nom, sec.hash_password(mdp), "client", account="C000000000")
    try:
        api.post("/api/auth/reset/request", {"username": nom})
        for _ in range(5):
            api.post("/api/auth/reset/confirm",
                     {"username": nom, "code": "000000",
                      "new_password": "MotDePasseSolide1"})

        r = api.post("/api/auth/login", {"username": nom, "password": mdp})
        assert r.status_code == 200, (
            f"la connexion est verrouillee par des refus de reinitialisation : {r.text}"
        )
    finally:
        sec._users.delete(nom)
        for ip in BOUCLES_LOCALES:
            sec.clear_reset_attempts(ip, nom)
            sec.clear_login_attempts(ip, nom)


def test_la_demande_est_tracee_avec_son_motif(api, ip_propre):
    """L'administrateur doit pouvoir lire, dans le journal d'audit, ce que le
    demandeur n'apprend pas."""
    from src.api import security as sec

    api.post("/api/auth/reset/request", {"username": "analyst"})
    entrees = sec.audit_entries(limit=20, action="reset_demande")
    assert any(e["acteur"] == "analyst" for e in entrees)


# ── Le cablage reel, et non un double ───────────────────────
#
# Tous les tests ci-dessus passent par `RegistreFactice`. Celui-ci portait une
# methode `set_password_hash` que la vraie facade `RegistreUtilisateurs` n'a
# pas : le service ecrivait donc dans le registre en test, et levait
# `AttributeError` en service. La confirmation repondait 500, la connexion etait
# reinitialisee, et le front affichait « Le serveur ne repond pas ».
#
# Le chemin fautif etait le seul jamais eprouve de bout en bout : les tests HTTP
# s'arretaient volontairement avant une confirmation reussie, pour ne pas
# changer le mot de passe du compte `client`. Un compte jetable leve cette
# reserve.

def test_la_facade_du_registre_n_a_aucune_methode_d_ecriture():
    """Garde-fou : si une ecriture y etait ajoutee, le service pourrait de
    nouveau s'en servir et contourner le hachage, la trace et la fermeture des
    sessions que `security.set_user_password` assure."""
    from src.db.user_store import RegistreUtilisateurs

    publiques = {m for m in dir(RegistreUtilisateurs) if not m.startswith("_")}
    assert publiques == {"get", "items", "keys", "values"}, publiques


def test_le_service_de_lapi_ecrit_sans_toucher_au_registre():
    """Le service reellement instancie par l'API doit aboutir sur un compte
    client jetable : c'est le cas qui repondait 500."""
    import secrets

    from src.api import main as m
    from src.api import security as sec

    nom = f"test_reset_{secrets.token_hex(4)}"
    sec._users.create(nom, "empreinte-factice", "client", account="C000000000")
    try:
        demande = m._reset.demander(nom)
        assert demande.accepte and demande.code, demande.motif

        nouveau = "MotDePasseJetable99"
        resultat = m._reset.confirmer(nom, demande.code, nouveau)
        assert resultat.accepte, resultat.motif

        # L'empreinte stockee doit correspondre au mot de passe choisi.
        assert sec.verify_password(nouveau, sec._USERS.get(nom)["password_hash"])
    finally:
        sec._users.delete(nom)


def test_un_compte_disparu_entre_les_deux_etapes_ne_consomme_pas_le_code(service):
    """`enregistrer` peut echouer si le compte est supprime apres la demande :
    le refus doit etre propre, pas une exception."""
    demande = service.demander("client")
    del service.registre.comptes["client"]
    resultat = service.confirmer("client", demande.code, BON_MDP)
    assert not resultat.accepte
