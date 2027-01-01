"""FraudScore FastAPI application — secured per Cloudflare best practices."""

import asyncio
import json
import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

log = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from src.api.fraud_service import FraudDetectionService
from src.api.schemas import (
    AlertListResponse,
    AlertResponse,
    AlertUpdate,
    ModelInfo,
    NotificationReadRequest,
    NotificationReadResponse,
    ResetConfirmeRequest,
    ResetDemandeRequest,
    ResetResponse,
    enregistrements,
    PredictRequest,
    PredictResponse,
    ScoredTransaction,
    StatsResponse,
)
from src.api import reset_mdp
from src.api.courriel import Messagerie
from src.api.reset_mdp import ServiceReinitialisation
from src.api.authz import (peut_voir_donnees_globales, alerte_visible,
                           filtrer_transactions, filtrer_alertes, peut,
                           compte_du_nom_affiche, titulaire_du_dossier,
                           STATUTS_CLOS)
from src.notifications import cle_notification
from src.api.security import (
    ALLOWED_ORIGINS,
    HSTS_HEADER,
    IS_PRODUCTION,
    COOKIES_SECURE,
    SECURITY_HEADERS,
    LoginRequest,
    RefreshRequest,
    TokenResponse,
    UserInfo,
    _USERS,
    _get_client_ip,
    check_rate_limit,
    clear_auth_cookies,
    clear_login_attempts,
    revoquer_rafraichissements,
    MAX_LOGIN_ATTEMPTS,
    audit,
    purge_security_stores,
    count_revoked,
    audit_entries,
    purger_audit,
    verifier_integrite_audit,
    cleanup_expired_sessions,
    create_access_token,
    create_refresh_token,
    create_session,
    decode_refresh_token,
    revoke_access_token,
    create_handoff_token,
    consume_handoff_token,
    destroy_sessions_of,
    all_sessions,
    generate_csrf_token,
    get_current_user,
    get_lockout_remaining,
    get_rate_limit_headers,
    is_login_locked,
    is_reset_locked,
    get_reset_lockout_remaining,
    record_failed_reset,
    clear_reset_attempts,
    is_token_revoked,
    record_failed_login,
    verifier_a_temps_constant,
    set_user_password,
    get_user_email,
    request_fingerprint,
    require_role,
    revoke_token,
    sanitize_input,
    hash_password,
    set_auth_cookies,
    set_csrf_cookie,
    validate_csrf,
)
from src.db.database import AlertDatabase

MODELS_DIR = PROJECT_ROOT / "models"
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "alerts.db"

# L'etat de service vit sur `app.state`, pose par le cycle de vie, et parvient
# aux gestionnaires par injection (`obtenir_db`, `obtenir_service`). Il etait
# porte par deux variables globales de module, ce qui avait deux defauts.
#
# La dependance etait implicite : rien dans la signature d'un gestionnaire ne
# disait qu'il avait besoin de la base, et un appel sur une application non
# amorcee levait `AttributeError` sur `None` -- donc un 500 opaque -- au lieu
# d'un 503 qui nomme la cause.
#
# Surtout, l'arret du cycle de vie les remettait a `None`. L'application etant
# partagee par toute la suite de tests, la fermeture d'un **second** cycle de
# vie detruisait l'etat du premier et cassait cinq tests d'autres modules
# (section 37.5). Cette remise a zero ne liberait rien : `AlertDatabase` ouvre
# une connexion par appel, il n'y avait ni connexion ni descripteur a fermer.
# C'etait une ceremonie sans objet, au prix d'un defaut reel.
_sample_stats: Optional[dict] = None


# ═══════════════════════════════════════════════════════════
# MIDDLEWARE: Security Headers (Cloudflare recommended)
# ═══════════════════════════════════════════════════════════


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Injects Cloudflare-recommended security headers on every response."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        for header, value in SECURITY_HEADERS.items():
            response.headers[header] = value

        if IS_PRODUCTION:
            response.headers["Strict-Transport-Security"] = HSTS_HEADER

        response.headers["X-Request-ID"] = request_fingerprint(request)

        return response


# ═══════════════════════════════════════════════════════════
# MIDDLEWARE: Rate Limiting (sliding window per IP)
# ═══════════════════════════════════════════════════════════


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-IP rate limiting with Cloudflare-style headers."""

    async def dispatch(self, request: Request, call_next):
        if not check_rate_limit(request):
            ip = _get_client_ip(request)
            log.warning("Rate limit exceeded: ip=%s path=%s", ip, request.url.path)
            return Response(
                content='{"detail":"Too many requests. Retry later."}',
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                media_type="application/json",
                headers={
                    "Retry-After": "60",
                    **get_rate_limit_headers(request),
                },
            )

        response = await call_next(request)
        for k, v in get_rate_limit_headers(request).items():
            response.headers[k] = v
        return response


# ═══════════════════════════════════════════════════════════
# MIDDLEWARE: CSRF Validation (double-submit cookie)
# ═══════════════════════════════════════════════════════════


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit cookie CSRF protection for state-changing methods."""

    async def dispatch(self, request: Request, call_next):
        if not validate_csrf(request):
            log.warning(
                "CSRF validation failed: ip=%s path=%s method=%s",
                _get_client_ip(request), request.url.path, request.method,
            )
            return Response(
                content='{"detail":"CSRF token missing or invalid"}',
                status_code=status.HTTP_403_FORBIDDEN,
                media_type="application/json",
            )
        return await call_next(request)


# ═══════════════════════════════════════════════════════════
# MIDDLEWARE: Request Logging & Audit Trail
# ═══════════════════════════════════════════════════════════


class AuditLogMiddleware(BaseHTTPMiddleware):
    """Logs every request for security audit trail."""

    async def dispatch(self, request: Request, call_next):
        start = time.time()
        ip = _get_client_ip(request)

        response = await call_next(request)

        duration_ms = (time.time() - start) * 1000
        log.info(
            "AUDIT | %s %s | ip=%s | status=%d | %.1fms | ua=%s",
            request.method,
            request.url.path,
            ip,
            response.status_code,
            duration_ms,
            (request.headers.get("user-agent", "")[:80]),
        )
        return response


# ═══════════════════════════════════════════════════════════
# LIFESPAN
# ═══════════════════════════════════════════════════════════


def obtenir_db(request: Request) -> AlertDatabase:
    """La base d'alertes de l'application. 503 si le cycle de vie n'a pas tourne."""
    db = getattr(request.app.state, "db", None)
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Base de donnees indisponible : l'API n'a pas fini de demarrer.",
        )
    return db


