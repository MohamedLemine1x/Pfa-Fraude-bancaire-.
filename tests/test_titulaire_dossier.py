"""Le titulaire d'un dossier est un compte, plus un nom d'affichage.

`alerts.analyst` ne portait qu'un nom affiche, et cette comparaison decidait
qui pouvait prendre ou rendre un dossier. Deux consequences, constatees en
base :

- **renommer un analyste orphelinisait ses dossiers** : le nom stocke ne
  correspondait plus a personne, et il perdait le droit d'agir sur son propre
  portefeuille ;
- deux analystes homonymes etaient strictement indistinguables.

S'y ajoute un etat de fait : l'amorcage de la demonstration assigne des
dossiers a « S.Ould » et « F.Mansouri », qui n'ont aucun compte. 138 dossiers
designent donc un titulaire inexistant.
"""

import pytest

from src.api.authz import compte_du_nom_affiche, titulaire_du_dossier

REGISTRE = {
    "analyst": {"role": "analyst", "analyst_name": "A.Benali"},
    "autre": {"role": "analyst", "analyst_name": "M.Diop"},
    "responsable": {"role": "responsable", "analyst_name": ""},
    "client": {"role": "client", "analyst_name": ""},
}


# ── Resolution d'un nom vers un compte ──────────────────────


def test_un_nom_connu_se_resout_vers_son_compte():
    assert compte_du_nom_affiche("A.Benali", REGISTRE) == "analyst"


def test_un_nom_inconnu_ne_se_resout_vers_personne():
    """« S.Ould » n'a pas de compte : inventer un titulaire serait pire."""
    assert compte_du_nom_affiche("S.Ould", REGISTRE) == ""


@pytest.mark.parametrize("nom", ["", "   ", None])
def test_un_nom_vide_ne_se_resout_vers_personne(nom):
    assert compte_du_nom_affiche(nom, REGISTRE) == ""


def test_les_roles_sans_nom_d_analyste_ne_captent_pas_le_vide():
    """Responsable et client ont `analyst_name` vide.

    Si un nom vide se resolvait vers le premier compte au nom vide, tout
    dossier libre serait attribue au hasard a un responsable.
    """
    assert compte_du_nom_affiche("", REGISTRE) == ""


def test_le_nom_est_compare_sans_espaces_superflus():
    assert compte_du_nom_affiche("  A.Benali  ", REGISTRE) == "analyst"


# ── Titulaire d'un dossier ──────────────────────────────────


def test_l_identifiant_stocke_prime_sur_le_nom_affiche():
    """C'est tout l'objet du changement : le nom affiche peut deriver."""
    dossier = {"analyst": "ancien nom devenu faux", "analyst_username": "analyst"}
    assert titulaire_du_dossier(dossier, REGISTRE) == "analyst"


def test_un_dossier_ancien_se_resout_par_son_nom():
    """Transition : les dossiers anterieurs n'ont pas d'identifiant."""
    assert titulaire_du_dossier({"analyst": "A.Benali"}, REGISTRE) == "analyst"


def test_renommer_un_analyste_ne_lui_retire_pas_ses_dossiers():
    """Le defaut corrige, enonce directement.

    Le dossier porte l'identifiant ; le registre peut changer le nom affiche
    autant qu'il veut, le titulaire reste le meme.
    """
    dossier = {"analyst": "A.Benali", "analyst_username": "analyst"}
    renomme = dict(REGISTRE, analyst={"role": "analyst", "analyst_name": "A.Benali-Cherif"})
    assert titulaire_du_dossier(dossier, renomme) == "analyst"
    # Sans identifiant, le meme dossier serait devenu orphelin.
    assert titulaire_du_dossier({"analyst": "A.Benali"}, renomme) == ""


def test_deux_homonymes_restent_distincts_par_leur_identifiant():
    homonymes = {
        "analyst": {"role": "analyst", "analyst_name": "A.Benali"},
        "benali2": {"role": "analyst", "analyst_name": "A.Benali"},
    }
    a = {"analyst": "A.Benali", "analyst_username": "analyst"}
    b = {"analyst": "A.Benali", "analyst_username": "benali2"}
    assert titulaire_du_dossier(a, homonymes) != titulaire_du_dossier(b, homonymes)


@pytest.mark.parametrize("dossier", [
    {},
    {"analyst": None},
    {"analyst": "", "analyst_username": ""},
])
def test_un_dossier_libre_n_a_pas_de_titulaire(dossier):
    assert titulaire_du_dossier(dossier, REGISTRE) == ""


# ── Bout en bout par l'API ──────────────────────────────────


def _dossier_libre(api, jeton):
    """Un dossier ouvert et sans analyste, ou None."""
    r = api.get("/api/alerts?limit=500", token=jeton)
    assert r.status_code == 200, r.text
    for a in r.json()["alerts"]:
        if not (a.get("analyst") or "").strip() and a["status"] == "EN_ATTENTE":
            return a
    return None


def test_s_attribuer_un_dossier_enregistre_l_identifiant(api):
    """Les deux champs doivent rester solidaires a l'ecriture."""
    jeton = api.jeton("analyst")
    dossier = _dossier_libre(api, jeton)
    if dossier is None:
        pytest.skip("aucun dossier libre dans la base de demonstration")

    nom = api.get("/api/auth/me", token=jeton).json().get("analyst_name")
    assert nom, "le compte analyste doit porter un nom d'affichage"
    try:
        r = api.post(f"/api/alerts/{dossier['alert_id']}", {"analyst": nom},
                     token=jeton, methode="PATCH")
        assert r.status_code == 200, r.text
        assert r.json()["analyst"] == nom
        assert r.json()["analyst_username"] == "analyst", (
            "l'identifiant n'a pas ete pose en meme temps que le nom affiche"
        )
    finally:
        api.post(f"/api/alerts/{dossier['alert_id']}",
                 {"analyst": "", "status": dossier["status"]},
                 token=api.jeton("responsable"), methode="PATCH")


def test_un_dossier_tenu_par_un_analyste_sans_compte_reste_inappropriable(api):
    """138 dossiers de la demonstration sont dans ce cas.

    Leur titulaire ne se resout vers aucun compte. Les traiter comme libres
    permettrait a un analyste de se les approprier, ce que le responsable seul
    peut faire.
    """
    jeton = api.jeton("analyst")
    r = api.get("/api/alerts?limit=500", token=jeton)
    sans_compte = [a for a in r.json()["alerts"]
                   if (a.get("analyst") or "").strip() in ("S.Ould", "F.Mansouri")]
    if not sans_compte:
        pytest.skip("aucun dossier assigne a un analyste absent du registre")

    cible = sans_compte[0]
    nom = api.get("/api/auth/me", token=jeton).json().get("analyst_name")
    r = api.post(f"/api/alerts/{cible['alert_id']}", {"analyst": nom},
                 token=jeton, methode="PATCH")
    assert r.status_code == 403, (
        f"un analyste a pu prendre le dossier de {cible['analyst']} : {r.text}"
    )
