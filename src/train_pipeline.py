"""Master training pipeline: preprocess -> graph features -> train -> evaluate -> save."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging

log = logging.getLogger(__name__)

from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import (
    engineer_features,
    compute_frequency_features,
    apply_frequency_features,
    FEATURE_COLUMNS,
)
from src.preprocessing.splitter import split_data
from src.graph.builder import build_transaction_graph
from src.graph.features import extract_graph_features, merge_graph_features, GRAPH_FEATURE_COLUMNS
from src.models.trainer import train_xgboost, train_lightgbm, train_random_forest
from src.models.evaluator import evaluate_model, compare_models
from src.models.serializer import save_model


def main():
    setup_logging()
    parser = argparse.ArgumentParser(description="FraudGuard ML training pipeline")
    parser.add_argument("--raw-path", default=str(PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"))
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "data" / "processed"))
    parser.add_argument("--models-dir", default=str(PROJECT_ROOT / "models"))
    parser.add_argument("--sample-size", type=int, default=0, help="Dev sample size (0 = full dataset)")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    output_dir = Path(args.output_dir)
    models_dir = Path(args.models_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()

    # --- Step 1: Load & clean ---
    print(f"[1/7] Loading data from {raw_path} ...")
    sample_n = args.sample_size if args.sample_size > 0 else None
    df = load_raw_data(raw_path, sample_n=sample_n)
    df = clean_data(df)
    print(f"       {len(df):,} rows loaded ({time.time()-t0:.1f}s)")

    # --- Step 2: Temporal split (BEFORE feature engineering to avoid leakage) ---
    print("[2/7] Splitting train / test (temporal) ...")
    train_df, test_df, y_train, y_test = split_data(df)
    fraud_ratio = y_train.sum() / len(y_train) * 100
    scale_pos = int((len(y_train) - y_train.sum()) / max(y_train.sum(), 1))
    print(f"       Train {len(train_df):,} | Test {len(test_df):,} | Fraud {fraud_ratio:.2f}% | scale_pos_weight ~{scale_pos}")

    # --- Step 3: Frequency features (computed on train only to avoid leakage) ---
    print("[3/7] Engineering features ...")
    freq_maps = compute_frequency_features(train_df)
    train_df = apply_frequency_features(train_df, freq_maps)
    test_df = apply_frequency_features(test_df, freq_maps)

    X_train = engineer_features(train_df)
    X_test = engineer_features(test_df)
    print(f"       {X_train.shape[1]} feature columns ({time.time()-t0:.1f}s)")

    # --- Step 4: Graph features ---
    print("[4/7] Computing graph features ...")
    gf = None
    try:
        G = build_transaction_graph(train_df)
        gf = extract_graph_features(G)
        if not gf.empty:
            X_train = merge_graph_features(X_train.assign(nameOrig=train_df["nameOrig"], nameDest=train_df["nameDest"]), gf)
            X_test = merge_graph_features(X_test.assign(nameOrig=test_df["nameOrig"], nameDest=test_df["nameDest"]), gf)
            X_train = X_train.drop(columns=["nameOrig", "nameDest"], errors="ignore")
            X_test = X_test.drop(columns=["nameOrig", "nameDest"], errors="ignore")
            gf.to_parquet(output_dir / "graph_features.parquet")
            print(f"       {len(gf)} accounts with graph features ({time.time()-t0:.1f}s)")
        else:
            print("       Empty graph, skipping graph features")
    except Exception as e:
        print(f"       Skipped graph features: {e}")

    # --- Step 5: Prepare matrices ---
    feature_cols = [c for c in X_train.columns if c not in {"nameOrig", "nameDest"}]
    X_tr = X_train[feature_cols].astype(np.float32)
    X_te = X_test[feature_cols].astype(np.float32)
    y_tr = y_train.values
    y_te = y_test.values

    with open(models_dir / "feature_names.json", "w") as f:
        json.dump(feature_cols, f)

    # --- Step 6: Train models ---
    print("[5/7] Training models ...")
    models = {
        "xgboost": train_xgboost(X_tr, y_tr),
        "lightgbm": train_lightgbm(X_tr, y_tr),
        "random_forest": train_random_forest(X_tr, y_tr),
    }
    print(f"       {len(models)} models trained ({time.time()-t0:.1f}s)")

    # --- Step 7: Evaluate ---
    print("[6/7] Evaluating models ...")
    results = []
    for name, model in models.items():
        result = evaluate_model(model, X_te, y_te, name)
        results.append(result)

    comparison = compare_models(results)
    best_name = comparison.iloc[0]["model"]
    best_result = comparison.iloc[0].to_dict()
    best_model = models[best_name]

    print(f"       Best: {best_name} (AUC-PR={best_result['auc_pr']:.4f})")
    for _, row in comparison.iterrows():
        print(f"         {row['model']}: AUC-PR={row['auc_pr']:.4f} AUC-ROC={row['auc_roc']:.4f} F1={row['f1']:.4f}")

    # --- Save ---
    print("[7/7] Saving best model and dashboard sample ...")
    save_model(best_model, models_dir / "best_model.joblib", metadata=best_result)
    comparison.to_csv(models_dir / "model_comparison.csv", index=False)

    _generate_dashboard_sample(df, best_model, feature_cols, freq_maps, gf, output_dir)

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed:.0f}s. Best model: {best_name} saved to {models_dir / 'best_model.joblib'}")


def _generate_dashboard_sample(
    df: pd.DataFrame,
    model,
    feature_cols: list[str],
    freq_maps: dict,
    graph_features: pd.DataFrame | None,
    output_dir: Path,
    n_total: int = 5000,
    target_fraud_ratio: float = 0.05,
):
    frauds = df[df["isFraud"] == 1]
    legit = df[df["isFraud"] == 0]

    n_fraud = min(int(n_total * target_fraud_ratio), len(frauds))
    n_legit = n_total - n_fraud

    sample = pd.concat([
        frauds.sample(n=n_fraud, random_state=42),
        legit.sample(n=n_legit, random_state=42),
    ]).reset_index(drop=True)

    sample_with_freq = apply_frequency_features(sample.copy(), freq_maps)
    featured = engineer_features(sample_with_freq)

    if graph_features is not None and not graph_features.empty:
        featured = merge_graph_features(
            featured.assign(nameOrig=sample["nameOrig"], nameDest=sample["nameDest"]),
            graph_features,
        )
        featured = featured.drop(columns=["nameOrig", "nameDest"], errors="ignore")

    cols = [c for c in feature_cols if c in featured.columns]
    for c in feature_cols:
        if c not in featured.columns:
            featured[c] = 0
    X = featured[feature_cols].values.astype(np.float32)
    proba = model.predict_proba(X)[:, 1]

    sample["ml_score"] = np.round(proba, 4)
    sample["risk_level"] = pd.cut(
        sample["ml_score"],
        bins=[-0.01, 0.50, 0.80, 1.01],
        labels=["FAIBLE", "MODERE", "ELEVE"],
    ).astype(str)
    sample["id"] = [f"TX-{i}" for i in range(len(sample))]

    base = datetime(2024, 1, 1)
    sample["timestamp"] = sample["step"].apply(lambda s: base + timedelta(hours=int(s)))

    keep = [
        "id", "step", "timestamp", "type", "amount",
        "nameOrig", "nameDest", "oldbalanceOrg", "newbalanceOrig",
        "oldbalanceDest", "newbalanceDest", "isFraud", "ml_score", "risk_level",
    ]
    out = sample[keep].copy()
    for col in out.select_dtypes("category").columns:
        out[col] = out[col].cat.remove_unused_categories()
    out.to_parquet(output_dir / "dashboard_sample.parquet", index=False)
    print(f"       Dashboard sample: {len(sample)} rows ({n_fraud} fraud, {n_legit} legit)")


if __name__ == "__main__":
    main()
