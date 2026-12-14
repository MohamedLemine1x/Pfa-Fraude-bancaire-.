/**
 * Logo FraudScore : le S de la marque au centre d'un arc de jauge.
 * L'arc et son curseur evoquent le score de risque, le S porte le nom.
 * Dessine sur une grille 24x24 pour rester lisible jusqu'a 16 px.
 */
export default function Logo({ size = 22, color = "#fff", stroke = 1.9 }) {
    return (
        <svg width={size} height={size} viewBox="0 0 24 24" fill="none"
             stroke={color} strokeWidth={stroke} strokeLinecap="round">
            {/* Arc de jauge, ouvert en bas */}
            <path d="M5.64 18.36A9 9 0 1 1 18.36 18.36" opacity=".5" />
            {/* Curseur : position du score sur la jauge */}
            <circle cx="18.36" cy="18.36" r="1.7" fill={color} stroke="none" />
            {/* S de FraudScore */}
            <path d="M15.1 8.6c0-1.5-1.4-2.3-3.1-2.3s-3.1.8-3.1 2.2c0 3 6.4 1.9 6.4 5 0 1.5-1.5 2.3-3.3 2.3s-3.2-.8-3.2-2.2"
                  strokeWidth={stroke + 0.3} />
        </svg>
    );
}
