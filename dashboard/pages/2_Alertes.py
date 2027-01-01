import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from utils.data_provider import get_alerts, modifier_alerte, champs_modifies, RISK_COLOR, texte
from utils.style import GLOBAL_CSS, cl, sidebar_nav, html
from utils.auth import require_auth
from utils.contestation import est_contestee, est_reconnue

st.set_page_config(page_title="Alertes — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="2_Alertes")

with st.sidebar:
    sidebar_nav()

# Relu a chaque affichage (cache de 60 s, vide a chaque ecriture) : une copie
# figee en session masquait les contestations arrivees apres la connexion.
al = get_alerts()

msg = st.session_state.pop("alerte_msg", None)
if msg:
    st.success(msg, icon=":material/task_alt:")

st.markdown('<div class="page-title">Alertes · Que faut-il traiter ?</div>', unsafe_allow_html=True)
st.markdown('<div class="page-sub">Traitement et investigation des alertes de fraude par niveau et statut</div>',
            unsafe_allow_html=True)

RISK_FR = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}
RISK_C = {"Élevé": "#c53030", "Modéré": "#c9a84c", "Faible": "#48bb78"}
STATUS_FR = {"EN_ATTENTE": "En attente", "EN_COURS": "En cours",
             "CONFIRME": "Confirmée", "FAUX_POSITIF": "Faux positif"}
STATUS_C = {"En attente": "#9a938b", "En cours": "#c9a84c", "Confirmée": "#c53030", "Faux positif": "#48bb78"}
LEGEND = dict(orientation="h", x=0.5, xanchor="center", y=-0.2, yanchor="top", title="", traceorder="normal")


def _reponse_client(valeur) -> str:
    """Reponse du client, mise en evidence lorsqu'il conteste l'operation."""
    valeur = (valeur or "") if isinstance(valeur, str) else ""
    if valeur == "contestee":
        return '<span style="color:#c53030;font-weight:700">Contestée par le client</span>'
    if valeur == "reconnue":
        return '<span style="color:#48bb78;font-weight:700">Reconnue par le client</span>'
    return '<span style="color:#9a938b">Aucune réponse</span>'


def _afficher_detail_alerte(row, key_prefix: str = "row", closable: bool = False) -> None:
    """Panneau de traitement et de detail d'une alerte selectionnee."""
    aid = row["alert_id"]
    c = RISK_COLOR[row["risk_level"]]
    h1, h2 = st.columns([6, 1])
    with h1:
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:12px;margin-bottom:14px">'
            f'<div style="font-size:17px;font-weight:700;color:#1a1a1a">{aid} · {row["tx_id"]}</div>'
            f'<span class="badge badge-{row["risk_level"].lower()}">{RISK_FR[row["risk_level"]]}</span>'
            f'</div>', unsafe_allow_html=True)
    if closable:
        with h2:
            if st.button("Fermer", key=f"{key_prefix}_close_{aid}", use_container_width=True):
                st.session_state.pop("notif_alert_id", None)
                st.rerun()

    left, right = st.columns([3, 2])
    with left:
        sc, sa = st.columns(2)
        statuts = ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"]
        new_status = sc.selectbox(
            "Statut", statuts,
            # Un statut inattendu en base ne doit pas faire tomber le formulaire.
            index=statuts.index(row["status"]) if row["status"] in statuts else 0,
            key=f"{key_prefix}_st_{aid}", format_func=STATUS_FR.get,
        )
        new_analyst = sa.text_input("Analyste", value=texte(row["analyst"]), key=f"{key_prefix}_an_{aid}")
        new_comment = st.text_area("Commentaire", value=texte(row["comment"]), height=90, key=f"{key_prefix}_co_{aid}")
        if st.button("Enregistrer", type="primary", key=f"{key_prefix}_sv_{aid}"):
            # Seuls les champs modifies partent : renvoyer l'analyste affiche
            # faisait passer un simple commentaire pour une reaffectation.
            updates = champs_modifies(row, {"status": new_status, "analyst": new_analyst,
                                            "comment": new_comment})
            if not updates:
                st.info("Aucune modification à enregistrer.", icon=":material/info:")
            else:
                ok, motif = modifier_alerte(aid, updates)
                if ok:
                    st.session_state.pop("notif_alert_id", None)
                    st.session_state["alerte_msg"] = f"Alerte {aid} mise à jour."
                    st.rerun()
                else:
                    st.error(f"Mise à jour refusée : {motif} Rien n'a été enregistré.",
                             icon=":material/error:")

    with right:
        st.markdown(
            f'<div class="w-card">'
            f'<div class="kpi-label" style="color:#9a938b">Détail de l\'alerte</div>'
            f'<div style="font-size:13px;line-height:2;color:#6b6560;margin-top:6px">'
            f'<b style="color:#2d2a26">Transaction</b> : {row["tx_id"]}<br>'
            f'<b style="color:#2d2a26">Type</b> : {row["type"]}<br>'
            f'<b style="color:#2d2a26">Montant</b> : {row["amount"]:,.0f} €<br>'
            f'<b style="color:#2d2a26">Score ML</b> : <span style="color:{c};font-weight:700">{row["ml_score"]:.3f}</span><br>'
            f'<b style="color:#2d2a26">Émetteur</b> : <code style="font-size:11px">{row["nameOrig"]}</code><br>'
            f'<b style="color:#2d2a26">Dest.</b> : <code style="font-size:11px">{row["nameDest"]}</code><br>'
            f'<b style="color:#2d2a26">Réponse du client</b> : '
            f'{_reponse_client(row.get("client_response", ""))}'
            f'</div></div>', unsafe_allow_html=True)

