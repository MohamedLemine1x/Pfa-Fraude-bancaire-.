from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

RAW_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
DEFAULT_CSV = RAW_DATA_DIR / "paysim dataset.csv"

DTYPES = {
    "type": "category",
    "nameOrig": "category",
    "nameDest": "category",
    "amount": "float32",
    "oldbalanceOrg": "float32",
    "newbalanceOrig": "float32",
    "oldbalanceDest": "float32",
    "newbalanceDest": "float32",
    "isFraud": "int8",
    "isFlaggedFraud": "int8",
}


def load_raw_data(
    path: Path = DEFAULT_CSV,
    nrows: int | None = None,
    sample_n: int | None = None,
) -> pd.DataFrame:
    log.info("Loading %s (nrows=%s) ...", path.name, nrows or "all")
    df = pd.read_csv(path, dtype=DTYPES, nrows=nrows)
    df.columns = df.columns.str.strip()
    if sample_n and sample_n < len(df):
        log.info("Sampling %d rows from %d", sample_n, len(df))
        df = df.sample(n=sample_n, random_state=42).reset_index(drop=True)
    log.info("Loaded %d rows, %.1f MB", len(df), df.memory_usage(deep=True).sum() / 1e6)
    return df


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    before = len(df)
    df = df.dropna().reset_index(drop=True)
    dropped = before - len(df)
    if dropped:
        log.info("Dropped %d rows with NaN (%d remaining)", dropped, len(df))
    df["amount"] = df["amount"].clip(lower=0).astype("float32")
    df["oldbalanceOrg"] = df["oldbalanceOrg"].clip(lower=0).astype("float32")
    df["newbalanceOrig"] = df["newbalanceOrig"].clip(lower=0).astype("float32")
    df["oldbalanceDest"] = df["oldbalanceDest"].clip(lower=0).astype("float32")
    df["newbalanceDest"] = df["newbalanceDest"].clip(lower=0).astype("float32")
    return df
