import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


def compute_frequency_features(df: pd.DataFrame) -> dict:
    log.info("Computing frequency features on %d rows", len(df))
    orig_stats = df.groupby("nameOrig", observed=True).agg(
        orig_tx_count=("amount", "count"),
        orig_avg_amount=("amount", "mean"),
    ).astype("float32")

    dest_stats = df.groupby("nameDest", observed=True).agg(
        dest_tx_count=("amount", "count"),
        dest_avg_amount=("amount", "mean"),
    ).astype("float32")

    return {"orig_stats": orig_stats, "dest_stats": dest_stats}


def apply_frequency_features(
    df: pd.DataFrame, freq_maps: dict
) -> pd.DataFrame:
    orig_stats = freq_maps["orig_stats"]
    dest_stats = freq_maps["dest_stats"]

    df = df.merge(orig_stats, left_on="nameOrig", right_index=True, how="left")
    df = df.merge(dest_stats, left_on="nameDest", right_index=True, how="left")

    df["orig_tx_count"] = df["orig_tx_count"].fillna(1).astype("float32")
    df["orig_avg_amount"] = df["orig_avg_amount"].fillna(df["amount"]).astype("float32")
    df["dest_tx_count"] = df["dest_tx_count"].fillna(1).astype("float32")
    df["dest_avg_amount"] = df["dest_avg_amount"].fillna(df["amount"]).astype("float32")

    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    log.debug("Engineering features for %d rows", len(df))
    out = pd.DataFrame(index=df.index)

    out["amount"] = df["amount"]

    # Balance deltas
    out["balance_delta_orig"] = (df["newbalanceOrig"] - df["oldbalanceOrg"]).astype("float32")
    out["balance_delta_dest"] = (df["newbalanceDest"] - df["oldbalanceDest"]).astype("float32")

    # Balance errors (expected vs actual)
    out["balance_error_orig"] = (
        df["oldbalanceOrg"] - df["amount"] - df["newbalanceOrig"]
    ).astype("float32")
    out["balance_error_dest"] = (
        df["oldbalanceDest"] + df["amount"] - df["newbalanceDest"]
    ).astype("float32")

    # Balance ratios (safe division)
    out["orig_balance_ratio"] = np.where(
        df["oldbalanceOrg"] > 0,
        df["amount"] / df["oldbalanceOrg"],
        0.0,
    ).astype("float32")
    out["dest_balance_ratio"] = np.where(
        df["oldbalanceDest"] > 0,
        df["amount"] / df["oldbalanceDest"],
        0.0,
    ).astype("float32")

    # Transaction type flags
    tx_type = df["type"].astype(str)
    out["is_transfer"] = (tx_type == "TRANSFER").astype("int8")
    out["is_cashout"] = (tx_type == "CASH_OUT").astype("int8")

    # Pattern flags
    out["orig_emptied"] = (
        (df["oldbalanceOrg"] > 0) & (df["newbalanceOrig"] == 0)
    ).astype("int8")
    out["dest_unchanged"] = (
        df["oldbalanceDest"] == df["newbalanceDest"]
    ).astype("int8")
    out["amount_equals_balance"] = (
        np.abs(df["amount"] - df["oldbalanceOrg"]) < 1.0
    ).astype("int8")

    # Temporal features
    out["hour_of_day"] = (df["step"] % 24).astype("int8")
    out["day"] = (df["step"] // 24).astype("int16")
    out["is_night"] = out["hour_of_day"].isin(range(0, 6)).astype("int8")

    # Frequency features (added via apply_frequency_features before this call)
    for col in ["orig_tx_count", "orig_avg_amount", "dest_tx_count", "dest_avg_amount"]:
        if col in df.columns:
            out[col] = df[col].astype("float32")

    # isFlaggedFraud kept as weak signal
    if "isFlaggedFraud" in df.columns:
        out["is_flagged_fraud"] = df["isFlaggedFraud"].astype("int8")

    return out


FEATURE_COLUMNS = [
    "amount",
    "balance_delta_orig",
    "balance_delta_dest",
    "balance_error_orig",
    "balance_error_dest",
    "orig_balance_ratio",
    "dest_balance_ratio",
    "is_transfer",
    "is_cashout",
    "orig_emptied",
    "dest_unchanged",
    "amount_equals_balance",
    "hour_of_day",
    "day",
    "is_night",
    "orig_tx_count",
    "orig_avg_amount",
    "dest_tx_count",
    "dest_avg_amount",
    "is_flagged_fraud",
]
