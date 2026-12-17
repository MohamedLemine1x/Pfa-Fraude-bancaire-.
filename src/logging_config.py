import logging
import sys

# Separateurs ASCII : la console Windows (cp1252) ne sait pas ecrire « │ »,
# et chaque ligne de journal du dashboard etait perdue sur une erreur
# d'encodage (52 occurrences lors du diagnostic).
LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)-28s | %(message)s"
DATE_FORMAT = "%H:%M:%S"


def setup_logging(level: str = "INFO") -> None:
    # Un message contenant un caractere hors de l'encodage de la console ne doit
    # pas se perdre : il est echappe plutot que de lever une erreur.
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=LOG_FORMAT,
        datefmt=DATE_FORMAT,
        stream=sys.stdout,
        force=True,
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("watchdog").setLevel(logging.WARNING)
