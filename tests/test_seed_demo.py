"""Donnees de demonstration : application demontrable sans PaySim ni modele."""

import sqlite3

import pandas as pd

from src.controle_qualite import controler_echantillon


def test_demo_complete_et_coherente(tmp_path):
    from src.seed_demo import generer

    echantillon, base = tmp_path / "processed" / "sample.parquet", tmp_path / "alerts.db"
    r = generer(echantillon, base)

    tx = pd.read_parquet(echantillon)
    controler_echantillon(tx)                       # passe le controle de qualite
    assert len(tx) == r["transactions"] == 425
    assert set(tx["type"]) <= {"TRANSFER", "CASH_OUT", "PAYMENT", "CASH_IN", "DEBIT"}

    with sqlite3.connect(base) as c:
        compte = r["compte_client"]
        siennes = c.execute("SELECT count(*) FROM alerts WHERE nameOrig=? OR nameDest=?",
                            (compte, compte)).fetchone()[0]
        dossier = c.execute("SELECT analyst, status, client_response FROM alerts "
                            "WHERE alert_id=?", (r["dossier_demo"],)).fetchone()
    assert siennes > 0                              # l'espace client n'est pas vide
    assert dossier == ("A.Benali", dossier[1], "contestee")
    assert dossier[1] in ("EN_ATTENTE", "EN_COURS")
    assert r["contestations"] >= 2


def test_demo_refuse_d_ecraser_sans_force(tmp_path, monkeypatch):
    import pytest
    import src.seed_demo as sd

    existant = tmp_path / "alerts.db"
    existant.write_text("vraies donnees")
    monkeypatch.setattr(sd, "BASE", existant)
    monkeypatch.setattr(sd, "ECHANTILLON", tmp_path / "absent.parquet")
    monkeypatch.setattr(sd, "RACINE", tmp_path)
    monkeypatch.setattr("sys.argv", ["seed_demo.py"])
    with pytest.raises(SystemExit, match="Rien n'a ete ecrit"):
        sd.main()
    assert existant.read_text() == "vraies donnees"
