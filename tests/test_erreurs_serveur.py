"""Une erreur serveur doit se presenter comme une erreur serveur.

Deux defauts sans rapport ont ete diagnostiques a cote cette semaine, parce que
tous deux se presentaient de la meme facon trompeuse :

- un mot de passe de plus de 72 octets sur `/api/auth/login` (section 34.3) ;
- la confirmation de reinitialisation, qui ecrivait dans une facade en lecture
  seule (section 35.1).

Dans les deux cas l'exception traversait `BaseHTTPMiddleware`, la connexion
etait reinitialisee, `fetch` echouait sans reponse HTTP, et le front affichait
« Le serveur ne repond pas » — alors que le serveur repondait, et venait
d'echouer. Le temps perdu l'a ete a chercher du cote du reseau.

Le gestionnaire global rend desormais un 500 en JSON. Ces tests tiennent ses
trois proprietes : il repond, il ne dit rien de trop, et sa reponse porte les
en-tetes sans lesquels le navigateur la masquerait.
"""

import logging

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.security import ALLOWED_ORIGINS, SECURITY_HEADERS

CHEMIN = "/essai-erreur-non-prevue"
MESSAGE_SECRET = "detail interne qui ne doit pas sortir"


# Hors schema : cette route d'epreuve est greffee sur l'application partagee par
# toute la suite, et elle apparaissait dans la documentation publique de l'API.
# C'est `test_toute_route_documentee_vit_sous_api` qui l'a signale.
@app.get(CHEMIN, include_in_schema=False)
async def _route_qui_echoue():
    raise RuntimeError(MESSAGE_SECRET)


def _appel(origine: str):
    """Appelle la route fautive, trace attendue tue.

    Sans gestionnaire de contexte, donc **sans declencher le cycle de vie** :
    `app` est partagee par toute la session de test, et la fermeture d'un second
    cycle remettait `_db` et `_service` a None — les tests des autres modules
    tombaient ensuite en erreur. La route eprouvee ici n'a besoin ni de la base
    ni du modele.
    """
    logging.disable(logging.CRITICAL)
    try:
        client = TestClient(app, base_url="http://localhost",
                            raise_server_exceptions=False)
        return client.get(CHEMIN, headers={"Origin": origine})
    finally:
        logging.disable(logging.NOTSET)


@pytest.fixture(scope="module")
def reponse():
    return _appel(ALLOWED_ORIGINS[0])


def test_une_exception_devient_un_500_et_non_une_coupure(reponse):
    """Le coeur du correctif : une reponse HTTP, pas une connexion fermee."""
    assert reponse.status_code == 500


def test_le_corps_est_du_json_exploitable_par_le_front(reponse):
    corps = reponse.json()
    assert "detail" in corps and "request_id" in corps


def test_le_corps_ne_revele_rien_de_l_erreur(reponse):
    """Type, trace et message n'apprendraient qu'a un attaquant. L'identifiant
    de requete suffit a retrouver la trace complete dans le journal."""
    assert MESSAGE_SECRET not in reponse.text
    assert "RuntimeError" not in reponse.text
    assert "Traceback" not in reponse.text


def test_la_reponse_porte_l_identifiant_de_requete(reponse):
    assert reponse.headers.get("x-request-id") == reponse.json()["request_id"]


@pytest.mark.parametrize("entete", sorted(SECURITY_HEADERS))
def test_la_reponse_porte_les_entetes_de_securite(reponse, entete):
    """Le gestionnaire est installe dans `ServerErrorMiddleware`, qui enveloppe
    toute la pile : la reponse ne repasse par aucun de nos intergiciels et
    n'heriterait d'aucun en-tete. Ils sont reposes a la main, donc verifies."""
    assert entete.lower() in {k.lower() for k in reponse.headers}


def test_la_reponse_porte_l_entete_cors(reponse):
    """Sans `Access-Control-Allow-Origin`, le navigateur masque le 500 derriere
    une erreur CORS trompeuse — le defaut de la section 13, qui reapparaitrait
    ici meme."""
    assert reponse.headers.get("access-control-allow-origin") == ALLOWED_ORIGINS[0]
    assert reponse.headers.get("access-control-allow-credentials") == "true"


def test_une_origine_inconnue_ne_recoit_pas_l_entete_cors():
    r = _appel("http://evil.example")
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_l_incident_est_journalise_dans_l_audit(reponse):
    """Une erreur serveur est un evenement de securite : elle doit laisser une
    trace reliable a la reponse rendue au client."""
    from src.api.security import audit_entries

    entrees = audit_entries(limit=50, action="erreur_serveur")
    assert entrees, "aucune entree d'audit pour l'erreur serveur"
    recentes = [e for e in entrees if CHEMIN in str(e.get("details"))]
    assert recentes, "l'incident n'est pas rattachable au chemin fautif"
    assert reponse.json()["request_id"] in str(recentes[0]["details"])