def obtenir_service(request: Request) -> FraudDetectionService:
    """Le service de scoring. 503 tant qu'aucun modele n'est charge."""
    service = getattr(request.app.state, "service", None)
    if service is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Model not loaded. Train the model first.",
        )
    return service


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting FraudScore API (secured) ...")
    db = AlertDatabase(DB_PATH)
    app.state.db = db
    app.state.service = None
    log.info("Database connected: %s", DB_PATH)

    if FraudDetectionService.model_available(MODELS_DIR):
        app.state.service = FraudDetectionService(
            model_path=MODELS_DIR / "best_model.joblib",
            feature_names_path=MODELS_DIR / "feature_names.json",
            graph_features_path=DATA_DIR / "processed" / "graph_features.parquet",
            node2vec_path=DATA_DIR / "processed" / "node2vec_embeddings.parquet",
            frequency_dir=DATA_DIR / "processed",
        )
        log.info("Model loaded: %s", MODELS_DIR / "best_model.joblib")
    else:
        log.warning("No trained model found in %s", MODELS_DIR)

    service = app.state.service
    _rattacher_titulaires(db)

    sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
    if sample_path.exists() and service and db.count_alerts() == 0:
        log.info("Seeding alerts from sample ...")
        _seed_alerts_from_sample(sample_path, db, service)
        log.info("Seeded %d alerts", db.count_alerts())

    if not IS_PRODUCTION:
        _preparer_dossier_demo(db)

    purge = asyncio.create_task(_purger_audit_periodiquement(db))

    log.info("API ready — security layers active")
    yield
    purge.cancel()
    cleanup_expired_sessions()
    log.info("Shutting down API")
    # L'etat n'est pas detruit ici : rien n'est a liberer -- `AlertDatabase`
    # ouvre une connexion par appel -- et le detruire cassait l'application
    # partagee des qu'un second cycle de vie se fermait (section 37.5).


# Retention du journal d'audit, en jours ; 0 desactive la purge.
AUDIT_RETENTION_JOURS = int(os.getenv("AUDIT_RETENTION_JOURS", "90"))

# Accuses de lecture acceptes en un appel : borne le cout d'un "tout marquer
# comme lu" sur un gros perimetre, et le gaspillage d'une requete forgee.
_NOTIF_MAX_PAR_APPEL = 500


async def _purger_audit_periodiquement(db: AlertDatabase,
                                       intervalle_s: float = 86400) -> None:
    """Purge le journal d'audit au demarrage puis chaque jour.

    `purger_audit` existait mais n'etait appele par rien : le journal grossissait
    indefiniment. La purge consigne ce qu'elle retire et rescelle la chaine.
    """
    if AUDIT_RETENTION_JOURS <= 0:
        return
    while True:
        try:
            n = await asyncio.to_thread(purger_audit, AUDIT_RETENTION_JOURS)
            if n:
                log.info("Journal d'audit : %d entree(s) de plus de %d jours purgee(s)",
                         n, AUDIT_RETENTION_JOURS)
        except Exception:  # une purge ratee ne doit pas arreter l'API
            log.exception("Purge du journal d'audit en echec")
        try:
            # Les accuses de lecture portent `updated_at` : une alerte souvent
            # modifiee en accumule, et une alerte supprimee laisse les siens.
            if db is not None:
                n = await asyncio.to_thread(db.purger_accuses_orphelins)
                if n:
                    log.info("Notifications : %d accuse(s) de lecture orphelin(s) purge(s)", n)
        except Exception:
            log.exception("Purge des accuses de lecture en echec")
        await asyncio.sleep(intervalle_s)


def _preparer_dossier_demo(db: AlertDatabase) -> None:
    """Rattache un dossier du client de demonstration a l'analyste de demonstration.

    Les analystes sont tires au hasard a l'amorcage : aucune alerte du compte
    client n'etait assignee a l'analyste, et une contestation faite en
    demonstration n'etait vue par personne. Les deux comptes viennent du
    registre des utilisateurs, rien n'est code en dur ici.
    """
    compte = (_USERS.get("client") or {}).get("account", "")
    analyste = (_USERS.get("analyst") or {}).get("analyst_name", "")
    alerte = db.assurer_dossier_demo(compte, analyste)
    if alerte:
        log.info("Demonstration : %s (compte %s) assignee a %s", alerte, compte, analyste)


def _rattacher_titulaires(db: AlertDatabase) -> None:
    """Rattache les dossiers anterieurs a leur titulaire, par identifiant.

    Les alertes creees avant la section 42 ne portent qu'un nom d'affichage.
    Celles dont le nom correspond a un compte du registre recoivent son
    identifiant ; les autres restent telles quelles -- et c'est voulu.

    L'amorcage de la demonstration tire des analystes au hasard parmi
    « A.Benali », « S.Ould » et « F.Mansouri », dont un seul existe au
    registre : 138 dossiers sont assignes a des analystes sans compte. Leur
    inventer un identifiant serait fabriquer une donnee fausse. Ils restent
    sans titulaire resolu, ce qui les rend inappropriables.
    """
    rattaches = sans_compte = 0
    for alerte in db.get_alerts(limit=100000):
        if (alerte.get("analyst_username") or "").strip():
            continue
        nom = (alerte.get("analyst") or "").strip()
        if not nom:
            continue
        username = compte_du_nom_affiche(nom, _USERS)
        if username:
            db.update_alert(alerte["alert_id"], {"analyst_username": username})
            rattaches += 1
        else:
            sans_compte += 1

    if rattaches or sans_compte:
        log.info(
            "Titulaires rattaches : %d dossier(s) ; %d assigne(s) a un analyste "
            "absent du registre, laisses en l'etat", rattaches, sans_compte,
        )


def _seed_alerts_from_sample(sample_path: Path, db: AlertDatabase,
                             service: FraudDetectionService) -> None:
    df = pd.read_parquet(sample_path)
    scored = service.score_transactions(df) if "ml_score" not in df.columns else df
    alerts_df = service.get_alerts(scored)
    if not alerts_df.empty:
        records = alerts_df.to_dict("records")
        for r in records:
            r["timestamp"] = str(r.get("timestamp", ""))
        db.insert_alerts(records)


# ═══════════════════════════════════════════════════════════
# APP
# ═══════════════════════════════════════════════════════════

