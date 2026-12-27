"""Remise du code de reinitialisation par courriel (section 36).

Aucun serveur SMTP n'est contacte : le transport est un double qui enregistre
ce qu'on lui confie. C'est ce qui permet de verifier le contenu du message, le
repli quand la messagerie est inactive, et le fait qu'un echec d'envoi ne soit
jamais rendu au demandeur.
"""

from __future__ import annotations

import smtplib

import pytest

from src.api import courriel as C


class TransportFactice:
    """Tient le role d'une session SMTP, sans reseau."""

    def __init__(self, echec: Exception | None = None) -> None:
        self.echec = echec
        self.messages: list = []
        self.identifiants: tuple | None = None
        self.ferme = False

    def __call__(self, cfg):
        if self.echec:
            raise self.echec
        return self

    def login(self, utilisateur, mot_de_passe):
        self.identifiants = (utilisateur, mot_de_passe)

    def send_message(self, message):
        self.messages.append(message)

    def quit(self):
        self.ferme = True


def texte_de(msg) -> str:
    """La partie texte seul du message."""
    return msg.get_body(preferencelist=("plain",)).get_content()


def html_de(msg) -> str:
    """La partie mise en page."""
    return msg.get_body(preferencelist=("html",)).get_content()


def config(**surcharges) -> C.Configuration:
    env = {
        "FRAUDSCORE_SMTP_HOTE": "smtp.example.com",
        "FRAUDSCORE_SMTP_PORT": "587",
        "FRAUDSCORE_SMTP_UTILISATEUR": "expediteur@example.com",
        "FRAUDSCORE_SMTP_MDP": "secret",
        "FRAUDSCORE_SMTP_EXPEDITEUR": "FraudGuard <expediteur@example.com>",
    }
    env.update(surcharges)
    return C.Configuration({k: v for k, v in env.items() if v is not None})


# ── Configuration ───────────────────────────────────────────

def test_la_messagerie_est_inactive_sans_hote():
    """Sans hote declare, rien n'est tente : l'appelant doit pouvoir replier."""
    assert not config(FRAUDSCORE_SMTP_HOTE=None).active


def test_l_identifiant_sert_d_expediteur_par_defaut():
    cfg = config(FRAUDSCORE_SMTP_EXPEDITEUR=None)
    assert cfg.expediteur == "expediteur@example.com"
    assert cfg.active


def test_l_authentification_est_facultative():
    """Un relais local sans identifiants reste utilisable."""
    cfg = config(FRAUDSCORE_SMTP_UTILISATEUR=None, FRAUDSCORE_SMTP_MDP=None,
                 FRAUDSCORE_SMTP_EXPEDITEUR="FraudGuard <no-reply@example.com>")
    assert cfg.active

    transport = TransportFactice()
    envoi = C.Messagerie(cfg, transport).envoyer_code(
        "client@example.com", "123456", 10)

    assert envoi.envoye
    assert transport.identifiants is None, "aucun login ne doit etre tente"


def test_les_guillemets_residuels_de_l_expediteur_sont_retires():
    """`.env` est source par le shell, pour qui `<` et `>` sont des
    redirections : l'expediteur doit y etre entre guillemets. Un chargeur qui
    ne les retire pas -- un fichier d'environnement Docker -- les laisserait
    arriver dans l'en-tete `From`, qui serait malforme."""
    cfg = config(FRAUDSCORE_SMTP_EXPEDITEUR='"FraudGuard <a@b.fr>"')
    assert cfg.expediteur == "FraudGuard <a@b.fr>"

    cfg = config(FRAUDSCORE_SMTP_EXPEDITEUR="'FraudGuard <a@b.fr>'")
    assert cfg.expediteur == "FraudGuard <a@b.fr>"


def test_un_expediteur_sans_guillemets_est_laisse_tel_quel():
    cfg = config(FRAUDSCORE_SMTP_EXPEDITEUR="FraudGuard <a@b.fr>")
    assert cfg.expediteur == "FraudGuard <a@b.fr>"


# ── Forme de l'adresse ──────────────────────────────────────

