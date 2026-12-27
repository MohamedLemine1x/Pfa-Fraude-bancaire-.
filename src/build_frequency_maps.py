"""Persiste les tables de frequence par compte, attendues a l'inference.

Quatre des 59 variables du modele -- `orig_tx_count`, `orig_avg_amount`,
`dest_tx_count`, `dest_avg_amount` -- comptent les operations par compte sur le
jeu d'entrainement. `src/retrain_without_leak.py` les calcule puis les jette :
l'API n'avait aucun moyen de les reconstituer, et les posait a zero. Sur
l'echantillon du tableau de bord, cette absence faisait basculer **114 verdicts
sur 5000** (section 38 du rapport).

Le decoupage etant temporel et non aleatoire, les tables sont reproductibles a
l'identique sans reentrainer : memes etapes 1 a 490, meme population.

    python3 -m src.build_frequency_maps

Elagage : seuls les comptes vus **plus d'une fois** sont conserves. Pour les
autres, `apply_frequency_features` retombe sur un compte a 1 et une moyenne
egale au montant presente, ce qui est deja la valeur juste pour un compte
inconnu. L'ecart mesure est nul (0,0036 contre 0,0035 de moyenne), pour 6,04 M
lignes ramenees a 8 419 du cote emetteur et 2,58 M a 436 509 du cote
destinataire.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.logging_config import setup_logging
from src.preprocessing.features import compute_frequency_features
from src.preprocessing.loader import clean_data, load_raw_data
from src.preprocessing.splitter import split_data

log = logging.getLogger(__name__)

PROCESSED = PROJECT_ROOT / "data" / "processed"

# Les noms que `FraudDetectionService` cherche au demarrage.
FICHIERS = {"orig_stats": "frequency_orig.parquet",
            "dest_stats": "frequency_dest.parquet"}


def charger_tables(dossier: str | Path = PROCESSED) -> dict:
    """Relit les tables elaguees. Dictionnaire vide si elles manquent."""
    d = Path(dossier)
    tables = {}
    for cle, nom in FICHIERS.items():
        chemin = d / nom
        if not chemin.exists():
            return {}
        import pandas as pd
        tables[cle] = pd.read_parquet(chemin)
    return tables


def enregistrer_tables(tables: dict, dossier: str | Path = PROCESSED) -> None:
    """Elague puis persiste les tables. Appelee aussi par le reentrainement.

    Les tables doivent rester solidaires du modele servi : un reentrainement
    qui les laisserait en place servirait des comptes d'operations calcules
    pour un autre decoupage.
    """
    d = Path(dossier)
    d.mkdir(parents=True, exist_ok=True)
    for cle, nom in FICHIERS.items():
        table = tables[cle]
        # La premiere colonne est le compte d'operations (`*_tx_count`).
        elaguee = table[table.iloc[:, 0] > 1].copy()
        # L'index herite du dtype `category` de `nameOrig`, qui traine ses 6
        # millions de modalites : 47 Mo pour 8 419 lignes. En chaines, 0,3 Mo.
        elaguee.index = elaguee.index.astype(str)
        elaguee.to_parquet(d / nom)
        log.info("%s : %d comptes sur %d conserves -> %s",
                 cle, len(elaguee), len(table), nom)


def main() -> None:
    setup_logging()
    df = clean_data(load_raw_data())
    train_df, *_ = split_data(df)
    del df
    enregistrer_tables(compute_frequency_features(train_df))


if __name__ == "__main__":
    main()
