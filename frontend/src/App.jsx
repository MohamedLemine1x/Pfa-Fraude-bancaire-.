import { useEffect, useState } from "react";
import { AuthProvider, useAuth } from "./auth/AuthContext";
import { request } from "./api/client";
import Login from "./components/Login";
import Logo from "./components/Logo";

// Le dashboard complet est servi par Streamlit. React ne porte que
// l'authentification, puis remet la session via un jeton a usage unique.
//
// Les ecrans React (Dashboard, Alertes, Supervision) restent dans src/pages/
// mais ne sont plus routes : ils constituent la base du portage ulterieur.
const STREAMLIT_URL = import.meta.env.VITE_STREAMLIT_URL || "http://localhost:8501";

function Handoff() {
    const { user } = useAuth();
    const [erreur, setErreur] = useState("");

    useEffect(() => {
        request("/api/auth/handoff", { method: "POST" })
            .then(({ handoff_token }) => {
                window.location.replace(`${STREAMLIT_URL}/?t=${encodeURIComponent(handoff_token)}`);
            })
            .catch((e) => setErreur(e.message));
    }, []);

    return (
        <div className="auth-page">
            <div className="auth-head">
                <div className="auth-logo">
                    <Logo size={30} />
                </div>
                <div className="auth-title">
                    <span className="auth-name">Fraud<em><span className="auth-s">S</span>core</em></span>
                    <div className="auth-sub">
                        {erreur ? "Echec de la redirection" : `Bienvenue ${user.username}`}
                    </div>
                </div>
            </div>
            {erreur
                ? <div className="auth-card"><div className="auth-error">{erreur}</div></div>
                : <div className="auth-foot">Ouverture du tableau de bord...</div>}
        </div>
    );
}

function Root() {
    const { user } = useAuth();
    return user ? <Handoff /> : <Login />;
}

export default function App() {
    return (
        <AuthProvider>
            <Root />
        </AuthProvider>
    );
}
