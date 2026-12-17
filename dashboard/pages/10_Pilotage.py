"""Pilotage — ecran du responsable de la cellule fraude.

Repond a trois questions, et a elles seules : la charge est-elle tenable,
est-elle bien repartie, les dossiers sortent-ils assez vite ? La securite
technique (sessions, journal d'audit) reste a la Supervision, qui releve de
l'administrateur ; les metriques du modele sont sur l'ecran IA Metrics.

Les calculs viennent de `utils/pilotage.py`, qui en est la source unique.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import pilotage as P
from utils.auth import require_auth
from utils.data_provider import get_alerts, texte
from utils.style import GLOBAL_CSS, cl, html, sidebar_nav

st.set_page_config(page_title="Pilotage — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth(page="10_Pilotage")
with st.sidebar:
    sidebar_nav()

html("""
<div class="page-title">Pilotage · La cellule tient-elle la charge ?</div>
<div class="page-sub">Repartition du travail, delais de traitement et dossiers en souffrance</div>
""")

al = get_alerts()
if al.empty:
    st.info("Aucune alerte en base : rien a piloter pour le moment.",
            icon=":material/inbox:")
    st.stop()

ind = P.indicateurs(al)

# ── Chiffres de tete ────────────────────────────────────────

delai = ("—" if ind["delai_median_h"] is None
         else f"{ind['delai_median_h']:.1f} h")
cartes = [
    ("kpi-blue",  "Dossiers a traiter", f"{ind['a_traiter']}"),
    ("kpi-pink",  "Non assignes",       f"{ind['non_assignes']}"),
    ("kpi-amber", "Contestations",      f"{ind['contestations']}"),
    ("kpi-gray",  "Delai median",       delai),
    ("kpi-green", "Taux de traitement", f"{ind['taux_traitement']:.0f} %"),
]
for col, (cls, libelle, valeur) in zip(st.columns(5), cartes):
    with col:
        html(f'<div class="kpi-card {cls}">'
             f'<div class="kpi-label">{libelle}</div>'
             f'<div class="kpi-value" style="font-size:22px">{valeur}</div></div>')

if ind["non_assignes"]:
    # Le premier levier du responsable : ces dossiers n'attendent personne.
    st.markdown(
        f'<div class="pil-alerte">{ind["non_assignes"]} dossier(s) ouvert(s) '
        f'ne sont assignes a aucun analyste.</div>',
        unsafe_allow_html=True,
    )

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

onglet_charge, onglet_delais, onglet_anciens = st.tabs(
    ["Repartition de la charge", "Delais de traitement", "Dossiers en souffrance"]
)

# ── Repartition de la charge ────────────────────────────────

with onglet_charge:
    charge = P.charge_par_analyste(al)
    if charge.empty:
        st.info("Aucun dossier a repartir.")
    else:
        couleurs = {"EN_ATTENTE": "#c9a84c", "EN_COURS": "#9a938b",
                    "CONFIRME": "#c53030", "FAUX_POSITIF": "#48bb78"}
        libelles = {"EN_ATTENTE": "En attente", "EN_COURS": "En cours",
                    "CONFIRME": "Confirmee", "FAUX_POSITIF": "Faux positif"}
        fig = go.Figure()
        for statut, couleur in couleurs.items():
            if statut in charge.columns:
                fig.add_bar(x=charge.index, y=charge[statut],
                            name=libelles[statut], marker_color=couleur,
                            hovertemplate="<b>%{x}</b><br>%{y} dossier(s)<extra></extra>")
        fig.update_layout(**cl(
            height=340, barmode="stack", yaxis_title="Dossiers",
            margin=dict(l=50, r=20, t=20, b=40),
            legend=dict(orientation="h", y=-0.2),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

        st.dataframe(
            charge.reset_index()[[
                "Analyste", "Total", "A traiter", "Traites",
                "Taux de traitement", "Taux de faux positifs",
            ]],
            use_container_width=True, hide_index=True,
            column_config={
                "Taux de traitement": st.column_config.NumberColumn(format="%.0f %%"),
                "Taux de faux positifs": st.column_config.NumberColumn(format="%.0f %%"),
            },
        )
        html('<div class="pil-note">Le taux de faux positifs se lit sur les seuls '
             'dossiers clos. Un taux eleve n\'est pas un reproche a l\'analyste : '
             'il mesure d\'abord la precision du modele sur les dossiers qu\'il recoit.</div>')

# ── Delais de traitement ────────────────────────────────────

with onglet_delais:
    delais = P.delais_de_traitement(al)
    if delais.empty:
        st.info("Aucun dossier clos : le delai de traitement n'est pas encore mesurable.")
    else:
        g1, g2, g3 = st.columns(3)
        for col, libelle, valeur in (
            (g1, "Mediane", f"{delais.median():.1f} h"),
            (g2, "Moyenne", f"{delais.mean():.1f} h"),
            (g3, "9e decile", f"{delais.quantile(0.9):.1f} h"),
        ):
            with col:
                html(f'<div class="kpi-card kpi-gray">'
                     f'<div class="kpi-label">{libelle}</div>'
                     f'<div class="kpi-value" style="font-size:22px">{valeur}</div></div>')

        fig = go.Figure(go.Histogram(
            x=delais, nbinsx=30, marker_color="#c9a84c",
            hovertemplate="%{y} dossier(s) entre %{x} h<extra></extra>",
        ))
        fig.update_layout(**cl(
            height=330, xaxis_title="Heures entre ouverture et cloture",
            yaxis_title="Dossiers", margin=dict(l=55, r=20, t=24, b=45),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)
        html(f'<div class="pil-note">Mesure sur {len(delais)} dossier(s) clos. '
             'Les dossiers encore ouverts sont exclus : les compter avec la date '
             'du jour ferait baisser la mediane a chaque consultation.</div>')

# ── Dossiers en souffrance ──────────────────────────────────

with onglet_anciens:
    anciens = P.dossiers_les_plus_anciens(al, top=10)
    if anciens.empty:
        st.info("Aucun dossier ouvert.")
    else:
        maintenant = pd.Timestamp.now()
        vue = pd.DataFrame({
            "Alerte": anciens["alert_id"],
            "Ouvert depuis": ((maintenant - anciens["_ouvert_depuis"])
                              .dt.total_seconds() / 86400).round(1),
            "Statut": anciens["status"],
            "Analyste": anciens["analyst"].map(P._analyste),
            "Risque": anciens["risk_level"],
            "Montant": anciens["amount"],
            # .get() sur un DataFrame rend la valeur par defaut telle quelle :
            # on repasse par une Series pour que .map reste valide colonne absente.
            "Conteste": (anciens["client_response"] if "client_response" in anciens
                         else pd.Series("", index=anciens.index)).map(
                lambda v: "oui" if texte(v) == "contestee" else ""),
        })
        st.dataframe(
            vue, use_container_width=True, hide_index=True,
            column_config={
                "Ouvert depuis": st.column_config.NumberColumn(format="%.1f j"),
                "Montant": st.column_config.NumberColumn(format="%.0f €"),
            },
        )
        html('<div class="pil-note">Les plus anciens d\'abord. Un dossier conteste '
             'par son titulaire et toujours ouvert est le cas le plus couteux : '
             'le client attend une reponse.</div>')
