import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pandas as pd
import streamlit as st

from utils.style import GLOBAL_CSS, sidebar_nav
from utils.auth import require_auth
from utils import client_space as cs

st.set_page_config(
    page_title="Mes operations — FraudScore", layout="wide", initial_sidebar_state="expanded"
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth(page="7_Mes_Operations")

with st.sidebar:
    sidebar_nav()

compte = user["account"]
mine, alerts = cs.own_data(compte)
cs.header("Mes operations", f"Releve du compte {compte}")

if mine.empty:
    st.info("Aucune operation enregistree sur votre compte.", icon=":material/info:")
    st.stop()

# ── Filtres ──────────────────────────────────────────────────
types = sorted(mine["type"].unique())
gauche, droite = st.columns([2, 1])
choisis = gauche.multiselect("Type d'operation", types, default=types)
seulement_signalees = droite.toggle("Operations signalees uniquement")

signalees = frozenset(alerts["tx_id"])
vue = mine[mine["type"].isin(choisis)]
if seulement_signalees:
    vue = vue[vue["id"].isin(signalees)]

# ── Synthese de la selection ─────────────────────────────────
cs.summary(vue, alerts[alerts["tx_id"].isin(vue["id"])], compte)

if vue.empty:
    st.warning("Aucune operation ne correspond a ces filtres.", icon=":material/filter_alt_off:")
    st.stop()

st.subheader(f"Releve · {len(vue)} operation(s)")
cs.operations_list(vue, compte, tx_signalees=signalees)
