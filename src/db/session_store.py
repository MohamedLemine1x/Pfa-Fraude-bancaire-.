"""Magasin de sessions persistant (SQLite).

Deux defauts du magasin en memoire sont corriges ici :

1. **Perte au redemarrage.** Un dictionnaire Python disparait avec le processus,
   ce qui deconnectait tout le monde a chaque redeploiement et remettait a zero
   les verrouillages anti-force brute — un affaiblissement, pas une protection.

2. **Identifiants stockes en clair.** Seule l'empreinte SHA-256 de l'identifiant
   de session est conservee, comme pour un mot de passe : une copie de la base
   ne livre aucun identifiant rejouable. L'identifiant en clair n'existe que
   dans le cookie du client.

En production, Redis remplacerait avantageusement SQLite (expiration native,
partage entre instances).
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_DEFAULT_DB = Path(__file__).resolve().parent.parent.parent / "data" / "security.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id_hash         TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL,
    created_at      REAL NOT NULL,
    last_activity   REAL NOT NULL,
    ip              TEXT,
    user_agent_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
"""


def empreinte(valeur: str) -> str:
    """Empreinte stockee a la place de la valeur en clair."""
    return hashlib.sha256(valeur.encode()).hexdigest()


class SessionStore:
    def __init__(self, db_path: str | Path = _DEFAULT_DB) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def create(self, session_id: str, donnees: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO sessions "
                "(id_hash, user_id, created_at, last_activity, ip, user_agent_hash) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (empreinte(session_id), donnees["user_id"], donnees["created_at"],
                 donnees["last_activity"], donnees["ip"], donnees["user_agent_hash"]),
            )

    def get(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE id_hash = ?", (empreinte(session_id),)
            ).fetchone()
        return dict(row) if row else None

    def touch(self, session_id: str, instant: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET last_activity = ? WHERE id_hash = ?",
                (instant, empreinte(session_id)),
            )

    def delete(self, session_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE id_hash = ?", (empreinte(session_id),))

    def ids_of_user(self, user_id: str) -> list[str]:
        """Empreintes des sessions d'un utilisateur (pour une deconnexion globale)."""
        with self._connect() as conn:
            return [r["id_hash"] for r in conn.execute(
                "SELECT id_hash FROM sessions WHERE user_id = ?", (user_id,))]

    def delete_by_hash(self, id_hash: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE id_hash = ?", (id_hash,))

    def all(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM sessions ORDER BY created_at")]

    def cleanup(self, idle_timeout: int, absolute_timeout: int) -> int:
        now = time.time()
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM sessions WHERE ? - last_activity > ? OR ? - created_at > ?",
                (now, idle_timeout, now, absolute_timeout),
            )
        return cur.rowcount

    def clear(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM sessions")