app = FastAPI(
    title="FraudScore API",
    description="API de detection de fraude bancaire — securisee",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs" if not IS_PRODUCTION else None,
    redoc_url="/redoc" if not IS_PRODUCTION else None,
    openapi_url="/openapi.json" if not IS_PRODUCTION else None,
)

# ── Middleware stack (order matters: last added = first executed) ──

# HTTPS : l'API ne chiffre rien elle-meme. En production elle doit etre placee
# derriere une terminaison TLS (reverse proxy), faute de quoi jetons et cookies
# circulent en clair. L'ecart est signale au demarrage plutot que tu.
if IS_PRODUCTION and not COOKIES_SECURE:
    log.warning("Production sans cookies Secure : TLS absent ou mal configure.")
if not IS_PRODUCTION:
    log.warning("Mode developpement : HTTP en clair, cookies sans attribut Secure.")

app.add_middleware(
    TrustedHostMiddleware,
    # Starlette n'accepte le joker qu'en tete de domaine : "10.*" et "192.168.*"
    # levaient une AssertionError a la premiere requete, rendant toute l'API 500.
    # "::1" : la boucle locale IPv6. `localhost` se resolvant d'abord en ::1,
    # une API lancee avec --host :: recevait un Host "[::1]" refuse en 400.
    allowed_hosts=["localhost", "127.0.0.1", "::1", "*.fraudscore.local"],
    # Une adresse IPv6 litterale ne peut pas etre autorisee ici :
    # TrustedHostMiddleware coupe l'en-tete Host au premier « : », de sorte
    # que « [::1]:8010 » devient « [ ». Aucune entree ne correspond, et la
    # reponse est 400. L'API doit donc etre jointe par son nom
    # (http://localhost:8010), jamais par http://[::1]:8010.
)

# Redirection HTTPS, desactivee par defaut : en local le serveur est en clair.
# ENFORCE_HTTPS=1 derriere une terminaison TLS refuse tout trafic non chiffre.
if os.getenv("ENFORCE_HTTPS", "0") == "1":
    from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware

    app.add_middleware(HTTPSRedirectMiddleware)
    log.info("Redirection HTTPS active")

app.add_middleware(AuditLogMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(CSRFMiddleware)

# CORS ajoute en DERNIER, donc execute en PREMIER : sans cela, un rejet CSRF,
# 429 ou 401 court-circuitait la pile avant CORS et partait sans en-tete
# Access-Control-Allow-Origin. Le navigateur affichait alors une erreur CORS
# trompeuse a la place du vrai code d'erreur.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Request-ID"],
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
    max_age=600,
)


# ═══════════════════════════════════════════════════════════
# ERREURS NON PREVUES
# ═══════════════════════════════════════════════════════════


@app.exception_handler(Exception)
async def erreur_non_prevue(request: Request, exc: Exception) -> JSONResponse:
    """Rend un 500 en JSON au lieu de laisser l'exception traverser la pile.

    Sans ce gestionnaire, une exception remontait a travers `BaseHTTPMiddleware`
    et la connexion etait reinitialisee : `fetch` echouait sans reponse HTTP, et
    le front affichait « Le serveur ne repond pas » — alors que le serveur
    repondait, et venait d'echouer. La meprise s'est produite deux fois, pour
    deux defauts sans rapport : un mot de passe de plus de 72 octets
    (section 34.3) et la confirmation de reinitialisation (section 35.1). Dans
    les deux cas elle a fait chercher du cote du reseau.

    Le corps ne dit rien de l'erreur elle-meme — type, trace et chemin
    n'apprendraient qu'a un attaquant — mais porte l'identifiant de requete, qui
    permet de retrouver la trace dans le journal. La trace, elle, y est ecrite
    en entier.
    """
    identifiant = request_fingerprint(request)
    log.exception("Erreur non prevue | %s %s | requete=%s",
                  request.method, request.url.path, identifiant)
    audit("erreur_serveur", ip=_get_client_ip(request),
          details={"chemin": request.url.path, "methode": request.method,
                   "type": type(exc).__name__, "requete": identifiant})
    # Ce gestionnaire est installe dans `ServerErrorMiddleware`, qui enveloppe
    # toute la pile : la reponse ne repasse donc par aucun de nos intergiciels,
    # et n'hériterait ni des en-tetes de securite ni de CORS. Les deux sont
    # reposes ici.
    #
    # CORS surtout : sans `Access-Control-Allow-Origin`, le navigateur masque le
    # 500 derriere une erreur CORS trompeuse — le defaut de la section 13, qui
    # reapparaitrait ici meme.
    entetes = dict(SECURITY_HEADERS)
    entetes["X-Request-ID"] = identifiant
    origine = request.headers.get("origin")
    if origine in ALLOWED_ORIGINS:
        entetes["Access-Control-Allow-Origin"] = origine
        entetes["Access-Control-Allow-Credentials"] = "true"
        entetes["Vary"] = "Origin"

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Erreur interne du serveur. L'incident est journalise.",
                 "request_id": identifiant},
        headers=entetes,
    )


# ═══════════════════════════════════════════════════════════
# AUTH ENDPOINTS
# ═══════════════════════════════════════════════════════════


def _secu_attempts(ip: str, compte: str) -> int:
    """Nombre de tentatives recentes, IP ou compte, pour informer l'utilisateur."""
    from src.api.security import _secu, LOGIN_LOCKOUT_SECONDS
    return max(_secu.count_attempts(ip, "ip", LOGIN_LOCKOUT_SECONDS),
               _secu.count_attempts(compte, "compte", LOGIN_LOCKOUT_SECONDS))


