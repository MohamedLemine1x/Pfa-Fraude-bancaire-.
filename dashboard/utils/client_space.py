"""Vues du role client : tout est filtre sur son unique compte bancaire.

Le vocabulaire est volontairement celui d'un relevé bancaire, pas celui d'un
outil d'analyse : un client n'a pas a lire "EN_ATTENTE" ni un score de modele.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.data_provider import get_transactions, get_alerts, modifier_alerte, texte
from utils.style import html

# Etats de l'alerte traduits du point de vue du client.
_ETATS = {
    "EN_ATTENTE": ("En cours d'examen", "#b8942e",
                   "Nos equipes verifient cette operation. Aucune action n'est requise de votre part."),
    "EN_COURS": ("En cours d'examen", "#b8942e",
                 "Un analyste etudie actuellement cette operation."),
    "CONFIRME": ("Fraude confirmee", "#c53030",
                 "Cette operation a ete reconnue comme frauduleuse. Votre conseiller vous contactera."),
    "FAUX_POSITIF": ("Operation validee", "#48bb78",
                     "Verification terminee : cette operation est legitime."),
}



# Messages de cloture adaptes a la reponse du client (contestation ou reconnaissance).
_CLOTURE_CLIENT = {
    ("CONFIRME", "contestee"): (
        "Votre contestation a ete validee : cette operation est reconnue frauduleuse "
        "et votre dossier est pris en charge par nos equipes."
    ),
    ("FAUX_POSITIF", "contestee"): (
        "Contestation examinee : nos equipes confirment que cette operation est legitime. "
        "Le dossier est classe sans suite."
    ),
    ("CONFIRME", "reconnue"): (
        "Malgre votre confirmation, l'analyse interne a classe cette operation comme frauduleuse. "
        "Votre conseiller vous contactera."
    ),
    ("FAUX_POSITIF", "reconnue"): (
        "Votre confirmation a ete prise en compte : l'alerte est levee et l'operation est validee."
    ),
}


def euros(montant) -> str:
    """Montant en francais : 7 335 355,50 EUR."""
    return f"{montant:,.2f}".replace(",", " ").replace(".", ",") + " EUR"


def own_data(account: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Transactions et alertes du seul compte passe en parametre."""
    from src.api.authz import filtrer_transactions, filtrer_alertes

    return (filtrer_transactions(get_transactions(), "client", account),
            filtrer_alertes(get_alerts(), "client", account))


def header(title: str, subtitle: str) -> None:
    html(f'<div class="page-title">{title}</div>')
    html(f'<div class="page-sub">{subtitle}</div>')


def status_banner(alerts: pd.DataFrame) -> None:
    """Premiere chose que doit lire un client : mon compte va-t-il bien ?"""
    ouvertes = alerts[alerts["status"].isin(["EN_ATTENTE", "EN_COURS"])]
    confirmees = alerts[alerts["status"] == "CONFIRME"]

    if len(confirmees):
        couleur, fond, titre = "#c53030", "rgba(197,48,48,0.07)", "Fraude confirmee sur votre compte"
        texte = (f"{len(confirmees)} operation(s) ont ete reconnues frauduleuses. "
                 "Votre conseiller prendra contact avec vous.")
    elif len(ouvertes):
        couleur, fond, titre = "#b8942e", "rgba(201,168,76,0.10)", "Verification en cours"
        texte = (f"{len(ouvertes)} operation(s) font l'objet d'une verification. "
                 "Aucune action n'est requise de votre part pour l'instant.")
    else:
        couleur, fond, titre = "#48bb78", "rgba(72,187,120,0.09)", "Aucune anomalie detectee"
        texte = "Aucune operation de votre compte n'est actuellement signalee."

    html(
        f'<div class="cl-banner" style="border-color:{couleur};background:{fond}">'
        f'<span class="cl-banner-dot" style="background:{couleur}"></span>'
        f'<div><div class="cl-banner-title" style="color:{couleur}">{titre}</div>'
        f'<div class="cl-banner-text">{texte}</div></div></div>'
    )


