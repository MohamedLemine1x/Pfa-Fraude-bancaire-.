"""Audit de fuite : pouvoir discriminant de chaque variable prise isolement.

Une variable qui, seule, separe presque parfaitement les classes est suspecte :
soit elle derive de la cible, soit elle encode une regle du generateur. C'est
ainsi qu'avait ete identifie `amount_equals_balance` (section 15 du rapport).

    python3 -m src.audit_leakage
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging
from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import (
    engineer_features, compute_frequency_features, apply_frequency_features,
)
from src.preprocessing.splitter import split_data
from src.graph.features import merge_graph_features
from src.graph.node2vec_features import merge_node2vec_features

log = logging.getLogger(__name__)
RAW = PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"
PROCESSED = PROJECT_ROOT / "data" / "processed"

# Au-dela de ce seuil, une variable seule separe trop bien pour etre honnete.
SEUIL_SUSPECT = 0.95


def main() -> None:
    setup_logging()
    df = clean_data(load_raw_data(RAW))
    train_df, _, test_df, y_tr, _, y_te = split_data(df)

    freq_maps = compute_frequency_features(train_df)
    X = engineer_features(apply_frequency_features(test_df.copy(), freq_maps))
    for chemin, fusion in [
        (PROCESSED / "graph_features.parquet", merge_graph_features),
        (PROCESSED / "node2vec_embeddings.parquet", merge_node2vec_features),
    ]:
        if chemin.exists():
            X = fusion(
                X.assign(nameOrig=test_df["nameOrig"].values,
                         nameDest=test_df["nameDest"].values),
                pd.read_parquet(chemin),
            ).drop(columns=["nameOrig", "nameDest"], errors="ignore")
    X = X.fillna(0)
    y = y_te.values

    lignes = []
    for col in X.columns:
        v = X[col].values.astype("float64")
        if np.all(v == v[0]):
            continue
        # Le signe n'importe pas : on retient le sens le plus discriminant.
        auc = roc_auc_score(y, v)
        auc = max(auc, 1 - auc)
        ap = max(average_precision_score(y, v), average_precision_score(y, -v))
        lignes.append({"variable": col, "auc_roc": auc, "auc_pr": ap})

    res = pd.DataFrame(lignes).sort_values("auc_roc", ascending=False)
    print(f"\nPouvoir discriminant individuel — {len(res)} variables, "
          f"jeu de test ({len(y):,} lignes, {y.sum()} fraudes)\n")
    print(res.head(15).to_string(index=False,
          formatters={"auc_roc": "{:.4f}".format, "auc_pr": "{:.4f}".format}))

    suspectes = res[res["auc_roc"] >= SEUIL_SUSPECT]
    print(f"\nVariables au-dessus de {SEUIL_SUSPECT} d'AUC-ROC en solo : {len(suspectes)}")
    if len(suspectes):
        print(suspectes.to_string(index=False,
              formatters={"auc_roc": "{:.4f}".format, "auc_pr": "{:.4f}".format}))
    else:
        print("Aucune : plus aucune variable ne separe seule les classes.")


if __name__ == "__main__":
    main()
