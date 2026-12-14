import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import re
import time
import unicodedata
from datetime import datetime

import networkx as nx
import pandas as pd
import streamlit as st

from utils.data_provider import get_transactions, get_alerts, model_available
from utils.style import GLOBAL_CSS, sidebar_nav, html
from utils.auth import require_auth

st.set_page_config(page_title="Analyse interactive — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="4_Assistant")
with st.sidebar:
    sidebar_nav()

html("""
<style>
[data-testid="stChatMessage"] {
    background:#fff; border:1px solid #e5dfd4; border-radius:14px;
    padding:14px 16px; margin-bottom:10px; box-shadow:0 1px 3px rgba(0,0,0,0.02);
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background:#fdf8ef; border-color:#e8d9b0; margin-left:auto; width:auto !important; max-width:80%;
}
[data-testid="stChatMessage"] h3 { font-size:16px; font-weight:700; color:#1a1a1a; padding:2px 0 6px; }
[data-testid="stChatMessage"] p, [data-testid="stChatMessage"] li { font-size:13.5px; }
.st-key-ctx_mode button { padding:4px 9px; font-size:12.5px; min-height:32px; }
.st-key-ctx_mode [data-testid="stButtonGroup"] > div { flex-wrap:nowrap; }
[data-testid="stChatMessageAvatarAssistant"] {
    background:linear-gradient(135deg,#d4b050,#9a7a1c) !important; color:#fff !important; border-radius:10px;
}
[data-testid="stChatMessageAvatarUser"] { background:#1a1a1a !important; color:#fff !important; border-radius:10px; }
[data-testid="stChatMessage"] table { font-size:12.5px; }
[data-testid="stChatMessage"] th { background:#faf7f2; }
[data-testid="stChatInput"] {
    border-radius:14px; border:1px solid #e5dfd4; background:#fff;
    box-shadow:0 4px 16px rgba(0,0,0,0.04);
}
.chat-head { display:flex; align-items:center; gap:12px; padding:2px 2px 14px;
             border-bottom:1px solid #efe9de; margin-bottom:14px; }
.chat-bot { width:40px; height:40px; border-radius:12px; display:flex; align-items:center; justify-content:center;
            background:linear-gradient(135deg,#d4b050,#9a7a1c); color:#fff; font-size:20px;
            box-shadow:0 6px 16px rgba(201,168,76,0.35); }
.chat-title { font-size:15px; font-weight:700; color:#1a1a1a; }
.chat-status { display:flex; align-items:center; gap:6px; font-size:11.5px; color:#9a938b; margin-top:2px; }
.chat-status i { width:7px; height:7px; border-radius:50%; background:#48bb78; display:inline-block; }
.demo-tag { margin-left:auto; font-size:10.5px; font-weight:600; color:#9a7a1c; background:#fdf8ef;
            border:1px solid #e8d9b0; padding:3px 10px; border-radius:999px; }
.hero { text-align:center; padding:26px 10px 18px; }
.hero-icon { width:64px; height:64px; margin:0 auto 14px; border-radius:18px; display:flex; align-items:center;
             justify-content:center; font-size:30px; color:#fff;
             background:linear-gradient(135deg,#d4b050,#9a7a1c); box-shadow:0 10px 26px rgba(201,168,76,0.3); }
.hero-title { font-size:22px; font-weight:800; color:#1a1a1a; letter-spacing:-0.3px; }
.hero-sub { font-size:13px; color:#9a938b; margin-top:6px; }
.st-key-sugg button {
    min-height:64px; justify-content:flex-start; text-align:left; border-radius:12px;
    background:#fff; border:1px solid #e5dfd4; color:#2d2a26; font-weight:500;
    transition:all .15s;
}
.st-key-sugg button:hover { border-color:#c9a84c; background:#fdf8ef; transform:translateY(-1px);
                            box-shadow:0 6px 16px rgba(201,168,76,0.12); }
.st-key-quick button { justify-content:flex-start; text-align:left; border-radius:10px; font-size:13px;
                       background:#faf7f2; border:1px solid #e5dfd4; color:#2d2a26; }
.st-key-quick button:hover { border-color:#c9a84c; background:#fdf8ef; color:#9a7a1c; }
.side-title { font-size:11px; font-weight:700; color:#9a938b; text-transform:uppercase;
              letter-spacing:1px; margin-bottom:8px; }
.ctx-card { background:#faf7f2; border:1px solid #e5dfd4; border-radius:12px; padding:12px 14px; margin-top:6px; }
.ctx-top { display:flex; align-items:center; justify-content:space-between; gap:8px; }
.ctx-id { font-family:'JetBrains Mono',monospace; font-size:13px; font-weight:700; color:#1a1a1a; }
.ctx-score { display:flex; align-items:center; gap:8px; margin:10px 0 8px; }
.ctx-bar { flex:1; height:7px; border-radius:4px; background:#e5dfd4; overflow:hidden; }
.ctx-bar div { height:100%; border-radius:4px; }
.ctx-row { display:flex; justify-content:space-between; gap:10px; font-size:12px; color:#9a938b; padding:3px 0; }
.ctx-row b { color:#2d2a26; font-weight:600; text-align:right; }
.ctx-mono { font-family:'JetBrains Mono',monospace; font-size:11px; }
.ctx-general { font-size:12.5px; color:#6b6560; line-height:1.55; }
</style>
""")

RISK_LABEL = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}
RISK_COLOR = {"ELEVE": "#e53e3e", "MODERE": "#ed8936", "FAIBLE": "#48bb78"}
STATUS_LABEL = {"EN_ATTENTE": "En attente", "EN_COURS": "En cours",
                "CONFIRME": "Confirmée", "FAUX_POSITIF": "Faux positif"}

