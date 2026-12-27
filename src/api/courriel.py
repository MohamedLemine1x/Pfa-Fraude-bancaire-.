"""Remise du code de reinitialisation par courriel.

C'etait la seule piece absente de la procedure de reinitialisation : le code
etait correct, a usage unique, plafonne en essais et perissable, mais il
n'etait remis que dans le terminal du serveur (section 28). Un client qui n'a
pas acces a ce terminal -- c'est-a-dire tout client -- ne pouvait donc pas s'en
servir.

Le module ne connait ni FastAPI, ni le registre, ni la route : il recoit une
adresse et un code, et rend un `Envoi` qui dit ce qui s'est passe. Il se teste
donc sans serveur et sans serveur SMTP, en lui passant un transport factice.

**Aucun secret ici.** Hote, port, identifiants et expediteur viennent de
l'environnement, charge depuis `.env` (ignore par git) :

    FRAUDSCORE_SMTP_HOTE=smtp.gmail.com
    FRAUDSCORE_SMTP_PORT=587
    FRAUDSCORE_SMTP_UTILISATEUR=adresse.expediteur@example.com
    FRAUDSCORE_SMTP_MDP=mot-de-passe-d-application
    FRAUDSCORE_SMTP_EXPEDITEUR=FraudGuard <adresse.expediteur@example.com>

Sans `FRAUDSCORE_SMTP_HOTE`, le module se declare inactif et l'appelant retombe
sur l'affichage dans le terminal : la demonstration continue de fonctionner sur
une machine sans acces SMTP, ce qui est le cas d'une soutenance hors ligne.

Une variable de plus detourne **tous** les codes vers une seule boite :

    FRAUDSCORE_EMAIL_REDIRECTION=demonstration@example.com

C'est un dispositif de demonstration, et il est traite comme tel : il est
annonce au demarrage, puis a chaque envoi, par un avertissement dans le journal.
Les comptes de demonstration ne sont pas de vraies personnes et leurs adresses
ne relevent personne ; en production, en revanche, cette variable remettrait a
un tiers un code valable pour le compte d'autrui. Elle doit rester absente des
deploiements reels, et son avertissement est la pour qu'on ne l'y oublie pas.
"""

from __future__ import annotations

import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import escape

log = logging.getLogger(__name__)

# Port 465 : TLS des la connexion (SMTPS). Tout autre port : connexion en clair
# puis STARTTLS. Melanger les deux donne une erreur peu lisible cote serveur,
# le choix est donc deduit du port plutot que laisse a une variable de plus.
PORT_SSL_IMPLICITE = 465
PORT_DEFAUT = 587
# Au-dela, on renonce et on journalise : la reponse HTTP, elle, est deja partie
# (l'envoi est fait en tache de fond, voir `main.py`).
DELAI_SMTP = 15


@dataclass
class Envoi:
    """Ce qu'il advient d'un envoi, pour la trace et pour l'appelant."""

    envoye: bool
    motif: str = ""


class Configuration:
    """Reglages SMTP lus dans l'environnement, une fois pour toutes."""

    def __init__(self, env: dict | None = None) -> None:
        e = os.environ if env is None else env
        self.hote = (e.get("FRAUDSCORE_SMTP_HOTE") or "").strip()
        self.port = int(e.get("FRAUDSCORE_SMTP_PORT") or PORT_DEFAUT)
        self.utilisateur = (e.get("FRAUDSCORE_SMTP_UTILISATEUR") or "").strip()
        self.mot_de_passe = e.get("FRAUDSCORE_SMTP_MDP") or ""
        # A defaut d'expediteur declare, l'identifiant SMTP fait l'affaire :
        # c'est l'adresse que le fournisseur acceptera de toute facon.
        self.expediteur = _sans_guillemets(
            e.get("FRAUDSCORE_SMTP_EXPEDITEUR") or self.utilisateur)
        # Boite unique vers laquelle detourner tous les codes. Voir l'en-tete :
        # dispositif de demonstration, annonce a chaque envoi.
        self.redirection = (e.get("FRAUDSCORE_EMAIL_REDIRECTION") or "").strip()
        if self.redirection and not adresse_plausible(self.redirection):
            # Une redirection malformee serait pire qu'absente : elle ferait
            # echouer tous les envois au lieu de les laisser suivre l'adresse
            # du compte. On la refuse, bruyamment, et le reglage est ignore.
            log.error("FRAUDSCORE_EMAIL_REDIRECTION n'est pas une adresse "
                      "valide (%r) : reglage ignore.", self.redirection)
            self.redirection = ""
        elif self.redirection:
            log.warning(
                "Redirection active : TOUS les codes de reinitialisation "
                "partiront a %s, quel que soit le compte. Dispositif de "
                "demonstration — a retirer de tout deploiement reel.",
                self.redirection)

    @property
    def active(self) -> bool:
        """Un hote et un expediteur suffisent ; l'authentification est
        facultative (relais local ouvert, bac a sable de developpement)."""
        return bool(self.hote and self.expediteur)


