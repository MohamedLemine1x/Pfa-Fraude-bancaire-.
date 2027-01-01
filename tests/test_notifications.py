"""Systeme de notifications : flux, etat de lecture, persistance.

Deux volets, comme ailleurs dans ce projet :

- les regles elles-memes (quel role voit quoi, groupement, cas limites), sans
  serveur, donc executables en integration continue ;
- les accuses de lecture servis par l'API, qui exigent qu'elle tourne.

Le defaut corrige ici : l'etat « lu » vivait dans `st.session_state`, et tout
rechargement de page le perdait.
"""

from datetime import datetime

import pandas as pd
import pytest

from src.notifications import cle_notification
from utils import notifications as N


def _alertes(**colonnes) -> pd.DataFrame:
    base = {
        "alert_id": ["A1", "A2", "A3", "A4"],
        "tx_id": ["T1", "T2", "T3", "T4"],
        "ml_score": [0.95, 0.90, 0.55, 0.85],
        "amount": [1000.0, 2000.0, 10.0, 500.0],
        "risk_level": ["ELEVE", "ELEVE", "MODERE", "ELEVE"],
        "nameOrig": ["C1", "C1", "C1", "C1"],
        "nameDest": ["C9", "C9", "C9", "C9"],
        "status": ["EN_ATTENTE", "EN_COURS", "EN_ATTENTE", "CONFIRME"],
        "client_response": ["", None, "contestee", "contestee"],
        "timestamp": ["2026-12-17T09:00", "2026-12-16T09:00",
                      "2026-12-17T08:00", "2026-11-01T09:00"],
        "updated_at": ["2026-12-17T10:00", "2026-12-16T10:00",
                       "2026-12-17T11:00", "2026-11-01T10:00"],
    }
    base.update(colonnes)
    return pd.DataFrame(base)


ANALYSTE = {"role": "analyst", "username": "analyst"}
CLIENT = {"role": "client", "username": "client"}


# ── Cle de notification ─────────────────────────────────────


def test_cle_distingue_deux_versions_d_une_meme_alerte():
    """Une alerte modifiee apres lecture est un fait nouveau."""
    assert cle_notification("A1", "t1") != cle_notification("A1", "t2")


def test_cle_tolere_date_absente():
    """Base anterieure a la migration : NaN et None valent « pas de date »."""
    assert cle_notification("A1", None) == cle_notification("A1", float("nan"))


# ── Perimetre de chaque role ────────────────────────────────


def test_l_equipe_ne_voit_que_les_dossiers_ouverts_ou_le_client_a_repondu():
    """A3 est contestee et ouverte ; A4 est contestee mais close, A1/A2 muettes."""
    f = N.flux(_alertes(), ANALYSTE, lues=set())
    assert [n.alert_id for n in f.items] == ["A3"]


def test_l_equipe_est_aussi_prevenue_d_une_reconnaissance():
    """« Je reconnais cette operation » ne declenchait rien : le dossier
    restait ouvert alors que le titulaire venait de dire qu'il en est
    l'auteur -- le plus souvent un faux positif a clore."""
    al = _alertes(client_response=["", None, "contestee", "reconnue"],
                  status=["EN_ATTENTE", "EN_COURS", "EN_ATTENTE", "EN_COURS"])
    f = N.flux(al, ANALYSTE, lues=set())
    assert [n.alert_id for n in f.items] == ["A3", "A4"]


def test_les_contestations_passent_devant_les_reconnaissances():
    """La contestation ouvre une enquete, la reconnaissance invite a clore.
    A4 porte pourtant le meilleur score des deux reconnaissances."""
    al = _alertes(client_response=["reconnue", "reconnue", "contestee", "reconnue"],
                  status=["EN_ATTENTE"] * 4,
                  ml_score=[0.99, 0.10, 0.20, 0.85])
    f = N.flux(al, ANALYSTE, lues=set())
    assert [n.alert_id for n in f.items] == ["A3", "A1", "A4", "A2"], \
        "contestation d'abord, puis les reconnaissances par score decroissant"


