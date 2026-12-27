"""
FraudScore Security Module — Cloudflare best-practice implementation.

Covers:
 1. JWT access + refresh tokens with rotation
 2. CSRF double-submit cookie protection
 3. Rate limiting (sliding window, per-IP)
 4. Brute-force login lockout
 5. Security headers middleware (CSP, HSTS, X-Frame, etc.)
 6. Session management with idle/absolute timeout
 7. Password hashing (bcrypt via passlib)
 8. Input sanitization helpers
 9. Secure cookie configuration
10. IP-based request fingerprinting
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
import re
import secrets
from pathlib import Path
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, Field, field_validator

log = logging.getLogger(__name__)

from src.db.session_store import SessionStore, empreinte
from src.db.security_store import SecurityStore
from src.api.courriel import adresse_plausible
from src.db.user_store import UserStore, RegistreUtilisateurs

# ═══════════════════════════════════════════════════════════
# 1. CONFIGURATION — load from env, never hardcode
# ═══════════════════════════════════════════════════════════

def _cle_stable(nom: str) -> str:
    """Cle de signature stable entre deux demarrages.

    Sans cela, une cle aleatoire etait tiree a chaque import : tous les jetons
    emis par l'instance precedente devenaient invalides, et plusieurs instances
    derriere un repartiteur de charge n'auraient pas partage la meme cle.
    La cle est lue dans l'environnement, puis dans .env (ignore par git), et
    n'est generee qu'a defaut — auquel cas elle y est ecrite.
    """
    valeur = os.getenv(nom)
    if valeur:
        return valeur

    fichier = Path(__file__).resolve().parent.parent.parent / ".env"
    if fichier.exists():
        for ligne in fichier.read_text().splitlines():
            cle, _, val = ligne.partition("=")
            if cle.strip() == nom and val.strip():
                return val.strip()

    valeur = secrets.token_urlsafe(64)
    with fichier.open("a") as f:
        f.write(f"{nom}={valeur}\n")
    fichier.chmod(0o600)
    log.warning("Cle %s generee et ecrite dans .env", nom)
    return valeur


SECRET_KEY = _cle_stable("FRAUDGUARD_SECRET_KEY")
REFRESH_SECRET = _cle_stable("FRAUDGUARD_REFRESH_SECRET")
ALGORITHM = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE", "15"))
REFRESH_TOKEN_EXPIRE_MINUTES = int(os.getenv("REFRESH_TOKEN_EXPIRE", "1440"))  # 24h
SESSION_IDLE_TIMEOUT = int(os.getenv("SESSION_IDLE_TIMEOUT", "1800"))  # 30min
SESSION_ABSOLUTE_TIMEOUT = int(os.getenv("SESSION_ABSOLUTE_TIMEOUT", "28800"))  # 8h

ALLOWED_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS",
    # 5173 : serveur de developpement Vite du front React
    "http://localhost:8501,http://localhost:8000,"
    "http://localhost:5173,http://127.0.0.1:5173"
).split(",")

MAX_LOGIN_ATTEMPTS = int(os.getenv("MAX_LOGIN_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.getenv("LOGIN_LOCKOUT_SECONDS", "900"))  # 15min

# Le dashboard interrogeant l'API a chaque rendu, 100 req/min etaient atteintes
# des la navigation normale. Le plafond vaut par IP : derriere un proxy partage,
# il doit etre releve ou le trafic interne exempte.
RATE_LIMIT_REQUESTS = int(os.getenv("RATE_LIMIT_REQUESTS", "600"))
RATE_LIMIT_WINDOW = int(os.getenv("RATE_LIMIT_WINDOW", "60"))  # 60s

IS_PRODUCTION = os.getenv("FRAUDGUARD_ENV", "development") == "production"

# Attribut Secure des cookies : lie a HTTPS. En developpement local le serveur
# est en HTTP, donc Secure empecherait l'envoi des cookies ; on peut toutefois
# le forcer (FORCE_SECURE_COOKIES=1) pour tester derriere un terminaison TLS.
COOKIES_SECURE = IS_PRODUCTION or os.getenv("FORCE_SECURE_COOKIES", "0") == "1"


# ═══════════════════════════════════════════════════════════
# 2. PASSWORD HASHING — bcrypt with auto-upgrade
# ═══════════════════════════════════════════════════════════

pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=12,
)


# bcrypt ne prend en compte que les 72 premiers octets, et la bibliotheque
# installee leve `ValueError` au-dela au lieu de tronquer en silence. Sans cette
# borne, un mot de passe de 73 octets faisait repondre 500 a /api/auth/login —
# une erreur serveur atteignable sans etre authentifie — et interrompait la
# confirmation de reinitialisation au moment du hachage.
BCRYPT_MAX_OCTETS = 72


def _trop_long(mot_de_passe: str) -> bool:
    return len(mot_de_passe.encode("utf-8")) > BCRYPT_MAX_OCTETS


def hash_password(password: str) -> str:
    if _trop_long(password):
        raise ValueError(
            f"Mot de passe trop long : {BCRYPT_MAX_OCTETS} octets au maximum.")
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    """Un candidat hors borne est faux, pas une erreur : le refuser ici evite de
    transformer une saisie trop longue en erreur serveur."""
    if _trop_long(plain):
        return False
    return pwd_context.verify(plain, hashed)


# Empreinte de reference, calculee une fois au demarrage, pour egaliser le temps
# de reponse d'une connexion visant un compte inexistant.
#
# Mesure avant correction : 4 ms pour un compte inconnu, 172 ms pour un compte
# connu — bcrypt n'etant execute que dans le second cas. L'ecart, d'un facteur
# 40, permettait d'enumerer les comptes sans jamais deviner un mot de passe, et
# annulait le soin pris a ne rien reveler sur la page de reinitialisation.
_HASH_FACTICE = pwd_context.hash("empreinte de reference, sans usage")


def verifier_a_temps_constant(mot_de_passe: str, empreinte: str | None) -> bool:
    """Verifie l'empreinte ; si le compte n'existe pas, en verifie une factice.

    Le resultat est toujours faux dans le second cas, mais le temps passe est le
    meme : la reponse ne dit plus si le compte existe.
    """
    if empreinte is None:
        verify_password(mot_de_passe, _HASH_FACTICE)
        return False
    return verify_password(mot_de_passe, empreinte)


# ═══════════════════════════════════════════════════════════
# 3. JWT TOKEN MANAGEMENT — access + refresh with rotation
# ═══════════════════════════════════════════════════════════

def _create_token(data: dict, secret: str, expires_delta: timedelta) -> str:
    payload = data.copy()
    now = datetime.now(timezone.utc)
    payload.update({
        "iat": now,
        "exp": now + expires_delta,
        "jti": secrets.token_urlsafe(16),
        # `iat` est arrondi a la seconde : un jeton emis juste apres une
        # deconnexion, dans la meme seconde, aurait ete refuse a tort par la
        # revocation par compte. `emis` garde la precision necessaire.
        "emis": time.time(),
    })
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def create_access_token(user_id: str, role: str = "analyst") -> str:
    return _create_token(
        {"sub": user_id, "role": role, "type": "access"},
        SECRET_KEY,
        timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: str) -> str:
    return _create_token(
        {"sub": user_id, "type": "refresh"},
        REFRESH_SECRET,
        timedelta(minutes=REFRESH_TOKEN_EXPIRE_MINUTES),
    )


def decode_access_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            raise JWTError("Not an access token")
        if is_token_revoked(payload.get("jti", "")):
            raise JWTError("Token has been revoked")
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {e}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e


def decode_refresh_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, REFRESH_SECRET, algorithms=[ALGORITHM])
        if payload.get("type") != "refresh":
            raise JWTError("Not a refresh token")
        # Sans ce controle, la rotation du jeton de rafraichissement est purement
        # declarative : un jeton deja echange reste rejouable.
        if is_token_revoked(payload.get("jti", "")):
            raise JWTError("Token has been revoked")
        # Revocation par compte : deconnexion, desactivation, changement de role
        # ou de mot de passe. Sans elle, un jeton de rafraichissement survivait
        # a la deconnexion et permettait d'obtenir de nouveaux acces pendant 24 h.
        emis = payload.get("emis", payload.get("iat", 0))
        if emis < _secu.revocation_compte(payload.get("sub", ""))[0]:
            raise JWTError("Session closed")
        # Un compte desactive ou supprime ne renouvelle plus rien.
        compte = _USERS.get(payload.get("sub", ""))
        if not compte or not compte.get("active"):
            raise JWTError("Account unknown or disabled")
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid refresh token: {e}",
        ) from e


# Token revocation store (in production: Redis or DB)
_secu = SecurityStore()


def revoke_token(jti: str, expire_le: float | None = None) -> None:
    # Au-dela de son expiration, un jeton n'a plus besoin d'etre revoque :
    # le registre reste donc borne (purge_revoked).
    _secu.revoke(jti, expire_le or time.time() + REFRESH_TOKEN_EXPIRE_MINUTES * 60)


def is_token_revoked(jti: str) -> bool:
    return bool(jti) and _secu.is_revoked(jti)


def revoquer_rafraichissements(user_id: str) -> None:
    """Revoque tous les jetons de rafraichissement deja emis pour ce compte.

    Appele a la deconnexion. Les autres jetons d'acces du compte restent
    valables au plus 15 minutes ; celui qui est presente est revoque a part.
    """
    _secu.revoquer_compte(user_id, time.time())


# ═══════════════════════════════════════════════════════════
# 4. SESSION MANAGEMENT — idle + absolute timeout
# ═══════════════════════════════════════════════════════════

# Magasin persistant : les sessions survivent a un redemarrage, et seule
# l'empreinte de leur identifiant est stockee (voir src/db/session_store.py).
_store = SessionStore()


def create_session(user_id: str, ip: str, user_agent: str) -> str:
    session_id = secrets.token_urlsafe(32)
    now = time.time()
    _store.create(session_id, {
        "user_id": user_id,
        "created_at": now,
        "last_activity": now,
        "ip": ip,
        "user_agent_hash": hashlib.sha256(user_agent.encode()).hexdigest()[:16],
    })
    log.info("Session created for user=%s ip=%s", user_id, ip)
    return session_id


def validate_session(session_id: str, ip: str, user_agent: str) -> dict | None:
    session = _store.get(session_id)
    if not session:
        return None

    now = time.time()

    if now - session["last_activity"] > SESSION_IDLE_TIMEOUT:
        log.warning("Session expired (idle): user=%s", session["user_id"])
        destroy_session(session_id)
        return None

    if now - session["created_at"] > SESSION_ABSOLUTE_TIMEOUT:
        log.warning("Session expired (absolute): user=%s", session["user_id"])
        destroy_session(session_id)
        return None

    ua_hash = hashlib.sha256(user_agent.encode()).hexdigest()[:16]
    if session["user_agent_hash"] != ua_hash:
        log.warning("Session hijack attempt: UA mismatch user=%s", session["user_id"])
        destroy_session(session_id)
        return None

    _store.touch(session_id, now)
    session["last_activity"] = now
    return session


def destroy_session(session_id: str) -> None:
    _store.delete(session_id)


def destroy_sessions_of(user_id: str) -> int:
    """Deconnexion globale : on travaille sur les empreintes, l'identifiant en
    clair n'etant connu que du porteur du cookie."""
    empreintes = _store.ids_of_user(user_id)
    for h in empreintes:
        _store.delete_by_hash(h)
    return len(empreintes)


