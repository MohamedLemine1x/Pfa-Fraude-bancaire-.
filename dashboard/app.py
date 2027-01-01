import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import streamlit as st
import plotly.graph_objects as go
import pandas as pd
from utils.data_provider import get_transactions, get_alerts
from utils.style import GLOBAL_CSS, cl, sidebar_nav, html
from utils.auth import require_auth

st.set_page_config(page_title="FraudScore", layout="wide", initial_sidebar_state="expanded")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth()

# L'accueil sert quatre roles : chacun est rendu par son propre module plutot
# que par des branchements dans un fichier commun. L'administrateur y voit
# l'etat de la plateforme, le client son compte, la cellule fraude la detection.
if user["role"] == "admin":
    from utils import accueil_admin

    with st.sidebar:
        sidebar_nav()
    accueil_admin.rendre(user)
    st.stop()

if user["role"] == "client":
    from utils import client_space as cs

    with st.sidebar:
        sidebar_nav()

    mine, alerts = cs.own_data(user["account"])
    cs.header(
        "Mon compte",
        f"Compte {user['account']} · suivi de vos opérations et des alertes "
        "vous concernant",
    )
    cs.status_banner(alerts)
    cs.summary(mine, alerts, user["account"])

    st.subheader("Vos dernières opérations")
    signalees = frozenset(alerts["tx_id"])
    cs.operations_list(mine, user["account"], limite=6, tx_signalees=signalees)

    # Apercu en lecture seule : les boutons de reponse vivent sur "Mes alertes",
    # pour ne pas dupliquer l'action et ses messages sur deux pages.
    st.subheader("Opérations signalées")
    cs.alerts_cards(alerts, account=user["account"], operations=mine,
                    lecture_seule=True)
    if not alerts.empty:
        st.page_link("pages/8_Mes_Alertes.py", label="Répondre à mes alertes",
                     icon=":material/arrow_forward:")
    st.stop()

df = get_transactions()
al = get_alerts()

with st.sidebar:
    sidebar_nav()

CATS   = ["Bon", "Faible", "Moyen", "Élevé"]
COLORS = {"Bon": "#48bb78", "Faible": "#c9a84c", "Moyen": "#1a1a1a", "Élevé": "#c53030"}
df["index_cat"] = pd.cut(df["ml_score"], bins=[-0.01, 0.15, 0.50, 0.80, 1.01], labels=CATS)

nb_fraud   = int(df["isFraud"].sum())
nb_attente = int((al["status"] == "EN_ATTENTE").sum())
nb_eleve   = int((al["risk_level"] == "ELEVE").sum())
montant_m  = al["amount"].sum() / 1e6
fraud_rate = df["isFraud"].mean() * 100
avg_score  = df["ml_score"].mean()

# ── Header ──
html("""
<div class="page-title">Vue d'ensemble &middot; Où en est la détection ?</div>
<div class="page-sub">PaySim &middot; analyse en temps réel des transactions et alertes de fraude</div>
""")

# ── Plan de charge de l'analyste connecte ───────────────────
# Le responsable pilote l'ensemble (ecran Pilotage) ; l'analyste, lui, a
# d'abord besoin de SES dossiers.
if user["role"] == "analyst" and user.get("analyst_name"):
    from utils.workload import plan_de_charge

    plan_de_charge(al, user["analyst_name"])

# ── Sparkline helper ──
bins_spark = 31
df["day"] = pd.cut(df["step"], bins=bins_spark, labels=False) + 1
daily_fraud = df.groupby("day")["isFraud"].sum().values
daily_tx = df.groupby("day").size().values
daily_score = df.groupby("day")["ml_score"].mean().values
daily_alert = al.groupby(pd.cut(al["step"], bins=bins_spark, labels=False))["amount"].sum().reindex(range(bins_spark), fill_value=0).values


