"""Controle de qualite de l'echantillon du dashboard (TODO 3).

Reproduit l'incident de la section 15.5 du rapport : un modele degenere ne
produisant que deux scores doit faire echouer la generation, bruyamment.
"""

import numpy as np
import pandas as pd
import pytest

from src.controle_qualite import (
    COLONNES_ATTENDUES, EchantillonAberrant, controler_echantillon,
)


def _echantillon(scores) -> pd.DataFrame:
    n = len(scores)
    df = pd.DataFrame({c: [0] * n for c in COLONNES_ATTENDUES})
    df["ml_score"] = scores
    df["risk_level"] = pd.cut(df["ml_score"], bins=[-0.01, 0.50, 0.80, 1.01],
                              labels=["FAIBLE", "MODERE", "ELEVE"]).astype(str)
    return df


def test_echantillon_sain_accepte():
    scores = np.random.default_rng(0).uniform(0, 1, 1000).round(4)
    controler_echantillon(_echantillon(scores))


def test_modele_degenere_refuse():
    """L'incident vecu : deux scores seulement, 0,450 et 0,550."""
    with pytest.raises(EchantillonAberrant) as e:
        controler_echantillon(_echantillon([0.45, 0.55] * 500))
    message = str(e.value)
    assert "2 score(s) distinct(s)" in message
    assert "0.450, 0.550" in message
    # Le niveau ELEVE n'existe pas non plus : les deux defauts sont signales.
    assert "ELEVE" in message


def test_niveau_de_risque_absent_refuse():
    scores = np.linspace(0, 0.79, 500)          # jamais ELEVE
    with pytest.raises(EchantillonAberrant, match="ELEVE"):
        controler_echantillon(_echantillon(scores))


def test_colonnes_manquantes_refusees():
    df = _echantillon(np.linspace(0, 1, 500)).drop(columns=["nameOrig", "isFraud"])
    with pytest.raises(EchantillonAberrant, match="nameOrig, isFraud"):
        controler_echantillon(df)


def test_seuil_de_scores_parametrable():
    df = _echantillon(np.linspace(0, 1, 50))
    with pytest.raises(EchantillonAberrant):
        controler_echantillon(df)
    controler_echantillon(df, min_scores=50)
