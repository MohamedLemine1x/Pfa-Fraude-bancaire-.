import { useEffect, useState } from "react";
import { request } from "../api/client";

/** Charge un endpoint et expose les trois etats : chargement, erreur, donnees. */
export function useApi(path) {
    // Le resultat est memorise avec le chemin qui l'a produit : un changement
    // de chemin rend l'ancien resultat caduc sans remise a zero synchrone dans
    // l'effet, qui provoquait un rendu en cascade.
    const [etat, setEtat] = useState({ path: null, data: null, error: null });

    useEffect(() => {
        if (!path) return;          // path null : chargement volontairement ignore
        let annule = false;
        request(path)
            .then((d) => { if (!annule) setEtat({ path, data: d, error: null }); })
            .catch((e) => { if (!annule) setEtat({ path, data: null, error: e.message }); });
        return () => { annule = true; };
    }, [path]);

    const courant = etat.path === path;
    const data = courant ? etat.data : null;
    const error = courant ? etat.error : null;
    return { data, error, loading: !data && !error };
}

export const fmt = (n) => new Intl.NumberFormat("fr-FR").format(Math.round(n));
