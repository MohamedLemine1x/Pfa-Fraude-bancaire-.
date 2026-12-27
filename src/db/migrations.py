"""Evolution de schema numerotee, par `PRAGMA user_version`.

Le schema evoluait par sondage de colonnes : chaque ajout demandait son propre
controle sur mesure, repete a chaque demarrage.

    colonnes = {r[1] for r in conn.execute("PRAGMA table_info(alerts)")}
    if "client_response" not in colonnes:
        conn.execute("ALTER TABLE alerts ADD COLUMN client_response TEXT ...")

Cela fonctionne, mais rien n'enregistre dans quel etat se trouve une base. On ne
peut ni savoir si une migration a ete appliquee, ni la faire suivre d'une autre
sans ecrire un second sondage, ni s'apercevoir qu'une base de developpement est
restee en arriere. Une colonne ajoutee par l'un des contributeurs et absente
chez l'autre ne se voit qu'au premier plantage.

`user_version` est un entier que SQLite stocke dans l'en-tete du fichier, sans
table ni dependance. Chaque migration porte un numero ; seules celles dont le
numero depasse la version de la base sont appliquees, dans l'ordre.

**Les migrations restent idempotentes.** Les bases existantes sont en version 0
tout en ayant deja recu les anciennes migrations : rejouer un `ADD COLUMN`
echouerait sur « duplicate column name ». Chacune verifie donc l'etat avant
d'agir, et la numerotation sert a ne pas la rejouer pour rien.
"""

from __future__ import annotations

import logging
import sqlite3
from typing import Callable, Sequence

log = logging.getLogger(__name__)

# (numero, description, operation)
Migration = "tuple[int, str, Callable[[sqlite3.Connection], None]]"


def version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def colonnes(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def ajouter_colonne(table: str, nom: str, definition: str) -> Callable:
    """Migration d'ajout de colonne, sans effet si elle est deja la."""
    def operation(conn: sqlite3.Connection) -> None:
        if nom not in colonnes(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
    return operation


def appliquer(conn: sqlite3.Connection, migrations: Sequence, base: str) -> int:
    """Applique les migrations en retard et rend la nouvelle version.

    `user_version` n'accepte pas de parametre lie : le numero est donc
    interpole, et il vient exclusivement de la liste ci-dessous, jamais d'une
    entree exterieure.
    """
    courante = version(conn)
    attendue = max((n for n, _, _ in migrations), default=0)
    if courante >= attendue:
        return courante

    for numero, description, operation in sorted(migrations):
        if numero <= courante:
            continue
        operation(conn)
        conn.execute(f"PRAGMA user_version = {int(numero)}")
        log.info("%s : migration %d appliquee — %s", base, numero, description)

    return version(conn)
