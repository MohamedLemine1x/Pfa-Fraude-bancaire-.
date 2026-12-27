"""High-level fraud detection service that wraps model inference."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

# Origine des `step` PaySim, identique a celle de `src/train_pipeline.py`.
ORIGINE_PAYSIM = datetime(2024, 1, 1)


def empreinte_modele(chemin: Path) -> str:
    """Empreinte courte et stable du fichier de modele.

    Il n'existe aucun numero de version dans les artefacts : `best_model.json`
    porte des metriques, pas une identite. Le contenu du fichier en tient lieu
    — il change a chaque reentrainement, et seulement a ce moment-la.
    """
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()[:12]


class FraudDetectionService:

    # Valeur de repli pour les instances construites sans charger de modele
    # (les doubles de test). Un dossier sans version vaut mieux qu'une erreur,
    # mais la chaine vide se voit, contrairement a une valeur inventee.
    model_version: str = ""

    def __init__(
        self,
        model_path: str | Path,
        feature_names_path: str | Path | None = None,
        graph_features_path: str | Path | None = None,
        node2vec_path: str | Path | None = None,
        frequency_dir: str | Path | None = None,
    ):
        log.info("Loading model from %s", model_path)
        self.model = joblib.load(model_path)
        self.model_path = Path(model_path)
        log.info("Model type: %s", type(self.model).__name__)

        self.model_version = f"{type(self.model).__name__}@{empreinte_modele(self.model_path)}"
        log.info("Model version: %s", self.model_version)

        self.feature_names: list[str] | None = None
        if feature_names_path and Path(feature_names_path).exists():
            with open(feature_names_path) as f:
                self.feature_names = json.load(f)
            log.info("Loaded %d feature names", len(self.feature_names))

        self.graph_features: pd.DataFrame | None = None
        if graph_features_path and Path(graph_features_path).exists():
            self.graph_features = pd.read_parquet(graph_features_path)
            log.info("Loaded graph features for %d accounts", len(self.graph_features))

        self.node2vec: pd.DataFrame | None = None
        if node2vec_path and Path(node2vec_path).exists():
            self.node2vec = pd.read_parquet(node2vec_path)
            log.info("Loaded Node2Vec embeddings for %d accounts", len(self.node2vec))

        self.freq_maps: dict = {}
        if frequency_dir:
            from src.build_frequency_maps import charger_tables
            self.freq_maps = charger_tables(frequency_dir)
            if self.freq_maps:
                log.info(
                    "Loaded frequency maps: %s",
                    ", ".join(f"{k}={len(v)}" for k, v in self.freq_maps.items()),
                )
            else:
                log.warning(
                    "Tables de frequence absentes de %s : 4 variables du modele "
                    "seront posees a zero. Regenerer avec "
                    "python3 -m src.build_frequency_maps", frequency_dir,
                )

        # Prevenu une seule fois : le journal ne doit pas repeter le meme
        # avertissement a chaque requete de scoring.
        self._manquantes_signalees = False

    def assembler_variables(self, df: pd.DataFrame) -> pd.DataFrame:
        """Construit la matrice de variables dans l'ordre attendu par le modele.

        Suit exactement la sequence de `src/retrain_without_leak.py`, qui a
        produit le modele en service : variables de transaction, puis variables
        de graphe, puis plongements Node2Vec, les deux derniers joints **deux
        fois** -- une fois par l'emetteur, une fois par le destinataire -- par
        les fonctions de `src/graph/`. Reproduire cette fusion a la main est
        precisement ce qui avait casse le scoring (section 38 du rapport).
        """
        from src.preprocessing.features import (apply_frequency_features,
                                                 engineer_features)
        from src.graph.features import merge_graph_features
        from src.graph.node2vec_features import merge_node2vec_features

        if self.freq_maps:
            df = apply_frequency_features(df.copy(), self.freq_maps)

        featured = engineer_features(df)

        for table, fusion in (
            (self.graph_features, merge_graph_features),
            (self.node2vec, merge_node2vec_features),
        ):
            if table is None or table.empty:
                continue
            featured = fusion(
                featured.assign(
                    nameOrig=df["nameOrig"].values, nameDest=df["nameDest"].values
                ),
                table,
            ).drop(columns=["nameOrig", "nameDest"], errors="ignore")

        return featured.fillna(0)

    def colonnes_du_modele(self, featured: pd.DataFrame) -> list[str]:
        """Les colonnes du modele, dans son ordre, les absentes posees a zero.

        Ne **jamais** se contenter des colonnes presentes : le modele attend un
        nombre et un ordre de colonnes fixes, et en retirer une decale toutes
        les suivantes. Le score resterait plausible tout en etant faux.
        """
        if not self.feature_names:
            exclude = {
                "nameOrig", "nameDest", "type", "isFraud", "isFlaggedFraud",
                "id", "timestamp", "risk_level", "ml_score",
            }
            return [c for c in featured.columns if c not in exclude]

        manquantes = [c for c in self.feature_names if c not in featured.columns]
        if manquantes:
            if not self._manquantes_signalees:
                log.warning(
                    "%d variables absentes a l'inference, posees a zero : %s",
                    len(manquantes), ", ".join(manquantes),
                )
                self._manquantes_signalees = True
            for col in manquantes:
                featured[col] = 0
        return list(self.feature_names)

    def score_transactions(self, df: pd.DataFrame) -> pd.DataFrame:
        featured = self.assembler_variables(df)
        cols = self.colonnes_du_modele(featured)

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
        self,
        df: pd.DataFrame,
        threshold: float = 0.5,
        prefixe: str = "ALT-",
        premier: int = 1000,
        amorcage: bool = True,
    ) -> pd.DataFrame:
        """Transforme les transactions scorees en dossiers d'alerte.

        `amorcage` distingue deux usages que cette fonction confondait. A
        l'amorcage de la demonstration, statuts et analystes sont tires au sort
        pour peupler un tableau de bord credible. Pour une alerte **reellement
        predite**, ce tirage inventerait un dossier deja instruit, voire deja
        confirme, et l'attribuerait au hasard : elle naît donc EN_ATTENTE et
        sans analyste.

        `prefixe` et `premier` existent pour la meme raison. Les identifiants
        etaient toujours `ALT-1000`, `ALT-1001`... : une alerte predite entrait
        en collision avec celles de l'amorcage, et `INSERT OR IGNORE` la
        **perdait en silence**. L'appelant donne donc un prefixe distinct.
        """
        suspicious = df[df["ml_score"] >= threshold].copy()
        statuses = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
        weights = [0.45, 0.25, 0.20, 0.10]
        rng = np.random.default_rng(42)

        rows = []
        for i, (_, tx) in enumerate(suspicious.iterrows()):
            rows.append({
                "alert_id": f"{prefixe}{premier + i}",
                "tx_id": tx.get("id", f"TX-{i}"),
                "risk_level": tx["risk_level"],
                "amount": tx["amount"],
                "nameOrig": tx["nameOrig"],
                "nameDest": tx["nameDest"],
                "ml_score": tx["ml_score"],
                "type": tx["type"],
                "step": tx["step"],
                "timestamp": self._horodatage(tx),
                "model_version": self.model_version,
                "status": (
                    rng.choice(statuses, p=[w / sum(weights) for w in weights])
                    if amorcage else "EN_ATTENTE"
                ),
                "analyst": (
                    rng.choice(["A.Benali", "S.Ould", "F.Mansouri", None])
                    if amorcage else None
                ),
                "comment": "",
            })
        return pd.DataFrame(rows)

    @staticmethod
    def _horodatage(tx: pd.Series) -> str:
        """L'horodatage de la transaction, ou celui que son `step` implique.

        Une requete de prediction ne porte pas de colonne `timestamp` : elle
        decrit une operation par son `step`, l'heure simulee par PaySim. La
        convertir suit la convention de `src/train_pipeline.py`, qui date
        l'echantillon depuis la meme origine. Sans cela, `/predict` levait un
        KeyError et rendait un 500.
        """
        valeur = tx.get("timestamp")
        if valeur is not None and not pd.isna(valeur):
            return str(valeur)
        return str(ORIGINE_PAYSIM + timedelta(hours=int(tx.get("step", 0))))

    def get_model_info(self) -> dict:
        meta_path = self.model_path.with_suffix(".json")
        if meta_path.exists():
            with open(meta_path) as f:
                info = json.load(f)
        else:
            info = {
                "model_path": str(self.model_path),
                "type": type(self.model).__name__,
            }
        # La version est calculee, jamais lue dans le fichier de metriques : un
        # artefact remplace sans mise a jour de son JSON mentirait.
        info["model_version"] = self.model_version
        return info

    @classmethod
    def model_available(
        cls,
        models_dir: str | Path = "models",
    ) -> bool:
        p = Path(models_dir)
        return (p / "best_model.joblib").exists()
