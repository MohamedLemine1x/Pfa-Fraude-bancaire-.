import { useState } from "react";
import { demanderCodeReset, confirmerCodeReset } from "../api/client";
import ChampMotDePasse from "./ChampMotDePasse";

const MDP_MIN = 12;

/**
 * Reinitialisation du mot de passe par code a six chiffres.
 *
 * Reservee aux comptes clients : un analyste ou un responsable passe par
 * l'ecran Supervision, donc par un collegue identifie. L'ecran ne le cache pas,
 * il le dit — masquer le formulaire selon le role supposerait de connaitre ce
 * role avant la connexion, ce qui reviendrait a le publier.
 *
 * L'etape « demande » rend toujours le meme message : c'est le serveur qui
 * decide si un code est emis, et il ne le dit pas.
 */
export default function ResetMotDePasse({ onRetour }) {
    const [etape, setEtape] = useState("demande");
    const [username, setUsername] = useState("");
    const [code, setCode] = useState("");
    const [motDePasse, setMotDePasse] = useState("");
    const [confirmation, setConfirmation] = useState("");
    const [info, setInfo] = useState("");
    const [erreur, setErreur] = useState("");
    const [enCours, setEnCours] = useState(false);

    async function envoyerDemande(e) {
        e.preventDefault();
        setErreur("");
        setEnCours(true);
        try {
            const r = await demanderCodeReset(username.trim());
            setInfo(r.message);
            setEtape("code");
        } catch (err) {
            setErreur(err.message || "Demande impossible.");
        } finally {
            setEnCours(false);
        }
    }

    async function envoyerConfirmation(e) {
        e.preventDefault();
        setErreur("");
        if (motDePasse !== confirmation) {
            setErreur("Les deux mots de passe ne correspondent pas.");
            return;
        }
        setEnCours(true);
        try {
            await confirmerCodeReset(username.trim(), code.trim(), motDePasse);
            setEtape("fait");
        } catch (err) {
            // Le serveur annonce ce qui s'est passe : code expire, essais
            // restants. Aucune de ces reponses ne dit si le compte existe.
            setErreur(err.message || "Code refuse.");
        } finally {
            setEnCours(false);
        }
    }

    if (etape === "fait") {
        return (
            <div className="auth-card">
                <div className="auth-card-head">Mot de passe change</div>
                <div className="auth-card-sub">
                    Vos sessions ouvertes ont ete fermees. Connectez-vous avec le
                    nouveau mot de passe.
                </div>
                <button type="button" onClick={onRetour}>Retour a la connexion</button>
            </div>
        );
    }

    if (etape === "code") {
        const trop_court = motDePasse.length > 0 && motDePasse.length < MDP_MIN;
        return (
            <form className="auth-card" onSubmit={envoyerConfirmation}>
                <div className="auth-card-head">Votre code</div>
                <div className="auth-card-sub">{info}</div>

                <label htmlFor="code">Code a six chiffres</label>
                <input
                    id="code"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="123456"
                    value={code}
                    onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                />

                <ChampMotDePasse
                    id="mdp"
                    label="Nouveau mot de passe"
                    autoComplete="new-password"
                    placeholder={`${MDP_MIN} caracteres minimum`}
                    value={motDePasse}
                    onChange={(e) => setMotDePasse(e.target.value)}
                >
                    {trop_court && (
                        <div className="auth-hint">{MDP_MIN} caracteres minimum.</div>
                    )}
                </ChampMotDePasse>

                <ChampMotDePasse
                    id="mdp2"
                    label="Confirmez le mot de passe"
                    autoComplete="new-password"
                    value={confirmation}
                    onChange={(e) => setConfirmation(e.target.value)}
                />

                {erreur && <div className="auth-error">{erreur}</div>}

                <button
                    type="submit"
                    disabled={enCours || code.length !== 6 || motDePasse.length < MDP_MIN
                              || !confirmation}
                >
                    {enCours ? "Verification..." : "Changer le mot de passe"}
                </button>
                <button type="button" className="auth-lien" onClick={onRetour}>
                    Annuler
                </button>
            </form>
        );
    }

    return (
        <form className="auth-card" onSubmit={envoyerDemande}>
            <div className="auth-card-head">Mot de passe oublie</div>
            <div className="auth-card-sub">
                Procedure reservee aux comptes clients. Les comptes internes
                (analyste, responsable, administrateur) passent par leur
                administrateur.
            </div>

            <label htmlFor="reset-user">Votre identifiant</label>
            <input
                id="reset-user"
                autoComplete="username"
                placeholder="Votre identifiant"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
            />

            {erreur && <div className="auth-error">{erreur}</div>}

            <button type="submit" disabled={enCours || !username.trim()}>
                {enCours ? "Envoi..." : "Recevoir un code"}
            </button>
            <button type="button" className="auth-lien" onClick={onRetour}>
                Retour a la connexion
            </button>
        </form>
    );
}
