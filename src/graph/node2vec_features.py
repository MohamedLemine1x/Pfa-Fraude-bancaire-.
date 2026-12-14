"""Node2Vec graph embeddings for fraud detection.

Learns low-dimensional vector representations of accounts
from the transaction graph topology. These embeddings capture
structural patterns (hubs, bridges, clusters) that hand-crafted
graph features may miss.
"""

from __future__ import annotations

import logging
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

N2V_DIM = 16
N2V_WALK_LENGTH = 30
N2V_NUM_WALKS = 80
N2V_P = 1.0
N2V_Q = 0.5
N2V_WORKERS = 4
N2V_WINDOW = 5
N2V_EPOCHS = 3


def compute_node2vec_embeddings(
    G: nx.DiGraph,
    dimensions: int = N2V_DIM,
    walk_length: int = N2V_WALK_LENGTH,
    num_walks: int = N2V_NUM_WALKS,
    p: float = N2V_P,
    q: float = N2V_Q,
) -> pd.DataFrame:
    """Compute Node2Vec embeddings for all nodes in the graph.

    Parameters
    ----------
    G : directed transaction graph
    dimensions : embedding vector size (default 16)
    p : return parameter (1.0 = balanced)
    q : in-out parameter (<1 = BFS-like, captures local structure)

    Returns
    -------
    DataFrame indexed by account with columns n2v_0 ... n2v_{dim-1}
    """
    from node2vec import Node2Vec

    if G.number_of_nodes() == 0:
        return pd.DataFrame()

    log.info("Computing Node2Vec embeddings: %d nodes, dim=%d, walks=%d×%d",
             G.number_of_nodes(), dimensions, num_walks, walk_length)

    n2v = Node2Vec(
        G,
        dimensions=dimensions,
        walk_length=walk_length,
        num_walks=num_walks,
        p=p,
        q=q,
        workers=N2V_WORKERS,
        quiet=True,
    )

    model = n2v.fit(
        window=N2V_WINDOW,
        min_count=1,
        epochs=N2V_EPOCHS,
        batch_words=128,
    )

    nodes = list(G.nodes())
    embeddings = np.array([model.wv[str(n)] for n in nodes])
    col_names = [f"n2v_{i}" for i in range(dimensions)]

    df = pd.DataFrame(embeddings, index=nodes, columns=col_names)
    df.index.name = "account"

    log.info("Node2Vec embeddings computed: shape=%s", df.shape)
    return df


def merge_node2vec_features(
    df: pd.DataFrame,
    embeddings: pd.DataFrame,
) -> pd.DataFrame:
    """Join Node2Vec embeddings onto transaction DataFrame via nameOrig/nameDest."""
    if embeddings.empty:
        return df

    n_dim = len([c for c in embeddings.columns if c.startswith("n2v_")])
    orig_cols = {c: f"orig_{c}" for c in embeddings.columns}
    dest_cols = {c: f"dest_{c}" for c in embeddings.columns}

    df = df.join(embeddings.rename(columns=orig_cols), on="nameOrig", how="left")
    df = df.join(embeddings.rename(columns=dest_cols), on="nameDest", how="left")

    for prefix in ["orig_n2v_", "dest_n2v_"]:
        for i in range(n_dim):
            col = f"{prefix}{i}"
            if col in df.columns:
                df[col] = df[col].fillna(0)

    log.info("Merged %d Node2Vec features (orig + dest)", n_dim * 2)
    return df


def save_node2vec(embeddings: pd.DataFrame, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    embeddings.to_parquet(p, index=True)
    log.info("Node2Vec embeddings saved to %s", p)
    return p
