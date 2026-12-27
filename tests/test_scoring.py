"""Le scoring : assemblage des variables, et dossiers nes d'une prediction.

`/predict` n'avait jamais abouti. Le service reconstruisait a la main une
fusion que `src/graph/` fournit, et la reconstruisait faux : les variables de
graphe etaient jointes `on="nameOrig"` contre une table indexee par `account`,
donc KeyError, donc 500 -- et le front affichait « Le serveur ne repond pas ».
Trois autres defauts se cachaient derriere celui-la (section 38 du rapport).

Les tests qui exigent le modele et ses artefacts sont ignores a leur absence :
ils ne sont pas dans le depot. Les autres portent sur la logique seule.
"""

import sqlite3
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from src.api.fraud_service import ORIGINE_PAYSIM, FraudDetectionService

PROCESSED = "data/processed"
MODELS = "models"

# Deux comptes presents dans le graphe d'entrainement, et un qui n'y est pas.
CONNUS = ("C1013293880", "C174326515")
INCONNU = "C999999999"


def _transaction(orig=CONNUS[0], dest=CONNUS[1], step=1, montant=181.0):
    return {
        "step": step, "type": "TRANSFER", "amount": montant,
        "nameOrig": orig, "nameDest": dest,
        "oldbalanceOrg": montant, "newbalanceOrig": 0.0,
        "oldbalanceDest": 0.0, "newbalanceDest": 0.0,
    }


@pytest.fixture(scope="module")
def service():
    from pathlib import Path

    if not FraudDetectionService.model_available(MODELS):
        pytest.skip("models/best_model.joblib absent")
    if not (Path(PROCESSED) / "graph_features.parquet").exists():
        pytest.skip("variables de graphe absentes")
    return FraudDetectionService(
        model_path=f"{MODELS}/best_model.joblib",
        feature_names_path=f"{MODELS}/feature_names.json",
        graph_features_path=f"{PROCESSED}/graph_features.parquet",
        node2vec_path=f"{PROCESSED}/node2vec_embeddings.parquet",
        frequency_dir=PROCESSED,
    )


# ── Assemblage des variables ────────────────────────────────


def test_le_scoring_aboutit_sur_une_transaction_nue(service):
    """Le defaut d'origine : cet appel levait KeyError('nameOrig')."""
    out = service.score_transactions(pd.DataFrame([_transaction()]))
    assert 0.0 <= out["ml_score"].iloc[0] <= 1.0
    assert out["risk_level"].iloc[0] in {"FAIBLE", "MODERE", "ELEVE"}


def test_les_variables_de_graphe_sont_jointes_des_deux_cotes(service):
    """Le modele attend `orig_*` **et** `dest_*` : une seule jointure ne suffit pas.

    L'assertion porte sur l'egalite avec la table, pas sur « non nul » : un
    `in_degree` de 0 est la valeur juste pour un compte qui ne fait qu'emettre,
    et un test qui l'interdirait echouerait sur du code correct.
    """
    f = service.assembler_variables(pd.DataFrame([_transaction()]))
    table = service.graph_features
    for cote, compte in (("orig", CONNUS[0]), ("dest", CONNUS[1])):
        for variable in ("in_degree", "out_degree", "pagerank", "betweenness"):
            col = f"{cote}_{variable}"
            assert col in f.columns, f"{col} absente de l'assemblage"
            assert f[col].iloc[0] == pytest.approx(table.loc[compte, variable]), (
                f"{col} ne vient pas de la ligne de {compte}"
            )
    assert f["orig_pagerank"].iloc[0] != f["dest_pagerank"].iloc[0], (
        "les deux cotes portent la meme ligne : jointure unique"
    )


def test_les_plongements_node2vec_sont_joints_des_deux_cotes(service):
    f = service.assembler_variables(pd.DataFrame([_transaction()]))
    orig = [f[f"orig_n2v_{i}"].iloc[0] for i in range(16)]
    dest = [f[f"dest_n2v_{i}"].iloc[0] for i in range(16)]
    assert any(v != 0 for v in orig) and any(v != 0 for v in dest)
    assert orig != dest, "les deux cotes recoivent le meme vecteur : jointure unique"


def test_un_compte_inconnu_du_graphe_recoit_zero_et_non_une_erreur(service):
    f = service.assembler_variables(
        pd.DataFrame([_transaction(orig=INCONNU, dest="M1111")])
    )
    assert f["orig_pagerank"].iloc[0] == 0
    assert not f.isna().any().any(), "des valeurs manquantes subsistent"


def test_les_tables_de_frequence_sont_chargees(service):
    """Leur absence faisait basculer 114 verdicts sur 5000 (section 38.4)."""
    assert service.freq_maps, "tables de frequence non chargees"
    assert set(service.freq_maps) == {"orig_stats", "dest_stats"}