def all_sessions() -> list[dict]:
    """Sessions ouvertes, pour la supervision."""
    return _store.all()


def cleanup_expired_sessions() -> int:
    return _store.cleanup(SESSION_IDLE_TIMEOUT, SESSION_ABSOLUTE_TIMEOUT)


# ═══════════════════════════════════════════════════════════
# 5. CSRF PROTECTION — double-submit cookie pattern
# ═══════════════════════════════════════════════════════════

CSRF_COOKIE_NAME = "fraudguard_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
CSRF_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


# Double-submit signe.
#
# Le motif classique compare le cookie et l'en-tete, sans rien verifier de la
# valeur elle-meme : qui peut *ecrire* le cookie — un sous-domaine compromis, un
# intermediaire sur une liaison en clair — choisit la meme valeur des deux cotes
# et la paire est acceptee. En signant le jeton avec la cle du serveur, cette
# valeur ne peut plus etre inventee : l'attaquant devrait aussi connaitre la cle.
#
# Le front n'a rien a changer, il recopie le jeton tel qu'il le recoit.
_CSRF_SIGNATURE_OCTETS = 16


def _signer_csrf(graine: str) -> str:
    return hmac.new(SECRET_KEY.encode(), graine.encode(),
                    hashlib.sha256).hexdigest()[:_CSRF_SIGNATURE_OCTETS * 2]