def _sans_guillemets(valeur: str) -> str:
    """Retire une paire de guillemets qui encadrerait toute la valeur.

    `FRAUDSCORE_SMTP_EXPEDITEUR` porte des chevrons -- `FraudGuard <a@b.fr>` --
    or `.env` est **source** par le shell (`set -a && . ./.env`), pour qui `<`
    et `>` sont des redirections : la valeur doit donc etre mise entre
    guillemets dans le fichier. Le shell les retire lui-meme, mais un autre
    chargeur peut les laisser -- un fichier d'environnement Docker, par exemple,
    qui ne fait aucune interpretation. Ils arriveraient alors dans l'en-tete
    `From`, qui serait malforme et probablement refuse par le serveur.
    """
    v = (valeur or "").strip()
    for q in ('"', "'"):
        if len(v) >= 2 and v.startswith(q) and v.endswith(q):
            return v[1:-1].strip()
    return v


def adresse_plausible(adresse: str) -> bool:
    """Controle de forme, pas de validite.

    Il ne s'agit pas de verifier que la boite existe -- seul un envoi le dirait
    -- mais d'eviter de confier a smtplib une chaine qui n'est manifestement
    pas une adresse, et de rejeter les sauts de ligne, par lesquels on
    injecterait des en-tetes supplementaires.
    """
    a = (adresse or "").strip()
    if not a or any(c in a for c in "\r\n\t ") or a.count("@") != 1:
        return False
    local, _, domaine = a.partition("@")
    return bool(local and "." in domaine and not domaine.startswith("."))


# Palette reprise de `frontend/src/styles/tokens.css`, pour que le courriel et
# l'application se ressemblent. Les couleurs sont ecrites en clair dans le HTML :
# un courriel ne connait ni variables CSS, ni feuille de style externe.
CREME = "#f5f0e8"        # --bg
CARTE = "#ffffff"        # --card-bg
BORDURE = "#e5dfd4"      # --border
OR_FONCE = "#9a7a1c"     # --gold-darker
OR_CLAIR_BG = "#fdf8ef"  # --gold-bg
OR_BORDURE = "#ecdcb0"   # entre --gold-light et --gold
TEXTE = "#1a1a1a"        # --text-primary
TEXTE_SECOND = "#6b6560" # --text-secondary

# `--text-muted` (#9a938b) n'est pas repris : sur fond blanc il plafonne a 3,0:1,
# sous le seuil de 4,5:1 exige pour du petit texte. Tout le texte secondaire
# emploie donc #6b6560, a 5,7:1.

# Les polices de l'application ne peuvent pas etre chargees dans un courriel :
# les polices distantes y sont bloquees par a peu pres tous les clients. On
# nomme Inter en premier malgre tout -- elle sert quand le poste l'a deja
# installee -- puis on retombe sur les polices du systeme.
POLICE = ("Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
          "Helvetica, Arial, sans-serif")
POLICE_MONO = ("'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, "
               "Consolas, monospace")


# Le texte destine au client est accentue, contrairement aux commentaires et
# docstrings de ce depot, qui sont en ASCII. Ce n'est pas une incoherence : ce
# message est la seule prose qui quitte le systeme pour la boite aux lettres
# d'un client, et « Reinitialisation » sans accent y passe pour un defaut
# d'encodage. L'interface web, elle, reste non accentuee -- la reprendre est un
# chantier a part, qui n'appartient pas a ce module.


def _corps_texte(code: str, minutes: int) -> str:
    """La version texte seul, qui reste la version de reference.

    Elle n'est pas un pis-aller : c'est elle que lisent les clients en mode
    texte, les lecteurs d'ecran qui preferent `text/plain`, et c'est elle qui
    s'affiche si le HTML est bloque.
    """
    return (
        "Vous avez demandé à réinitialiser votre mot de passe FraudGuard.\n\n"
        f"    Code : {code}\n\n"
        f"Ce code est valable {minutes} minutes et ne sert qu'une fois.\n"
        "Saisissez-le dans l'écran de réinitialisation, avec votre nouveau mot "
        "de passe.\n\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez ce message : "
        "votre mot de passe reste inchangé. Personne ne vous demandera jamais "
        "ce code par téléphone ni par messagerie.\n\n"
        "-- \n"
        "Message automatique, envoyé par FraudGuard. Ne pas répondre.\n"
    )


