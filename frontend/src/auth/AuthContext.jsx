import { createContext, useContext, useState } from "react";
import { login as apiLogin, logout as apiLogout, request } from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(false);

    async function signIn(username, password) {
        setLoading(true);
        try {
            await apiLogin(username, password);
            // Le jeton ne porte pas le compte rattache : on interroge /me, qui
            // fait aussi foi cote serveur sur le role.
            setUser(await request("/api/auth/me"));
        } finally {
            setLoading(false);
        }
    }

    async function signOut() {
        await apiLogout();
        setUser(null);
    }

    return (
        <AuthContext.Provider value={{ user, loading, signIn, signOut }}>
            {children}
        </AuthContext.Provider>
    );
}

export function useAuth() {
    const ctx = useContext(AuthContext);
    if (!ctx) throw new Error("useAuth doit etre utilise dans un AuthProvider");
    return ctx;
}