notif_aid = st.session_state.get("notif_alert_id")
if notif_aid and not al.empty:
    cible = al[al["alert_id"] == notif_aid]
    if not cible.empty:
        _afficher_detail_alerte(cible.iloc[0], key_prefix="notif", closable=True)
        st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

kc = st.columns(5)
for col, (cls, label, value) in zip(kc, [
    ("kpi-blue",  "Total alertes",  f"{len(al)}"),
    ("kpi-pink",  "Élevées",        f"{(al['risk_level']=='ELEVE').sum()}"),
    ("kpi-amber", "Modérées",       f"{(al['risk_level']=='MODERE').sum()}"),
    ("kpi-gray",  "En attente",     f"{(al['status']=='EN_ATTENTE').sum()}"),
    ("kpi-green", "Faux positifs",  f"{(al['status']=='FAUX_POSITIF').sum()}"),
]):
    with col:
        st.markdown(
            f'<div class="kpi-card {cls}">'
            f'<div class="kpi-label">{label}</div>'
            f'<div class="kpi-value" style="font-size:22px">{value}</div>'
            f'</div>', unsafe_allow_html=True)

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

AXIS = dict(linecolor="#e5dfd4", gridcolor="#f2ede5", tickfont=dict(size=10.5, color="#9a938b"),
            title_font=dict(size=11.5, color="#6b6560"))

plot = al.assign(Risque=al["risk_level"].map(RISK_FR), Statut=al["status"].map(STATUS_FR))
levels = [r for r in ["Élevé", "Modéré", "Faible"] if r in set(plot["Risque"])]


def chart_title(title, subtitle):
    html(f'<div class="section-q" style="font-size:14px">{title}</div>'
         f'<div class="section-q-sub" style="margin-bottom:8px">{subtitle}</div>')


ca, cb, cc = st.columns(3)

