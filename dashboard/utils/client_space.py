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
#
# Le texte d'EN_ATTENTE disait « Aucune action n'est requise de votre part »,
# alors que la carte affiche juste en dessous deux boutons qui demandent au
# client s'il reconnait l'operation. Le message contredisait l'interface, et
# c'est le message qui avait tort : la reponse du client oriente l'analyse.
_ETATS = {
    "EN_ATTENTE": ("En cours d'examen", "#b8942e",
                   "Nos équipes vérifient cette opération. Reconnaissez-vous "
                   "ce paiement ? Votre réponse nous aide à trancher plus vite."),
    "EN_COURS": ("En cours d'examen", "#b8942e",
                 "Un analyste étudie actuellement cette opération."),
    "CONFIRME": ("Fraude confirmée", "#c53030",
                 "Cette opération a été reconnue comme frauduleuse. Votre "
                 "conseiller vous contactera."),
    "FAUX_POSITIF": ("Opération validée", "#48bb78",
                     "Vérification terminée : cette opération est légitime."),
}



# Messages de cloture adaptes a la reponse du client (contestation ou reconnaissance).
_CLOTURE_CLIENT = {
    ("CONFIRME", "contestee"): (
        "Votre contestation a été validée : cette opération est reconnue "
        "frauduleuse et votre dossier est pris en charge par nos équipes."
    ),
    ("FAUX_POSITIF", "contestee"): (
        "Contestation examinée : nos équipes confirment que cette opération "
        "est légitime. Le dossier est classé sans suite."
    ),
    ("CONFIRME", "reconnue"): (
        "Malgré votre confirmation, l'analyse interne a classé cette opération "
        "comme frauduleuse. Votre conseiller vous contactera."
    ),
    ("FAUX_POSITIF", "reconnue"): (
        "Votre confirmation a été prise en compte : l'alerte est levée et "
        "l'opération est validée."
    ),
}


def euros(montant) -> str:
    """Montant en francais : 7 335 355,50 €.

    L'espace avant le symbole est une **espace insecable** : la typographie
    francaise l'impose, et sans elle le navigateur peut renvoyer le « € » seul
    a la ligne suivante, ce qui arrive sur les cartes etroites.
    """
    return f"{montant:,.2f}".replace(",", "\u202f").replace(".", ",") + "\u00a0€"


def pluriel(n: int, singulier: str, pluriel_: str = "") -> str:
    """Accorde un nom avec son nombre : « 1 opération », « 3 opérations ».

    L'interface affichait « 1 operation(s) ont ete reconnues frauduleuses ».
    La parenthese evite d'accorder, mais elle se voit, et le verbe restait au
    pluriel quel que soit le nombre.
    """
    return f"{n} {singulier if abs(n) <= 1 else (pluriel_ or singulier + 's')}"


# Les types viennent de PaySim et n'ont pas a etre montres tels quels : un
# client lit « Virement », pas « Transfer », et surtout pas « Cash Out ».
_TYPES = {
    "CASH_IN": "Dépôt",
    "CASH_OUT": "Retrait",
    "TRANSFER": "Virement",
    "PAYMENT": "Paiement",
    "DEBIT": "Prélèvement",
}


def date_courte(horodatage) -> str:
    """Date d'alerte en francais : 21/12/2026.

    Elle s'affichait en ISO -- `2026-12-21` -- par simple troncature de la
    chaine. C'est le format d'une base de donnees, pas celui d'un releve, et il
    jurait avec le detail de l'operation juste en dessous, deja en `%d/%m/%Y`.
    """
    try:
        return pd.to_datetime(horodatage).strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        # Un horodatage illisible ne doit pas faire disparaitre l'alerte.
        return str(horodatage)[:10]


def libelle_type(type_brut: str) -> str:
    """Nom d'operation en langage client, le brut a defaut."""
    return _TYPES.get(type_brut, str(type_brut).replace("_", " ").title())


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

    n_conf, n_ouv = len(confirmees), len(ouvertes)
    if n_conf:
        couleur, fond = "#c53030", "rgba(197,48,48,0.07)"
        titre = "Fraude confirmée sur votre compte"
        verbe = "a été reconnue frauduleuse" if n_conf == 1 else "ont été reconnues frauduleuses"
        texte = (f"{pluriel(n_conf, 'opération')} {verbe}. "
                 "Votre conseiller prendra contact avec vous.")
    elif n_ouv:
        couleur, fond = "#b8942e", "rgba(201,168,76,0.10)"
        titre = "Vérification en cours"
        verbe = "fait" if n_ouv == 1 else "font"
        texte = (f"{pluriel(n_ouv, 'opération')} {verbe} l'objet d'une "
                 "vérification. Votre réponse, si vous la donnez, accélère "
                 "l'examen du dossier.")
    else:
        couleur, fond = "#48bb78", "rgba(72,187,120,0.09)"
        titre = "Aucune anomalie détectée"
        texte = "Aucune opération de votre compte n'est actuellement signalée."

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
        ("Opérations", f"{len(mine)}", "sur la période", "#1a1a1a"),
        ("Montant total", euros(mine["amount"].sum()), "mouvements cumulés", "#1a1a1a"),
        ("Contreparties", f"{contreparties}", "comptes distincts", "#6b6560"),
        ("En vérification", f"{ouvertes}", "opérations signalées",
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


_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
         "août", "septembre", "octobre", "novembre", "décembre"]