def generate_csrf_token() -> str:
    graine = secrets.token_urlsafe(32)
    return f"{graine}.{_signer_csrf(graine)}"


def csrf_token_valide(token: str) -> bool:
    """Vrai si le jeton porte une signature emise par ce serveur."""
    graine, _, signature = token.rpartition(".")
    if not graine or not signature:
        return False
    return hmac.compare_digest(signature, _signer_csrf(graine))


def set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=token,
        httponly=False,  # JS needs to read it for the header
        secure=COOKIES_SECURE,
        samesite="strict",
        max_age=3600,
        path="/",
    )


def validate_csrf(request: Request) -> bool:
    if request.method in CSRF_SAFE_METHODS:
        return True

    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get(CSRF_HEADER_NAME)

    if not cookie_token or not header_token:
        return False

    if not hmac.compare_digest(cookie_token, header_token):
        return False

    return csrf_token_valide(cookie_token)


# ═══════════════════════════════════════════════════════════
# 6. RATE LIMITING — sliding window, per-IP
# ═══════════════════════════════════════════════════════════

_rate_store: dict[str, list[float]] = defaultdict(list)


# Un client peut forger X-Forwarded-For : on ne s'y fie que derriere un proxy
# declare (TRUST_PROXY=1), sinon la limitation de debit serait contournable.
TRUST_PROXY = os.getenv("TRUST_PROXY", "0") == "1"


