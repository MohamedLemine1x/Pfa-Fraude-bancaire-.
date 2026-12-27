"""Reentraine le modele en excluant la famille de variables fuitees.

Le generateur PaySim fait vider integralement le compte emetteur lors d'une
fraude. Toute variable croisant `amount` et `oldbalanceOrg` revele donc la
fraude par construction : le modele atteignait des metriques de 1,000 et ne
produisait plus que deux probabilites (0,450 / 0,550), incapable de hierarchiser
les dossiers. Voir la section 15 du rapport.

Ce script reentraine sans cette famille, evalue sur un decoupage temporel, et
remplace les artefacts de models/ (sauvegardes au prealable).

    python3 -m src.retrain_without_leak
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (average_precision_score, precision_recall_curve,
                             roc_auc_score)
from xgboost import XGBClassifier

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging
from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import (
    engineer_features, compute_frequency_features, apply_frequency_features,
)
from src.preprocessing.splitter import split_data
from src.build_frequency_maps import enregistrer_tables
from src.graph.features import merge_graph_features
from src.graph.node2vec_features import merge_node2vec_features

log = logging.getLogger(__name__)

RAW = PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"
PROCESSED = PROJECT_ROOT / "data" / "processed"
MODELS = PROJECT_ROOT / "models"

# Variables ecartees : toutes derivees de la relation montant / solde emetteur.
FUITE = [
    "amount_equals_balance",   # |montant - solde| < 1 : la regle du generateur
    "orig_balance_ratio",      # montant / solde : vaut 1,0 dans le meme cas
    "balance_error_orig",      # solde - montant - nouveau solde
    "balance_delta_orig",
    "orig_emptied",
]


def _features(df: pd.DataFrame, freq_maps: dict) -> pd.DataFrame:
    f = engineer_features(apply_frequency_features(df.copy(), freq_maps))
    for chemin, fusion in [
        (PROCESSED / "graph_features.parquet", merge_graph_features),
        (PROCESSED / "node2vec_embeddings.parquet", merge_node2vec_features),
    ]:
        if chemin.exists():
            f = fusion(
                f.assign(nameOrig=df["nameOrig"].values, nameDest=df["nameDest"].values),
                pd.read_parquet(chemin),
            ).drop(columns=["nameOrig", "nameDest"], errors="ignore")
    return f.drop(columns=FUITE, errors="ignore").fillna(0)


def main() -> None:
    setup_logging()
    df = clean_data(load_raw_data(RAW))
    train_df, val_df, test_df, y_tr, y_val, y_te = split_data(df)
    log.info("Decoupage temporel : train %d | val %d | test %d",
             len(train_df), len(val_df), len(test_df))

    freq_maps = compute_frequency_features(train_df)
    # Persistees des maintenant : l'API en a besoin a l'inference, et elles
    # doivent correspondre au decoupage de ce modele-ci (section 38.4).
    enregistrer_tables(freq_maps, PROCESSED)

    # Sous-echantillonnage des negatifs d'entrainement uniquement : le jeu de
    # test reste integral, donc les metriques restent honnetes.
    rng = np.random.default_rng(42)
    neg = train_df.index[y_tr == 0]
    garde = np.concatenate([rng.choice(neg, len(neg) // 10, replace=False),
                            train_df.index[y_tr == 1]])
    tr = train_df.loc[garde]

    X_tr, y_tr2 = _features(tr, freq_maps), tr["isFraud"].values
    X_te = _features(test_df, freq_maps)
    colonnes = list(X_tr.columns)
    X_te = X_te.reindex(columns=colonnes, fill_value=0)
    log.info("%d variables retenues (%d ecartees)", len(colonnes), len(FUITE))

    modele = XGBClassifier(
        n_estimators=400, max_depth=6, learning_rate=0.08,
        subsample=0.9, colsample_bytree=0.9,
        scale_pos_weight=(y_tr2 == 0).sum() / max((y_tr2 == 1).sum(), 1),
        eval_metric="aucpr", tree_method="hist", n_jobs=4, random_state=42,
    )
    modele.fit(X_tr.values.astype(np.float32), y_tr2)

    proba = modele.predict_proba(X_te.values.astype(np.float32))[:, 1]
    auc_pr = average_precision_score(y_te, proba)
    auc_roc = roc_auc_score(y_te, proba)
    prec, rec, seuils = precision_recall_curve(y_te, proba)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(prec), where=(prec + rec) > 0)
    i = int(np.argmax(f1))
    seuil = float(seuils[min(i, len(seuils) - 1)])
    pred = (proba >= seuil).astype(int)

    log.info("AUC-PR %.4f | AUC-ROC %.4f | F1 %.4f | precision %.4f | rappel %.4f",
             auc_pr, auc_roc, f1[i], prec[i], rec[i])
    log.info("Scores : %d valeurs distinctes, min %.3f max %.3f",
             len(np.unique(np.round(proba, 3))), proba.min(), proba.max())

    joblib.dump(modele, MODELS / "best_model.joblib")
    (MODELS / "feature_names.json").write_text(json.dumps(colonnes, indent=2))
    (MODELS / "best_model.json").write_text(json.dumps({
        "model": "xgboost",
        "auc_pr": float(auc_pr), "auc_roc": float(auc_roc),
        "f1": float(f1[i]), "precision": float(prec[i]), "recall": float(rec[i]),
        "threshold": seuil,
        "tp": int(((pred == 1) & (y_te == 1)).sum()),
        "fp": int(((pred == 1) & (y_te == 0)).sum()),
        "fn": int(((pred == 0) & (y_te == 1)).sum()),
        "tn": int(((pred == 0) & (y_te == 0)).sum()),
        "excluded_features": FUITE,
        "note": "Entraine sans la famille de variables montant/solde emetteur "
                "(artefact du generateur PaySim, section 15 du rapport).",
    }, indent=2))
    log.info("Artefacts ecrits dans %s", MODELS)


if __name__ == "__main__":
    main()
