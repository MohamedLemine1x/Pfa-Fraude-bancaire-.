// L'API est appelee sur l'hote d'ou la page elle-meme a ete servie.
//
// Deux raisons, chacune constatee a l'usage :
//
// 1. Le cookie CSRF est SameSite=strict. Une page servie sur 127.0.0.1:5173 qui
//    appellerait localhost:8010 verrait son cookie ecarte, les deux etant
//    consideres comme deux sites differents. Le port, lui, ne compte pas.
// 2. `localhost` se resout d'abord en ::1 sur macOS. Une API lancee sur
//    127.0.0.1 (le defaut d'uvicorn) n'ecoute qu'en IPv4 : le navigateur tente
//    ::1, n'obtient rien, et rend « Failed to fetch » — par intermittence, selon
//    qu'il se rabat ou non sur IPv4. Suivre l'hote de la page fait disparaitre
//    l'ecart : une page sur 127.0.0.1 appelle 127.0.0.1.
//
// VITE_API_URL reste prioritaire, pour deployer l'API ailleurs.
const HOTE = typeof window === "undefined" ? "localhost" : window.location.hostname;
const BASE = import.meta.env.VITE_API_URL || `http://${HOTE}:8010`;

let accessToken = null;
let refreshToken = null;
let csrfToken = null;
// Un seul renouvellement a la fois : plusieurs requetes recevant un 401 en meme
// temps attendent le meme echange au lieu d'en lancer chacune un. L'API fait
// tourner le jeton de rafraichissement, le second echange serait donc refuse.
let refreshing = null;

export function setAccessToken(token) {
    accessToken = token;
}

export function getAccessToken() {
    return accessToken;
}

// Double-submit cookie : le serveur pose un cookie CSRF et attend le meme
// jeton dans l'en-tete. Les cookies exigent credentials: "include".
async function ensureCsrf() {
    if (csrfToken) return csrfToken;
    let res;
    try {
        res = await fetch(`${BASE}/api/csrf-token`, { credentials: "include" });
    } catch {
        throw new ApiError(
            `Le serveur ne repond pas (${BASE}). Verifiez que l'API est demarree.`,
            0,
        );
    }
    if (!res.ok) throw new ApiError("Impossible d'obtenir le jeton CSRF.", res.status);
    csrfToken = (await res.json()).csrf_token;
    return csrfToken;
}

// Echange le jeton de rafraichissement contre une nouvelle paire. Renvoie
// true si un nouveau jeton d'acces est disponible.
async function refreshAccessToken() {
    if (!refreshToken) return false;
    if (!refreshing) {
        refreshing = request("/api/auth/refresh", {
            method: "POST",
            body: { refresh_token: refreshToken },
            renew: false,
        })
            .then((data) => {
                accessToken = data.access_token;
                refreshToken = data.refresh_token;
                return true;
            })
            .catch(() => {
                accessToken = null;
                refreshToken = null;
                return false;
            })
            .finally(() => {
                refreshing = null;
            });
    }
    return refreshing;
}

export async function request(path, { method = "GET", body, retry = true, renew = true } = {}) {
    const headers = { "Content-Type": "application/json" };
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    if (method !== "GET") headers["X-CSRF-Token"] = await ensureCsrf();

    // fetch ne rejette que si la requete n'aboutit pas du tout : serveur arrete,
    // port ferme, reseau coupe. Son message, « Failed to fetch », remontait tel
    // quel jusqu'a l'ecran — en anglais, et sans dire ce qu'il faut faire.
    let res;
    try {
        res = await fetch(`${BASE}${path}`, {
            method,
            headers,
            credentials: "include",
            body: body ? JSON.stringify(body) : undefined,
        });
    } catch {
        throw new ApiError(
            `Le serveur ne repond pas (${BASE}). Verifiez que l'API est demarree.`,
            0,
        );
    }

    // Le serveur renouvelle le cookie CSRF a chaque ecriture : on invalide le
    // cache pour que la requete suivante relise le jeton courant.
    if (method !== "GET") csrfToken = null;

    if (res.status === 403 && retry && method !== "GET") {
        return request(path, { method, body, retry: false, renew });
    }

    // Jeton d'acces expire (15 min) : on le renouvelle puis on rejoue la
    // requete une seule fois. Les routes d'authentification en sont exclues,
    // un 401 y signifiant un identifiant ou un jeton invalide.
    if (res.status === 401 && renew && !path.startsWith("/api/auth/login")
            && await refreshAccessToken()) {
        return request(path, { method, body, retry, renew: false });
    }

    if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new ApiError(detail.detail || `Erreur ${res.status}`, res.status);
    }

    return res.status === 204 ? null : res.json();
}

export class ApiError extends Error {
    constructor(message, status) {
        super(message);
        this.status = status;
    }
}

export async function login(username, password) {
    const data = await request("/api/auth/login", {
        method: "POST",
        body: { username, password },
    });
    setAccessToken(data.access_token);
    refreshToken = data.refresh_token;
    return data;
}

// ── Reinitialisation par code, comptes clients ──────────────
//
// Les deux appels sont anonymes : aucun jeton n'existe encore. La demande rend
// toujours le meme message, quel que soit le compte vise, pour que la page ne
// devienne pas un annuaire des comptes.
export async function demanderCodeReset(username) {
    return request("/api/auth/reset/request", {
        method: "POST",
        body: { username },
        renew: false,
    });
}

export async function confirmerCodeReset(username, code, newPassword) {
    return request("/api/auth/reset/confirm", {
        method: "POST",
        body: { username, code, new_password: newPassword },
        renew: false,
    });
}

export async function logout() {
    try {
        await request("/api/auth/logout", { method: "POST" });
    } finally {
        setAccessToken(null);
        refreshToken = null;
        csrfToken = null;
    }
}
