"""Reinitialisation du mot de passe par code a six chiffres.

Reservee aux comptes clients. Un analyste, un responsable ou un administrateur
qui perd son mot de passe passe par l'ecran Supervision, c'est-a-dire par un
collegue identifie : ces comptes donnent acces aux donnees de tous les clients,
et une procedure en libre-service sur un canal non verifie ne convient pas a ce
niveau d'acces. Le client, lui, n'a personne a qui s'adresser.

Le code est **affiche dans le terminal du serveur**, a la place de l'envoi par
SMS ou courriel qu'un deploiement reel utiliserait. Ce n'est pas un raccourci de
confort : le canal de remise est la seule piece manquante, tout le reste de la
procedure (duree de vie, nombre d'essais, usage unique, non-enumeration) est
celui qu'on garderait en production.

Le module ne connait ni FastAPI ni la base : le registre, lu seulement, et la
fonction d'enregistrement du mot de passe lui sont passes. Il se verifie donc
sans lancer le serveur et sans toucher a un compte reel — a ceci pres qu'un
double trop complaisant a longtemps masque que l'ecriture ne fonctionnait pas
du tout (rapport, section 35).
"""

from __future__ import annotations

import logging
import secrets
import time
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Callable

log = logging.getLogger(__name__)

# Seuls les clients. La liste reste ici plutot que dans `authz.ACCES_ACTIONS` :
# il ne s'agit pas d'un droit qu'un role exerce sur l'application, mais d'un
# mode de recuperation attache a la nature du compte.
ROLES_ELIGIBLES = ("client",)

CODE_CHIFFRES = 6
# Dix minutes : le temps de lire le terminal, pas celui d'oublier la demande.
CODE_TTL = 600
# Six chiffres, c'est un million de combinaisons : sans plafond d'essais, un
# script les parcourt en quelques minutes. Au-dela, le code est detruit et il
# faut en redemander un — ce qui laisse une trace dans le journal d'audit.
MAX_TENTATIVES = 5
# Un code a la fois par compte, et pas de nouveau avant ce delai : sans cela,
# chaque demande inonderait le terminal et renouvellerait indefiniment la
# fenetre d'attaque.
DELAI_ENTRE_DEMANDES = 60

LONGUEUR_MDP_MIN = 12
# bcrypt n'utilise que les 72 premiers octets et refuse au-dela : un mot de
# passe plus long interrompait la confirmation au moment du hachage, apres que
# le code eut ete reconnu valide. Le refus est desormais rendu avant, avec la
# raison, et le code reste utilisable pour un second essai.
LONGUEUR_MDP_MAX_OCTETS = 72


class Refus(Exception):
    """Raison pour laquelle une confirmation est refusee."""


@dataclass
class Demande:
    """Un code en attente. Le code lui-meme n'est jamais conserve."""

    empreinte: str
    expire_a: float
    cree_a: float
    tentatives: int = 0


@dataclass
class Resultat:
    """Ce qu'il advient d'une demande, pour la trace et pour l'appelant."""

    accepte: bool
    motif: str = ""
    code: str | None = field(default=None, repr=False)


def _empreinte(code: str, username: str) -> str:
    """Empreinte du code, liee au compte.

    Le sel par compte empeche qu'un code valide pour l'un serve a l'autre, et
    qu'une table precalculee de six chiffres suffise a retrouver le code.
    """
    return sha256(f"{username}:{code}".encode()).hexdigest()


def valider_mot_de_passe(mot_de_passe: str) -> str | None:
    """Renvoie le motif de refus, ou None si le mot de passe convient."""
    if len(mot_de_passe) < LONGUEUR_MDP_MIN:
        return f"{LONGUEUR_MDP_MIN} caracteres minimum."
    # En octets, non en caracteres : un accent en compte deux en UTF-8, et
    # c'est bien la longueur en octets que bcrypt refuse.
    if len(mot_de_passe.encode("utf-8")) > LONGUEUR_MDP_MAX_OCTETS:
        return f"{LONGUEUR_MDP_MAX_OCTETS} octets au maximum."
    if mot_de_passe.strip() != mot_de_passe:
        return "Pas d'espace en debut ni en fin."
    return None


