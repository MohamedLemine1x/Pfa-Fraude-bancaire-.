import { useState } from "react";
import { useApi, fmt } from "../hooks/useApi";

const STATUS_LABEL = {
    EN_ATTENTE: "En attente", EN_COURS: "En cours",
    CONFIRME: "Confirmee", FAUX_POSITIF: "Faux positif",
};

export default function Alertes() {
    const [status, setStatus] = useState("");
    const path = `/alerts?limit=100${status ? `&status=${status}` : ""}`;
    const { data, error, loading } = useApi(path);

    return (
        <>
            <div className="page-title">Alertes · Que faut-il traiter ?</div>
            <div className="page-sub">Investigation des operations signalees par le modele</div>

            <div className="card">
                <h2>
                    Filtrer par etat
                    <select value={status} onChange={(e) => setStatus(e.target.value)}
                            style={{ marginLeft: 12, font: "inherit", fontSize: 12.5,
                                     padding: "5px 9px", borderRadius: 8,
                                     border: "1px solid var(--border)" }}>
                        <option value="">Toutes</option>
                        {Object.entries(STATUS_LABEL).map(([k, v]) => (
                            <option key={k} value={k}>{v}</option>
                        ))}
                    </select>
                </h2>

                {loading && <div className="state">Chargement des alertes...</div>}
                {error && <div className="state state-error">Erreur : {error}</div>}

                {data && (
                    <>
                        <div className="page-sub" style={{ margin: "0 0 10px" }}>
                            {fmt(data.total)} alerte(s) · {data.alerts.length} affichee(s)
                        </div>
                        <table>
                            <thead>
                                <tr>
                                    <th>Alerte</th><th>Operation</th><th>Niveau</th>
                                    <th>Montant</th><th>Score</th><th>Type</th>
                                    <th>Etat</th><th>Analyste</th>
                                </tr>
                            </thead>
                            <tbody>
                                {data.alerts.map((a) => (
                                    <tr key={a.alert_id}>
                                        <td>{a.alert_id}</td>
                                        <td>{a.tx_id}</td>
                                        <td><span className={`tag tag-${a.risk_level}`}>{a.risk_level}</span></td>
                                        <td>{fmt(a.amount)}</td>
                                        <td>{a.ml_score.toFixed(2)}</td>
                                        <td>{a.type}</td>
                                        <td>{STATUS_LABEL[a.status] || a.status}</td>
                                        <td>{a.analyst || "—"}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </>
                )}
            </div>
        </>
    );
}
