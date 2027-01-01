"""Boucle de contestation client (TODO 1.a a 1.d).

Tests sans serveur : ils portent sur les regles elles-memes (qui est conteste,
dans quel ordre, quel dossier de demonstration), executables en CI.
"""

import pandas as pd
import pytest

from utils.contestation import (a_repondu, contestees_ouvertes,
                                est_contestee, est_reconnue,
                                reponses_ouvertes)


def _alertes(**colonnes) -> pd.DataFrame:
    base = {
        "alert_id": ["A1", "A2", "A3", "A4"],
        "tx_id": ["T1", "T2", "T3", "T4"],
        "ml_score": [0.95, 0.90, 0.55, 0.85],
        "amount": [1000.0, 2000.0, 10.0, 500.0],
        "status": ["EN_ATTENTE", "EN_COURS", "EN_ATTENTE", "CONFIRME"],
        "client_response": ["", None, "contestee", "contestee"],
    }
    base.update(colonnes)
    return pd.DataFrame(base)


# ── Definition d'une contestation ───────────────────────────


def test_est_contestee_tolere_vides_et_espaces():
    al = _alertes(client_response=["", None, " contestee ", "reconnue"])
    assert est_contestee(al).tolist() == [False, False, True, False]


def test_est_contestee_sans_colonne():
    """Base anterieure a la migration, ou donnees fictives : rien n'est conteste."""
    al = _alertes().drop(columns="client_response")
    assert not est_contestee(al).any()


def test_contestees_ouvertes_ignore_les_dossiers_clos():
    """A4 est contestee mais deja confirmee : elle ne sollicite plus personne."""
    assert contestees_ouvertes(_alertes())["alert_id"].tolist() == ["A3"]


# ── 1.a : la contestation passe avant le score ──────────────


def test_file_prioritaire_contestation_en_tete_malgre_un_score_faible():
    from utils.workload import file_prioritaire

    ouverts = _alertes().query("status in ['EN_ATTENTE', 'EN_COURS']")
    file = file_prioritaire(ouverts, top=5)
    # A3 a le plus faible score (0,55) mais elle est contestee.
    assert file["alert_id"].tolist() == ["A3", "A1", "A2"]
    assert file["conteste"].tolist() == [True, False, False]


def test_file_prioritaire_respecte_la_limite():
    from utils.workload import file_prioritaire

    ouverts = _alertes().query("status in ['EN_ATTENTE', 'EN_COURS']")
    assert file_prioritaire(ouverts, top=1)["alert_id"].tolist() == ["A3"]


# ── 1.d : dossier de demonstration ──────────────────────────


@pytest.fixture
def base(tmp_path):
    from src.db.database import AlertDatabase

    db = AlertDatabase(tmp_path / "alerts.db")

    def ajouter(alert_id, compte, score, statut, analyste):
        db.insert_alert({
            "alert_id": alert_id, "tx_id": f"TX-{alert_id}", "risk_level": "ELEVE",
            "amount": 100.0, "nameOrig": compte, "nameDest": "C000",
            "ml_score": score, "type": "TRANSFER", "step": 1, "timestamp": "",
            "status": statut, "analyst": analyste,
        })

    return db, ajouter


def test_dossier_demo_assigne_le_dossier_ouvert_le_plus_risque(base):
    db, ajouter = base
    ajouter("D1", "C1", 0.70, "EN_ATTENTE", "S.Ould")
    ajouter("D2", "C1", 0.95, "CONFIRME", "S.Ould")      # clos : pas rouvert
    ajouter("D3", "C1", 0.80, "EN_COURS", None)
    ajouter("D4", "C2", 0.99, "EN_ATTENTE", None)       # autre compte

    assert db.assurer_dossier_demo("C1", "A.Benali") == "D3"
    d3 = db.get_alert("D3")
    assert (d3["analyst"], d3["status"]) == ("A.Benali", "EN_COURS")
    assert db.get_alert("D2")["status"] == "CONFIRME"


def test_dossier_demo_idempotent(base):
    db, ajouter = base
    ajouter("D1", "C1", 0.70, "EN_ATTENTE", None)
    assert db.assurer_dossier_demo("C1", "A.Benali") == "D1"
    assert db.assurer_dossier_demo("C1", "A.Benali") is None


def test_dossier_demo_rouvre_si_aucun_dossier_ouvert(base):
    """Seul cas ou un dossier clos est rouvert : sinon la demo est impossible."""
    db, ajouter = base
    ajouter("D1", "C1", 0.70, "FAUX_POSITIF", "S.Ould")
    assert db.assurer_dossier_demo("C1", "A.Benali") == "D1"
    assert db.get_alert("D1")["status"] == "EN_ATTENTE"


def test_dossier_demo_sans_alerte_ni_parametre(base):
    db, _ = base
    assert db.assurer_dossier_demo("C1", "A.Benali") is None
    assert db.assurer_dossier_demo("", "A.Benali") is None
    assert db.assurer_dossier_demo("C1", "") is None