def summary(mine: pd.DataFrame, alerts: pd.DataFrame, account: str) -> None:
    ouvertes = int(alerts["status"].isin(["EN_ATTENTE", "EN_COURS"]).sum())
    # Dans PaySim, un compte recurrent n'apparait qu'en destination : afficher un
    # "total debite" reviendrait a afficher un zero permanent. On presente donc le
    # volume et la diversite des contreparties, qui eux varient reellement.
    contreparties = pd.concat([
        mine.loc[mine["nameOrig"] != account, "nameOrig"],
        mine.loc[mine["nameDest"] != account, "nameDest"],
    ]).nunique()

    cartes = [
        ("Operations", f"{len(mine)}", "sur la periode", "#1a1a1a"),
        ("Montant total", euros(mine["amount"].sum()), "mouvements cumules", "#1a1a1a"),
        ("Contreparties", f"{contreparties}", "comptes distincts", "#6b6560"),
        ("En verification", f"{ouvertes}", "operations signalees",
         "#b8942e" if ouvertes else "#48bb78"),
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


_MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet",
         "aout", "septembre", "octobre", "novembre", "decembre"]

_ICONES = {"CASH_IN": "arrow_downward", "CASH_OUT": "arrow_upward",
           "TRANSFER": "swap_horiz", "PAYMENT": "shopping_cart", "DEBIT": "credit_card"}


def operations_list(mine: pd.DataFrame, account: str, limite: int | None = None,
                    tx_signalees: frozenset = frozenset()) -> None:
    """Releve groupe par mois. `limite` borne l'affichage (apercu de l'accueil)."""
    if mine.empty:
        st.info("Aucune operation enregistree sur votre compte.", icon=":material/info:")
        return

    ordonnees = mine.sort_values("timestamp", ascending=False)
    affichees = ordonnees.head(limite) if limite else ordonnees

    blocs, mois_courant = [], None
    for r in affichees.itertuples():
        horodatage = pd.to_datetime(r.timestamp)
        mois = (horodatage.year, horodatage.month)
        if mois != mois_courant:
            mois_courant = mois
            total = ordonnees[pd.to_datetime(ordonnees["timestamp"]).dt.to_period("M")
                              == horodatage.to_period("M")]["amount"].sum()
            blocs.append(
                f'<div class="cl-mois"><span>{_MOIS[horodatage.month - 1]} '
                f'{horodatage.year}</span><span class="cl-mois-total">{euros(total)}</span></div>'
            )

        debit = r.nameOrig == account
        couleur, signe = ("#c53030", "-") if debit else ("#48bb78", "+")
        contrepartie = r.nameDest if debit else r.nameOrig
        signalee = ('<span class="cl-flag">signalee</span>'
                    if r.id in tx_signalees else "")
        blocs.append(
            f'<div class="cl-op">'
            f'<span class="cl-op-ic">'
            f'{_ICONES.get(r.type, "payments")}</span>'
            f'<div class="cl-op-left">'
            f'<span class="cl-op-type">{r.type.replace("_", " ").title()}{signalee}</span>'
            f'<span class="cl-op-meta">{horodatage.strftime("%d/%m %H:%M")} · '
            f'{"Debit" if debit else "Credit"} · {contrepartie}</span></div>'
            f'<div class="cl-op-amount" style="color:{couleur}">{signe} {euros(r.amount)}</div>'
            f"</div>"
        )

    html('<div class="cl-list">' + "".join(blocs) + "</div>")

    reste = len(ordonnees) - len(affichees)
    if reste > 0:
        st.caption(f"{reste} autre(s) operation(s) — voir « Mes operations ».")


_REPONSE_LABEL = {
    "reconnue": ("Vous avez reconnu cette operation", "#48bb78"),
    "contestee": ("Vous avez conteste cette operation", "#c53030"),
}