_ICONES = {"CASH_IN": "arrow_downward", "CASH_OUT": "arrow_upward",
           "TRANSFER": "swap_horiz", "PAYMENT": "shopping_cart", "DEBIT": "credit_card"}


def operations_list(mine: pd.DataFrame, account: str, limite: int | None = None,
                    tx_signalees: frozenset = frozenset()) -> None:
    """Releve groupe par mois. `limite` borne l'affichage (apercu de l'accueil)."""
    if mine.empty:
        st.info("Aucune opération enregistrée sur votre compte.", icon=":material/info:")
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
        signalee = ('<span class="cl-flag">signalée</span>'
                    if r.id in tx_signalees else "")
        blocs.append(
            f'<div class="cl-op">'
            f'<span class="cl-op-ic">'
            f'{_ICONES.get(r.type, "payments")}</span>'
            f'<div class="cl-op-left">'
            f'<span class="cl-op-type">{libelle_type(r.type)}{signalee}</span>'
            f'<span class="cl-op-meta">{horodatage.strftime("%d/%m %H:%M")} · '
            f'{"Débit" if debit else "Crédit"} · {contrepartie}</span></div>'
            f'<div class="cl-op-amount" style="color:{couleur}">{signe} {euros(r.amount)}</div>'
            f"</div>"
        )

    html('<div class="cl-list">' + "".join(blocs) + "</div>")

    reste = len(ordonnees) - len(affichees)
    if reste > 0:
        st.caption(f"{pluriel(reste, 'autre opération', 'autres opérations')} "
                   "— voir « Mes opérations ».")


_REPONSE_LABEL = {
    "reconnue": ("Vous avez reconnu cette opération", "#48bb78"),
    "contestee": ("Vous avez contesté cette opération", "#c53030"),
}


def alerts_summary(alerts: pd.DataFrame) -> None:
    """Compteurs en tete de page : combien, dans quel etat."""
    if alerts.empty:
        return
    en_cours = int(alerts["status"].isin(["EN_ATTENTE", "EN_COURS"]).sum())
    confirmees = int((alerts["status"] == "CONFIRME").sum())
    levees = int((alerts["status"] == "FAUX_POSITIF").sum())
    cartes = [
        ("Total", f"{len(alerts)}", "opérations signalées", "#1a1a1a"),
        ("En cours d'examen", f"{en_cours}", "vérification en cours", "#b8942e"),
        ("Fraudes confirmées", f"{confirmees}", "reconnues frauduleuses", "#c53030"),
        ("Levées", f"{levees}", "opérations légitimes", "#48bb78"),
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
        st.success("Aucune opération de votre compte n'est signalée.",
                   icon=":material/verified_user:")
        return

    ops = {} if operations is None else operations.set_index("id").to_dict("index")

    for r in alerts.sort_values("timestamp", ascending=False).itertuples():
        libelle, couleur, explication = _ETATS.get(
            r.status, (r.status, "#6b6560", "État inconnu."))
        reponse = texte(getattr(r, "client_response", "")).strip()
        explication = _CLOTURE_CLIENT.get((r.status, reponse), explication)
        op = ops.get(r.tx_id)
        detail = ""
        if op:
            horodatage = pd.to_datetime(op["timestamp"]).strftime("%d/%m/%Y à %H:%M")
            # La contrepartie est l'autre partie de l'operation, vue du client.
            contrepartie = (op["nameDest"] if op["nameOrig"] == account
                            else op["nameOrig"])
            sens = "Débit" if op["nameOrig"] == account else "Crédit"
            detail = (f'<div class="cl-alert-op">'
                      f'<span class="cl-op-ic">{_ICONES.get(op["type"], "payments")}</span>'
                      f'<span>{libelle_type(op["type"])} du {horodatage}<br>'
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
            f'<span class="cl-alert-date">{date_courte(r.timestamp)}</span></div>'
            f'<div class="cl-alert-amount">{euros(r.amount)}</div>'
            f'<div class="cl-alert-meta">Référence {r.alert_id} — '
            f'à rappeler à votre conseiller</div>'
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
                    (g, "reconnue", "Je reconnais cette opération", ":material/check:"),
                    (d, "contestee", "Je ne reconnais pas cette opération",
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
        "Le score du modèle et le détail de l'analyse ne sont pas communiqués : "
        "ils relèvent du dispositif interne de lutte contre la fraude."
    )


def _repondre(alert_id: str, reponse: str) -> None:
    """Enregistre la reponse du client ; l'analyste la verra dans son suivi."""
    ok, motif = modifier_alerte(alert_id, {"client_response": reponse})
    if not ok:
        # Le resultat etait ignore : un refus de l'API (dossier clos, API
        # injoignable) laissait croire au client que sa reponse etait prise.
        st.error(f"Votre réponse n'a pas pu être enregistrée : {motif}",
                 icon=":material/error:")
        return
    st.rerun()
