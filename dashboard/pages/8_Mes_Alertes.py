import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import streamlit as st

from utils.style import GLOBAL_CSS, sidebar_nav
from utils.auth import require_auth
from utils import client_space as cs

st.set_page_config(
    page_title="Mes alertes — FraudScore", layout="wide", initial_sidebar_state="expanded"
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth(page="8_Mes_Alertes")

with st.sidebar:
    sidebar_nav()

mine, alerts = cs.own_data(user["account"])
cs.header(
    "Mes alertes",
    f"Operations signalees sur le compte {user['account']}",
)
cs.status_banner(alerts)
cs.alerts_summary(alerts)
cs.alerts_cards(alerts, account=user["account"], operations=mine)