with ca:
    with st.container(border=True):
        chart_title("Alertes par niveau et statut", "Avancement du traitement pour chaque niveau de risque")
        grp = plot.groupby(["Risque", "Statut"]).size()
        fig = go.Figure()
        for status, color in STATUS_C.items():
            n = [int(grp.get((r, status), 0)) for r in levels]
            fig.add_bar(
                y=levels, x=n, name=status, orientation="h", marker=dict(color=color, line_width=0),
                text=[str(v) if v else "" for v in n], textposition="inside", insidetextanchor="middle",
                textfont=dict(color="white", size=12),
                hovertemplate=f"<b>%{{y}}</b> · {status} : %{{x}} alerte(s)<extra></extra>",
            )
        fig.update_layout(**cl(
            height=320, barmode="stack", bargap=0.38, legend=dict(LEGEND, y=-0.12),
            margin=dict(l=72, r=12, t=8, b=8),
            xaxis=dict(AXIS, showgrid=True),
            yaxis=dict(AXIS, autorange="reversed", showgrid=False, tickfont=dict(size=12, color="#2d2a26")),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

with cb:
    with st.container(border=True):
        chart_title("Score ML et montant", "Chaque point est une alerte · seuil élevé à 0,80")
        fig2 = go.Figure()
        for r in levels:
            d = plot[plot["Risque"] == r]
            fig2.add_scatter(
                x=d["ml_score"], y=d["amount"], mode="markers", name=r,
                marker=dict(color=RISK_C[r], size=9, opacity=0.8, line=dict(color="white", width=1)),
                customdata=d[["alert_id", "type", "Statut"]].values,
                hovertemplate="<b>%{customdata[0]}</b> · %{customdata[1]}<br>"
                              "Score %{x:.2f} · %{y:,.0f} €<br>%{customdata[2]}<extra></extra>",
            )
        fig2.add_vline(x=0.8, line=dict(color="#c53030", dash="dash", width=1.2))
        fig2.add_annotation(x=0.8, xref="x", y=1, yref="paper", text="seuil élevé", showarrow=False,
                            xanchor="right", yanchor="top", xshift=-4, font=dict(size=10, color="#c53030"))
        fig2.update_layout(**cl(
            height=320, legend=LEGEND, margin=dict(l=78, r=12, t=8, b=8),
            xaxis=dict(AXIS, title="Score ML", range=[0.47, 1.0], showgrid=True, dtick=0.1),
            yaxis=dict(AXIS, title="Montant (€, échelle log)", type="log", showgrid=True,
                       tickvals=[1e2, 1e3, 1e4, 1e5, 1e6], ticktext=["100", "1 k", "10 k", "100 k", "1 M"]),
        ))
        st.plotly_chart(fig2, use_container_width=True, theme=None)

with cc:
    with st.container(border=True):
        chart_title("Montants des alertes", "Nombre d'alertes par tranche de montant (€)")
        bands = ["<1k", "1–10k", "10–50k", "50–100k", "100–200k", ">200k"]
        plot["Tranche"] = pd.cut(plot["amount"], [0, 1e3, 1e4, 5e4, 1e5, 2e5, float("inf")], labels=bands)
        counts = plot.groupby(["Tranche", "Risque"], observed=False).size()
        fig3 = go.Figure()
        for r in levels:
            n = [int(counts.get((b, r), 0)) for b in bands]
            fig3.add_bar(x=bands, y=n, name=r, marker=dict(color=RISK_C[r], line_width=0),
                         hovertemplate=f"<b>%{{x}} €</b> · {r} : %{{y}} alerte(s)<extra></extra>")
        fig3.update_layout(**cl(
            height=320, barmode="stack", bargap=0.3, legend=LEGEND,
            margin=dict(l=58, r=12, t=8, b=8),
            xaxis=dict(AXIS, showgrid=False, tickangle=0, tickfont=dict(size=10, color="#6b6560"),
                       tickvals=bands, ticktext=["<1k", "1–<br>10k", "10–<br>50k", "50–<br>100k", "100–<br>200k", ">200k"]),
            yaxis=dict(AXIS, title="Alertes", showgrid=True),
        ))
        st.plotly_chart(fig3, use_container_width=True, theme=None)

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

conteste = est_contestee(al)
reconnu = est_reconnue(al)
nb_contestees, nb_reconnues = int(conteste.sum()), int(reconnu.sum())

# Le filtre « reponse du client » prime sur les autres : il doit permettre a
# n'importe quel analyste de retrouver ces dossiers, assignes ou non, quels que
# soient leur risque, leur statut ou leur type. Les autres filtres sont donc
# grises tant qu'il est actif, pour que la regle reste visible.
#
# C'etait une simple bascule « Contestees ». Rien ne permettait de retrouver les
# operations que le client a **reconnues** -- le plus souvent des faux positifs
# prets a etre clos : il fallait les reperer a l'oeil dans la colonne « Client ».
_REPONSES_FILTRE = {
    "toutes": "Toutes",
    "contestee": f"Contestées ({nb_contestees})",
    "reconnue": f"Reconnues ({nb_reconnues})",
}
fl1, fl2, fl3, fl4 = st.columns([1, 1, 1, 1.1])
with fl4:
    st.markdown('<div class="filtre-reponse-label">Réponse du client</div>',
                unsafe_allow_html=True)
    reponse_f = st.segmented_control(
        "Réponse du client", list(_REPONSES_FILTRE), default="toutes",
        format_func=_REPONSES_FILTRE.get, key="filtre_reponse_client",
        label_visibility="collapsed",
        help="Isole les dossiers sur lesquels le titulaire du compte s'est "
             "prononcé, quelle que soit leur assignation.") or "toutes"

filtre_reponse = reponse_f != "toutes"
risk_f   = fl1.multiselect("Risque",  ["ELEVE","MODERE","FAIBLE"], default=["ELEVE","MODERE"],
                           format_func=RISK_FR.get, disabled=filtre_reponse)
status_f = fl2.multiselect("Statut",  list(STATUS_FR), default=list(STATUS_FR), format_func=STATUS_FR.get,
                           disabled=filtre_reponse)
type_f   = fl3.multiselect("Type tx", list(al["type"].unique()),    default=list(al["type"].unique()),
                           disabled=filtre_reponse)

if filtre_reponse:
    mask = conteste if reponse_f == "contestee" else reconnu
else:
    mask = al["risk_level"].isin(risk_f) & al["status"].isin(status_f) & al["type"].isin(type_f)
view = al[mask].sort_values("ml_score", ascending=False).reset_index(drop=True)

st.markdown(f'<div class="sec-header">{len(view)} alertes filtrées — cliquer pour traiter</div>',
            unsafe_allow_html=True)
if view.empty:
    if filtre_reponse:
        st.info("Aucune alerte n'a été contestée par un client."
                if reponse_f == "contestee"
                else "Aucune alerte n'a été reconnue par un client.")
    else:
        st.info("Aucune alerte ne correspond à ces filtres. Élargissez le risque, le statut ou le type d'opération.")

REPONSE_FR = {"contestee": "Contestée", "reconnue": "Reconnue"}
reponses = (view["client_response"] if "client_response" in view.columns
            else pd.Series("", index=view.index))

event = st.dataframe(
    view.assign(risk_level=view["risk_level"].map(RISK_FR), status=view["status"].map(STATUS_FR),
                analyst=view["analyst"].fillna("—"),
                client_response=reponses.fillna("").map(REPONSE_FR).fillna("—"))[
        ["alert_id","tx_id","type","amount","ml_score","risk_level","status","client_response",
         "timestamp","analyst"
         ]].rename(columns={
        "alert_id":"Alerte","tx_id":"Transaction","type":"Type","amount":"Montant (€)",
        "ml_score":"Score ML","risk_level":"Risque","status":"Statut",
        "client_response":"Client","timestamp":"Date/Heure","analyst":"Analyste"}),
    use_container_width=True, hide_index=True,
    on_select="rerun", selection_mode="single-row",
    column_config={
        "Score ML":    st.column_config.ProgressColumn("Score ML", min_value=0, max_value=1, format="%.3f"),
        "Montant (€)": st.column_config.NumberColumn("Montant (€)", format="%.0f €"),
    }
)

sel = event.selection.rows if event.selection else []
if sel and sel[0] < len(view):
    st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)
    _afficher_detail_alerte(view.iloc[sel[0]], key_prefix="row")
