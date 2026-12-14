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
from src.models.stacking import train_stacking
from src.models.evaluator import evaluate_model, compare_models
from src.models.cross_validation import temporal_cv
from src.models.explainability import compute_shap_values, save_shap_summary
from src.models.serializer import save_model
from src.graph.node2vec_features import compute_node2vec_embeddings, merge_node2vec_features, save_node2vec


def main():
    setup_logging()
    parser = argparse.ArgumentParser(description="FraudScore ML training pipeline")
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
    print("[2/7] Splitting train / val / test (temporal) ...")
    train_df, val_df, test_df, y_train, y_val, y_test = split_data(df)
    fraud_ratio = y_train.sum() / len(y_train) * 100
    scale_pos = int((len(y_train) - y_train.sum()) / max(y_train.sum(), 1))
    print(f"       Train {len(train_df):,} | Val {len(val_df):,} | Test {len(test_df):,} | Fraud {fraud_ratio:.2f}% | scale_pos_weight ~{scale_pos}")

    # --- Step 3: Frequency features (computed on train only to avoid leakage) ---
    print("[3/7] Engineering features ...")
    freq_maps = compute_frequency_features(train_df)
    train_df = apply_frequency_features(train_df, freq_maps)
    val_df = apply_frequency_features(val_df, freq_maps)
    test_df = apply_frequency_features(test_df, freq_maps)

    X_train = engineer_features(train_df)
    X_val = engineer_features(val_df)
    X_test = engineer_features(test_df)
    print(f"       {X_train.shape[1]} feature columns ({time.time()-t0:.1f}s)")

    # --- Step 4: Graph features ---
    print("[4/7] Computing graph features ...")
    gf = None
    try:
        G = build_transaction_graph(train_df)
        gf = extract_graph_features(G)
        if not gf.empty:
            for label, Xdf, raw_df in [("train", X_train, train_df), ("val", X_val, val_df), ("test", X_test, test_df)]:
                merged = merge_graph_features(Xdf.assign(nameOrig=raw_df["nameOrig"], nameDest=raw_df["nameDest"]), gf)
                merged = merged.drop(columns=["nameOrig", "nameDest"], errors="ignore")
                if label == "train":
                    X_train = merged
                elif label == "val":
                    X_val = merged
                else:
                    X_test = merged
            gf.to_parquet(output_dir / "graph_features.parquet")
            print(f"       {len(gf)} accounts with graph features ({time.time()-t0:.1f}s)")
        else:
            print("       Empty graph, skipping graph features")
    except Exception as e:
        print(f"       Skipped graph features: {e}")

    # --- Step 4b: Node2Vec embeddings ---
    print("[4b/10] Computing Node2Vec embeddings ...")
    n2v_emb = None
    try:
        if G is not None and G.number_of_nodes() > 0:
            n2v_emb = compute_node2vec_embeddings(G)
            if not n2v_emb.empty:
                save_node2vec(n2v_emb, output_dir / "node2vec_embeddings.parquet")
                for label, Xdf, raw_df in [("train", X_train, train_df), ("val", X_val, val_df), ("test", X_test, test_df)]:
                    merged = merge_node2vec_features(Xdf.assign(nameOrig=raw_df["nameOrig"], nameDest=raw_df["nameDest"]), n2v_emb)
                    merged = merged.drop(columns=["nameOrig", "nameDest"], errors="ignore")
                    if label == "train":
                        X_train = merged
                    elif label == "val":
                        X_val = merged
                    else:
                        X_test = merged
                print(f"       {n2v_emb.shape[1]} Node2Vec dimensions per account ({time.time()-t0:.1f}s)")
    except Exception as e:
        print(f"       Skipped Node2Vec: {e}")

    # --- Step 5: Prepare matrices ---
    feature_cols = [c for c in X_train.columns if c not in {"nameOrig", "nameDest"}]
    X_tr = X_train[feature_cols].astype(np.float32)
    X_va = X_val[feature_cols].astype(np.float32)
    X_te = X_test[feature_cols].astype(np.float32)
    y_tr = y_train.values
    y_va = y_val.values
    y_te = y_test.values

    with open(models_dir / "feature_names.json", "w") as f:
        json.dump(feature_cols, f)

    # --- Step 6: Train models (early stopping on validation set) ---
    print("[6/10] Training models ...")
    models = {
        "xgboost": train_xgboost(X_tr, y_tr, X_va, y_va),
        "lightgbm": train_lightgbm(X_tr, y_tr, X_va, y_va),
        "random_forest": train_random_forest(X_tr, y_tr),
    }
    print(f"       3 base models trained ({time.time()-t0:.1f}s)")

    print("[6b/10] Training Stacking ensemble ...")
    try:
        models["stacking"] = train_stacking(X_tr, y_tr)
        print(f"       Stacking ensemble trained ({time.time()-t0:.1f}s)")
    except Exception as e:
        print(f"       Skipped stacking: {e}")

    # --- Step 7: Evaluate on validation AND test ---
    print("[7/10] Evaluating models ...")
    print("       --- Validation set ---")
    val_results = []
    for name, model in models.items():
        val_results.append(evaluate_model(model, X_va, y_va, name))
    val_comparison = compare_models(val_results)
    for _, row in val_comparison.iterrows():
        print(f"         {row['model']}: AUC-PR={row['auc_pr']:.4f} AUC-ROC={row['auc_roc']:.4f} F1={row['f1']:.4f}")

    print("       --- Test set (final, unseen) ---")
    test_results = []
    for name, model in models.items():
        test_results.append(evaluate_model(model, X_te, y_te, name))
    test_comparison = compare_models(test_results)
    for _, row in test_comparison.iterrows():
        print(f"         {row['model']}: AUC-PR={row['auc_pr']:.4f} AUC-ROC={row['auc_roc']:.4f} F1={row['f1']:.4f}")

    # Select best model based on validation AUC-PR (not test, to avoid leaking test info)
    best_name = val_comparison.iloc[0]["model"]
    best_test = test_comparison[test_comparison["model"] == best_name].iloc[0].to_dict()
    best_model = models[best_name]
    print(f"       Best (by val): {best_name} → test AUC-PR={best_test['auc_pr']:.4f}")

    # --- Step 8: Cross-validation temporelle ---
    print("[8/10] Temporal cross-validation (best model) ...")
    try:
        from xgboost import XGBClassifier as _XGB
        from lightgbm import LGBMClassifier as _LGBM
        from sklearn.ensemble import RandomForestClassifier as _RF

        all_X = np.concatenate([X_tr, X_va, X_te])
        all_y = np.concatenate([y_tr, y_va, y_te])
        all_steps = np.concatenate([
            train_df["step"].values, val_df["step"].values, test_df["step"].values
        ])

        def _best_factory():
            if best_name == "xgboost":
                neg, pos = int((all_y == 0).sum()), int((all_y == 1).sum())
                return _XGB(scale_pos_weight=neg/max(pos,1), eval_metric="aucpr",
                            max_depth=6, learning_rate=0.1, n_estimators=300,
                            tree_method="hist", random_state=42, n_jobs=-1)
            elif best_name == "lightgbm":
                return _LGBM(is_unbalance=True, n_estimators=300, max_depth=6,
                             learning_rate=0.1, verbose=-1, random_state=42, n_jobs=-1)
            else:
                return _RF(n_estimators=200, max_depth=12, class_weight="balanced",
                           random_state=42, n_jobs=-1)

        cv_results = temporal_cv(all_X, all_y, all_steps, _best_factory, n_splits=5)
        with open(models_dir / "cv_results.json", "w") as f:
            json.dump(cv_results, f, indent=2)
        print(f"       CV AUC-PR={cv_results['auc_pr_mean']:.4f}±{cv_results['auc_pr_std']:.4f} ({time.time()-t0:.1f}s)")
    except Exception as e:
        print(f"       Skipped CV: {e}")

    # --- Step 9: SHAP explainability ---
    print("[9/10] Computing SHAP explanations ...")
    try:
        shap_result = compute_shap_values(best_model, X_te, feature_cols, max_samples=1000)
        save_shap_summary(shap_result, models_dir)
        print(f"       SHAP computed on {shap_result['shap_values'].shape[0]} samples ({time.time()-t0:.1f}s)")
    except Exception as e:
        print(f"       Skipped SHAP: {e}")

    # --- Step 10: Save ---
    print("[10/10] Saving best model and dashboard sample ...")
    save_model(best_model, models_dir / "best_model.joblib", metadata=best_test)
    val_comparison["split"] = "val"
    test_comparison["split"] = "test"
    pd.concat([val_comparison, test_comparison]).to_csv(models_dir / "model_comparison.csv", index=False)

    _generate_dashboard_sample(df, best_model, feature_cols, freq_maps, gf, n2v_emb, output_dir)

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed:.0f}s. Best model: {best_name} saved to {models_dir / 'best_model.joblib'}")


def _generate_dashboard_sample(
    df: pd.DataFrame,
    model,
    feature_cols: list[str],
    freq_maps: dict,
    graph_features: pd.DataFrame | None,
    n2v_embeddings: pd.DataFrame | None,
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

    if n2v_embeddings is not None and not n2v_embeddings.empty:
        featured = merge_node2vec_features(
            featured.assign(nameOrig=sample["nameOrig"], nameDest=sample["nameDest"]),
            n2v_embeddings,
        )
        featured = featured.drop(columns=["nameOrig", "nameDest"], errors="ignore")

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