@pytest.mark.parametrize("adresse", [
    "client@example.com",
    "prenom.nom+etiquette@sous.domaine.fr",
])
def test_adresses_acceptees(adresse):
    assert C.adresse_plausible(adresse)


@pytest.mark.parametrize("adresse", [
    "", "   ", "sans-arobase.com", "deux@@example.com", "pas-de-point@domaine",
    "espace dans@example.com", "a@.example.com",
    # Un saut de ligne dans l'adresse permettrait d'ajouter des en-teted au
    # message : un Bcc vers un tiers, par exemple.
    "client@example.com\r\nBcc: voleur@example.com",
])
def test_adresses_refusees(adresse):
    assert not C.adresse_plausible(adresse)


# ── Contenu du message ──────────────────────────────────────

def test_le_message_porte_le_code_et_sa_duree():
    msg = C.composer("428193", "client@example.com", "FraudGuard <a@b.fr>", 10)

    assert "428193" in msg["Subject"]
    # Les deux versions portent le code : le client n'en affiche qu'une.
    for corps in (texte_de(msg), html_de(msg)):
        assert "428193" in corps
        assert "10 minutes" in corps
    assert msg["To"] == "client@example.com"
    assert msg["Auto-Submitted"] == "auto-generated"


def test_le_message_ne_porte_ni_lien_ni_nom_de_compte():
    """Rien a cliquer, donc rien a imiter dans un courriel contrefait."""
    msg = C.composer("428193", "client@example.com", "a@b.fr", 10)

    texte = texte_de(msg)
    assert "http" not in texte
    assert "client" not in texte.lower()

    # Dans le HTML, `http-equiv` et les DTD ne comptent pas : on cherche une
    # URL cliquable, c'est-a-dire une ancre ou un schema suivi de `//`.
    html = html_de(msg)
    assert "<a " not in html and "href" not in html
    assert "http://" not in html and "https://" not in html


# ── Mise en page ────────────────────────────────────────────

def test_le_message_porte_les_deux_versions_dans_le_bon_ordre():
    """`multipart/alternative` : le client affiche la **derniere** version
    qu'il sait rendre. Le texte seul doit donc venir en premier, sans quoi
    c'est lui qui s'afficherait partout."""
    msg = C.composer("428193", "client@example.com", "a@b.fr", 10)

    assert msg.get_content_type() == "multipart/alternative"
    assert [p.get_content_type() for p in msg.iter_parts()] == \
        ["text/plain", "text/html"]


def test_les_accents_survivent_a_l_encodage_reseau():
    """Le message est reconstruit depuis les octets qui partent reellement :
    un charset mal pose ne se verrait pas autrement qu'a la lecture."""
    import email
    import email.policy

    msg = C.composer("428193", "client@example.com", "a@b.fr", 10)
    relu = email.message_from_bytes(msg.as_bytes(), policy=email.policy.default)

    assert "réinitialisation" in relu["Subject"]
    assert "demandé à réinitialiser" in texte_de(relu)
    assert "téléphone" in texte_de(relu)
    assert "vérification" in html_de(relu)


def test_le_html_ne_charge_aucune_ressource_distante():
    """Les clients les bloquent, et une image appelee a l'ouverture
    signalerait au serveur que le message a ete lu."""
    html = html_de(C.composer("428193", "c@example.com", "a@b.fr", 10))

    for interdit in ("<img", "<script", "<iframe", "background-image",
                     "url(", "@import", "<link"):
        assert interdit not in html, f"{interdit} charge une ressource"


def test_le_html_porte_ses_styles_en_ligne():
    """Gmail retire la balise `<style>` dans plusieurs de ses interfaces ; un
    style en ligne, lui, survit partout."""
    html = html_de(C.composer("428193", "c@example.com", "a@b.fr", 10))

    assert "<style" not in html
    assert html.count("style=") > 10


def test_le_html_annonce_un_fond_clair():
    """Sans cette declaration, plusieurs clients inversent eux-memes les
    couleurs en mode sombre, ce qui salit la palette chaude du theme."""
    html = html_de(C.composer("428193", "c@example.com", "a@b.fr", 10))

    assert 'name="color-scheme" content="light"' in html
    assert 'name="supported-color-schemes" content="light"' in html