df = get_transactions()
al = st.session_state.get("alerts")
if al is None:
    al = get_alerts()


def eur(x):
    return f"{x:,.0f} €".replace(",", " ")


def norm(text):
    return unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()


@st.cache_data
def graph_patterns(data):
    sus = data[data["risk_level"] != "FAIBLE"]
    G = nx.DiGraph()
    for r in sus.itertuples(index=False):
        if G.has_edge(r.nameOrig, r.nameDest):
            G[r.nameOrig][r.nameDest]["amount"] += r.amount
        else:
            G.add_edge(r.nameOrig, r.nameDest, amount=r.amount)
    _raw = []
    for c in nx.simple_cycles(G, length_bound=6):
        if len(c) >= 2:
            _raw.append(c)
        if len(_raw) >= 50:
            break
    cycles = sorted(_raw, key=len, reverse=True)
    fan_out = sorted(((n, G.out_degree(n)) for n in G if G.out_degree(n) >= 4), key=lambda x: -x[1])
    fan_in = sorted(((n, G.in_degree(n)) for n in G if G.in_degree(n) >= 4), key=lambda x: -x[1])
    pr = nx.pagerank(G, weight="amount") if G.number_of_edges() else {}
    return cycles, fan_out, fan_in, pr, G.number_of_nodes(), G.number_of_edges()


CYCLES, FAN_OUT, FAN_IN, PAGERANK, G_NODES, G_EDGES = graph_patterns(df)


def roles_of(acc):
    roles = []
    if any(acc in c for c in CYCLES):
        roles.append("cycle")
    if any(acc == n for n, _ in FAN_OUT):
        roles.append("dispersion (envoie vers ≥ 4 comptes)")
    if any(acc == n for n, _ in FAN_IN):
        roles.append("concentration (reçoit de ≥ 4 comptes)")
    return roles


