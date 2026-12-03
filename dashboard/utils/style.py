import inspect
import os
import re

import streamlit as st

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
    font-family: 'Inter', system-ui, sans-serif;
}

/* ══ MAIN ══ */
[data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #f5f7fa; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMainBlockContainer"], .block-container {
    padding: 2rem 2.25rem 3rem;
    max-width: 1360px;
}

/* ══ SIDEBAR ══ */
section[data-testid="stSidebar"] {
    background: #1a1f2e;
    border-right: 1px solid rgba(255,255,255,0.06);
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { background: #1a1f2e; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.5rem; }
[data-testid="stSidebarNav"] { display: none; }
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
[data-testid="stSidebarHeader"] svg { color: #8892a4; fill: #8892a4; }

section[data-testid="stSidebar"] { min-width: 272px !important; max-width: 272px !important; }
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
    height: 2.25rem; min-height: 0; padding: 0.5rem 1rem 0; margin-bottom: 0;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.25rem !important; }
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.1rem; }
section[data-testid="stSidebar"] [data-testid="stPageLink"] { margin: 0; }
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
    position: relative;
    display: flex; align-items: center; gap: 12px; width: 100%;
    border-radius: 9px;
    padding: 9px 12px;
    margin: 2px 0;
    transition: background 0.15s, transform 0.15s;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
    background: rgba(255,255,255,0.06);
    transform: translateX(2px);
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p,
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] span {
    color: #a0aec0 !important;
    font-size: 13.5px;
    font-weight: 500;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] {
    color: #718096 !important; font-size: 20px !important;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover p,
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover [data-testid="stIconMaterial"] {
    color: #e2e8f0 !important;
}

/* sidebar custom blocks */
.sb-brand { display:flex; align-items:center; gap:12px; padding:2px 2px 18px;
            border-bottom:1px solid rgba(255,255,255,0.06); margin-bottom:16px; }
.sb-logo { width:40px; height:40px; border-radius:12px; flex-shrink:0;
           background:linear-gradient(135deg,#63b3ed 0%,#3182ce 55%,#2c5282 100%);
           display:flex; align-items:center; justify-content:center;
           box-shadow:0 6px 18px rgba(49,130,206,0.45), inset 0 1px 0 rgba(255,255,255,0.25); }
.sb-brand-name { display:block; font-size:19px; font-weight:800; color:#f7fafc; letter-spacing:-0.4px; line-height:1.05; }
.sb-brand-name em { font-style:normal; color:#63b3ed; }
.sb-brand-sub  { display:block; font-size:9.5px; font-weight:600; color:#718096; text-transform:uppercase; letter-spacing:1px; margin-top:4px; }

.sb-profile { display:flex; align-items:center; gap:11px; background:rgba(255,255,255,0.04);
              border:1px solid rgba(255,255,255,0.08); border-radius:12px; padding:10px 12px; }
.sb-avatar { position:relative; width:38px; height:38px; border-radius:50%; flex-shrink:0;
             background:linear-gradient(135deg,#4299e1,#2b6cb0);
             display:flex; align-items:center; justify-content:center;
             font-size:13px; font-weight:800; color:#fff; letter-spacing:0.5px;
             box-shadow:0 0 0 2px #1a1f2e, 0 0 0 4px rgba(66,153,225,0.35); }
.sb-avatar i { position:absolute; right:-1px; bottom:-1px; width:11px; height:11px; border-radius:50%;
               background:#48bb78; border:2px solid #1a1f2e; }
.sb-user { flex:1; min-width:0; }
.sb-user-name { display:block; font-size:13.5px; font-weight:700; color:#f7fafc;
                white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.sb-role { display:flex; align-items:center; gap:6px; font-size:11px; color:#718096; margin-top:3px; white-space:nowrap; }
.sb-badge { font-size:9px; font-weight:700; color:#63b3ed; background:rgba(66,153,225,0.15);
            border:1px solid rgba(66,153,225,0.3); padding:2px 7px; border-radius:5px; letter-spacing:0.6px; }

.sb-section { display:flex; align-items:center; gap:8px; font-size:10px; font-weight:700; color:#718096;
              text-transform:uppercase; letter-spacing:1.4px; padding:18px 4px 10px; }
.sb-section::after { content:""; flex:1; height:1px; background:rgba(255,255,255,0.06); }

.sb-overview { margin-top:18px; background:rgba(255,255,255,0.03); border:1px solid rgba(255,255,255,0.07);
               border-radius:12px; padding:12px 14px 6px; }
.sb-ov-title { display:flex; align-items:center; justify-content:space-between;
               font-size:10px; font-weight:700; color:#718096; text-transform:uppercase; letter-spacing:1.2px; margin-bottom:10px; }
.sb-ov-live { display:flex; align-items:center; gap:5px; color:#68d391; letter-spacing:0.5px; }
.sb-ov-live i { width:6px; height:6px; border-radius:50%; background:#48bb78; box-shadow:0 0 6px #48bb78; }
.sb-ov-row { margin-bottom:10px; }
.sb-ov-top { display:flex; justify-content:space-between; align-items:baseline; font-size:12px; color:#a0aec0; }
.sb-ov-top b { font-size:14px; font-weight:800; font-variant-numeric:tabular-nums; }
.sb-ov-bar { height:5px; border-radius:3px; background:rgba(255,255,255,0.07); margin-top:5px; overflow:hidden; }
.sb-ov-bar div { height:100%; border-radius:3px; }

.sb-footer { margin-top:18px; padding:12px 4px 0; border-top:1px solid rgba(255,255,255,0.06);
             display:flex; justify-content:space-between; font-size:10.5px; color:#718096; }
.sb-footer b { color:#a0aec0; font-weight:600; }

/* ══ PAGE HEADINGS ══ */
.page-title { font-size:24px; font-weight:800; color:#1a202c; letter-spacing:-0.3px; margin-bottom:2px; }
.page-sub   { font-size:13px; color:#718096; margin-bottom:22px; }
.sec-header { font-size:15px; font-weight:700; color:#2d3748; margin:4px 0 12px; }

/* ══ KPI CARDS ══ */
.kpi-card { border-radius:12px; padding:22px 24px 18px; transition:transform .15s, box-shadow .15s; }
.kpi-card:hover { transform:translateY(-2px); box-shadow:0 8px 24px rgba(0,0,0,0.08); }
.kpi-label { font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:0.7px; margin-bottom:10px; }
.kpi-value { font-size:30px; font-weight:800; line-height:1; font-variant-numeric:tabular-nums; letter-spacing:-0.5px; }
.kpi-delta { font-size:12px; margin-top:8px; }
.kpi-pink  { background:#fde8e8; } .kpi-pink  .kpi-label, .kpi-pink  .kpi-value { color:#c53030; } .kpi-pink  .kpi-delta { color:#e53e3e; }
.kpi-blue  { background:#e1f0fb; } .kpi-blue  .kpi-label, .kpi-blue  .kpi-value { color:#2b6cb0; } .kpi-blue  .kpi-delta { color:#3182ce; }
.kpi-amber { background:#fdf6e3; } .kpi-amber .kpi-label, .kpi-amber .kpi-value { color:#b7791f; } .kpi-amber .kpi-delta { color:#dd6b20; }
.kpi-green { background:#e3f5e8; } .kpi-green .kpi-label, .kpi-green .kpi-value { color:#276749; } .kpi-green .kpi-delta { color:#38a169; }
.kpi-purple{ background:#efe9fb; } .kpi-purple .kpi-label, .kpi-purple .kpi-value { color:#6b46c1; } .kpi-purple .kpi-delta { color:#805ad5; }
.kpi-gray  { background:#ffffff; border:1px solid #e2e8f0; } .kpi-gray .kpi-label { color:#718096; } .kpi-gray .kpi-value { color:#2d3748; } .kpi-gray .kpi-delta { color:#a0aec0; }

/* ══ CARDS / ROWS ══ */
.w-card { background:#fff; border:1px solid #e8ecf0; border-radius:12px; padding:20px 22px;
          box-shadow:0 1px 4px rgba(0,0,0,0.04); }
.stat-row { display:flex; background:#fff; border:1px solid #e8ecf0; border-radius:12px;
            overflow:hidden; margin:4px 0 24px; }
.stat-cell { flex:1; padding:16px 12px; border-right:1px solid #edf2f7; text-align:center; }
.stat-cell:last-child { border-right:none; }
.stat-val { font-size:22px; font-weight:800; font-variant-numeric:tabular-nums; }
.stat-lbl { font-size:12px; margin-top:3px; line-height:1.3; }
.thin-hr { border:none; border-top:1px solid #e2e8f0; margin:20px 0; }

/* ══ BADGES / CHIPS ══ */
.badge { display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:999px; font-size:11px; font-weight:700; }
.badge-eleve  { background:#fff5f5; color:#c53030; border:1px solid #fed7d7; }
.badge-modere { background:#fffaf0; color:#b7791f; border:1px solid #feebc8; }
.badge-faible { background:#f0fff4; color:#276749; border:1px solid #c6f6d5; }
.pulse { display:inline-block; width:7px; height:7px; border-radius:50%; background:#e53e3e; animation:pulse 1.8s infinite; }
@keyframes pulse { 0% { box-shadow:0 0 0 0 rgba(229,62,62,.5); } 70% { box-shadow:0 0 0 7px rgba(229,62,62,0); } 100% { box-shadow:0 0 0 0 rgba(229,62,62,0); } }

/* ══ TABLE ══ */
.fr-table { width:100%; border-collapse:collapse; background:#fff; }
.fr-table th { background:#f7fafc; padding:11px 12px; font-size:11px; font-weight:700; color:#4a5568;
               text-transform:uppercase; letter-spacing:0.5px; text-align:left; border-bottom:1px solid #e2e8f0; }
.fr-table td { padding:10px 12px; font-size:12.5px; color:#2d3748; border-bottom:1px solid #f0f4f8; }
.fr-wrap { background:#fff; border:1px solid #e8ecf0; border-radius:12px; overflow:hidden; box-shadow:0 1px 4px rgba(0,0,0,0.04); }

/* ══ CHAT ══ */
.chat-wrap { max-height:460px; overflow-y:auto; padding:4px 0; }
.msg-row { display:flex; gap:10px; margin:10px 0; align-items:flex-start; }
.msg-row.user { flex-direction:row-reverse; }
.msg-avatar { width:30px; height:30px; border-radius:8px; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; flex-shrink:0; }
.avatar-user { background:linear-gradient(135deg,#3182ce,#2b6cb0); color:#fff; }
.avatar-bot  { background:#ebf8ff; color:#3182ce; border:1px solid #bee3f8; }
.msg-bubble  { max-width:78%; padding:10px 14px; border-radius:10px; font-size:13.5px; line-height:1.6; }
.bubble-user { background:linear-gradient(135deg,#3182ce,#2b6cb0); color:#fff; border-radius:10px 2px 10px 10px; }
.bubble-bot  { background:#fff; color:#2d3748; border:1px solid #e8ecf0; border-radius:2px 10px 10px 10px; }
.msg-time    { font-size:10px; color:#a0aec0; margin-top:4px; }

code { font-family:'JetBrains Mono', monospace; font-size:11px; }
.graph-stat-row { display:flex; }
</style>
"""


def html(markup):
    """Render raw HTML without Markdown turning indented lines into code blocks."""
    flat = " ".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(flat, unsafe_allow_html=True)


def sidebar_nav(*_args, **_kwargs):
    from utils.data_provider import get_transactions, get_alerts

    df = get_transactions()
    al = st.session_state.get("alerts")
    if al is None:
        al = get_alerts()
    total_tx = len(df)
    nb_fraud = int(df["isFraud"].sum())
    pending = int((al["status"] == "EN_ATTENTE").sum())
    fraud_pct = nb_fraud / total_tx * 100 if total_tx else 0
    pending_pct = pending / len(al) * 100 if len(al) else 0

    # Streamlit doesn't mark the active page link in the DOM, so derive it from the calling script
    caller = os.path.basename(inspect.stack()[1].filename)
    active_href = "" if caller == "app.py" else re.sub(r"^\d+_", "", caller[:-3])
    link = 'section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]'
    active = f'{link}[href="{active_href}"]'

    html(f"""
    <style>
    {active} {{
        background: linear-gradient(90deg, rgba(66,153,225,0.30), rgba(66,153,225,0.05)) !important;
        padding-left: 16px;
    }}
    {active}::before {{
        content: ""; position: absolute; left: 0; top: 9px; bottom: 9px;
        width: 4px; border-radius: 0 4px 4px 0; background: #4299e1;
        box-shadow: 0 0 10px rgba(66,153,225,0.7);
    }}
    {active} p {{ color: #ffffff !important; font-weight: 700; }}
    {active} [data-testid="stIconMaterial"] {{ color: #63b3ed !important; }}
    {link}[href="Alertes"]::after {{
        content: "{pending}"; margin-left: auto;
        background: #e53e3e; color: #fff; font-size: 10.5px; font-weight: 700;
        min-width: 22px; text-align: center; padding: 2px 7px; border-radius: 999px;
        box-shadow: 0 0 10px rgba(229,62,62,0.45);
    }}
    </style>
    """)

    html("""
    <div class="sb-brand">
        <div class="sb-logo">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2"
                 stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 2.5l7.5 3.2v5.6c0 4.7-3.2 8.6-7.5 10.2-4.3-1.6-7.5-5.5-7.5-10.2V5.7z"/>
                <path d="M8.8 12.2l2.3 2.3 4.3-4.6"/>
            </svg>
        </div>
        <div>
            <span class="sb-brand-name">Fraud<em>Guard</em></span>
            <span class="sb-brand-sub">Détection de fraude · IA</span>
        </div>
    </div>
    <div class="sb-profile">
        <div class="sb-avatar">ML<i></i></div>
        <div class="sb-user">
            <span class="sb-user-name">Mohamed Lemine</span>
            <span class="sb-role"><span class="sb-badge">ADMIN</span> Analyste fraude</span>
        </div>
    </div>
    <div class="sb-section">Analyse</div>
    """)

    st.page_link("app.py",                  label="Tableau de bord", icon=":material/space_dashboard:")
    st.page_link("pages/1_Transactions.py", label="Transactions",    icon=":material/receipt_long:")
    st.page_link("pages/2_Alertes.py",      label="Alertes",         icon=":material/notifications_active:")

    html('<div class="sb-section">Investigation</div>')

    st.page_link("pages/3_Graphe.py",       label="Graphe transactionnel", icon=":material/hub:")
    st.page_link("pages/4_Assistant.py",    label="Assistant IA",          icon=":material/smart_toy:")

    html(f"""
    <div class="sb-overview">
        <div class="sb-ov-title"><span>Aperçu</span><span class="sb-ov-live"><i></i>Live</span></div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>Transactions</span><b style="color:#e2e8f0">{total_tx:,}</b></div>
            <div class="sb-ov-bar"><div style="width:100%;background:#4299e1"></div></div>
        </div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>Fraudes · {fraud_pct:.1f}%</span><b style="color:#fc8181">{nb_fraud}</b></div>
            <div class="sb-ov-bar"><div style="width:{max(fraud_pct, 2):.1f}%;background:#e53e3e"></div></div>
        </div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>Alertes en attente</span><b style="color:#f6ad55">{pending}/{len(al)}</b></div>
            <div class="sb-ov-bar"><div style="width:{pending_pct:.1f}%;background:#ed8936"></div></div>
        </div>
    </div>
    <div class="sb-footer"><span><b>v1.0.0</b> · PFA 5IIR</span><span>PaySim · 2026</span></div>
    """)


# ── Plotly layout (light theme) ──
CHART_LAYOUT = dict(
    plot_bgcolor="#ffffff",
    paper_bgcolor="#ffffff",
    font=dict(family="Inter, sans-serif", size=11, color="#4a5568"),
    margin=dict(l=8, r=8, t=40, b=8),
    xaxis=dict(showgrid=False, linecolor="#e2e8f0", tickfont=dict(size=10, color="#718096")),
    yaxis=dict(gridcolor="#edf2f7", linecolor="#e2e8f0", zerolinecolor="#e2e8f0",
               tickfont=dict(size=10, color="#718096")),
    colorway=["#4299e1", "#ed8936", "#e53e3e", "#48bb78", "#9f7aea", "#0bc5ea"],
    hoverlabel=dict(bgcolor="white", bordercolor="#e2e8f0", font_size=12,
                    font_family="Inter, sans-serif", font_color="#2d3748"),
)

_DEFAULT_LEGEND = dict(bgcolor="rgba(0,0,0,0)", borderwidth=0, font=dict(size=11, color="#4a5568"))


def cl(**overrides):
    base = dict(CHART_LAYOUT)
    base["legend"] = {**_DEFAULT_LEGEND, **overrides.pop("legend", {})}
    base.update(overrides)
    return base