_PREFIXE_IPV4_MAPPEE = "::ffff:"


def normaliser_ip(adresse: str) -> str:
    """Ramene une adresse IPv4 mappee en IPv6 a sa forme IPv4.

    Depuis que l'API ecoute sur un socket bi-pile (section 40), un client IPv4
    se presente avec `::ffff:127.0.0.1` et non `127.0.0.1`. Sans cette
    normalisation, **la meme machine compte pour deux** : le verrou
    anti-force brute, indexe sur l'adresse, offrait dix tentatives au lieu de
    cinq a qui alterne les deux familles. Toutes les listes de boucle locale du
    projet deviennent par ailleurs fausses, ce qu'un test intermittent a
    revele.
    """
    if adresse.startswith(_PREFIXE_IPV4_MAPPEE):
        reste = adresse[len(_PREFIXE_IPV4_MAPPEE):]
        # Seule la forme pointee est une IPv4 mappee ; `::ffff:1:2` est une
        # adresse IPv6 ordinaire qu'il ne faut pas tronquer.
        if reste.count(".") == 3:
            return reste
    return adresse


def _get_client_ip(request: Request) -> str:
    directe = normaliser_ip(request.client.host) if request.client else "unknown"
    if not TRUST_PROXY:
        return directe
    transmise = request.headers.get("CF-Connecting-IP") or request.headers.get(
        "X-Forwarded-For", ""
    ).split(",")[0].strip()
    return normaliser_ip(transmise) if transmise else directe


def cle_de_debit(request: Request) -> str:
    """Cle de comptage : l'utilisateur authentifie, a defaut son adresse.

    Un plafond indexe sur l'IP seule devient collectif derriere un proxy
    partage : tous les utilisateurs y presentent la meme adresse et se
    bloquent mutuellement. Le porteur d'un jeton valide est donc compte
    individuellement.
    """
    entete = request.headers.get("Authorization", "")
    if entete.startswith("Bearer "):
        try:
            payload = jwt.decode(entete[7:], SECRET_KEY, algorithms=[ALGORITHM],
                                 options={"verify_exp": False})
            if payload.get("sub"):
                return f"user:{payload['sub']}"
        except JWTError:
            pass
    return f"ip:{_get_client_ip(request)}"