# ── Serialisation des alertes du client ──────────────────────
def test_alerte_sans_analyste_serialisable():
    """Avec pandas 3, un analyste NULL devenait NaN et /alerts repondait 500
    pour le client des qu'une de ses alertes n'etait assignee a personne."""
    from src.api.schemas import AlertResponse, enregistrements

    df = pd.DataFrame([
        {"alert_id": "A1", "risk_level": "ELEVE", "amount": 10.0, "nameOrig": "C1",
         "nameDest": "C2", "ml_score": 0.9, "type": "TRANSFER", "step": 1,
         "timestamp": "2024-01-01", "status": "EN_ATTENTE", "analyst": None},
        {"alert_id": "A2", "risk_level": "MODERE", "amount": 5.0, "nameOrig": "C1",
         "nameDest": "C3", "ml_score": 0.6, "type": "CASH_OUT", "step": 2,
         "timestamp": "2024-01-01", "status": "EN_COURS", "analyst": "A.Benali"},
    ])
    alertes = [AlertResponse(**r) for r in enregistrements(df)]
    assert [a.analyst for a in alertes] == [None, "A.Benali"]


def test_champ_texte_manquant_vaut_chaine_vide():
    """`valeur or ""` laissait passer NaN, qui est vrai : le formulaire de
    l'analyste recevait un nombre au lieu d'une chaine."""
    from utils.data_provider import texte

    assert [texte(v) for v in (None, float("nan"), "", "A.Benali")] == ["", "", "", "A.Benali"]


def test_nan_stocke_comme_null(base):
    db, ajouter = base
    ajouter("N1", "C9", 0.9, "EN_ATTENTE", float("nan"))
    assert db.get_alert("N1")["analyst"] is None


def test_formulaire_n_envoie_que_les_champs_modifies():
    """Renvoyer l'analyste affiche faisait passer un commentaire pour une
    reaffectation : l'API refusait l'enregistrement entier."""
    from utils.data_provider import champs_modifies

    ligne = pd.Series({"status": "EN_COURS", "analyst": "S.Ould", "comment": None})
    saisie = {"status": "EN_COURS", "analyst": "S.Ould ", "comment": "Appel du client"}
    assert champs_modifies(ligne, saisie) == {"comment": "Appel du client"}
    assert champs_modifies(ligne, {"status": "EN_COURS", "analyst": "S.Ould", "comment": ""}) == {}


# ── Reconnaissance, pendant de la contestation ──────────────


def test_est_reconnue_tolere_vides_et_espaces():
    al = _alertes(client_response=["", None, " reconnue ", "contestee"])
    assert est_reconnue(al).tolist() == [False, False, True, False]


def test_est_reconnue_tolere_la_colonne_absente():
    """Base anterieure a la migration, ou jeu de donnees fictif."""
    al = _alertes().drop(columns="client_response")
    assert est_reconnue(al).tolist() == [False] * 4


def test_a_repondu_couvre_les_deux_reponses():
    al = _alertes(client_response=["reconnue", "contestee", "", "n'importe quoi"])
    assert a_repondu(al).tolist() == [True, True, False, False]


def test_reponses_ouvertes_ecarte_les_dossiers_clos():
    """Un dossier tranche a recu sa reponse : il ne sollicite plus l'equipe."""
    al = _alertes(client_response=["reconnue", "contestee", "", "contestee"])
    # A4 est CONFIRME dans le jeu de base, donc ecartee. A2 est contestee :
    # elle passe devant A1, qui n'est que reconnue.
    assert reponses_ouvertes(al)["alert_id"].tolist() == ["A2", "A1"]


def test_reponses_ouvertes_place_les_contestations_en_tete():
    """La contestation ouvre une enquete, la reconnaissance invite a clore --
    et ce, meme quand une reconnaissance porte un meilleur score."""
    al = _alertes(client_response=["reconnue", "reconnue", "contestee", "reconnue"],
                  status=["EN_ATTENTE"] * 4,
                  ml_score=[0.99, 0.10, 0.20, 0.85])
    assert reponses_ouvertes(al)["alert_id"].tolist() == ["A3", "A1", "A4", "A2"]


def test_reponses_ouvertes_ordonne_par_score_dans_chaque_groupe():
    al = _alertes(client_response=["contestee", "contestee", "reconnue", "reconnue"],
                  status=["EN_ATTENTE"] * 4,
                  ml_score=[0.10, 0.90, 0.20, 0.80])
    assert reponses_ouvertes(al)["alert_id"].tolist() == ["A2", "A1", "A4", "A3"]


def test_reponses_ouvertes_sur_un_tableau_vide():
    vide = _alertes().iloc[0:0]
    assert reponses_ouvertes(vide).empty


def test_une_reponse_inconnue_ne_sollicite_personne():
    """Seules les deux reponses du formulaire comptent : une valeur inattendue
    -- donnee ancienne, saisie directe en base -- ne doit pas remonter."""
    al = _alertes(client_response=["peut-etre", "", None, ""],
                  status=["EN_ATTENTE"] * 4)
    assert reponses_ouvertes(al).empty