def _corps_html(code: str, minutes: int) -> str:
    """La version mise en page.

    Trois contraintes propres au courriel expliquent la forme du balisage, qui
    serait inexcusable dans une page web :

    1. **Des tableaux, pas de `flex` ni de `grid`.** Outlook rend le HTML par
       le moteur de Word, qui ignore l'essentiel de la mise en page moderne.
    2. **Des styles en ligne.** Gmail retire la balise `<style>` dans plusieurs
       de ses interfaces ; un style en ligne, lui, survit partout.
    3. **Aucune ressource distante.** Pas d'image, pas de police chargee : les
       clients les bloquent par defaut, et une image appelee a l'ouverture
       signalerait au serveur que le message a ete lu.

    Le fond est clair et `color-scheme` l'annonce : sans cette declaration,
    plusieurs clients inversent eux-memes les couleurs en mode sombre, ce qui
    donne un gris sale sur une palette chaude comme celle-ci.

    Et comme la version texte : aucun lien, et le compte n'est pas nomme. Un
    message qui previent que personne ne demandera jamais ce code ne peut pas,
    lui-meme, inviter a cliquer.
    """
    c = escape(code)
    return f"""\
<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<meta name="supported-color-schemes" content="light">
<title>Code de réinitialisation</title>
</head>
<body style="margin:0;padding:0;background:{CREME};">
<!-- Texte d'apercu : ce que la boite de reception affiche a cote de l'objet.
     Masque dans le message lui-meme, d'ou le zero et le `display:none`. -->
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">
  Votre code expire dans {minutes} minutes.
</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"
       border="0" style="background:{CREME};padding:32px 16px;">
  <tr>
    <td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
             border="0" style="max-width:480px;width:100%;">

        <!-- Enseigne -->
        <tr>
          <td style="padding:0 4px 16px;font-family:{POLICE};
                     font-size:12px;font-weight:700;letter-spacing:1.5px;
                     text-transform:uppercase;color:{OR_FONCE};">
            FraudGuard
          </td>
        </tr>

        <!-- Carte -->
        <tr>
          <td style="background:{CARTE};border:1px solid {BORDURE};
                     border-radius:12px;padding:32px 28px;">

            <h1 style="margin:0 0 8px;font-family:{POLICE};font-size:19px;
                       font-weight:600;line-height:1.35;color:{TEXTE};">
              Réinitialisation du mot de passe
            </h1>
            <p style="margin:0 0 24px;font-family:{POLICE};font-size:14px;
                      line-height:1.6;color:{TEXTE_SECOND};">
              Vous avez demandé à réinitialiser votre mot de passe. Voici
              votre code de vérification.
            </p>

            <!-- Le code. Centre, large, espace : c'est le seul element que le
                 destinataire doit recopier, donc le seul au contraste maximal. -->
            <table role="presentation" width="100%" cellpadding="0"
                   cellspacing="0" border="0">
              <tr>
                <td align="center"
                    style="background:{OR_CLAIR_BG};border:1px solid {OR_BORDURE};
                           border-radius:10px;padding:20px 12px;">
                  <div style="font-family:{POLICE_MONO};font-size:30px;
                              font-weight:700;letter-spacing:7px;
                              line-height:1.2;color:{TEXTE};
                              /* Le decalage compense l'espacement, qui sinon
                                 pousse le dernier chiffre hors de l'axe. */
                              text-indent:7px;">{c}</div>
                </td>
              </tr>
            </table>

            <p style="margin:16px 0 0;font-family:{POLICE};font-size:13px;
                      line-height:1.6;color:{TEXTE_SECOND};">
              Valable <strong style="color:{TEXTE};">{minutes} minutes</strong>,
              et utilisable une seule fois. Saisissez-le dans l'écran de
              réinitialisation, avec votre nouveau mot de passe.
            </p>

            <!-- Filet de separation. Une bordure sur une cellule vide : les
                 clients qui ignorent `<hr>` la rendent quand meme. -->
            <table role="presentation" width="100%" cellpadding="0"
                   cellspacing="0" border="0" style="margin:24px 0 0;">
              <tr><td style="border-top:1px solid {BORDURE};
                             font-size:0;line-height:0;">&nbsp;</td></tr>
            </table>

            <p style="margin:20px 0 0;font-family:{POLICE};font-size:13px;
                      line-height:1.6;color:{TEXTE_SECOND};">
              Si vous n'êtes pas à l'origine de cette demande, ignorez ce
              message : votre mot de passe reste inchangé. Personne ne vous
              demandera jamais ce code, ni par téléphone, ni par messagerie.
            </p>

          </td>
        </tr>

        <!-- Pied -->
        <tr>
          <td style="padding:16px 4px 0;font-family:{POLICE};font-size:12px;
                     line-height:1.5;color:{TEXTE_SECOND};">
            Message automatique, envoyé par FraudGuard. Ne pas répondre.
          </td>
        </tr>

      </table>
    </td>
  </tr>
</table>
</body>
</html>
"""


