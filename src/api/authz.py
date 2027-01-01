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

# Les roles du produit, dans l'ordre hierarchique. L'ecran d'administration des
# comptes proposait une liste ecrite a la main, restee a trois roles : selectionner
# le compte `responsable` plantait la page (ValueError), et le role etait
# inattribuable. Toute liste de roles part desormais d'ici.
ROLES = ("admin", "responsable", "analyst", "client")

# Cycle de vie d'un dossier. Ces statuts etaient ecrits trois fois (deux
# modules du dashboard, et l'API) ; ils vivent ici, aux cotes des regles qui
# s'en servent : clore un dossier est une action soumise a autorisation.
STATUTS_OUVERTS = ("EN_ATTENTE", "EN_COURS")
STATUTS_CLOS = ("CONFIRME", "FAUX_POSITIF")

# Perimetre de donnees de chaque role.
#
# Le responsable de la cellule fraude voit les memes donnees qu'un analyste :
# il arbitre les dossiers et repartit la charge, ce qu'il ne peut faire sur des
# agregats seuls. Ce qui le distingue est son ecran de pilotage.
#
# L'administrateur, lui, n'y figure PAS. Il exploite la plateforme ; il
# n'instruit aucun dossier. Un administrateur qui lit toutes les transactions
# nominatives et peut purger le journal d'audit est en mesure d'effacer la trace
# de ce qu'il a consulte : c'est exactement ce que la separation des pouvoirs
# interdit. Il conserve les agregats (/stats), dont il a besoin pour surveiller
# la plateforme, et perd les lignes nominatives.
ROLES_ANALYSE = ("analyst", "responsable")
ROLE_ADMIN = ("admin",)
ROLE_CLIENT = ("client",)
# Pilotage de l'activite : le responsable seul. L'administrateur n'arbitre pas
# la charge de la cellule, et le rendement nominatif des analystes ne le
# regarde pas davantage que l'analyste lui-meme.
ROLES_PILOTAGE = ("responsable",)

# Pages du dashboard et roles qui y ont droit.
ACCES_PAGES: dict[str, tuple[str, ...]] = {
    # Accueil : ouvert a tous, mais son contenu depend du role (l'administrateur
    # y voit l'etat de la plateforme, pas les transactions).
    "app": ROLES_ANALYSE + ROLE_CLIENT + ROLE_ADMIN,
    "1_Transactions": ROLES_ANALYSE,
    "2_Alertes": ROLES_ANALYSE,
    "3_Graphe": ROLES_ANALYSE,
    "4_Assistant": ROLES_ANALYSE,
    "5_Explainability": ROLES_ANALYSE,
    "6_Supervision": ROLE_ADMIN,
    "9_IA_Metrics": ROLES_ANALYSE,
    "10_Pilotage": ROLES_PILOTAGE,
    "7_Mes_Operations": ROLE_CLIENT,
    "8_Mes_Alertes": ROLE_CLIENT,
}


# Actions metier et roles qui en ont la charge.
#
# `ACCES_PAGES` dit qui *voit* un ecran ; cette table dit qui *agit*. Les deux
# etaient confondus : le responsable disposait des memes ecritures que
# l'analyste, si bien qu'aucune activite ne lui appartenait en propre.
ACCES_ACTIONS: dict[str, tuple[str, ...]] = {
    # Instruction d'un dossier : le metier de l'analyste.
    "commenter": ROLES_ANALYSE,
    "qualifier": ROLES_ANALYSE,
    # S'attribuer un dossier libre : tout analyste le fait pour lui-meme.
    "sattribuer": ROLES_ANALYSE,
    # Donner un dossier a quelqu'un d'autre : c'est l'acte de repartir la
    # charge, donc celui du responsable.
    "reaffecter": ROLES_PILOTAGE,
    # Clore un dossier conteste par son titulaire : l'analyste qui a instruit
    # ne doit pas arbitrer la contestation de sa propre decision.
    "clore_contestation": ROLES_PILOTAGE,
    # Contester : le seul acte d'ecriture du client, sur sa propre alerte.
    "contester": ROLE_CLIENT,
    # Exploitation technique : sessions, comptes, purge, journal d'audit.
    "exploiter": ROLE_ADMIN,
}


def compte_du_nom_affiche(nom: str, registre) -> str:
    """Identifiant de compte portant ce nom d'analyste. Vide s'il n'en existe pas.

    Les alertes designaient leur titulaire par son nom d'affichage, et cette
    comparaison portait une **decision d'autorisation** : savoir si l'appelant
    pouvait prendre ou rendre un dossier. Deux consequences, toutes deux
    verifiees en base.

    Renommer un analyste dans le registre orphelinisait aussitot tous ses
    dossiers : le nom stocke ne correspondait plus a personne, et il perdait le
    droit d'agir sur son propre portefeuille. Et deux analystes homonymes
    etaient strictement indistinguables.

    Cette fonction sert la transition : les dossiers anterieurs ne portent
    qu'un nom d'affichage, les nouveaux portent l'identifiant de compte.
    """
    nom = (nom or "").strip()
    if not nom:
        return ""
    for username, compte in registre.items():
        if (compte.get("analyst_name") or "").strip() == nom:
            return username
    return ""


def titulaire_du_dossier(alerte: dict, registre) -> str:
    """Identifiant de compte du titulaire, quelle que soit l'anciennete du dossier.

    Rend la chaine vide pour un dossier libre **et** pour un dossier assigne a
    un nom qui ne correspond a aucun compte : les deux cas se distinguent par
    `alerte["analyst"]`, et les confondre donnerait a un analyste le droit de
    s'approprier le dossier d'un collegue disparu du registre.
    """
    direct = (alerte.get("analyst_username") or "").strip()
    if direct:
        return direct
    return compte_du_nom_affiche(alerte.get("analyst"), registre)


def roles_autorises(page: str) -> tuple[str, ...]:
    """Roles admis sur une page. Une page inconnue est fermee par defaut."""
    return ACCES_PAGES.get(page, ())


def peut(action: str, role: str) -> bool:
    """Le role a-t-il la charge de cette action ? Action inconnue : non."""
    return role in ACCES_ACTIONS.get(action, ())


def peut_voir_donnees_globales(role: str) -> bool:
    """Seuls les roles d'analyse accedent aux donnees de l'ensemble des comptes."""
    return role in ROLES_ANALYSE


def filtrer_transactions(df: pd.DataFrame, role: str, compte: str = "") -> pd.DataFrame:
    """Restreint les transactions au perimetre du role."""
    if df.empty:  # echantillon absent : table sans colonnes, rien a filtrer
        return df
    if peut_voir_donnees_globales(role):
        return df
    if role == "client" and compte:
        return df[(df["nameOrig"] == compte) | (df["nameDest"] == compte)]
    # Role inconnu ou client sans compte rattache : aucune donnee.
    return df.iloc[0:0]


def filtrer_alertes(al: pd.DataFrame, role: str, compte: str = "") -> pd.DataFrame:
    """Restreint les alertes au perimetre du role."""
    if al.empty:
        return al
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
