"""Magasins de securite persistants : verrouillages, revocations, audit.

Complete `session_store.py`. Trois etats vivaient en memoire du processus :

- **verrouillages anti-force brute** : un attaquant bloque retrouvait ses droits
  au moindre redemarrage — la persistance manquante affaiblissait la securite ;
- **jetons revoques** : un jeton revoque redevenait valide ;
- **journal d'audit** : ecrit dans les logs applicatifs, donc perdu, alors qu'il
  trace des actions sensibles (changement de role, reinitialisation).

Comme pour les sessions, les valeurs sensibles sont stockees **hachees**.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

from src.db.session_store import empreinte

from src.db.migrations import ajouter_colonne, appliquer

log = logging.getLogger(__name__)

_DEFAULT_DB = Path(__file__).resolve().parent.parent.parent / "data" / "security.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS login_attempts (
    cle       TEXT NOT NULL,          -- empreinte de l'IP ou du compte
    portee    TEXT NOT NULL,          -- 'ip' ou 'compte'
    instant   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attempts ON login_attempts(cle, portee, instant);

CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti_hash   TEXT PRIMARY KEY,
    expire_le  REAL NOT NULL
);

-- Revocation par compte : tout jeton emis avant l'instant indique est refuse.
-- Revoquer jeton par jeton ne suffisait pas : la deconnexion ne connaissait
-- que le jeton d'acces presente, et le jeton de rafraichissement restait
-- utilisable 24 h pour en obtenir de nouveaux. La deconnexion ne revoque que
-- les jetons de rafraichissement ; la desactivation, un changement de role ou
-- de mot de passe revoquent aussi les jetons d'acces.
CREATE TABLE IF NOT EXISTS revocations_compte (
    compte_hash            TEXT PRIMARY KEY,
    rafraichissement_avant REAL NOT NULL DEFAULT 0,
    acces_avant            REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    instant   REAL NOT NULL,
    acteur    TEXT,
    action    TEXT NOT NULL,
    cible     TEXT,
    ip        TEXT,
    details   TEXT,
    -- Chainage : chaque entree scelle la precedente. Supprimer ou modifier une
    -- ligne rompt la chaine et devient donc detectable.
    precedent TEXT,
    empreinte TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_instant ON audit_log(instant DESC);
"""


def _chainer_audit(conn) -> None:
    """Ajoute les deux colonnes du chainage, si elles manquent."""
    for nom in ("precedent", "empreinte"):
        ajouter_colonne("audit_log", nom, "TEXT")(conn)


