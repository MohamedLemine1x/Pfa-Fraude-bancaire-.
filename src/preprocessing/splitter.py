from __future__ import annotations

import pandas as pd

TRAIN_STEP_MAX = 550
TEST_STEP_MIN = 551


def split_data(
    df: pd.DataFrame, target_col: str = "isFraud"
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, pd.DataFrame, pd.DataFrame]:
    train_mask = df["step"] <= TRAIN_STEP_MAX
    test_mask = df["step"] >= TEST_STEP_MIN

    train_df = df[train_mask].reset_index(drop=True)
    test_df = df[test_mask].reset_index(drop=True)

    y_train = train_df[target_col]
    y_test = test_df[target_col]

    return train_df, test_df, y_train, y_test