def test_client_voit_ses_dossiers_ouverts_recent_d_abord():
    """A4 est close : elle figure en fin de liste tant que le verdict n'est
    pas lu (voir les tests de cloture ci-dessous)."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    assert [n.alert_id for n in f.items][:3] == ["A3", "A1", "A2"]


# ── Le verdict parvient au client ───────────────────────────


def test_le_client_est_prevenu_quand_son_dossier_est_tranche():
    """La notification disparaissait en silence a la cloture, au moment meme
    ou le client attendait une reponse."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    close = [n for n in f.items if n.alert_id == "A4"]

    assert close, "le dossier tranche doit rester dans la cloche"
    assert close[0].close and not close[0].lue


def test_le_dossier_tranche_sort_de_la_cloche_une_fois_lu():
    """Sans quoi la liste du client s'allongerait indefiniment."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    cle_close = next(n.cle for n in f.items if n.alert_id == "A4")

    apres = N.flux(_alertes(), CLIENT, lues={cle_close})
    assert "A4" not in [n.alert_id for n in apres.items]


def test_une_nouvelle_cloture_redevient_non_lue():
    """La cle porte `updated_at` : rouvrir puis reclore un dossier forge une
    cle neuve, et le client est prevenu du nouveau verdict."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    ancienne = next(n.cle for n in f.items if n.alert_id == "A4")

    rejuge = _alertes(updated_at=["2026-12-17T10:00", "2026-12-16T10:00",
                                  "2026-12-17T11:00", "2026-12-18T09:00"])
    apres = N.flux(rejuge, CLIENT, lues={ancienne})
    assert "A4" in [n.alert_id for n in apres.items]


