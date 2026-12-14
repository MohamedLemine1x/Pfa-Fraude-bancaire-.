"""Source unique des regles d'autorisation.

Le cloisonnement etait jusqu'ici ecrit **deux fois** : une garde cote API, un
filtrage manuel dans le dashboard, qui lit les donnees directement. C'est
exactement ce qui avait produit la faille de la section 14.5 — regles correctes
d'un cote, absentes de l'autre.

Ce module porte desormais les regles ; l'API et le dashboard l'appellent tous
les deux. Ajouter un ecran sans passer par lui devient une omission visible.
"""

from __future__ import annotations

import pandas as pd

# Perimetre de donnees de chaque role.
ROLES_ANALYSE = ("admin", "analyst")
ROLE_ADMIN = ("admin",)
ROLE_CLIENT = ("client",)

# Pages du dashboard et roles qui y ont droit.
ACCES_PAGES: dict[str, tuple[str, ...]] = {
    "app": ROLES_ANALYSE + ROLE_CLIENT,     # accueil : contenu adapte au role
    "1_Transactions": ROLES_ANALYSE,
    "2_Alertes": ROLES_ANALYSE,
    "3_Graphe": ROLES_ANALYSE,
    "4_Assistant": ROLES_ANALYSE,
    "5_Explainability": ROLES_ANALYSE,
    "6_Supervision": ROLE_ADMIN,
    "7_Mes_Operations": ROLE_CLIENT,
    "8_Mes_Alertes": ROLE_CLIENT,
}


def roles_autorises(page: str) -> tuple[str, ...]:
    """Roles admis sur une page. Une page inconnue est fermee par defaut."""
    return ACCES_PAGES.get(page, ())


def peut_voir_donnees_globales(role: str) -> bool:
    """Seuls les roles d'analyse accedent aux donnees de l'ensemble des comptes."""
    return role in ROLES_ANALYSE


def filtrer_transactions(df: pd.DataFrame, role: str, compte: str = "") -> pd.DataFrame:
    """Restreint les transactions au perimetre du role."""
    if peut_voir_donnees_globales(role):
        return df
    if role == "client" and compte:
        return df[(df["nameOrig"] == compte) | (df["nameDest"] == compte)]
    # Role inconnu ou client sans compte rattache : aucune donnee.
    return df.iloc[0:0]


def filtrer_alertes(al: pd.DataFrame, role: str, compte: str = "") -> pd.DataFrame:
    """Restreint les alertes au perimetre du role."""
    if peut_voir_donnees_globales(role):
        return al
    if role == "client" and compte:
        return al[(al["nameOrig"] == compte) | (al["nameDest"] == compte)]
    return al.iloc[0:0]


def alerte_visible(alerte: dict, role: str, compte: str = "") -> bool:
    """Un client ne consulte qu'une alerte portant sur son propre compte."""
    if peut_voir_donnees_globales(role):
        return True
    return bool(compte) and compte in (alerte.get("nameOrig"), alerte.get("nameDest"))