def alerts_summary(alerts: pd.DataFrame) -> None:
    """Compteurs en tete de page : combien, dans quel etat."""
    if alerts.empty:
        return
    en_cours = int(alerts["status"].isin(["EN_ATTENTE", "EN_COURS"]).sum())
    confirmees = int((alerts["status"] == "CONFIRME").sum())
    levees = int((alerts["status"] == "FAUX_POSITIF").sum())
    cartes = [
        ("Total", f"{len(alerts)}", "operations signalees", "#1a1a1a"),
        ("En cours d'examen", f"{en_cours}", "verification en cours", "#b8942e"),
        ("Fraudes confirmees", f"{confirmees}", "reconnues frauduleuses", "#c53030"),
        ("Levees", f"{levees}", "operations legitimes", "#48bb78"),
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


def alerts_cards(alerts: pd.DataFrame, account: str = "",
                 operations: pd.DataFrame | None = None,
                 lecture_seule: bool = False) -> None:
    """Alertes presentees en langage client, avec possibilite de reponse."""
    if alerts.empty:
        st.success("Aucune operation de votre compte n'est signalee.",
                   icon=":material/verified_user:")
        return

    ops = {} if operations is None else operations.set_index("id").to_dict("index")

    for r in alerts.sort_values("timestamp", ascending=False).itertuples():
        libelle, couleur, explication = _ETATS.get(
            r.status, (r.status, "#9a938b", "Etat inconnu."))
        reponse = texte(getattr(r, "client_response", "")).strip()
        explication = _CLOTURE_CLIENT.get((r.status, reponse), explication)
        op = ops.get(r.tx_id)
        detail = ""
        if op:
            horodatage = pd.to_datetime(op["timestamp"]).strftime("%d/%m/%Y a %H:%M")
            # La contrepartie est l'autre partie de l'operation, vue du client.
            contrepartie = (op["nameDest"] if op["nameOrig"] == account
                            else op["nameOrig"])
            sens = "Debit" if op["nameOrig"] == account else "Credit"
            detail = (f'<div class="cl-alert-op">'
                      f'<span class="cl-op-ic">{_ICONES.get(op["type"], "payments")}</span>'
                      f'<span>{op["type"].replace("_", " ").title()} du {horodatage}<br>'
                      f'{sens} · contrepartie <b>{contrepartie}</b></span></div>')

        bandeau = ""
        if reponse in _REPONSE_LABEL and not lecture_seule:
            txt, c = _REPONSE_LABEL[reponse]
            bandeau = (f'<div class="cl-alert-rep" style="color:{c};background:{c}14">'
                       f'{txt}</div>')

        html(
            f'<div class="cl-alert" style="border-left:4px solid {couleur}">'
            f'<div class="cl-alert-head">'
            f'<span class="cl-alert-state" style="color:{couleur};'
            f'background:{couleur}1a">{libelle}</span>'
            f'<span class="cl-alert-date">{str(r.timestamp)[:10]}</span></div>'
            f'<div class="cl-alert-amount">{euros(r.amount)}</div>'
            f'<div class="cl-alert-meta">Dossier {r.alert_id}</div>'
            f"{detail}"
            f'<div class="cl-alert-text">{explication}</div>'
            f"{bandeau}"
            f"</div>"
        )

        if lecture_seule or r.status not in ("EN_ATTENTE", "EN_COURS"):
            continue

        cle_edition = f"edition-{r.alert_id}"
        en_edition = st.session_state.get(cle_edition, False)

        with st.container(key=f"rep-{r.alert_id}"):
            if reponse and not en_edition:
                # La reponse reste modifiable : un client peut s'etre trompe.
                if st.button("Modifier ma reponse", key=f"mod-{r.alert_id}",
                             icon=":material/edit:"):
                    st.session_state[cle_edition] = True
                    st.rerun()
            else:
                # Pas de legende : le bouton coche et mis en avant suffit a
                # indiquer la reponse en vigueur.
                g, d = st.columns(2)
                choix = [
                    (g, "reconnue", "Je reconnais cette operation", ":material/check:"),
                    (d, "contestee", "Je ne reconnais pas cette operation",
                     ":material/report:"),
                ]
                for colonne, valeur, libelle, icone in choix:
                    actuel = reponse == valeur
                    if colonne.button(
                        ("✓ " if actuel else "") + libelle,
                        key=f"{valeur}-{r.alert_id}",
                        icon=None if actuel else icone,
                        type="primary" if actuel else "secondary",
                        width="stretch",
                    ):
                        st.session_state.pop(cle_edition, None)
                        _repondre(r.alert_id, valeur)

                if en_edition and st.button("Annuler", key=f"ann-{r.alert_id}",
                                            icon=":material/close:"):
                    st.session_state.pop(cle_edition, None)
                    st.rerun()

    st.caption(
        "Le score du modele et le detail de l'analyse ne sont pas communiques : "
        "ils relevent du dispositif interne de lutte contre la fraude."
    )


def _repondre(alert_id: str, reponse: str) -> None:
    """Enregistre la reponse du client ; l'analyste la verra dans son suivi."""
    ok, motif = modifier_alerte(alert_id, {"client_response": reponse})
    if not ok:
        # Le resultat etait ignore : un refus de l'API (dossier clos, API
        # injoignable) laissait croire au client que sa reponse etait prise.
        st.error(f"Votre reponse n'a pas pu etre enregistree : {motif}",
                 icon=":material/error:")
        return
    st.rerun()
