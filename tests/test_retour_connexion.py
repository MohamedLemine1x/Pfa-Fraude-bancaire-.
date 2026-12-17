"""Retour a la page d'origine apres une reconnexion.

Recharger une page du dashboard ferme la session Streamlit : l'ecran de
reconnexion s'affiche. Il renvoyait vers l'accueil, quelle que soit la page
quittee — recharger `/IA_Metrics` obligeait a renaviguer a la main.

La page est desormais transmise a React en parametre `retour`. Ce parametre
vient de l'URL, donc de l'exterieur : les tests portent autant sur le chemin
nominal que sur son filtrage, car le recopier tel quel en ferait une
redirection ouverte emportant le jeton de remise de session.
"""

from __future__ import annotations

import re

import pytest

from utils.auth import REACT_URL, chemin_page, libelle_page, url_connexion_react


# ── Chemin URL d'une page ───────────────────────────────────


@pytest.mark.parametrize("page, attendu", [
    ("9_IA_Metrics", "/IA_Metrics"),
    ("2_Alertes", "/Alertes"),
    ("1_Transactions", "/Transactions"),
    ("8_Mes_Alertes", "/Mes_Alertes"),
    ("6_Supervision", "/Supervision"),
    ("app", "/"),
    (None, "/"),
    ("", "/"),
])
def test_chemin_page(page, attendu):
    """Streamlit sert `9_IA_Metrics.py` sur `/IA_Metrics` : prefixe retire."""
    assert chemin_page(page) == attendu


def test_chemin_de_toutes_les_pages_reelles():
    """Aucune page du projet ne doit produire un chemin inattendu."""
    from src.api.authz import ACCES_PAGES

    for page in ACCES_PAGES:
        chemin = chemin_page(page)
        assert chemin.startswith("/")
        assert not chemin[1:].startswith(tuple("0123456789"))


@pytest.mark.parametrize("page, attendu", [
    ("9_IA_Metrics", "IA Metrics"),
    ("7_Mes_Operations", "Mes Operations"),
    ("app", "Tableau de bord"),
    (None, "Tableau de bord"),
])
def test_libelle_page(page, attendu):
    assert libelle_page(page) == attendu


# ── URL de l'ecran de connexion ─────────────────────────────


def test_url_porte_la_page_de_retour():
    assert url_connexion_react("/IA_Metrics") == f"{REACT_URL}/?retour=/IA_Metrics"


@pytest.mark.parametrize("retour", ["/", "", None])
def test_url_sans_parametre_depuis_l_accueil(retour):
    """Pas de parametre inutile : depuis l'accueil, l'URL reste propre."""
    assert url_connexion_react(retour) == REACT_URL


def test_deconnexion_voulue_ne_ramene_pas_a_la_page_quittee():
    """Se deconnecter est un depart volontaire.

    Conserver le retour ferait atterrir sur l'ecran du precedent utilisateur
    le collegue qui se connecte ensuite sur le meme poste. La page n'est donc
    pas reportee : `_rediriger_vers_connexion` force le retour a la racine, ce
    qui revient a demander l'URL sans parametre.
    """
    assert url_connexion_react("/") == REACT_URL
    assert "retour" not in url_connexion_react("/")


# ── Filtrage du parametre `retour`, cote React ──────────────
#
# La regle est ecrite en JavaScript dans frontend/src/App.jsx. On la relit ici
# depuis le fichier, plutot que de la recopier : une divergence entre les deux
# serait invisible, et c'est une regle de securite.


def _motif_react() -> re.Pattern:
    from pathlib import Path

    source = (Path(__file__).resolve().parent.parent
              / "frontend" / "src" / "App.jsx").read_text()
    trouve = re.search(r"const PAGE_VALIDE = /(.+?)/;", source)
    assert trouve, "PAGE_VALIDE introuvable dans App.jsx"
    return re.compile(trouve.group(1))


def _retour_valide(brut: str | None) -> str:
    motif = _motif_react()
    return brut if brut and motif.fullmatch(brut) else "/"


@pytest.mark.parametrize("brut", [
    "/IA_Metrics", "/Alertes", "/Mes_Alertes", "/",
])
def test_retour_legitime_accepte(brut):
    assert _retour_valide(brut) == brut


@pytest.mark.parametrize("brut", [
    "//evil.com",            # URL protocol-relative
    "https://evil.com",
    "http://evil.com",
    "javascript:alert(1)",
    "/../../etc/passwd",
    "/IA_Metrics?x=1",       # parametre ajoute
    "/IA_Metrics#ancre",
    "/a/b",                  # chemin a plusieurs segments
    "\\\\evil.com",
    "",
    None,
])
def test_retour_hostile_retombe_sur_l_accueil(brut):
    """Aucune valeur exterieure ne doit pouvoir detourner la redirection.

    Le jeton de remise est ajoute a cette URL : une redirection ouverte le
    livrerait a un tiers.
    """
    assert _retour_valide(brut) == "/"


def test_tous_les_chemins_du_projet_passent_le_filtre_react():
    """Les deux cotes doivent s'accorder, sinon le retour est silencieusement perdu."""
    from src.api.authz import ACCES_PAGES

    for page in ACCES_PAGES:
        chemin = chemin_page(page)
        assert _retour_valide(chemin) == chemin, f"{page} rejete par React"