def check_rate_limit(
    request: Request,
    max_requests: int = RATE_LIMIT_REQUESTS,
    window: int = RATE_LIMIT_WINDOW,
) -> bool:
    cle = cle_de_debit(request)
    now = time.time()
    cutoff = now - window

    _rate_store[cle] = [t for t in _rate_store[cle] if t > cutoff]
    _rate_store[cle].append(now)

    return len(_rate_store[cle]) <= max_requests


def get_rate_limit_headers(request: Request) -> dict[str, str]:
    cle = cle_de_debit(request)
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW
    hits = [t for t in _rate_store.get(cle, []) if t > cutoff]
    remaining = max(0, RATE_LIMIT_REQUESTS - len(hits))
    # Fin de la fenetre glissante : l'ancienne formule renvoyait l'instant
    # courant, donc une valeur toujours perimee.
    reset_at = int((min(hits) if hits else now) + RATE_LIMIT_WINDOW)
    return {
        "X-RateLimit-Limit": str(RATE_LIMIT_REQUESTS),
        "X-RateLimit-Remaining": str(remaining),
        "X-RateLimit-Reset": str(reset_at),
    }


# ═══════════════════════════════════════════════════════════
# 7. BRUTE FORCE PROTECTION — per-IP login lockout
# ═══════════════════════════════════════════════════════════



def record_failed_login(ip: str, compte: str = "") -> None:
    """Compte l'echec sur l'IP et, si connu, sur le compte vise.

    Le comptage par compte couvre l'attaque distribuee : quelques centaines
    d'adresses suffisaient a ne jamais declencher un verrou indexe sur l'IP
    seule, alors que c'est le scenario reel du bourrage d'identifiants.
    """
    _secu.record_attempt(ip, "ip")
    if compte:
        _secu.record_attempt(compte, "compte")


# ── Compteur propre a la reinitialisation ───────────────────
#
# La page de reinitialisation partageait le compteur de la connexion : cinq
# saisies refusees y verrouillaient l'acces au dashboard pour quinze minutes,
# pour l'auteur comme pour toute personne derriere la meme adresse. Un agent
# essayant la procedure par curiosite se fermait ainsi sa propre porte.
#
# Elle a donc son propre plafond. Plus haut que celui de la connexion : le
# parcours comporte legitimement plusieurs appels (demande, puis code mal
# recopie), et le code lui-meme est deja plafonne a cinq essais par
# `reset_mdp.MAX_TENTATIVES`, qui le detruit au-dela.
RESET_MAX_TENTATIVES = int(os.getenv("RESET_MAX_TENTATIVES", "10"))
RESET_LOCKOUT_SECONDS = int(os.getenv("RESET_LOCKOUT_SECONDS", "900"))


def record_failed_reset(ip: str, compte: str = "") -> None:
    _secu.record_attempt(ip, "reset_ip")
    if compte:
        _secu.record_attempt(compte, "reset_compte")


def is_reset_locked(ip: str, compte: str = "") -> bool:
    if _secu.count_attempts(ip, "reset_ip",
                            RESET_LOCKOUT_SECONDS) >= RESET_MAX_TENTATIVES:
        return True
    return bool(compte) and _secu.count_attempts(
        compte, "reset_compte", RESET_LOCKOUT_SECONDS) >= RESET_MAX_TENTATIVES


def clear_reset_attempts(ip: str, compte: str = "") -> None:
    _secu.clear_attempts(ip, "reset_ip")
    if compte:
        _secu.clear_attempts(compte, "reset_compte")


def get_reset_lockout_remaining(ip: str, compte: str = "") -> int:
    plus_vieux = [t for t in (
        _secu.oldest_attempt(ip, "reset_ip", RESET_LOCKOUT_SECONDS),
        _secu.oldest_attempt(compte, "reset_compte", RESET_LOCKOUT_SECONDS)
        if compte else None,
    ) if t]
    if not plus_vieux:
        return 0
    return max(0, int(RESET_LOCKOUT_SECONDS - (time.time() - min(plus_vieux))))


