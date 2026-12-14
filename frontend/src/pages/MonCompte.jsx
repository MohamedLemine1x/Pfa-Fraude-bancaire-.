import { useAuth } from "../auth/AuthContext";

export default function MonCompte() {
    const { user } = useAuth();

    return (
        <>
            <div className="page-title">Mon compte</div>
            <div className="page-sub">Compte {user.account} · suivi de vos operations</div>

            <div className="card">
                <h2>Espace client</h2>
                <div className="page-sub" style={{ margin: 0 }}>
                    L'API ne propose pas encore d'endpoint restreint au compte du client.
                    Les endpoints d'analyse globale lui sont volontairement fermes
                    (403), de sorte qu'aucune donnee d'un tiers ne puisse etre lue.
                    Les operations et alertes du compte sont consultables dans le
                    dashboard Streamlit en attendant le portage.
                </div>
            </div>
        </>
    );
}