def spark_svg(data, color="#c9a84c", w=140, h=36):
    vals = np.array(data, dtype=float)
    if len(vals) == 0 or vals.max() == 0:
        return ""
    mn, mx = vals.min(), vals.max()
    rng = mx - mn if mx != mn else 1
    pts = []
    for i, v in enumerate(vals):
        x = i / max(len(vals) - 1, 1) * w
        y = h - (v - mn) / rng * (h - 6) - 3
        pts.append(f"{x:.1f},{y:.1f}")
    poly = " ".join(pts)
    area = f"0,{h} " + poly + f" {w},{h}"
    return (
        f'<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none">'
        f'<polygon points="{area}" fill="{color}" opacity="0.10"/>'
        f'<polyline points="{poly}" fill="none" stroke="{color}" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'</svg>'
    )


ARROW_UP = '<svg viewBox="0 0 14 14"><path d="M7 11V3m0 0l-3 3m3-3l3 3"/></svg>'
ARROW_DOWN = '<svg viewBox="0 0 14 14"><path d="M7 3v8m0 0l3-3m-3 3l-3-3"/></svg>'

ICON_ALERT = '<svg viewBox="0 0 24 24"><path d="M12 9v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>'
ICON_TX = '<svg viewBox="0 0 24 24"><path d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"/></svg>'
ICON_BELL = '<svg viewBox="0 0 24 24"><path d="M15 17h5l-1.4-1.4A2 2 0 0118 14.2V11a6 6 0 00-4-5.7V5a2 2 0 10-4 0v.3C7.7 6.2 6 8.4 6 11v3.2c0 .5-.2 1-.6 1.4L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9"/></svg>'
ICON_EURO = '<svg viewBox="0 0 24 24"><path d="M12 8c-1.7 0-3 .9-3 2s1.3 2 3 2 3 .9 3 2-1.3 2-3 2m0-8c1.1 0 2.1.4 2.6 1M12 8V7m0 1v8m0 0v1m0-1c-1.1 0-2.1-.4-2.6-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>'

kpis = [
    ("Fraudes détectées", f"{nb_fraud}", f"{fraud_rate:.2f}% des transactions", "down", daily_fraud, "#c53030", ICON_ALERT),
    ("Transactions", f"{len(df):,}", "analysées par le modèle", "flat", daily_tx, "#c9a84c", ICON_TX),
    ("Alertes élevées", f"{nb_eleve}", f"sur {len(al)} alertes", "down", np.cumsum(daily_fraud[:20]) if len(daily_fraud) >= 20 else daily_fraud, "#c9a84c", ICON_BELL),
    ("Montant suspect", f"{montant_m:.1f}M&euro;", "total des alertes", "flat", daily_alert, "#1a1a1a", ICON_EURO),
]

kpi_cols = st.columns(4)
for col, (label, value, delta, direction, spark_data, color, icon) in zip(kpi_cols, kpis):
    with col:
        arrow = {"up": ARROW_UP, "down": ARROW_DOWN, "flat": ""}[direction]
        html(f"""
        <div class="kpi-ref">
          <div class="kpi-ref-icon">{icon}</div>
          <div class="kpi-ref-label">{label}</div>
          <div class="kpi-ref-value">{value}</div>
          <div class="kpi-ref-spark">{spark_svg(spark_data, color)}</div>
          <div class="kpi-ref-delta {direction}">{arrow} {delta}</div>
        </div>
        """)

st.write("")

# ── ROW 1: Trend chart + Right side cards ──
c_main, c_right = st.columns([2.2, 1])