# ── Answer engine (rule-based, computed from the data) ──
def explain_tx(tx, header):
    same_type = df[df["type"] == tx["type"]]
    pct = (same_type["amount"] < tx["amount"]).mean() * 100
    emptied = tx["oldbalanceOrg"] > 0 and tx["newbalanceOrig"] == 0
    dest_senders = df.loc[df["nameDest"] == tx["nameDest"], "nameOrig"].nunique()
    orig_count = int((df["nameOrig"] == tx["nameOrig"]).sum())
    in_cycle = any(tx["nameOrig"] in c and tx["nameDest"] in c for c in CYCLES)
    score = tx["ml_score"]

    rows, strong = [], 0

    def add(factor, obs, level):
        nonlocal strong
        label = {"fort": "Fort", "moyen": "Moyen", "faible": "Faible"}[level]
        strong += level == "fort"
        rows.append(f"| {factor} | {obs} | {label} |")

    add("Score du modèle", f"{score:.2f} (seuil élevé 0,80 · modéré 0,50)",
        "fort" if score >= 0.8 else "moyen" if score >= 0.5 else "faible")
    add("Type d'opération", tx["type"] + (" — seul type fraudé avec CASH-OUT dans PaySim"
                                          if tx["type"] in ("TRANSFER", "CASH-OUT") else ""),
        "moyen" if tx["type"] in ("TRANSFER", "CASH-OUT") else "faible")
    add("Solde émetteur", f"{eur(tx['oldbalanceOrg'])} → {eur(tx['newbalanceOrig'])}"
        + (" (compte vidé)" if emptied else ""), "fort" if emptied else "faible")
    add("Montant", f"{eur(tx['amount'])} · plus élevé que {pct:.0f} % des {tx['type']}",
        "fort" if pct >= 90 else "moyen" if pct >= 75 else "faible")
    add("Destinataire", f"reçoit de {dest_senders} émetteur(s) différent(s)",
        "fort" if dest_senders >= 4 else "moyen" if dest_senders >= 2 else "faible")
    add("Graphe", "les deux comptes font partie d'un cycle" if in_cycle else "aucun cycle détecté",
        "fort" if in_cycle else "faible")

    verdict = ("**Conclusion : profil très suspect**" if strong >= 3 else
               "**Conclusion : profil suspect, à vérifier**" if strong >= 1 else
               "**Conclusion : peu d'indices au-delà du score**")
    return "\n".join([
        header, "",
        "| Facteur | Observation | Signal |",
        "|---|---|---|",
        *rows, "",
        f"{verdict} — {strong} signal(aux) fort(s) sur 6.", "",
        "**Prochaines étapes**",
        f"1. Revoir l'historique de `{tx['nameOrig']}` ({orig_count} transaction(s) émises).",
        f"2. Lister les autres comptes qui envoient vers `{tx['nameDest']}`.",
        "3. Ouvrir la page **Graphe** et inspecter ces deux comptes.",
    ])


def explain_account(acc):
    out_tx = df[df["nameOrig"] == acc]
    in_tx = df[df["nameDest"] == acc]
    if out_tx.empty and in_tx.empty:
        return f"Je ne trouve aucun compte `{acc}` dans les données."
    allt = pd.concat([out_tx, in_tx]).sort_values("ml_score", ascending=False)
    roles = roles_of(acc)
    table = ["| Transaction | Step | Sens | Montant | Score |", "|---|---|---|---|---|"]
    for _, r in allt.head(6).iterrows():
        sens = "Sortant" if r["nameOrig"] == acc else "Entrant"
        table.append(f"| {r['id']} | {r['step']} | {sens} | {eur(r['amount'])} | {r['ml_score']:.2f} |")
    return "\n".join([
        f"### Compte `{acc}`", "",
        f"- **Volume sortant** : {eur(out_tx['amount'].sum())} ({len(out_tx)} transaction(s))",
        f"- **Volume entrant** : {eur(in_tx['amount'].sum())} ({len(in_tx)} transaction(s))",
        f"- **Contreparties** : {len(set(out_tx['nameDest']) | set(in_tx['nameOrig']))}",
        f"- **Score max** : {allt['ml_score'].max():.2f}",
        f"- **Schémas détectés** : {', '.join(roles) if roles else 'aucun'}",
        f"- **PageRank (réseau suspect)** : {PAGERANK.get(acc, 0):.3f}", "",
        "**Transactions les plus risquées**", "", *table,
    ])