def is_login_locked(ip: str, compte: str = "") -> bool:
    if _secu.count_attempts(ip, "ip", LOGIN_LOCKOUT_SECONDS) >= MAX_LOGIN_ATTEMPTS:
        return True
    return bool(compte) and _secu.count_attempts(
        compte, "compte", LOGIN_LOCKOUT_SECONDS) >= MAX_LOGIN_ATTEMPTS


def clear_login_attempts(ip: str, compte: str = "") -> None:
    _secu.clear_attempts(ip, "ip")
    if compte:
        _secu.clear_attempts(compte, "compte")


def get_lockout_remaining(ip: str, compte: str = "") -> int:
    plus_vieux = [t for t in (
        _secu.oldest_attempt(ip, "ip", LOGIN_LOCKOUT_SECONDS),
        _secu.oldest_attempt(compte, "compte", LOGIN_LOCKOUT_SECONDS) if compte else None,
    ) if t]
    if not plus_vieux:
        return 0
    return max(0, int(LOGIN_LOCKOUT_SECONDS - (time.time() - min(plus_vieux))))


def purge_security_stores() -> dict[str, int]:
    """Purge les enregistrements perimes : les registres restent bornes."""
    # Le registre de debit vit en memoire et n'etait jamais vide : il gardait
    # une entree par adresse et par compte vus depuis le demarrage, meme sans
    # aucune requete recente.
    perimes = [cle for cle, horodatages in list(_rate_store.items())
               if not horodatages or max(horodatages) < time.time() - RATE_LIMIT_WINDOW]
    for cle in perimes:
        _rate_store.pop(cle, None)

    return {
        "tentatives": _secu.purge_attempts(
            max(LOGIN_LOCKOUT_SECONDS, RESET_LOCKOUT_SECONDS)),
        "jetons_revoques": _secu.purge_revoked(),
        "sessions": cleanup_expired_sessions(),
        "debit": len(perimes),
    }


def audit(action: str, acteur: str = "", cible: str = "", ip: str = "",
          details: dict | None = None) -> None:
    """Trace une action sensible. Le journal survit au redemarrage."""
    _secu.audit(action, acteur, cible, ip, details)


def audit_entries(limit: int = 200, action: str | None = None) -> list[dict]:
    return _secu.audit_entries(limit, action)


def audit_actions() -> list[str]:
    return _secu.audit_actions()


def verifier_integrite_audit() -> dict:
    """Rejoue le chainage du journal : toute alteration devient detectable."""
    return _secu.verifier_integrite()


def purger_audit(retention_jours: int = 90) -> int:
    return _secu.purger_audit(retention_jours)


def locked_accounts() -> list[tuple[str, int]]:
    return _secu.locked_keys("compte", LOGIN_LOCKOUT_SECONDS, MAX_LOGIN_ATTEMPTS)


def locked_ips() -> list[tuple[str, int]]:
    return _secu.locked_keys("ip", LOGIN_LOCKOUT_SECONDS, MAX_LOGIN_ATTEMPTS)


def count_revoked() -> int:
    return _secu.count_revoked()


# ═══════════════════════════════════════════════════════════
# 8. SECURITY HEADERS MIDDLEWARE — Cloudflare recommended
# ═══════════════════════════════════════════════════════════

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "0",  # modern browsers: CSP replaces this
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": (
        "camera=(), microphone=(), geolocation=(), "
        "payment=(), usb=(), magnetometer=(), gyroscope=()"
    ),
    "Cache-Control": "no-store, no-cache, must-revalidate, private",
    "Pragma": "no-cache",
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    ),
}

HSTS_HEADER = "max-age=31536000; includeSubDomains; preload"

