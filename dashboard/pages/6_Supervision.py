import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.data_provider import get_transactions, get_alerts
from utils.style import GLOBAL_CSS, CHART_LAYOUT, sidebar_nav, html
from utils.auth import require_auth, fmt_time, ROLE_LABELS

st.set_page_config(
    page_title="Supervision — FraudScore", layout="wide", initial_sidebar_state="expanded"
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth(page="6_Supervision")

from src.api import security as sec  # noqa: E402  (apres le controle de role)

with st.sidebar:
    sidebar_nav()

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
_MODELS_DIR = os.path.join(_ROOT, "models")


def _load_json(name):
    path = os.path.join(_MODELS_DIR, name)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def _table(rows, columns=None):
    st.dataframe(pd.DataFrame(rows, columns=columns), width="stretch", hide_index=True)


html('<div class="page-title">Supervision · Securite et pilotage</div>')
html(
    '<div class="page-sub">Sessions, comptes, charge des analystes et modele en '
    "production — acces reserve aux administrateurs</div>"
)

sessions = sec.all_sessions()
now = time.time()
verrous_ip = sec.locked_ips()
verrous_compte = sec.locked_accounts()
best = _load_json("best_model.json") or {}
al = get_alerts()

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Sessions actives", len(sessions))
k2.metric("Verrouillages", len(verrous_ip) + len(verrous_compte))
k3.metric("Jetons revoques", sec.count_revoked())
k4.metric("Comptes", len(sec._USERS))
k5.metric("Alertes a traiter", int((al["status"] == "EN_ATTENTE").sum()))

tab_sec, tab_users, tab_audit, tab_team, tab_model, tab_sys = st.tabs(
    ["Securite", "Comptes", "Audit", "Equipe", "Modele", "Systeme"]
)

# ══ Securite ════════════════════════════════════════════════
with tab_sec:
    left, right = st.columns([1.15, 1])

    with left:
        st.subheader("Sessions actives")
        if not sessions:
            st.caption("Aucune session ouverte.")
        else:
            _table([
                {
                    "Utilisateur": s["user_id"],
                    "IP": s["ip"],
                    "Ouverte": fmt_time(s["created_at"]),
                    "Inactive depuis": f"{int(now - s['last_activity']) // 60} min",
                    "Expire dans":
                        f"{int(sec.SESSION_IDLE_TIMEOUT - (now - s['last_activity'])) // 60} min",
                }
                for s in sessions
            ])

        if st.button("Purger les sessions expirees", icon=":material/mop:"):
            st.success(f"{sec.cleanup_expired_sessions()} session(s) supprimee(s).")

        if verrous_ip or verrous_compte:
            st.subheader("Verrouillages en cours")
            # Les cles sont stockees hachees : on n'affiche qu'un prefixe.
            _table([{"Portee": portee, "Cle (empreinte)": cle[:16] + "...",
                     "Tentatives": n}
                    for portee, liste in [("IP", verrous_ip), ("Compte", verrous_compte)]
                    for cle, n in liste])
            st.caption(
                "Les identifiants sont haches : le verrou se leve de lui-meme "
                f"apres {sec.LOGIN_LOCKOUT_SECONDS // 60} minutes."
            )

        if st.button("Purger les enregistrements perimes", icon=":material/mop:"):
            r = sec.purge_security_stores()
            st.success(f"Purge : {r['tentatives']} tentative(s), "
                       f"{r['jetons_revoques']} jeton(s), {r['sessions']} session(s).")

    with right:
        st.subheader("Politique de securite")
        _table(
            [
                ("Jeton d'acces", f"{sec.ACCESS_TOKEN_EXPIRE_MINUTES} min"),
                ("Jeton de rafraichissement", f"{sec.REFRESH_TOKEN_EXPIRE_MINUTES // 60} h"),
                ("Session inactive", f"{sec.SESSION_IDLE_TIMEOUT // 60} min"),
                ("Session absolue", f"{sec.SESSION_ABSOLUTE_TIMEOUT // 3600} h"),
                ("Tentatives avant blocage", str(sec.MAX_LOGIN_ATTEMPTS)),
                ("Limite de debit", f"{sec.RATE_LIMIT_REQUESTS} req / {sec.RATE_LIMIT_WINDOW} s"),
            ],
            columns=["Parametre", "Valeur"],
        )

        st.subheader("En-tetes de securite")
        _table([{"En-tete": k, "Valeur": v} for k, v in sec.SECURITY_HEADERS.items()])

# ══ Comptes ═════════════════════════════════════════════════
with tab_users:
    st.subheader("Comptes declares")
    _table([
        {
            "Utilisateur": name,
            "Role": ROLE_LABELS.get(u["role"], u["role"]),
            "Compte rattache": u.get("account", "—"),
            "Actif": "oui" if u.get("active") else "non",
            "Sessions ouvertes": sum(1 for s in sessions if s["user_id"] == name),
        }
        for name, u in sec._USERS.items()
    ])

    st.subheader("Administration d'un compte")
    target = st.selectbox("Compte", list(sec._USERS))
    entry = sec._USERS[target]
    is_self = target == user["username"]

    c1, c2 = st.columns(2)
    with c1:
        new_role = st.selectbox(
            "Role", ["admin", "analyst", "client"],
            index=["admin", "analyst", "client"].index(entry["role"]),
            disabled=is_self,
        )
        if st.button("Appliquer le role", disabled=is_self, icon=":material/badge:"):
            sec.set_user_role(target, new_role)
            sec.audit("changement_role", acteur=user["username"], cible=target,
                      details={"nouveau_role": new_role})
            st.success(f"{target} est desormais {new_role}.")

        label = "Desactiver" if entry.get("active") else "Reactiver"
        if st.button(f"{label} le compte", disabled=is_self, icon=":material/block:"):
            sec.set_user_active(target, not entry.get("active"))
            sec.audit("activation_compte", acteur=user["username"], cible=target,
                      details={"actif": not entry.get("active")})
            sec.destroy_sessions_of(target)
            st.rerun()

    with c2:
        pwd = st.text_input("Nouveau mot de passe", type="password")
        if st.button("Reinitialiser le mot de passe", icon=":material/key:"):
            if len(pwd) < 12:
                st.error("12 caracteres minimum.", icon=":material/error:")
            else:
                sec.set_user_password(target, pwd)
                sec.audit("reinitialisation_mdp", acteur=user["username"], cible=target)
                sec.destroy_sessions_of(target)
                st.success(f"Mot de passe de {target} reinitialise, ses sessions fermees.")

    if is_self:
        st.caption(
            "Vous ne pouvez ni changer votre propre role ni desactiver votre compte : "
            "cela retirerait le dernier acces administrateur."
        )

# ══ Audit ═══════════════════════════════════════════════════
with tab_audit:
    st.subheader("Journal des actions sensibles")

    integrite = sec.verifier_integrite_audit()
    if integrite["intacte"]:
        st.success(
            f"Journal scelle et verifie : {integrite['entrees']} entrees, "
            "chainage intact.", icon=":material/verified:")
    else:
        st.error(
            f"Chainage rompu a l'entree {integrite['rupture']} "
            f"({integrite['motif']}). Le journal a ete altere.",
            icon=":material/gpp_bad:")

    st.caption(
        "Persiste en base : connexions, echecs, deconnexions et actions "
        "d'administration survivent au redemarrage."
    )
    actions = sec.audit_actions()
    choix = st.selectbox("Action", ["Toutes"] + actions)
    entrees = sec.audit_entries(200, None if choix == "Toutes" else choix)
    if not entrees:
        st.info("Aucune entree pour l'instant.", icon=":material/info:")
    else:
        _table([
            {
                "Horodatage": fmt_time(e["instant"]),
                "Action": e["action"],
                "Acteur": e["acteur"] or "—",
                "Cible": e["cible"] or "—",
                "IP": e["ip"] or "—",
                "Details": e["details"] or "",
            }
            for e in entrees
        ])

# ══ Equipe ══════════════════════════════════════════════════
with tab_team:
    st.subheader("Charge par analyste")
    load = al.groupby("analyst")["status"].value_counts().unstack(fill_value=0)
    order = [c for c in ["EN_ATTENTE", "EN_COURS", "CONFIRME", "FAUX_POSITIF"] if c in load]
    load = load[order]

    colors = {"EN_ATTENTE": "#c9a84c", "EN_COURS": "#9a938b",
              "CONFIRME": "#c53030", "FAUX_POSITIF": "#48bb78"}
    fig = go.Figure()
    for status in order:
        fig.add_bar(
            x=load.index, y=load[status], name=status.replace("_", " ").capitalize(),
            marker_color=colors[status],
        )
    fig.update_layout(**CHART_LAYOUT, barmode="stack", height=320,
                      title="Alertes par analyste et par statut")
    st.plotly_chart(fig, width="stretch")

    treated = load.drop(columns=["EN_ATTENTE"], errors="ignore").sum(axis=1)
    st.subheader("Avancement")
    _table([
        {
            "Analyste": a,
            "Total": int(load.loc[a].sum()),
            "A traiter": int(load.loc[a].get("EN_ATTENTE", 0)),
            "Traitees": int(treated[a]),
            "Taux de traitement": f"{treated[a] / load.loc[a].sum() * 100:.0f} %",
            "Faux positifs": f"{load.loc[a].get('FAUX_POSITIF', 0) / max(treated[a], 1) * 100:.0f} %",
        }
        for a in load.index
    ])

# ══ Modele ══════════════════════════════════════════════════
with tab_model:
    if not best:
        st.warning(
            "Aucun modele entraine dans models/. Lancez src/train_pipeline.py.",
            icon=":material/warning:",
        )
    else:
        m = st.columns(5)
        m[0].metric("Algorithme", best.get("model", "?"))
        m[1].metric("AUC-PR", f"{best.get('auc_pr', 0):.3f}")
        m[2].metric("AUC-ROC", f"{best.get('auc_roc', 0):.3f}")
        m[3].metric("F1", f"{best.get('f1', 0):.3f}")
        m[4].metric("Seuil", f"{best.get('threshold', 0):.3f}")

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Matrice de confusion (test)")
            _table(
                [
                    ("Fraude", best.get("tp", 0), best.get("fn", 0)),
                    ("Legitime", best.get("fp", 0), best.get("tn", 0)),
                ],
                columns=["Reel", "Predit fraude", "Predit legitime"],
            )
            if best.get("fp") == 0 and best.get("fn") == 0:
                st.error(
                    "Zero faux positif et zero faux negatif, avec toutes les metriques "
                    "a 1.000 : sur de la detection de fraude, un tel resultat signale "
                    "presque toujours une fuite de donnees dans les variables. "
                    "A verifier avant toute mise en production.",
                    icon=":material/warning:",
                )

        with c2:
            shap = _load_json("shap_summary.json")
            if shap:
                st.subheader("Variables les plus influentes")
                feats = sorted(
                    shap["features"], key=lambda f: f["mean_abs_shap"], reverse=True
                )[:8]
                _table([
                    {"Variable": f["feature"], "SHAP moyen": f"{f['mean_abs_shap']:.4f}"}
                    for f in feats
                ])

        mc = os.path.join(_MODELS_DIR, "model_comparison.csv")
        if os.path.exists(mc):
            st.subheader("Modeles candidats")
            st.dataframe(pd.read_csv(mc), width="stretch", hide_index=True)

        cv = _load_json("cv_results.json")
        if cv and cv.get("folds"):
            st.subheader(f"Validation croisee · {cv.get('n_folds', '?')} plis")
            _table([
                {
                    "Pli": f["fold"],
                    "Train": f"{f['train_size']:,}",
                    "Test": f"{f['test_size']:,}",
                    "Fraude test": f"{f['test_fraud_pct']:.3f} %",
                    "AUC-PR": f"{f['auc_pr']:.3f}",
                    "F1": f"{f['f1']:.3f}",
                    "Duree": f"{f['time_s']:.1f} s",
                }
                for f in cv["folds"]
            ])

# ══ Systeme ═════════════════════════════════════════════════
with tab_sys:
    st.subheader("Donnees et artefacts")
    paths = [
        ("Base d'alertes", os.path.join(_ROOT, "data", "alerts.db")),
        ("Modele entraine", os.path.join(_MODELS_DIR, "best_model.joblib")),
        ("Valeurs SHAP", os.path.join(_MODELS_DIR, "shap_values.npy")),
        ("Comparaison modeles", os.path.join(_MODELS_DIR, "model_comparison.csv")),
    ]
    _table([
        {
            "Artefact": label,
            "Present": "oui" if os.path.exists(p) else "non",
            "Taille": f"{os.path.getsize(p) / 1024:.0f} Ko" if os.path.exists(p) else "—",
            "Derniere ecriture":
                fmt_time(os.path.getmtime(p)) if os.path.exists(p) else "—",
        }
        for label, p in paths
    ])

    df = get_transactions()
    st.subheader("Volumetrie")
    _table(
        [
            ("Transactions chargees", f"{len(df):,}"),
            ("Fraudes etiquetees", f"{int(df['isFraud'].sum()):,}"),
            ("Alertes en base", f"{len(al):,}"),
            ("Variables du modele", str(len(_load_json("feature_names.json") or []))),
        ],
        columns=["Indicateur", "Valeur"],
    )

st.info(
    "Sessions, verrouillages, jetons revoques et comptes sont stockes en memoire du "
    "processus : toute modification faite ici repart a zero au redemarrage et n'est "
    "pas partagee entre plusieurs instances. Aucun journal d'audit n'est persiste.",
    icon=":material/info:",
)