def answer_stats():
    fp = (al["status"] == "FAUX_POSITIF").mean() * 100
    return "\n".join([
        "### Synthèse de la session", "",
        "| Indicateur | Valeur |", "|---|---|",
        f"| Transactions analysées | **{len(df):,}** |".replace(",", " "),
        f"| Fraudes étiquetées | **{int(df['isFraud'].sum())}** ({df['isFraud'].mean() * 100:.2f} %) |",
        f"| Alertes | **{len(al)}** dont {int((al['risk_level'] == 'ELEVE').sum())} élevées |",
        f"| En attente de traitement | **{int((al['status'] == 'EN_ATTENTE').sum())}** |",
        f"| Montant des alertes | **{al['amount'].sum() / 1e6:.2f} M€** |",
        f"| Faux positifs | {fp:.1f} % des alertes |",
        "", "Demandez *« fraude par type »* pour le détail par type d'opération.",
    ])


def answer_by_type():
    g = df.groupby("type").agg(n=("id", "count"), fraudes=("isFraud", "sum"),
                               score=("ml_score", "mean"), montant=("amount", "sum"))
    g = g.sort_values("fraudes", ascending=False)
    lines = ["### Fraude par type d'opération", "",
             "| Type | Transactions | Fraudes | Taux | Score moyen |", "|---|---|---|---|---|"]
    for t, r in g.iterrows():
        lines.append(f"| {t} | {int(r['n'])} | {int(r['fraudes'])} | {r['fraudes'] / r['n'] * 100:.1f} % "
                     f"| {r['score']:.2f} |")
    lines += ["", "Comme dans PaySim, les fraudes se concentrent sur **TRANSFER** et **CASH-OUT** : "
                  "le fraudeur transfère l'argent d'un compte pris en main, puis le retire."]
    return "\n".join(lines)


def answer_top():
    top = al[al["status"].isin(["EN_ATTENTE", "EN_COURS"])].sort_values("ml_score", ascending=False).head(8)
    lines = ["### Alertes prioritaires (non traitées)", "",
             "| Alerte | Type | Montant | Score | Statut |", "|---|---|---|---|---|"]
    for _, r in top.iterrows():
        lines.append(f"| {r['alert_id']} | {r['type']} | {eur(r['amount'])} | **{r['ml_score']:.2f}** "
                     f"| {STATUS_LABEL[r['status']]} |")
    lines += ["", "Choisissez une alerte dans le panneau **Contexte** puis demandez *« pourquoi ? »* "
                  "pour l'explication détaillée."]
    return "\n".join(lines)


def answer_graph():
    def s(a):
        return a[:1] + "…" + a[-4:]
    lines = ["### Schemas detectes dans le reseau suspect", "",
             f"Reseau des flux moderes et eleves : **{G_NODES}** comptes, **{G_EDGES}** liens.", "",
             f"**Cycles ({len(CYCLES)})** — l'argent revient a son point de depart"]
    lines += [f"- {' → '.join(s(n) for n in c + [c[0]])}" for c in CYCLES[:4]] or ["- aucun"]
    lines += ["", f"**Dispersion ({len(FAN_OUT)})** — un compte alimente plusieurs mules"]
    lines += [f"- `{n}` → {d} comptes" for n, d in FAN_OUT[:4]] or ["- aucun"]
    lines += ["", f"**Concentration ({len(FAN_IN)})** — plusieurs comptes vers un collecteur"]
    lines += [f"- {d} comptes → `{n}`" for n, d in FAN_IN[:4]] or ["- aucun"]
    if PAGERANK:
        top = sorted(PAGERANK.items(), key=lambda x: -x[1])[:3]
        lines += ["", "**Comptes centraux (PageRank)** : " + ", ".join(f"`{n}` ({v:.3f})" for n, v in top)]
    lines += ["", "Ouvrez la page **Graphe** pour les visualiser, ou tapez un numéro de compte pour l'analyser."]
    return "\n".join(lines)


def answer_actions():
    pending = al[al["status"] == "EN_ATTENTE"].sort_values("ml_score", ascending=False)
    top3 = ", ".join(f"**{r['alert_id']}** ({r['ml_score']:.2f})" for _, r in pending.head(3).iterrows())
    emptied = df[(df["type"].isin(["TRANSFER", "CASH-OUT"])) & (df["oldbalanceOrg"] > 0)
                 & (df["newbalanceOrig"] == 0) & (df["ml_score"] >= 0.5)]
    return "\n".join([
        "### Plan d'action recommandé", "",
        f"1. **Traiter les {len(pending)} alertes en attente**, en commençant par {top3}.",
        f"2. **Vérifier les {len(emptied)} TRANSFER / CASH-OUT** qui vident le compte émetteur (score ≥ 0,50).",
        f"3. **Investiguer les {len(CYCLES)} cycle(s)** et les {len(FAN_OUT)} compte(s) en dispersion "
        "dans la page Graphe.",
        "4. **Mettre à jour le statut** de chaque alerte traitée (confirmée ou faux positif) "
        "pour réentraîner le modèle.",
    ])