def composer(code: str, destinataire: str, expediteur: str,
             minutes: int) -> EmailMessage:
    """Le message remis au client, en deux versions.

    `multipart/alternative` : texte seul d'abord, HTML ensuite. L'ordre compte,
    il est porteur de sens -- le client affiche la **derniere** version qu'il
    sait rendre. Le texte seul n'est donc pas un residu : c'est le recours, et
    il reste complet.
    """
    msg = EmailMessage()
    msg["Subject"] = f"FraudGuard — code de réinitialisation : {code}"
    msg["From"] = expediteur
    msg["To"] = destinataire
    msg["Date"] = formatdate(localtime=True)
    # Un identifiant par message : sans lui, certains serveurs en fabriquent un
    # a partir du nom de la machine, ce qui revient a publier ce nom.
    msg["Message-ID"] = make_msgid(domain="fraudguard.local")
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(_corps_texte(code, minutes))
    msg.add_alternative(_corps_html(code, minutes), subtype="html")
    return msg


def _transport_reel(cfg: Configuration):
    """Ouvre la session SMTP qui convient au port configure."""
    contexte = ssl.create_default_context()
    if cfg.port == PORT_SSL_IMPLICITE:
        return smtplib.SMTP_SSL(cfg.hote, cfg.port, timeout=DELAI_SMTP,
                                context=contexte)
    session = smtplib.SMTP(cfg.hote, cfg.port, timeout=DELAI_SMTP)
    session.ehlo()
    # Obligatoire, non negociable : sans TLS, le code et le mot de passe SMTP
    # circulent en clair. Si le serveur ne l'annonce pas, on renonce.
    session.starttls(context=contexte)
    session.ehlo()
    return session


class Messagerie:
    """Envoi du code, avec un transport remplacable pour les tests."""

    def __init__(self, config: Configuration | None = None,
                 transport=None) -> None:
        self._cfg = config or Configuration()
        self._transport = transport or _transport_reel

    @property
    def active(self) -> bool:
        return self._cfg.active

    @property
    def redirigee(self) -> bool:
        return bool(self._cfg.redirection)

    def destination(self, adresse_du_compte: str) -> str:
        """Adresse ou le code partira reellement.

        La redirection l'emporte sur l'adresse du compte, et vaut meme lorsque
        le compte n'en a aucune : sans cela, « tous les codes » n'en serait pas
        tout a fait un, et un compte sans adresse enverrait encore son code dans
        le terminal.
        """
        return self._cfg.redirection or (adresse_du_compte or "").strip()

    def envoyer_code(self, destinataire: str, code: str,
                     minutes: int) -> Envoi:
        """Remet le code. Ne leve jamais : l'appelant est une tache de fond.

        Un echec d'envoi n'est pas rendu au demandeur -- la reponse HTTP est
        deja partie, et la distinguer d'un succes revelerait qu'une adresse est
        enregistree pour ce compte. L'echec part donc au journal, pour
        l'administrateur.
        """
        if not self._cfg.active:
            return Envoi(False, "messagerie non configuree")

        # La redirection est appliquee ici, et pas seulement chez l'appelant :
        # un appel qui l'ignorerait ne doit pas pouvoir la contourner.
        destinataire_initial = (destinataire or "").strip()
        destinataire = self.destination(destinataire)
        if not adresse_plausible(destinataire):
            return Envoi(False, "adresse absente ou malformee")

        message = composer(code, destinataire.strip(), self._cfg.expediteur,
                           minutes)
        try:
            session = self._transport(self._cfg)
            try:
                if self._cfg.utilisateur and self._cfg.mot_de_passe:
                    session.login(self._cfg.utilisateur, self._cfg.mot_de_passe)
                session.send_message(message)
            finally:
                try:
                    session.quit()
                except Exception:  # noqa: BLE001 - fermeture de courtoisie
                    pass
        except smtplib.SMTPAuthenticationError:
            # Cas le plus frequent avec Gmail : mot de passe de compte au lieu
            # d'un mot de passe d'application. Le motif le dit, pour ne pas
            # chercher du cote du reseau.
            return Envoi(False, "authentification SMTP refusee "
                                "(mot de passe d'application attendu ?)")
        except (smtplib.SMTPException, OSError) as exc:
            return Envoi(False, f"{type(exc).__name__}: {exc}")

        if self.redirigee:
            # Rappele a chaque envoi, et non seulement au demarrage : un
            # serveur qui tourne depuis des jours a fait defiler son message
            # d'amorcage depuis longtemps.
            log.warning("Code redirige vers %s (compte vise : %s) — "
                        "dispositif de demonstration",
                        self._cfg.redirection, destinataire_initial or "sans "
                        "adresse enregistree")
            return Envoi(True, f"code redirige vers {self._cfg.redirection}")
        return Envoi(True, "code remis par courriel")