def test_les_variables_de_frequence_atteignent_la_matrice(service):
    f = service.assembler_variables(pd.DataFrame([_transaction()]))
    for col in ("orig_tx_count", "orig_avg_amount", "dest_tx_count", "dest_avg_amount"):
        assert col in f.columns


# ── Alignement des colonnes ─────────────────────────────────


def test_les_colonnes_sont_rendues_dans_l_ordre_du_modele(service):
    f = service.assembler_variables(pd.DataFrame([_transaction()]))
    assert service.colonnes_du_modele(f) == list(service.feature_names)


def test_une_colonne_absente_est_posee_a_zero_et_non_retiree(service):
    """Le defaut silencieux : ne garder que les colonnes presentes.

    Retirer une colonne decale toutes les suivantes. Le modele rend alors un
    score plausible et faux, sans que rien ne le signale.
    """
    f = service.assembler_variables(pd.DataFrame([_transaction()]))
    attendu = list(service.feature_names)
    f = f.drop(columns=["dest_pagerank", "orig_n2v_3"])
    cols = service.colonnes_du_modele(f)
    assert cols == attendu, "l'ordre du modele n'est pas preserve"
    assert f["dest_pagerank"].iloc[0] == 0


def test_le_scoring_discrimine(service):
    """Un modele qui rend la meme probabilite partout ne hierarchise rien."""
    df = pd.DataFrame([
        _transaction(),
        {"step": 300, "type": "PAYMENT", "amount": 42.5, "nameOrig": INCONNU,
         "nameDest": "M1111", "oldbalanceOrg": 5000.0, "newbalanceOrig": 4957.5,
         "oldbalanceDest": 0.0, "newbalanceDest": 0.0},
    ])
    scores = service.score_transactions(df)["ml_score"].tolist()
    assert scores[0] > scores[1]
    assert scores[0] - scores[1] > 0.5


def test_le_service_reproduit_les_scores_de_l_echantillon(service):
    """Garde-fou de derive : meme chaine, memes scores qu'a l'entrainement.

    L'echantillon du tableau de bord porte les scores calcules par
    `src/rebuild_dashboard_sample.py`. Celui-ci calcule ses tables de frequence
    sur **tout** le jeu, l'API sur la seule periode d'entrainement : un residu
    de 12 lignes sur 5000 est attendu et vient de la, pas du service.
    """
    from pathlib import Path

    chemin = Path(PROCESSED) / "dashboard_sample.parquet"
    if not chemin.exists():
        pytest.skip("dashboard_sample.parquet absent")
    ech = pd.read_parquet(chemin)
    ref = ech["ml_score"].to_numpy()
    obtenu = service.score_transactions(ech)["ml_score"].to_numpy()
    assert np.abs(obtenu - ref).mean() < 0.01
    assert ((obtenu >= 0.5) != (ref >= 0.5)).sum() <= 20


# ── Dossiers nes d'une prediction ───────────────────────────


def _scoree(**kw):
    base = {"ml_score": 0.9, "risk_level": "ELEVE"}
    base.update(_transaction())
    base.update(kw)
    return pd.DataFrame([base])


def test_l_horodatage_est_deduit_du_step_quand_il_manque():
    """Une requete de prediction ne porte pas de colonne `timestamp`."""
    s = FraudDetectionService.__new__(FraudDetectionService)
    alertes = FraudDetectionService.get_alerts(s, _scoree(step=5))
    attendu = str(ORIGINE_PAYSIM.replace(hour=5))
    assert alertes["timestamp"].iloc[0] == attendu


def test_un_horodatage_fourni_est_conserve():
    s = FraudDetectionService.__new__(FraudDetectionService)
    alertes = FraudDetectionService.get_alerts(
        s, _scoree(timestamp=datetime(2025, 6, 1, 12))
    )
    assert alertes["timestamp"].iloc[0].startswith("2025-06-01 12:00")


def test_une_alerte_predite_nait_en_attente_et_sans_analyste():
    """Le tirage au sort appartient a l'amorcage de la demonstration.

    Applique a une prediction reelle, il inventait un dossier deja instruit --
    parfois CONFIRME -- et l'attribuait a un analyste au hasard.
    """
    s = FraudDetectionService.__new__(FraudDetectionService)
    alertes = FraudDetectionService.get_alerts(s, _scoree(), amorcage=False)
    assert alertes["status"].iloc[0] == "EN_ATTENTE"
    assert alertes["analyst"].iloc[0] is None


def test_l_amorcage_garde_son_tirage():
    s = FraudDetectionService.__new__(FraudDetectionService)
    df = pd.concat([_scoree() for _ in range(20)], ignore_index=True)
    alertes = FraudDetectionService.get_alerts(s, df)
    assert len(set(alertes["status"])) > 1, "l'amorcage ne peuple plus le tableau"


