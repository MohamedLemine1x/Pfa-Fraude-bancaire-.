// localhost et non 127.0.0.1 : le cookie CSRF est SameSite=strict, donc il ne
// serait pas renvoye si le front (localhost:5173) et l'API (127.0.0.1:8010)
// etaient consideres comme deux sites differents. Le port, lui, ne compte pas.
const BASE = import.meta.env.VITE_API_URL || "http://localhost:8010";

let accessToken = null;
let csrfToken = null;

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

export async function request(path, { method = "GET", body, retry = true } = {}) {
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
        return request(path, { method, body, retry: false });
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
    return data;
}

export async function logout() {
    try {
        await request("/api/auth/logout", { method: "POST" });
    } finally {
        setAccessToken(null);
        csrfToken = null;
    }
}
