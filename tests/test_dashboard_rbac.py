"""Cloisonnement par role dans le dashboard Streamlit.

Le controle doit avoir lieu AVANT tout rendu : masquer un lien de navigation ne
protege rien, puisque l'URL reste accessible.
"""

import unicodedata

import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT, exceptions_reelles

# Ecrans de la cellule fraude. Supervision n'y figure pas : elle est reservee a
# l'administrateur, et lui seul en est desormais exclu sur les autres.
PAGES_ANALYSE = ["1_Transactions", "2_Alertes", "3_Graphe",
                 "4_Assistant", "5_Explainability", "9_IA_Metrics"]
PAGES_CLIENT = ["7_Mes_Operations", "8_Mes_Alertes"]
PAGES_PILOTAGE = ["10_Pilotage"]


def _lancer(session_streamlit, chemin, role, user, account=""):
    at = AppTest.from_file(str(ROOT / chemin), default_timeout=120)
    session_streamlit(at, role, user, account)
    at.run()
    assert not exceptions_reelles(at), exceptions_reelles(at)
    return at


def _refuse(at):
    """Le refus se traduit par un motif en session puis une redirection vers
    l'accueil (st.switch_page), et non plus par une erreur rendue sur place."""
    # AppTest.session_state n'expose pas .get() : on teste l'appartenance.
    if "auth_refus" not in at.session_state:
        return False
    return "Accès refusé" in str(at.session_state["auth_refus"])


# ── Accueil ──────────────────────────────────────────────────
@pytest.mark.usefixtures("api_requise")
@pytest.mark.parametrize("role", ["analyst", "responsable"])
def test_accueil_accessible_aux_analystes(session_streamlit, role):
    at = _lancer(session_streamlit, "dashboard/app.py", role, role)
    assert not _refuse(at)


@pytest.mark.usefixtures("api_requise")
def test_l_admin_voit_l_etat_de_la_plateforme_et_non_la_detection(session_streamlit,
                                                                  monkeypatch):
    """L'administrateur voyait l'accueil de l'analyste, concu pour quelqu'un
    d'autre. Il voit desormais l'exploitation, sans donnee nominative."""
    import streamlit as st

    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)
    at = _lancer(session_streamlit, "dashboard/app.py", "admin", "admin")
    assert not _refuse(at)
    textes = " ".join(str(m.value) for m in at.markdown)
    assert "État de la plateforme" in textes
    assert "Ou en est la detection" not in textes


@pytest.mark.usefixtures("api_requise")
def test_client_voit_son_espace(session_streamlit):
    from src.api.security import _USERS

    at = _lancer(session_streamlit, "dashboard/app.py", "client", "client",
                 _USERS["client"]["account"])
    # Les deux sections de l'espace client. Le libelle est compare sans ses
    # accents : ce test porte sur ce que le client voit, pas sur la typographie
    # du titre, et il tombait au premier remaniement de la formulation.
    titres = " ".join(unicodedata.normalize("NFKD", str(s.value))
                      .encode("ascii", "ignore").decode()
                      for s in at.subheader).lower()
    assert "dernieres operations" in titres
    assert "operations signalees" in titres


@pytest.mark.usefixtures("api_requise")
def test_aucune_volumetrie_globale_chez_le_client(session_streamlit):
    """Le cloisonnement porte sur les donnees, pas seulement sur l'affichage."""
    from src.api.security import _USERS
    from utils.data_provider import get_transactions

    total = len(get_transactions())
    at = _lancer(session_streamlit, "dashboard/app.py", "client", "client",
                 _USERS["client"]["account"])
    valeurs = [str(m.value) for m in at.metric]
    assert str(total) not in valeurs, f"volumetrie globale exposee : {valeurs}"


# ── Pages reservees ──────────────────────────────────────────
@pytest.mark.parametrize("page", PAGES_ANALYSE + PAGES_PILOTAGE)
@pytest.mark.parametrize("role", ["admin", "client"])
def test_roles_sans_instruction_refuses_sur_les_pages_analyse(session_streamlit,
                                                              page, role):
    """L'administrateur n'instruit aucun dossier et n'arbitre pas la charge :
    les ecrans d'analyse et de pilotage lui sont fermes, comme au client."""
    from src.api.security import _USERS

    compte = _USERS["client"]["account"] if role == "client" else ""
    at = _lancer(session_streamlit, f"dashboard/pages/{page}.py", role, role, compte)
    assert _refuse(at), f"{page} : le role {role} n'est pas bloque"


