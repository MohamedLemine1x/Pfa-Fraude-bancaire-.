"""Indicateurs de pilotage de la cellule fraude.

Ces tests portent sur les definitions, pas sur l'affichage : un taux de
traitement faux induirait le responsable en erreur sur la charge reelle de son
equipe, et aucune page ne le rattraperait.
"""

from __future__ import annotations

import pandas as pd
import pytest

from utils import pilotage as P


def _alertes(lignes: list[dict]) -> pd.DataFrame:
    """DataFrame d'alertes avec les colonnes attendues, valeurs par defaut."""
    defaut = {
        "alert_id": "ALT-0", "analyst": "A.Benali", "status": "EN_ATTENTE",
        "risk_level": "ELEVE", "amount": 1000.0, "client_response": "",
        "ml_score": 0.8,
        "created_at": "2026-12-01 08:00:00", "updated_at": "2026-12-01 08:00:00",
    }
    return pd.DataFrame([{**defaut, **ligne} for ligne in lignes])


# ── Analyste non assigne ─────────────────────────────────────
@pytest.mark.parametrize("valeur", [None, float("nan"), "", "   "])
def test_un_dossier_sans_analyste_est_libelle_et_non_masque(valeur):
    """Un dossier que personne n'a pris est precisement ce que le responsable
    doit voir : il ne doit pas disparaitre du regroupement."""
    assert P._analyste(valeur) == P.NON_ASSIGNE


def test_le_nom_de_l_analyste_est_debarrasse_des_espaces():
    assert P._analyste("  S.Ould ") == "S.Ould"


# ── Charge par analyste ──────────────────────────────────────
def test_la_charge_regroupe_par_analyste_et_par_statut():
    al = _alertes([
        {"analyst": "A.Benali", "status": "EN_ATTENTE"},
        {"analyst": "A.Benali", "status": "CONFIRME"},
        {"analyst": "S.Ould", "status": "EN_COURS"},
    ])
    charge = P.charge_par_analyste(al)
    assert charge.loc["A.Benali", "Total"] == 2
    assert charge.loc["A.Benali", "A traiter"] == 1
    assert charge.loc["A.Benali", "Traites"] == 1
    assert charge.loc["S.Ould", "A traiter"] == 1


def test_la_charge_fait_remonter_les_non_assignes_en_ligne_propre():
    al = _alertes([{"analyst": None}, {"analyst": "A.Benali"}])
    charge = P.charge_par_analyste(al)
    assert P.NON_ASSIGNE in charge.index
    assert charge.loc[P.NON_ASSIGNE, "Total"] == 1


def test_la_charge_est_triee_par_dossiers_a_traiter():
    al = _alertes([
        {"analyst": "A.Benali"},
        {"analyst": "S.Ould"}, {"analyst": "S.Ould"},
    ])
    assert P.charge_par_analyste(al).index[0] == "S.Ould"


def test_les_quatre_statuts_sont_toujours_presents():
    """Le graphe empile les quatre statuts : une colonne absente ferait
    disparaitre une serie selon le jeu de donnees du jour."""
    charge = P.charge_par_analyste(_alertes([{"status": "EN_ATTENTE"}]))
    for statut in (*P.OUVERTS, *P.CLOS):
        assert statut in charge.columns


def test_un_denominateur_nul_donne_zero_et_non_nan():
    """Un analyste sans dossier clos ne doit pas afficher NaN."""
    charge = P.charge_par_analyste(_alertes([{"status": "EN_ATTENTE"}]))
    assert charge.iloc[0]["Taux de traitement"] == 0.0
    assert charge.iloc[0]["Taux de faux positifs"] == 0.0


def test_le_taux_de_faux_positifs_ne_porte_que_sur_les_dossiers_clos():
    """Deux clos dont un faux positif font 50 %, meme avec deux dossiers
    ouverts a cote : les inclure diluerait le taux."""
    al = _alertes([
        {"status": "FAUX_POSITIF"}, {"status": "CONFIRME"},
        {"status": "EN_ATTENTE"}, {"status": "EN_COURS"},
    ])
    charge = P.charge_par_analyste(al)
    assert charge.iloc[0]["Taux de faux positifs"] == 50.0
    assert charge.iloc[0]["Taux de traitement"] == 50.0


def test_la_charge_d_un_tableau_vide_est_vide():
    assert P.charge_par_analyste(pd.DataFrame()).empty
    assert P.charge_par_analyste(None).empty


def test_la_charge_ne_declenche_aucun_avertissement_pandas():
    """Le calcul des taux passait par .fillna, deprecie en pandas 3 : il est
    passe par .where, ce qui doit rester vrai."""
    import warnings

    al = _alertes([{"status": "EN_ATTENTE"}, {"status": "CONFIRME"}])
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        P.charge_par_analyste(al)


