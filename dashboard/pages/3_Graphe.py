import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from collections import defaultdict

import numpy as np
import pandas as pd
import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from utils.data_provider import get_transactions
from utils.style import GLOBAL_CSS, cl, sidebar_nav, html
from utils.auth import require_auth

st.set_page_config(page_title="Graphe — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="3_Graphe")
with st.sidebar:
    sidebar_nav()

html("""
<style>
.pt-card { background:#fff; border:1px solid #e5dfd4; border-radius:12px; padding:13px 14px; margin-bottom:10px; }
.pt-head { display:flex; align-items:center; gap:10px; }
.pt-icon { width:30px; height:30px; border-radius:8px; display:flex; align-items:center; justify-content:center;
           font-size:15px; flex-shrink:0; }
.pt-title { font-size:13px; font-weight:700; color:#2d2a26; }
.pt-desc { font-size:11px; color:#9a938b; margin-top:1px; }
.pt-count { margin-left:auto; font-size:20px; font-weight:800; font-variant-numeric:tabular-nums; }
.pt-item { font-family:'JetBrains Mono',monospace; font-size:10.5px; color:#6b6560; background:#faf7f2;
           border:1px solid #e5dfd4; border-radius:6px; padding:4px 7px; margin-top:6px;
           white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.pt-empty { font-size:11px; color:#9a938b; margin-top:6px; font-style:italic; }
.acc-head { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:4px 0 12px; }
.acc-id { font-family:'JetBrains Mono',monospace; font-size:17px; font-weight:700; color:#1a1a1a; }
.role-chip { font-size:11px; font-weight:600; padding:3px 10px; border-radius:999px; }
</style>
""")

RISK_RANK = {"FAIBLE": 0, "MODERE": 1, "ELEVE": 2}
RISK_COLOR = {"ELEVE": "#c53030", "MODERE": "#c9a84c", "FAIBLE": "#9a938b"}
RISK_LABEL = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}
ROLES = {
    "cycle":   ("Cycle",         "#805ad5", "#f3eefc", "&#x21bb;", "L'argent revient a son point de depart"),
    "fan_out": ("Dispersion",    "#c53030", "#fde8e8", "&#x2192;", "Un compte envoie vers &ge; 4 comptes (mules)"),
    "fan_in":  ("Concentration", "#c9a84c", "#fdf8ef", "&#x2190;", "&ge; 4 comptes envoient vers un seul"),
    "transit": ("Transit",       "#1a1a1a", "#f2ede5", "&#x21c4;", "Ressort ce qui entre (&plusmn; 20 %)"),
}


def eur(x):
    return f"{x:,.0f} €".replace(",", " ")


def short(acc):
    return acc[:1] + "…" + acc[-4:]


df = get_transactions()

# ── Header ──
html("""
<div class="page-title">Graphe transactionnel · Ou circule l'argent suspect ?</div>
<div class="page-sub">Reseau de comptes G = (V, E) · detection automatique des schemas de blanchiment</div>
""")

# ── Filters ──
with st.container(border=True):
    f1, f2, f3, f4, f5 = st.columns([3, 2.4, 1.6, 1.6, 1.6])
    step_range = f1.slider("Période (steps = heures simulées)",
                           int(df["step"].min()), int(df["step"].max()),
                           (int(df["step"].min()), int(df["step"].max())), step=6)
    risk_sel = f2.multiselect("Niveaux de risque", ["ELEVE", "MODERE", "FAIBLE"],
                              default=["ELEVE", "MODERE"],
                              format_func=lambda r: RISK_LABEL[r])
    layout_algo = f3.selectbox("Disposition", ["Force", "Kamada-Kawai", "Circulaire"])
    max_nodes = f4.slider("Nœuds max", 20, 150, 90, step=10)
    f5.write("")
    with_ctx = f5.toggle("Voisinage", value=False,
                         help="Ajoute les transactions à faible risque des comptes suspects, pour voir leur contexte.")