class ServiceReinitialisation:
    """Codes en attente, en memoire du processus.

    Les codes ne survivent donc pas a un redemarrage : c'est voulu. Un code de
    six chiffres a dix minutes de validite n'a aucune raison d'etre persiste, et
    le redemarrage les annule tous, ce qui est le comportement souhaitable.
    """

    def __init__(self, registre, enregistrer: Callable[[str, str], bool],
                 fermer_sessions: Callable[[str], int] | None = None) -> None:
        """`registre` est lu seulement ; l'ecriture passe par `enregistrer`.

        Le service recevait auparavant une fonction de hachage et ecrivait
        lui-meme dans le registre. Or `RegistreUtilisateurs` est une facade en
        **lecture seule** : les modifications passent par les fonctions dediees
        de `security.py`, pour etre hachees, tracees et accompagnees de la
        fermeture des sessions. L'appel `registre.set_password_hash(...)`
        levait donc `AttributeError`, et la confirmation repondait 500.
        """
        self._registre = registre
        self._enregistrer = enregistrer
        self._fermer_sessions = fermer_sessions or (lambda _u: 0)
        self._demandes: dict[str, Demande] = {}

    # ── Demande ─────────────────────────────────────────────
    def compte_eligible(self, username: str) -> bool:
        compte = self._registre.get(username)
        return bool(compte
                    and compte.get("active")
                    and compte.get("role") in ROLES_ELIGIBLES)

    def demander(self, username: str) -> Resultat:
        """Genere un code si le compte y a droit.

        L'appelant doit repondre la meme chose dans tous les cas : le motif
        n'est destine qu'au journal et au terminal, jamais au client. Repondre
        « compte inconnu » transformerait cette page en annuaire des comptes, et
        repondre « reserve aux clients » revelerait le role de chacun.
        """
        self._purger()

        if not self.compte_eligible(username):
            return Resultat(False, "compte inconnu, inactif ou non client")

        existante = self._demandes.get(username)
        if existante and time.time() - existante.cree_a < DELAI_ENTRE_DEMANDES:
            attente = int(DELAI_ENTRE_DEMANDES - (time.time() - existante.cree_a))
            return Resultat(False, f"demande trop rapprochee ({attente} s)")

        code = f"{secrets.randbelow(10 ** CODE_CHIFFRES):0{CODE_CHIFFRES}d}"
        maintenant = time.time()
        # Une demande remplace la precedente : deux codes valides en meme temps
        # doubleraient la surface sans rien apporter.
        self._demandes[username] = Demande(
            empreinte=_empreinte(code, username),
            expire_a=maintenant + CODE_TTL,
            cree_a=maintenant,
        )
        return Resultat(True, "code genere", code=code)

    # ── Confirmation ────────────────────────────────────────
    def confirmer(self, username: str, code: str, nouveau_mdp: str) -> Resultat:
        """Applique le nouveau mot de passe si le code est le bon.

        Le code est consomme dans tous les cas ou il ne peut plus servir :
        reussite, expiration, ou plafond d'essais atteint.
        """
        # La purge vient apres la lecture : sinon elle retirerait le code expire
        # avant qu'on ait pu le diagnostiquer, et le client lirait « aucun code
        # en attente » au lieu de « code expire, redemandez-en un ».
        demande = self._demandes.get(username)
        self._purger(sauf=username)

        motif = valider_mot_de_passe(nouveau_mdp)
        if motif:
            # Le code n'est pas consomme : le refus porte sur le mot de passe
            # choisi, pas sur l'identite. Sinon une faute de frappe sur le
            # nouveau mot de passe obligerait a redemander un code.
            return Resultat(False, motif)

        if not demande:
            return Resultat(False, "aucun code en attente")

        if time.time() > demande.expire_a:
            del self._demandes[username]
            return Resultat(False, "code expire")

        demande.tentatives += 1
        attendu = _empreinte(str(code).strip(), username)
        if not secrets.compare_digest(attendu, demande.empreinte):
            restantes = MAX_TENTATIVES - demande.tentatives
            if restantes <= 0:
                del self._demandes[username]
                return Resultat(False, "code invalide, plafond d'essais atteint")
            return Resultat(False, f"code invalide ({restantes} essai(s) restant(s))")

        if not self.compte_eligible(username):
            # Le compte a pu etre desactive ou change de role entre la demande
            # et la confirmation.
            del self._demandes[username]
            return Resultat(False, "compte devenu ineligible")

        if not self._enregistrer(username, nouveau_mdp):
            # Le compte a disparu entre les deux controles : on ne consomme pas
            # le code, rien n'ayant ete ecrit.
            return Resultat(False, "enregistrement impossible")

        del self._demandes[username]
        fermees = self._fermer_sessions(username)
        return Resultat(True, f"mot de passe change, {fermees} session(s) fermee(s)")

    # ── Entretien ───────────────────────────────────────────
    def _purger(self, sauf: str | None = None) -> int:
        """Retire les codes expires. Appele a chaque operation : le volume est
        d'un code par client, aucune tache de fond n'est justifiee."""
        maintenant = time.time()
        perimes = [u for u, d in self._demandes.items()
                   if maintenant > d.expire_a and u != sauf]
        for u in perimes:
            del self._demandes[u]
        return len(perimes)

    def en_attente(self) -> int:
        self._purger()
        return len(self._demandes)