def answer_paysim():
    return "\n".join([
        "### Jeu de données PaySim", "",
        "- Simulateur de transactions mobile money calibré sur des données réelles d'un opérateur africain",
        "- **6 362 620** transactions sur **744 steps** (1 step = 1 heure, soit 31 jours)",
        "- **8 213** fraudes étiquetées (**0,13 %**), uniquement en TRANSFER et CASH-OUT",
        "- Colonnes : step, type, amount, nameOrig, nameDest, 4 soldes, isFraud, isFlaggedFraud", "",
        "**Défi principal** : le déséquilibre des classes. On privilégie donc la précision, le rappel, "
        "le F1 et l'AUC-PR plutôt que l'exactitude.", "",
        f"*Le tableau de bord utilise {'un échantillon de données réelles scorées par XGBoost' if model_available() else 'un échantillon simulé'}"
        f" ({len(df)} transactions).*",
    ])


def answer_help():
    return "\n".join([
        "Requetes disponibles :", "",
        "| Requete | Description |",
        "|---|---|",
        "| **Synthese** | Indicateurs cles de la session |",
        "| **Repartition par type** | Volume et fraude par type d'operation |",
        "| **Alertes prioritaires** | Alertes non traitees par score decroissant |",
        "| **Schemas du graphe** | Cycles, dispersion, concentration |",
        "| **Plan d'action** | Actions recommandees par priorite |",
        "| **Numero de compte** (ex. `C1234567890`) | Profil complet du compte |",
        "| **Pourquoi ?** (avec contexte) | Analyse des facteurs de risque |",
    ])


def respond(question, mode, ctx):
    q = norm(question)
    acc = re.search(r"\b[cm]\d{6,}\b", q)
    if acc:
        return explain_account(acc.group(0).upper())
    has = lambda *words: any(w in q for w in words)  # noqa: E731

    if mode in ("Alerte", "Transaction") and ctx is not None and has(
            "pourquoi", "explique", "raison", "suspect", "detail", "analyse", "facteur", "risque"):
        tx = df[df["id"] == ctx["tx_id"]].iloc[0]
        title = f"### Pourquoi l'alerte {ctx['alert_id']} ?" if mode == "Alerte" else \
                f"### Analyse de la transaction {ctx['tx_id']}"
        return explain_tx(tx, title)
    if mode == "Compte" and ctx is not None and has("analyse", "compte", "profil", "detail", "suspect", "pourquoi"):
        return explain_account(ctx["account"])
    if has("prioritaire", "urgent", "top", "critique", "plus risque"):
        return answer_top()
    if has("type", "transfer", "cash"):
        return answer_by_type()
    if has("combien", "statist", "resume", "synthese", "chiffre", "kpi", "bilan"):
        return answer_stats()
    if has("graphe", "reseau", "cycle", "mule", "blanchi", "schema", "pattern", "collecteur"):
        return answer_graph()
    if has("faire", "action", "recommand", "priorit", "suivant", "plan"):
        return answer_actions()
    if has("paysim", "dataset", "donnees", "jeu de"):
        return answer_paysim()
    if has("aide", "help", "peux", "capable", "quoi"):
        return answer_help()
    if has("bonjour", "salut", "hello", "bonsoir"):
        return "Bienvenue dans l'assistant d'analyse FraudScore.\n\n" + answer_help()
    if mode != "Général" and ctx is not None:
        return respond("pourquoi", mode, ctx)
    return "Je n'ai pas compris la question.\n\n" + answer_help()


def stream(text):
    for tok in re.split(r"(\s+)", text):
        yield tok
        if tok.strip():
            time.sleep(0.008)


# ── State ──
if "chat" not in st.session_state:
    st.session_state.chat = []

