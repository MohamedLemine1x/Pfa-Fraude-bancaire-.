import { useState } from "react";
import Logo from "./Logo";
import { useAuth } from "../auth/AuthContext";
import "./Login.css";

export default function Login() {
    const { signIn, loading } = useAuth();
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");

    async function onSubmit(e) {
        e.preventDefault();
        setError("");
        try {
            await signIn(username, password);
        } catch (err) {
            // 429 = verrouillage anti-force brute, le message porte le delai.
            setError(err.message || "Identifiants incorrects.");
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
                    <div className="auth-sub">Detection de fraude</div>
                </div>
            </div>

            <form className="auth-card" onSubmit={onSubmit}>
                <div className="auth-card-head">Connexion</div>
                <div className="auth-card-sub">Acces reserve aux analystes fraude</div>

                <label htmlFor="username">Utilisateur</label>
                <input
                    id="username"
                    autoComplete="username"
                    placeholder="Votre identifiant"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                />

                <label htmlFor="password">Mot de passe</label>
                <input
                    id="password"
                    type="password"
                    autoComplete="current-password"
                    placeholder="Votre mot de passe"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                />

                {error && <div className="auth-error">{error}</div>}

                <button type="submit" disabled={loading || !username || !password}>
                    {loading ? "Connexion..." : "Se connecter"}
                </button>
            </form>

            <div className="auth-foot">
                <b>v1.0.0</b> · PFA 5IIR · Session inactive revoquee apres 30 min
            </div>
        </div>
    );
}
