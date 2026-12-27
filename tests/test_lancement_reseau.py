"""Le socket d'ecoute de l'API accepte les deux familles d'adresses.

`uvicorn --host ::` paraissait suffire. Il ne suffisait pas : un socket
`AF_INET6` lie a `::` est bi-pile par defaut, mais `asyncio.create_server`
pose `IPV6_V6ONLY` sur le sien, et `http://127.0.0.1:8010` refusait la
connexion. Rien ne cassait ici -- Vite etant lui aussi IPv6 seulement, les
deux bouts etaient coherents par accident -- mais sur une machine ou
`localhost` se resout d'abord en `127.0.0.1`, l'API eut ete injoignable.

Ces tests ouvrent de vrais sockets sur un port attribue par le systeme et s'y
connectent par les deux familles. Un test qui se contenterait de relire une
option de socket ne prouverait pas la joignabilite.
"""

import socket
import threading

import pytest

from src.run_api import creer_sockets


@pytest.fixture
def ecoute():
    """Sockets d'ecoute sur un port libre, fermes a la sortie."""
    sockets = creer_sockets(0)
    try:
        yield sockets
    finally:
        for s in sockets:
            s.close()


def _servir(sockets, essais):
    """Accepte `essais` connexions et repond un octet, puis s'arrete."""
    def boucle(s):
        for _ in range(essais):
            try:
                conn, _ = s.accept()
                conn.sendall(b"1")
                conn.close()
            except OSError:
                return

    fils = [threading.Thread(target=boucle, args=(s,), daemon=True) for s in sockets]
    for f in fils:
        f.start()
    return fils


def _joignable(famille, adresse, port) -> bool:
    with socket.socket(famille, socket.SOCK_STREAM) as c:
        c.settimeout(5)
        try:
            c.connect((adresse, port))
            return c.recv(1) == b"1"
        except OSError:
            return False


def test_le_socket_ecoute_bien_quelque_part(ecoute):
    assert ecoute, "aucun socket d'ecoute cree"
    for s in ecoute:
        assert s.getsockname()[1] != 0


def test_la_boucle_locale_ipv6_est_joignable(ecoute):
    """La page servie par Vite appelle `localhost`, qui se resout en `::1`."""
    port = ecoute[0].getsockname()[1]
    _servir(ecoute, 1)
    assert _joignable(socket.AF_INET6, "::1", port)


def test_la_boucle_locale_ipv4_est_joignable(ecoute):
    """Le defaut corrige : cette connexion etait refusee avec `--host ::`."""
    port = ecoute[0].getsockname()[1]
    _servir(ecoute, 1)
    assert _joignable(socket.AF_INET, "127.0.0.1", port)


def test_les_deux_familles_partagent_le_meme_port(ecoute):
    """Sans quoi le front et un client IPv4 ne parleraient pas au meme service."""
    port = ecoute[0].getsockname()[1]
    assert all(s.getsockname()[1] == port for s in ecoute)
    _servir(ecoute, 2)
    assert _joignable(socket.AF_INET6, "::1", port)
    assert _joignable(socket.AF_INET, "127.0.0.1", port)


def test_le_socket_bi_pile_n_est_pas_restreint_a_ipv6(ecoute):
    """L'option meme que `asyncio.create_server` posait a 1."""
    if not socket.has_dualstack_ipv6():
        pytest.skip("plateforme sans socket bi-pile : deux sockets sont ouverts")
    assert len(ecoute) == 1, "un seul socket suffit quand la pile est bi-pile"
    v6only = ecoute[0].getsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY)
    assert v6only == 0, "le socket refuserait toute adresse IPv4"


def test_un_port_occupe_echoue_franchement(ecoute):
    """Mieux vaut une erreur au lancement qu'un service a moitie joignable."""
    port = ecoute[0].getsockname()[1]
    with pytest.raises(OSError):
        creer_sockets(port)
