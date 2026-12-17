"""Identite d'une notification : un seul format de cle, partage.

L'API enregistre les accuses de lecture, le dashboard les interroge. Si chacun
composait la cle de son cote, la moindre divergence de format rendrait tout
non lu en permanence, sans erreur visible. Le format vit donc ici, et les deux
cotes l'appellent.

La cle porte l'horodatage de derniere modification, et pas seulement
l'identifiant : une alerte modifiee apres avoir ete lue est un fait nouveau,
qui doit re-solliciter l'analyste.
"""

from __future__ import annotations

SEPARATEUR = ":"


def cle_notification(alert_id: str, updated_at: object = "") -> str:
    """Cle stable d'une notification, pour un etat de lecture.

    Tolere None et NaN (champ absent d'un DataFrame sous pandas 3), qui valent
    tous deux "pas de date de modification connue".
    """
    aid = "" if alert_id is None else str(alert_id)
    if updated_at is None or updated_at != updated_at:  # None ou NaN
        horodatage = ""
    else:
        horodatage = str(updated_at)
    return f"{aid}{SEPARATEUR}{horodatage}"
