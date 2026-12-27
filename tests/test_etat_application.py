"""L'etat de service appartient a l'application, non au module.

`_db` et `_service` etaient deux variables globales de module, et l'arret du
cycle de vie les remettait a `None`. L'application etant partagee par toute la
suite, la fermeture d'un **second** cycle de vie detruisait l'etat du premier :
cinq tests d'autres modules tombaient, en passant parfaitement lorsqu'on
executait leur fichier seul (section 37.5).

Cette remise a zero ne liberait rien. `AlertDatabase` ouvre une connexion par
appel : il n'y avait ni connexion ni descripteur a fermer. C'etait une
ceremonie sans objet, au prix d'un defaut reel.
"""

import pytest
from fastapi import HTTPException

from src.api.main import app, obtenir_db, obtenir_service


class _Requete:
    """Porte seulement ce que les dependances lisent : `app.state`."""

    def __init__(self, application):
        self.app = application


class _App:
    def __init__(self, **etat):
        self.state = type("Etat", (), etat)()


# ── Les dependances disent ce qui manque ────────────────────


def test_sans_base_la_dependance_repond_503_et_non_500():
    """Un acces a `None` levait `AttributeError`, donc un 500 opaque.

    503 est le code juste : le service existe, il n'est pas encore pret.
    """
    with pytest.raises(HTTPException) as e:
        obtenir_db(_Requete(_App(db=None)))
    assert e.value.status_code == 503
    assert "demarrer" in e.value.detail.lower() or "indisponible" in e.value.detail.lower()


def test_sans_modele_la_dependance_nomme_la_cause():
    with pytest.raises(HTTPException) as e:
        obtenir_service(_Requete(_App(service=None)))
    assert e.value.status_code == 503
    assert "model" in e.value.detail.lower()


def test_un_etat_absent_vaut_un_etat_nul():
    """Avant tout cycle de vie, l'attribut n'existe pas du tout."""
    with pytest.raises(HTTPException) as e:
        obtenir_db(_Requete(_App()))
    assert e.value.status_code == 503


def test_la_dependance_rend_l_etat_pose_par_le_cycle_de_vie():
    temoin = object()
    assert obtenir_db(_Requete(_App(db=temoin))) is temoin


# ── Le defaut d'origine ─────────────────────────────────────


def test_un_second_cycle_de_vie_ne_detruit_pas_l_etat_partage(api):
    """Reproduction directe du defaut de la section 37.5.

    La fixture `api` a ouvert le cycle de vie de la session. On en ouvre et
    ferme un second sur la meme application : avant, sa fermeture remettait
    `_db` a `None` et tout appel ulterieur repondait 500.
    """
    from fastapi.testclient import TestClient

    avant = api.get("/api/stats", token=api.jeton("analyst"))
    assert avant.status_code == 200, avant.text

    with TestClient(app, base_url="http://localhost"):
        pass

    apres = api.get("/api/stats", token=api.jeton("analyst"))
    assert apres.status_code == 200, (
        f"l'etat partage a ete detruit par un second cycle de vie : {apres.text}"
    )
    assert apres.json() == avant.json()


def test_la_sonde_de_sante_ne_depend_d_aucun_etat(api):
    """Une sonde qui repondrait 503 faute de modele ne sonde plus rien."""
    r = api.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert isinstance(r.json()["model_loaded"], bool)


# ── Garde-fou contre le retour des globales ─────────────────


def test_plus_aucune_globale_d_etat_dans_le_module():
    """Une variable de module reintroduite ramenerait la dependance implicite.

    Le probleme n'etait pas la ligne qui remettait a `None`, mais qu'un
    gestionnaire puisse atteindre l'etat sans le declarer : rien, dans sa
    signature, ne disait qu'il avait besoin de la base.
    """
    import re
    from pathlib import Path

    source = Path("src/api/main.py").read_text(encoding="utf-8")
    code = [l for l in source.splitlines()
            if not l.lstrip().startswith("#")]
    fautifs = [l.strip() for l in code
               if re.search(r"\b_db\b|\b_service\b", l)
               and "fraud_service" not in l]
    assert not fautifs, (
        "l'etat global est de retour dans src/api/main.py : "
        f"{fautifs[:3]}. Passez par `Depends(obtenir_db)`."
    )
