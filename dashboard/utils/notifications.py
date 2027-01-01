"""Modele des notifications du dashboard : un seul endroit decide.

Ce que chaque role doit voir dans la cloche, l'ordre, l'etat de lecture et le
groupement par anciennete etaient ecrits au milieu de `style.py`, entremeles
avec le rendu. Un correctif sur le comptage n'avait alors aucune chance d'etre
reporte sur le libelle ou sur le filtre de la page Alertes.

La regle metier vit donc ici, le rendu reste dans `style.py` :

- `flux(al, user)` dit ce qui est notifiable, et pour qui ;
- `etat(flux, user)` y ajoute l'etat de lecture, persiste par l'API ;
- `grouper(items)` range les notifications par anciennete pour l'affichage.

Comme `contestation.py`, ce module ne connait pas Streamlit au-dela de la
session : il est testable sans lancer le dashboard.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

_BASE = Path(__file__).resolve().parent.parent.parent
if str(_BASE) not in sys.path:
    sys.path.insert(0, str(_BASE))

from src.notifications import cle_notification

from utils.contestation import (CLOS, CONTESTEE, OUVERTS, est_contestee,
                                reponses_ouvertes)

# Nombre de notifications detaillees dans la cloche avant "voir plus".
PAR_PAGE = 5

# Gravite -> couleur de la pastille. Reprend RISK_COLOR du fournisseur de
# donnees plutot que de redefinir une echelle de couleurs propre a la cloche.
from utils.data_provider import RISK_COLOR


@dataclass(frozen=True)
class Notification:
    """Une entree de la cloche, prete a afficher."""

    cle: str
    alert_id: str
    tx_id: str
    montant: float
    score: float
    risque: str
    compte: str
    date: str
    lue: bool
    statut: str = ""
    reponse: str = ""

    @property
    def couleur(self) -> str:
        # Repli sur le gris secondaire du theme, et non sur #9a938b : ce
        # dernier ne tient que 3,0:1 sur blanc, sous le seuil de lisibilite.
        return RISK_COLOR.get(self.risque, "#6b6560")

    @property
    def close(self) -> bool:
        return self.statut in CLOS

    @property
    def contestee(self) -> bool:
        return self.reponse == CONTESTEE


@dataclass(frozen=True)
class Flux:
    """Le flux de notifications d'un utilisateur, titres compris."""

    items: list[Notification]
    titre: str
    sous_titre: str
    page_cible: str
    est_client: bool

    @property
    def non_lues(self) -> int:
        return sum(1 for n in self.items if not n.lue)

    @property
    def titre_compteur(self) -> str:
        """« 2 réponses non lues ». L'accord etait fait par « (s) », qui se
        voit, et qui laissait le participe au pluriel au singulier pres."""
        n = self.non_lues
        nom = "alerte" if self.est_client else "réponse"
        marque = "" if n <= 1 else "s"
        return f"{n} {nom}{marque} non lue{marque}"

    @property
    def message_vide(self) -> str:
        if self.est_client:
            return "Aucune alerte en cours."
        return "Aucun client ne s'est prononcé récemment."

    def cles_non_lues(self) -> dict[str, str]:
        """notif_key -> alert_id, pour un « tout marquer comme lu »."""
        return {n.cle: n.alert_id for n in self.items if not n.lue}


def _colonne_de_tri(df: pd.DataFrame) -> str:
    """`updated_at` si elle est renseignee, sinon l'horodatage de l'operation.

    Une base anterieure a la migration, ou un jeu fictif, n'a pas toujours de
    date de modification : trier dessus mettrait tout a egalite.
    """
    if "updated_at" in df.columns and df["updated_at"].fillna("").ne("").any():
        return "updated_at"
    return "timestamp"


def _cles(df: pd.DataFrame) -> pd.Series:
    """Cle de notification de chaque ligne."""
    return pd.Series(
        [cle_notification(r.alert_id, getattr(r, "updated_at", ""))
         for r in df.itertuples()],
        index=df.index, dtype=object)


