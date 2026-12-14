"""Prototype GNN : classification d'aretes sur le graphe transactionnel.

Motivation (section 15.8 du rapport) : les variables de graphe agregees sont
inertes sur les comptes jamais vus, et les plongements node2vec sont figes. Un
reseau de neurones sur graphe apprend la representation d'un compte a partir de
son voisinage, ce qui correspond mieux a la nature relationnelle de la fraude.

Formulation retenue
-------------------
- Noeuds  : comptes.
- Aretes  : transactions (emetteur -> destinataire).
- Tache   : classer chaque arete (fraude ou non).
- Modele  : deux couches GraphSAGE produisent un plongement par compte ; le
            classifieur concatene [emetteur, destinataire, variables de la
            transaction] et passe dans un MLP.

Precautions contre la fuite
---------------------------
- Decoupage **temporel** identique au reste du projet.
- La propagation de messages n'utilise que les aretes de la periode
  d'entrainement : au moment de predire, on ne connait pas le futur.
- Les variables d'arete excluent la famille fuitee (section 15.6).
- Les comptes absents du graphe d'entrainement recoivent un plongement nul :
  c'est le demarrage a froid, assume et mesure separement.

    python3 -m src.gnn_prototype
"""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from torch_geometric.nn import SAGEConv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging
from src.preprocessing.loader import load_raw_data, clean_data
from src.preprocessing.features import (
    engineer_features, compute_frequency_features, apply_frequency_features,
)
from src.preprocessing.splitter import split_data
from src.retrain_without_leak import FUITE

log = logging.getLogger(__name__)
RAW = PROJECT_ROOT / "data" / "raw" / "paysim dataset.csv"

DIM = 64
EPOCHS = 30


class GNN(nn.Module):
    def __init__(self, n_noeuds: int, n_aretes: int) -> None:
        super().__init__()
        # Plongement appris par compte, affine par le voisinage.
        self.emb = nn.Embedding(n_noeuds, DIM)
        nn.init.normal_(self.emb.weight, std=0.1)
        self.conv1 = SAGEConv(DIM, DIM)
        self.conv2 = SAGEConv(DIM, DIM)
        self.tete = nn.Sequential(
            nn.Linear(DIM * 2 + n_aretes, 128), nn.ReLU(), nn.Dropout(0.2),
            nn.Linear(128, 64), nn.ReLU(),
            nn.Linear(64, 1),
        )

    def noeuds(self, edge_index: torch.Tensor) -> torch.Tensor:
        h = F.relu(self.conv1(self.emb.weight, edge_index))
        return self.conv2(h, edge_index)

    def forward(self, z: torch.Tensor, src: torch.Tensor, dst: torch.Tensor,
                attrs: torch.Tensor) -> torch.Tensor:
        return self.tete(torch.cat([z[src], z[dst], attrs], dim=1)).squeeze(-1)


def _variables(df: pd.DataFrame, freq_maps: dict) -> pd.DataFrame:
    f = engineer_features(apply_frequency_features(df.copy(), freq_maps))
    return f.drop(columns=FUITE, errors="ignore").fillna(0)


def main() -> None:
    setup_logging()
    torch.manual_seed(42)
    df = clean_data(load_raw_data(RAW))
    train_df, _, test_df, y_tr, _, y_te = split_data(df)

    # Sous-echantillonnage des negatifs d'entrainement (jeu de test integral).
    rng = np.random.default_rng(42)
    neg = train_df.index[y_tr == 0]
    tr = train_df.loc[np.concatenate([
        rng.choice(neg, len(neg) // 10, replace=False), train_df.index[y_tr == 1]])]

    freq = compute_frequency_features(train_df)
    X_tr = _variables(tr, freq)
    X_te = _variables(test_df, freq).reindex(columns=X_tr.columns, fill_value=0)

    # Index des comptes : uniquement ceux vus a l'entrainement.
    comptes = pd.Index(pd.unique(pd.concat([tr["nameOrig"], tr["nameDest"]])))
    idx = pd.Series(np.arange(len(comptes)), index=comptes)
    log.info("%d comptes dans le graphe d'entrainement", len(comptes))

    src_tr = idx.reindex(tr["nameOrig"]).to_numpy()
    dst_tr = idx.reindex(tr["nameDest"]).to_numpy()
    # Graphe non oriente pour la propagation : l'information circule aussi en retour.
    edge_index = torch.tensor(
        np.vstack([np.concatenate([src_tr, dst_tr]),
                   np.concatenate([dst_tr, src_tr])]), dtype=torch.long)

    # Comptes inconnus au test -> indice d'un noeud neutre ajoute en fin de table.
    neutre = len(comptes)
    src_te = idx.reindex(test_df["nameOrig"]).fillna(neutre).to_numpy().astype(int)
    dst_te = idx.reindex(test_df["nameDest"]).fillna(neutre).to_numpy().astype(int)
    inconnus = int(((src_te == neutre) | (dst_te == neutre)).sum())
    log.info("aretes de test touchant un compte inconnu : %d / %d (%.1f %%)",
             inconnus, len(test_df), inconnus / len(test_df) * 100)

    mu, sigma = X_tr.values.mean(0), X_tr.values.std(0) + 1e-6
    A_tr = torch.tensor((X_tr.values - mu) / sigma, dtype=torch.float32)
    A_te = torch.tensor((X_te.values - mu) / sigma, dtype=torch.float32)
    y1 = torch.tensor(tr["isFraud"].values, dtype=torch.float32)
    y2 = y_te.values

    modele = GNN(len(comptes) + 1, A_tr.shape[1])
    opt = torch.optim.Adam(modele.parameters(), lr=0.01, weight_decay=1e-5)
    poids = torch.tensor((y1 == 0).sum() / max((y1 == 1).sum(), 1))
    s_tr = torch.tensor(src_tr, dtype=torch.long)
    d_tr = torch.tensor(dst_tr, dtype=torch.long)

    t0 = time.time()
    for ep in range(1, EPOCHS + 1):
        modele.train()
        opt.zero_grad()
        z = modele.noeuds(edge_index)
        perte = F.binary_cross_entropy_with_logits(
            modele(z, s_tr, d_tr, A_tr), y1, pos_weight=poids)
        perte.backward()
        opt.step()
        if ep % 10 == 0:
            log.info("epoque %2d | perte %.4f", ep, perte.item())
    duree = time.time() - t0

    modele.eval()
    with torch.no_grad():
        z = modele.noeuds(edge_index)
        z = torch.cat([z, torch.zeros(1, DIM)])          # noeud neutre
        p = torch.sigmoid(modele(z, torch.tensor(src_te), torch.tensor(dst_te),
                                 A_te)).numpy()

    prec, rec, _ = precision_recall_curve(y2, p)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(prec), where=(prec + rec) > 0)
    i = int(np.argmax(f1))
    print(f"\nGNN (GraphSAGE 2 couches, {DIM} dimensions, {EPOCHS} epoques, {duree:.1f} s)")
    print(f"  AUC-PR    {average_precision_score(y2, p):.4f}")
    print(f"  AUC-ROC   {roc_auc_score(y2, p):.4f}")
    print(f"  F1        {f1[i]:.4f}  (precision {prec[i]:.4f}, rappel {rec[i]:.4f})")

    connus = (src_te != neutre) & (dst_te != neutre)
    if connus.sum() and y2[connus].sum():
        print(f"  AUC-PR sur comptes connus seulement : "
              f"{average_precision_score(y2[connus], p[connus]):.4f} "
              f"({connus.sum():,} aretes)")


if __name__ == "__main__":
    main()
