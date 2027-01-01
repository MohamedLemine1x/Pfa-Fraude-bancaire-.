import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import streamlit as st
import plotly.express as px
from utils.data_provider import get_transactions, RISK_COLOR
from utils.style import GLOBAL_CSS, cl, sidebar_nav
from utils.auth import require_auth

st.set_page_config(page_title="Transactions — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="1_Transactions")

with st.sidebar:
    sidebar_nav()

df = get_transactions()
RISK_FR = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}

st.markdown('<div class="page-title">Transactions · Que se passe-t-il ?</div>', unsafe_allow_html=True)
st.markdown('<div class="page-sub">Analyse et filtrage des transactions par type, risque et montant</div>', unsafe_allow_html=True)

TOUS_TYPES = sorted(df["type"].unique())
TOUS_RISQUES = ["ELEVE", "MODERE", "FAIBLE"]

with st.expander("Filtres avancés", expanded=True):
    fc1, fc2, fc3, fc4 = st.columns(4)
    types_sel  = fc1.multiselect("Type", TOUS_TYPES, default=TOUS_TYPES)
    risks_sel  = fc2.multiselect("Risque", TOUS_RISQUES, default=TOUS_RISQUES,
                                 format_func=RISK_FR.get)
    amount_max = float(df["amount"].max())
    amt_range  = fc3.slider("Montant (€)", 0.0, amount_max, (0.0, amount_max), format="%.0f")
    search     = fc4.text_input("Recherche compte", placeholder="ex. C4460…").strip()

# Un filtre vide signifie « aucune restriction », et non « rien afficher ».
# Streamlit conserve l'etat des widgets d'une session a l'autre : une selection
# vidée une fois restait vide aux visites suivantes, et la page semblait cassee
# alors que seules les options avaient ete deselectionnees.
if not types_sel:
    types_sel = TOUS_TYPES
if not risks_sel:
    risks_sel = TOUS_RISQUES

mask = (
    df["type"].isin(types_sel) &
    df["risk_level"].isin(risks_sel) &
    df["amount"].between(*amt_range)
)
if search:
    mask &= (df["nameOrig"].str.contains(search, case=False, regex=False) |
             df["nameDest"].str.contains(search, case=False, regex=False))
filtered = df[mask].copy()
empty = filtered.empty

kc = st.columns(4)
for col, (cls, label, value) in zip(kc, [
    ("kpi-blue",  "Transactions",  f"{len(filtered):,}"),
    ("kpi-pink",  "Fraudes",       f"{int(filtered['isFraud'].sum())}"),
    ("kpi-amber", "Score moyen",   "—" if empty else f"{filtered['ml_score'].mean():.3f}"),
    ("kpi-green", "Montant total", f"{filtered['amount'].sum()/1e6:.2f} M€"),
]):
    with col:
        st.markdown(
            f'<div class="kpi-card {cls}">'
            f'<div class="kpi-label">{label}</div>'
            f'<div class="kpi-value" style="font-size:22px">{value}</div>'
            f'</div>', unsafe_allow_html=True)

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

if empty:
    st.info("Aucune transaction ne correspond. Élargissez la plage de montant "
            "ou modifiez la recherche de compte.", icon=":material/filter_alt_off:")
    st.stop()

ca, cb = st.columns([3, 2])
with ca:
    st.markdown('<div class="sec-header">Distribution des scores ML</div>', unsafe_allow_html=True)
    fig = px.histogram(filtered, x="ml_score", nbins=50, color="risk_level",
                       color_discrete_map=RISK_COLOR,
                       labels={"ml_score":"Score ML","count":"Transactions"},
                       category_orders={"risk_level":["ELEVE","MODERE","FAIBLE"]})
    fig.update_layout(**cl(height=230, bargap=0.04,
                           legend=dict(title="", orientation="h", y=1.12, x=0)))
    fig.update_traces(marker_line_width=0)
    # Legende en libelles affiches (la couleur reste indexee sur ELEVE, MODERE...)
    # et axe vertical nomme : px.histogram ne traduit pas « count ».
    fig.for_each_trace(lambda t: t.update(name=RISK_FR.get(t.name, t.name)))
    fig.update_yaxes(title_text="Transactions")
    st.plotly_chart(fig, use_container_width=True)

