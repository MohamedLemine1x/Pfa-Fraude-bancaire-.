"""Plan de charge de l'analyste connecte.

L'administrateur dispose d'une vue d'equipe (onglet Equipe de la Supervision).
L'analyste, lui, a besoin de repondre a une seule question en arrivant : quels
dossiers dois-je traiter, et par lequel commencer ?
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.contestation import est_contestee
from utils.style import html

_OUVERTS = ["EN_ATTENTE", "EN_COURS"]
# Libelle affiche du niveau de risque (la valeur en base reste ELEVE, MODERE...).
_RISQUE = {"ELEVE": "Élevé", "MODERE": "Modéré", "FAIBLE": "Faible"}


def file_prioritaire(ouverts: pd.DataFrame, top: int = 5) -> pd.DataFrame:
    """Dossiers ouverts a traiter en premier.

    Une contestation du client passe avant tout : c'est une information de
    terrain, plus forte qu'une probabilite du modele. Un dossier conteste
    remonte donc en tete meme avec un score faible ; a egalite, le score puis
    le montant departagent.
    """
    return (
        ouverts.assign(conteste=est_contestee(ouverts))
        .sort_values(["conteste", "ml_score", "amount"], ascending=False)
        .head(top)
    )


def plan_de_charge(alerts: pd.DataFrame, nom: str, top: int = 5) -> None:
    miens = alerts[alerts["analyst"] == nom]
    if miens.empty:
        st.info(f"Aucun dossier assigné à {nom}.", icon=":material/info:")
        return

    ouverts = miens[miens["status"].isin(_OUVERTS)]
    traites = len(miens) - len(ouverts)
    faux_positifs = int((miens["status"] == "FAUX_POSITIF").sum())
    taux = traites / len(miens) * 100
    # Part de l'analyste dans la charge ouverte de l'equipe.
    equipe_ouverts = int(alerts["status"].isin(_OUVERTS).sum())
    part = len(ouverts) / equipe_ouverts * 100 if equipe_ouverts else 0

    html(f'<div class="wl-title">Mon plan de charge &middot; {nom}</div>')
    cartes = [
        ("Mes dossiers", f"{len(miens)}", "assignés au total", "#1a1a1a"),
        ("À traiter", f"{len(ouverts)}", f"{part:.0f} % de la file d'équipe", "#b8942e"),
        ("Traités", f"{traites}", f"taux de traitement {taux:.0f} %", "#48bb78"),
        ("Faux positifs", f"{faux_positifs}",
         f"{faux_positifs / max(traites, 1) * 100:.0f} % des dossiers clos", "#9a938b"),
    ]
    html(
        '<div class="cl-cards">'
        + "".join(
            f'<div class="cl-card"><div class="cl-card-label">{lab}</div>'
            f'<div class="cl-card-value" style="color:{col}">{val}</div>'
            f'<div class="cl-card-note">{note}</div></div>'
            for lab, val, note, col in cartes
        )
        + "</div>"
    )

    if ouverts.empty:
        st.success("Aucun dossier en attente de votre part.", icon=":material/task_alt:")
        html('<div class="wl-sep"></div>')
        return

    # Priorite : contestation du client, puis score du modele, puis montant.
    file = file_prioritaire(ouverts, top)
    html('<div class="wl-sub">À traiter en priorité</div>')

    lignes = []
    for r in file.itertuples():
        marque = ('<span class="wl-conteste">contesté par le client</span>'
                  if r.conteste else "")
        lignes.append(
            f'<div class="wl-row">'
            f'<span class="wl-risk risk-{r.risk_level}">{_RISQUE.get(r.risk_level, r.risk_level)}</span>'
            f'<div class="wl-main"><span class="wl-id">{r.alert_id} &middot; {r.tx_id}'
            f'{marque}</span>'
            f'<span class="wl-meta">{str(r.timestamp)[:10]} &middot; '
            f'{r.type.replace("_", " ").title()} &middot; {r.status.replace("_", " ").lower()}'
            f'</span></div>'
            f'<span class="wl-score">score {r.ml_score:.2f}</span>'
            f'<span class="wl-amount">{r.amount:,.0f}</span>'
            f"</div>"
        )
    html('<div class="wl-list">' + "".join(lignes) + "</div>")

    st.page_link("pages/2_Alertes.py", label="Ouvrir la file complète",
                 icon=":material/arrow_forward:")
    html('<div class="wl-sep"></div>')