def test_le_dossier_ouvert_reste_notifie_meme_lu():
    """Un dossier en cours continue de figurer au suivi du client : seul le
    compteur de non-lues retombe."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    cle_ouverte = next(n.cle for n in f.items if n.alert_id == "A3")

    apres = N.flux(_alertes(), CLIENT, lues={cle_ouverte})
    assert "A3" in [n.alert_id for n in apres.items]


def test_flux_vide_sans_alerte():
    f = N.flux(pd.DataFrame(), CLIENT, lues=set())
    assert f.items == [] and f.non_lues == 0


def test_titres_adaptes_au_role():
    assert N.flux(_alertes(), CLIENT, lues=set()).titre == "Mes alertes"
    assert N.flux(_alertes(), ANALYSTE, lues=set()).titre == "Réponses clients"


def test_page_cible_adaptee_au_role():
    """Un client n'a pas acces a la page Alertes de l'equipe interne."""
    assert N.flux(_alertes(), CLIENT, lues=set()).page_cible.endswith("8_Mes_Alertes.py")
    assert N.flux(_alertes(), ANALYSTE, lues=set()).page_cible.endswith("2_Alertes.py")


# ── Etat de lecture ─────────────────────────────────────────


def test_compteur_ne_compte_que_les_non_lues():
    f = N.flux(_alertes(), CLIENT, lues=set())
    total = f.non_lues
    assert total == len(f.items)
    lue = f.items[0].cle
    assert N.flux(_alertes(), CLIENT, lues={lue}).non_lues == total - 1


def test_le_compteur_accorde_son_libelle():
    """« 1 réponse non lue », et non « 1 reponse(s) non lue(s) »."""
    une = N.Flux(items=[], titre="", sous_titre="", page_cible="", est_client=False)
    assert une.titre_compteur == "0 réponse non lue"

    al = _alertes(client_response=["", None, "contestee", "reconnue"],
                  status=["EN_ATTENTE", "EN_COURS", "EN_ATTENTE", "EN_COURS"])
    assert N.flux(al, ANALYSTE, lues=set()).titre_compteur == "2 réponses non lues"


def test_cles_non_lues_sert_au_tout_marquer_comme_lu():
    f = N.flux(_alertes(), CLIENT, lues=set())
    assert f.cles_non_lues() == {n.cle: n.alert_id for n in f.items}


def test_une_alerte_modifiee_redevient_non_lue():
    """L'accuse porte sur la version lue, pas sur l'alerte en general."""
    al = _alertes()
    ancienne = N.flux(al, ANALYSTE, lues=set()).items[0]
    modifiee = al.assign(updated_at=al["updated_at"].mask(al["alert_id"] == "A3",
                                                          "2026-12-17T23:00"))
    f = N.flux(modifiee, ANALYSTE, lues={ancienne.cle})
    assert f.non_lues == 1


# ── Groupement par anciennete ───────────────────────────────


def test_groupement_par_anciennete():
    """A4, close le 1er novembre, tombe dans « Plus ancien » : son verdict
    reste notifie tant qu'il n'est pas lu, mais il ne se fait pas passer pour
    une nouveaute."""
    f = N.flux(_alertes(), CLIENT, lues=set())
    groupes = N.grouper(f.items, maintenant=datetime(2026, 12, 17, 12, 0))

    assert [titre for titre, _ in groupes] == ["Aujourd'hui", "Cette semaine",
                                               "Plus ancien"]
    assert [n.alert_id for n in groupes[0][1]] == ["A3", "A1"]
    assert [n.alert_id for n in groupes[2][1]] == ["A4"]


def test_groupement_omet_les_tranches_vides():
    al = _alertes(updated_at=["2026-12-17T10:00"] * 4)
    groupes = N.grouper(N.flux(al, CLIENT, lues=set()).items,
                        maintenant=datetime(2026, 12, 17, 12, 0))
    assert len(groupes) == 1 and groupes[0][0] == "Aujourd'hui"


def test_aucune_notification_perdue_si_la_date_est_illisible():
    """Une date incomprise est rangee, jamais masquee : sinon le compteur ment."""
    al = _alertes(updated_at=["pas une date"] * 4, timestamp=["pas une date"] * 4)
    items = N.flux(al, CLIENT, lues=set()).items
    groupes = N.grouper(items, maintenant=datetime(2026, 12, 17, 12, 0))
    assert sum(len(g) for _, g in groupes) == len(items)


# ── Annonce des arrivees ────────────────────────────────────


def test_premier_affichage_n_annonce_rien():
    """Sinon toute ouverture de session declencherait une annonce inutile."""
    session: dict = {}
    f = N.flux(_alertes(), CLIENT, lues=set())
    assert N.nouvelles_depuis(f, session, "vues") == []


def test_arrivee_pendant_la_session_est_annoncee():
    session: dict = {}
    partielles = _alertes().iloc[1:]
    N.nouvelles_depuis(N.flux(partielles, CLIENT, lues=set()), session, "vues")
    nouvelles = N.nouvelles_depuis(N.flux(_alertes(), CLIENT, lues=set()), session, "vues")
    assert [n.alert_id for n in nouvelles] == ["A1"]


def test_une_notification_deja_lue_n_est_pas_annoncee():
    session: dict = {}
    partielles = _alertes().iloc[1:]
    N.nouvelles_depuis(N.flux(partielles, CLIENT, lues=set()), session, "vues")
    cle_a1 = cle_notification("A1", "2026-12-17T10:00")
    nouvelles = N.nouvelles_depuis(N.flux(_alertes(), CLIENT, lues={cle_a1}),
                                   session, "vues")
    assert nouvelles == []


# ── Purge des accuses ───────────────────────────────────────


def test_purge_ne_garde_que_la_version_courante(tmp_path):
    """Chaque modification cree une cle : sans purge, la table croit sans fin."""
    from src.db.database import AlertDatabase

    db = AlertDatabase(tmp_path / "t.db")
    db.insert_alert({"alert_id": "A1", "tx_id": "T1", "updated_at": "v2"})
    courante = cle_notification("A1", "v2")
    db.marquer_lues("u", {
        courante: "A1",
        cle_notification("A1", "v1"): "A1",          # version perimee
        cle_notification("DISPARUE", "v1"): "DISPARUE",  # alerte supprimee
    })

    assert db.purger_accuses_orphelins() == 2
    assert sorted(db.notifications_lues("u")) == [courante]
    assert db.purger_accuses_orphelins() == 0, "la purge doit etre idempotente"


def test_accuses_cloisonnes_en_base(tmp_path):
    from src.db.database import AlertDatabase

    db = AlertDatabase(tmp_path / "t.db")
    db.marquer_lues("alice", {"A1:v1": "A1"})
    assert db.notifications_lues("bob") == set()
    assert db.notifications_lues("alice") == {"A1:v1"}


def test_marquer_sans_utilisateur_n_ecrit_rien(tmp_path):
    from src.db.database import AlertDatabase

    db = AlertDatabase(tmp_path / "t.db")
    assert db.marquer_lues("", {"A1:v1": "A1"}) == 0
    assert db.notifications_lues("") == set()


# ── Accuses de lecture servis par l'API ─────────────────────


@pytest.fixture
def accuses(api):
    """Nettoie les accuses de l'analyste avant et apres le test."""
    def _poser(jeton, lues=None, non_lues=None):
        return api.post("/api/notifications/reads",
                        {"lues": lues or {}, "non_lues": non_lues or []}, token=jeton)

    jeton = api.jeton("analyst")
    deja = api.get("/api/notifications/reads", token=jeton).json()["lues"]
    _poser(jeton, non_lues=deja)
    yield jeton, _poser
    restantes = api.get("/api/notifications/reads", token=jeton).json()["lues"]
    _poser(jeton, non_lues=restantes)
    _poser(jeton, lues={c: c.split(":")[0] for c in deja})


