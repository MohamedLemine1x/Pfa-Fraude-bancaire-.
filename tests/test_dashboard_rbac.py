"""Cloisonnement par role dans le dashboard Streamlit.

Le controle doit avoir lieu AVANT tout rendu : masquer un lien de navigation ne
protege rien, puisque l'URL reste accessible.
"""

import pytest
from streamlit.testing.v1 import AppTest

from conftest import ROOT, exceptions_reelles

PAGES_ANALYSE = ["1_Transactions", "2_Alertes", "3_Graphe",
                 "4_Assistant", "5_Explainability", "6_Supervision"]
PAGES_CLIENT = ["7_Mes_Operations", "8_Mes_Alertes"]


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
    return "Acces refuse" in str(at.session_state["auth_refus"])


# ── Accueil ──────────────────────────────────────────────────
@pytest.mark.usefixtures("api_requise")
@pytest.mark.parametrize("role", ["admin", "analyst"])
def test_accueil_accessible_aux_analystes(session_streamlit, role):
    at = _lancer(session_streamlit, "dashboard/app.py", role, role)
    assert not _refuse(at)


@pytest.mark.usefixtures("api_requise")
def test_client_voit_son_espace(session_streamlit):
    from src.api.security import _USERS

    at = _lancer(session_streamlit, "dashboard/app.py", "client", "client",
                 _USERS["client"]["account"])
    assert "Vos dernieres operations" in [str(s.value) for s in at.subheader]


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
@pytest.mark.parametrize("page", PAGES_ANALYSE)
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
