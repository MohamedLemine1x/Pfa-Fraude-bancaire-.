import { useEffect, useState } from "react";
import { AuthProvider } from "./auth/AuthContext";
import { useAuth } from "./auth/useAuth";
import { request } from "./api/client";
import Login from "./components/Login";
import Logo from "./components/Logo";

// Le dashboard complet est servi par Streamlit. React ne porte que
// l'authentification, puis remet la session via un jeton a usage unique.
//
// Les ecrans React (Dashboard, Alertes, Supervision) restent dans src/pages/
// mais ne sont plus routes : ils constituent la base du portage ulterieur.
const STREAMLIT_URL = import.meta.env.VITE_STREAMLIT_URL || "http://localhost:8501";

// Un nom de page Streamlit, et rien d'autre : "/IA_Metrics", "/Alertes", "/".
// Le parametre `retour` vient de l'URL, donc de l'exterieur. Le recopier tel
// quel en ferait une redirection ouverte : une valeur comme
// "//evil.com" ou "https://evil.com" emmenerait l'utilisateur ailleurs **avec
// son jeton de remise de session** dans l'URL. Seule cette forme est acceptee.
const PAGE_VALIDE = /^\/[A-Za-z0-9_]*$/;

function cheminDeRetour() {
    const brut = new URLSearchParams(window.location.search).get("retour");
    return brut && PAGE_VALIDE.test(brut) ? brut : "/";
}

// Memorise avant la connexion : le formulaire remplace le contenu, mais l'URL
// — et donc le parametre — survit a la bascule vers <Handoff>.
const RETOUR = cheminDeRetour();

function Handoff() {
    const { user } = useAuth();
    const [erreur, setErreur] = useState("");

    useEffect(() => {
        request("/api/auth/handoff", { method: "POST" })
            .then(({ handoff_token }) => {
                window.location.replace(
                    `${STREAMLIT_URL}${RETOUR}?t=${encodeURIComponent(handoff_token)}`,
                );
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
