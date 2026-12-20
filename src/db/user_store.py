"""Registre des utilisateurs, persistant et sans secret dans le code.

Les comptes vivaient dans un dictionnaire Python, avec leurs mots de passe en
clair au milieu du code source — donc dans l'historique Git. Ils sont desormais
stockes en base, haches par bcrypt, et amorces depuis `.env` (ignore par git).

Un mot de passe absent de `.env` est genere aleatoirement, ecrit dans ce fichier
et signale dans les logs : le depot ne contient plus aucun secret.
"""

from __future__ import annotations

import logging
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any, Iterator

log = logging.getLogger(__name__)

_RACINE = Path(__file__).resolve().parent.parent.parent
_DEFAULT_DB = _RACINE / "data" / "security.db"
_ENV = _RACINE / ".env"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL,
    account       TEXT DEFAULT '',
    analyst_name  TEXT DEFAULT '',
    active        INTEGER DEFAULT 1,
    created_at    REAL,
    updated_at    REAL,
    -- Instant avant lequel tout jeton de ce compte est refuse. Un jeton JWT
    -- etant autonome, desactiver un compte ou changer son role ne l'atteignait
    -- pas : il restait valable jusqu'a son echeance. Cet horodatage rend
    -- l'invalidation immediate sans renoncer a l'absence d'etat du jeton.
    jetons_invalides_avant REAL DEFAULT 0
);
"""

# Profils amorces au premier demarrage. Aucun mot de passe ici : seulement le
# nom de la variable d'environnement qui le porte.
PROFILS_INITIAUX = [
    {"username": "mohamed", "role": "admin", "account": "", "analyst_name": ""},
    {"username": "analyst", "role": "analyst", "account": "", "analyst_name": "A.Benali"},
    {"username": "responsable", "role": "responsable", "account": "", "analyst_name": ""},
    {"username": "client", "role": "client", "account": "C803116137", "analyst_name": ""},
]


def _variable(username: str) -> str:
    return f"FRAUDSCORE_PWD_{username.upper()}"


def mot_de_passe_amorce(username: str) -> str:
    """Mot de passe lu dans l'environnement puis dans .env ; genere a defaut."""
    nom = _variable(username)
    if os.getenv(nom):
        return os.environ[nom]

    if _ENV.exists():
        for ligne in _ENV.read_text().splitlines():
            cle, _, val = ligne.partition("=")
            if cle.strip() == nom and val.strip():
                return val.strip()

    valeur = secrets.token_urlsafe(12)
    with _ENV.open("a") as f:
        f.write(f"{nom}={valeur}\n")
    _ENV.chmod(0o600)
    log.warning("Mot de passe de '%s' genere et ecrit dans .env", username)
    return valeur


class UserStore:
    def __init__(self, db_path: str | Path = _DEFAULT_DB, hacher=None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            # Migration d'une base anterieure a la colonne d'invalidation.
            colonnes = {r[1] for r in conn.execute("PRAGMA table_info(users)")}
            if "jetons_invalides_avant" not in colonnes:
                conn.execute("ALTER TABLE users ADD COLUMN "
                             "jetons_invalides_avant REAL DEFAULT 0")
                log.info("Registre : colonne d'invalidation des jetons ajoutee")
            presents = {
                r[0] for r in conn.execute("SELECT username FROM users").fetchall()
            }
        # Un profil ajoute apres la premiere mise en service (le responsable, par
        # exemple) doit etre cree sur une base deja peuplee : on amorce des qu'un
        # profil initial manque, l'insertion etant idempotente.
        manquants = [p for p in PROFILS_INITIAUX if p["username"] not in presents]
        if manquants and hacher:
            self._amorcer(hacher, manquants)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _amorcer(self, hacher, profils=None) -> None:
        profils = PROFILS_INITIAUX if profils is None else profils
        maintenant = time.time()
        with self._connect() as conn:
            for p in profils:
                conn.execute(
                    "INSERT OR IGNORE INTO users (username, password_hash, role, "
                    "account, analyst_name, active, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                    (p["username"], hacher(mot_de_passe_amorce(p["username"])),
                     p["role"], p["account"], p["analyst_name"], maintenant, maintenant),
                )
        log.info("Registre d'utilisateurs amorce (%d comptes)", len(profils))

    # ── Lecture ──────────────────────────────────────────────
    def get(self, username: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM users WHERE username = ?",
                             (username,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["active"] = bool(d["active"])
        return d

    def all(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            lignes = conn.execute("SELECT * FROM users ORDER BY username").fetchall()
        comptes = {}
        for r in lignes:
            d = dict(r)
            d["active"] = bool(d["active"])
            comptes[d["username"]] = d
        return comptes

    # ── Ecriture ─────────────────────────────────────────────
    def _maj(self, username: str, champ: str, valeur: Any) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE users SET {champ} = ?, updated_at = ? WHERE username = ?",
                (valeur, time.time(), username))
        return cur.rowcount > 0

    def invalider_jetons(self, username: str) -> bool:
        """Refuse tout jeton de ce compte emis jusqu'a maintenant.

        Appele par les trois operations qui changent ce qu'un jeton atteste :
        changement de role, desactivation, changement de mot de passe. Une
        seconde est ajoutee car `iat` est arrondi a la seconde a l'emission :
        sans cette marge, un jeton emis dans la meme seconde survivrait.
        """
        return self._maj(username, "jetons_invalides_avant", time.time() + 1)

    def set_role(self, username: str, role: str) -> bool:
        change = self._maj(username, "role", role)
        if change:
            self.invalider_jetons(username)
        return change

    def set_active(self, username: str, actif: bool) -> bool:
        change = self._maj(username, "active", 1 if actif else 0)
        if change:
            self.invalider_jetons(username)
        return change

    def set_password_hash(self, username: str, empreinte: str) -> bool:
        change = self._maj(username, "password_hash", empreinte)
        if change:
            self.invalider_jetons(username)
        return change

    def create(self, username: str, password_hash: str, role: str,
               account: str = "", analyst_name: str = "") -> None:
        maintenant = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO users (username, password_hash, role, account, "
                "analyst_name, active, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
                (username, password_hash, role, account, analyst_name, maintenant, maintenant))

    def delete(self, username: str) -> bool:
        with self._connect() as conn:
            return conn.execute("DELETE FROM users WHERE username = ?",
                                (username,)).rowcount > 0


class RegistreUtilisateurs:
    """Facade en lecture, compatible avec l'ancien dictionnaire `_USERS`.

    Les appelants font `_USERS.get(nom)`, `_USERS[nom]`, `.items()`, `len()`.
    Les modifications passent en revanche par les fonctions dediees de
    `security.py`, afin qu'elles soient persistees et tracees.
    """

    def __init__(self, store: UserStore) -> None:
        self._store = store

    def get(self, username: str, defaut=None):
        return self._store.get(username) or defaut

    def __getitem__(self, username: str) -> dict[str, Any]:
        u = self._store.get(username)
        if u is None:
            raise KeyError(username)
        return u

    def __contains__(self, username: str) -> bool:
        return self._store.get(username) is not None

    def __iter__(self) -> Iterator[str]:
        return iter(self._store.all())

    def __len__(self) -> int:
        return len(self._store.all())

    def items(self):
        return self._store.all().items()

    def keys(self):
        return self._store.all().keys()

    def values(self):
        return self._store.all().values()
