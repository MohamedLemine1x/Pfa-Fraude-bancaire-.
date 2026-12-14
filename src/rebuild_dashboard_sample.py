"""Reconstruit l'echantillon du dashboard autour de comptes reellement actifs.

L'echantillon d'origine etait un tirage uniforme : aucun compte n'y apparaissait
plus de deux fois, ce qui vidait l'espace client et appauvrissait le graphe
transactionnel. Ce script conserve l'integralite de l'historique de quelques
comptes choisis, puis complete par un tirage aleatoire.

Les scores sont produits par le modele reellement entraine, avec les variables de
graphe et node2vec deja calculees : aucun score n'est invente.

    python3 -m src.rebuild_dashboard_sample --accounts C803116137
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.controle_qualite import (
    MIN_SCORES_DISTINCTS, EchantillonAberrant, controler_echantillon,
)
from src.logging_config import setup_logging
from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import (
    engineer_features, compute_frequency_features, apply_frequency_features,
)
from src.graph.features import merge_graph_features
from src.graph.node2vec_features import merge_node2vec_features

log = logging.getLogger(__name__)

RAW = PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"
PROCESSED = PROJECT_ROOT / "data" / "processed"
MODELS = PROJECT_ROOT / "models"


def build(comptes: list[str], n_total: int = 5000, ratio_fraude: float = 0.05) -> pd.DataFrame:
    df = clean_data(load_raw_data(RAW))
    log.info("Jeu complet : %d lignes", len(df))

    focus = df[df["nameOrig"].isin(comptes) | df["nameDest"].isin(comptes)]
    log.info("Comptes retenus : %d operations, %d fraude(s)",
             len(focus), int(focus["isFraud"].sum()))
    if focus.empty:
        raise SystemExit("Aucune operation pour ces comptes.")

    reste = df.drop(focus.index)
    frauds = reste[reste["isFraud"] == 1]
    legit = reste[reste["isFraud"] == 0]
    n_fraude = max(0, min(int(n_total * ratio_fraude) - int(focus["isFraud"].sum()), len(frauds)))
    n_legit = max(0, n_total - len(focus) - n_fraude)

    sample = pd.concat([
        focus,
        frauds.sample(n=n_fraude, random_state=42),
        legit.sample(n=n_legit, random_state=42),
    ]).reset_index(drop=True)
    log.info("Echantillon : %d lignes, %d fraudes", len(sample), int(sample["isFraud"].sum()))

    # ── Scoring par le modele reel ──────────────────────────
    freq_maps = compute_frequency_features(df)
    featured = engineer_features(apply_frequency_features(sample.copy(), freq_maps))

    for chemin, fusion in [
        (PROCESSED / "graph_features.parquet", merge_graph_features),
        (PROCESSED / "node2vec_embeddings.parquet", merge_node2vec_features),
    ]:
        if chemin.exists():
            featured = fusion(
                featured.assign(nameOrig=sample["nameOrig"], nameDest=sample["nameDest"]),
                pd.read_parquet(chemin),
            ).drop(columns=["nameOrig", "nameDest"], errors="ignore")

    model = joblib.load(MODELS / "best_model.joblib")
    colonnes = pd.read_json(MODELS / "feature_names.json", typ="series").tolist()
    manquantes = [c for c in colonnes if c not in featured.columns]
    if manquantes:
        log.warning("%d variable(s) absente(s), mises a 0 : %s",
                    len(manquantes), manquantes[:5])
        for c in manquantes:
            featured[c] = 0

    proba = model.predict_proba(featured[colonnes].values.astype(np.float32))[:, 1]
    sample["ml_score"] = np.round(proba, 4)
    sample["risk_level"] = pd.cut(
        sample["ml_score"], bins=[-0.01, 0.50, 0.80, 1.01],
        labels=["FAIBLE", "MODERE", "ELEVE"],
    ).astype(str)

    # Les operations des comptes suivis d'abord : identifiants stables et lisibles.
    sample["_focus"] = sample.index < len(focus)
    sample = sample.sort_values(["_focus", "step"], ascending=[False, True]).reset_index(drop=True)
    sample["id"] = [f"TX-{i}" for i in range(len(sample))]
    base = datetime(2024, 1, 1)
    sample["timestamp"] = sample["step"].apply(lambda s: base + timedelta(hours=int(s)))

    garder = ["id", "step", "timestamp", "type", "amount", "nameOrig", "nameDest",
              "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest",
              "isFraud", "ml_score", "risk_level"]
    out = sample[garder].copy()
    for col in out.select_dtypes("category").columns:
        out[col] = out[col].cat.remove_unused_categories()
    return out


def main() -> None:
    setup_logging()
    ap = argparse.ArgumentParser(description="Reconstruit l'echantillon du dashboard")
    ap.add_argument("--accounts", nargs="+", required=True,
                    help="Comptes dont l'historique complet est conserve")
    ap.add_argument("--total", type=int, default=5000)
    ap.add_argument("--min-scores", type=int, default=MIN_SCORES_DISTINCTS,
                    help="Nombre minimal de scores distincts exige (controle de qualite)")
    args = ap.parse_args()

    out = build(args.accounts, n_total=args.total)
    # Garde-fou avant toute ecriture : un echantillon aberrant ne doit pas
    # remplacer silencieusement le precedent (voir src/controle_qualite.py).
    try:
        controler_echantillon(out, min_scores=args.min_scores)
    except EchantillonAberrant as e:
        log.error("%s", e)
        raise SystemExit(str(e)) from None
    chemin = PROCESSED / "dashboard_sample.parquet"
    out.to_parquet(chemin, index=False)
    log.info("Ecrit : %s (%d lignes)", chemin, len(out))

    for compte in args.accounts:
        mien = out[(out.nameOrig == compte) | (out.nameDest == compte)]
        log.info("  %s : %d operations, %d signalee(s) ELEVE/MODERE",
                 compte, len(mien), int(mien.risk_level.isin(["ELEVE", "MODERE"]).sum()))


if __name__ == "__main__":
    main()
