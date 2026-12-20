"""Registre des executions d'entrainement (page IA Metrics).

Tests sans serveur : ils portent sur la lecture des artefacts de `models/` et
sur la regle la plus importante de cette page — distinguer les executions
anterieures a la correction de la fuite de donnees de celle qui est servie par
l'API. Afficher les unes comme les autres laisserait croire a un modele
parfait (section 15 du rapport).
"""

import json

import pytest

from utils import ml_metrics as M


# ── Lecture des artefacts reels ─────────────────────────────


def test_execution_de_production_est_unique_et_non_fuitee():
    if M.execution_production() is None:
        pytest.skip("models/best_model.json absent")
    prod = [e for e in M.toutes_executions() if e.production]
    assert len(prod) == 1
    assert not prod[0].fuite
    assert prod[0].statut == "Production"


def test_les_executions_du_benchmark_sont_marquees_fuitees():
    """`model_comparison.csv` date d'avant la correction : tout y vaut 1,000."""
    benchmark = M.executions_benchmark()
    if not benchmark:
        pytest.skip("models/model_comparison.csv absent")
    assert all(e.fuite for e in benchmark)
    assert all(not e.production for e in benchmark)


def test_la_production_n_atteint_pas_des_metriques_parfaites():
    """Garde-fou : une metrique a 1,000 en production signalerait une fuite."""
    prod = M.execution_production()
    if not prod:
        pytest.skip("models/best_model.json absent")
    assert prod.metrique("auc_pr") < 1.0


def test_tableau_contient_une_ligne_par_execution():
    executions = M.toutes_executions()
    if not executions:
        # Sans artefact (clone neuf, integration continue), le tableau est vide
        # et n'a pas de colonnes : rien a verifier.
        pytest.skip("aucun artefact dans models/")
    df = M.tableau(executions)
    assert len(df) == len(executions)
    for libelle in M.LIBELLES_METRIQUES.values():
        assert libelle in df.columns


def test_ecart_avant_apres_est_negatif_sur_le_rappel():
    """La correction fait baisser les metriques : c'est le propos de la page."""
    ecarts = M.ecart_production_vs_fuite()
    if not ecarts:
        pytest.skip("sauvegarde d'avant correction absente")
    avant, apres = ecarts["recall"]
    assert avant == 1.0 and apres < avant


def test_provenance_du_benchmark_etablie_par_le_seuil():
    """Le seuil de la sauvegarde d'avant correction est celui du benchmark.

    C'est ce qui etablit que `model_comparison.csv` vient du meme entrainement,
    et donc qu'il est lui aussi anterieur a la correction.
    """
    avant = M.execution_avant_correction()
    benchmark = {e.id: e for e in M.executions_benchmark()}
    if not avant or "xgboost-test" not in benchmark:
        pytest.skip("artefacts absents")
    assert avant.params["seuil"] == benchmark["xgboost-test"].params["seuil"]


# ── Robustesse ──────────────────────────────────────────────


def test_artefact_absent_n_interrompt_pas_la_page(monkeypatch, tmp_path):
    monkeypatch.setattr(M, "FICHIER_PRODUCTION", tmp_path / "absent.json")
    monkeypatch.setattr(M, "FICHIER_AVANT_FUITE", tmp_path / "absent2.json")
    monkeypatch.setattr(M, "FICHIER_BENCHMARK", tmp_path / "absent.csv")
    assert M.toutes_executions() == []
    assert M.ecart_production_vs_fuite() is None
    assert M.tableau([]).empty


def test_artefact_tronque_est_ignore(monkeypatch, tmp_path):
    """Un JSON incomplet ne doit pas faire tomber l'ecran entier."""
    casse = tmp_path / "casse.json"
    casse.write_text('{"model": "xgboost",')
    monkeypatch.setattr(M, "FICHIER_PRODUCTION", casse)
    assert M.execution_production() is None


def test_metriques_manquantes_tolerees(monkeypatch, tmp_path):
    partiel = tmp_path / "partiel.json"
    partiel.write_text(json.dumps({"model": "xgboost", "auc_pr": 0.8}))
    monkeypatch.setattr(M, "FICHIER_PRODUCTION", partiel)
    e = M.execution_production()
    assert e.metrique("auc_pr") == 0.8
    assert e.metrique("recall") is None
    assert e.confusion is None, "matrice absente si les quatre cases manquent"


# ── Validation croisee ──────────────────────────────────────


def test_validation_croisee_est_signalee_comme_anterieure():
    cv = M.validation_croisee()
    if not cv:
        pytest.skip("models/cv_results.json absent")
    assert cv["fuite"] is True
    assert len(cv["folds"]) == cv["n_folds"]


# ── Autorisation ────────────────────────────────────────────


def test_page_reservee_aux_roles_d_analyse():
    from src.api.authz import roles_autorises

    autorises = roles_autorises("9_IA_Metrics")
    assert "analyst" in autorises and "responsable" in autorises
    # Ni le client ni l'administrateur : le premier n'a rien a y voir, le
    # second n'instruit aucun dossier.
    assert "client" not in autorises and "admin" not in autorises
