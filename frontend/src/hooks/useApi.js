import { useEffect, useState } from "react";
import { request } from "../api/client";

/** Charge un endpoint et expose les trois etats : chargement, erreur, donnees. */
export function useApi(path) {
    const [data, setData] = useState(null);
    const [error, setError] = useState(null);

    useEffect(() => {
        let annule = false;
        setData(null);
        setError(null);
        if (!path) return;          // path null : chargement volontairement ignore
        request(path)
            .then((d) => { if (!annule) setData(d); })
            .catch((e) => { if (!annule) setError(e.message); });
        return () => { annule = true; };
    }, [path]);

    return { data, error, loading: !data && !error };
}

export const fmt = (n) => new Intl.NumberFormat("fr-FR").format(Math.round(n));