# ── Build the graph ──
win = df[df["step"].between(*step_range)]
core = win[win["risk_level"].isin(risk_sel)]
if with_ctx and len(core):
    suspects = set(core["nameOrig"]) | set(core["nameDest"])
    ctx = win[~win.index.isin(core.index)
              & (win["nameOrig"].isin(suspects) | win["nameDest"].isin(suspects))]
    sub = pd.concat([core, ctx])
else:
    sub = core

if sub.empty:
    st.info("Aucune transaction pour ces filtres. Élargissez la période ou les niveaux de risque.")
    st.stop()

edges = (sub.groupby(["nameOrig", "nameDest"], observed=True)
            .agg(amount=("amount", "sum"), count=("id", "count"), score=("ml_score", "max"),
                 risk=("risk_level", lambda s: max(s, key=RISK_RANK.get)),
                 first=("step", "min"), last=("step", "max"))
            .reset_index())

G = nx.DiGraph()
for e in edges.itertuples(index=False):
    G.add_edge(e.nameOrig, e.nameDest, amount=e.amount, count=e.count, score=e.score,
               risk=e.risk, first=e.first, last=e.last)


def node_risk(n):
    risks = [d["risk"] for *_, d in G.in_edges(n, data=True)] + [d["risk"] for *_, d in G.out_edges(n, data=True)]
    return max(risks, key=RISK_RANK.get)


if G.number_of_nodes() > max_nodes:
    ranked = sorted(G.nodes(), key=lambda n: (RISK_RANK[node_risk(n)], G.degree(n)), reverse=True)
    G = G.subgraph(ranked[:max_nodes]).copy()
    G.remove_nodes_from([n for n in list(G.nodes()) if G.degree(n) == 0])

nodes = list(G.nodes())
risk_of = {n: node_risk(n) for n in nodes}
in_vol = {n: sum(d["amount"] for *_, d in G.in_edges(n, data=True)) for n in nodes}
out_vol = {n: sum(d["amount"] for *_, d in G.out_edges(n, data=True)) for n in nodes}
vol = {n: in_vol[n] + out_vol[n] for n in nodes}
max_vol = max(vol.values()) if vol else 1

# ── Pattern detection (on suspicious flows only — context edges would just add noise) ──
S = G.edge_subgraph([(u, v) for u, v, d in G.edges(data=True) if d["risk"] != "FAIBLE"]).copy()
s_in = {n: sum(d["amount"] for *_, d in S.in_edges(n, data=True)) for n in S}
s_out = {n: sum(d["amount"] for *_, d in S.out_edges(n, data=True)) for n in S}

_raw_cycles = []
for c in nx.simple_cycles(S, length_bound=6):
    if len(c) >= 2:
        _raw_cycles.append(c)
    if len(_raw_cycles) >= 50:
        break
cycles = sorted(_raw_cycles, key=len, reverse=True)[:12]
cycle_edges = {(c[i], c[(i + 1) % len(c)]) for c in cycles for i in range(len(c))}
roles = defaultdict(list)
for c in cycles:
    for n in c:
        if "cycle" not in roles[n]:
            roles[n].append("cycle")
fan_out = sorted((n for n in S if S.out_degree(n) >= 4), key=S.out_degree, reverse=True)
fan_in = sorted((n for n in S if S.in_degree(n) >= 4), key=S.in_degree, reverse=True)
transit = [n for n in S if s_in[n] > 0 and s_out[n] > 0 and 0.8 <= s_out[n] / s_in[n] <= 1.25]
for n in fan_out:
    roles[n].append("fan_out")
for n in fan_in:
    roles[n].append("fan_in")
for n in transit:
    roles[n].append("transit")

pagerank = nx.pagerank(G, weight="amount") if G.number_of_edges() else {n: 0 for n in nodes}
between = nx.betweenness_centrality(G, k=min(len(nodes), 50)) if len(nodes) > 2 else {n: 0 for n in nodes}

