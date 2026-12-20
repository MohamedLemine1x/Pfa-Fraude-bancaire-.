import { createContext, useContext } from "react";

// Contexte et hook hors du fichier du composant AuthProvider : un fichier qui
// exporte autre chose que des composants empeche le rafraichissement a chaud.
export const AuthContext = createContext(null);

export function useAuth() {
    const ctx = useContext(AuthContext);
    if (!ctx) throw new Error("useAuth doit etre utilise dans un AuthProvider");
    return ctx;
}