def test_le_code_est_echappe_dans_le_html():
    """Le code vient de `secrets.randbelow`, donc il est toujours numerique.
    L'echappement protege d'un appel futur qui le prendrait ailleurs."""
    html = html_de(C.composer("<script>x</script>", "c@example.com",
                              "a@b.fr", 10))

    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_le_texte_seul_reste_complet():
    """Il n'est pas un residu : c'est la version de recours, et elle doit
    pouvoir etre lue seule."""
    texte = texte_de(C.composer("428193", "c@example.com", "a@b.fr", 10))

    assert "428193" in texte
    assert "10 minutes" in texte
    assert "une seule fois" in texte or "ne sert qu'une fois" in texte
    assert "Personne ne vous demandera jamais" in texte


# ── Envoi ───────────────────────────────────────────────────

def test_l_envoi_transmet_le_message_et_ferme_la_session():
    transport = TransportFactice()
    envoi = C.Messagerie(config(), transport).envoyer_code(
        "client@example.com", "428193", 10)

    assert envoi.envoye
    assert len(transport.messages) == 1
    assert "428193" in texte_de(transport.messages[0])
    assert transport.identifiants == ("expediteur@example.com", "secret")
    assert transport.ferme, "la session doit etre refermee"


def test_une_adresse_absente_n_est_pas_un_envoi():
    transport = TransportFactice()
    envoi = C.Messagerie(config(), transport).envoyer_code("", "428193", 10)

    assert not envoi.envoye
    assert transport.messages == []


def test_la_messagerie_inactive_ne_tente_rien():
    transport = TransportFactice()
    messagerie = C.Messagerie(config(FRAUDSCORE_SMTP_HOTE=None), transport)
    envoi = messagerie.envoyer_code("client@example.com", "428193", 10)

    assert not envoi.envoye
    assert "non configuree" in envoi.motif
    assert transport.messages == []


@pytest.mark.parametrize("panne, attendu", [
    (smtplib.SMTPAuthenticationError(535, b"bad"), "authentification"),
    (smtplib.SMTPServerDisconnected("coupure"), "SMTPServerDisconnected"),
    (OSError("hote injoignable"), "OSError"),
])
def test_une_panne_d_envoi_est_rendue_et_non_levee(panne, attendu):
    """L'appelant est une tache de fond : une exception y passerait inapercue."""
    messagerie = C.Messagerie(config(), TransportFactice(echec=panne))
    envoi = messagerie.envoyer_code("client@example.com", "428193", 10)

    assert not envoi.envoye
    assert attendu in envoi.motif


def test_la_session_est_refermee_meme_si_l_envoi_echoue():
    transport = TransportFactice()

    def send_message(_message):
        raise smtplib.SMTPRecipientsRefused({})

    transport.send_message = send_message
    envoi = C.Messagerie(config(), transport).envoyer_code(
        "client@example.com", "428193", 10)

    assert not envoi.envoye
    assert transport.ferme, "une session laissee ouverte fuit un descripteur"


# ── Redirection de demonstration ────────────────────────────
#
# `FRAUDSCORE_EMAIL_REDIRECTION` detourne tous les codes vers une seule boite.
# C'est un dispositif de demonstration : les tests verifient qu'il l'emporte en
# toutes circonstances, mais aussi qu'il s'annonce et qu'une valeur malformee ne
# fait pas echouer les envois en silence.

def test_la_redirection_l_emporte_sur_l_adresse_du_compte():
    transport = TransportFactice()
    cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")
    messagerie = C.Messagerie(cfg, transport)

    envoi = messagerie.envoyer_code("client@example.com", "428193", 10)

    assert envoi.envoye
    assert transport.messages[0]["To"] == "boite@example.com"
    assert "redirige" in envoi.motif


def test_la_redirection_vaut_meme_sans_adresse_de_compte():
    """Sinon « tous les codes » n'en serait pas tout a fait un : un compte sans
    adresse enverrait encore son code dans le terminal."""
    transport = TransportFactice()
    cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")

    envoi = C.Messagerie(cfg, transport).envoyer_code("", "428193", 10)

    assert envoi.envoye
    assert transport.messages[0]["To"] == "boite@example.com"