def test_le_prefixe_evite_la_collision_avec_les_alertes_d_amorcage():
    """`INSERT OR IGNORE` perdait en silence toute alerte deja numerotee."""
    s = FraudDetectionService.__new__(FraudDetectionService)
    amorce = FraudDetectionService.get_alerts(s, _scoree())
    predite = FraudDetectionService.get_alerts(
        s, _scoree(), prefixe="ALT-P20260101-", premier=1, amorcage=False
    )
    assert amorce["alert_id"].iloc[0] == "ALT-1000"
    assert predite["alert_id"].iloc[0] == "ALT-P20260101-1"
    assert not set(amorce["alert_id"]) & set(predite["alert_id"])


def test_le_seuil_filtre_les_transactions_sans_risque():
    s = FraudDetectionService.__new__(FraudDetectionService)
    df = pd.concat([_scoree(ml_score=0.1), _scoree(ml_score=0.9)], ignore_index=True)
    assert len(FraudDetectionService.get_alerts(s, df, threshold=0.5)) == 1


# ── Bout en bout par l'API ──────────────────────────────────


def test_predict_repond_200_et_score(api):
    if not FraudDetectionService.model_available(MODELS):
        pytest.skip("models/best_model.joblib absent")
    jeton = api.jeton("analyst")
    r = api.post("/predict", {"transactions": [_transaction()]}, token=jeton)
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["count"] == 1
    assert corps["scored_transactions"][0]["risk_level"] in {"FAIBLE", "MODERE", "ELEVE"}


def test_predict_enregistre_un_dossier_instruisible(api):
    """Une alerte predite doit etre retrouvable, donc ne pas entrer en collision."""
    if not FraudDetectionService.model_available(MODELS):
        pytest.skip("models/best_model.joblib absent")
    jeton = api.jeton("analyst")
    try:
        r = api.post("/predict", {"transactions": [_transaction()]}, token=jeton)
        assert r.status_code == 200, r.text
        assert r.json()["scored_transactions"][0]["ml_score"] >= 0.5, (
            "la transaction de reference n'est plus jugee risquee : test a revoir"
        )
        with sqlite3.connect("data/alerts.db") as conn:
            lignes = conn.execute(
                "SELECT status, analyst FROM alerts WHERE alert_id LIKE 'ALT-P%'"
            ).fetchall()
        assert lignes, "l'alerte predite n'a pas ete enregistree"
        assert all(s == "EN_ATTENTE" and a is None for s, a in lignes)
    finally:
        with sqlite3.connect("data/alerts.db") as conn:
            conn.execute("DELETE FROM alerts WHERE alert_id LIKE 'ALT-P%'")


# ── Tracabilite du modele ───────────────────────────────────


def test_la_version_du_modele_est_calculee_sur_son_contenu(service):
    """Aucun artefact ne porte de numero de version.

    `best_model.json` contient des metriques, pas une identite. Lire une
    version dans ce fichier la rendrait mensongere des qu'un `.joblib` serait
    remplace sans mise a jour du JSON. Elle est donc calculee sur le contenu
    du modele servi.
    """
    assert service.model_version
    nom, _, empreinte = service.model_version.partition("@")
    assert nom == type(service.model).__name__
    assert len(empreinte) == 12 and all(c in "0123456789abcdef" for c in empreinte)


def test_deux_chargements_du_meme_modele_donnent_la_meme_version(service):
    """Sinon la version ne relierait rien : elle changerait a chaque demarrage."""
    from src.api.fraud_service import FraudDetectionService

    autre = FraudDetectionService(
        model_path=f"{MODELS}/best_model.joblib",
        feature_names_path=f"{MODELS}/feature_names.json",
    )
    assert autre.model_version == service.model_version


def test_un_modele_different_donne_une_version_differente(service, tmp_path):
    """Le point de la tracabilite : un reentrainement doit se voir."""
    from src.api.fraud_service import empreinte_modele

    copie = tmp_path / "modifie.joblib"
    copie.write_bytes(service.model_path.read_bytes() + b"\x00")
    assert empreinte_modele(copie) != empreinte_modele(service.model_path)


def test_chaque_alerte_porte_la_version_qui_l_a_classee(service):
    alertes = service.get_alerts(_scoree())
    assert alertes["model_version"].iloc[0] == service.model_version


def test_un_service_sans_modele_charge_n_invente_pas_de_version():
    """Les doubles de test obtiennent une chaine vide, pas une valeur plausible.

    Un dossier sans version est un fait qu'on peut constater ; un dossier
    portant une version inventee est un fait faux, et il se propagerait a
    l'audit.
    """
    from src.api.fraud_service import FraudDetectionService

    double = FraudDetectionService.__new__(FraudDetectionService)
    assert double.model_version == ""
    alertes = FraudDetectionService.get_alerts(double, _scoree())
    assert alertes["model_version"].iloc[0] == ""


def test_l_api_expose_la_version_du_modele(api):
    if not FraudDetectionService.model_available(MODELS):
        pytest.skip("models/best_model.joblib absent")
    r = api.get("/api/model/info", token=api.jeton("analyst"))
    assert r.status_code == 200, r.text
    assert r.json()["model_version"], "la version n'est pas exposee"