def selectionner(al: pd.DataFrame, role: str,
                 lues: set[str] | frozenset = frozenset()) -> pd.DataFrame:
    """Alertes notifiables pour ce role, la plus recente d'abord.

    - **client** : ses dossiers ouverts, et ceux qui viennent d'etre tranches
      tant qu'il n'en a pas pris connaissance ;
    - **equipe interne** : les dossiers ouverts sur lesquels le client s'est
      prononce, contestations en tete (cf. `contestation.py`).

    Le verdict ne parvenait pas au client. Un dossier clos quittant la liste
    des dossiers ouverts, sa notification **disparaissait en silence** au
    moment meme ou le client attendait une reponse -- apres avoir conteste,
    par exemple. Les dossiers clos restent donc dans la cloche jusqu'a lecture.

    Aucune liste ne s'allonge indefiniment pour autant : la cle de
    notification porte `updated_at`, donc la cloture en forge une nouvelle,
    non lue ; une fois lue, le dossier clos sort de la liste.
    """
    if al is None or al.empty:
        return pd.DataFrame()

    if role == "client":
        ouvertes = al[al["status"].isin(OUVERTS)]
        closes = al[al["status"].isin(CLOS)]
        if not closes.empty:
            closes = closes[~_cles(closes).isin(set(lues))]
        retenues = pd.concat([ouvertes, closes]) if not closes.empty else ouvertes
    else:
        retenues = reponses_ouvertes(al)
        # L'ordre de `reponses_ouvertes` est deja le bon -- contestations
        # d'abord -- et un tri par date l'effacerait.
        return retenues

    if retenues.empty:
        return retenues
    return retenues.sort_values(_colonne_de_tri(retenues), ascending=False)


def _date_affichee(valeur: object) -> str:
    brut = "" if valeur is None or valeur != valeur else str(valeur)
    if len(brut) >= 16:
        return brut[:16].replace("T", " ")
    return brut[:10]


def flux(al: pd.DataFrame, user: dict, lues: set[str] | None = None) -> Flux:
    """Construit le flux complet d'un utilisateur.

    `lues` est l'ensemble des cles deja lues ; il vient de l'API. Passe a None,
    il est demande au fournisseur de donnees.
    """
    est_client = user.get("role") == "client"
    if lues is None:
        from utils.data_provider import get_notifications_lues

        lues = get_notifications_lues()

    retenues = selectionner(al, user.get("role", ""), lues)
    items: list[Notification] = []
    for r in retenues.itertuples():
        maj = getattr(r, "updated_at", "") or getattr(r, "timestamp", "")
        cle = cle_notification(r.alert_id, getattr(r, "updated_at", ""))
        items.append(Notification(
            cle=cle,
            alert_id=str(r.alert_id),
            tx_id=str(getattr(r, "tx_id", "") or ""),
            montant=float(getattr(r, "amount", 0) or 0),
            score=float(getattr(r, "ml_score", 0) or 0),
            risque=str(getattr(r, "risk_level", "") or ""),
            compte=str(getattr(r, "nameOrig", "") or ""),
            date=_date_affichee(maj),
            lue=cle in lues,
            statut=str(getattr(r, "status", "") or ""),
            reponse=str(getattr(r, "client_response", "") or "").strip(),
        ))

    return Flux(
        items=items,
        titre="Mes alertes" if est_client else "Réponses clients",
        sous_titre=("Suivi de vos opérations" if est_client
                    else "Réponses de vos clients"),
        page_cible="pages/8_Mes_Alertes.py" if est_client else "pages/2_Alertes.py",
        est_client=est_client,
    )


# Tranches d'anciennete, de la plus recente a la plus ancienne.
_TRANCHES = (
    ("Aujourd'hui", timedelta(days=1)),
    ("Cette semaine", timedelta(days=7)),
    ("Plus ancien", None),
)


def grouper(items: list[Notification], maintenant: datetime | None = None,
            ) -> list[tuple[str, list[Notification]]]:
    """Range les notifications par anciennete, tranches vides omises.

    Une liste plate de dates ne dit pas a l'analyste ce qui vient d'arriver :
    le groupement place l'urgent en tete sans qu'il ait a lire les dates.
    """
    maintenant = maintenant or datetime.now()
    paniers: dict[str, list[Notification]] = {nom: [] for nom, _ in _TRANCHES}

    for n in items:
        age = None
        if n.date:
            try:
                age = maintenant - datetime.fromisoformat(n.date)
            except ValueError:
                age = None
        for nom, seuil in _TRANCHES:
            # Date illisible ou absente : rangee avec le plus ancien plutot que
            # masquee, pour qu'aucune notification ne disparaisse du compte.
            if seuil is None or (age is not None and age < seuil):
                paniers[nom].append(n)
                break

    return [(nom, paniers[nom]) for nom, _ in _TRANCHES if paniers[nom]]


def nouvelles_depuis(flux_courant: Flux, session, cle_memoire: str) -> list[Notification]:
    """Notifications apparues depuis le dernier affichage, pour l'annonce.

    La cloche ne signalait rien : une contestation arrivee pendant que
    l'analyste travaillait sur un autre ecran restait invisible jusqu'a ce
    qu'il pense a ouvrir le menu.
    """
    connues: set[str] = session.get(cle_memoire, set())
    actuelles = {n.cle for n in flux_courant.items}
    session[cle_memoire] = actuelles
    if not connues:
        # Premier affichage de la session : tout est "nouveau", ne rien annoncer.
        return []
    return [n for n in flux_courant.items if n.cle not in connues and not n.lue]
