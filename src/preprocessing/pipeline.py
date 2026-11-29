from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd

from .loader import load_raw_data, clean_data
from .features import (
    compute_frequency_features,
    apply_frequency_features,
    engineer_features,
    FEATURE_COLUMNS,
)
from .splitter import split_data

PROCESSED_DIR = Path(__file__).resolve().parents[2] / "data" / "processed"
META_COLUMNS = [
    "step", "type", "amount", "nameOrig", "nameDest",
    "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest",
    "isFraud", "isFlaggedFraud",
]


def run_preprocessing_pipeline(
    csv_path: Path | None = None,
    nrows: int | None = None,
    output_dir: Path = PROCESSED_DIR,
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)

    print("[1/6] Loading raw data...")
    df = load_raw_data(csv_path) if csv_path else load_raw_data(nrows=nrows)

    print(f"       {len(df):,} rows loaded")

    print("[2/6] Cleaning data...")
    df = clean_data(df)

    print("[3/6] Temporal split...")
    train_df, test_df, y_train, y_test = split_data(df)
    print(f"       Train: {len(train_df):,} | Test: {len(test_df):,}")
    print(f"       Fraud train: {y_train.sum():,} ({y_train.mean()*100:.3f}%)")
    print(f"       Fraud test:  {y_test.sum():,} ({y_test.mean()*100:.3f}%)")

    print("[4/6] Computing frequency features (train-only)...")
    freq_maps = compute_frequency_features(train_df)
    train_df = apply_frequency_features(train_df, freq_maps)
    test_df = apply_frequency_features(test_df, freq_maps)

    print("[5/6] Engineering features...")
    X_train = engineer_features(train_df)[FEATURE_COLUMNS]
    X_test = engineer_features(test_df)[FEATURE_COLUMNS]

    meta_train = train_df[META_COLUMNS].copy()
    meta_test = test_df[META_COLUMNS].copy()

    scale_pos_weight = float((y_train == 0).sum() / max((y_train == 1).sum(), 1))
    print(f"       scale_pos_weight = {scale_pos_weight:.1f}")

    print("[6/6] Saving to parquet...")
    paths = {}
    for name, data in [
        ("X_train", X_train),
        ("X_test", X_test),
        ("y_train", y_train.to_frame()),
        ("y_test", y_test.to_frame()),
        ("meta_train", meta_train),
        ("meta_test", meta_test),
    ]:
        p = output_dir / f"{name}.parquet"
        data.to_parquet(p, index=False)
        paths[name] = p

    mappings_path = output_dir / "feature_mappings.joblib"
    joblib.dump(
        {
            "freq_maps": freq_maps,
            "feature_columns": FEATURE_COLUMNS,
            "scale_pos_weight": scale_pos_weight,
        },
        mappings_path,
    )
    paths["feature_mappings"] = mappings_path

    print(f"\nDone. Files saved to {output_dir}")
    return paths