@app.post("/api/auth/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, response: Response):
    ip = _get_client_ip(request)

    if is_login_locked(ip, body.username):
        remaining = get_lockout_remaining(ip, body.username)
        log.warning("Login locked out: ip=%s remaining=%ds", ip, remaining)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account locked. Retry in {remaining} seconds.",
            headers={"Retry-After": str(remaining)},
        )

    user = _USERS.get(body.username)
    if not user or not user.get("active"):
        # Verification factice avant de refuser : sans elle, un compte inconnu
        # recevait sa reponse en 4 ms contre 172 ms pour un compte connu, ce qui
        # suffisait a dresser la liste des comptes sans deviner un mot de passe.
        verifier_a_temps_constant(body.password, None)
        record_failed_login(ip, body.username)
        audit("login_echoue", cible=body.username, ip=ip,
              details={"motif": "compte inconnu ou desactive"})
        log.warning("Login failed (unknown user): ip=%s user=%s", ip, body.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if not verifier_a_temps_constant(body.password, user["password_hash"]):
        record_failed_login(ip, body.username)
        audit("login_echoue", cible=body.username, ip=ip,
              details={"motif": "mot de passe incorrect"})
        attempts_left = MAX_LOGIN_ATTEMPTS - _secu_attempts(ip, body.username)
        log.warning(
            "Login failed (bad password): ip=%s user=%s attempts_left=%d",
            ip, body.username, max(0, attempts_left),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    clear_login_attempts(ip, body.username)
    audit("login_reussi", acteur=body.username, ip=ip)

    access_token = create_access_token(body.username, user["role"])
    refresh_token = create_refresh_token(body.username)

    ua = request.headers.get("user-agent", "")
    session_id = create_session(body.username, ip, ua)

    set_auth_cookies(response, access_token, refresh_token)

    csrf_token = generate_csrf_token()
    set_csrf_cookie(response, csrf_token)

    log.info("Login success: user=%s ip=%s session=%s", body.username, ip, session_id[:8])

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@app.post("/api/auth/refresh", response_model=TokenResponse)
async def refresh_tokens(body: RefreshRequest, response: Response):
    payload = decode_refresh_token(body.refresh_token)
    user_id = payload["sub"]

    old_jti = payload.get("jti")
    if old_jti:
        revoke_token(old_jti)

    # decode_refresh_token a verifie que le compte existe et reste actif. Le
    # role vient du registre : l'ancien repli sur "analyst" delivrait un jeton
    # d'analyste pour un compte supprime.
    role = _USERS[user_id]["role"]

    access_token = create_access_token(user_id, role)
    refresh_token = create_refresh_token(user_id)

    set_auth_cookies(response, access_token, refresh_token)

    csrf_token = generate_csrf_token()
    set_csrf_cookie(response, csrf_token)

    log.info("Token refresh: user=%s", user_id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
    )


@app.post("/api/auth/logout")
async def logout(
    response: Response,
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False)),
    user: UserInfo = Depends(get_current_user),
):
    # Supprimer les cookies ne suffit pas : avec un front qui porte le jeton en
    # en-tete Bearer, celui-ci resterait valable jusqu'a son expiration.
    if credentials:
        revoke_access_token(credentials.credentials)
    # Le jeton de rafraichissement n'est pas presente a la deconnexion : sans
    # revocation par compte, il restait utilisable 24 h apres le logout.
    revoquer_rafraichissements(user.user_id)
    destroy_sessions_of(user.user_id)
    clear_auth_cookies(response)
    audit("deconnexion", acteur=user.user_id)
    log.info("Logout: user=%s", user.user_id)
    return {"detail": "Logged out successfully"}


# ═══════════════════════════════════════════════════════════
# REINITIALISATION DU MOT DE PASSE — comptes clients
# ═══════════════════════════════════════════════════════════

# Le service vit ici, avec le registre et la fonction de hachage de l'API. Son
# coeur (duree de vie, plafond d'essais, usage unique) est dans
# src/api/reset_mdp.py, verifiable sans serveur ni compte reel.
# `set_user_password` hache, enregistre, revoque les jetons du compte et ferme
# ses sessions (security.py). Passer par elle plutot que d'ecrire dans le
# registre garantit qu'une reinitialisation par code a exactement les memes
# effets qu'une reinitialisation faite depuis l'ecran Supervision.
_reset = ServiceReinitialisation(
    registre=_USERS, enregistrer=set_user_password,
)

# Canal de remise du code. Inactif tant que `FRAUDSCORE_SMTP_HOTE` n'est pas
# renseigne : le code retombe alors dans le terminal, comme avant, afin que la
# demonstration tienne sur une machine sans acces SMTP.
_messagerie = Messagerie()


def _journaliser_code(username: str, code: str) -> None:
    """Affiche le code dans le terminal du serveur.

    Reste le canal de secours quand la messagerie est inactive ou que le compte
    n'a pas d'adresse enregistree. Sans cela, activer la messagerie a moitie
    -- un hote configure, mais un compte sans adresse -- rendrait la
    reinitialisation impossible sans aucune trace exploitable.
    """
    log.warning(
        "\n%s\n  CODE DE REINITIALISATION\n  compte : %s\n  code   : %s\n"
        "  valide : %d minutes\n%s",
        "=" * 46, username, code, reset_mdp.CODE_TTL // 60, "=" * 46,
    )


def _remettre_code(username: str, code: str, adresse: str) -> None:
    """Envoie le code, hors de la boucle d'evenements.

    `smtplib` est bloquant : appele directement dans la coroutine de la route,
    il immobiliserait tout le serveur le temps de la poignee de main TLS. Cette
    fonction est donc confiee a un fil d'execution, et son resultat ne part
    qu'au journal -- la reponse HTTP est deja rendue.
    """
    envoi = _messagerie.envoyer_code(adresse, code, reset_mdp.CODE_TTL // 60)
    if envoi.envoye:
        # L'adresse n'est pas journalisee en entier : le journal est consulte
        # par les administrateurs, l'adresse appartient au client.
        log.info("Code de reinitialisation remis par courriel (compte=%s, %s)",
                 username, _masquer(adresse))
    else:
        log.warning("Envoi du code impossible (compte=%s) : %s — repli sur le "
                    "terminal", username, envoi.motif)
        _journaliser_code(username, code)


def _masquer(adresse: str) -> str:
    """`client@example.com` devient `c****@example.com`."""
    local, _, domaine = adresse.partition("@")
    if not domaine:
        return "adresse malformee"
    return f"{local[:1]}{'*' * max(len(local) - 1, 1)}@{domaine}"

# Reponse unique, quel que soit le compte vise. Annoncer « compte inconnu »
# ferait de cette page un annuaire des comptes, et « reserve aux clients »
# revelerait le role de chacun.
_RESET_REPONSE_NEUTRE = (
    "Si ce compte peut etre reinitialise de cette facon, un code a six chiffres "
    "vient d'etre remis a son titulaire."
)


@app.post("/api/auth/reset/request", response_model=ResetResponse)
async def reset_demander(body: ResetDemandeRequest, request: Request):
    """Demande un code de reinitialisation, reservee aux comptes clients.

    Le code est affiche dans le **terminal du serveur**, a la place de l'envoi
    par SMS ou courriel d'un deploiement reel. C'est la seule piece absente de
    la procedure : duree de vie, plafond d'essais, usage unique et
    non-enumeration sont ceux qu'on garderait en production.
    """
    username = sanitize_input(body.username, 64).strip()
    ip = _get_client_ip(request)

    # Meme compteur que la connexion : sans cela, cette page offrirait un canal
    # de devinette d'identifiants a l'abri du verrouillage.
    # Compteur propre a la reinitialisation : une saisie refusee ici ne doit
    # pas verrouiller l'acces a la connexion (src/api/security.py).
    if is_reset_locked(ip, username):
        restant = get_reset_lockout_remaining(ip, username)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop de tentatives. Reessayez dans {restant} secondes.",
            headers={"Retry-After": str(restant)},
        )

    resultat = _reset.demander(username)
    audit("reset_demande", acteur=username, ip=ip,
          details={"accepte": resultat.accepte, "motif": resultat.motif})

    if resultat.accepte:
        # `destination` applique la redirection de demonstration quand elle est
        # configuree : le code part alors meme si le compte n'a pas d'adresse.
        adresse = _messagerie.destination(get_user_email(username))
        if _messagerie.active and adresse:
            # En tache de fond : la reponse part tout de suite, et elle est
            # ainsi rendue dans le meme delai qu'un compte inconnu. Attendre
            # l'envoi ferait de la duree de reponse un indicateur de
            # l'existence du compte, ce que la reponse neutre s'emploie
            # precisement a taire.
            asyncio.create_task(
                asyncio.to_thread(_remettre_code, username, resultat.code,
                                  adresse))
        else:
            motif = ("messagerie non configuree" if not _messagerie.active
                     else "aucune adresse enregistree pour ce compte")
            log.warning("Remise par courriel impossible (%s) — repli sur le "
                        "terminal", motif)
            _journaliser_code(username, resultat.code)
    else:
        record_failed_reset(ip, username)
        log.warning("Demande de reinitialisation sans suite (%s)", resultat.motif)

    return ResetResponse(message=_RESET_REPONSE_NEUTRE)


