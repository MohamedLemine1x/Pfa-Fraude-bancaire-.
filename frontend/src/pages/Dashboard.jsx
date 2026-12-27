import { useApi, fmt } from "../hooks/useApi";

const RISK_COLOR = { ELEVE: "var(--danger)", MODERE: "var(--gold)", FAIBLE: "var(--success)" };
const STATUS_COLOR = {
    EN_ATTENTE: "var(--gold)", EN_COURS: "var(--text-muted)",
    CONFIRME: "var(--danger)", FAUX_POSITIF: "var(--success)",
};

function Bars({ data, colors }) {
    const total = Object.values(data).reduce((a, b) => a + b, 0) || 1;
    return Object.entries(data)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => (
            <div className="bar-row" key={k}>
                <span>{k.replace(/_/g, " ")}</span>
                <div className="bar-track">
                    <div className="bar-fill"
                         style={{ width: `${(v / total) * 100}%`, background: colors[k] || "var(--gold)" }} />
                </div>
                <span className="bar-val">{fmt(v)}</span>
            </div>
        ));
}

export default function Dashboard() {
    const { data, error, loading } = useApi("/api/stats");

    if (loading) return <div className="state">Chargement des indicateurs...</div>;
    if (error) return <div className="state state-error">Erreur : {error}</div>;

    const pending = data.alerts_by_status?.EN_ATTENTE ?? 0;

    return (
        <>
            <div className="page-title">Vue d'ensemble · Ou en est la detection ?</div>
            <div className="page-sub">
                PaySim · analyse des transactions et des alertes de fraude
            </div>

            <div className="kpi-row">
                <div className="kpi">
                    <div className="kpi-label">Transactions</div>
                    <div className="kpi-value">{fmt(data.total_transactions)}</div>
                    <div className="kpi-note">analysees par le modele</div>
                </div>
                <div className="kpi">
                    <div className="kpi-label">Fraudes detectees</div>
                    <div className="kpi-value" style={{ color: "var(--danger)" }}>
                        {fmt(data.fraud_count)}
                    </div>
                    <div className="kpi-note">{(data.fraud_rate * 100).toFixed(2)} % des transactions</div>
                </div>
                <div className="kpi">
                    <div className="kpi-label">Alertes</div>
                    <div className="kpi-value">{fmt(data.alerts_total)}</div>
                    <div className="kpi-note">toutes severites confondues</div>
                </div>
                <div className="kpi">
                    <div className="kpi-label">A traiter</div>
                    <div className="kpi-value" style={{ color: "var(--gold-dark)" }}>{fmt(pending)}</div>
                    <div className="kpi-note">en attente d'un analyste</div>
                </div>
            </div>

            <div className="card">
                <h2>Repartition par niveau de risque</h2>
                <Bars data={data.alerts_by_risk} colors={RISK_COLOR} />
            </div>

            <div className="card">
                <h2>Avancement du traitement</h2>
                <Bars data={data.alerts_by_status} colors={STATUS_COLOR} />
            </div>
        </>
    );
}
