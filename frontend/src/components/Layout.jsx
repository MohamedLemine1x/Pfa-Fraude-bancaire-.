import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import "./Layout.css";

const ROLE_LABELS = {
    admin: "Administrateur",
    analyst: "Analyste fraude",
    client: "Client",
};

// La navigation est derivee du role. Elle ne remplace pas le controle d'acces :
// l'API refuse les endpoints globaux a un client (voir _deny_client cote serveur).
const NAV = {
    analyst: [
        ["Analyse", [
            ["/", "Tableau de bord"],
            ["/alertes", "Alertes"],
        ]],
    ],
    admin: [
        ["Analyse", [
            ["/", "Tableau de bord"],
            ["/alertes", "Alertes"],
        ]],
        ["Administration", [
            ["/supervision", "Supervision"],
        ]],
    ],
    client: [
        ["Mon espace", [
            ["/", "Mon compte"],
        ]],
    ],
};

export default function Layout({ pendingCount }) {
    const { user, signOut } = useAuth();
    const groups = NAV[user.role] || NAV.analyst;

    return (
        <div className="app">
            <aside className="sb">
                <div className="sb-brand">
                    <div className="sb-logo">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff"
                             strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                            <path d="M12 2.5l7.5 3.2v5.6c0 4.7-3.2 8.6-7.5 10.2-4.3-1.6-7.5-5.5-7.5-10.2V5.7z" />
                            <path d="M8.8 12.2l2.3 2.3 4.3-4.6" />
                        </svg>
                    </div>
                    <div>
                        <span className="sb-brand-name">Fraud<em>Score</em></span>
                        <span className="sb-brand-sub">Detection de fraude</span>
                    </div>
                </div>

                <div className="sb-profile">
                    <div className="sb-avatar">{user.username.slice(0, 2).toUpperCase()}</div>
                    <div>
                        <span className="sb-user-name">{user.username}</span>
                        <span className="sb-role">
                            <span className="sb-badge">{user.role.toUpperCase()}</span>
                            {ROLE_LABELS[user.role] || user.role}
                        </span>
                    </div>
                </div>

                {groups.map(([section, links]) => (
                    <div key={section}>
                        <div className="sb-section">{section}</div>
                        {links.map(([to, label]) => (
                            <NavLink key={to} to={to} end={to === "/"}>
                                {label}
                                {to === "/alertes" && pendingCount > 0 && (
                                    <span className="sb-count">{pendingCount}</span>
                                )}
                            </NavLink>
                        ))}
                    </div>
                ))}

                <div className="sb-spacer" />
                <button className="sb-logout" onClick={signOut}>Se deconnecter</button>
                <div className="sb-footer">v1.0.0 · PFA 5IIR · PaySim 2026</div>
            </aside>

            <main className="main">
                <Outlet />
            </main>
        </div>
    );
}