def test_la_redirection_ne_peut_pas_etre_contournee_par_l_appelant():
    """Elle est appliquee dans l'envoi, pas seulement chez l'appelant."""
    transport = TransportFactice()
    cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")
    messagerie = C.Messagerie(cfg, transport)

    # Un appelant qui ignore `destination()` et passe directement une adresse.
    messagerie.envoyer_code("ailleurs@example.com", "428193", 10)

    assert transport.messages[0]["To"] == "boite@example.com"


def test_sans_redirection_l_adresse_du_compte_est_conservee():
    cfg = config()
    assert not cfg.redirection
    assert C.Messagerie(cfg).destination("client@example.com") == \
        "client@example.com"


def test_une_redirection_malformee_est_ignoree_et_non_fatale(caplog):
    """Elle ferait echouer tous les envois au lieu de les laisser suivre
    l'adresse du compte : on la refuse, bruyamment."""
    import logging

    with caplog.at_level(logging.ERROR, logger=C.__name__):
        cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="pas-une-adresse")

    assert cfg.redirection == ""
    assert "ignore" in caplog.text
    # L'adresse du compte reprend ses droits.
    assert C.Messagerie(cfg).destination("client@example.com") == \
        "client@example.com"


def test_la_redirection_s_annonce_au_demarrage(caplog):
    import logging

    with caplog.at_level(logging.WARNING, logger=C.__name__):
        config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")

    assert "TOUS les codes" in caplog.text
    assert "deploiement reel" in caplog.text


def test_la_redirection_est_rappelee_a_chaque_envoi(caplog):
    """Un serveur qui tourne depuis des jours a fait defiler son message
    d'amorcage depuis longtemps."""
    import logging

    cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")
    messagerie = C.Messagerie(cfg, TransportFactice())

    with caplog.at_level(logging.WARNING, logger=C.__name__):
        messagerie.envoyer_code("client@example.com", "428193", 10)

    assert "redirige" in caplog.text.lower()


# ── Enregistrement de l'adresse ─────────────────────────────

def test_une_adresse_malformee_est_refusee_a_l_enregistrement(monkeypatch):
    """Le controle de forme vaut aussi a l'ecriture : une adresse invalide
    enregistree ne se verrait qu'au premier echec d'envoi, silencieux."""
    from src.api import security

    pose = {}

    def set_email(username, email):
        pose[username] = email
        return True

    monkeypatch.setattr(security._users, "set_email", set_email)

    assert not security.set_user_email("client", "pas-une-adresse")
    assert pose == {}, "rien ne doit etre ecrit"

    assert security.set_user_email("client", "ok@example.com")
    assert pose == {"client": "ok@example.com"}


def test_une_adresse_vide_est_acceptee_et_retire_la_remise(monkeypatch):
    """Retirer l'adresse est une operation legitime : le code retombe alors
    dans le terminal."""
    from src.api import security

    pose = {}

    def set_email(username, email):
        pose[username] = email
        return True

    monkeypatch.setattr(security._users, "set_email", set_email)

    assert security.set_user_email("client", "")
    assert pose == {"client": ""}


# ── Bout en bout : la route remet bien le code ───────────────
#
# Ces deux tests traversent la vraie route, avec le vrai service de
# reinitialisation et le vrai registre. Seul le transport SMTP est double : rien
# ne sort de la machine. La **confirmation** n'est volontairement pas appelee,
# car elle changerait pour de bon le mot de passe du compte `client` du depot ;
# elle est eprouvee sur un registre factice dans `test_reset_mdp.py`.

def _attendre_message(transport, limite=2.0):
    """La route envoie en tache de fond : le message suit la reponse."""
    import time as _t
    debut = _t.monotonic()
    while not transport.messages and _t.monotonic() - debut < limite:
        _t.sleep(0.02)
    return transport.messages


# Les comptes que ces tests sollicitent. Leurs compteurs de verrouillage sont
# remis a zero avant et apres : ils vivent en base, donc ils survivent au
# processus de test. Sans cela, la suite rejouee quelques fois de suite finissait
# par repondre 429 -- ce qui a ete constate, et n'etait pas un defaut du code
# mais de l'isolation de ces tests.
_COMPTES_SOLLICITES = ("client", "fantome")