# ── Page header ──
html("""
<div class="page-title">Assistant · Que voulez-vous investiguer ?</div>
<div class="page-sub">Interrogation contextuelle des transactions, alertes et schemas detectes</div>
""")

c_chat, c_side = st.columns([2.3, 1.1], gap="medium")

# ── Context panel (right) ──
with c_side:
    with st.container(border=True):
        html('<div class="side-title">Contexte d\'analyse</div>')
        mode = st.segmented_control("Contexte", ["Général", "Alerte", "Transaction", "Compte"],
                                    default="Général", key="ctx_mode", label_visibility="collapsed") or "Général"
        ctx = None
        if mode == "Alerte":
            opts = al.sort_values("ml_score", ascending=False)
            aid = st.selectbox("Alerte", opts["alert_id"], label_visibility="collapsed",
                               format_func=lambda a: f"{a} · score {opts.set_index('alert_id').loc[a, 'ml_score']:.2f}")
            r = al[al["alert_id"] == aid].iloc[0]
            ctx = {"alert_id": aid, "tx_id": r["tx_id"], "label": aid}
            sub, score, risk = STATUS_LABEL[r["status"]], r["ml_score"], r["risk_level"]
            card_rows = [("Transaction", r["tx_id"]), ("Type", r["type"]), ("Montant", eur(r["amount"])),
                         ("Émetteur", r["nameOrig"]), ("Destinataire", r["nameDest"]), ("Statut", sub)]
        elif mode == "Transaction":
            opts = df[df["risk_level"] != "FAIBLE"].sort_values("ml_score", ascending=False)
            tid = st.selectbox("Transaction", opts["id"], label_visibility="collapsed",
                               format_func=lambda t: f"{t} · score {opts.set_index('id').loc[t, 'ml_score']:.2f}")
            r = df[df["id"] == tid].iloc[0]
            ctx = {"alert_id": None, "tx_id": tid, "label": tid}
            score, risk = r["ml_score"], r["risk_level"]
            card_rows = [("Step", str(r["step"])), ("Type", r["type"]), ("Montant", eur(r["amount"])),
                         ("Émetteur", r["nameOrig"]), ("Destinataire", r["nameDest"]),
                         ("Fraude étiquetée", "Oui" if r["isFraud"] else "Non")]
        elif mode == "Compte":
            acc_scores = pd.concat([df[["nameOrig", "ml_score"]].rename(columns={"nameOrig": "acc"}),
                                    df[["nameDest", "ml_score"]].rename(columns={"nameDest": "acc"})])
            ranked = acc_scores.groupby("acc")["ml_score"].max().sort_values(ascending=False)
            acc = st.selectbox("Compte", ranked.index, label_visibility="collapsed",
                               format_func=lambda a: f"{a} · max {ranked[a]:.2f}")
            ctx = {"account": acc, "label": acc}
            score = ranked[acc]
            risk = "ELEVE" if score >= 0.8 else "MODERE" if score >= 0.5 else "FAIBLE"
            n_out = int((df["nameOrig"] == acc).sum())
            n_in = int((df["nameDest"] == acc).sum())
            card_rows = [("Émises", str(n_out)), ("Reçues", str(n_in)),
                         ("Schémas", ", ".join(x.split(" (")[0] for x in roles_of(acc)) or "aucun")]

        if ctx is None:
            html(f"""
            <div class="ctx-card ctx-general">
              Les réponses portent sur l'ensemble des données :<br>
              <b>{len(df)}</b> transactions · <b>{len(al)}</b> alertes · <b>{len(CYCLES)}</b> cycles détectés.<br><br>
              Choisissez <b>Alerte</b>, <b>Transaction</b> ou <b>Compte</b> pour obtenir une explication ciblée.
            </div>
            """)
        else:
            rows_html = "".join(
                f'<div class="ctx-row"><span>{k}</span><b class="{"ctx-mono" if v[:1] in "CM" and v[1:2].isdigit() else ""}">{v}</b></div>'
                for k, v in card_rows
            )
            html(f"""
            <div class="ctx-card">
              <div class="ctx-top"><span class="ctx-id">{ctx['label']}</span>
                <span class="badge badge-{risk.lower()}">{RISK_LABEL[risk]}</span></div>
              <div class="ctx-score"><div class="ctx-bar"><div style="width:{score * 100:.0f}%;background:{RISK_COLOR[risk]}"></div></div>
                <b style="color:{RISK_COLOR[risk]};font-size:13px">{score:.2f}</b></div>
              {rows_html}
            </div>
            """)

    with st.container(border=True, key="quick"):
        html('<div class="side-title">Questions rapides</div>')
        quick = {
            "Général": ["Alertes prioritaires", "Schemas du graphe", "Repartition par type"],
            "Alerte": ["Facteurs de risque de cette alerte", "Actions recommandees"],
            "Transaction": ["Facteurs de risque", "Schemas du graphe"],
            "Compte": ["Profil de ce compte", "Schemas du graphe"],
        }[mode]
        for i, text in enumerate(quick):
            if st.button(text, key=f"quick_{mode}_{i}", use_container_width=True, icon=":material/search:"):
                st.session_state.pending = text
                st.rerun()

    if st.button("Reinitialiser la session", icon=":material/refresh:", use_container_width=True,
                 disabled=not st.session_state.chat):
        st.session_state.chat = []
        st.rerun()