# ── KPIs ──
nb_high = sum(1 for n in nodes if risk_of[n] == "ELEVE")
susp_vol = edges.loc[edges["risk"] != "FAIBLE", "amount"].sum()
kpis = [
    ("kpi-blue",   "Comptes",            f"{len(nodes)}",              f"{G.number_of_edges()} flux agrégés"),
    ("kpi-pink",   "Comptes à risque",   f"{nb_high}",                 "niveau élevé"),
    ("kpi-purple", "Cycles détectés",    f"{len(cycles)}",             f"{len({n for c in cycles for n in c})} comptes impliqués"),
    ("kpi-amber",  "Mules / collecteurs", f"{len(fan_out) + len(fan_in)}", "dispersion + concentration"),
    ("kpi-green",  "Volume suspect",     f"{susp_vol / 1e6:.2f} M€",   f"densité {nx.density(G):.3f}"),
]
for col, (cls, label, value, delta) in zip(st.columns(5), kpis):
    with col:
        html(f'<div class="kpi-card {cls}" style="padding:16px 18px 14px">'
             f'<div class="kpi-label">{label}</div>'
             f'<div class="kpi-value" style="font-size:26px">{value}</div>'
             f'<div class="kpi-delta">{delta}</div></div>')

st.write("")

# ── Layout ──
n_nodes = max(len(nodes), 1)
if layout_algo == "Kamada-Kawai":
    try:
        pos = nx.kamada_kawai_layout(G.to_undirected())
    except Exception:
        pos = nx.spring_layout(G, seed=7)
elif layout_algo == "Circulaire":
    pos = nx.circular_layout(G)
else:
    pos = nx.spring_layout(G, seed=7, k=2.6 / np.sqrt(n_nodes), iterations=80)

# ── Figure ──
fig = go.Figure()

# Cycle edges drawn underneath as a thick purple glow
if cycle_edges:
    xs, ys = [], []
    for u, v in cycle_edges:
        if u in pos and v in pos:
            xs += [pos[u][0], pos[v][0], None]
            ys += [pos[u][1], pos[v][1], None]
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", hoverinfo="skip", showlegend=False,
                             line=dict(color="rgba(128,90,213,0.28)", width=9)))

# Edges grouped by risk and thickness (one trace per group keeps the figure light)
groups = defaultdict(lambda: ([], []))
mid_x, mid_y, mid_text, mid_color = [], [], [], []
annotations = []
for u, v, d in G.edges(data=True):
    (x0, y0), (x1, y1) = pos[u], pos[v]
    width = 1.0 if d["count"] == 1 else 2.0 if d["count"] <= 3 else 3.2
    gx, gy = groups[(d["risk"], width)]
    gx += [x0, x1, None]
    gy += [y0, y1, None]
    mid_x.append(x0 + 0.5 * (x1 - x0))
    mid_y.append(y0 + 0.5 * (y1 - y0))
    mid_color.append(RISK_COLOR[d["risk"]])
    mid_text.append(
        f"<b>{u} → {v}</b><br>{d['count']} transaction(s) · {eur(d['amount'])}"
        f"<br>Score max {d['score']:.2f} · risque {RISK_LABEL[d['risk']]}"
        f"<br>Steps {d['first']} – {d['last']}"
    )
    if G.number_of_edges() <= 260:
        annotations.append(dict(
            x=x0 + 0.62 * (x1 - x0), y=y0 + 0.62 * (y1 - y0),
            ax=x0 + 0.48 * (x1 - x0), ay=y0 + 0.48 * (y1 - y0),
            xref="x", yref="y", axref="x", ayref="y", text="",
            showarrow=True, arrowhead=2, arrowsize=1.1, arrowwidth=max(1.0, width * 0.8),
            arrowcolor=RISK_COLOR[d["risk"]], opacity=0.85,
        ))

