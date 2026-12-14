from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger(__name__)

TRAIN_STEP_MAX = 490
VAL_STEP_MIN = 491
VAL_STEP_MAX = 550
TEST_STEP_MIN = 551


def split_data(
    df: pd.DataFrame, target_col: str = "isFraud"
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, pd.Series]:
    """Temporal split into train / validation / test.

    PaySim steps represent hours (744 total).
    Train: steps 1–490 (~66%), Val: 491–550 (~8%), Test: 551–744 (~26%).
    """
    train_df = df[df["step"] <= TRAIN_STEP_MAX].reset_index(drop=True)
    val_df = df[df["step"].between(VAL_STEP_MIN, VAL_STEP_MAX)].reset_index(drop=True)
    test_df = df[df["step"] >= TEST_STEP_MIN].reset_index(drop=True)

    y_train = train_df[target_col]
    y_val = val_df[target_col]
    y_test = test_df[target_col]

    log.info("Split: train=%d (fraud %.2f%%) | val=%d (fraud %.2f%%) | test=%d (fraud %.2f%%)",
             len(train_df), y_train.mean() * 100,
             len(val_df), y_val.mean() * 100,
             len(test_df), y_test.mean() * 100)
    return train_df, val_df, test_df, y_train, y_val, y_test
