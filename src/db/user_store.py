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

from src.db.migrations import ajouter_colonne, appliquer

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
    -- Adresse ou le code de reinitialisation est remis. Vide tant qu'elle
    -- n'est pas renseignee : le code retombe alors dans le terminal.
    email         TEXT DEFAULT '',
    active        INTEGER DEFAULT 1,
    created_at    REAL,
    updated_at    REAL
);
"""

# Profils amorces au premier demarrage. Aucun mot de passe ici : seulement le
# nom de la variable d'environnement qui le porte.
#
# `.env` sert a **creer** un compte absent, et a rien d'autre ensuite. Une fois
# le compte en base, son mot de passe ne vient plus que du registre : une
# reinitialisation faite depuis l'interface rend la valeur de `.env` perimee, et
# c'est normal. L'amorcage ne doit jamais reecrire une empreinte existante,
# faute de quoi toute reinitialisation serait annulee au redemarrage suivant
# (invariant verifie par `test_l_amorcage_n_ecrase_jamais_un_mot_de_passe_existant`).
# Pour savoir si `.env` concorde encore : `python -m src.verifier_env`.
PROFILS_INITIAUX = [
    {"username": "mohamed", "role": "admin", "account": "", "analyst_name": ""},
    {"username": "analyst", "role": "analyst", "account": "", "analyst_name": "A.Benali"},
    {"username": "responsable", "role": "responsable", "account": "", "analyst_name": ""},
    {"username": "client", "role": "client", "account": "C803116137", "analyst_name": ""},
]


def _variable(username: str) -> str:
    return f"FRAUDSCORE_PWD_{username.upper()}"


def _variable_email(username: str) -> str:
    return f"FRAUDSCORE_EMAIL_{username.upper()}"


def _lire_env(nom: str) -> str:
    """Valeur d'une variable, dans l'environnement puis dans .env."""
    if os.getenv(nom):
        return os.environ[nom].strip()
    if _ENV.exists():
        for ligne in _ENV.read_text().splitlines():
            cle, _, val = ligne.partition("=")
            if cle.strip() == nom and val.strip():
                return val.strip()
    return ""


def email_amorce(username: str) -> str:
    """Adresse de remise lue dans l'environnement, vide a defaut.

    Contrairement au mot de passe, une adresse absente n'est pas inventee : on
    ne peut pas generer une boite aux lettres. Le compte reste alors sans
    adresse, et le code de reinitialisation retombe dans le terminal.
    """
    return _lire_env(_variable_email(username))


def mot_de_passe_amorce(username: str) -> str:
    """Mot de passe lu dans l'environnement puis dans .env ; genere a defaut."""
    nom = _variable(username)
    existant = _lire_env(nom)
    if existant:
        return existant

    valeur = secrets.token_urlsafe(12)
    with _ENV.open("a") as f:
        f.write(f"{nom}={valeur}\n")
    _ENV.chmod(0o600)
    log.warning("Mot de passe de '%s' genere et ecrit dans .env", username)
    return valeur


class UserStore:
    # `PRAGMA user_version` est un compteur unique par **fichier**, et
    # `security.db` est ouvert par trois magasins : SecurityStore (migration 1),
    # SessionStore et celui-ci. La numerotation est donc commune aux trois, et
    # la prochaine migration de l'un d'eux portera le numero 3, quel que soit le
    # magasin qui la declare. Elle est declaree ici parce qu'elle porte sur la
    # table `users`, que SecurityStore cree au prealable : une migration de ce
    # dernier sur `users` echouerait sur « no such table ».
    MIGRATIONS = [
        (2, "adresse de remise du code de reinitialisation",
         ajouter_colonne("users", "email", "TEXT DEFAULT ''")),
    ]

    def __init__(self, db_path: str | Path = _DEFAULT_DB, hacher=None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            appliquer(conn, self.MIGRATIONS, "security.db")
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
                    "account, analyst_name, email, active, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                    (p["username"], hacher(mot_de_passe_amorce(p["username"])),
                     p["role"], p["account"], p["analyst_name"],
                     email_amorce(p["username"]), maintenant, maintenant),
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

    def set_role(self, username: str, role: str) -> bool:
        return self._maj(username, "role", role)

    def set_active(self, username: str, actif: bool) -> bool:
        return self._maj(username, "active", 1 if actif else 0)

    def set_password_hash(self, username: str, empreinte: str) -> bool:
        return self._maj(username, "password_hash", empreinte)

    def set_email(self, username: str, email: str) -> bool:
        """Pose l'adresse de remise. Une chaine vide la retire."""
        return self._maj(username, "email", (email or "").strip())

    def create(self, username: str, password_hash: str, role: str,
               account: str = "", analyst_name: str = "",
               email: str = "") -> None:
        maintenant = time.time()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO users (username, password_hash, role, account, "
                "analyst_name, email, active, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
                (username, password_hash, role, account, analyst_name,
                 (email or "").strip(), maintenant, maintenant))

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
