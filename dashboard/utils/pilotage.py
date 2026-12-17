"""Indicateurs de pilotage de la cellule fraude.

Le responsable ne cherche pas a instruire un dossier — c'est le travail de
l'analyste — mais a repondre a trois questions : la charge est-elle tenable,
est-elle bien repartie, et les dossiers sortent-ils assez vite ?

Les calculs vivent ici, hors de Streamlit, pour etre verifiables sans lancer le
dashboard. Comme `contestation.py` et `notifications.py`, ce module est la
source unique de ces definitions : un taux de traitement calcule a deux
endroits finirait par diverger.
"""

from __future__ import annotations

import pandas as pd

from utils.contestation import contestees_ouvertes

from src.api.authz import STATUTS_OUVERTS as OUVERTS, STATUTS_CLOS as CLOS

NON_ASSIGNE = "(non assigne)"


def _analyste(valeur) -> str:
    """Nom de l'analyste, ou un libelle explicite s'il n'y en a pas.

    Un dossier sans analyste n'est pas une anomalie de donnees : c'est un
    dossier que personne n'a pris. Le masquer reviendrait a cacher au
    responsable exactement ce qu'il doit voir.
    """
    if valeur is None or valeur != valeur or not str(valeur).strip():
        return NON_ASSIGNE
    return str(valeur).strip()


def _taux(numerateur: pd.Series, denominateur: pd.Series) -> pd.Series:
    """Pourcentage, 0 quand le denominateur est nul."""
    return (numerateur.astype("float64")
            .div(denominateur.astype("float64"))
            .mul(100)
            .where(denominateur > 0, 0.0))


def charge_par_analyste(al: pd.DataFrame) -> pd.DataFrame:
    """Nombre de dossiers par analyste et par statut, plus leurs taux.

    Colonnes : les statuts presents, puis Total, A traiter, Traites,
    Taux de traitement, Taux de faux positifs.
    """
    if al is None or al.empty:
        return pd.DataFrame()

    travail = al.assign(_a=al["analyst"].map(_analyste))
    table = travail.groupby("_a")["status"].value_counts().unstack(fill_value=0)
    for statut in (*OUVERTS, *CLOS):
        if statut not in table.columns:
            table[statut] = 0
    table = table[[*OUVERTS, *CLOS]]

    table["Total"] = table.sum(axis=1)
    table["A traiter"] = table[list(OUVERTS)].sum(axis=1)
    table["Traites"] = table[list(CLOS)].sum(axis=1)
    # Un diviseur nul (analyste sans dossier, ou sans dossier clos) donne 0 et
    # non NaN, qui s'afficherait tel quel dans le tableau.
    table["Taux de traitement"] = _taux(table["Traites"], table["Total"])
    table["Taux de faux positifs"] = _taux(table["FAUX_POSITIF"], table["Traites"])

    table.index.name = "Analyste"
    return table.sort_values("A traiter", ascending=False)


def delais_de_traitement(al: pd.DataFrame) -> pd.Series:
    """Duree en heures entre l'ouverture et la cloture, dossiers clos seulement.

    Un dossier encore ouvert n'a pas de delai : l'inclure avec la date du jour
    ferait baisser la moyenne a chaque consultation de la page.
    """
    if al is None or al.empty or "created_at" not in al.columns:
        return pd.Series(dtype="float64")

    clos = al[al["status"].isin(CLOS)]
    if clos.empty:
        return pd.Series(dtype="float64")

    debut = pd.to_datetime(clos["created_at"], errors="coerce", format="mixed")
    fin = pd.to_datetime(clos["updated_at"], errors="coerce", format="mixed")
    heures = (fin - debut).dt.total_seconds() / 3600
    # Un horodatage illisible ou incoherent (cloture avant ouverture) est
    # ecarte plutot que de polluer la moyenne.
    return heures[heures.notna() & (heures >= 0)]


def indicateurs(al: pd.DataFrame) -> dict:
    """Les chiffres de tete de l'ecran de pilotage."""
    if al is None or al.empty:
        return {"total": 0, "a_traiter": 0, "non_assignes": 0,
                "contestations": 0, "delai_median_h": None, "taux_traitement": 0.0}

    ouverts = al[al["status"].isin(OUVERTS)]
    delais = delais_de_traitement(al)
    traites = int(al["status"].isin(CLOS).sum())

    return {
        "total": int(len(al)),
        "a_traiter": int(len(ouverts)),
        # Les dossiers que personne n'a pris : le premier levier du responsable.
        "non_assignes": int((ouverts["analyst"].map(_analyste) == NON_ASSIGNE).sum()),
        "contestations": int(len(contestees_ouvertes(al))),
        # Mediane et non moyenne : quelques dossiers tres anciens tirent la
        # moyenne et donnent une image fausse du quotidien.
        "delai_median_h": float(delais.median()) if not delais.empty else None,
        "taux_traitement": traites / len(al) * 100 if len(al) else 0.0,
    }


def dossiers_les_plus_anciens(al: pd.DataFrame, top: int = 8) -> pd.DataFrame:
    """Dossiers ouverts depuis le plus longtemps, les plus anciens d'abord."""
    if al is None or al.empty or "created_at" not in al.columns:
        return pd.DataFrame()
    ouverts = al[al["status"].isin(OUVERTS)].copy()
    if ouverts.empty:
        return ouverts
    ouverts["_ouvert_depuis"] = pd.to_datetime(
        ouverts["created_at"], errors="coerce", format="mixed")
    ouverts = ouverts[ouverts["_ouvert_depuis"].notna()]
    return ouverts.sort_values("_ouvert_depuis").head(top)
