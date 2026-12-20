"""Donnees de demonstration, sans telechargement PaySim ni entrainement.

    python src/seed_demo.py            # ecrit data/ si les fichiers n'existent pas
    python src/seed_demo.py --force    # remplace l'echantillon et la base d'alertes

Reprend le generateur du prototype (dashboard/utils/mock_data.py) : 425
transactions sur 744 pas, avec cycles, comptes mules et concentration injectes.
Ecrit l'echantillon lu par l'API (data/processed/dashboard_sample.parquet) et la
base d'alertes (data/alerts.db), puis :

- rattache le compte du client de demonstration a un compte du jeu, pour que
  son espace ne soit pas vide ;
- assigne un de ses dossiers ouverts a l'analyste de demonstration ;
- ajoute quelques reponses de clients (contestees et reconnues), pour que la
  boucle de contestation soit visible des le premier demarrage.

Les scores viennent du generateur, pas d'un modele : l'assistant et la page
Explicabilite le signalent (mode demonstration).
"""
from __future__ import annotations

import argparse
import random
import sqlite3
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(RACINE / "dashboard"))

from src.controle_qualite import controler_echantillon  # noqa: E402
from src.db.database import AlertDatabase  # noqa: E402
from src.db.user_store import PROFILS_INITIAUX  # noqa: E402

ECHANTILLON = RACINE / "data" / "processed" / "dashboard_sample.parquet"
BASE = RACINE / "data" / "alerts.db"
OUVERTS = ("EN_ATTENTE", "EN_COURS")


def _profil(role: str, champ: str) -> str:
    return next((p[champ] for p in PROFILS_INITIAUX if p["role"] == role), "")


def _dater(al) -> None:
    """Etale ouvertures et clotures sur deux semaines.

    Sans cela toutes les alertes naissent a l'instant de l'amorcage : l'ecran
    Pilotage affichait un delai de traitement nul et aucun dossier en souffrance.
    """
    from datetime import datetime, timedelta, timezone

    alea = random.Random(11)
    maintenant = datetime.now(timezone.utc).replace(tzinfo=None)
    creations, maj = [], []
    for statut in al["status"]:
        cree = maintenant - timedelta(hours=alea.uniform(12, 14 * 24))
        if statut in ("CONFIRME", "FAUX_POSITIF"):
            fin = cree + timedelta(hours=alea.uniform(2, 96))
        elif statut == "EN_COURS":
            fin = cree + timedelta(hours=alea.uniform(1, 24))
        else:
            fin = cree
        fin = min(fin, maintenant)
        creations.append(cree.isoformat())
        maj.append(fin.isoformat())
    al["created_at"], al["updated_at"] = creations, maj


def generer(echantillon: Path = ECHANTILLON, base: Path = BASE) -> dict:
    from utils import mock_data

    compte_client = _profil("client", "account")
    analyste = _profil("analyst", "analyst_name")

    tx = mock_data.get_transactions()
    al = mock_data.get_alerts()

    # Compte ordinaire du jeu, avec plusieurs operations et une alerte ouverte,
    # renomme en compte du client de demonstration.
    ouverts = al[al["status"].isin(OUVERTS)]
    compte = next(c for c in ouverts["nameOrig"].value_counts().index
                  if (tx["nameOrig"] == c).sum() + (tx["nameDest"] == c).sum() >= 4)
    for df in (tx, al):
        for col in ("nameOrig", "nameDest"):
            df.loc[df[col] == compte, col] = compte_client

    controler_echantillon(tx, min_scores=100)

    echantillon.parent.mkdir(parents=True, exist_ok=True)
    tx.to_parquet(echantillon)

    if base.exists():
        base.unlink()
    db = AlertDatabase(base)
    al["timestamp"] = al["timestamp"].astype(str)
    al["client_response"] = ""
    _dater(al)
    db.insert_alerts(al.to_dict("records"))

    dossier = db.assurer_dossier_demo(compte_client, analyste)
    alea = random.Random(7)
    with sqlite3.connect(base) as c:
        if dossier is None:  # deja assigne par le generateur
            dossier = c.execute(
                "SELECT alert_id FROM alerts WHERE (nameOrig=? OR nameDest=?) AND analyst=? "
                "AND status IN ('EN_ATTENTE','EN_COURS') ORDER BY ml_score DESC",
                (compte_client, compte_client, analyste)).fetchone()[0]
        c.execute("UPDATE alerts SET client_response='contestee' WHERE alert_id=?", (dossier,))
        autres = [r[0] for r in c.execute(
            "SELECT alert_id FROM alerts WHERE status IN ('EN_ATTENTE','EN_COURS') "
            "AND alert_id<>? ORDER BY ml_score", (dossier,))]
        moitie = len(autres) // 2
        for a in alea.sample(autres[:moitie], 3):
            c.execute("UPDATE alerts SET client_response='contestee' WHERE alert_id=?", (a,))
        for a in alea.sample(autres[moitie:], 4):
            c.execute("UPDATE alerts SET client_response='reconnue' WHERE alert_id=?", (a,))
        reconnue = c.execute(
            "SELECT alert_id FROM alerts WHERE (nameOrig=? OR nameDest=?) AND alert_id<>?",
            (compte_client, compte_client, dossier)).fetchone()
        if reconnue:
            c.execute("UPDATE alerts SET client_response='reconnue' WHERE alert_id=?", reconnue)
        contestees = c.execute(
            "SELECT count(*) FROM alerts WHERE client_response='contestee'").fetchone()[0]

    return {"transactions": len(tx), "alertes": len(al),
            "taux_fraude": round(100 * tx["isFraud"].mean(), 1),
            "compte_client": compte_client, "dossier_demo": dossier,
            "contestations": contestees}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--force", action="store_true",
                   help="remplacer l'echantillon et la base d'alertes existants")
    args = p.parse_args()

    deja = [f for f in (ECHANTILLON, BASE) if f.exists()]
    if deja and not args.force:
        noms = ", ".join(str(f.relative_to(RACINE)) for f in deja)
        raise SystemExit(f"Deja present : {noms}. Rien n'a ete ecrit ; "
                         "relancer avec --force pour remplacer ces donnees.")

    r = generer()
    print(f"{r['transactions']} transactions, {r['alertes']} alertes, "
          f"{r['taux_fraude']} % de fraude ; client {r['compte_client']}, "
          f"dossier de demonstration {r['dossier_demo']}, "
          f"{r['contestations']} contestation(s).")


if __name__ == "__main__":
    main()