# Ce que chaque en-tete empeche, en une ligne.
#
# La valeur brute d'une CSP ou d'une Permissions-Policy tient sur plusieurs
# lignes et ne dit rien a qui la lit : l'ecran de supervision affiche cette
# intention, la valeur restant consultable. Les en-tetes qui vont par paire
# (Cache-Control et Pragma) partagent un meme libelle.
#
# Un test verifie que ce dictionnaire couvre exactement SECURITY_HEADERS : un
# en-tete ajoute sans explication serait affiche sans qu'on sache ce qu'il fait.
SECURITY_HEADERS_ROLE = {
    "X-Content-Type-Options":
        "Interdit au navigateur de deviner le type d'un fichier servi",
    "X-Frame-Options":
        "Interdit l'affichage du site dans un cadre tiers (clickjacking)",
    "X-XSS-Protection":
        "Ancien filtre desactive a dessein : la CSP le remplace",
    "Referrer-Policy":
        "Ne transmet pas l'URL complete aux sites tiers",
    "Permissions-Policy":
        "Coupe camera, micro, geolocalisation, paiement et USB",
    "Cache-Control":
        "Aucune mise en cache des reponses, y compris par les relais",
    "Pragma":
        "Aucune mise en cache des reponses, y compris par les relais",
    "Content-Security-Policy":
        "N'autorise que les ressources du domaine, et aucun cadre parent",
}


# ═══════════════════════════════════════════════════════════
# 9. INPUT SANITIZATION
# ═══════════════════════════════════════════════════════════

_DANGEROUS_PATTERNS = re.compile(
    r"(<script|javascript:|on\w+=|<iframe|<object|<embed|<form|"
    r"union\s+select|drop\s+table|insert\s+into|delete\s+from|"
    r"exec\(|eval\(|alert\(|document\.)",
    re.IGNORECASE,
)


def sanitize_input(value: str, max_length: int = 500) -> str:
    if not isinstance(value, str):
        return str(value)[:max_length]
    value = value[:max_length]
    value = value.replace("\x00", "")
    if _DANGEROUS_PATTERNS.search(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Input contains forbidden characters",
        )
    return value


def sanitize_dict(data: dict, max_length: int = 500) -> dict:
    return {
        k: sanitize_input(v, max_length) if isinstance(v, str) else v
        for k, v in data.items()
    }


# ═══════════════════════════════════════════════════════════
# 10. AUTH SCHEMAS & DEPENDENCY
# ═══════════════════════════════════════════════════════════

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("username")
    @classmethod
    def username_safe(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9._-]+$", v):
            raise ValueError("Username: letters, digits, dots, hyphens, underscores only")
        return v


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = ACCESS_TOKEN_EXPIRE_MINUTES * 60


class RefreshRequest(BaseModel):
    refresh_token: str


class UserInfo(BaseModel):
    user_id: str
    role: str


# Registre persiste : plus aucun mot de passe dans le code (voir user_store).
_users = UserStore(hacher=hash_password)
_USERS = RegistreUtilisateurs(_users)


def _fermer_acces(username: str) -> None:
    """Ferme les sessions du compte et revoque tous ses jetons, acces compris.

    Appele a chaque changement de role, d'etat ou de mot de passe : sans cela,
    un compte desactive gardait ses jetons, et un role retire restait affiche
    dans le dashboard jusqu'a la fin de la session. L'utilisateur doit se
    reconnecter.
    """
    _secu.revoquer_compte(username, time.time(), acces=True)
    destroy_sessions_of(username)


def set_user_role(username: str, role: str) -> bool:
    ok = _users.set_role(username, role)
    if ok:
        _fermer_acces(username)
    return ok


def set_user_active(username: str, actif: bool) -> bool:
    ok = _users.set_active(username, actif)
    if ok and not actif:
        _fermer_acces(username)
    return ok


def set_user_password(username: str, mot_de_passe: str) -> bool:
    ok = _users.set_password_hash(username, hash_password(mot_de_passe))
    if ok:
        _fermer_acces(username)
    return ok


