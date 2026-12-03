"""Extract graph-level features for fraud detection."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Sequence

import networkx as nx
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


GRAPH_FEATURE_COLUMNS: list[str] = [
    "orig_in_degree",
    "orig_out_degree",
    "orig_pagerank",
    "orig_betweenness",
    "orig_in_cycle",
    "orig_community",
    "dest_in_degree",
    "dest_out_degree",
    "dest_pagerank",
    "dest_betweenness",
    "dest_in_cycle",
    "dest_community",
]

_BETWEENNESS_SAMPLE_THRESHOLD = 5000
_LARGE_GRAPH_THRESHOLD = 50000
_MAX_CYCLE_LENGTH = 6


def extract_graph_features(
    G: nx.DiGraph,
    accounts: Sequence[str] | None = None,
) -> pd.DataFrame:
    if G.number_of_nodes() == 0:
        cols = [
            "in_degree", "out_degree", "pagerank", "betweenness",
            "in_cycle", "community",
        ]
        return pd.DataFrame(columns=cols)

    nodes = list(accounts) if accounts is not None else list(G.nodes())
    n_nodes = G.number_of_nodes()
    large = n_nodes > _LARGE_GRAPH_THRESHOLD
    log.info("Extracting graph features: %d nodes, %d edges (large=%s)", n_nodes, G.number_of_edges(), large)

    in_deg = dict(G.in_degree(nodes))
    out_deg = dict(G.out_degree(nodes))

    log.info("Computing PageRank ...")
    pr = nx.pagerank(G, alpha=0.85, max_iter=50, tol=1e-04)

    log.info("Computing betweenness centrality ...")
    if large:
        bc = nx.betweenness_centrality(G, k=min(200, n_nodes))
    elif n_nodes > _BETWEENNESS_SAMPLE_THRESHOLD:
        bc = nx.betweenness_centrality(G, k=min(500, n_nodes))
    else:
        bc = nx.betweenness_centrality(G)

    log.info("Detecting cycles ...")
    if large:
        cycle_nodes = set()
    else:
        cycle_nodes = _find_cycle_members(G)
    log.info("Found %d nodes in cycles", len(cycle_nodes))

    log.info("Detecting communities ...")
    if large:
        communities = {}
    else:
        communities = _detect_communities(G)
    log.info("Assigned %d nodes to communities", len(communities))

    rows: list[dict] = []
    for n in nodes:
        rows.append({
            "account": n,
            "in_degree": in_deg.get(n, 0),
            "out_degree": out_deg.get(n, 0),
            "pagerank": pr.get(n, 0.0),
            "betweenness": bc.get(n, 0.0),
            "in_cycle": int(n in cycle_nodes),
            "community": communities.get(n, -1),
        })

    return pd.DataFrame(rows).set_index("account")


def _find_cycle_members(G: nx.DiGraph) -> set:
    """Find nodes that participate in short directed cycles (length 2–6)."""
    members: set = set()
    try:
        count = 0
        for cycle in nx.simple_cycles(G, length_bound=_MAX_CYCLE_LENGTH):
            members.update(cycle)
            count += 1
            if count >= 200:
                break
    except (nx.NetworkXError, TypeError):
        pass
    return members


def _detect_communities(G: nx.DiGraph) -> dict:
    """Detect communities using Louvain on the undirected projection."""
    if G.number_of_nodes() == 0:
        return {}

    undirected = G.to_undirected()
    try:
        partition = nx.community.louvain_communities(undirected, seed=42)
    except Exception:
        return {n: 0 for n in G.nodes()}

    mapping: dict = {}
    for idx, comm in enumerate(partition):
        for node in comm:
            mapping[node] = idx
    return mapping


def merge_graph_features(
    df: pd.DataFrame,
    graph_features: pd.DataFrame,
) -> pd.DataFrame:
    """Join graph features onto the transaction DataFrame via nameOrig and nameDest.

    Produces columns prefixed with orig_ and dest_.
    """
    if graph_features.empty:
        for col in GRAPH_FEATURE_COLUMNS:
            df[col] = 0
        return df

    feat_cols = [c for c in graph_features.columns if c != "account"]

    orig_feat = graph_features[feat_cols].rename(columns={c: f"orig_{c}" for c in feat_cols})
    dest_feat = graph_features[feat_cols].rename(columns={c: f"dest_{c}" for c in feat_cols})

    df = df.join(orig_feat, on="nameOrig", how="left")
    df = df.join(dest_feat, on="nameDest", how="left")

    for col in GRAPH_FEATURE_COLUMNS:
        if col in df.columns:
            df[col] = df[col].fillna(0)
        else:
            df[col] = 0

    return df


def save_graph_features(
    graph_features: pd.DataFrame,
    path: str | Path = "data/processed/graph_features.parquet",
) -> Path:
    """Persist graph features to parquet."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    graph_features.to_parquet(p, index=True)
    return p