def _reinitialiser_les_compteurs():
    from src.api.security import clear_reset_attempts
    for ip in ("testclient", "127.0.0.1", "unknown"):
        for compte in _COMPTES_SOLLICITES:
            clear_reset_attempts(ip, compte)


@pytest.fixture
def service_de_reinitialisation_neuf(monkeypatch):
    """Un service sans demande en attente, et sans ecriture possible.

    Deux raisons. Le delai entre deux demandes (60 s) ferait echouer ces tests
    selon l'ordre d'execution et selon ce qu'une execution precedente a laisse.
    Et `enregistrer` est un leurre : ces tests n'appellent jamais la
    confirmation, mais un service branche sur `set_user_password` pourrait, en
    cas d'erreur de maintenance, changer pour de bon le mot de passe du compte
    `client` du depot.
    """
    from src.api import main, security
    from src.api.reset_mdp import ServiceReinitialisation

    _reinitialiser_les_compteurs()
    monkeypatch.setattr(main, "_reset", ServiceReinitialisation(
        registre=security._USERS, enregistrer=lambda *_: True))
    yield
    _reinitialiser_les_compteurs()


@pytest.fixture
def messagerie_doublee(monkeypatch, service_de_reinitialisation_neuf):
    """Remplace le transport de l'application et rend l'adresse du compte.

    L'adresse posee sur le compte `client` est remise a sa valeur initiale a la
    sortie : la suite ne laisse aucune trace dans le registre.
    """
    from src.api import main, security

    transport = TransportFactice()
    monkeypatch.setattr(main, "_messagerie", C.Messagerie(config(), transport))

    initiale = security.get_user_email("client")
    security.set_user_email("client", "client.test@example.com")
    try:
        yield transport
    finally:
        security.set_user_email("client", initiale)


def test_la_route_remet_le_code_a_l_adresse_du_compte(api, messagerie_doublee):
    reponse = api.post("/api/auth/reset/request", json={"username": "client"})
    assert reponse.status_code == 200

    messages = _attendre_message(messagerie_doublee)
    assert len(messages) == 1, "le code doit partir a l'adresse enregistree"
    assert messages[0]["To"] == "client.test@example.com"

    # Le code du message est celui que la confirmation attend : six chiffres,
    # presents a la fois dans l'objet et dans le corps.
    import re
    code = re.search(r"\b(\d{6})\b", messages[0]["Subject"]).group(1)
    assert code in texte_de(messages[0])
    assert code in html_de(messages[0])


def test_la_reponse_ne_dit_pas_si_un_courriel_est_parti(api, messagerie_doublee):
    """Meme texte pour un compte inconnu que pour un client servi : sinon la
    page devient un annuaire des comptes."""
    servi = api.post("/api/auth/reset/request", json={"username": "client"})
    inconnu = api.post("/api/auth/reset/request", json={"username": "fantome"})

    assert servi.status_code == inconnu.status_code == 200
    assert servi.json()["message"] == inconnu.json()["message"]
    assert "fantome" not in inconnu.text

    # Et aucun message n'a ete compose pour le compte inconnu.
    assert all(m["To"] == "client.test@example.com"
               for m in messagerie_doublee.messages)


def test_la_route_redirige_meme_un_compte_sans_adresse(
        api, monkeypatch, service_de_reinitialisation_neuf):
    """Le scenario reel de la mise en service : la redirection est posee avant
    qu'aucune adresse ne soit enregistree sur les comptes."""
    from src.api import main, security

    transport = TransportFactice()
    cfg = config(FRAUDSCORE_EMAIL_REDIRECTION="boite@example.com")
    monkeypatch.setattr(main, "_messagerie", C.Messagerie(cfg, transport))

    initiale = security.get_user_email("client")
    security.set_user_email("client", "")
    try:
        reponse = api.post("/api/auth/reset/request", json={"username": "client"})
        assert reponse.status_code == 200

        messages = _attendre_message(transport)
        assert len(messages) == 1, "la redirection doit suppleer l'adresse absente"
        assert messages[0]["To"] == "boite@example.com"
    finally:
        security.set_user_email("client", initiale)
