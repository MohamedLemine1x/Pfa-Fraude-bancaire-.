"""Accueil de l'administrateur : l'etat de la plateforme.

L'administrateur exploite FraudScore ; il n'instruit aucun dossier. Il voyait
jusqu'ici l'accueil de l'analyste — volumetrie des fraudes, repartition des
scores, derniers dossiers — c'est-a-dire un ecran concu pour quelqu'un d'autre.

Son perimetre est desormais celui de l'exploitation : qui est connecte, qu'est-ce
qui est verrouille, les artefacts sont-ils en place. Les chiffres de volumetrie
viennent de `/stats`, qui ne rend que des **agregats** : l'administrateur n'a
plus acces aux lignes nominatives (src/api/authz.py).
"""

from __future__ import annotations

import os
import time

import streamlit as st

from src.api import security as sec
from utils.data_provider import get_alert_stats
from utils.style import html

_BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MODELS = os.path.join(_BASE, "models")
# Libelle des lignes « dont ... » : le statut en base reste CONFIRME, EN_COURS...
_STATUTS = {"CONFIRME": "confirmées", "EN_ATTENTE": "en attente",
            "EN_COURS": "en cours", "FAUX_POSITIF": "faux positifs"}

ARTEFACTS = (
    ("Base d'alertes", os.path.join(_BASE, "data", "alerts.db")),
    ("Modèle entraîné", os.path.join(_MODELS, "best_model.joblib")),
    ("Valeurs SHAP", os.path.join(_MODELS, "shap_values.npy")),
)


def _carte(classe: str, libelle: str, valeur: str) -> None:
    html(f'<div class="kpi-card {classe}">'
         f'<div class="kpi-label">{libelle}</div>'
         f'<div class="kpi-value" style="font-size:22px">{valeur}</div></div>')


def rendre(user: dict) -> None:
    """Accueil complet de l'administrateur."""
    html("""
    <div class="page-title">État de la plateforme &middot; Tout fonctionne-t-il ?</div>
    <div class="page-sub">Sessions, verrouillages, artefacts et volumétrie agrégée
    &mdash; aucune donnée nominative</div>
    """)

    sessions = sec.all_sessions()
    verrous = len(sec.locked_ips()) + len(sec.locked_accounts())
    stats = get_alert_stats() or {}
    par_statut = stats.get("alerts_by_status", {}) or {}
    manquants = [nom for nom, chemin in ARTEFACTS if not os.path.exists(chemin)]

    cartes = (
        ("kpi-blue", "Sessions actives", str(len(sessions))),
        ("kpi-pink", "Verrouillages", str(verrous)),
        ("kpi-amber", "Jetons révoqués", str(sec.count_revoked())),
        ("kpi-gray", "Comptes", str(len(sec._USERS))),
        ("kpi-green" if not manquants else "kpi-pink",
         "Artefacts", f"{len(ARTEFACTS) - len(manquants)}/{len(ARTEFACTS)}"),
    )
    for col, (classe, libelle, valeur) in zip(st.columns(5), cartes):
        with col:
            _carte(classe, libelle, valeur)

    if manquants:
        html('<div class="pil-alerte">Artefact(s) absent(s) : '
             + ", ".join(manquants) + ". Relancez le pipeline d'entraînement.</div>")

    st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

    gauche, droite = st.columns([1, 1])

    with gauche:
        st.subheader("Volumétrie")
        html('<div class="pil-note">Chiffres agrégés, servis par <code>/stats</code>. '
             "Le détail des dossiers relève de la cellule fraude.</div>")
        lignes = [
            ("Transactions", f"{int(stats.get('total_transactions', 0)):,}".replace(",", " ")),
            ("Fraudes au jeu de données", str(int(stats.get("fraud_count", 0)))),
            ("Alertes ouvertes en base", str(int(stats.get("alerts_total", 0)))),
        ]
        lignes += [(f"dont {_STATUTS.get(statut, statut.lower().replace('_', ' '))}", str(int(n)))
                   for statut, n in sorted(par_statut.items())]
        st.dataframe({"Indicateur": [a for a, _ in lignes],
                      "Valeur": [b for _, b in lignes]},
                     width="stretch", hide_index=True)

    with droite:
        st.subheader("Sessions en cours")
        if not sessions:
            st.info("Aucune session active.", icon=":material/person_off:")
        else:
            maintenant = time.time()
            st.dataframe(
                {
                    "Utilisateur": [s.get("user_id", "?") for s in sessions],
                    "Inactif depuis": [
                        f"{int((maintenant - s.get('last_activity', maintenant)) // 60)} min"
                        for s in sessions
                    ],
                },
                width="stretch", hide_index=True,
            )
        st.page_link("pages/6_Supervision.py", label="Ouvrir la Supervision",
                     icon=":material/arrow_forward:")
