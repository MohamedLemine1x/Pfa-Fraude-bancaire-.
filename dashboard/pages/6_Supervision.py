import sys, os, json, time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pandas as pd
import streamlit as st

from utils.data_provider import get_alert_stats
from utils.style import GLOBAL_CSS, sidebar_nav, html
from utils.auth import require_auth, fmt_time, ROLE_LABELS
from utils import ml_metrics as _ML

st.set_page_config(
    page_title="Supervision — FraudScore", layout="wide", initial_sidebar_state="expanded"
)
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

user = require_auth(page="6_Supervision")

from src.api import security as sec  # noqa: E402  (apres le controle de role)
from src.api.authz import ROLES  # noqa: E402
from src.api.reset_mdp import valider_mot_de_passe  # noqa: E402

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


html('<div class="page-title">Supervision · Securite de la plateforme</div>')
html(
    '<div class="page-sub">Sessions, comptes, journal d\'audit et sante technique '
    "— acces reserve aux administrateurs</div>"
)

sessions = sec.all_sessions()
now = time.time()
verrous_ip = sec.locked_ips()
verrous_compte = sec.locked_accounts()
# Agregats et non lignes nominatives : l'administrateur n'a plus de perimetre
# d'instruction, /stats est la seule source de volumetrie qui lui reste ouverte.
_stats = get_alert_stats() or {}
_par_statut = _stats.get("alerts_by_status", {}) or {}

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Sessions actives", len(sessions))
k2.metric("Verrouillages", len(verrous_ip) + len(verrous_compte))
k3.metric("Jetons revoques", sec.count_revoked())
k4.metric("Comptes", len(sec._USERS))
k5.metric("Alertes a traiter", int(_par_statut.get("EN_ATTENTE", 0)))

# L'ecran est recentre sur la securite technique, qui releve de l'administrateur.
# La charge de l'equipe est passee a l'ecran Pilotage (role responsable), et les
# metriques du modele etaient redondantes avec l'ecran IA Metrics.
tab_sec, tab_users, tab_audit, tab_sys = st.tabs(
    ["Securite", "Comptes", "Audit", "Systeme"]
)

html(
    '<div class="pil-note">La charge des analystes releve de l\'ecran <b>Pilotage</b> '
    "(role responsable) et les metriques des modeles de l'ecran <b>IA Metrics</b> : "
    "ni l'un ni l'autre n'est accessible a l'administrateur, qui exploite la "
    "plateforme sans instruire de dossier.</div>"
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
        # La valeur brute d'une CSP tient sur neuf directives : affichee telle
        # quelle dans une cellule, elle ne disait rien a qui la lit. On montre
        # ce que chaque en-tete empeche ; les valeurs restent dans le depliant.
        protections = []
        for entete, valeur in sec.SECURITY_HEADERS.items():
            role = sec.SECURITY_HEADERS_ROLE.get(entete, "")
            if role and role not in protections:
                protections.append(role)
        if sec.IS_PRODUCTION:
            protections.append("Impose HTTPS pendant un an (HSTS)")

        html('<div class="sec-entetes">'
             + "".join(f'<div class="sec-entete">{t}</div>' for t in protections)
             + "</div>")
        if not sec.IS_PRODUCTION:
            html('<div class="pil-note">HSTS n\'est pose qu\'en production : '
                 "l'imposer en developpement rendrait le site inaccessible en "
                 "HTTP sur cette machine.</div>")

        with st.expander(f"Valeurs brutes des {len(sec.SECURITY_HEADERS)} en-tetes"):
            _table([{"En-tete": k, "Valeur": v} for k, v in sec.SECURITY_HEADERS.items()],
                   columns=["En-tete", "Valeur"])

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
        # La liste vient de src/api/authz.py : ecrite a la main, elle etait
        # restee a trois roles, et choisir le compte `responsable` plantait la
        # page faute de trouver son role dans la liste. `authz.ROLES` est la
        # declaration partagee avec l'API ; `ROLE_LABELS` n'est qu'un
        # dictionnaire d'affichage, et pourrait en diverger.
        roles = list(ROLES)
        actuel = entry["role"] if entry["role"] in roles else roles[0]
        new_role = st.selectbox(
            "Role", roles, index=roles.index(actuel),
            format_func=lambda r: ROLE_LABELS.get(r, r),
            disabled=is_self,
        )
        if st.button("Appliquer le role", disabled=is_self, icon=":material/badge:"):
            sec.set_user_role(target, new_role)
            sec.audit("changement_role", acteur=user["username"], cible=target,
                      details={"nouveau_role": new_role})
            # Le role voyage dans le jeton : sans fermer ses sessions, l'interesse
            # conserverait ses anciens droits jusqu'a expiration du jeton d'acces.
            fermees = sec.destroy_sessions_of(target)
            st.success(f"{target} est desormais {ROLE_LABELS.get(new_role, new_role)}"
                       f" — {fermees} session(s) fermee(s).")
            st.rerun()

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
            # Meme politique que la reinitialisation par code : une seule regle
            # pour les deux ecrans. Le minimum etait recopie ici, et le maximum
            # manquait — un mot de passe de plus de 72 octets faisait echouer le
            # hachage et affichait une trace a la place d'un message.
            motif = valider_mot_de_passe(pwd)
            if motif:
                st.error(motif, icon=":material/error:")
            else:
                sec.set_user_password(target, pwd)
                sec.audit("reinitialisation_mdp", acteur=user["username"], cible=target)
                sec.destroy_sessions_of(target)
                st.success(f"Mot de passe de {target} reinitialise, ses sessions fermees.")
                st.warning(
                    f"`.env` n'est pas mis a jour : `FRAUDSCORE_PWD_{target.upper()}` "
                    "contient toujours l'ancien mot de passe. Les tests et la "
                    "procedure de demonstration s'y referent et echoueront tant "
                    "que les deux ne concordent pas.",
                    icon=":material/warning:",
                )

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

# ══ Systeme ═════════════════════════════════════════════════
with tab_sys:
    st.subheader("Donnees et artefacts")
    paths = [
        ("Base d'alertes", os.path.join(_ROOT, "data", "alerts.db")),
        ("Modele entraine", os.path.join(_MODELS_DIR, "best_model.joblib")),
        ("Valeurs SHAP", os.path.join(_MODELS_DIR, "shap_values.npy")),
        # Le chemin vient de ml_metrics, seul module a connaitre les artefacts
        # de banc d'essai : l'inventaire constate leur presence, il ne les lit pas.
        ("Comparaison modeles", str(_ML.FICHIER_BENCHMARK)),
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

    st.subheader("Volumetrie")
    _table(
        [
            ("Transactions chargees", f"{int(_stats.get('total_transactions', 0)):,}"),
            ("Fraudes etiquetees", f"{int(_stats.get('fraud_count', 0)):,}"),
            ("Alertes en base", f"{int(_stats.get('alerts_total', 0)):,}"),
            ("Variables du modele", str(len(_load_json("feature_names.json") or []))),
        ],
        columns=["Indicateur", "Valeur"],
    )
    html('<div class="pil-note">Chiffres agreges servis par <code>/stats</code>. '
         "Le detail des dossiers releve de la cellule fraude : l'administrateur "
         "n'accede pas aux lignes nominatives.</div>")

st.info(
    "Sessions, verrouillages, jetons revoques et comptes sont stockes en memoire du "
    "processus : toute modification faite ici repart a zero au redemarrage et n'est "
    "pas partagee entre plusieurs instances. Aucun journal d'audit n'est persiste.",
    icon=":material/info:",
)
