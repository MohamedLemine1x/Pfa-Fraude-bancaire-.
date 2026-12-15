"""SQLite persistence for FraudScore alerts."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

_DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "alerts.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    alert_id   TEXT PRIMARY KEY,
    tx_id      TEXT,
    risk_level TEXT,
    amount     REAL,
    nameOrig   TEXT,
    nameDest   TEXT,
    ml_score   REAL,
    type       TEXT,
    step       INTEGER,
    timestamp  TEXT,
    status     TEXT DEFAULT 'EN_ATTENTE',
    analyst    TEXT,
    comment    TEXT DEFAULT '',
    client_response TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status);
CREATE INDEX IF NOT EXISTS idx_alerts_risk ON alerts(risk_level);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);
"""


class AlertDatabase:
    def __init__(self, db_path: str | Path = _DEFAULT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        log.info("Opening database: %s", self.db_path)
        self.init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            # Migration des bases creees avant l'ajout de la reponse client.
            colonnes = {r[1] for r in conn.execute("PRAGMA table_info(alerts)")}
            if "client_response" not in colonnes:
                conn.execute(
                    "ALTER TABLE alerts ADD COLUMN client_response TEXT DEFAULT ''"
                )
                log.info("Colonne client_response ajoutee")

    def insert_alert(self, alert: dict[str, Any]) -> None:
        now = datetime.utcnow().isoformat()
        alert.setdefault("created_at", now)
        alert.setdefault("updated_at", now)
        alert.setdefault("status", "EN_ATTENTE")
        alert.setdefault("comment", "")

        cols = list(alert.keys())
        placeholders = ", ".join("?" for _ in cols)
        col_names = ", ".join(cols)

        with self._connect() as conn:
            conn.execute(
                f"INSERT OR IGNORE INTO alerts ({col_names}) VALUES ({placeholders})",
                [alert[c] for c in cols],
            )

    @staticmethod
    def _sanitize_value(v: Any) -> Any:
        if v is None or (isinstance(v, float) and v != v):
            # NaN (pandas 3 : champ manquant d'un DataFrame) est stocke NULL.
            return None
        if hasattr(v, "isoformat"):
            return v.isoformat()
        if isinstance(v, (int, float, str)):
            return v
        return str(v)

    def insert_alerts(self, alerts: list[dict[str, Any]]) -> None:
        if not alerts:
            return
        now = datetime.utcnow().isoformat()
        for a in alerts:
            a.setdefault("created_at", now)
            a.setdefault("updated_at", now)
            a.setdefault("status", "EN_ATTENTE")
            a.setdefault("comment", "")

        cols = list(alerts[0].keys())
        placeholders = ", ".join("?" for _ in cols)
        col_names = ", ".join(cols)

        with self._connect() as conn:
            conn.executemany(
                f"INSERT OR IGNORE INTO alerts ({col_names}) VALUES ({placeholders})",
                [[self._sanitize_value(a[c]) for c in cols] for a in alerts],
            )

    def get_alert(self, alert_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_alerts(
        self,
        filters: dict[str, Any] | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> list[dict]:
        query = "SELECT * FROM alerts"
        params: list[Any] = []

        if filters:
            clauses = []
            for key, val in filters.items():
                if key in ("risk_level", "status", "analyst", "type"):
                    clauses.append(f"{key} = ?")
                    params.append(val)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)

        query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def update_alert(self, alert_id: str, updates: dict[str, Any]) -> bool:
        allowed = {"status", "analyst", "comment", "client_response"}
        safe = {k: v for k, v in updates.items() if k in allowed}
        if not safe:
            return False

        safe["updated_at"] = datetime.utcnow().isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in safe)
        params = list(safe.values()) + [alert_id]

        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE alerts SET {set_clause} WHERE alert_id = ?", params
            )
        return cur.rowcount > 0

    def assurer_dossier_demo(self, compte: str, analyste: str) -> str | None:
        """Garantit qu'un dossier ouvert du `compte` est assigne a `analyste`.

        Sans cela, le parcours de contestation est indemontrable : le client
        conteste, mais aucune de ses alertes n'apparait dans le plan de charge
        de l'analyste de demonstration. Idempotent : ne modifie rien si un tel
        dossier existe deja. Renvoie l'identifiant de l'alerte modifiee.
        """
        if not compte or not analyste:
            return None
        concerne = "(nameOrig = ? OR nameDest = ?)"
        with self._connect() as conn:
            deja = conn.execute(
                f"SELECT 1 FROM alerts WHERE {concerne} AND analyst = ? "
                "AND status IN ('EN_ATTENTE', 'EN_COURS') LIMIT 1",
                (compte, compte, analyste),
            ).fetchone()
            if deja:
                return None
            # Un dossier deja ouvert est prefere : rouvrir un dossier clos
            # effacerait une decision d'analyste.
            cible = conn.execute(
                f"SELECT alert_id, status FROM alerts WHERE {concerne} "
                "ORDER BY status IN ('EN_ATTENTE', 'EN_COURS') DESC, ml_score DESC "
                "LIMIT 1",
                (compte, compte),
            ).fetchone()
            if not cible:
                return None
            statut = (cible["status"] if cible["status"] in ("EN_ATTENTE", "EN_COURS")
                      else "EN_ATTENTE")
            conn.execute(
                "UPDATE alerts SET analyst = ?, status = ?, updated_at = ? "
                "WHERE alert_id = ?",
                (analyste, statut, datetime.utcnow().isoformat(), cible["alert_id"]),
            )
        return cible["alert_id"]

    def count_alerts(self, filters: dict[str, Any] | None = None) -> int:
        query = "SELECT COUNT(*) FROM alerts"
        params: list[Any] = []

        if filters:
            clauses = []
            for key, val in filters.items():
                if key in ("risk_level", "status", "analyst", "type"):
                    clauses.append(f"{key} = ?")
                    params.append(val)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)

        with self._connect() as conn:
            return conn.execute(query, params).fetchone()[0]

    def get_stats(self) -> dict:
        with self._connect() as conn:
            by_status = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM alerts GROUP BY status"
            ).fetchall()
            by_risk = conn.execute(
                "SELECT risk_level, COUNT(*) as cnt FROM alerts GROUP BY risk_level"
            ).fetchall()

        return {
            "by_status": {r["status"]: r["cnt"] for r in by_status},
            "by_risk": {r["risk_level"]: r["cnt"] for r in by_risk},
            "total": sum(r["cnt"] for r in by_status),
        }
