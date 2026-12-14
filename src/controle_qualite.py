"""Controle de qualite de l'echantillon servi au dashboard.

Incident a l'origine de ce module (rapport, section 15.5) : apres un
reentrainement, le modele ne produisait plus que deux scores distincts (0,450 et
0,550). Aucune alerte n'etait levee, et le defaut n'a ete decouvert que
plusieurs jours plus tard, parce que le filtre « Eleve » ne renvoyait rien.

Ce controle arrete la generation des qu'un echantillon est aberrant, avec un
message qui dit quoi verifier, au lieu d'ecrire silencieusement un fichier
inutilisable.
"""

from __future__ import annotations

import pandas as pd

COLONNES_ATTENDUES = (
    "id", "step", "timestamp", "type", "amount", "nameOrig", "nameDest",
    "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest",
    "isFraud", "ml_score", "risk_level",
)
NIVEAUX = ("FAIBLE", "MODERE", "ELEVE")
MIN_SCORES_DISTINCTS = 100


class EchantillonAberrant(ValueError):
    """L'echantillon ne doit pas etre ecrit : le modele ou les donnees sont en cause."""


def controler_echantillon(df: pd.DataFrame,
                          min_scores: int = MIN_SCORES_DISTINCTS) -> None:
    """Leve EchantillonAberrant si l'echantillon est inutilisable.

    Tous les defauts sont reunis dans un meme message : corriger l'un pour
    tomber aussitot sur le suivant ferait perdre une generation complete.
    """
    defauts: list[str] = []

    manquantes = [c for c in COLONNES_ATTENDUES if c not in df.columns]
    if manquantes:
        defauts.append(f"colonnes manquantes : {', '.join(manquantes)}")

    if "ml_score" in df.columns:
        distincts = int(df["ml_score"].nunique())
        if distincts < min_scores:
            apercu = ", ".join(f"{v:.3f}" for v in sorted(df["ml_score"].dropna().unique())[:5])
            defauts.append(
                f"{distincts} score(s) distinct(s) seulement (minimum {min_scores}) : "
                f"{apercu}{' ...' if distincts > 5 else ''}. Le modele est probablement "
                "degenere : verifier le dernier reentrainement et les variables fournies."
            )

    if "risk_level" in df.columns:
        presents = set(df["risk_level"].astype(str))
        absents = [n for n in NIVEAUX if n not in presents]
        if absents:
            defauts.append(
                f"niveau(x) de risque absent(s) : {', '.join(absents)}. Les filtres "
                "correspondants du dashboard seraient vides."
            )

    if defauts:
        raise EchantillonAberrant(
            "Echantillon refuse, rien n'a ete ecrit :\n  - " + "\n  - ".join(defauts)
        )