with c_main:
    with st.container(border=True):
        html("""<div class="card-head">
          <span class="card-head-title">Évolution des fraudes par indice</span>
          <span class="card-head-sub">Moyenne lissée sur 31 jours</span>
          <div class="card-head-right"><span class="card-head-tag">Jour &middot; Toutes les données</span></div>
        </div>""")

        grp = (df.groupby(["day", "index_cat"], observed=False).size()
                 .unstack(fill_value=0).reindex(columns=CATS, fill_value=0)
                 .rolling(3, min_periods=1, center=True).mean())
        daily_avg = grp.sum(axis=1).mean()

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=grp.index, y=grp.sum(axis=1), name="Transactions",
            mode="lines", line=dict(width=2.5, color="#c9a84c", shape="spline"),
            fill="tozeroy", fillcolor="rgba(201,168,76,0.08)",
            hovertemplate="<b>Jour %{x}</b><br>%{y:.0f} transactions<extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=grp.index, y=[daily_avg] * len(grp), name="Cible",
            mode="lines", line=dict(width=2, color="#1a1a1a", dash="dash"),
            hovertemplate="Cible : %{y:.0f}<extra></extra>",
        ))
        fig.update_layout(**cl(
            height=340,
            margin=dict(l=50, r=20, t=10, b=50),
            legend=dict(orientation="h", y=-0.18, x=0.5, xanchor="center"),
            xaxis=dict(showgrid=False, dtick=4, title=""),
            yaxis=dict(gridcolor="#f2ede5", title="", zeroline=False),
            plot_bgcolor="#fff",
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

        html(f"""<div class="card-bullets">
          &bull; Moyenne : <b>{daily_avg:.0f}</b> transactions/jour
          &bull; Pic : <b>Jour {int(grp.sum(axis=1).idxmax())}</b>
          &bull; Score moyen : <b>{avg_score:.3f}</b>
        </div>""")

with c_right:
    with st.container(border=True):
        html("""<div class="section-q">Où se concentre la fraude ?</div>
          <div class="section-q-sub">Répartition par type d'opération</div>""")

        type_fraud = (df[df["isFraud"] == 1].groupby("type").size().sort_values(ascending=False))
        type_total = df.groupby("type").size()
        max_val = type_fraud.max() if len(type_fraud) else 1

        bars_html = '<div class="hbar-wrap">'
        for t_type, count in type_fraud.items():
            pct = count / type_total.get(t_type, 1) * 100
            width_pct = count / max_val * 100
            bars_html += (
                f'<div class="hbar-row">'
                f'<div class="hbar-label">{t_type}</div>'
                f'<div class="hbar-track"><div class="hbar-fill" style="width:{width_pct:.1f}%;background:#c9a84c"></div></div>'
                f'<div class="hbar-val">{pct:.1f}%</div>'
                f'</div>'
            )
        for t_type in type_total.index:
            if t_type not in type_fraud.index:
                bars_html += (
                    f'<div class="hbar-row">'
                    f'<div class="hbar-label">{t_type}</div>'
                    f'<div class="hbar-track"><div class="hbar-fill" style="width:0;background:#e5dfd4"></div></div>'
                    f'<div class="hbar-val">0.0%</div>'
                    f'</div>'
                )
        bars_html += '</div>'
        html(bars_html)

st.write("")

# ── ROW 2: Heatmap + Donut ──
c_heat, c_donut = st.columns([1.6, 1])

with c_heat:
    with st.container(border=True):
        html("""<div class="section-q">Quand la fraude survient-elle ?</div>
          <div class="section-q-sub">Volume de transactions par semaine et tranche horaire</div>""")

        df["hour_bin"] = pd.cut(df["step"] % 24, bins=[0, 4, 8, 12, 16, 20, 24],
                                labels=["0-4h", "4-8h", "8-12h", "12-16h", "16-20h", "20-24h"],
                                include_lowest=True)
        df["week"] = ((df["step"] - 1) // 168).clip(upper=3)
        week_labels = ["Sem 1", "Sem 2", "Sem 3", "Sem 4+"]
        hour_cols = ["0-4h", "4-8h", "8-12h", "12-16h", "16-20h", "20-24h"]

        heatmap = df.groupby(["week", "hour_bin"], observed=False).size().unstack(fill_value=0)
        max_cell = heatmap.values.max() if heatmap.values.max() > 0 else 1

        def cell_style(val):
            r = val / max_cell
            if r > 0.7:
                return "background:#c9a84c;color:#fff;font-weight:800"
            elif r > 0.5:
                return "background:#d4b761;color:#fff;font-weight:700"
            elif r > 0.3:
                return "background:#e8d9b0;color:#1a1a1a;font-weight:600"
            elif r > 0.15:
                return "background:#f5edda;color:#6b6560"
            return "background:#faf7f2;color:#9a938b"

        th = "".join(f"<th>{h}</th>" for h in hour_cols)
        rows_html = ""
        for w_idx in range(min(4, len(heatmap))):
            if w_idx not in heatmap.index:
                continue
            row_total = int(heatmap.loc[w_idx].sum())
            cells = "".join(
                f'<td style="{cell_style(heatmap.loc[w_idx].get(h, 0))}">{int(heatmap.loc[w_idx].get(h, 0)):,}</td>'
                for h in hour_cols
            )
            rows_html += f'<tr><td class="hm-row-label">{week_labels[w_idx]}</td>{cells}<td class="hm-total">{row_total:,}</td></tr>'

        totals_row = "".join(f'<td class="hm-total">{int(heatmap[h].sum()):,}</td>' for h in hour_cols)
        grand_total = int(heatmap.values.sum())

        html(f"""
        <div class="hm-wrap"><table class="hm-table">
          <thead><tr><th></th>{th}<th>Total</th></tr></thead>
          <tbody>{rows_html}
            <tr><td class="hm-row-label" style="font-weight:700">Total</td>
            {totals_row}
            <td class="hm-total" style="font-weight:900">{grand_total:,}</td></tr>
          </tbody>
        </table></div>
        """)

        busiest = heatmap.stack()
        busiest_idx = busiest.idxmax()
        html(f"""<div class="card-bullets">
          &bull; Pic : <b>{week_labels[busiest_idx[0]]}, {busiest_idx[1]}</b> ({int(busiest.max()):,} transactions)
          &bull; <b>{nb_fraud:,}</b> fraudes au total
        </div>""")

with c_donut:
    with st.container(border=True):
        html("""<div class="section-q">Où va l'argent ?</div>
          <div class="section-q-sub">Répartition par niveau de risque</div>""")

        counts = df["index_cat"].value_counts().reindex(CATS, fill_value=0)
        total = counts.sum()

        fig2 = go.Figure(go.Pie(
            labels=CATS, values=counts.values, hole=0.6, sort=False, direction="clockwise",
            marker=dict(colors=[COLORS[c] for c in CATS], line=dict(color="white", width=3)),
            textinfo="none",
            hovertemplate="<b>%{label}</b><br>%{value:,} (%{percent})<extra></extra>",
        ))
        fig2.add_annotation(
            text=f"<b style='font-size:22px'>{total:,}</b><br><span style='font-size:11px;color:#9a938b'>Total</span>",
            x=0.5, y=0.5, showarrow=False, font=dict(size=16, color="#1a1a1a"),
        )
        fig2.update_layout(**cl(
            height=280, showlegend=False,
            margin=dict(l=10, r=10, t=10, b=10),
        ))
        st.plotly_chart(fig2, use_container_width=True, theme=None)

        legend_html = "".join(
            f'<div style="display:flex;align-items:center;gap:8px;padding:3px 0">'
            f'<span style="width:12px;height:12px;border-radius:3px;background:{COLORS[c]};flex-shrink:0"></span>'
            f'<span style="font-size:12px;color:#6b6560;flex:1">{c}</span>'
            f'<span style="font-size:12px;font-weight:700;color:#1a1a1a">{int(counts[c]):,}</span>'
            f'</div>'
            for c in CATS
        )
        html(f'<div style="padding:0 8px">{legend_html}</div>')

st.write("")

# ── ROW 3: Score matrix ──
with st.container(border=True):
    html("""<div class="card-head">
      <span class="card-head-title">Qui est le plus touche ?</span>
      <span class="card-head-sub">Score moyen par type d'opération et niveau de risque</span>
    </div>""")

    c_matrix, c_top = st.columns([1.2, 1])

    with c_matrix:
        types_list = sorted(df["type"].unique())
        risk_levels = ["ELEVE", "MODERE", "FAIBLE"]
        risk_labels = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}

        m_th = "".join(f"<th>{risk_labels[r]}</th>" for r in risk_levels)
        m_rows = ""
        for t in types_list:
            cells = ""
            for r in risk_levels:
                subset = df[(df["type"] == t) & (df["risk_level"] == r)]
                if len(subset) == 0:
                    cells += '<td class="matrix-cell-neutral">-</td>'
                else:
                    val = subset["ml_score"].mean()
                    if r == "ELEVE" and val > 0.7:
                        cls = "matrix-cell-bad"
                    elif val > 0.3:
                        cls = "matrix-cell-warn"
                    else:
                        cls = "matrix-cell-good"
                    cells += f'<td class="{cls}">{val:.1%}</td>'
            m_rows += f"<tr><td>{t}</td>{cells}</tr>"

        html(f"""
        <div class="matrix-wrap"><table class="matrix-table">
          <thead><tr><th>Type</th>{m_th}</tr></thead>
          <tbody>{m_rows}</tbody>
        </table></div>
        """)

    with c_top:
        html("""<div class="section-q">Quelles alertes traiter ?</div>
          <div class="section-q-sub">Top 5 alertes par score décroissant</div>""")

        top5 = al.sort_values("ml_score", ascending=False).head(5)
        for _, r in top5.iterrows():
            score = r["ml_score"]
            bar_color = "#c53030" if score >= 0.8 else "#c9a84c" if score >= 0.5 else "#9a938b"
            html(f"""
            <div style="display:flex;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid #f2ede5">
              <span style="font-family:JetBrains Mono,monospace;font-size:11px;color:#6b6560;flex:0 0 70px">{r['alert_id']}</span>
              <span style="font-size:12px;color:#9a938b;flex:0 0 70px">{r['type']}</span>
              <div style="flex:1;height:18px;background:#f2ede5;border-radius:4px;overflow:hidden">
                <div style="width:{score*100:.0f}%;height:100%;background:{bar_color};border-radius:4px"></div>
              </div>
              <span style="font-size:14px;font-weight:800;color:{bar_color};flex:0 0 42px;text-align:right">{score:.2f}</span>
            </div>
            """)

st.write("")

# ── ROW 4: Full table TOP 10 ──
with st.container(border=True):
    html("""<div class="card-head">
      <span class="card-head-title">Alertes les plus critiques</span>
      <span class="card-head-sub">Les 10 alertes au score le plus élevé</span>
    </div>""")

    top = al.sort_values("ml_score", ascending=False).head(10)
    status_map = {
        "EN_ATTENTE":   ("#f5f0e8", "#6b6560", "En attente"),
        "EN_COURS":     ("#fdf8ef", "#9a7a1c", "En cours"),
        "CONFIRME":     ("#fde8e8", "#c53030", "Confirmée"),
        "FAUX_POSITIF": ("#f0f9f1", "#276749", "Faux positif"),
    }
    rows = ""
    for _, r in top.iterrows():
        score = int(round(r["ml_score"] * 100))
        bar = "#c53030" if score >= 80 else "#c9a84c"
        cell_bg = "#fde8e8" if score >= 80 else "#fdf8ef"
        bg, fg, lbl = status_map.get(r["status"], ("#f5f0e8", "#6b6560", r["status"]))
        rows += (
            f'<tr><td style="font-family:JetBrains Mono,monospace;font-size:11.5px">{r["alert_id"]}</td>'
            f'<td style="font-family:JetBrains Mono,monospace;font-size:11.5px">{r["nameOrig"]}</td>'
            f'<td>{r["type"]}</td>'
            f'<td style="text-align:right">{r["amount"]:,.0f} &euro;</td>'
            f'<td style="text-align:center;background:{cell_bg};font-weight:800;color:{bar};border-radius:4px">{score}</td>'
            f'<td><span style="background:{bg};color:{fg};padding:4px 12px;border-radius:999px;'
            f'font-size:11px;font-weight:600">{lbl}</span></td>'
            f'<td><div style="height:16px;border-radius:4px;background:{bar};width:{score}%"></div></td></tr>'
        )
    html(f"""
    <div class="fr-wrap"><table class="fr-table">
      <thead><tr><th>Alerte</th><th>Compte émetteur</th><th>Type</th>
        <th style="text-align:right">Montant</th><th style="text-align:center">Score</th>
        <th>Statut</th><th style="width:18%">Niveau</th></tr></thead>
      <tbody>{rows}</tbody>
    </table></div>
    """)

# ── Info circle (bottom-left like reference) ──
html("""
<div class="info-circle">
  <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4m0-4h.01"/></svg>
</div>
""")