for (risk, width), (gx, gy) in sorted(groups.items(), key=lambda kv: RISK_RANK[kv[0][0]]):
    alpha = 0.35 if risk == "FAIBLE" else 0.7
    rgb = {"ELEVE": "197,48,48", "MODERE": "201,168,76", "FAIBLE": "154,147,139"}[risk]
    fig.add_trace(go.Scatter(x=gx, y=gy, mode="lines", hoverinfo="skip", showlegend=False,
                             line=dict(color=f"rgba({rgb},{alpha})", width=width)))

fig.add_trace(go.Scatter(x=mid_x, y=mid_y, mode="markers", showlegend=False,
                         marker=dict(size=10, color="rgba(0,0,0,0)"),
                         hovertemplate="%{hovertext}<extra></extra>", hovertext=mid_text))

# Soft halo behind high-risk nodes
halo = [n for n in nodes if risk_of[n] == "ELEVE"]
fig.add_trace(go.Scatter(
    x=[pos[n][0] for n in halo], y=[pos[n][1] for n in halo], mode="markers",
    hoverinfo="skip", showlegend=False,
    marker=dict(size=[30 + 30 * np.sqrt(vol[n] / max_vol) for n in halo],
                color="rgba(197,48,48,0.12)", line_width=0),
))


def hover(n):
    role_txt = ", ".join(ROLES[r][0] for r in roles.get(n, [])) or "—"
    kind = "Commerçant" if n.startswith("M") else "Client"
    return (
        f"<b>{n}</b> · {kind}<br>"
        f"Risque <b>{RISK_LABEL[risk_of[n]]}</b> · Schémas : {role_txt}<br>"
        f"Entrant {eur(in_vol[n])} ({G.in_degree(n)})<br>"
        f"Sortant {eur(out_vol[n])} ({G.out_degree(n)})<br>"
        f"PageRank {pagerank.get(n, 0):.3f}<br><i>Cliquer pour inspecter</i>"
    )


fig.add_trace(go.Scatter(
    x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes],
    mode="markers+text", showlegend=False,
    text=[short(n) if roles.get(n) else "" for n in nodes],
    textposition="top center", textfont=dict(size=9.5, color="#6b6560"),
    customdata=nodes,
    hovertemplate="%{hovertext}<extra></extra>", hovertext=[hover(n) for n in nodes],
    marker=dict(
        size=[12 + 26 * np.sqrt(vol[n] / max_vol) for n in nodes],
        color=[RISK_COLOR[risk_of[n]] for n in nodes],
        symbol=["square" if n.startswith("M") else "circle" for n in nodes],
        line=dict(color=["#805ad5" if "cycle" in roles.get(n, []) else "#ffffff" for n in nodes],
                  width=[3.5 if "cycle" in roles.get(n, []) else 2 for n in nodes]),
    ),
))

legend_items = [
    ("Risque élevé", dict(color=RISK_COLOR["ELEVE"], size=11)),
    ("Risque modéré", dict(color=RISK_COLOR["MODERE"], size=11)),
    ("Risque faible", dict(color=RISK_COLOR["FAIBLE"], size=11)),
    ("Membre d'un cycle", dict(color="white", size=11, line=dict(color="#805ad5", width=3))),
    ("Commerçant", dict(color="#9a938b", size=10, symbol="square")),
]
for name, marker in legend_items:
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=name, marker=marker))

fig.update_layout(**cl(
    height=620,
    margin=dict(l=8, r=8, t=8, b=40),
    plot_bgcolor="#faf7f2",
    xaxis=dict(visible=False),
    yaxis=dict(visible=False, scaleanchor="x"),
    annotations=annotations,
    dragmode="pan",
    clickmode="event+select",
    legend=dict(orientation="h", x=0.5, y=-0.01, xanchor="center", yanchor="top",
                bgcolor="rgba(0,0,0,0)"),
))

c_graph, c_side = st.columns([3.2, 1])

