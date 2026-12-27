"""Pose ou affiche l'adresse ou part le code de reinitialisation.

`.env` n'amorce une adresse qu'a la **creation** d'un compte absent, comme pour
le mot de passe (section 45.3). Les comptes de demonstration existent deja :
poser `FRAUDSCORE_EMAIL_CLIENT` dans `.env` resterait donc sans effet sur eux,
et la reinitialisation continuerait de n'ecrire le code que dans le terminal,
sans rien signaler. D'ou cette commande.

    python -m src.definir_email                       # etat de tous les comptes
    python -m src.definir_email client a@example.com  # pose l'adresse
    python -m src.definir_email client --retirer      # la retire

L'adresse n'est pas un secret, contrairement au mot de passe : elle est donc
affichee en clair ici. Elle l'est en revanche masquee dans les journaux du
serveur, qui sont lus par les administrateurs.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def etat() -> int:
    """Affiche, pour chaque compte, ou son code partirait."""
    from src.api.reset_mdp import ROLES_ELIGIBLES
    from src.api.security import _USERS

    print(f"{'compte':<14} {'role':<12} adresse de remise")
    print("-" * 60)
    for username, compte in sorted(_USERS.items()):
        adresse = (compte.get("email") or "").strip()
        if compte.get("role") not in ROLES_ELIGIBLES:
            # Un analyste ou un administrateur passe par l'ecran Supervision,
            # jamais par un code (section 28) : une adresse ne lui servirait pas.
            note = "— non concerne, passe par Supervision"
        elif adresse:
            note = adresse
        else:
            note = "— aucune : le code reste dans le terminal"
        print(f"{username:<14} {compte.get('role', ''):<12} {note}")
    return 0


def definir(username: str, adresse: str) -> int:
    from src.api.reset_mdp import ROLES_ELIGIBLES
    from src.api.security import _USERS, set_user_email

    compte = _USERS.get(username)
    if not compte:
        print(f"Compte inconnu : {username}", file=sys.stderr)
        return 1

    if adresse and compte.get("role") not in ROLES_ELIGIBLES:
        # Refus, et non simple avertissement : enregistrer une adresse sur un
        # compte qui ne peut pas recevoir de code laisserait croire que la
        # reinitialisation en libre-service lui est ouverte.
        print(f"Le role '{compte.get('role')}' ne recoit pas de code de "
              f"reinitialisation ; seuls les comptes "
              f"{', '.join(ROLES_ELIGIBLES)} en recoivent.", file=sys.stderr)
        return 1

    if not set_user_email(username, adresse):
        print(f"Adresse refusee : {adresse!r}", file=sys.stderr)
        return 1

    if adresse:
        print(f"{username} : le code de reinitialisation partira a {adresse}")
    else:
        print(f"{username} : adresse retiree, le code retombe dans le terminal")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m src.definir_email",
        description="Adresse de remise du code de reinitialisation.")
    p.add_argument("compte", nargs="?", help="compte a modifier")
    p.add_argument("adresse", nargs="?", help="adresse a poser")
    p.add_argument("--retirer", action="store_true",
                   help="retire l'adresse du compte")
    args = p.parse_args(argv)

    if not args.compte:
        return etat()
    if args.retirer:
        return definir(args.compte, "")
    if not args.adresse:
        p.error("donnez une adresse, ou --retirer")
    return definir(args.compte, args.adresse)


if __name__ == "__main__":
    raise SystemExit(main())
