// localhost et non 127.0.0.1 : le cookie CSRF est SameSite=strict, donc il ne
// serait pas renvoye si le front (localhost:5173) et l'API (127.0.0.1:8010)
// etaient consideres comme deux sites differents. Le port, lui, ne compte pas.
const BASE = import.meta.env.VITE_API_URL || "http://localhost:8010";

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
    const res = await fetch(`${BASE}/api/csrf-token`, { credentials: "include" });
    if (!res.ok) throw new Error("Impossible d'obtenir le jeton CSRF.");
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

    const res = await fetch(`${BASE}${path}`, {
        method,
        headers,
        credentials: "include",
        body: body ? JSON.stringify(body) : undefined,
    });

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

export async function logout() {
    try {
        await request("/api/auth/logout", { method: "POST" });
    } finally {
        setAccessToken(null);
        refreshToken = null;
        csrfToken = null;
    }
}
