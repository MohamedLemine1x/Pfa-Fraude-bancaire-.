"""SQLite persistence for FraudScore alerts."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.notifications import SEPARATEUR

from src.db.migrations import ajouter_colonne, appliquer

log = logging.getLogger(__name__)

_DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "alerts.db"


def _maintenant() -> str:
    """Horodatage UTC au format historique de la base (ISO, sans fuseau).

    `datetime.utcnow()` est deprecie ; le format reste celui des lignes deja
    enregistrees, que pilotage.py relit avec pd.to_datetime.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()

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
    -- Version de l'artefact qui a produit `ml_score`. Une base anterieure la
    -- recoit par la migration 2 ; la colonne figure ici pour que le schema
    -- canonique reste lisible d'un seul tenant.
    model_version TEXT DEFAULT '',
    -- Titulaire du dossier, par son identifiant de compte. `analyst` ne porte
    -- qu'un nom d'affichage : renommer un analyste orphelinisait ses dossiers,
    -- et deux analystes homonymes etaient indistinguables. Voir section 42.
    analyst_username TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status);
CREATE INDEX IF NOT EXISTS idx_alerts_risk ON alerts(risk_level);
CREATE INDEX IF NOT EXISTS idx_alerts_created ON alerts(created_at DESC);

-- Accuses de lecture des notifications, par utilisateur.
--
-- L'etat "lu" vivait dans st.session_state : un rechargement de page, une
-- reconnexion ou un redemarrage du dashboard le perdait, et toutes les
-- notifications deja traitees redevenaient non lues. Il est desormais persiste.
--
-- La cle porte `updated_at` et non le seul `alert_id` : une alerte modifiee
-- apres sa lecture est un fait nouveau, qui doit re-solliciter l'analyste.
CREATE TABLE IF NOT EXISTS notification_reads (
    username   TEXT NOT NULL,
    notif_key  TEXT NOT NULL,
    alert_id   TEXT NOT NULL,
    read_at    TEXT NOT NULL,
    PRIMARY KEY (username, notif_key)
);
CREATE INDEX IF NOT EXISTS idx_notif_reads_user ON notification_reads(username);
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

    # Evolutions du schema, numerotees. Voir `src/db/migrations.py` : la version
    # est portee par `PRAGMA user_version`, et chaque operation reste sans effet
    # si elle a deja ete appliquee a la main avant la numerotation.
    MIGRATIONS = [
        (1, "reponse du client sur une alerte",
         ajouter_colonne("alerts", "client_response", "TEXT DEFAULT ''")),
        (2, "version du modele ayant produit le score",
         ajouter_colonne("alerts", "model_version", "TEXT DEFAULT ''")),
        (3, "titulaire du dossier par identifiant de compte",
         ajouter_colonne("alerts", "analyst_username", "TEXT DEFAULT ''")),
    ]

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            appliquer(conn, self.MIGRATIONS, "alerts.db")

    def insert_alert(self, alert: dict[str, Any]) -> None:
        now = _maintenant()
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
        now = _maintenant()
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
        allowed = {"status", "analyst", "analyst_username", "comment",
                   "client_response"}
        safe = {k: v for k, v in updates.items() if k in allowed}
        if not safe:
            return False

        safe["updated_at"] = _maintenant()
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
                (analyste, statut, _maintenant(), cible["alert_id"]),
            )
        return cible["alert_id"]

    # ------------------------------------------------------------------
    # Accuses de lecture des notifications
    # ------------------------------------------------------------------

    def notifications_lues(self, username: str) -> set[str]:
        """Cles de notification deja lues par cet utilisateur."""
        if not username:
            return set()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT notif_key FROM notification_reads WHERE username = ?",
                (username,),
            ).fetchall()
        return {r["notif_key"] for r in rows}

    def marquer_lues(self, username: str, cles: dict[str, str]) -> int:
        """Enregistre des accuses de lecture. `cles` associe notif_key -> alert_id.

        Idempotent : relire une notification deja lue ne change rien, et ne
        reecrit pas sa date de lecture.
        """
        if not username or not cles:
            return 0
        now = _maintenant()
        with self._connect() as conn:
            cur = conn.executemany(
                "INSERT OR IGNORE INTO notification_reads "
                "(username, notif_key, alert_id, read_at) VALUES (?, ?, ?, ?)",
                [(username, k, aid, now) for k, aid in cles.items()],
            )
        return cur.rowcount

    def marquer_non_lues(self, username: str, cles: list[str]) -> int:
        """Retire des accuses de lecture : la notification redevient non lue."""
        if not username or not cles:
            return 0
        with self._connect() as conn:
            cur = conn.executemany(
                "DELETE FROM notification_reads WHERE username = ? AND notif_key = ?",
                [(username, k) for k in cles],
            )
        return cur.rowcount

    def purger_accuses_orphelins(self) -> int:
        """Supprime les accuses qui ne peuvent plus servir.

        Deux cas, sans quoi la table croit indefiniment :

        - l'alerte n'existe plus ;
        - l'accuse porte une version perimee de l'alerte. La cle contient
          `updated_at` : chaque modification en cree une nouvelle, et les
          precedentes ne seront plus jamais consultees.
        """
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM notification_reads WHERE alert_id NOT IN "
                "(SELECT alert_id FROM alerts) "
                "OR notif_key NOT IN (SELECT alert_id || ? || COALESCE(updated_at, '') "
                "FROM alerts)",
                (SEPARATEUR,),
            )
        return cur.rowcount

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