@app.post("/api/auth/reset/confirm", response_model=ResetResponse)
async def reset_confirmer(body: ResetConfirmeRequest, request: Request):
    """Verifie le code et applique le nouveau mot de passe."""
    username = sanitize_input(body.username, 64).strip()
    code = sanitize_input(body.code, 16).strip()
    ip = _get_client_ip(request)

    # Compteur propre a la reinitialisation : une saisie refusee ici ne doit
    # pas verrouiller l'acces a la connexion (src/api/security.py).
    if is_reset_locked(ip, username):
        restant = get_reset_lockout_remaining(ip, username)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop de tentatives. Reessayez dans {restant} secondes.",
            headers={"Retry-After": str(restant)},
        )

    # Le mot de passe n'est pas passe a sanitize_input : la fonction retire des
    # caracteres, ce qui enregistrerait une empreinte differente de ce que le
    # client a saisi, et l'empecherait de se reconnecter.
    resultat = _reset.confirmer(username, code, body.new_password)
    audit("reset_confirme", acteur=username, ip=ip,
          details={"accepte": resultat.accepte, "motif": resultat.motif})

    if not resultat.accepte:
        record_failed_reset(ip, username)
        # Le motif est rendu ici : a ce stade le demandeur detient deja un code,
        # et « code expire » ou « trois essais restants » lui est necessaire.
        # Aucune de ces reponses ne dit si le compte existe.
        raise HTTPException(status_code=400, detail=resultat.motif)

    clear_reset_attempts(ip, username)
    log.info("Mot de passe reinitialise par code: user=%s", username)
    return ResetResponse(message="Mot de passe change. Vous pouvez vous connecter.")


# ═══════════════════════════════════════════════════════════
# PUBLIC ENDPOINTS
# ═══════════════════════════════════════════════════════════


@app.get("/health")
async def health(request: Request):
    # La sonde ne depend pas de `obtenir_service` : elle doit repondre 200 et
    # dire `model_loaded: false`, non refuser 503. C'est tout son objet.
    return {
        "status": "ok",
        "model_loaded": getattr(request.app.state, "service", None) is not None,
        "security": "enabled",
        "version": "2.0.0",
    }


@app.get("/api/csrf-token")
async def get_csrf_token(response: Response):
    token = generate_csrf_token()
    set_csrf_cookie(response, token)
    return {"csrf_token": token}


@app.post("/api/auth/handoff")
async def handoff(user: UserInfo = Depends(get_current_user)):
    """Jeton a usage unique permettant au dashboard Streamlit de reprendre la
    session ouverte dans le front React, sans redemander le mot de passe."""
    return {"handoff_token": create_handoff_token(user.user_id)}


@app.post("/api/auth/handoff/consume")
async def handoff_consume(body: dict):
    """Consomme le jeton. Appele par le serveur Streamlit, pas par le navigateur."""
    user_id = consume_handoff_token(str(body.get("token", "")))
    if not user_id:
        raise HTTPException(status_code=401, detail="Handoff token invalid or expired")
    entry = _USERS.get(user_id, {})
    if not entry.get("active"):
        raise HTTPException(status_code=401, detail="Account unknown or disabled")
    role = entry.get("role", "analyst")
    return {
        "username": user_id,
        "role": role,
        "account": entry.get("account", ""),
        "analyst_name": entry.get("analyst_name", ""),
        # Le dashboard interroge l'API en son nom : il lui faut un jeton, qu'il
        # ne peut pas obtenir autrement puisqu'il ne connait pas le mot de passe.
        "access_token": create_access_token(user_id, role),
        # Le jeton d'acces expire en 15 minutes : sans jeton de
        # rafraichissement, le dashboard tombait en erreur passe ce delai.
        "refresh_token": create_refresh_token(user_id),
    }


@app.get("/api/auth/me")
async def me(user: UserInfo = Depends(get_current_user)):
    """Identite de l'appelant : le front en a besoin pour router selon le role."""
    entry = _USERS.get(user.user_id, {})
    return {
        "username": user.user_id,
        "role": user.role,
        # Un client n'est rattache qu'a son propre compte bancaire.
        "account": entry.get("account", ""),
        "analyst_name": entry.get("analyst_name", ""),
    }


# ═══════════════════════════════════════════════════════════
# PROTECTED ENDPOINTS — require authentication
# ═══════════════════════════════════════════════════════════


