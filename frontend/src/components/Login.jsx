import { useState } from "react";
import Logo from "./Logo";
import { useAuth } from "../auth/useAuth";
import ResetMotDePasse from "./ResetMotDePasse";
import ChampMotDePasse from "./ChampMotDePasse";
import "./Login.css";

// Message affiche selon le code de reponse. Le texte brut de l'API etait
// affiche tel quel : en anglais (« Invalid credentials »), et « [object Object] »
// lorsque l'API rejetait la saisie (liste d'erreurs de validation, code 422).
function messageErreur(err) {
    if (err.status === 401 || err.status === 422) {
        return "Identifiant ou mot de passe incorrect.";
    }
    if (err.status === 429) {
        const delai = String(err.message || "").match(/\d+/);
        return delai
            ? `Trop de tentatives\u00a0: compte verrouillé. Réessayez dans ${delai[0]}\u00a0s.`
            : "Trop de tentatives. Réessayez dans quelques minutes.";
    }
    if (!err.status) return "Serveur injoignable. Vérifiez que l'API est démarrée.";
    return "Connexion impossible pour le moment. Réessayez.";
}

export default function Login() {
    const { signIn, loading } = useAuth();
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [oubli, setOubli] = useState(false);

    async function onSubmit(e) {
        e.preventDefault();
        setError("");
        try {
            await signIn(username, password);
        } catch (err) {
            setError(messageErreur(err));
        }
    }

    return (
        <div className="auth-page">
            <div className="auth-head">
                <div className="auth-logo">
                    <Logo size={30} />
                </div>
                <div className="auth-title">
                    <span className="auth-name">
                        Fraud<em><span className="auth-s">S</span>core</em>
                    </span>
                    <div className="auth-sub">Détection de fraude</div>
                </div>
            </div>

            {oubli ? <ResetMotDePasse onRetour={() => { setOubli(false); setError(""); }} /> : (
            <form className="auth-card" onSubmit={onSubmit}>
                <div className="auth-card-head">Connexion</div>
                <div className="auth-card-sub">Accès réservé aux comptes autorisés</div>

                <label htmlFor="username">Utilisateur</label>
                <input
                    id="username"
                    autoComplete="username"
                    placeholder="Votre identifiant"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                />

                <ChampMotDePasse
                    id="password"
                    label="Mot de passe"
                    placeholder="Votre mot de passe"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                />

                {error && <div className="auth-error">{error}</div>}

                <button type="submit" disabled={loading || !username || !password}>
                    {loading ? "Connexion..." : "Se connecter"}
                </button>

                <button type="button" className="auth-lien"
                        onClick={() => setOubli(true)}>
                    Mot de passe oublié&nbsp;?
                </button>
            </form>
            )}

            <div className="auth-foot">
                <b>v1.0.0</b> · PFA 5IASD · Session inactive révoquée après 30&nbsp;min
            </div>
        </div>
    );
}
