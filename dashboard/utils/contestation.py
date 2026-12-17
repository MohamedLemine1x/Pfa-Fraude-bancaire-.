"""Reperage des dossiers contestes par le client.

Un seul endroit decide de ce qu'est une contestation : le plan de charge, la
pastille Notifications et le filtre de la page Alertes s'appuient tous sur ces
fonctions, et ne peuvent donc pas diverger.

Une contestation est une information de terrain : le titulaire du compte dit
ne pas reconnaitre l'operation. Elle prime sur la probabilite du modele.
"""

from __future__ import annotations

import pandas as pd

CONTESTEE = "contestee"
# Source unique, partagee avec l'API : clore un dossier est une action
# soumise a autorisation, les statuts vivent donc avec les regles d'acces.
from src.api.authz import STATUTS_OUVERTS as OUVERTS


def est_contestee(alerts: pd.DataFrame) -> pd.Series:
    """Masque booleen : True si le client a conteste l'alerte.

    Tolere l'absence de la colonne (donnees fictives, base anterieure a la
    migration) et les valeurs manquantes.
    """
    if "client_response" not in alerts.columns:
        return pd.Series(False, index=alerts.index)
    return alerts["client_response"].fillna("").astype(str).str.strip() == CONTESTEE


def contestees_ouvertes(alerts: pd.DataFrame) -> pd.DataFrame:
    """Contestations encore a traiter, la plus risquee d'abord.

    Une alerte contestee deja close (confirmee ou faux positif) a recu sa
    reponse : elle ne doit plus solliciter l'analyste.
    """
    if alerts.empty:
        return alerts
    masque = est_contestee(alerts) & alerts["status"].isin(OUVERTS)
    return alerts[masque].sort_values("ml_score", ascending=False)
