"""Renouvellement du jeton d'acces par le dashboard (TODO 2) et CSRF.

Les appels HTTP sont simules : on verifie la logique (rejeu unique apres un
401, deconnexion si le renouvellement echoue, en-tete CSRF sur les ecritures)
sans serveur.
"""

import pytest

import utils.auth as auth
import utils.data_provider as dp


class _Reponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


@pytest.fixture
def contexte(monkeypatch):
    etat = {"jeton": "ancien"}
    monkeypatch.setattr(dp, "_contexte", lambda: ("analyst", "", etat["jeton"]))

    def renouveler():
        etat["jeton"] = "nouveau"
        etat["renouvellements"] = etat.get("renouvellements", 0) + 1
        return "nouveau"

    monkeypatch.setattr(auth, "refresh_api_token", renouveler)
    return etat


def test_401_renouvelle_puis_rejoue_une_fois(contexte):
    jetons_vus = []

    def appel(role, compte, jeton):
        jetons_vus.append(jeton)
        if jeton == "ancien":
            raise dp.JetonExpire("/alerts")
        return "ok"

    assert dp._avec_renouvellement(appel) == "ok"
    assert jetons_vus == ["ancien", "nouveau"]
    assert contexte["renouvellements"] == 1


def test_pas_de_renouvellement_sans_401(contexte):
    assert dp._avec_renouvellement(lambda r, c, j: j) == "ancien"
    assert "renouvellements" not in contexte


def test_echec_du_renouvellement_deconnecte(monkeypatch, contexte):
    monkeypatch.setattr(auth, "refresh_api_token", lambda: "")

    class Deconnecte(Exception):
        pass

    def logout(message):
        raise Deconnecte(message)

    monkeypatch.setattr(auth, "logout", logout)

    def appel(role, compte, jeton):
        raise dp.JetonExpire("/alerts")

    with pytest.raises(Deconnecte, match="expire"):
        dp._avec_renouvellement(appel)


def test_rejeu_unique_si_le_nouveau_jeton_est_aussi_refuse(contexte):
    """Pas de boucle : un second 401 remonte a l'appelant."""
    def appel(role, compte, jeton):
        raise dp.JetonExpire("/alerts")

    with pytest.raises(dp.JetonExpire):
        dp._avec_renouvellement(appel)
    assert contexte["renouvellements"] == 1


def test_appel_signale_un_401(monkeypatch):
    monkeypatch.setattr(dp.requests, "get", lambda *a, **k: _Reponse(401))
    with pytest.raises(dp.JetonExpire):
        dp._appel("/alerts", "jeton")


def test_ecriture_porte_le_jeton_csrf(monkeypatch):
    class SessionFactice:
        def __init__(self):
            self.headers = {}

        def get(self, url, timeout):
            assert url.endswith("/api/csrf-token")
            return _Reponse(200, {"csrf_token": "csrf-123"})

    monkeypatch.setattr(dp.requests, "Session", SessionFactice)
    assert dp._ecriture_csrf().headers["X-CSRF-Token"] == "csrf-123"


def test_update_alert_renouvelle_sur_401(monkeypatch, contexte):
    envois = []

    class SessionFactice:
        def patch(self, url, json, headers, timeout):
            envois.append(headers["Authorization"])
            code = 401 if headers["Authorization"] == "Bearer ancien" else 200
            return _Reponse(code)

    monkeypatch.setattr(dp, "_ecriture_csrf", SessionFactice)
    assert dp.update_alert("ALT-1", {"client_response": "contestee"}) is True
    assert envois == ["Bearer ancien", "Bearer nouveau"]


def test_update_alert_signale_un_refus(monkeypatch, contexte):
    class SessionFactice:
        def patch(self, url, json, headers, timeout):
            return _Reponse(403)

    monkeypatch.setattr(dp, "_ecriture_csrf", SessionFactice)
    assert dp.update_alert("ALT-1", {"status": "CONFIRME"}) is False


# ── Motif d'un refus de l'API ────────────────────────────────
def test_modifier_alerte_rend_le_motif_du_refus(monkeypatch, contexte):
    """La page Alertes n'affichait que \"refusee par l'API\", sans dire pourquoi."""
    motif = "Ce dossier est conteste par son titulaire : sa cloture revient au responsable."

    class SessionFactice:
        def patch(self, url, json, headers, timeout):
            return _Reponse(403, {"detail": motif})

    monkeypatch.setattr(dp, "_ecriture_csrf", SessionFactice)
    assert dp.modifier_alerte("ALT-1", {"status": "CONFIRME"}) == (False, motif)


def test_motif_d_une_erreur_de_validation():
    """Un 422 porte une liste d'erreurs : elle devient une phrase lisible."""
    r = _Reponse(422, {"detail": [{"msg": "Value error, statut inconnu : 'XYZ'"}]})
    assert "statut inconnu" in dp._motif_refus(r)
    assert dp._motif_refus(_Reponse(500)) == "code 500"
