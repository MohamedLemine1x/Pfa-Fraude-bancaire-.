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
RECONNUE = "reconnue"
# Source unique, partagee avec l'API : clore un dossier est une action
# soumise a autorisation, les statuts vivent donc avec les regles d'acces.
from src.api.authz import STATUTS_OUVERTS as OUVERTS
from src.api.authz import STATUTS_CLOS as CLOS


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


def _reponses(alerts: pd.DataFrame) -> pd.Series:
    """Reponses du client, normalisees. Chaine vide quand il n'a rien dit."""
    if "client_response" not in alerts.columns:
        return pd.Series("", index=alerts.index, dtype=object)
    return alerts["client_response"].fillna("").astype(str).str.strip()


def est_reconnue(alerts: pd.DataFrame) -> pd.Series:
    """Masque booleen : True si le client a reconnu l'operation.

    Pendant du masque de contestation. « Je reconnais cette operation » dit que
    le titulaire est a l'origine du paiement : c'est, tout autant qu'une
    contestation, une information de terrain que le modele n'a pas.
    """
    return _reponses(alerts) == RECONNUE


def a_repondu(alerts: pd.DataFrame) -> pd.Series:
    """True des que le client s'est prononce, dans un sens ou dans l'autre."""
    return _reponses(alerts).isin((CONTESTEE, RECONNUE))


def reponses_ouvertes(alerts: pd.DataFrame) -> pd.DataFrame:
    """Dossiers ouverts sur lesquels le client s'est prononce.

    Seules les contestations remontaient a l'equipe. Une reconnaissance ne
    declenchait rien : le dossier restait ouvert jusqu'a ce qu'un analyste
    tombe dessus, alors meme que le titulaire venait de dire que l'operation
    etait la sienne -- soit, le plus souvent, un faux positif a clore.

    Les contestations restent **en tete** : elles appellent une enquete, la
    reconnaissance appelle une cloture. A l'interieur de chaque groupe, le
    score du modele ordonne.
    """
    if alerts.empty:
        return alerts
    retenues = alerts[a_repondu(alerts) & alerts["status"].isin(OUVERTS)]
    if retenues.empty:
        return retenues
    # `sort_values` est stable : trier d'abord sur le score, puis sur la
    # priorite, laisse le score ordonner a l'interieur de chaque groupe.
    par_score = retenues.sort_values("ml_score", ascending=False)
    priorite = est_contestee(par_score).map({True: 0, False: 1})
    return par_score.assign(_p=priorite).sort_values("_p", kind="stable").drop(columns="_p")
