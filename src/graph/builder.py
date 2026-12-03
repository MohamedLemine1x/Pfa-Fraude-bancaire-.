"""Build a directed transaction graph from PaySim data."""

from __future__ import annotations

import logging

import networkx as nx
import pandas as pd

log = logging.getLogger(__name__)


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

    log.info("Building graph from %d TRANSFER/CASH_OUT transactions", len(subset))
    if subset.empty:
        log.warning("No TRANSFER/CASH_OUT transactions found")
        return nx.DiGraph()

    agg = (
        subset.groupby(["nameOrig", "nameDest"], observed=True)
        .agg(total_amount=("amount", "sum"), tx_count=("amount", "count"), max_score=("_score", "max"))
        .reset_index()
    )

    G = nx.from_pandas_edgelist(
        agg,
        source="nameOrig",
        target="nameDest",
        edge_attr=["total_amount", "tx_count", "max_score"],
        create_using=nx.DiGraph,
    )
    log.info("Graph built: %d nodes, %d edges", G.number_of_nodes(), G.number_of_edges())
    return G
