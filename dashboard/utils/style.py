import inspect
import os
import re

import streamlit as st

# ── Warm beige / gold design system (reference match) ──
GOLD = "#c9a84c"
GOLD_LIGHT = "#f5edda"
GOLD_BG = "#fdf8ef"
BG = "#f5f0e8"
CARD_BG = "#ffffff"
BORDER = "#e5dfd4"
TEXT_PRIMARY = "#1a1a1a"
TEXT_SECONDARY = "#6b6560"
TEXT_MUTED = "#9a938b"

GLOBAL_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500&display=swap');
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,400,0,0&display=block');

html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {
    font-family: 'Inter', system-ui, sans-serif;
}

/* ══ MAIN ══ */
[data-testid="stAppViewContainer"], [data-testid="stMain"] { background: #f5f0e8; }
[data-testid="stHeader"] { background: transparent !important; }
[data-testid="stMainBlockContainer"], .block-container {
    padding: 1.8rem 2.5rem 3rem;
    max-width: 1400px;
}

/* ══ SIDEBAR — minimal pill navigation ══ */
section[data-testid="stSidebar"] {
    background: #ece7de;
    border-right: none;
    box-shadow: 1px 0 8px rgba(0,0,0,0.03);
}
section[data-testid="stSidebar"] [data-testid="stSidebarContent"] { background: #ece7de; }
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.5rem; }
[data-testid="stSidebarNav"] { display: none; }
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] svg,
[data-testid="stSidebarHeader"] svg { color: #9a938b; fill: #9a938b; }

/* La largeur n'est imposee que si la barre est deployee. En la forcant en
   toutes circonstances, le repli laissait une bande vide de 260 px : la barre
   se translatait hors ecran mais continuait d'occuper sa place, et la zone
   principale ne recuperait pas l'espace libere. */
section[data-testid="stSidebar"][aria-expanded="true"] {
    min-width: 260px !important; max-width: 260px !important;
}
section[data-testid="stSidebar"][aria-expanded="false"] {
    min-width: 0 !important; max-width: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
    height: 2.25rem; min-height: 0; padding: 0.5rem 1rem 0; margin-bottom: 0;
}
section[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 0.25rem !important; }
section[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.15rem; }
/* Streamlit applique margin-bottom:-16px a ses conteneurs markdown pour
   resserrer les paragraphes. Nos blocs injectes par html() sont plus hauts
   que leur conteneur, si bien que cette marge negative remonte le bloc
   suivant par-dessus le precedent : le libelle ANALYSE passait sous la carte
   de profil, NOTIFICATIONS sous la carte Apercu. */
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
section[data-testid="stSidebar"] [data-testid="stPageLink"] { margin: 0; overflow: visible; }
section[data-testid="stSidebar"] [class*="st-key-nav-"] { gap: 0 !important; margin: 0 !important; padding: 0 !important; }
section[data-testid="stSidebar"] [data-testid="stPageLink"] > div { overflow: visible; }

/* Nav links — pill style like reference */
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
    position: relative;
    box-sizing: border-box;
    display: flex; align-items: center; gap: 10px;
    width: 100%; max-width: 100%; min-width: 0;
    border-radius: 10px;
    padding: 10px 14px;
    margin: 1px 0;
    transition: all 0.15s ease;
    border: 1.5px solid transparent;
    overflow: hidden;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] > span,
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {
    min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
    background: rgba(0,0,0,0.04);
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p,
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] span {
    color: #6b6560 !important;
    font-size: 13.5px;
    font-weight: 500;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] {
    color: #9a938b !important; font-size: 20px !important;
}
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover p,
section[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover [data-testid="stIconMaterial"] {
    color: #1a1a1a !important;
}

/* sidebar custom blocks */
.sb-brand { display:flex; align-items:center; gap:12px; padding:2px 2px 18px;
            border-bottom:1px solid #ddd7cc; margin-bottom:16px; }
.sb-logo { width:40px; height:40px; border-radius:12px; flex-shrink:0;
           background:linear-gradient(135deg,#d4b050 0%,#b8942e 55%,#9a7a1c 100%);
           display:flex; align-items:center; justify-content:center;
           box-shadow:0 4px 12px rgba(201,168,76,0.35), inset 0 1px 0 rgba(255,255,255,0.3); }
.sb-brand-name { display:block; font-size:19px; font-weight:800; color:#1a1a1a; letter-spacing:-0.4px; line-height:1.05; }
.sb-brand-name em { font-style:normal; color:#b8942e; }
/* S anime de FraudScore : agrandi, degrade or, balaye par un reflet lent. */
.sb-s { display:inline-block; font-size:1.45em; line-height:0.75; font-weight:900;
        vertical-align:-0.05em; margin:0 -0.05em 0 -0.02em;
        background:linear-gradient(100deg,#b8942e 0%,#d4b050 28%,#fff4d2 46%,
                                   #d4b050 64%,#9a7a1c 100%);
        background-size:280% 100%; -webkit-background-clip:text; background-clip:text;
        color:transparent;
        animation:sb-s-entree 900ms cubic-bezier(.2,.9,.25,1.2) both,
                  sb-s-reflet 4.5s ease-in-out 900ms infinite; }
@keyframes sb-s-entree {
    0%   { opacity:0; transform:translateY(9px) scale(.55) rotate(-14deg); }
    60%  { opacity:1; transform:translateY(0) scale(1.13) rotate(3deg); }
    100% { opacity:1; transform:translateY(0) scale(1) rotate(0); }
}
@keyframes sb-s-reflet {
    0%, 100% { background-position:100% 0; }
    45%      { background-position:0 0; }
}
@media (prefers-reduced-motion: reduce) {
    .sb-s { animation:none; background-position:0 0; }
}
.sb-brand-sub  { display:block; font-size:9.5px; font-weight:600; color:#9a938b; text-transform:uppercase; letter-spacing:1px; margin-top:4px; }

.sb-profile { display:flex; align-items:center; gap:11px; background:rgba(255,255,255,0.5);
              border:1px solid #ddd7cc; border-radius:12px; padding:10px 12px; }
.sb-avatar { position:relative; width:38px; height:38px; border-radius:50%; flex-shrink:0;
             background:linear-gradient(135deg,#d4b050,#9a7a1c);
             display:flex; align-items:center; justify-content:center;
             font-size:13px; font-weight:800; color:#fff; letter-spacing:0.5px;
             box-shadow:0 0 0 2px #ece7de, 0 0 0 4px rgba(201,168,76,0.3); }
.sb-avatar i { position:absolute; right:-1px; bottom:-1px; width:11px; height:11px; border-radius:50%;
               background:#48bb78; border:2px solid #ece7de; }
.sb-user { flex:1; min-width:0; }
.sb-user-name { display:block; font-size:13.5px; font-weight:700; color:#1a1a1a;
                white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.sb-role { display:flex; align-items:center; gap:6px; font-size:11px; color:#9a938b; margin-top:3px; white-space:nowrap; }
.sb-badge { font-size:9px; font-weight:700; color:#9a7a1c; background:rgba(201,168,76,0.15);
            border:1px solid rgba(201,168,76,0.3); padding:2px 7px; border-radius:5px; letter-spacing:0.6px; }

.sb-section { display:flex; align-items:center; gap:8px; font-size:10px; font-weight:700; color:#9a938b;
              text-transform:uppercase; letter-spacing:1.4px; padding:18px 4px 10px; }
.sb-section::after { content:""; flex:1; height:1px; background:#ddd7cc; }

.sb-overview { margin-top:18px; background:rgba(255,255,255,0.45); border:1px solid #ddd7cc;
               border-radius:12px; padding:12px 14px 6px; }
.sb-ov-title { display:flex; align-items:center; justify-content:space-between;
               font-size:10px; font-weight:700; color:#9a938b; text-transform:uppercase; letter-spacing:1.2px; margin-bottom:10px; }
.sb-ov-live { display:flex; align-items:center; gap:5px; color:#48bb78; letter-spacing:0.5px; }
.sb-ov-live i { width:6px; height:6px; border-radius:50%; background:#48bb78; box-shadow:0 0 6px #48bb78; }
.sb-ov-row { margin-bottom:10px; }
.sb-ov-top { display:flex; justify-content:space-between; align-items:baseline; font-size:12px; color:#6b6560; }
.sb-ov-top b { font-size:14px; font-weight:800; font-variant-numeric:tabular-nums; }
.sb-ov-bar { height:5px; border-radius:3px; background:rgba(0,0,0,0.06); margin-top:5px; overflow:hidden; }
.sb-ov-bar div { height:100%; border-radius:3px; }

/* ── Espace client ─────────────────────────────────────── */
/* Le gris secondaire est #6b6560 et non #9a938b : ce dernier plafonne a
   3,0:1 sur blanc et 2,7:1 sur le creme du fond, sous le seuil de 4,5:1
   exige pour du petit texte -- or c'est precisement le petit texte qu'il
   habillait ici (dates, references, notes de carte, a 10,5 et 11,5 px).
   #6b6560 tient 5,7:1 et 5,1:1. */
.cl-banner { display:flex; gap:13px; align-items:flex-start; border:1px solid;
             border-radius:12px; padding:14px 16px; margin-bottom:22px; }
.cl-banner-dot { width:9px; height:9px; border-radius:50%; flex-shrink:0; margin-top:5px; }
.cl-banner-title { font-size:14px; font-weight:700; }
.cl-banner-text { font-size:12.5px; color:#6b6560; margin-top:3px; }

.cl-cards { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-bottom:8px; }
.cl-card { background:#fff; border:1px solid #e5dfd4; border-radius:14px;
           padding:14px 16px; box-shadow:0 1px 4px rgba(0,0,0,0.02); }
.cl-card-label { font-size:11.5px; font-weight:600; color:#6b6560; }
.cl-card-value { font-size:19px; font-weight:800; margin-top:5px;
                 font-variant-numeric:tabular-nums; letter-spacing:-0.3px; }
.cl-card-note { font-size:10.5px; color:#6b6560; margin-top:4px; }

.cl-list { background:#fff; border:1px solid #e5dfd4; border-radius:14px;
           padding:4px 18px; box-shadow:0 1px 4px rgba(0,0,0,0.02); }
.cl-op { display:flex; align-items:center; gap:14px;
         padding:12px 0; border-bottom:1px solid #f2ede5; }
.cl-op:last-child { border-bottom:none; }
.cl-op-left { flex:1; min-width:0; }
.cl-op-ic { width:34px; height:34px; border-radius:10px; flex-shrink:0;
            background:#fdf8ef; border:1px solid #f0e8d8; color:#b8942e;
            display:flex; align-items:center; justify-content:center;
            font-family:'Material Symbols Rounded'; font-size:19px;
            font-weight:normal; line-height:1; letter-spacing:normal;
            text-transform:none; white-space:nowrap; word-wrap:normal;
            direction:ltr; -webkit-font-feature-settings:'liga';
            -webkit-font-smoothing:antialiased; }
/* En-tete de mois : repere de lecture dans un releve long. */
.cl-mois { display:flex; justify-content:space-between; align-items:baseline;
           padding:14px 0 7px; margin-top:4px; border-bottom:1px solid #e5dfd4;
           font-size:10.5px; font-weight:800; color:#6b6560;
           text-transform:uppercase; letter-spacing:1px; }
.cl-mois:first-child { padding-top:6px; }
.cl-mois-total { font-size:11.5px; font-weight:700; color:#6b6560;
                 letter-spacing:0; text-transform:none;
                 font-variant-numeric:tabular-nums; }
.cl-flag { margin-left:8px; font-size:9px; font-weight:800; letter-spacing:0.4px;
           text-transform:uppercase; color:#c53030;
           background:rgba(197,48,48,0.10); border-radius:999px; padding:2px 7px; }
.cl-op-type { display:block; font-size:13.5px; font-weight:700; color:#1a1a1a; }
.cl-op-meta { display:block; font-size:11.5px; color:#6b6560; margin-top:3px; }
.cl-op-amount { font-size:15px; font-weight:800; font-variant-numeric:tabular-nums;
                white-space:nowrap; }

.cl-alert { background:#fff; border:1px solid #e5dfd4; border-radius:14px;
            padding:16px 18px; margin-top:14px; box-shadow:0 1px 4px rgba(0,0,0,0.02); }
.cl-alert-head { display:flex; justify-content:space-between; align-items:center; }
.cl-alert-state { font-size:10.5px; font-weight:800; letter-spacing:0.4px;
                  padding:3px 9px; border-radius:999px; }
.cl-alert-date { font-size:11px; color:#6b6560; font-variant-numeric:tabular-nums; }
.cl-alert-amount { font-size:21px; font-weight:800; margin-top:10px;
                   font-variant-numeric:tabular-nums; letter-spacing:-0.4px; }
.cl-alert-meta { font-size:11.5px; color:#6b6560; margin-top:3px; }
.cl-alert-text { font-size:12.5px; color:#6b6560; margin-top:10px; }
/* Rappel de l'operation concernee, pour que le client la reconnaisse. */
.cl-alert-op { display:flex; align-items:center; gap:11px; margin-top:12px;
               padding:10px 12px; background:#fdf8ef; border:1px solid #f0e8d8;
               border-radius:10px; font-size:12px; color:#6b6560; line-height:1.5; }
.cl-alert-op b { color:#1a1a1a; font-weight:700; }
/* Reponse deja donnee par le client. */
.cl-alert-rep { margin-top:12px; padding:8px 12px; border-radius:999px;
                font-size:11.5px; font-weight:700; display:inline-block; }

/* Bloc de reponse : rattache visuellement a la carte qui le precede. */
[class*="st-key-rep-"] { margin:10px 0 18px; padding:0 18px; }
[class*="st-key-rep-"] button {
    font-family:inherit; font-size:12.5px !important; min-height:36px;
    border-radius:10px !important;
}
[class*="st-key-rep-"] button[kind="secondary"] {
    background:#fff !important; border:1px solid #e5dfd4 !important;
    color:#6b6560 !important;
}
[class*="st-key-rep-"] button[kind="secondary"]:hover {
    border-color:#c9a84c !important; color:#1a1a1a !important;
    background:#fdf8ef !important;
}
[class*="st-key-rep-"] button[kind="primary"] {
    background:linear-gradient(135deg,#d4b050,#b8942e) !important;
    border:none !important; color:#fff !important; font-weight:700 !important;
}
[class*="st-key-rep-"] button[kind="primary"] :is(p,span,div) { color:#fff !important; }

@media (max-width: 992px) { .cl-cards { grid-template-columns:repeat(2,1fr); } }

/* Intitule du filtre « reponse du client » : le controle segmente masque son
   propre label, qui sinon se place au-dessus avec une graisse differente de
   celle des multiselect voisins et desaligne la rangee de filtres. */
.filtre-reponse-label { font-size:14px; color:#1a1a1a; margin:0 0 6px;
                        line-height:1.6; }

/* ── Plan de charge de l'analyste ──────────────────────── */
.wl-title { font-size:16px; font-weight:800; margin:22px 0 12px; letter-spacing:-0.3px; }
.wl-sub { font-size:13px; font-weight:700; color:#6b6560; margin:20px 0 10px; }
.wl-sep { height:1px; background:#e5dfd4; margin:26px 0 4px; }
.wl-list { background:#fff; border:1px solid #e5dfd4; border-radius:14px;
           padding:4px 18px; box-shadow:0 1px 4px rgba(0,0,0,0.02); }
.wl-row { display:flex; align-items:center; gap:14px; padding:12px 0;
          border-bottom:1px solid #f2ede5; }
.wl-row:last-child { border-bottom:none; }
.wl-risk { font-size:9.5px; font-weight:800; letter-spacing:0.5px; padding:3px 8px; text-transform:uppercase;
           border-radius:999px; flex-shrink:0; min-width:62px; text-align:center;
           background:rgba(0,0,0,0.04); }
.wl-main { flex:1; min-width:0; }
.wl-id { display:block; font-size:13px; font-weight:700; color:#1a1a1a; }
.wl-meta { display:block; font-size:11.5px; color:#9a938b; margin-top:3px; }
.wl-score { font-size:11.5px; color:#6b6560; font-variant-numeric:tabular-nums;
            white-space:nowrap; }
.wl-amount { font-size:14px; font-weight:800; color:#1a1a1a; min-width:110px;
             text-align:right; font-variant-numeric:tabular-nums; }
.wl-conteste { margin-left:9px; font-size:9px; font-weight:800; letter-spacing:0.4px;
               text-transform:uppercase; color:#c53030;
               background:rgba(197,48,48,0.10); border-radius:999px; padding:2px 7px; }

/* bloc notifications */
.sb-notif { background:rgba(255,255,255,0.45); border:1px solid #ddd7cc;
            border-radius:12px; padding:10px 12px; }
.sb-notif-empty { font-size:11.5px; color:#9a938b; font-style:italic; padding:4px 2px; }
.sb-nt { display:flex; gap:9px; align-items:flex-start; padding:8px 2px;
         border-bottom:1px solid rgba(0,0,0,0.05); }
.sb-nt:last-child { border-bottom:none; padding-bottom:2px; }
.sb-nt-dot { width:7px; height:7px; border-radius:50%; flex-shrink:0; margin-top:5px; }
.sb-nt-body { min-width:0; flex:1; }
.sb-nt-top { display:flex; justify-content:space-between; align-items:baseline; gap:6px; }
.sb-nt-lvl { font-size:9px; font-weight:800; letter-spacing:0.6px; }
.sb-nt-date { font-size:9.5px; color:#9a938b; font-variant-numeric:tabular-nums;
              white-space:nowrap; }
.sb-nt-tx { display:block; font-size:11.5px; color:#6b6560; margin-top:3px;
            overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.sb-nt-tx b { color:#1a1a1a; font-weight:700; font-variant-numeric:tabular-nums; }
.sb-count { font-size:9px; font-weight:800; color:#fff; background:#c53030;
            border-radius:999px; padding:2px 7px; min-width:20px; text-align:center; }
/* barre notifications en haut a droite */
.st-key-top-notif-bar {
    position: fixed;
    top: 12px;
    right: 76px;
    z-index: 999990;
    width: auto !important;
}
.st-key-top-notif-bar [data-testid="stPopoverButton"] {
    background: #ffffff !important;
    border: 1px solid #e5dfd4 !important;
    border-radius: 999px !important;
    padding: 4px 12px !important;
    min-height: 34px !important;
    box-shadow: 0 2px 6px rgba(0,0,0,0.05) !important;
    color: #1a1a1a !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    gap: 5px !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease, background 0.15s ease;
}
.st-key-top-notif-bar [data-testid="stPopoverButton"]:hover {
    background: #fdf8ef !important;
    border-color: #c9a84c !important;
    box-shadow: 0 4px 12px rgba(201,168,76,0.16) !important;
}
.st-key-top-notif-bar [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {
    color: #6b6560 !important;
    font-size: 17px !important;
}
.st-key-top-notif-bar [data-testid="stPopoverButton"]:hover [data-testid="stIconMaterial"] {
    color: #b8942e !important;
}
.top-notif-wrap { min-width: 320px; max-width: 370px; font-family: 'Inter', system-ui, sans-serif; }
.top-notif-head {
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 10px; margin-bottom: 10px;
    border-bottom: 1px solid #ece7de;
}
.top-notif-title { font-size: 12px; font-weight: 800; color: #1a1a1a; letter-spacing: 0.2px; }
.top-notif-sub { display: block; font-size: 10.5px; color: #9a938b; margin-top: 1px; font-weight: 500; }
.sb-count-zero { background: #e5dfd4 !important; color: #6b6560 !important; }
.tn-list { display: flex; flex-direction: column; gap: 8px; max-height: 310px; overflow-y: auto; }
.tn-card {
    display: flex; gap: 10px; align-items: flex-start;
    background: #faf8f5; border: 1px solid #e5dfd4;
    border-left: 3px solid #c53030; border-radius: 10px;
    padding: 9px 11px; transition: background 0.15s ease, border-color 0.15s ease;
}
.tn-card:hover { background: #fdf8ef; border-color: #d4b050; }
.tn-body { min-width: 0; flex: 1; }
.tn-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.tn-pill {
    font-size: 9px; font-weight: 800; letter-spacing: 0.5px; text-transform: uppercase;
    padding: 2px 7px; border-radius: 999px;
    background: rgba(197,48,48,0.10); color: #c53030;
}
.tn-pill-client { background: rgba(201,168,76,0.16); color: #9a7a1c; }
.tn-date { font-size: 10px; color: #9a938b; font-variant-numeric: tabular-nums; white-space: nowrap; }
.tn-tx {
    display: block; font-size: 12px; color: #4a4540; margin-top: 5px;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.tn-tx b { color: #1a1a1a; font-weight: 700; font-variant-numeric: tabular-nums; }
.tn-acct { display: block; font-size: 10.5px; color: #8c857d; margin-top: 2px; font-family: 'JetBrains Mono', monospace; }
.tn-empty {
    text-align: center; padding: 18px 10px; color: #9a938b;
    font-size: 12px; background: #faf8f5; border: 1px dashed #e5dfd4; border-radius: 10px;
}
.st-key-top-notif-list [data-testid="stButton"] > button {
    width: 100%;
    text-align: left !important;
    justify-content: flex-start !important;
    background: #faf8f5 !important;
    border: 1px solid #e5dfd4 !important;
    border-left: 3px solid #c53030 !important;
    border-radius: 10px !important;
    padding: 8px 11px !important;
    margin-bottom: 4px !important;
    transition: background 0.15s ease, border-color 0.15s ease !important;
}
.st-key-top-notif-list [data-testid="stButton"] > button:hover {
    background: #fdf8ef !important;
    border-color: #d4b050 !important;
    border-left-color: #c53030 !important;
}
.st-key-top-notif-list [data-testid="stButton"] > button p {
    font-size: 11.5px !important;
    line-height: 1.45 !important;
    color: #2d2a26 !important;
    white-space: normal !important;
    text-align: left !important;
}
.st-key-top-notif-list [class*="st-key-notif-read-"] [data-testid="stButton"] > button {
    background: #f5f2ec !important;
    border-left: 3px solid #d5cfc4 !important;
    opacity: 0.72;
}
.st-key-top-notif-list [class*="st-key-notif-read-"] [data-testid="stButton"] > button:hover {
    opacity: 1;
}
.st-key-top-notif-list [class*="st-key-notif-mark-"] [data-testid="stButton"] > button {
    border-left: 1px solid #e5dfd4 !important;
    background: #ffffff !important;
    justify-content: center !important;
    padding: 8px 6px !important;
    min-height: 46px !important;
}
.st-key-top-notif-list [class*="st-key-notif-mark-"] [data-testid="stButton"] > button [data-testid="stIconMaterial"] {
    font-size: 16px !important;
    color: #9a7a1c !important;
}
.st-key-top-notif-markall [data-testid="stButton"] > button {
    background: none !important;
    border: none !important;
    padding: 0 2px 6px !important;
    min-height: 0 !important;
    color: #9a7a1c !important;
    font-size: 11px !important;
    font-weight: 600 !important;
    justify-content: flex-start !important;
}
.st-key-top-notif-markall [data-testid="stButton"] > button:hover {
    color: #b8942e !important;
}
/* en-tete de tranche d'anciennete (Aujourd'hui / Cette semaine / Plus ancien) */
.tn-group {
    display: flex; align-items: center; gap: 7px;
    font-size: 9.5px; font-weight: 800; letter-spacing: 0.7px;
    text-transform: uppercase; color: #9a938b;
    padding: 9px 2px 5px; margin-top: 2px;
}
.tn-group::after {
    content: ""; flex: 1; height: 1px; background: #ece7de;
}
.tn-group-n {
    order: 3; font-size: 9px; font-weight: 800; color: #8c857d;
    background: #f0ece4; border-radius: 999px; padding: 1px 6px;
}
/* La gravite se lit sur le bord gauche de la carte : sa couleur est posee par
   _bordures_gravite, le CSS ne connaissant pas le risque de chaque alerte. */
.st-key-top-notif-list [class*="st-key-notif-unread-"] [data-testid="stButton"] > button {
    border-left-width: 3px !important;
}
.st-key-top-notif-list [class*="st-key-notif-read-"] [data-testid="stButton"] > button {
    /* Lu : le bord s'efface, la couleur de gravite ne doit plus attirer l'oeil. */
    border-left-color: #d5cfc4 !important;
}
/* bouton "voir N de plus" */
.st-key-top-notif-more [data-testid="stButton"] > button {
    background: none !important; border: none !important;
    padding: 7px 2px 0 !important; min-height: 0 !important;
    color: #9a7a1c !important; font-size: 11px !important; font-weight: 600 !important;
    justify-content: flex-start !important;
}
.st-key-top-notif-more [data-testid="stButton"] > button:hover { color: #b8942e !important; }
.st-key-top-notif-link [data-testid="stPageLink-NavLink"] {
    padding: 8px 2px 2px; margin: 0; background: none !important; border: none !important;
}
.st-key-top-notif-link [data-testid="stPageLink-NavLink"] p {
    font-size: 12px !important; font-weight: 600 !important; color: #9a7a1c !important;
}
.st-key-top-notif-link [data-testid="stIconMaterial"] {
    font-size: 15px !important; color: #9a7a1c !important;
}
.st-key-top-notif-link [data-testid="stPageLink-NavLink"]:hover :is(p, [data-testid="stIconMaterial"]) {
    color: #b8942e !important;
}

/* Conteneur du script qui retire ?t= de l'URL (utils/auth.py) : hors flux,
   sinon son interligne decale le contenu au premier chargement.
   Le conteneur seul ne suffit pas : Streamlit l'enveloppe dans des blocs qui,
   meme vides, comptent chacun pour un enfant du bloc vertical et en prennent
   l'interligne. Les enveloppes sont donc sorties du flux avec lui. */
.st-key-url-sans-jeton,
[data-testid="stLayoutWrapper"]:has(> .st-key-url-sans-jeton),
[data-testid="stElementContainer"]:has(iframe[title="st.iframe"][height="0"]) {
    position: absolute; width: 0; height: 0; overflow: hidden;
}

/* ── page Pilotage ───────────────────────────────────────── */
.pil-alerte {
    background:#fde8e8; border:1px solid #f0c4c4; border-left:3px solid #c53030;
    border-radius:10px; padding:10px 13px; margin-top:12px;
    font-size:12.5px; font-weight:700; color:#9b2c2c;
}
.pil-note {
    font-size:12px; color:#6b6560; line-height:1.7; margin-top:10px;
    background:#faf8f5; border:1px dashed #e5dfd4; border-radius:9px; padding:9px 12px;
}

/* ── Supervision : en-tetes de securite ──────────────────── */
/* Une ligne par protection, cochee : l'en-tete est pose, ce qu'il empeche
   se lit d'un coup d'oeil. Les valeurs brutes vivent dans le depliant. */
.sec-entetes { display: flex; flex-direction: column; gap: 6px; margin-top: 2px; }
.sec-entete {
    position: relative; font-size: 12.5px; color: #3f3a35; line-height: 1.5;
    background: #f7faf7; border: 1px solid #d9e8dc; border-radius: 9px;
    padding: 8px 12px 8px 30px;
}
.sec-entete::before {
    content: "\2713"; position: absolute; left: 11px; top: 7px;
    color: #48bb78; font-weight: 800; font-size: 12px;
}

/* ── page IA Metrics ─────────────────────────────────────── */
.ia-bandeau {
    display: block; background: #fdf6e8; border: 1px solid #e3cf9a;
    border-left: 3px solid #c9a84c; border-radius: 10px;
    padding: 11px 14px; margin: 2px 0 14px;
}
.ia-bandeau-t { display:block; font-size:12.5px; font-weight:800; color:#8a6d14; }
.ia-bandeau-s { display:block; font-size:12px; color:#6b6560; line-height:1.65; margin-top:4px; }
.ia-section {
    font-size: 10px; font-weight: 800; letter-spacing: 0.8px; text-transform: uppercase;
    color: #9a938b; margin: 16px 0 8px;
}
.ia-hint { font-size: 12px; color: #9a938b; margin: 2px 0 10px; line-height: 1.6; }
.ia-note {
    font-size: 12px; color: #6b6560; line-height: 1.7;
    background: #faf8f5; border: 1px dashed #e5dfd4; border-radius: 9px;
    padding: 9px 12px; margin-top: 10px;
}
.ia-ecart { font-size: 10.5px; color: #9a938b; margin-top: 2px; font-variant-numeric: tabular-nums; }
/* matrice de confusion */
.ia-conf { background:#fff; border:1px solid #e5dfd4; border-radius:12px; padding:12px 13px; }
.ia-conf-t {
    font-size:11.5px; font-weight:800; color:#1a1a1a; margin-bottom:9px;
    overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
}
.ia-conf-g { display:grid; grid-template-columns:1fr 1fr; gap:6px; }
.ia-c { border-radius:8px; padding:8px 9px; }
.ia-c b { display:block; font-size:16px; font-weight:800; font-variant-numeric:tabular-nums; }
.ia-c span { display:block; font-size:9.5px; color:#6b6560; margin-top:1px; }
.ia-c-tp { background:#f0f9f1; } .ia-c-tp b { color:#2f855a; }
.ia-c-fp { background:#fdf8ef; } .ia-c-fp b { color:#b8942e; }
.ia-c-fn { background:#fde8e8; } .ia-c-fn b { color:#c53030; }
.ia-c-tn { background:#f7f5f1; } .ia-c-tn b { color:#4a4540; }
.ia-conf-f { font-size:10.5px; color:#9a938b; margin-top:9px; font-variant-numeric:tabular-nums; }

/* bloc session + bouton de deconnexion */
.sb-sess { background:rgba(255,255,255,0.45); border:1px solid #ddd7cc;
           border-radius:12px; padding:12px 14px 10px; }
.sb-sess-head { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-bottom:10px; }
.sb-sess-user { font-size:13px; font-weight:700; color:#1a1a1a;
                white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.sb-sess-row { display:flex; justify-content:space-between; align-items:baseline;
               font-size:11.5px; color:#6b6560; margin-top:4px; }
.sb-sess-row b { font-size:12px; font-weight:700; color:#1a1a1a; font-variant-numeric:tabular-nums; }

/* cle volontairement hors du prefixe "nav-" : la remise a zero
   [class*="st-key-nav-"] est reservee aux conteneurs de page link */
section[data-testid="stSidebar"] .st-key-sb-logout { margin-top:10px; }
section[data-testid="stSidebar"] .st-key-sb-logout button {
    width:100% !important; min-height:40px;
    display:flex !important; align-items:center; justify-content:center; gap:7px;
    background:rgba(255,255,255,0.5) !important;
    border:1px solid #e5dfd4 !important; border-radius:10px !important;
    padding:9px 12px !important; box-shadow:none !important;
    transition:background .15s ease, border-color .15s ease, color .15s ease;
}
section[data-testid="stSidebar"] .st-key-sb-logout button p,
section[data-testid="stSidebar"] .st-key-sb-logout button div,
section[data-testid="stSidebar"] .st-key-sb-logout button span {
    color:#6b6560 !important; font-size:13px !important; font-weight:600 !important;
}
section[data-testid="stSidebar"] .st-key-sb-logout button [data-testid="stIconMaterial"] {
    color:#6b6560 !important; font-size:18px !important;
}
section[data-testid="stSidebar"] .st-key-sb-logout button:hover,
section[data-testid="stSidebar"] .st-key-sb-logout button:focus,
section[data-testid="stSidebar"] .st-key-sb-logout button:active {
    background:rgba(197,48,48,0.06) !important; border-color:#c53030 !important;
}
section[data-testid="stSidebar"] .st-key-sb-logout button:hover p,
section[data-testid="stSidebar"] .st-key-sb-logout button:hover div,
section[data-testid="stSidebar"] .st-key-sb-logout button:hover span,
section[data-testid="stSidebar"] .st-key-sb-logout button:hover [data-testid="stIconMaterial"],
section[data-testid="stSidebar"] .st-key-sb-logout button:focus p,
section[data-testid="stSidebar"] .st-key-sb-logout button:focus [data-testid="stIconMaterial"] {
    color:#c53030 !important;
}

.sb-footer { margin-top:18px; padding:12px 4px 0; border-top:1px solid #ddd7cc;
             display:flex; justify-content:space-between; font-size:10.5px; color:#9a938b; }
.sb-footer b { color:#6b6560; font-weight:600; }

/* ══ PAGE HEADINGS ══ */
.page-title { font-size:22px; font-weight:800; color:#1a1a1a; letter-spacing:-0.3px; margin-bottom:2px; }
.page-sub   { font-size:13px; color:#9a938b; margin-bottom:22px; }
.sec-header { font-size:15px; font-weight:700; color:#2d2a26; margin:4px 0 12px; }

/* ══ KPI CARDS — exact reference match ══ */
.kpi-card { border-radius:14px; padding:20px 22px 16px; transition:transform .15s, box-shadow .15s;
            background:#fff; border:1px solid #e5dfd4; }
.kpi-card:hover { transform:translateY(-2px); box-shadow:0 8px 24px rgba(0,0,0,0.06); }
.kpi-label { font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:0.7px; margin-bottom:10px; }
.kpi-value { font-size:30px; font-weight:800; line-height:1; font-variant-numeric:tabular-nums; letter-spacing:-0.5px; }
.kpi-delta { font-size:12px; margin-top:8px; }
.kpi-pink  { background:#fde8e8; border-color:#f5c6c6; } .kpi-pink  .kpi-label, .kpi-pink  .kpi-value { color:#c53030; } .kpi-pink  .kpi-delta { color:#c53030; }
.kpi-blue  { background:#ffffff; } .kpi-blue  .kpi-label { color:#9a938b; } .kpi-blue  .kpi-value { color:#1a1a1a; } .kpi-blue  .kpi-delta { color:#9a938b; }
.kpi-amber { background:#fdf8ef; border-color:#e8d9b0; } .kpi-amber .kpi-label, .kpi-amber .kpi-value { color:#9a7a1c; } .kpi-amber .kpi-delta { color:#b8942e; }
.kpi-green { background:#f0f9f1; border-color:#c6e9c9; } .kpi-green .kpi-label, .kpi-green .kpi-value { color:#276749; } .kpi-green .kpi-delta { color:#38a169; }
.kpi-purple{ background:#f7f3fb; border-color:#ddd0ef; } .kpi-purple .kpi-label, .kpi-purple .kpi-value { color:#6b46c1; } .kpi-purple .kpi-delta { color:#805ad5; }
.kpi-gray  { background:#ffffff; } .kpi-gray .kpi-label { color:#9a938b; } .kpi-gray .kpi-value { color:#1a1a1a; } .kpi-gray .kpi-delta { color:#9a938b; }

/* ══ SPARKLINE KPI (reference-exact) ══ */
.kpi-ref { background:#fff; border:1px solid #e5dfd4; border-radius:16px; padding:20px 24px 16px;
           position:relative; overflow:hidden; }
.kpi-ref-icon { position:absolute; top:16px; right:16px; width:34px; height:34px; border-radius:50%;
                display:flex; align-items:center; justify-content:center; background:#f5f0e8; border:1px solid #e5dfd4; }
.kpi-ref-icon svg { width:16px; height:16px; stroke:#9a938b; fill:none; stroke-width:1.8;
                    stroke-linecap:round; stroke-linejoin:round; }
.kpi-ref-label { font-size:14px; font-weight:600; color:#1a1a1a; margin-bottom:6px; }
.kpi-ref-value { font-size:36px; font-weight:900; color:#1a1a1a; line-height:1;
                 font-variant-numeric:tabular-nums; letter-spacing:-1px; }
.kpi-ref-spark { margin:12px -24px 0; height:40px; overflow:hidden; }
.kpi-ref-delta { font-size:12.5px; font-weight:500; margin-top:8px; display:flex; align-items:center; gap:4px; }
.kpi-ref-delta svg { width:14px; height:14px; fill:none; stroke-width:2.5; stroke-linecap:round; stroke-linejoin:round; }
.kpi-ref-delta.up { color:#48bb78; } .kpi-ref-delta.up svg { stroke:#48bb78; }
.kpi-ref-delta.down { color:#c53030; } .kpi-ref-delta.down svg { stroke:#c53030; }
.kpi-ref-delta.flat { color:#9a938b; } .kpi-ref-delta.flat svg { stroke:#9a938b; }

/* ══ CARDS / ROWS ══ */
.w-card { background:#fff; border:1px solid #e5dfd4; border-radius:14px; padding:20px 22px;
          box-shadow:0 1px 4px rgba(0,0,0,0.02); }
.stat-row { display:flex; background:#fff; border:1px solid #e5dfd4; border-radius:14px;
            overflow:hidden; margin:4px 0 24px; }
.stat-cell { flex:1; padding:16px 12px; border-right:1px solid #efe9de; text-align:center; }
.stat-cell:last-child { border-right:none; }
.stat-val { font-size:22px; font-weight:800; font-variant-numeric:tabular-nums; }
.stat-lbl { font-size:12px; margin-top:3px; line-height:1.3; }
.thin-hr { border:none; border-top:1px solid #e5dfd4; margin:20px 0; }

/* ══ BADGES / CHIPS ══ */
.badge { display:inline-flex; align-items:center; gap:5px; padding:3px 10px; border-radius:999px; font-size:11px; font-weight:700; }
.badge-eleve  { background:#fff5f5; color:#c53030; border:1px solid #fed7d7; }
.badge-modere { background:#fdf8ef; color:#9a7a1c; border:1px solid #e8d9b0; }
.badge-faible { background:#f0f9f1; color:#276749; border:1px solid #c6e9c9; }
.pulse { display:inline-block; width:7px; height:7px; border-radius:50%; background:#c53030; animation:pulse 1.8s infinite; }
@keyframes pulse { 0% { box-shadow:0 0 0 0 rgba(197,48,48,.5); } 70% { box-shadow:0 0 0 7px rgba(197,48,48,0); } 100% { box-shadow:0 0 0 0 rgba(197,48,48,0); } }

/* ══ TABLE ══ */
.fr-table { width:100%; border-collapse:collapse; background:#fff; }
.fr-table th { background:#faf7f2; padding:11px 14px; font-size:11px; font-weight:700; color:#6b6560;
               text-transform:uppercase; letter-spacing:0.5px; text-align:left; border-bottom:1px solid #e5dfd4; }
.fr-table td { padding:10px 14px; font-size:12.5px; color:#2d2a26; border-bottom:1px solid #f2ede5; }
.fr-table tbody tr:hover { background:#faf7f2; }
.fr-wrap { background:#fff; border:1px solid #e5dfd4; border-radius:14px; overflow:hidden; box-shadow:0 1px 4px rgba(0,0,0,0.02); }

/* ══ CHAT ══ */
.chat-wrap { max-height:460px; overflow-y:auto; padding:4px 0; }
.msg-row { display:flex; gap:10px; margin:10px 0; align-items:flex-start; }
.msg-row.user { flex-direction:row-reverse; }
.msg-avatar { width:30px; height:30px; border-radius:8px; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; flex-shrink:0; }
.avatar-user { background:linear-gradient(135deg,#c9a84c,#9a7a1c); color:#fff; }
.avatar-bot  { background:#fdf8ef; color:#9a7a1c; border:1px solid #e8d9b0; }
.msg-bubble  { max-width:78%; padding:10px 14px; border-radius:10px; font-size:13.5px; line-height:1.6; }
.bubble-user { background:linear-gradient(135deg,#c9a84c,#9a7a1c); color:#fff; border-radius:10px 2px 10px 10px; }
.bubble-bot  { background:#fff; color:#2d2a26; border:1px solid #e5dfd4; border-radius:2px 10px 10px 10px; }
.msg-time    { font-size:10px; color:#9a938b; margin-top:4px; }

code { font-family:'JetBrains Mono', monospace; font-size:11px; }
.graph-stat-row { display:flex; }

/* ══ CARD HEADERS — "Title" + italic sub ══ */
.card-head { display:flex; align-items:baseline; gap:8px; margin:4px 4px 14px; }
.card-head-title { font-size:16px; font-weight:700; color:#1a1a1a; }
.card-head-sub { font-size:12.5px; color:#9a938b; font-style:italic; }
.card-head-right { margin-left:auto; display:flex; align-items:center; gap:8px; }
.card-head-tag { font-size:11px; font-weight:600; color:#6b6560; background:#f5f0e8; border:1px solid #e5dfd4;
                 border-radius:8px; padding:5px 12px; }

/* ══ SECTION QUESTIONS ══ */
.section-q { font-size:16px; font-weight:700; color:#1a1a1a; margin:0 0 2px; }
.section-q-sub { font-size:12.5px; color:#9a938b; font-style:italic; margin:0 0 14px; }

/* ══ HEATMAP TABLE — reference-exact ══ */
.hm-wrap { background:#fff; border:1px solid #e5dfd4; border-radius:14px; overflow:hidden; }
.hm-table { width:100%; border-collapse:separate; border-spacing:3px; padding:3px; }
.hm-table th { padding:7px 4px; font-size:10px; font-weight:600; color:#9a938b; text-align:center; }
.hm-table td { padding:6px 4px; text-align:center; font-size:11px; font-weight:700; border-radius:4px; }
.hm-table td.hm-row-label { text-align:left; padding-left:10px; font-weight:600; color:#6b6560;
                             background:transparent; min-width:48px; border-radius:0; }
.hm-table td.hm-total { font-weight:800; color:#1a1a1a; background:transparent; border-radius:0; }

/* ══ HORIZONTAL BAR — reference-exact ══ */
.hbar-wrap { padding:4px 0; }
.hbar-row { display:flex; align-items:center; gap:14px; padding:9px 0; }
.hbar-label { flex:0 0 110px; font-size:13px; font-weight:600; color:#2d2a26; text-align:right; }
.hbar-track { flex:1; height:22px; background:#f2ede5; border-radius:4px; overflow:hidden; }
.hbar-fill { height:100%; border-radius:4px; }
.hbar-val { flex:0 0 55px; font-size:13px; font-weight:700; color:#1a1a1a; }

/* ══ BULLET POINTS ══ */
.card-bullets { font-size:12px; color:#6b6560; line-height:1.7; padding:8px 0 2px; }
.card-bullets b { color:#1a1a1a; }

/* ══ INFO CIRCLE (bottom-left like reference) ══ */
.info-circle { position:fixed; bottom:20px; left:20px; width:38px; height:38px; border-radius:50%;
               background:#fff; border:1.5px solid #e5dfd4; display:flex; align-items:center; justify-content:center;
               box-shadow:0 2px 8px rgba(0,0,0,0.06); z-index:999; cursor:pointer; }
.info-circle svg { width:18px; height:18px; stroke:#9a938b; fill:none; stroke-width:2;
                   stroke-linecap:round; stroke-linejoin:round; }

/* ══ MATRIX TABLE — colored cells like "Who Feels It Most" ══ */
.matrix-wrap { background:#fff; border:1px solid #e5dfd4; border-radius:14px; overflow:hidden; }
.matrix-table { width:100%; border-collapse:separate; border-spacing:0; }
.matrix-table th { background:#faf7f2; padding:12px 12px; font-size:11px; font-weight:700; color:#6b6560;
                   text-align:center; border-bottom:1px solid #e5dfd4; }
.matrix-table th:first-child { text-align:left; padding-left:16px; }
.matrix-table td { padding:12px 12px; font-size:14px; font-weight:700; text-align:center;
                   border-bottom:1px solid #f2ede5; }
.matrix-table td:first-child { text-align:left; font-weight:600; font-size:13px; color:#2d2a26; padding-left:16px; }
.matrix-table tbody tr:last-child td { border-bottom:none; }
.matrix-cell-good { background:#fdf8ef; color:#9a7a1c; }
.matrix-cell-warn { background:#fdf8ef; color:#9a7a1c; }
.matrix-cell-bad { background:#c53030; color:#fff; border-radius:4px; }
.matrix-cell-neutral { background:#faf7f2; color:#6b6560; }

/* ══ PILL TAGS ══ */
.pill { display:inline-flex; align-items:center; padding:4px 12px; border-radius:999px;
        font-size:11px; font-weight:700; }
.pill-gold { background:#fdf8ef; color:#9a7a1c; border:1px solid #e8d9b0; }
.pill-dark { background:#f2ede5; color:#1a1a1a; border:1px solid #e5dfd4; }
.pill-red { background:#fde8e8; color:#c53030; border:1px solid #f5c6c6; }
.pill-green { background:#f0f9f1; color:#276749; border:1px solid #c6e9c9; }

/* ══ TOOLBAR BUTTONS (Zoom-out, info, toggles like reference) ══ */
.tb-row { display:flex; align-items:center; gap:6px; margin-bottom:10px; }
.tb-btn { display:inline-flex; align-items:center; gap:4px; padding:5px 12px; border-radius:8px;
          font-size:11.5px; font-weight:600; color:#6b6560; background:#f5f0e8; border:1px solid #e5dfd4;
          cursor:pointer; transition:all .15s; }
.tb-btn:hover { background:#ece7de; color:#1a1a1a; }
.tb-btn.active { background:#c9a84c; color:#fff; border-color:#c9a84c; }
.tb-btn svg { width:14px; height:14px; stroke:currentColor; fill:none; stroke-width:2;
              stroke-linecap:round; stroke-linejoin:round; }
.tb-info { width:22px; height:22px; border-radius:50%; background:#f5f0e8; border:1px solid #e5dfd4;
           display:inline-flex; align-items:center; justify-content:center; cursor:help; margin-left:auto; }
.tb-info svg { width:12px; height:12px; stroke:#9a938b; fill:none; stroke-width:2; }

/* ══ STREAMLIT OVERRIDES ══ */
[data-testid="stExpander"] { border-color:#e5dfd4 !important; background:#fff; border-radius:14px !important; }
[data-testid="stExpander"] summary { font-weight:600; color:#1a1a1a; }
div[data-testid="stContainer"] { border-color:#e5dfd4 !important; border-radius:14px !important; }
[data-testid="stTabs"] [data-baseweb="tab-list"] { border-bottom-color:#e5dfd4; gap:0; }
[data-testid="stTabs"] [data-baseweb="tab"] { color:#9a938b; font-weight:600; font-size:13px;
                                               padding:8px 16px; border-radius:8px 8px 0 0; }
[data-testid="stTabs"] [aria-selected="true"] { color:#1a1a1a; border-bottom:2px solid #c9a84c; }
[data-testid="stMetric"] label { color:#9a938b !important; font-size:12px !important; }
[data-testid="stMetric"] [data-testid="stMetricValue"] { color:#1a1a1a !important; font-weight:800 !important; }
[data-testid="stMetric"] [data-testid="stMetricDelta"] svg { display:none; }
[data-testid="stSelectbox"] > div { border-color:#e5dfd4 !important; }
[data-testid="stMultiSelect"] > div { border-color:#e5dfd4 !important; }
button[kind="primary"] { background:#c9a84c !important; border-color:#c9a84c !important; }
button[kind="primary"]:hover { background:#b8942e !important; }
[data-testid="stDataFrame"] { border:1px solid #e5dfd4; border-radius:14px; overflow:hidden; }

/* ══════════════════════════════════════════════════════════
   RESPONSIVE — tablet & mobile breakpoints
   ══════════════════════════════════════════════════════════ */

@media (max-width: 1200px) {
    [data-testid="stMainBlockContainer"], .block-container {
        padding: 1.4rem 1.5rem 2rem; max-width: 100%;
    }
    .kpi-ref { padding: 16px 18px 14px; }
    .kpi-ref-value { font-size: 28px; }
    .kpi-ref-label { font-size: 13px; }
    .hbar-label { flex: 0 0 90px; font-size: 12px; }
    .hbar-val { flex: 0 0 48px; font-size: 12px; }
    .card-head-title { font-size: 15px; }
}

@media (max-width: 992px) {
    [data-testid="stMainBlockContainer"], .block-container { padding: 1rem 1rem 2rem; }
    [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: 12px !important; }
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        flex: 1 1 calc(50% - 8px) !important; min-width: calc(50% - 8px) !important; max-width: 100% !important;
    }
    .kpi-ref { padding: 14px 16px 12px; border-radius: 12px; }
    .kpi-ref-value { font-size: 26px; letter-spacing: -0.5px; }
    .kpi-ref-icon { width: 30px; height: 30px; top: 12px; right: 12px; }
    .kpi-ref-icon svg { width: 14px; height: 14px; }
    .kpi-ref-spark { margin: 8px -16px 0; height: 32px; }
    .page-title { font-size: 19px; }
    .page-sub { font-size: 12px; margin-bottom: 16px; }
    .section-q { font-size: 15px; }
    .hm-wrap, .matrix-wrap, .fr-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .hm-table { min-width: 480px; }
    .matrix-table { min-width: 400px; }
    .fr-table { min-width: 650px; }
    .fr-table th { padding: 8px 10px; font-size: 10px; }
    .fr-table td { padding: 8px 10px; font-size: 11.5px; }
    .hbar-row { gap: 10px; padding: 7px 0; }
    .hbar-label { flex: 0 0 80px; font-size: 11.5px; }
    .hbar-track { height: 18px; }
    .card-head { flex-wrap: wrap; gap: 4px 8px; }
    .card-head-right { margin-left: 0; margin-top: 4px; }
    section[data-testid="stSidebar"][aria-expanded="true"] { min-width: 220px !important; max-width: 220px !important; }
    .sb-brand-name { font-size: 16px; }
    .sb-profile { padding: 8px 10px; }
    .sb-avatar { width: 32px; height: 32px; font-size: 11px; }
    .sb-user-name { font-size: 12px; }
    .info-circle { width: 32px; height: 32px; bottom: 14px; left: 14px; }
    .info-circle svg { width: 15px; height: 15px; }
}

@media (max-width: 768px) {
    [data-testid="stMainBlockContainer"], .block-container { padding: 0.8rem 0.8rem 1.5rem; }
    [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
        flex: 1 1 100% !important; min-width: 100% !important;
    }
    .kpi-ref { padding: 12px 14px 10px; border-radius: 10px; }
    .kpi-ref-value { font-size: 24px; }
    .kpi-ref-label { font-size: 12px; }
    .kpi-ref-spark { height: 28px; margin: 6px -14px 0; }
    .kpi-ref-delta { font-size: 11px; }
    .page-title { font-size: 17px; }
    .page-sub { font-size: 11px; margin-bottom: 12px; }
    .section-q { font-size: 14px; }
    .section-q-sub { font-size: 11px; }
    .card-head-title { font-size: 14px; }
    .card-head-sub { font-size: 11px; }
    .card-head-tag { font-size: 10px; padding: 4px 8px; }
    .hbar-row { gap: 8px; padding: 6px 0; }
    .hbar-label { flex: 0 0 70px; font-size: 11px; }
    .hbar-track { height: 16px; }
    .hbar-val { flex: 0 0 42px; font-size: 11px; }
    .hm-table { min-width: 420px; border-spacing: 2px; }
    .matrix-table { min-width: 340px; }
    .matrix-table th { padding: 8px 8px; font-size: 10px; }
    .matrix-table td { padding: 8px 8px; font-size: 12px; }
    .card-bullets { font-size: 11px; }
    .stat-row { flex-direction: column; }
    .stat-cell { border-right: none; border-bottom: 1px solid #efe9de; padding: 12px; }
    .stat-cell:last-child { border-bottom: none; }
    .msg-bubble { max-width: 90%; font-size: 13px; }
    .chat-wrap { max-height: 380px; }
    .w-card { padding: 14px 16px; border-radius: 12px; }
    [data-testid="stTabs"] [data-baseweb="tab"] { font-size: 12px; padding: 6px 10px; }
    section[data-testid="stSidebar"][aria-expanded="true"] { min-width: 240px !important; max-width: 80vw !important; }
}

@media (max-width: 480px) {
    [data-testid="stMainBlockContainer"], .block-container { padding: 0.5rem 0.5rem 1rem; }
    .kpi-ref { padding: 10px 12px 8px; border-radius: 8px; }
    .kpi-ref-value { font-size: 20px; }
    .kpi-ref-label { font-size: 11px; }
    .kpi-ref-icon { width: 26px; height: 26px; top: 10px; right: 10px; }
    .kpi-ref-icon svg { width: 12px; height: 12px; }
    .kpi-ref-spark { height: 24px; margin: 4px -12px 0; }
    .kpi-ref-delta { font-size: 10px; }
    .page-title { font-size: 15px; letter-spacing: -0.2px; }
    .page-sub { font-size: 10px; }
    .section-q { font-size: 13px; }
    .hbar-label { flex: 0 0 60px; font-size: 10px; }
    .hbar-track { height: 14px; border-radius: 3px; }
    .hbar-val { flex: 0 0 38px; font-size: 10px; }
    .hm-table { min-width: 360px; border-spacing: 1px; }
    .hm-table th { font-size: 8px; }
    .hm-table td { font-size: 9px; padding: 4px 2px; }
    .fr-table { min-width: 550px; }
    .fr-table th { padding: 6px 8px; font-size: 9px; }
    .fr-table td { padding: 6px 8px; font-size: 10.5px; }
    .matrix-table { min-width: 300px; }
    .matrix-table th, .matrix-table td { padding: 6px; font-size: 11px; }
    .card-head { margin: 2px 2px 10px; }
    .card-head-title { font-size: 13px; }
    .card-head-sub { font-size: 10px; }
    .w-card { padding: 10px 12px; border-radius: 10px; }
    .card-bullets { font-size: 10px; }
    .msg-bubble { max-width: 95%; font-size: 12px; padding: 8px 12px; }
    .info-circle { width: 28px; height: 28px; bottom: 10px; left: 10px; }
    .info-circle svg { width: 13px; height: 13px; }
    .sb-brand { padding: 2px 2px 12px; margin-bottom: 10px; }
    .sb-brand-name { font-size: 15px; }
    .sb-logo { width: 34px; height: 34px; border-radius: 10px; }
    .sb-overview { padding: 10px 12px 4px; }
    .sb-ov-top { font-size: 11px; }
    .sb-ov-top b { font-size: 12px; }
    .badge { font-size: 10px; padding: 2px 7px; }
    .pill { font-size: 10px; padding: 3px 9px; }
    [data-testid="stTabs"] [data-baseweb="tab"] { font-size: 11px; padding: 5px 8px; }
}

.hm-wrap::-webkit-scrollbar, .matrix-wrap::-webkit-scrollbar, .fr-wrap::-webkit-scrollbar { height: 6px; }
.hm-wrap::-webkit-scrollbar-thumb, .matrix-wrap::-webkit-scrollbar-thumb, .fr-wrap::-webkit-scrollbar-thumb {
    background: #ddd7cc; border-radius: 3px;
}
.hm-wrap::-webkit-scrollbar-track, .matrix-wrap::-webkit-scrollbar-track, .fr-wrap::-webkit-scrollbar-track {
    background: transparent;
}
</style>
"""


def html(markup):
    """Render raw HTML without Markdown turning indented lines into code blocks."""
    flat = " ".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(flat, unsafe_allow_html=True)


# Verdict rendu au client, quand son dossier est tranche. C'est l'information
# qu'il attend : la cloche ne la portait pas, faute d'y faire figurer les
# dossiers clos.
_VERDICT_CLIENT = {"CONFIRME": "FRAUDE CONFIRMÉE", "FAUX_POSITIF": "ALERTE LEVÉE"}


def _etat_notification(n, est_client: bool) -> str:
    """L'etiquette en tete d'une entree de la cloche."""
    if n.lue:
        return "Lu"
    if est_client:
        return _VERDICT_CLIENT.get(n.statut, "EN COURS")
    # Cote equipe, les deux reponses n'appellent pas le meme geste : la
    # contestation ouvre une enquete, la reconnaissance invite a clore.
    return "CONTESTÉE" if n.contestee else "RECONNUE"


def _libelle_notification(n, est_client: bool) -> str:
    """Texte d'une entree de la cloche. Le modele est dans utils/notifications."""
    etat = _etat_notification(n, est_client)
    tete = f"**{etat}** · `{n.tx_id}` · **{n.montant:,.0f} €**"
    if est_client:
        return f"{tete}  \n{n.date}"
    compte = f"Compte `{n.compte}` · " if n.compte else ""
    return f"{tete}  \n{compte}score {n.score:.2f} · {n.date}"


# Aspect de la cloche quand elle porte du non-lu. Emis a la demande et non dans
# la feuille principale : le CSS ne connait pas le compteur, et rien ne
# distinguait « 0 » de « 12 » avant d'ouvrir le menu.
_CLOCHE_ACTIVE = """
<style>
/* Classe repetee a dessein : ces regles sont injectees avant la feuille
   principale, qui les annulerait a specificite egale. */
.st-key-top-notif-bar.st-key-top-notif-bar [data-testid="stPopoverButton"] {
    background: #fdf6e8 !important;
    border-color: #d4b050 !important;
    color: #8a6d14 !important;
    box-shadow: 0 2px 10px rgba(201,168,76,0.22) !important;
}
.st-key-top-notif-bar.st-key-top-notif-bar [data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {
    color: #b8942e !important;
}
</style>
"""


def _bordures_gravite(items) -> str:
    """Colore le bord gauche de chaque carte selon le risque de l'alerte.

    Une pastille posee en position absolue se decalait des que la carte
    changeait de hauteur ; le bord gauche existe deja et suit la carte. Les
    regles sont emises ici parce que le CSS ne connait pas le risque.
    """
    regles = [
        f'.st-key-notif-unread-{n.alert_id}.st-key-notif-unread-{n.alert_id}'
        f' [data-testid="stButton"] > button'
        f'{{border-left-color:{n.couleur} !important}}'
        for n in items if not n.lue
    ]
    return "<style>" + "".join(regles) + "</style>" if regles else ""


def _rendre_cloche(al, user) -> None:
    """Cloche de notifications, en haut a droite.

    Ne decide rien : le flux, l'etat de lecture et le groupement viennent de
    `utils.notifications`, afin que la cloche, le plan de charge et le filtre
    de la page Alertes ne puissent pas diverger.
    """
    from utils import notifications as notif
    from utils.data_provider import marquer_notifications

    flux = notif.flux(al, user)
    compteur = flux.non_lues
    est_client = flux.est_client

    # Annonce les arrivees pendant la session, sinon une contestation recue en
    # cours de travail reste invisible jusqu'a l'ouverture du menu.
    nouvelles = notif.nouvelles_depuis(flux, st.session_state,
                                       f"notif_vues_{user['username']}")
    if nouvelles:
        # « reponse » et non « contestation » : l'equipe est desormais prevenue
        # aussi lorsqu'un client reconnait l'operation (section 46.4).
        quoi = "alerte" if est_client else "réponse"
        pluriel = "s" if len(nouvelles) > 1 else ""
        st.toast(f"{len(nouvelles)} nouvelle{pluriel} {quoi}{pluriel}",
                 icon=":material/notifications_active:")

    # Combien d'entrees detaillees : etendu a la demande, sans quitter la page.
    cle_etendu = f"notif_etendu_{user['username']}"
    limite = len(flux.items) if st.session_state.get(cle_etendu) else notif.PAR_PAGE
    affichees = flux.items[:limite]
    badge_cls = "sb-count" if compteur else "sb-count sb-count-zero"
    if compteur:
        st.markdown(_CLOCHE_ACTIVE, unsafe_allow_html=True)
    if affichees:
        st.markdown(_bordures_gravite(affichees), unsafe_allow_html=True)

    with st._main:
        with st.container(key="top-notif-bar"):
            with st.popover(
                f"{compteur}" if compteur else "0",
                icon=":material/notifications:",
                help=flux.titre_compteur,
            ):
                st.markdown(
                    f'<div class="top-notif-wrap">'
                    f'<div class="top-notif-head">'
                    f'<div><span class="top-notif-title">{flux.titre}</span>'
                    f'<span class="top-notif-sub">{flux.sous_titre}</span></div>'
                    f'<span class="{badge_cls}" title="{flux.titre_compteur}">{compteur}</span>'
                    f'</div></div>',
                    unsafe_allow_html=True,
                )

                if compteur:
                    with st.container(key="top-notif-markall"):
                        if st.button("Tout marquer comme lu", key="notif_mark_all_read",
                                     icon=":material/done_all:"):
                            marquer_notifications(lues=flux.cles_non_lues())
                            st.rerun()

                if affichees:
                    with st.container(key="top-notif-list"):
                        for titre_groupe, groupe in notif.grouper(affichees):
                            st.markdown(
                                f'<div class="tn-group">{titre_groupe}'
                                f'<span class="tn-group-n">{len(groupe)}</span></div>',
                                unsafe_allow_html=True,
                            )
                            for n in groupe:
                                _rendre_entree(n, flux, est_client, marquer_notifications)

                        restantes = len(flux.items) - len(affichees)
                        if restantes > 0:
                            with st.container(key="top-notif-more"):
                                if st.button(f"Voir {restantes} de plus",
                                             key="notif_voir_plus",
                                             icon=":material/expand_more:"):
                                    st.session_state[cle_etendu] = True
                                    st.rerun()
                else:
                    st.markdown(f'<div class="tn-empty">{flux.message_vide}</div>',
                                unsafe_allow_html=True)

                with st.container(key="top-notif-link"):
                    # Le libelle suit la cible : pour un client le lien mene a
                    # « Mes alertes », et annoncer « toutes les alertes »
                    # laissait croire qu'il verrait celles des autres comptes.
                    st.page_link(
                        flux.page_cible,
                        label="Voir toutes mes alertes" if est_client
                        else "Voir toutes les alertes",
                        icon=":material/arrow_forward:",
                    )


def _rendre_entree(n, flux, est_client: bool, marquer) -> None:
    """Une entree : la carte cliquable, puis sa bascule lu / non lu."""
    col_carte, col_bascule = st.columns([5, 1], vertical_alignment="center")
    with col_carte:
        enveloppe = f"notif-read-{n.alert_id}" if n.lue else f"notif-unread-{n.alert_id}"
        with st.container(key=enveloppe):
            if st.button(_libelle_notification(n, est_client),
                         key=f"notif_item_{n.alert_id}", use_container_width=True):
                marquer(lues={n.cle: n.alert_id})
                st.session_state["notif_alert_id"] = n.alert_id
                st.switch_page(flux.page_cible)
    with col_bascule:
        with st.container(key=f"notif-mark-{n.alert_id}"):
            if st.button(
                "", key=f"notif_toggle_{n.alert_id}",
                icon=":material/mark_email_unread:" if n.lue else ":material/done:",
                help="Marquer comme non lu" if n.lue else "Marquer comme lu",
                use_container_width=True,
            ):
                if n.lue:
                    marquer(non_lues=[n.cle])
                else:
                    marquer(lues={n.cle: n.alert_id})
                st.rerun()


def sidebar_nav(*_args, **_kwargs):
    from utils import auth
    from utils.data_provider import get_transactions, get_alerts

    user = auth.current_user() or {
        "username": "invite", "role": "analyst", "role_label": "Analyste fraude",
        "initials": "IN", "login_at": 0.0, "last_activity": 0.0,
    }

    df = get_transactions()
    al = get_alerts()

    # Le perimetre vient de src/api/authz.py, partage avec l'API : sans cela les
    # chiffres globaux de la sidebar auraient fuite vers le client.
    from src.api.authz import filtrer_transactions, filtrer_alertes
    from utils.data_provider import _sans_perimetre_nominatif

    df = filtrer_transactions(df, user["role"], user.get("account", ""))
    al = filtrer_alertes(al, user["role"], user.get("account", ""))

    total_tx = len(df)
    if _sans_perimetre_nominatif(user["role"]):
        # L'administrateur n'a pas de lignes nominatives : l'apercu vient des
        # agregats de /stats, les seuls chiffres dont il ait besoin.
        from utils.data_provider import get_alert_stats

        stats = get_alert_stats() or {}
        total_tx = int(stats.get("total_transactions", 0))
        nb_fraud = int(stats.get("fraud_count", 0))
        par_statut = stats.get("alerts_by_status", {}) or {}
        pending = int(par_statut.get("EN_ATTENTE", 0))
        total_al = int(stats.get("alerts_total", 0))
    elif user["role"] == "client":
        # Le client voit ses operations signalees (ses alertes) et celles encore
        # ouvertes, comme sur sa page : pas l'etiquette isFraud du jeu PaySim,
        # qui n'est pas une information dont il dispose.
        from utils.contestation import OUVERTS

        nb_fraud = len(al)
        pending = int(al["status"].isin(OUVERTS).sum()) if not al.empty else 0
    else:
        nb_fraud = int(df["isFraud"].sum())
        pending = int((al["status"] == "EN_ATTENTE").sum())
    if not _sans_perimetre_nominatif(user["role"]):
        total_al = len(al)
    fraud_pct = nb_fraud / total_tx * 100 if total_tx else 0
    pending_pct = pending / total_al * 100 if total_al else 0

    caller = os.path.basename(inspect.stack()[1].filename)
    slug = "home" if caller == "app.py" else re.sub(r"^\d+_", "", caller[:-3])
    link = 'a[data-testid="stPageLink-NavLink"]'
    active = f'section[data-testid="stSidebar"] .st-key-nav-{slug} {link}'
    badge = f'section[data-testid="stSidebar"] .st-key-nav-Alertes {link}'

    html(f"""
    <style>
    {active} {{
        background: #c9a84c !important;
        border-color: #c9a84c !important;
        border-radius: 10px !important;
        overflow: hidden;
    }}
    {active}:hover {{
        background: #b8942e !important;
        border-color: #b8942e !important;
    }}
    {active} p {{ color: #fff !important; font-weight: 700; }}
    {active}:hover p {{ color: #fff !important; }}
    {active} [data-testid="stIconMaterial"] {{ color: #fff !important; }}
    {active}:hover [data-testid="stIconMaterial"] {{ color: #fff !important; }}
    {badge}::after {{
        content: "{pending}"; margin-left: auto;
        background: #c53030; color: #fff; font-size: 10.5px; font-weight: 700;
        min-width: 22px; text-align: center; padding: 2px 7px; border-radius: 999px;
    }}
    </style>
    """)

    html(f"""
    <div class="sb-brand">
        <div class="sb-logo">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round"><path d="M5.64 18.36A9 9 0 1 1 18.36 18.36" opacity=".5"/><circle cx="18.36" cy="18.36" r="1.7" fill="#fff" stroke="none"/><path d="M15.1 8.6c0-1.5-1.4-2.3-3.1-2.3s-3.1.8-3.1 2.2c0 3 6.4 1.9 6.4 5 0 1.5-1.5 2.3-3.3 2.3s-3.2-.8-3.2-2.2" stroke-width="2.2"/></svg>
        </div>
        <div>
            <span class="sb-brand-name">Fraud<em><span class="sb-s">S</span>core</em></span>
            <span class="sb-brand-sub">Détection de fraude</span>
        </div>
    </div>
    <div class="sb-profile">
        <div class="sb-avatar">{user["initials"]}<i></i></div>
        <div class="sb-user">
            <span class="sb-user-name">{user["username"]}</span>
            <span class="sb-role"><span class="sb-badge">{user["role"].upper()}</span> {user["role_label"]}</span>
        </div>
    </div>
    """)

    def nav(key, page, label, icon):
        with st.container(key=f"nav-{key}"):
            st.page_link(page, label=label, icon=icon)

    if user["role"] == "admin":
        # L'administrateur exploite la plateforme ; il n'instruit aucun dossier
        # et n'arbitre pas la charge de la cellule. Son menu ne porte donc que
        # ce dont il a la charge.
        html('<div class="sb-section">Exploitation</div>')
        nav("home",        "app.py",                  "État de la plateforme", ":material/monitor_heart:")
        nav("Supervision", "pages/6_Supervision.py",  "Supervision",           ":material/shield_person:")
    elif user["role"] == "client":
        html('<div class="sb-section">Mon espace</div>')
        nav("home",          "app.py",                      "Mon compte",       ":material/account_balance:")
        nav("MesOperations", "pages/7_Mes_Operations.py",   "Mes opérations",   ":material/receipt_long:")
        nav("MesAlertes",    "pages/8_Mes_Alertes.py",      "Mes alertes",      ":material/notifications_active:")
    else:
        html('<div class="sb-section">Analyse</div>')
        nav("home",         "app.py",                  "Tableau de bord", ":material/space_dashboard:")
        nav("Transactions", "pages/1_Transactions.py", "Transactions",    ":material/receipt_long:")
        nav("Alertes",      "pages/2_Alertes.py",      "Alertes",         ":material/notifications_active:")

        html('<div class="sb-section">Investigation</div>')

        nav("Graphe",         "pages/3_Graphe.py",         "Graphe transactionnel", ":material/hub:")
        nav("Assistant",      "pages/4_Assistant.py",      "Assistant",             ":material/search:")
        nav("Explainability", "pages/5_Explainability.py", "Explicabilité",         ":material/psychology:")
        nav("IAMetrics",      "pages/9_IA_Metrics.py",      "IA Metrics",            ":material/monitoring:")

        if user["role"] == "responsable":
            html('<div class="sb-section">Pilotage</div>')
            nav("Pilotage", "pages/10_Pilotage.py", "Pilotage", ":material/insights:")

    html(f"""
    <div class="sb-overview">
        <div class="sb-ov-title"><span>Aperçu</span><span class="sb-ov-live"><i></i>Live</span></div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>Transactions</span><b style="color:#1a1a1a">{total_tx:,}</b></div>
            <div class="sb-ov-bar"><div style="width:100%;background:#c9a84c"></div></div>
        </div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>{"Signalées" if user["role"] == "client" else f"Fraudes · {fraud_pct:.1f}%"}</span><b style="color:#c53030">{nb_fraud}</b></div>
            <div class="sb-ov-bar"><div style="width:{max(fraud_pct, 2):.1f}%;background:#c53030"></div></div>
        </div>
        <div class="sb-ov-row">
            <div class="sb-ov-top"><span>{"Mes alertes ouvertes" if user["role"] == "client" else "Alertes en attente"}</span><b style="color:#b8942e">{pending}/{total_al}</b></div>
            <div class="sb-ov-bar"><div style="width:{pending_pct:.1f}%;background:#c9a84c"></div></div>
        </div>
    </div>
    """)

    _rendre_cloche(al, user)

    html(f"""
    <div class="sb-section">Session</div>
    <div class="sb-sess">
        <div class="sb-sess-head">
            <span class="sb-sess-user">{user["username"]}</span>
            <span class="sb-badge">{user["role"].upper()}</span>
        </div>
        <div class="sb-sess-row"><span>Connexion</span><b>{auth.fmt_time(user["login_at"])}</b></div>
        <div class="sb-sess-row"><span>Dernière activité</span><b>{auth.fmt_time(user["last_activity"])}</b></div>
    </div>
    """)

    with st.container(key="sb-logout"):
        if st.button("Se déconnecter", icon=":material/logout:", width="stretch"):
            auth.logout("Vous avez été déconnecté.")

    html("""
    <div class="sb-footer"><span><b>v1.0.0</b> · PFA 5IASD</span><span>PaySim · 2026</span></div>
    """)


# ── Plotly layout (warm theme) ──
CHART_LAYOUT = dict(
    plot_bgcolor="#ffffff",
    paper_bgcolor="#ffffff",
    font=dict(family="Inter, sans-serif", size=11, color="#6b6560"),
    margin=dict(l=8, r=8, t=40, b=8),
    xaxis=dict(showgrid=False, linecolor="#e5dfd4", tickfont=dict(size=10, color="#9a938b")),
    yaxis=dict(gridcolor="#f2ede5", linecolor="#e5dfd4", zerolinecolor="#e5dfd4",
               tickfont=dict(size=10, color="#9a938b")),
    colorway=["#c9a84c", "#1a1a1a", "#9a938b", "#c53030", "#48bb78", "#805ad5"],
    hoverlabel=dict(bgcolor="white", bordercolor="#e5dfd4", font_size=12,
                    font_family="Inter, sans-serif", font_color="#1a1a1a"),
)

_DEFAULT_LEGEND = dict(bgcolor="rgba(0,0,0,0)", borderwidth=0, font=dict(size=11, color="#6b6560"))


def cl(**overrides):
    base = dict(CHART_LAYOUT)
    base["legend"] = {**_DEFAULT_LEGEND, **overrides.pop("legend", {})}
    base.update(overrides)
    return base
