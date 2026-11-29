"""Build a directed transaction graph from PaySim data."""

from __future__ import annotations

import pandas as pd
import networkx as nx


def build_transaction_graph(
    df: pd.DataFrame,
    score_col: str | None = "fraud_score",
) -> nx.DiGraph:
    """Build an aggregated directed graph from TRANSFER and CASH_OUT transactions.

    Each edge (source, dest) carries:
      - total_amount: sum of transaction amounts
      - tx_count: number of transactions
      - max_score: highest fraud/ML score (0 if column missing)
    """
    mask = df["type"].isin(["TRANSFER", "CASH_OUT"])
    subset = df.loc[mask, ["nameOrig", "nameDest", "amount"]].copy()

    if score_col and score_col in df.columns:
        subset["_score"] = df.loc[mask, score_col].values
    else:
        subset["_score"] = 0.0

    if subset.empty:
        return nx.DiGraph()

    agg = (
        subset.groupby(["nameOrig", "nameDest"], observed=True)
        .agg(total_amount=("amount", "sum"), tx_count=("amount", "count"), max_score=("_score", "max"))
        .reset_index()
    )

    G = nx.DiGraph()
    for row in agg.itertuples(index=False):
        G.add_edge(
            row.nameOrig,
            row.nameDest,
            total_amount=float(row.total_amount),
            tx_count=int(row.tx_count),
            max_score=float(row.max_score),
        )

    return G
