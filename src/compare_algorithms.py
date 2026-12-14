"""Compare plusieurs algorithmes sur le jeu de variables assaini.

Objectif : verifier empiriquement si un algorithme fait mieux que XGBoost sur ce
probleme, plutot que de s'en remettre a une reputation. Meme decoupage temporel,
mêmes variables (famille fuitee exclue), meme jeu de test integral.

    python3 -m src.compare_algorithms
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging
from src.retrain_without_leak import _features, FUITE
from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import compute_frequency_features
from src.preprocessing.splitter import split_data

log = logging.getLogger(__name__)
RAW = PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"


def _evalue(nom: str, proba: np.ndarray, y: np.ndarray, duree: float) -> dict:
    prec, rec, seuils = precision_recall_curve(y, proba)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(prec), where=(prec + rec) > 0)
    i = int(np.argmax(f1))
    return {
        "algorithme": nom,
        "auc_pr": average_precision_score(y, proba),
        "auc_roc": roc_auc_score(y, proba),
        "f1": f1[i], "precision": prec[i], "rappel": rec[i],
        "duree_s": duree,
    }


def main() -> None:
    setup_logging()
    df = clean_data(load_raw_data(RAW))
    train_df, _, test_df, y_tr, _, y_te = split_data(df)
    freq = compute_frequency_features(train_df)

    rng = np.random.default_rng(42)
    neg = train_df.index[y_tr == 0]
    garde = np.concatenate([rng.choice(neg, len(neg) // 10, replace=False),
                            train_df.index[y_tr == 1]])
    tr = train_df.loc[garde]

    X_tr = _features(tr, freq)
    X_te = _features(test_df, freq).reindex(columns=X_tr.columns, fill_value=0)
    y1, y2 = tr["isFraud"].values, y_te.values
    ratio = (y1 == 0).sum() / max((y1 == 1).sum(), 1)
    log.info("train %d (%d fraudes) | test %d (%d fraudes) | %d variables",
             len(X_tr), y1.sum(), len(X_te), y2.sum(), X_tr.shape[1])

    A = X_tr.values.astype(np.float32)
    B = X_te.values.astype(np.float32)
    resultats = []

    from xgboost import XGBClassifier
    import lightgbm as lgb

    modeles = [
        ("XGBoost", XGBClassifier(
            n_estimators=400, max_depth=6, learning_rate=0.08, subsample=0.9,
            colsample_bytree=0.9, scale_pos_weight=ratio, eval_metric="aucpr",
            tree_method="hist", n_jobs=4, random_state=42)),
        ("LightGBM", lgb.LGBMClassifier(
            n_estimators=400, num_leaves=63, learning_rate=0.08, subsample=0.9,
            colsample_bytree=0.9, scale_pos_weight=ratio, n_jobs=4,
            random_state=42, verbose=-1)),
        ("HistGradientBoosting", HistGradientBoostingClassifier(
            max_iter=400, learning_rate=0.08, random_state=42)),
        ("Random Forest", RandomForestClassifier(
            n_estimators=200, max_depth=18, class_weight="balanced_subsample",
            n_jobs=4, random_state=42)),
    ]

    for nom, m in modeles:
        t0 = time.time()
        m.fit(A, y1)
        p = m.predict_proba(B)[:, 1]
        resultats.append(_evalue(nom, p, y2, time.time() - t0))
        log.info("%s termine", nom)

    # Reference lineaire : mesure ce que les variables apportent sans non-linearite.
    t0 = time.time()
    ech = StandardScaler().fit(A)
    lr = LogisticRegression(max_iter=1000, class_weight="balanced", n_jobs=4)
    lr.fit(ech.transform(A), y1)
    resultats.append(_evalue("Regression logistique", lr.predict_proba(ech.transform(B))[:, 1],
                             y2, time.time() - t0))

    res = pd.DataFrame(resultats).sort_values("auc_pr", ascending=False)
    print(f"\nComparaison — variables fuitees exclues ({', '.join(FUITE)})\n")
    print(res.to_string(index=False, formatters={
        c: "{:.4f}".format for c in ["auc_pr", "auc_roc", "f1", "precision", "rappel"]
    } | {"duree_s": "{:.1f}".format}))


if __name__ == "__main__":
    main()
