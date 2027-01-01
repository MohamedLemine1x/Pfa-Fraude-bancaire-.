"""Apres une deconnexion, le retour se fait dans l'onglet courant.

L'ecran de sortie presentait `st.link_button`. Sa documentation est explicite :

    When clicked, a new tab will be opened to the specified URL. This will
    create a new session for the user if directed within the app.

L'utilisateur se retrouvait donc avec deux onglets : le nouveau sur React, et
l'ancien reste sur le dashboard. Ce dernier garde une session Streamlit --
connexion WebSocket et etat cote serveur -- tant qu'il n'est pas ferme a la
main. Se reconnecter y ajoutait une troisieme session.

Remplacer le bouton par une ancre brute ne suffisait pas, et l'utilisateur a
signale que l'onglet s'ouvrait toujours. Un clic reel, pilote dans un
navigateur, a montre pourquoi : le composant React qui rend les liens du
markdown impose

    target: cible || "_blank"

Une ancre sans cible recoit donc `_blank` au rendu, quoi qu'envoie le serveur.
Seule une cible explicite survit a ce `||`, d'ou `target="_self"`.

Ces tests portent sur le HTML emis par le serveur ; ils ne remplacent pas un
essai au navigateur. Le dernier surveille le comportement de Streamlit, pour
que son evolution se signale ici plutot qu'a l'usage.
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
    assert re.search(r'<a class="redir-bouton"[^>]* href="[^"]+"', html)


def test_l_ancre_porte_une_cible_explicite_vers_l_onglet_courant(monkeypatch):
    """Le point exact du correctif.

    Pas d'attribut `target` du tout, et Streamlit y met `_blank` lui-meme ;
    il faut donc le dire explicitement.
    """
    html = _rendu(monkeypatch=monkeypatch)
    ancre = re.search(r"<a class=\"redir-bouton\"[^>]*>", html)
    assert ancre, "ancre de retour introuvable"
    assert 'target="_self"' in ancre.group(0), (
        "sans cible explicite, Streamlit impose _blank et un onglet s'ouvre : "
        f"{ancre.group(0)}"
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
        'Pour quitter le dashboard, poser une ancre avec target="_self".'
    )


def test_streamlit_force_toujours_blank_sur_les_liens_du_markdown():
    """Sentinelle : le correctif n'existe que pour contourner ce defaut.

    Si une version future de Streamlit cessait d'imposer `_blank`, ce test
    tomberait et `target="_self"` deviendrait superflu -- bien plus utile a
    savoir qu'un echec silencieux dans l'autre sens.
    """
    import streamlit

    bundle = Path(streamlit.__file__).parent / "static" / "static" / "js"
    sources = list(bundle.glob("*.js")) if bundle.is_dir() else []
    if not sources:
        pytest.skip("bundle statique de Streamlit absent de cette installation")

    # Trois ecritures du meme defaut, relevees dans les bundles installes :
    # `target:x||"_blank"` (1.50), target:x||`_blank` (1.57) et
    # target:vide(x)?`_blank`:x (1.69). La derniere est ancree sur `title:`,
    # propre au composant des liens du markdown.
    forcage = re.compile(
        r'target:\w+\|\|["`]_blank["`]'
        r'|title:\w+,target:\w+\((\w+)\)\?["`]_blank["`]:\1\b'
    )
    assert any(
        forcage.search(f.read_text(encoding="utf-8", errors="ignore"))
        for f in sources
    ), (
        "Streamlit n'impose plus _blank aux liens du markdown : relire "
        "dashboard/utils/auth.py, target=\"_self\" n'est peut-etre plus utile."
    )
