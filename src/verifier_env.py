"""Rapporte si les valeurs de `.env` correspondent encore au registre.

`.env` ne porte qu'un mot de passe **d'amorcage** : il sert a creer un compte
absent, puis il n'est plus jamais relu. Toute reinitialisation faite ensuite --
par l'ecran Supervision ou par le code a six chiffres -- change l'empreinte en
base sans toucher au fichier. La divergence qui s'ensuit n'est pas un defaut :
c'est le comportement attendu.

Elle reste genante pour la personne qui se connecte, qui croit tenir le mot de
passe courant et verrouille le compte au bout de cinq essais (sections 29.4,
35.6 et 41). D'ou ce diagnostic, a lancer quand une connexion est refusee :

    python -m src.verifier_env

Il ne touche a aucun compteur et n'affiche aucun mot de passe : seulement, pour
chaque compte, si la valeur de `.env` ouvre encore la porte.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def etat_des_comptes() -> list[tuple[str, str, str]]:
    """(compte, role, etat) pour chaque compte du registre."""
    from src.api.security import _USERS, verify_password

    lignes = []
    for username, compte in sorted(_USERS.items()):
        variable = f"FRAUDSCORE_PWD_{username.upper()}"
        valeur = os.getenv(variable)
        if not valeur:
            etat = f"aucune variable {variable}"
        elif verify_password(valeur, compte["password_hash"]):
            etat = "concorde"
        else:
            etat = "DIVERGE — mot de passe reinitialise depuis l'interface"
        if not compte.get("active", True):
            etat += "  (compte inactif)"
        lignes.append((username, compte["role"], etat))
    return lignes


def main() -> int:
    lignes = etat_des_comptes()
    if not lignes:
        print("Registre vide : aucun compte a verifier.")
        return 0

    largeur = max(len(u) for u, _, _ in lignes)
    for username, role, etat in lignes:
        print(f"{username:<{largeur}}  {role:<12}  {etat}")

    divergents = [u for u, _, e in lignes if e.startswith("DIVERGE")]
    if divergents:
        print()
        print("Ces comptes ne s'ouvrent plus avec la valeur de .env :",
              ", ".join(divergents))
        print("Redefinissez leur mot de passe depuis l'ecran Supervision, puis")
        print("reportez la valeur dans .env — ou connectez-vous avec un compte")
        print("qui concorde.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
