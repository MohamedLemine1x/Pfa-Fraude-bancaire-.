import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from utils.data_provider import get_transactions, get_alerts
from utils.style import GLOBAL_CSS, cl, sidebar_nav, html

st.set_page_config(
    page_title="FraudGuard — Tableau de bord",
    page_icon="🛡",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

df = get_transactions()
al = st.session_state.get("alerts")
if al is None:
    al = get_alerts()

with st.sidebar:
    sidebar_nav()

# ── Fraud index categories (FraudScore-style) ──
CATS   = ["Bon", "Faible", "Moyen", "Élevé"]
COLORS = {"Bon": "#22b14c", "Faible": "#1ea7e1", "Moyen": "#f7941d", "Élevé": "#f15a29"}
df["index_cat"] = pd.cut(df["ml_score"], bins=[-0.01, 0.15, 0.50, 0.80, 1.01], labels=CATS)

nb_fraud   = int(df["isFraud"].sum())
nb_attente = int((al["status"] == "EN_ATTENTE").sum())
nb_eleve   = int((al["risk_level"] == "ELEVE").sum())
montant_m  = al["amount"].sum() / 1e6
fraud_rate = df["isFraud"].mean() * 100

# ── Header ──
html(f"""
<div style="display:flex;align-items:flex-end;justify-content:space-between;margin-bottom:18px;">
  <div>
    <div class="page-title">Tableau de bord</div>
    <div class="page-sub" style="margin-bottom:0">Données PaySim simulées · {len(df):,} transactions · {len(al)} alertes</div>
  </div>
  <div style="display:flex;align-items:center;gap:8px;background:#fff5f5;border:1px solid #fed7d7;
              padding:7px 14px;border-radius:999px;">
    <span class="pulse"></span>
    <span style="font-size:12px;font-weight:600;color:#c53030;">{nb_attente} alertes en attente</span>
  </div>
</div>
""")

# ── KPI cards ──
kpis = [
    ("kpi-pink",  "Fraudes détectées", f"{nb_fraud}",          f"{fraud_rate:.2f}% des transactions"),
    ("kpi-blue",  "Transactions",      f"{len(df):,}",         "analysées par le modèle"),
    ("kpi-amber", "Alertes élevées",   f"{nb_eleve}",          f"sur {len(al)} alertes"),
    ("kpi-green", "Montant suspect",   f"{montant_m:.2f} M€",  "total des alertes"),
]
for col, (cls, label, value, delta) in zip(st.columns(4), kpis):
    with col:
        html(f'<div class="kpi-card {cls}"><div class="kpi-label">{label}</div>'
             f'<div class="kpi-value">{value}</div><div class="kpi-delta">{delta}</div></div>')

st.write("")

# ── Summary Fraud Report ──
with st.container(border=True):
    html("""
    <div style="display:flex;align-items:center;justify-content:space-between;margin:4px 4px 6px;">
      <div style="font-size:17px;font-weight:600;color:#2d3748;">Summary Fraud Report</div>
      <div style="font-size:12px;color:#4a5568;border:1px solid #e2e8f0;border-radius:8px;padding:6px 12px;background:#fff;">
        Step 1 – 744 · 31 jours simulés</div>
    </div>
    """)

    c_area, c_donut = st.columns([13, 6])

    with c_area:
        bins = 31
        df["day"] = pd.cut(df["step"], bins=bins, labels=False) + 1
        grp = (df.groupby(["day", "index_cat"], observed=False).size()
                 .unstack(fill_value=0).reindex(columns=CATS, fill_value=0)
                 .rolling(3, min_periods=1, center=True).mean())

        fig = go.Figure()
        for cat in CATS:
            fig.add_trace(go.Scatter(
                x=grp.index, y=grp[cat], name=cat, stackgroup="one",
                mode="lines+markers", line=dict(width=1.2, color=COLORS[cat], shape="spline"),
                marker=dict(size=4, color=COLORS[cat]),
                fillcolor=COLORS[cat],
                hovertemplate=f"<b>{cat}</b> : %{{y:.1f}}<br>Jour %{{x}}<extra></extra>",
            ))
        fig.update_layout(**cl(
            height=330,
            margin=dict(l=40, r=12, t=40, b=8),
            title=dict(text="<b>Jour 1 – Jour 31</b>", x=0.5, xanchor="center",
                       font=dict(size=13, color="#1a202c")),
            legend=dict(orientation="h", y=-0.15, x=0.5, xanchor="center"),
            xaxis=dict(showgrid=True, gridcolor="#edf2f7", dtick=4, linecolor="#e2e8f0",
                       tickfont=dict(size=10, color="#718096")),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

    with c_donut:
        counts = df["index_cat"].value_counts().reindex(CATS, fill_value=0)
        fig2 = go.Figure(go.Pie(
            labels=CATS, values=counts.values, hole=0.5, sort=False, direction="clockwise",
            marker=dict(colors=[COLORS[c] for c in CATS], line=dict(color="white", width=3)),
            textinfo="none",
            hovertemplate="<b>%{label}</b><br>%{value} transactions (%{percent})<extra></extra>",
        ))
        fig2.update_layout(**cl(
            height=330, showlegend=False,
            title=dict(text="<b>Transactions par indice</b>", x=0.5, xanchor="center",
                       font=dict(size=13, color="#1a202c")),
        ))
        st.plotly_chart(fig2, use_container_width=True, theme=None)

    avg_score = df["ml_score"].mean() * 100
    cells = "".join(
        f'<div class="stat-cell"><div class="stat-val" style="color:{COLORS[c]}">{int(counts[c]):,}</div>'
        f'<div class="stat-lbl" style="color:{COLORS[c]}">Indice {c.lower()}<br>transactions</div></div>'
        for c in CATS
    )
    html(f"""
    <div class="stat-row" style="margin-bottom:6px;">
      {cells}
      <div class="stat-cell"><div class="stat-val" style="color:#9f7aea">{avg_score:.2f}%</div>
        <div class="stat-lbl" style="color:#9f7aea">Score moyen<br>du groupe</div></div>
      <div class="stat-cell"><div class="stat-val" style="color:#2d3748">{len(df):,}</div>
        <div class="stat-lbl" style="color:#4a5568">Total<br>transactions</div></div>
    </div>
    """)

st.write("")

# ── TOP 10 ──
with st.container(border=True):
    html('<div style="font-size:17px;font-weight:600;color:#2d3748;margin:4px 4px 14px;">'
         'TOP 10 alertes frauduleuses</div>')

    top = al.sort_values("ml_score", ascending=False).head(10)
    status_map = {
        "EN_ATTENTE":   ("#edf2f7", "#4a5568", "En attente"),
        "EN_COURS":     ("#ebf8ff", "#2b6cb0", "En cours"),
        "CONFIRME":     ("#fff5f5", "#c53030", "Confirmée"),
        "FAUX_POSITIF": ("#f0fff4", "#276749", "Faux positif"),
    }
    rows = ""
    for _, r in top.iterrows():
        score = int(round(r["ml_score"] * 100))
        bar = "#e53e3e" if score >= 80 else "#ed8936"
        cell_bg = "#fde8e8" if score >= 80 else "#fdf6e3"
        bg, fg, lbl = status_map.get(r["status"], ("#edf2f7", "#4a5568", r["status"]))
        rows += (
            f'<tr><td style="font-family:JetBrains Mono,monospace;font-size:11.5px">{r["alert_id"]}</td>'
            f'<td style="font-family:JetBrains Mono,monospace;font-size:11.5px">{r["nameOrig"]}</td>'
            f'<td>{r["type"]}</td>'
            f'<td style="text-align:right">{r["amount"]:,.0f} €</td>'
            f'<td style="text-align:center;background:{cell_bg};font-weight:700;color:{bar}">{score}</td>'
            f'<td><span style="background:{bg};color:{fg};padding:3px 10px;border-radius:999px;'
            f'font-size:11px;font-weight:600">{lbl}</span></td>'
            f'<td><div style="height:14px;border-radius:3px;background:{bar};width:{score}%"></div></td></tr>'
        )
    html(f"""
    <div class="fr-wrap"><table class="fr-table">
      <thead><tr><th>Alerte</th><th>Compte émetteur</th><th>Type</th>
        <th style="text-align:right">Montant</th><th style="text-align:center">Fraud score</th>
        <th>Statut</th><th style="width:18%">Niveau</th></tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
    """)
