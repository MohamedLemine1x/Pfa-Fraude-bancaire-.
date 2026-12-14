import { useApi, fmt } from "../hooks/useApi";

const heure = (ts) =>
    new Date(ts * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });

export default function Supervision() {
    const sessions = useApi("/api/admin/sessions");
    const secu = useApi("/api/admin/security-status");
    const modele = useApi("/model/info");

    return (
        <>
            <div className="page-title">Supervision · Securite et modele</div>
            <div className="page-sub">Acces reserve aux administrateurs</div>

            {secu.error && <div className="state state-error">Erreur : {secu.error}</div>}

            {secu.data && (
                <div className="kpi-row">
                    <div className="kpi">
                        <div className="kpi-label">Sessions actives</div>
                        <div className="kpi-value">{sessions.data?.active_sessions ?? "—"}</div>
                    </div>
                    <div className="kpi">
                        <div className="kpi-label">IP verrouillees</div>
                        <div className="kpi-value" style={{ color: "var(--danger)" }}>
                            {secu.data.locked_ips}
                        </div>
                    </div>
                    <div className="kpi">
                        <div className="kpi-label">Jetons revoques</div>
                        <div className="kpi-value">{secu.data.revoked_tokens}</div>
                    </div>
                    <div className="kpi">
                        <div className="kpi-label">IP limitees en debit</div>
                        <div className="kpi-value">{secu.data.rate_limited_ips}</div>
                    </div>
                </div>
            )}

            <div className="card">
                <h2>Sessions ouvertes</h2>
                {sessions.loading && <div className="state">Chargement...</div>}
                {sessions.data && (
                    sessions.data.sessions.length === 0
                        ? <div className="state">Aucune session ouverte.</div>
                        : <table>
                            <thead>
                                <tr><th>Utilisateur</th><th>IP</th><th>Ouverte</th><th>Derniere activite</th></tr>
                            </thead>
                            <tbody>
                                {sessions.data.sessions.map((s, i) => (
                                    <tr key={i}>
                                        <td>{s.user_id}</td>
                                        <td>{s.ip}</td>
                                        <td>{heure(s.created_at)}</td>
                                        <td>{heure(s.last_activity)}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                )}
            </div>

            {secu.data && (
                <div className="card">
                    <h2>En-tetes de securite actifs ({secu.data.security_headers.length})</h2>
                    <div className="page-sub" style={{ margin: 0 }}>
                        {secu.data.security_headers.join(" · ")}
                    </div>
                    <h2 style={{ marginTop: 18 }}>Origines CORS autorisees</h2>
                    <div className="page-sub" style={{ margin: 0 }}>
                        {secu.data.cors_origins.join(" · ")}
                    </div>
                </div>
            )}

            {modele.data && (
                <div className="card">
                    <h2>Modele en production</h2>
                    <table>
                        <tbody>
                            <tr><td>Algorithme</td><td><b>{modele.data.model}</b></td></tr>
                            <tr><td>AUC-PR</td><td>{modele.data.auc_pr.toFixed(3)}</td></tr>
                            <tr><td>AUC-ROC</td><td>{modele.data.auc_roc.toFixed(3)}</td></tr>
                            <tr><td>F1</td><td>{modele.data.f1.toFixed(3)}</td></tr>
                            <tr><td>Seuil de decision</td><td>{modele.data.threshold.toFixed(4)}</td></tr>
                        </tbody>
                    </table>
                    {modele.data.auc_pr >= 0.999 && (
                        <div style={{ marginTop: 14, fontSize: 12.5, color: "var(--danger)",
                                      background: "rgba(197,48,48,0.06)",
                                      border: "1px solid rgba(197,48,48,0.25)",
                                      borderRadius: "var(--radius-sm)", padding: "10px 12px" }}>
                            Metriques a 1,000 : artefact du generateur PaySim, dont les agents
                            frauduleux vident systematiquement le compte emetteur. La performance
                            reelle hors cet artefact est de AUC-PR 0,773 (section 15 du rapport).
                        </div>
                    )}
                </div>
            )}
        </>
    );
}
