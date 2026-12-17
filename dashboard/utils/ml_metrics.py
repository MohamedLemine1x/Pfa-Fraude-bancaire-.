"""Executions d'entrainement et leurs metriques, a la facon d'un suivi MLflow.

Le projet ne journalise pas ses entrainements dans un serveur de suivi : ses
resultats vivent dans des fichiers de `models/`. Ce module les relit et les
presente sous la forme qu'aurait un registre d'executions — une ligne par
entrainement, ses parametres, ses metriques — afin que la page « IA Metrics »
puisse les comparer entre eux.

Un point demande une attention particuliere. Trois des quatre sources datent
d'**avant** la correction de la fuite de donnees (section 15 du rapport) et
affichent des metriques de 1,000 :

- `model_comparison.csv` et `cv_results.json` (10 decembre) ;
- `models/_avant_correction_fuite/best_model.json` (sauvegarde du 13 decembre).

Seul `models/best_model.json` correspond au modele servi par l'API. Presenter
ces chiffres cote a cote sans le dire laisserait croire a un modele parfait :
chaque execution porte donc un drapeau `fuite`, et l'appelant doit le montrer.

La provenance n'est pas devinee : le seuil de decision de la sauvegarde
d'avant correction (0,5496426820755005) est exactement celui de la ligne
`xgboost / test` du benchmark, ce qui etablit qu'ils viennent du meme
entrainement.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

_BASE = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = _BASE / "models"

FICHIER_PRODUCTION = MODELS_DIR / "best_model.json"
FICHIER_AVANT_FUITE = MODELS_DIR / "_avant_correction_fuite" / "best_model.json"
FICHIER_BENCHMARK = MODELS_DIR / "model_comparison.csv"
FICHIER_CV = MODELS_DIR / "cv_results.json"

METRIQUES = ("auc_pr", "auc_roc", "f1", "precision", "recall")

LIBELLES_METRIQUES = {
    "auc_pr": "AUC-PR",
    "auc_roc": "AUC-ROC",
    "f1": "F1-Score",
    "precision": "Precision",
    "recall": "Rappel",
}

LIBELLES_MODELES = {
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "random_forest": "Random Forest",
    "stacking": "Stacking",
}

COULEURS_MODELES = {
    "xgboost": "#c9a84c",
    "lightgbm": "#1a1a1a",
    "random_forest": "#9a938b",
    "stacking": "#805ad5",
}


@dataclass(frozen=True)
class Execution:
    """Un entrainement evalue : l'equivalent d'un « run » dans MLflow."""

    id: str
    modele: str
    jeu: str                      # val, test, cv...
    source: str                   # fichier d'origine, pour tracer
    metriques: dict[str, float]
    production: bool = False      # modele effectivement servi par l'API
    fuite: bool = False           # metriques faussees par la fuite de donnees
    confusion: dict[str, int] | None = None
    params: dict[str, object] = field(default_factory=dict)

    @property
    def libelle_modele(self) -> str:
        return LIBELLES_MODELES.get(self.modele, self.modele)

    @property
    def couleur(self) -> str:
        return COULEURS_MODELES.get(self.modele, "#6b6560")

    @property
    def statut(self) -> str:
        if self.production:
            return "Production"
        return "Fuite" if self.fuite else "Archive"

    def metrique(self, nom: str) -> float | None:
        return self.metriques.get(nom)


def _charger_json(chemin: Path) -> dict | None:
    if not chemin.exists():
        return None
    try:
        with open(chemin) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        # Un artefact tronque ne doit pas faire tomber la page : l'execution
        # est simplement absente de la comparaison.
        return None


def _confusion(d: dict) -> dict[str, int] | None:
    if not all(k in d for k in ("tp", "fp", "fn", "tn")):
        return None
    return {k: int(d[k]) for k in ("tp", "fp", "fn", "tn")}


def _metriques(d: dict) -> dict[str, float]:
    return {m: float(d[m]) for m in METRIQUES if d.get(m) is not None}


def execution_production() -> Execution | None:
    """Le modele servi par l'API, reentraine sans les variables fuitees."""
    d = _charger_json(FICHIER_PRODUCTION)
    if not d:
        return None
    return Execution(
        id="production",
        modele=d.get("model", "inconnu"),
        jeu="test",
        source=FICHIER_PRODUCTION.name,
        metriques=_metriques(d),
        production=True,
        confusion=_confusion(d),
        params={
            "seuil": d.get("threshold"),
            "variables_exclues": len(d.get("excluded_features") or []),
            "note": d.get("note", ""),
        },
    )