def test_api_accuse_survit_a_une_nouvelle_session(api, accuses):
    """Le defaut corrige : l'etat de lecture ne vivait que dans la session."""
    jeton, poser = accuses
    assert poser(jeton, lues={"ALT-T:v1": "ALT-T"}).status_code == 200
    autre_session = api.jeton("analyst")
    assert "ALT-T:v1" in api.get("/api/notifications/reads", token=autre_session).json()["lues"]


def test_api_accuse_peut_etre_retire(api, accuses):
    jeton, poser = accuses
    poser(jeton, lues={"ALT-T:v1": "ALT-T"})
    assert "ALT-T:v1" not in poser(jeton, non_lues=["ALT-T:v1"]).json()["lues"]


def test_api_accuses_cloisonnes_par_compte(api, accuses):
    """Un compte ne doit jamais voir ni modifier l'etat d'un autre."""
    jeton, poser = accuses
    poser(jeton, lues={"ALT-CLOISON:v1": "ALT-CLOISON"})
    jeton_client = api.jeton("client")
    assert "ALT-CLOISON:v1" not in api.get("/api/notifications/reads",
                                           token=jeton_client).json()["lues"]


def test_api_accuses_refuses_sans_jeton(api):
    assert api.get("/api/notifications/reads").status_code in (401, 403)


def test_api_auteur_d_une_modification_n_est_pas_renotifie(api, accuses):
    """La cle porte `updated_at` : sans ce correctif, enregistrer un commentaire
    faisait reapparaitre l'alerte comme non lue a celui qui venait de la traiter.
    """
    jeton, _ = accuses
    alertes = api.get("/alerts?limit=1", token=jeton).json()["alerts"]
    if not alertes:
        pytest.skip("aucune alerte en base")
    aid = alertes[0]["alert_id"]
    avant = alertes[0].get("comment") or ""

    r = api.post(f"/alerts/{aid}", {"comment": "marqueur de test"},
                 token=jeton, methode="PATCH")
    assert r.status_code == 200, r.text
    try:
        attendue = cle_notification(aid, r.json()["updated_at"])
        lues = api.get("/api/notifications/reads", token=jeton).json()["lues"]
        assert attendue in lues, "l'auteur devrait avoir l'accuse sur la version qu'il vient d'ecrire"

        # Mais seulement lui : un autre analyste doit encore y etre sollicite.
        autre = api.jeton("mohamed")
        assert attendue not in api.get("/api/notifications/reads", token=autre).json()["lues"]
    finally:
        api.post(f"/alerts/{aid}", {"comment": avant}, token=jeton, methode="PATCH")


def test_api_marquer_est_idempotent(api, accuses):
    jeton, poser = accuses
    poser(jeton, lues={"ALT-T:v1": "ALT-T"})
    premier = poser(jeton, lues={"ALT-T:v1": "ALT-T"}).json()["lues"]
    second = poser(jeton, lues={"ALT-T:v1": "ALT-T"}).json()["lues"]
    assert premier == second