with cb:
    st.markdown('<div class="sec-header">Score ML par type</div>', unsafe_allow_html=True)
    fig2 = px.box(filtered, x="type", y="ml_score", color="type",
                  color_discrete_sequence=["#9a7a1c","#c9a84c","#d4b050","#e8d9b0","#f5edda"],
                  labels={"ml_score":"Score ML","type":""})
    fig2.update_layout(**cl(height=230, showlegend=False))
    st.plotly_chart(fig2, use_container_width=True)

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)
st.markdown(f'<div class="sec-header">{len(filtered):,} transactions — cliquer pour le détail</div>',
            unsafe_allow_html=True)

display = filtered.assign(risk_level=filtered["risk_level"].map(RISK_FR))[[
    "id","timestamp","type","amount","nameOrig","nameDest","ml_score","risk_level","isFraud"
]].rename(columns={
    "id":"ID","timestamp":"Date/Heure","type":"Type","amount":"Montant (€)",
    "nameOrig":"Compte Orig","nameDest":"Compte Dest",
    "ml_score":"Score ML","risk_level":"Risque","isFraud":"Fraude"
})

event = st.dataframe(
    display, use_container_width=True, hide_index=True,
    on_select="rerun", selection_mode="single-row",
    column_config={
        "Score ML":    st.column_config.ProgressColumn("Score ML", min_value=0, max_value=1, format="%.3f"),
        "Montant (€)": st.column_config.NumberColumn("Montant (€)", format="%.0f €"),
        "Fraude":      st.column_config.CheckboxColumn("Fraude"),
    }
)

sel = event.selection.rows if event.selection else []
if sel and sel[0] < len(filtered):
    row = filtered.iloc[sel[0]]
    st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)
    color = RISK_COLOR[row["risk_level"]]
    st.markdown(
        f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px">'
        f'<div style="font-size:17px;font-weight:700;color:#1a1a1a">{row["id"]}</div>'
        f'<span class="badge badge-{row["risk_level"].lower()}">{RISK_FR[row["risk_level"]]}</span>'
        f'</div>', unsafe_allow_html=True)

    d1, d2, d3 = st.columns(3)
    with d1:
        st.markdown(
            f'<div class="w-card">'
            f'<div class="kpi-label" style="color:#a0aec0">Transaction</div>'
            f'<div style="font-size:13px;line-height:1.9;color:#6b6560;margin-top:4px">'
            f'<b style="color:#2d2a26">Type</b> : {row["type"]}<br>'
            f'<b style="color:#2d2a26">Montant</b> : {row["amount"]:,.2f} €<br>'
            f'<b style="color:#2d2a26">Step</b> : {row["step"]}<br>'
            f'<b style="color:#2d2a26">Date</b> : {row["timestamp"].strftime("%d/%m/%Y %H:%M")}'
            f'</div></div>', unsafe_allow_html=True)
    with d2:
        delta_o = row["newbalanceOrig"] - row["oldbalanceOrg"]
        st.markdown(
            f'<div class="w-card">'
            f'<div class="kpi-label" style="color:#a0aec0">Compte émetteur</div>'
            f'<div style="font-size:13px;line-height:1.9;color:#6b6560;margin-top:4px">'
            f'<code style="font-size:11px">{row["nameOrig"]}</code><br>'
            f'<b style="color:#2d2a26">Avant</b> : {row["oldbalanceOrg"]:,.0f} €<br>'
            f'<b style="color:#2d2a26">Après</b> : {row["newbalanceOrig"]:,.0f} €<br>'
            f'<b style="color:#2d2a26">Variation</b> : <span style="color:{"#c53030" if delta_o<0 else "#38a169"}">'
            f'{delta_o:+,.0f} €</span>'
            f'</div></div>', unsafe_allow_html=True)
    with d3:
        st.markdown(
            f'<div class="w-card">'
            f'<div class="kpi-label" style="color:#a0aec0">Score de risque</div>'
            f'<div style="margin-top:8px">'
            f'<div style="font-size:28px;font-weight:700;color:{color}">{row["ml_score"]:.3f}</div>'
            f'<div style="font-size:13px;color:#9a938b;margin-top:4px">'
            f'Fraude confirmée : <b style="color:#2d2a26">{"Oui" if row["isFraud"] else "Non"}</b>'
            f'</div></div></div>', unsafe_allow_html=True)
