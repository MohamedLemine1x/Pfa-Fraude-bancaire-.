"""Lance l'API sur un socket joignable par IPv4 **et** par IPv6.

`uvicorn --host ::` ne suffit pas. Un socket `AF_INET6` lie a `::` est bi-pile
par defaut sur cette machine -- les deux familles repondent, c'est verifie --
mais `asyncio.create_server`, qu'uvicorn appelle, pose `IPV6_V6ONLY` sur le
sien. L'API n'ecoutait donc qu'en IPv6 : `http://127.0.0.1:8010` refusait la
connexion, alors que `net.inet6.ip6.v6only` vaut 0.

Cela ne cassait rien ici, le serveur Vite etant lui aussi IPv6 seulement : les
deux bouts etaient coherents par accident. Mais sur une machine ou `localhost`
se resout d'abord en `127.0.0.1` -- ce qui arrive sous Windows selon la
configuration -- l'API serait injoignable, avec pour symptome le « Failed to
fetch » de la section 32.

Ce lanceur cree le socket lui-meme, en bi-pile, et le confie a uvicorn.

    python -m src.run_api              # port 8010
    python -m src.run_api --port 8020

Les variables de `.env` doivent etre chargees au prealable :

    set -a && . ./.env && set +a
"""

from __future__ import annotations

import argparse
import logging
import socket
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

log = logging.getLogger(__name__)

PORT_DEFAUT = 8010
BACKLOG = 2048


def creer_sockets(port: int = PORT_DEFAUT, backlog: int = BACKLOG) -> list:
    """Un socket d'ecoute par famille joignable, le moins possible.

    Un seul socket bi-pile quand la plateforme le permet. Sinon deux, un par
    famille : c'est le cas de certains systemes ou `IPV6_V6ONLY` est force a 1
    et ne peut pas etre remis a 0.
    """
    if socket.has_dualstack_ipv6():
        s = socket.create_server(
            ("::", port),
            family=socket.AF_INET6,
            dualstack_ipv6=True,
            backlog=backlog,
            reuse_port=False,
        )
        log.info("Ecoute bi-pile sur le port %d (IPv4 et IPv6)", port)
        return [s]

    sockets = []
    for famille, adresse in ((socket.AF_INET6, "::"), (socket.AF_INET, "0.0.0.0")):
        s = socket.create_server(
            (adresse, port), family=famille, backlog=backlog, reuse_port=False
        )
        sockets.append(s)
    log.warning(
        "Pile bi-pile indisponible : deux sockets ouverts sur le port %d", port
    )
    return sockets


def main(argv: list | None = None) -> None:
    import uvicorn

    from src.logging_config import setup_logging

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=PORT_DEFAUT)
    parser.add_argument("--log-level", default="info")
    args = parser.parse_args(argv)

    setup_logging()
    sockets = creer_sockets(args.port)

    # L'application est importee tardivement : la liaison du socket doit
    # echouer avant le chargement du modele si le port est deja pris.
    from src.api.main import app

    serveur = uvicorn.Server(
        uvicorn.Config(app, log_level=args.log_level, access_log=True)
    )
    try:
        serveur.run(sockets=sockets)
    finally:
        for s in sockets:
            s.close()


if __name__ == "__main__":
    main()