@app.post("/api/predict", response_model=PredictResponse)
@app.post("/predict", response_model=PredictResponse, include_in_schema=False, deprecated=True)
async def predict(
    req: PredictRequest,
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
    service: FraudDetectionService = Depends(obtenir_service),
):

    log.info("POST /predict — user=%s transactions=%d", user.user_id, len(req.transactions))
    df = pd.DataFrame([t.model_dump() for t in req.transactions])
    scored = service.score_transactions(df)
    n_risky = int((scored["risk_level"] != "FAIBLE").sum())
    log.info("Scored %d transactions (%d risky) by user=%s", len(scored), n_risky, user.user_id)

    items = [
        ScoredTransaction(
            step=int(row["step"]),
            type=str(row["type"]),
            amount=float(row["amount"]),
            nameOrig=str(row["nameOrig"]),
            nameDest=str(row["nameDest"]),
            ml_score=float(row["ml_score"]),
            risk_level=str(row["risk_level"]),
        )
        for _, row in scored.iterrows()
    ]

    # Prefixe horodate : les identifiants de l'amorcage commencent tous a
    # ALT-1000, et `INSERT OR IGNORE` perdait en silence toute alerte predite
    # qui retombait sur un numero deja pris. Le tirage de statut et d'analyste
    # est reserve a la demonstration (voir `get_alerts`).
    alerts_df = service.get_alerts(
        scored,
        prefixe=f"ALT-P{datetime.now(timezone.utc):%Y%m%d%H%M%S%f}-",
        premier=1,
        amorcage=False,
    )
    if not alerts_df.empty:
        records = alerts_df.to_dict("records")
        for r in records:
            r["timestamp"] = str(r.get("timestamp", ""))
        db.insert_alerts(records)
        log.info("Enregistre %d alerte(s) issues de /predict", len(records))

    return PredictResponse(count=len(items), scored_transactions=items)


async def _hors_client(user: UserInfo = Depends(get_current_user)) -> UserInfo:
    """Ferme au seul client une description du dispositif.

    /model/info decrit le modele — variables, seuil, version — et non des
    transactions. L'administrateur y a donc acces au titre du controle des
    artefacts, alors qu'il n'a plus acces aux lignes nominatives : la frontiere
    passe entre le dispositif et les donnees, pas entre les roles.

    C'est une dependance, et non un appel dans le corps : FastAPI resout les
    dependances dans l'ordre de la signature, donc le role est juge avant que
    `obtenir_service` ne reponde 503. Sans modele charge, un client recevait
    503 et apprenait ainsi l'etat du dispositif.
    """
    if user.role == "client":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role 'client' not authorized for this resource.",
        )
    return user


def _exiger_donnees_nominatives(user: UserInfo, request: Request) -> str:
    """Refuse les lignes nominatives a qui n'a pas de dossier a instruire.

    L'administrateur exploite la plateforme ; il n'instruit rien. Il conserve
    /stats, qui ne rend que des agregats. Le refus est journalise : une
    tentative repetee est en soi un signal.
    """
    if peut_voir_donnees_globales(user.role) or user.role == "client":
        return _USERS.get(user.user_id, {}).get("account", "")
    audit("acces_refuse_donnees", acteur=user.user_id, ip=_get_client_ip(request),
          details={"role": user.role, "motif": "role sans perimetre d'instruction"})
    raise HTTPException(
        status_code=403,
        detail=(f"Role '{user.role}' n'a pas de perimetre d'instruction. "
                "Les agregats restent disponibles sur /stats."),
    )


