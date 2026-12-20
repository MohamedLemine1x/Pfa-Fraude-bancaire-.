import { useId, useState } from "react";

/**
 * Champ de mot de passe avec bouton d'affichage.
 *
 * Le bouton porte `type="button"` : sans cela il vaudrait soumission dans un
 * `<form>`, et cliquer sur l'oeil enverrait le formulaire.
 *
 * L'etat revient a « masque » a chaque montage, jamais memorise : un champ qui
 * rouvrirait en clair exposerait le mot de passe sans que personne l'ait
 * demande.
 */
export default function ChampMotDePasse({
    id,
    label,
    value,
    onChange,
    placeholder,
    autoComplete = "current-password",
    children,
}) {
    const [visible, setVisible] = useState(false);
    const genere = useId();
    const champId = id || genere;

    return (
        <>
            <label htmlFor={champId}>{label}</label>
            <div className="auth-mdp">
                <input
                    id={champId}
                    type={visible ? "text" : "password"}
                    autoComplete={autoComplete}
                    placeholder={placeholder}
                    value={value}
                    onChange={onChange}
                />
                <button
                    type="button"
                    className="auth-oeil"
                    onClick={() => setVisible((v) => !v)}
                    aria-label={visible ? "Masquer le mot de passe" : "Afficher le mot de passe"}
                    aria-pressed={visible}
                    title={visible ? "Masquer" : "Afficher"}
                >
                    {visible ? <OeilBarre /> : <Oeil />}
                </button>
            </div>
            {children}
        </>
    );
}

// `aria-hidden` : le sens est porte par l'aria-label du bouton, le lecteur
// d'ecran n'a pas a annoncer le dessin en plus.
function Oeil() {
    return (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" aria-hidden="true"
             stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
             strokeLinejoin="round">
            <path d="M1.8 12S5.5 5 12 5s10.2 7 10.2 7-3.7 7-10.2 7S1.8 12 1.8 12Z" />
            <circle cx="12" cy="12" r="3" />
        </svg>
    );
}

function OeilBarre() {
    return (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" aria-hidden="true"
             stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
             strokeLinejoin="round">
            <path d="M9.9 5.2A9.6 9.6 0 0 1 12 5c6.5 0 10.2 7 10.2 7a17.7 17.7 0 0 1-3 3.9" />
            <path d="M6.6 6.7A17.6 17.6 0 0 0 1.8 12S5.5 19 12 19a9.4 9.4 0 0 0 4.3-1" />
            <path d="M10 10a2.8 2.8 0 0 0 4 4" />
            <path d="M3 3l18 18" />
        </svg>
    );
}