@pytest.mark.parametrize("page", PAGES_ANALYSE + PAGES_PILOTAGE)
def test_client_refuse_sur_les_pages_analyse(session_streamlit, page):
    from src.api.security import _USERS

    at = _lancer(session_streamlit, f"dashboard/pages/{page}.py", "client", "client",
                 _USERS["client"]["account"])
    assert _refuse(at), f"{page} : le client n'est pas bloque"


@pytest.mark.parametrize("page", PAGES_CLIENT)
def test_analyste_refuse_sur_les_pages_client(session_streamlit, page):
    at = _lancer(session_streamlit, f"dashboard/pages/{page}.py", "analyst", "analyst")
    assert _refuse(at), f"{page} : l'analyste n'est pas bloque"


@pytest.mark.usefixtures("api_requise")
def test_supervision_reservee_a_l_admin(session_streamlit, monkeypatch):
    import streamlit as st

    # AppTest ne resout pas st.page_link hors runtime multipage : il levait
    # l'exception AVANT le corps de la page, rendant son contenu intestable.
    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)

    admin = _lancer(session_streamlit, "dashboard/pages/6_Supervision.py", "admin", "admin")
    sections = [str(s.value) for s in admin.subheader]
    assert "Sessions actives" in sections
    assert not _refuse(admin)

    analyste = _lancer(session_streamlit, "dashboard/pages/6_Supervision.py",
                       "analyst", "analyst")
    assert _refuse(analyste)
    assert "Sessions actives" not in [str(s.value) for s in analyste.subheader]


@pytest.mark.usefixtures("api_requise")
@pytest.mark.parametrize("compte", ["responsable", "analyst", "client"])
def test_supervision_administre_chaque_compte(session_streamlit, monkeypatch, compte):
    """La liste des roles etait ecrite sans `responsable` : choisir ce compte
    dans l'onglet Comptes faisait tomber la page (`.index` sur un role absent)."""
    import streamlit as st

    from src.api.security import _USERS

    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)
    at = _lancer(session_streamlit, "dashboard/pages/6_Supervision.py", "admin", "admin")
    next(s for s in at.selectbox if s.label == "Compte").set_value(compte).run()
    assert not exceptions_reelles(at), exceptions_reelles(at)
    assert next(s for s in at.selectbox if s.label == "Rôle").value == _USERS[compte]["role"]


@pytest.mark.usefixtures("api_requise")
@pytest.mark.parametrize("page", PAGES_PILOTAGE)
def test_analyste_refuse_sur_le_pilotage(session_streamlit, page):
    """Le pilotage expose la charge nominative de l'equipe : il reste ferme a
    l'analyste, qui n'a pas a consulter le rendement de ses collegues."""
    at = _lancer(session_streamlit, f"dashboard/pages/{page}.py", "analyst", "analyst")
    assert _refuse(at), f"{page} : l'analyste n'est pas bloque"


@pytest.mark.usefixtures("api_requise")
@pytest.mark.parametrize("role", ["responsable"])
def test_pilotage_ouvert_au_responsable(session_streamlit, role, monkeypatch):
    import streamlit as st

    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)
    at = _lancer(session_streamlit, "dashboard/pages/10_Pilotage.py", role, role)
    assert not _refuse(at)
    # Les chiffres de tete sont des cartes HTML, pas des st.metric.
    assert any("Dossiers a traiter" in str(m.value) for m in at.markdown)


@pytest.mark.usefixtures("api_requise")
def test_responsable_voit_les_alertes_comme_un_analyste(session_streamlit):
    """Choix fonctionnel : le responsable porte la responsabilite des decisions
    de la cellule, il accede donc au meme perimetre de donnees que l'analyste."""

    at = _lancer(session_streamlit, "dashboard/pages/2_Alertes.py",
                 "responsable", "responsable")
    assert not _refuse(at)