with c_graph:
    with st.container(border=True):
        event = st.plotly_chart(fig, use_container_width=True, theme=None, key="tx_graph",
                                on_select="rerun", selection_mode="points",
                                config={"scrollZoom": True, "displaylogo": False})
        html('<div style="font-size:11.5px;color:#9a938b;padding:0 6px 4px">'
             'Molette pour zoomer · glisser pour se déplacer · survol d\'une flèche pour le détail du flux · '
             '<b>clic sur un nœud pour l\'inspecter</b></div>')

with c_side:
    html('<div class="sec-header" style="margin-top:0">Patterns détectés</div>')
    pattern_lists = {
        "cycle":   [" → ".join(short(n) for n in c + [c[0]]) for c in cycles],
        "fan_out": [f"{short(n)} → {S.out_degree(n)} comptes" for n in fan_out],
        "fan_in":  [f"{S.in_degree(n)} comptes → {short(n)}" for n in fan_in],
        "transit": [f"{short(n)} · {eur(s_in[n])} → {eur(s_out[n])}" for n in transit],
    }
    for key, items in pattern_lists.items():
        name, color, bg, icon, desc = ROLES[key]
        body = "".join(f'<div class="pt-item">{it}</div>' for it in items[:3])
        if len(items) > 3:
            body += f'<div class="pt-empty">+ {len(items) - 3} autre(s)</div>'
        if not items:
            body = '<div class="pt-empty">Aucun pour ces filtres</div>'
        html(f"""
        <div class="pt-card" style="border-left:4px solid {color}">
          <div class="pt-head">
            <div class="pt-icon" style="background:{bg}">{icon}</div>
            <div><div class="pt-title">{name}</div><div class="pt-desc">{desc}</div></div>
            <div class="pt-count" style="color:{color}">{len(items)}</div>
          </div>
          {body}
        </div>
        """)

# ── Account selection (click on the graph or pick from the list) ──
ranked_nodes = sorted(nodes, key=lambda n: (RISK_RANK[risk_of[n]], len(roles.get(n, [])), pagerank.get(n, 0)),
                      reverse=True)
clicked = None
points = event.selection.points if event and event.selection else []
for p in points:
    if p.get("customdata") in G:
        clicked = p["customdata"]
        break
if clicked and clicked != st.session_state.get("_last_clicked"):
    st.session_state["_last_clicked"] = clicked
    st.session_state["inspect_acc"] = clicked
if st.session_state.get("inspect_acc") not in nodes:
    st.session_state["inspect_acc"] = ranked_nodes[0]

st.write("")
tab_inspect, tab_central, tab_time = st.tabs(["Inspecteur de compte", "Centralite", "Chronologie"])

with tab_inspect:
    acc = st.selectbox("Compte à inspecter", ranked_nodes, key="inspect_acc",
                       format_func=lambda n: f"{n}  ·  {RISK_LABEL[risk_of[n]]}"
                                             + (f"  ·  {', '.join(ROLES[r][0] for r in roles[n])}" if roles.get(n) else ""))
    chips = "".join(
        f'<span class="role-chip" style="background:{ROLES[r][2]};color:{ROLES[r][1]}">{ROLES[r][3]} {ROLES[r][0]}</span>'
        for r in roles.get(acc, [])
    )
    html(f"""
    <div class="acc-head">
      <span class="acc-id">{acc}</span>
      <span class="badge badge-{risk_of[acc].lower()}">Risque {RISK_LABEL[risk_of[acc]]}</span>
      {chips}
    </div>
    """)
    acc_tx = sub[(sub["nameOrig"] == acc) | (sub["nameDest"] == acc)].copy()
    m = st.columns(5)
    stats = [
        ("Volume entrant", eur(in_vol[acc])),
        ("Volume sortant", eur(out_vol[acc])),
        ("Contreparties", f"{len(set(G.predecessors(acc)) | set(G.successors(acc)))}"),
        ("Score ML max", f"{acc_tx['ml_score'].max():.2f}"),
        ("PageRank", f"{pagerank.get(acc, 0):.3f}"),
    ]
    for col, (label, value) in zip(m, stats):
        col.metric(label, value)

    acc_tx["Sens"] = np.where(acc_tx["nameOrig"] == acc, "↗ Sortant", "↘ Entrant")
    acc_tx["Contrepartie"] = np.where(acc_tx["nameOrig"] == acc, acc_tx["nameDest"], acc_tx["nameOrig"])
    st.dataframe(
        acc_tx.sort_values("step")[["id", "step", "Sens", "Contrepartie", "type", "amount", "ml_score", "risk_level"]]
              .rename(columns={"id": "Transaction", "step": "Step", "type": "Type", "amount": "Montant",
                               "ml_score": "Score ML", "risk_level": "Risque"}),
        use_container_width=True, hide_index=True,
        column_config={
            "Montant": st.column_config.NumberColumn(format="%.0f €"),
            "Score ML": st.column_config.ProgressColumn(min_value=0, max_value=1, format="%.2f"),
        },
    )