def execution_avant_correction() -> Execution | None:
    """La sauvegarde d'avant la correction : sert de point de comparaison."""
    d = _charger_json(FICHIER_AVANT_FUITE)
    if not d:
        return None
    return Execution(
        id="avant-correction",
        modele=d.get("model", "inconnu"),
        jeu="test",
        source="_avant_correction_fuite/best_model.json",
        metriques=_metriques(d),
        fuite=True,
        confusion=_confusion(d),
        params={"seuil": d.get("threshold")},
    )


def executions_benchmark() -> list[Execution]:
    """Le banc d'essai des quatre algorithmes, sur validation et test.

    Anterieur a la correction de la fuite : toutes ses metriques valent 1,000.
    """
    if not FICHIER_BENCHMARK.exists():
        return []
    try:
        df = pd.read_csv(FICHIER_BENCHMARK)
    except (pd.errors.ParserError, OSError):
        return []

    executions = []
    for ligne in df.to_dict("records"):
        modele = str(ligne.get("model", "inconnu"))
        jeu = str(ligne.get("split", "?"))
        executions.append(Execution(
            id=f"{modele}-{jeu}",
            modele=modele,
            jeu=jeu,
            source=FICHIER_BENCHMARK.name,
            metriques=_metriques(ligne),
            fuite=True,
            confusion=_confusion(ligne),
            params={"seuil": ligne.get("threshold")},
        ))
    return executions


def toutes_executions() -> list[Execution]:
    """Toutes les executions comparables, production en tete."""
    executions = [e for e in (execution_production(), execution_avant_correction()) if e]
    return executions + executions_benchmark()


def tableau(executions: list[Execution]) -> pd.DataFrame:
    """Vue tabulaire des executions, comme la liste de runs d'un suivi."""
    if not executions:
        return pd.DataFrame()
    lignes = []
    for e in executions:
        ligne = {
            "Execution": e.id,
            "Modele": e.libelle_modele,
            "Jeu": e.jeu,
            "Statut": e.statut,
        }
        ligne.update({LIBELLES_METRIQUES[m]: e.metrique(m) for m in METRIQUES})
        ligne["Source"] = e.source
        lignes.append(ligne)
    return pd.DataFrame(lignes)


def ecart_production_vs_fuite() -> dict[str, tuple[float, float]] | None:
    """Metrique par metrique : (avant correction, apres). Le coeur du propos.

    Renvoie None si l'une des deux executions manque.
    """
    apres, avant = execution_production(), execution_avant_correction()
    if not apres or not avant:
        return None
    communes = [m for m in METRIQUES
                if m in apres.metriques and m in avant.metriques]
    return {m: (avant.metriques[m], apres.metriques[m]) for m in communes}


def validation_croisee() -> dict | None:
    """Resultats de la validation croisee temporelle, replis compris.

    Egalement anterieure a la correction de la fuite.
    """
    d = _charger_json(FICHIER_CV)
    if not d or not d.get("folds"):
        return None
    return {
        "n_folds": d.get("n_folds", len(d["folds"])),
        "moyennes": {m: d.get(f"{m}_mean") for m in ("auc_pr", "auc_roc", "f1")
                     if d.get(f"{m}_mean") is not None},
        "ecarts_types": {m: d.get(f"{m}_std") for m in ("auc_pr", "auc_roc", "f1")
                         if d.get(f"{m}_std") is not None},
        "folds": d["folds"],
        "fuite": True,
    }