class SecurityStore:
    # Chainage du journal d'audit : `precedent` porte l'empreinte de l'entree
    # qui precede, `empreinte` celle de l'entree courante. Voir
    # `src/db/migrations.py`.
    MIGRATIONS = [
        (1, "chainage du journal d'audit", _chainer_audit),
    ]

    def __init__(self, db_path: str | Path = _DEFAULT_DB) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)
            appliquer(conn, self.MIGRATIONS, "security.db")
            orphelines = conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE empreinte IS NULL").fetchone()[0]
        if orphelines:
            # Entrees anterieures a l'ajout du chainage : on les scelle une fois.
            log.info("Scellement de %d entree(s) d'audit existantes", orphelines)
            self._resceller()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # ── Verrouillage anti-force brute ────────────────────────
    def record_attempt(self, cle: str, portee: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO login_attempts (cle, portee, instant) VALUES (?, ?, ?)",
                (empreinte(cle), portee, time.time()),
            )

    def count_attempts(self, cle: str, portee: str, fenetre: int) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM login_attempts "
                "WHERE cle = ? AND portee = ? AND instant > ?",
                (empreinte(cle), portee, time.time() - fenetre),
            ).fetchone()[0]

    def oldest_attempt(self, cle: str, portee: str, fenetre: int) -> float | None:
        with self._connect() as conn:
            r = conn.execute(
                "SELECT MIN(instant) FROM login_attempts "
                "WHERE cle = ? AND portee = ? AND instant > ?",
                (empreinte(cle), portee, time.time() - fenetre),
            ).fetchone()[0]
        return r

    def clear_attempts(self, cle: str, portee: str | None = None) -> None:
        with self._connect() as conn:
            if portee:
                conn.execute("DELETE FROM login_attempts WHERE cle = ? AND portee = ?",
                             (empreinte(cle), portee))
            else:
                conn.execute("DELETE FROM login_attempts WHERE cle = ?", (empreinte(cle),))

    def locked_keys(self, portee: str, fenetre: int, seuil: int) -> list[tuple[str, int]]:
        """Cles verrouillees : (empreinte, nombre de tentatives). Pour la supervision."""
        with self._connect() as conn:
            return [(r["cle"], r["n"]) for r in conn.execute(
                "SELECT cle, COUNT(*) AS n FROM login_attempts "
                "WHERE portee = ? AND instant > ? GROUP BY cle HAVING n >= ?",
                (portee, time.time() - fenetre, seuil))]

    def purge_attempts(self, fenetre: int) -> int:
        with self._connect() as conn:
            return conn.execute("DELETE FROM login_attempts WHERE instant <= ?",
                                (time.time() - fenetre,)).rowcount

    # ── Revocation de jetons ─────────────────────────────────
    def revoke(self, jti: str, expire_le: float) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO revoked_tokens (jti_hash, expire_le) VALUES (?, ?)",
                (empreinte(jti), expire_le),
            )

    def is_revoked(self, jti: str) -> bool:
        with self._connect() as conn:
            return conn.execute("SELECT 1 FROM revoked_tokens WHERE jti_hash = ?",
                                (empreinte(jti),)).fetchone() is not None

    def purge_revoked(self) -> int:
        """Un jeton expire n'a plus besoin d'etre revoque : le registre reste borne."""
        with self._connect() as conn:
            return conn.execute("DELETE FROM revoked_tokens WHERE expire_le < ?",
                                (time.time(),)).rowcount

    def count_revoked(self) -> int:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM revoked_tokens").fetchone()[0]

    def revoquer_compte(self, compte: str, instant: float, acces: bool = False) -> None:
        """Refuse les jetons de rafraichissement du compte emis avant `instant`,
        et ses jetons d'acces si `acces` est vrai."""
        cle = empreinte(compte)
        with self._connect() as conn:
            conn.execute("INSERT OR IGNORE INTO revocations_compte (compte_hash) VALUES (?)",
                         (cle,))
            conn.execute("UPDATE revocations_compte SET rafraichissement_avant = ? "
                         "WHERE compte_hash = ?", (instant, cle))
            if acces:
                conn.execute("UPDATE revocations_compte SET acces_avant = ? "
                             "WHERE compte_hash = ?", (instant, cle))

    def revocation_compte(self, compte: str) -> tuple[float, float]:
        """(rafraichissement, acces) : instants avant lesquels les jetons du
        compte sont refuses ; (0, 0) si aucune revocation."""
        with self._connect() as conn:
            r = conn.execute(
                "SELECT rafraichissement_avant, acces_avant FROM revocations_compte "
                "WHERE compte_hash = ?", (empreinte(compte),)).fetchone()
        return (r[0], r[1]) if r else (0.0, 0.0)

    # ── Journal d'audit, chaine par empreinte ────────────────
    @staticmethod
    def _sceau(precedent: str, instant: float, acteur: str, action: str,
               cible: str, ip: str, details: str | None) -> str:
        """Empreinte d'une entree, incluant celle de la precedente."""
        brut = "|".join([precedent or "", f"{instant:.6f}", acteur or "", action,
                         cible or "", ip or "", details or ""])
        return hashlib.sha256(brut.encode()).hexdigest()

    def audit(self, action: str, acteur: str = "", cible: str = "",
              ip: str = "", details: dict[str, Any] | None = None) -> None:
        instant = time.time()
        payload = json.dumps(details, ensure_ascii=False) if details else None
        with self._connect() as conn:
            precedent = conn.execute(
                "SELECT empreinte FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
            precedent = precedent[0] if precedent else ""
            conn.execute(
                "INSERT INTO audit_log "
                "(instant, acteur, action, cible, ip, details, precedent, empreinte) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (instant, acteur, action, cible, ip, payload, precedent,
                 self._sceau(precedent, instant, acteur, action, cible, ip, payload)),
            )

    def verifier_integrite(self) -> dict[str, Any]:
        """Reparcourt la chaine. Signale la premiere entree alteree ou manquante."""
        with self._connect() as conn:
            lignes = list(conn.execute(
                "SELECT id, instant, acteur, action, cible, ip, details, precedent, "
                "empreinte FROM audit_log ORDER BY id"))
        attendu = ""
        for r in lignes:
            if (r["precedent"] or "") != attendu:
                return {"intacte": False, "entrees": len(lignes), "rupture": r["id"],
                        "motif": "chainon manquant ou reordonne"}
            calcule = self._sceau(r["precedent"], r["instant"], r["acteur"],
                                  r["action"], r["cible"], r["ip"], r["details"])
            if calcule != (r["empreinte"] or ""):
                return {"intacte": False, "entrees": len(lignes), "rupture": r["id"],
                        "motif": "contenu modifie"}
            attendu = r["empreinte"]
        return {"intacte": True, "entrees": len(lignes), "rupture": None, "motif": ""}

    def purger_audit(self, retention_jours: int) -> int:
        """Purge les entrees trop anciennes.

        Une suppression rompt necessairement le chainage. Plutot que de laisser
        une chaine invalide, on consigne l'operation (nombre d'entrees retirees
        et empreinte de la derniere supprimee, qui sert d'ancrage verifiable),
        puis on rescelle la chaine restante.
        """
        limite = time.time() - retention_jours * 86400
        with self._connect() as conn:
            anciennes = list(conn.execute(
                "SELECT id, empreinte FROM audit_log WHERE instant < ? ORDER BY id",
                (limite,)))
            if not anciennes:
                return 0
            conn.execute("DELETE FROM audit_log WHERE instant < ?", (limite,))

        self._resceller()
        self.audit("purge_journal", details={
            "entrees_supprimees": len(anciennes),
            "retention_jours": retention_jours,
            "ancrage": anciennes[-1]["empreinte"],
        })
        return len(anciennes)

    def _resceller(self) -> None:
        """Recalcule le chainage sur les entrees presentes, en repartant de zero."""
        with self._connect() as conn:
            lignes = list(conn.execute(
                "SELECT id, instant, acteur, action, cible, ip, details "
                "FROM audit_log ORDER BY id"))
            precedent = ""
            for r in lignes:
                empreinte_ = self._sceau(precedent, r["instant"], r["acteur"],
                                         r["action"], r["cible"], r["ip"], r["details"])
                conn.execute(
                    "UPDATE audit_log SET precedent = ?, empreinte = ? WHERE id = ?",
                    (precedent, empreinte_, r["id"]))
                precedent = empreinte_

    def audit_entries(self, limit: int = 200, action: str | None = None) -> list[dict]:
        requete = "SELECT * FROM audit_log"
        params: list[Any] = []
        if action:
            requete += " WHERE action = ?"
            params.append(action)
        requete += " ORDER BY instant DESC LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(requete, params)]

    def audit_actions(self) -> list[str]:
        with self._connect() as conn:
            return [r[0] for r in conn.execute(
                "SELECT DISTINCT action FROM audit_log ORDER BY action")]