def set_user_email(username: str, email: str) -> bool:
    """Pose l'adresse de remise du code de reinitialisation.

    Les sessions ne sont **pas** fermees : l'adresse ne confere aucun droit et
    n'intervient pas dans l'authentification. En revanche elle decide ou part un
    code de reinitialisation, donc la modifier est un acte sensible -- c'est
    l'appelant, cote interface de supervision, qui en journalise la trace
    d'audit avec l'identite de celui qui la demande.
    """
    email = (email or "").strip()
    if email and not adresse_plausible(email):
        return False
    return _users.set_email(username, email)


def get_user_email(username: str) -> str:
    """Adresse de remise du compte, chaine vide si aucune n'est enregistree."""
    compte = _users.get(username)
    return ((compte or {}).get("email") or "").strip()


_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> UserInfo:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)

    jti = payload.get("jti")
    if jti and is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked",
        )

    # Le jeton prouve une identite, pas un droit : le role et l'etat du compte
    # viennent du registre. Un compte desactive gardait jusqu'ici son acces
    # tant que son jeton n'avait pas expire, et un role retire restait actif.
    compte = _USERS.get(payload["sub"])
    if not compte or not compte.get("active"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account unknown or disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Desactivation, changement de role ou de mot de passe : les jetons emis
    # avant sont refuses, sans quoi une reactivation les aurait fait revivre.
    if payload.get("emis", payload.get("iat", 0)) < _secu.revocation_compte(payload["sub"])[1]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session closed",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return UserInfo(user_id=payload["sub"], role=compte["role"])


# ═══════════════════════════════════════════════════════════
# Remise de session (handoff) React -> Streamlit
# ═══════════════════════════════════════════════════════════

# Jeton a usage unique et courte duree, permettant au dashboard Streamlit de
# reprendre une session ouverte depuis le front React sans redemander le mot de
# passe. Usage unique + 60 s de validite : meme s'il transite par l'URL, sa
# fenetre d'exploitation est minimale et il est detruit des la premiere lecture.
HANDOFF_TTL = 60
_handoff: dict[str, tuple[str, float]] = {}


def create_handoff_token(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    # Le jeton transite par l'URL : on n'en conserve que l'empreinte, pour qu'une
    # copie du magasin ne livre aucun lien rejouable.
    _handoff[empreinte(token)] = (user_id, time.time() + HANDOFF_TTL)
    return token


def consume_handoff_token(token: str) -> str | None:
    """Retourne l'utilisateur et detruit le jeton. None si invalide ou expire."""
    entry = _handoff.pop(empreinte(token), None)
    if not entry:
        return None
    user_id, expires = entry
    # Purge opportuniste des jetons perimes : le store reste borne.
    for t, (_, exp) in list(_handoff.items()):
        if exp < time.time():
            _handoff.pop(t, None)
    return user_id if expires >= time.time() else None


def revoke_access_token(token: str) -> None:
    """Invalide immediatement un jeton d'acces (deconnexion)."""
    jti = decode_access_token(token).get("jti")
    if jti:
        revoke_token(jti)





def require_role(*roles: str):
    async def _check(user: UserInfo = Depends(get_current_user)):
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' not authorized. Required: {roles}",
            )
        return user
    return _check


# ═══════════════════════════════════════════════════════════
# 11. COOKIE CONFIGURATION — secure defaults
# ═══════════════════════════════════════════════════════════

def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    response.set_cookie(
        key="fraudguard_access",
        value=access_token,
        httponly=True,
        secure=COOKIES_SECURE,
        samesite="strict",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        key="fraudguard_refresh",
        value=refresh_token,
        httponly=True,
        secure=COOKIES_SECURE,
        samesite="strict",
        max_age=REFRESH_TOKEN_EXPIRE_MINUTES * 60,
        path="/api/auth/refresh",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("fraudguard_access", path="/")
    response.delete_cookie("fraudguard_refresh", path="/api/auth/refresh")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")


# ═══════════════════════════════════════════════════════════
# 12. REQUEST FINGERPRINT — detect session hijacking
# ═══════════════════════════════════════════════════════════

def request_fingerprint(request: Request) -> str:
    ip = _get_client_ip(request)
    ua = request.headers.get("user-agent", "")
    accept_lang = request.headers.get("accept-language", "")
    raw = f"{ip}:{ua}:{accept_lang}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]
