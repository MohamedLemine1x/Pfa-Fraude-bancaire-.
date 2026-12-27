"""Apres une deconnexion, le retour se fait dans l'onglet courant.

L'ecran de sortie presentait `st.link_button`. Sa documentation est explicite :

    When clicked, a new tab will be opened to the specified URL. This will
    create a new session for the user if directed within the app.

L'utilisateur se retrouvait donc avec deux onglets : le nouveau sur React, et
l'ancien reste sur le dashboard. Ce dernier garde une session Streamlit --
connexion WebSocket et etat cote serveur -- tant qu'il n'est pas ferme a la
main. Se reconnecter y ajoutait une troisieme session.

Ces tests portent sur le HTML rendu. Ils ne remplacent pas un essai au
navigateur, mais ils tiennent la propriete qui a ete verifiee une fois dans
l'assainisseur de Streamlit : une ancre brute, sans attribut `target`, navigue
dans l'onglet courant, Streamlit ne reecrivant que les liens portant son
marqueur interne `data-temp-href-target`.
"""

import re
from pathlib import Path

import pytest

SOURCE = Path("dashboard/utils/auth.py").read_text(encoding="utf-8")


def _rendu(page=None, sortie_voulue=True, monkeypatch=None):
    """Capture le HTML emis par l'ecran de redirection."""
    import streamlit as st

    from dashboard.utils import auth

    emis = []
    monkeypatch.setattr(st, "markdown", lambda corps, **kw: emis.append(corps))
    monkeypatch.setattr(st, "columns", lambda *a, **k: (_Vide(), _Vide(), _Vide()))
    monkeypatch.setattr(auth.st, "session_state", {auth._K_SORTIE: sortie_voulue})
    auth._rediriger_vers_connexion(page)
    return "\n".join(emis)


class _Vide:
    """Colonne Streamlit factice : seul le contexte est utilise."""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_le_retour_est_une_ancre_et_non_un_link_button(monkeypatch):
    html = _rendu(monkeypatch=monkeypatch)
    assert "redir-bouton" in html, "le bouton de retour n'est pas rendu"
    assert re.search(r'<a class="redir-bouton" href="[^"]+"', html)


def test_l_ancre_ne_porte_aucune_cible(monkeypatch):
    """Le point exact du correctif : sans `target`, la navigation reste ici."""
    html = _rendu(monkeypatch=monkeypatch)
    ancre = re.search(r"<a class=\"redir-bouton\"[^>]*>", html)
    assert ancre, "ancre de retour introuvable"
    assert "target=" not in ancre.group(0), (
        f"l'ancre porte une cible, un nouvel onglet s'ouvrira : {ancre.group(0)}"
    )


def test_l_ancre_pointe_vers_le_front(monkeypatch):
    from dashboard.utils import auth

    html = _rendu(monkeypatch=monkeypatch)
    assert auth.REACT_URL in html


def test_l_url_est_echappee_dans_l_attribut(monkeypatch):
    """Interpoler une URL dans un attribut sans l'echapper est une mauvaise
    habitude meme quand la valeur vient de notre propre configuration."""
    assert "escape(url_connexion" in SOURCE


def test_le_dashboard_n_utilise_plus_link_button_pour_sortir():
    """Garde-fou : tout `st.link_button` reintroduirait un onglet orphelin."""
    fichiers = list(Path("dashboard").rglob("*.py"))
    fautifs = [
        f"{f}:{i}" for f in fichiers
        for i, l in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
        if "st.link_button" in l and not l.lstrip().startswith("#")
    ]
    assert not fautifs, (
        f"st.link_button ouvre toujours un nouvel onglet : {fautifs}. "
        "Pour quitter le dashboard, poser une ancre sans `target`."
    )


@pytest.mark.parametrize("marqueur", ["data-temp-href-target"])
def test_le_marqueur_de_reecriture_de_streamlit_est_documente(marqueur):
    """Si Streamlit changeait ce marqueur, le raisonnement serait a refaire.

    Le nommer dans le code donne au prochain lecteur de quoi le re-verifier
    plutot que de le croire sur parole.
    """
    assert marqueur in SOURCE