# ── Delais de traitement ─────────────────────────────────────
def test_le_delai_est_en_heures_entre_ouverture_et_cloture():
    al = _alertes([{"status": "CONFIRME",
                    "created_at": "2026-12-01 08:00:00",
                    "updated_at": "2026-12-01 14:00:00"}])
    assert list(P.delais_de_traitement(al)) == [6.0]


def test_les_dossiers_ouverts_sont_exclus_du_delai():
    """Les compter avec la date du jour ferait bouger la mediane a chaque
    consultation de la page."""
    al = _alertes([
        {"status": "EN_ATTENTE"}, {"status": "EN_COURS"},
        {"status": "CONFIRME", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 10:00:00"},
    ])
    assert list(P.delais_de_traitement(al)) == [2.0]


def test_une_cloture_anterieure_a_l_ouverture_est_ecartee():
    al = _alertes([
        {"status": "CONFIRME", "created_at": "2026-12-01 10:00:00",
         "updated_at": "2026-12-01 08:00:00"},
        {"status": "CONFIRME", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 09:00:00"},
    ])
    assert list(P.delais_de_traitement(al)) == [1.0]


def test_un_horodatage_illisible_est_ecarte_sans_erreur():
    al = _alertes([{"status": "CONFIRME", "updated_at": "pas une date"}])
    assert P.delais_de_traitement(al).empty


def test_le_delai_sans_dossier_clos_est_une_serie_vide():
    assert P.delais_de_traitement(_alertes([{"status": "EN_ATTENTE"}])).empty
    assert P.delais_de_traitement(pd.DataFrame()).empty


# ── Chiffres de tete ─────────────────────────────────────────
def test_les_indicateurs_comptent_ouverts_non_assignes_et_taux():
    al = _alertes([
        {"status": "EN_ATTENTE", "analyst": None},
        {"status": "EN_COURS", "analyst": "S.Ould"},
        {"status": "CONFIRME", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 10:00:00"},
        {"status": "FAUX_POSITIF", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 14:00:00"},
    ])
    ind = P.indicateurs(al)
    assert ind["total"] == 4
    assert ind["a_traiter"] == 2
    assert ind["non_assignes"] == 1
    assert ind["taux_traitement"] == 50.0
    assert ind["delai_median_h"] == 4.0


def test_le_delai_median_est_nul_sans_dossier_clos():
    ind = P.indicateurs(_alertes([{"status": "EN_ATTENTE"}]))
    assert ind["delai_median_h"] is None


def test_la_mediane_resiste_a_un_dossier_tres_ancien():
    """Mediane et non moyenne : un dossier de six mois ne doit pas donner une
    image fausse du quotidien."""
    al = _alertes([
        {"status": "CONFIRME", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 09:00:00"},
        {"status": "CONFIRME", "created_at": "2026-12-01 08:00:00",
         "updated_at": "2026-12-01 10:00:00"},
        {"status": "CONFIRME", "created_at": "2026-06-01 08:00:00",
         "updated_at": "2026-12-01 08:00:00"},
    ])
    assert P.indicateurs(al)["delai_median_h"] == 2.0


def test_les_contestations_ouvertes_sont_comptees():
    al = _alertes([
        {"status": "EN_ATTENTE", "client_response": "contestee"},
        {"status": "CONFIRME", "client_response": "contestee"},
        {"status": "EN_ATTENTE", "client_response": ""},
    ])
    assert P.indicateurs(al)["contestations"] == 1


def test_les_indicateurs_d_un_tableau_vide_sont_a_zero():
    ind = P.indicateurs(pd.DataFrame())
    assert ind["a_traiter"] == 0 and ind["delai_median_h"] is None


# ── Dossiers en souffrance ───────────────────────────────────
def test_les_dossiers_les_plus_anciens_viennent_en_premier():
    al = _alertes([
        {"alert_id": "ALT-recent", "created_at": "2026-12-10 08:00:00"},
        {"alert_id": "ALT-ancien", "created_at": "2026-11-01 08:00:00"},
    ])
    assert list(P.dossiers_les_plus_anciens(al)["alert_id"]) == \
        ["ALT-ancien", "ALT-recent"]


def test_seuls_les_dossiers_ouverts_sont_en_souffrance():
    al = _alertes([{"alert_id": "ALT-clos", "status": "CONFIRME"},
                   {"alert_id": "ALT-ouvert", "status": "EN_ATTENTE"}])
    assert list(P.dossiers_les_plus_anciens(al)["alert_id"]) == ["ALT-ouvert"]


def test_le_nombre_de_dossiers_en_souffrance_est_plafonne():
    al = _alertes([{"alert_id": f"ALT-{i}"} for i in range(20)])
    assert len(P.dossiers_les_plus_anciens(al, top=5)) == 5


def test_aucun_dossier_en_souffrance_sur_un_tableau_vide():
    assert P.dossiers_les_plus_anciens(pd.DataFrame()).empty