@app.get("/api/alerts", response_model=AlertListResponse)
@app.get("/alerts", response_model=AlertListResponse, include_in_schema=False, deprecated=True)
async def list_alerts(
    request: Request,
    risk_level: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    if risk_level:
        risk_level = sanitize_input(risk_level, 20)
    if status_filter:
        status_filter = sanitize_input(status_filter, 20)

    filters = {}
    if risk_level:
        filters["risk_level"] = risk_level
    if status_filter:
        filters["status"] = status_filter

    compte_appelant = _exiger_donnees_nominatives(user, request)

    # Un client recoit ses propres alertes, filtrees ici : l'endpoint n'est plus
    # ferme, sinon son espace ne pourrait pas etre servi par l'API.
    if user.role == "client":
        compte = compte_appelant
        toutes = pd.DataFrame(db.get_alerts(filters=filters or None, limit=5000))
        siennes = filtrer_alertes(toutes, "client", compte) if not toutes.empty else toutes
        page = siennes.iloc[offset:offset + limit]
        audit("consultation_alertes", acteur=user.user_id, ip=_get_client_ip(request),
              details={"lignes": int(len(page)), "perimetre": compte})
        return AlertListResponse(
            total=int(len(siennes)),
            alerts=[AlertResponse(**r) for r in enregistrements(page)],
        )

    rows = db.get_alerts(filters=filters or None, limit=limit, offset=offset)
    total = db.count_alerts(filters=filters or None)
    audit("consultation_alertes", acteur=user.user_id, ip=_get_client_ip(request),
          details={"lignes": len(rows), "perimetre": "global", "filtres": filters or None})
    return AlertListResponse(total=total, alerts=[AlertResponse(**r) for r in rows])


@app.get("/api/alerts/{alert_id}", response_model=AlertResponse)
@app.get("/alerts/{alert_id}", response_model=AlertResponse, include_in_schema=False, deprecated=True)
async def get_alert(
    alert_id: str,
    request: Request,
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    alert_id = sanitize_input(alert_id, 50)
    row = db.get_alert(alert_id)
    if not row:
        raise HTTPException(404, f"Alert {alert_id} not found")
    # 404 et non 403 : un 403 confirmerait l'existence de la ressource.
    compte = _USERS.get(user.user_id, {}).get("account", "")
    if not alerte_visible(row, user.role, compte):
        audit("consultation_refusee", acteur=user.user_id, cible=alert_id,
              ip=_get_client_ip(request))
        raise HTTPException(404, f"Alert {alert_id} not found")
    audit("consultation_alerte", acteur=user.user_id, cible=alert_id,
          ip=_get_client_ip(request))
    return AlertResponse(**row)


def _verifier_actions_dossier(user: UserInfo, profil: dict,
                              existing: dict, updates: dict) -> None:
    """Restrictions d'ecriture des roles qui instruisent un dossier.

    Trois regles, declarees dans `ACCES_ACTIONS` de src/api/authz.py :

    - qui n'instruit pas (l'administrateur) ne modifie aucun dossier ;
    - s'attribuer un dossier libre est a la portee de tout analyste, mais le
      donner a quelqu'un d'autre est l'acte de repartir la charge, donc celui
      du responsable ;
    - clore un dossier conteste par son titulaire revient au responsable :
      l'analyste qui a instruit n'arbitre pas la contestation de sa propre
      decision.
    """
    if not peut("commenter", user.role):
        raise HTTPException(
            status_code=403,
            detail=(f"Role '{user.role}' n'instruit pas de dossier. "
                    "La modification des alertes revient a la cellule fraude."),
        )

    if "analyst" in updates:
        vise_affiche = (updates["analyst"] or "").strip()
        actuel_affiche = (existing.get("analyst") or "").strip()

        # La decision porte sur des identifiants de compte, plus sur des noms
        # d'affichage. Comparer les noms liait l'autorisation a une etiquette
        # modifiable : renommer un analyste lui retirait le droit d'agir sur
        # ses propres dossiers, et deux homonymes etaient indistinguables
        # (section 42).
        vise = compte_du_nom_affiche(vise_affiche, _USERS)
        actuel = titulaire_du_dossier(existing, _USERS)
        soi = user.user_id

        # Le formulaire renvoie l'analyste affiche meme s'il n'a pas change :
        # le comparer a l'appelant refusait tout commentaire sur le dossier
        # d'un collegue. Seul un changement d'affectation est controle.
        if vise_affiche != actuel_affiche and not peut("reaffecter", user.role):
            # Sans le droit de reaffecter, deux mouvements seulement : prendre
            # a son nom un dossier libre, ou rendre un dossier que l'on porte.
            # Auparavant, un analyste pouvait prendre le dossier d'un collegue,
            # directement ou en le liberant d'abord.
            #
            # « Libre » se juge sur le nom affiche et non sur l'identifiant :
            # un dossier assigne a un analyste absent du registre resout vers
            # une chaine vide, et le declarer libre permettrait de se
            # l'approprier.
            prend_un_libre = not actuel_affiche and vise and vise == soi
            rend_le_sien = actuel and actuel == soi and not vise_affiche
            if not (prend_un_libre or rend_le_sien):
                raise HTTPException(
                    status_code=403,
                    detail=("Un analyste ne peut que prendre un dossier libre a son nom "
                            "ou rendre le sien. La reaffectation revient au responsable."),
                )

    nouveau = updates.get("status")
    if (nouveau in STATUTS_CLOS and nouveau != existing.get("status")
            and not peut("clore_contestation", user.role)):
        if str(existing.get("client_response") or "").strip() == "contestee":
            raise HTTPException(
                status_code=403,
                detail=("Ce dossier est conteste par son titulaire : sa cloture "
                        "revient au responsable de la cellule."),
            )


@app.patch("/api/alerts/{alert_id}", response_model=AlertResponse)
@app.patch("/alerts/{alert_id}", response_model=AlertResponse, include_in_schema=False, deprecated=True)
async def update_alert(
    alert_id: str,
    body: AlertUpdate,
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    alert_id = sanitize_input(alert_id, 50)
    existing = db.get_alert(alert_id)
    if not existing:
        raise HTTPException(404, f"Alert {alert_id} not found")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        return AlertResponse(**existing)

    # Autorisation : l'endpoint acceptait jusqu'ici n'importe quelle modification
    # de n'importe quel appelant authentifie, y compris un client sur l'alerte
    # d'un tiers. Chaque role ne peut desormais modifier que ce qui le concerne.
    profil = _USERS.get(user.user_id, {})
    compte = profil.get("account", "")
    if user.role == "client":
        if not alerte_visible(existing, user.role, compte):
            raise HTTPException(404, f"Alert {alert_id} not found")
        interdits = set(updates) - {"client_response"}
        if interdits:
            raise HTTPException(
                status_code=403,
                detail=("Le client ne peut modifier que sa reponse "
                        f"(champs refuses : {', '.join(sorted(interdits))})."),
            )
        # Le dossier clos est tranche : la reponse ne peut plus en changer
        # l'issue. L'espace client masquait deja les boutons, l'API ne
        # l'interdisait pas.
        if existing.get("status") in STATUTS_CLOS:
            raise HTTPException(
                status_code=409,
                detail="Ce dossier est clos : la reponse du client ne peut plus etre modifiee.",
            )
    elif "client_response" in updates:
        raise HTTPException(
            status_code=403,
            detail="La reponse du client ne peut etre modifiee que par le client.",
        )
    else:
        _verifier_actions_dossier(user, profil, existing, updates)

    for k, v in updates.items():
        if isinstance(v, str):
            updates[k] = sanitize_input(v, 500)

    # Le client envoie un nom d'affichage ; la base garde aussi l'identifiant de
    # compte, qui seul fait autorite. Un nom qui ne correspond a aucun compte
    # laisse le champ vide plutot que d'inventer un titulaire : le dossier reste
    # alors assigne a l'affichage, et personne ne peut se l'approprier.
    if "analyst" in updates:
        updates["analyst_username"] = compte_du_nom_affiche(
            updates["analyst"], _USERS
        )

    db.update_alert(alert_id, updates)
    audit("modification_alerte", acteur=user.user_id, cible=alert_id,
          details={"champs": sorted(updates)})
    updated = db.get_alert(alert_id)

    # L'auteur d'une modification n'a pas a en etre notifie : la cle de
    # notification porte `updated_at`, si bien qu'enregistrer un commentaire
    # faisait reapparaitre l'alerte comme non lue a celui-la meme qui venait de
    # la traiter. Son accuse de lecture est pose d'office sur la nouvelle cle.
    db.marquer_lues(
        user.user_id,
        {cle_notification(alert_id, updated.get("updated_at")): alert_id},
    )
    log.info(
        "PATCH /alerts/%s by user=%s — updated: %s",
        alert_id, user.user_id, list(updates.keys()),
    )
    return AlertResponse(**updated)


@app.get("/api/notifications/reads", response_model=NotificationReadResponse)
async def notifications_reads(
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    """Accuses de lecture du compte appelant.

    Tous les roles y ont droit : chacun ne lit que les siens, le compte etant
    pris dans le jeton et jamais dans la requete.
    """
    return NotificationReadResponse(lues=sorted(db.notifications_lues(user.user_id)))


@app.post("/api/notifications/reads", response_model=NotificationReadResponse)
async def notifications_marquer(
    body: NotificationReadRequest,
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    """Marque des notifications lues ou non lues, pour le compte appelant."""
    lues = {
        sanitize_input(k, 120): sanitize_input(v, 50)
        for k, v in list(body.lues.items())[:_NOTIF_MAX_PAR_APPEL]
    }
    non_lues = [sanitize_input(k, 120) for k in body.non_lues[:_NOTIF_MAX_PAR_APPEL]]

    if lues:
        db.marquer_lues(user.user_id, lues)
    if non_lues:
        db.marquer_non_lues(user.user_id, non_lues)

    audit("notifications_lecture", acteur=user.user_id,
          details={"lues": len(lues), "non_lues": len(non_lues)})
    return NotificationReadResponse(lues=sorted(db.notifications_lues(user.user_id)))


@app.get("/api/model/info", response_model=ModelInfo)
@app.get("/model/info", response_model=ModelInfo, include_in_schema=False, deprecated=True)
async def model_info(
    user: UserInfo = Depends(_hors_client),
    service: FraudDetectionService = Depends(obtenir_service),
):
    info = service.get_model_info()
    return ModelInfo(**{k: info.get(k) for k in ModelInfo.model_fields})


_sample_cache: Optional[pd.DataFrame] = None


def _sample() -> pd.DataFrame:
    """Echantillon du dashboard, charge une fois et garde en memoire."""
    global _sample_cache
    if _sample_cache is None:
        chemin = DATA_DIR / "processed" / "dashboard_sample.parquet"
        _sample_cache = pd.read_parquet(chemin) if chemin.exists() else pd.DataFrame()
    return _sample_cache


@app.get("/api/transactions")
@app.get("/transactions", include_in_schema=False, deprecated=True)
async def transactions(
    request: Request,
    limit: int = Query(5000, ge=1, le=20000),
    offset: int = Query(0, ge=0),
    user: UserInfo = Depends(get_current_user),
):
    """Transactions du perimetre de l'appelant.

    Le filtrage vient de src/api/authz.py : un client ne recoit que les
    operations de son compte, les autres roles recoivent l'ensemble.
    """
    compte = _exiger_donnees_nominatives(user, request)
    df = _sample()
    if df.empty:
        return {"total": 0, "transactions": []}

    df = filtrer_transactions(df, user.role, compte)
    page = df.iloc[offset:offset + limit]
    # Acces a des donnees financieres nominatives : on trace qui consulte quoi.
    audit("consultation_transactions", acteur=user.user_id, ip=_get_client_ip(request),
          details={"lignes": int(len(page)), "perimetre": compte or "global",
                   "offset": offset})
    return {
        "total": int(len(df)),
        "transactions": json.loads(page.to_json(orient="records", date_format="iso")),
    }


@app.get("/api/stats", response_model=StatsResponse)
@app.get("/stats", response_model=StatsResponse, include_in_schema=False, deprecated=True)
async def stats(
    user: UserInfo = Depends(get_current_user),
    db: AlertDatabase = Depends(obtenir_db),
):
    if user.role == "client":
        # Statistiques restreintes a son compte, et non refus : le client a
        # besoin de ses propres chiffres.
        compte = _USERS.get(user.user_id, {}).get("account", "")
        df = filtrer_transactions(_sample(), "client", compte)
        al = pd.DataFrame(db.get_alerts(limit=5000))
        al = filtrer_alertes(al, "client", compte) if not al.empty else al
        return StatsResponse(
            total_transactions=len(df),
            fraud_count=int(df["isFraud"].sum()) if not df.empty else 0,
            fraud_rate=round(float(df["isFraud"].mean()) if not df.empty else 0.0, 4),
            alerts_total=len(al),
            alerts_by_status=al["status"].value_counts().to_dict() if not al.empty else {},
            alerts_by_risk=al["risk_level"].value_counts().to_dict() if not al.empty else {},
        )
    global _sample_stats
    db_stats = db.get_stats()

    if _sample_stats is None:
        sample_path = DATA_DIR / "processed" / "dashboard_sample.parquet"
        if sample_path.exists():
            df = pd.read_parquet(sample_path, columns=["isFraud"])
            _sample_stats = {"total": len(df), "fraud": int(df["isFraud"].sum())}
        else:
            _sample_stats = {"total": 0, "fraud": 0}

    total_tx = _sample_stats["total"]
    fraud_count = _sample_stats["fraud"]

    return StatsResponse(
        total_transactions=total_tx,
        fraud_count=fraud_count,
        fraud_rate=round(fraud_count / max(total_tx, 1), 4),
        alerts_total=db_stats["total"],
        alerts_by_status=db_stats["by_status"],
        alerts_by_risk=db_stats["by_risk"],
    )


# ═══════════════════════════════════════════════════════════
# ADMIN-ONLY ENDPOINTS
# ═══════════════════════════════════════════════════════════


@app.get("/api/admin/sessions")
async def admin_sessions(user: UserInfo = Depends(require_role("admin"))):
    return {
        "active_sessions": len(all_sessions()),
        "sessions": [
            {
                "user_id": s["user_id"],
                "ip": s["ip"],
                "created_at": s["created_at"],
                "last_activity": s["last_activity"],
            }
            for s in all_sessions()
        ],
    }


@app.post("/api/admin/cleanup-sessions")
async def admin_cleanup(user: UserInfo = Depends(require_role("admin"))):
    removed = cleanup_expired_sessions()
    return {"removed": removed}


@app.get("/api/admin/audit")
async def admin_audit(limit: int = Query(100, ge=1, le=500),
                      action: Optional[str] = Query(None),
                      user: UserInfo = Depends(require_role("admin"))):
    """Journal des actions sensibles, persiste (section 14.9), filtrable par action."""
    action = sanitize_input(action, 50) if action else None
    return {"entries": audit_entries(limit, action)}


@app.get("/api/admin/audit/integrity")
async def admin_audit_integrity(user: UserInfo = Depends(require_role("admin"))):
    """Verification du scellement du journal (section 14.14)."""
    return verifier_integrite_audit()


@app.post("/api/admin/purge")
async def admin_purge(user: UserInfo = Depends(require_role("admin"))):
    resultat = purge_security_stores()
    audit("purge_securite", acteur=user.user_id, details=resultat)
    return resultat


@app.get("/api/admin/security-status")
async def security_status(user: UserInfo = Depends(require_role("admin"))):
    from src.api.security import _rate_store, locked_ips, locked_accounts, TRUST_PROXY
    return {
        "rate_limited_ips": len(_rate_store),
        "locked_ips": len(locked_ips()),
        "locked_accounts": len(locked_accounts()),
        "revoked_tokens": count_revoked(),
        "trust_proxy": TRUST_PROXY,
        "security_headers": list(SECURITY_HEADERS.keys()),
        "cors_origins": ALLOWED_ORIGINS,
        "production_mode": IS_PRODUCTION,
    }