# ── Chat (left) ──
with c_chat:
    with st.container(border=True):
        html(f"""
        <div class="chat-head">
          <div class="chat-bot">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2"
                 stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 2.5l7.5 3.2v5.6c0 4.7-3.2 8.6-7.5 10.2-4.3-1.6-7.5-5.5-7.5-10.2V5.7z"/>
              <path d="M8.8 12.2l2.3 2.3 4.3-4.6"/>
            </svg>
          </div>
          <div><div class="chat-title">FraudScore — Analyse interactive</div>
               <div class="chat-status"><i></i>Actif &middot; analyse basee sur les donnees chargees</div></div>
          <span class="demo-tag">{"XGBoost · donnees reelles" if model_available() else "Mode demonstration"}</span>
        </div>
        """)

        hero_slot = st.empty()
        if not st.session_state.chat:
            with hero_slot.container():
                html("""
                <div class="hero">
                  <div class="hero-icon">
                    <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"
                         stroke-linecap="round" stroke-linejoin="round">
                      <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
                    </svg>
                  </div>
                  <div class="hero-title">Console d'investigation</div>
                  <div class="hero-sub">Selectionnez une requete ou saisissez votre question ci-dessous</div>
                </div>
                """)
                suggestions = [
                    ("", "Synthese des donnees"), ("", "Alertes prioritaires"),
                    ("", "Schemas du graphe"), ("", "Repartition par type"),
                    ("", "Plan d'action"), ("", "Informations PaySim"),
                ]
                with st.container(key="sugg"):
                    cols = st.columns(3)
                    for i, (_icon, text) in enumerate(suggestions):
                        if cols[i % 3].button(text, key=f"sugg_{i}", use_container_width=True):
                            st.session_state.pending = text
                            st.rerun()

        for msg in st.session_state.chat:
            with st.chat_message(msg["role"]):
                if msg.get("ctx"):
                    st.caption(f"Contexte : {msg['ctx']}")
                st.markdown(msg["text"])
                st.caption(msg["time"])

        # Placeholder above the input so a new exchange appears in reading order
        live = st.container()
        prompt = st.chat_input("Saisir une requete (ex. numero de compte, « pourquoi ? », « synthese »)")
        prompt = prompt or st.session_state.pop("pending", None)

        if prompt:
            hero_slot.empty()
            now = datetime.now().strftime("%H:%M")
            ctx_label = ctx["label"] if ctx else None
            st.session_state.chat.append({"role": "user", "text": prompt, "time": now, "ctx": ctx_label})
            with live:
                with st.chat_message("user"):
                    if ctx_label:
                        st.caption(f"Contexte : {ctx_label}")
                    st.markdown(prompt)
                    st.caption(now)
                reply = respond(prompt, mode, ctx)
                with st.chat_message("assistant"):
                    st.write_stream(stream(reply))
                    st.caption(now)
            st.session_state.chat.append({"role": "assistant", "text": reply, "time": now})
