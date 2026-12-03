"""High-level fraud detection service that wraps model inference."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)


class FraudDetectionService:

    def __init__(
        self,
        model_path: str | Path,
        feature_names_path: str | Path | None = None,
        graph_features_path: str | Path | None = None,
    ):
        log.info("Loading model from %s", model_path)
        self.model = joblib.load(model_path)
        self.model_path = Path(model_path)
        log.info("Model type: %s", type(self.model).__name__)

        self.feature_names: list[str] | None = None
        if feature_names_path and Path(feature_names_path).exists():
            with open(feature_names_path) as f:
                self.feature_names = json.load(f)
            log.info("Loaded %d feature names", len(self.feature_names))

        self.graph_features: pd.DataFrame | None = None
        if graph_features_path and Path(graph_features_path).exists():
            self.graph_features = pd.read_parquet(graph_features_path)
            log.info("Loaded graph features for %d accounts", len(self.graph_features))

    def score_transactions(self, df: pd.DataFrame) -> pd.DataFrame:
        from src.preprocessing.features import engineer_features

        featured = engineer_features(df)

        if self.graph_features is not None:
            featured = featured.merge(
                self.graph_features, on="nameOrig", how="left"
            ).fillna(0)

        if self.feature_names:
            cols = [c for c in self.feature_names if c in featured.columns]
        else:
            exclude = {
                "nameOrig", "nameDest", "type", "isFraud", "isFlaggedFraud",
                "id", "timestamp", "risk_level", "ml_score",
            }
            cols = [c for c in featured.columns if c not in exclude]

        X = featured[cols].values.astype(np.float32)
        proba = self.model.predict_proba(X)[:, 1]

        result = df.copy()
        result["ml_score"] = np.round(proba, 4)
        result["risk_level"] = pd.cut(
            result["ml_score"],
            bins=[-0.01, 0.50, 0.80, 1.01],
            labels=["FAIBLE", "MODERE", "ELEVE"],
        ).astype(str)
        return result

    def get_alerts(
        self, df: pd.DataFrame, threshold: float = 0.5
    ) -> pd.DataFrame:
        suspicious = df[df["ml_score"] >= threshold].copy()
        statuses = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
        weights = [0.45, 0.25, 0.20, 0.10]
        rng = np.random.default_rng(42)

        rows = []
        for i, (_, tx) in enumerate(suspicious.iterrows()):
            rows.append({
                "alert_id": f"ALT-{1000 + i}",
                "tx_id": tx.get("id", f"TX-{i}"),
                "risk_level": tx["risk_level"],
                "amount": tx["amount"],
                "nameOrig": tx["nameOrig"],
                "nameDest": tx["nameDest"],
                "ml_score": tx["ml_score"],
                "type": tx["type"],
                "step": tx["step"],
                "timestamp": tx["timestamp"],
                "status": rng.choice(statuses, p=[w / sum(weights) for w in weights]),
                "analyst": rng.choice(["A.Benali", "S.Ould", "F.Mansouri", None]),
                "comment": "",
            })
        return pd.DataFrame(rows)

    def get_model_info(self) -> dict:
        meta_path = self.model_path.with_suffix(".json")
        if meta_path.exists():
            with open(meta_path) as f:
                return json.load(f)
        return {
            "model_path": str(self.model_path),
            "type": type(self.model).__name__,
        }

    @classmethod
    def model_available(
        cls,
        models_dir: str | Path = "models",
    ) -> bool:
        p = Path(models_dir)
        return (p / "best_model.joblib").exists()