with tab_central:
    cen = pd.DataFrame({
        "Compte": nodes,
        "Risque": [RISK_LABEL[risk_of[n]] for n in nodes],
        "Schémas": [", ".join(ROLES[r][0] for r in roles.get(n, [])) for n in nodes],
        "PageRank": [pagerank.get(n, 0) for n in nodes],
        "Intermédiarité": [between.get(n, 0) for n in nodes],
        "Entrant": [G.in_degree(n) for n in nodes],
        "Sortant": [G.out_degree(n) for n in nodes],
        "Volume": [vol[n] for n in nodes],
    }).sort_values("PageRank", ascending=False).head(15)
    html('<div style="font-size:12px;color:#9a938b;margin-bottom:8px">'
         '<b>PageRank</b> : comptes vers lesquels l\'argent converge · '
         '<b>Intermédiarité</b> : comptes par lesquels l\'argent transite (typique des mules)</div>')
    st.dataframe(
        cen, use_container_width=True, hide_index=True,
        column_config={
            "PageRank": st.column_config.ProgressColumn(min_value=0, max_value=float(cen["PageRank"].max() or 1),
                                                        format="%.3f"),
            "Intermédiarité": st.column_config.ProgressColumn(
                min_value=0, max_value=float(cen["Intermédiarité"].max() or 1), format="%.3f"),
            "Volume": st.column_config.NumberColumn(format="%.0f €"),
        },
    )

with tab_time:
    html('<div style="font-size:12px;color:#9a938b;margin-bottom:4px">'
         'Chaque point est une transaction du graphe affiché · les schémas de blanchiment apparaissent '
         'comme des rafales de transactions rapprochées dans le temps</div>')
    tl = sub[sub["nameOrig"].isin(nodes) & sub["nameDest"].isin(nodes)].copy()
    tl["in_cycle"] = [(o, d) in cycle_edges for o, d in zip(tl["nameOrig"], tl["nameDest"])]
    fig_t = go.Figure()
    for risk in ["FAIBLE", "MODERE", "ELEVE"]:
        part = tl[tl["risk_level"] == risk]
        fig_t.add_trace(go.Scatter(
            x=part["step"], y=part["amount"], mode="markers", name=RISK_LABEL[risk],
            marker=dict(color=RISK_COLOR[risk], size=7 + 10 * part["ml_score"], opacity=0.8,
                        line=dict(color=np.where(part["in_cycle"], "#805ad5", "white"),
                                  width=np.where(part["in_cycle"], 2.5, 1))),
            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]} → %{customdata[2]}"
                          "<br>Step %{x} · %{y:,.0f} €<extra></extra>",
            customdata=part[["id", "nameOrig", "nameDest"]].values,
        ))
    fig_t.update_layout(**cl(
        height=340,
        legend=dict(orientation="h", y=1.08, x=0),
        xaxis=dict(title="Step (heure simulée)", showgrid=True, gridcolor="#f2ede5"),
        yaxis=dict(title="Montant (€, échelle log)", type="log", gridcolor="#f2ede5"),
    ))
    st.plotly_chart(fig_t, use_container_width=True, theme=None)
