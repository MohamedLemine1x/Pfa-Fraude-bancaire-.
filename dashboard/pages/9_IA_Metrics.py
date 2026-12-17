"""IA Metrics — registre des executions d'entrainement et comparaison.

Presente les resultats d'entrainement a la facon d'un suivi d'experiences
(MLflow) : une liste d'executions selectionnables, puis leur comparaison
metrique par metrique. Les donnees viennent de `utils/ml_metrics.py`, qui relit
les artefacts de `models/` ; aucun serveur de suivi n'est requis.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils import ml_metrics as M
from utils.auth import require_auth
from utils.style import GLOBAL_CSS, cl, html, sidebar_nav

st.set_page_config(page_title="IA Metrics — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="9_IA_Metrics")
with st.sidebar:
    sidebar_nav()

html("""
<div class="page-title">IA Metrics · Comparaison des executions</div>
<div class="page-sub">Registre des entrainements, leurs parametres et leurs metriques</div>
""")

executions = M.toutes_executions()
if not executions:
    st.warning(
        "Aucun artefact d'entrainement dans `models/`. Executez le pipeline "
        "(`python3 -m src.train_pipeline`) pour alimenter cette page.",
        icon=":material/science:",
    )
    st.stop()

production = M.execution_production()
faussees = [e for e in executions if e.fuite]

# L'avertissement precede les chiffres : affichees sans lui, des metriques de
# 1,000 se lisent comme un succes alors qu'elles signalent une fuite (section 15).
if faussees:
    st.markdown(
        f'<div class="ia-bandeau">'
        f'<span class="ia-bandeau-t">{len(faussees)} execution(s) anterieure(s) '
        f'a la correction de la fuite de donnees</span>'
        f'<span class="ia-bandeau-s">Leurs metriques atteignent 1,000 par construction : '
        f'le generateur PaySim vide le compte emetteur lors d\'une fraude, ce que '
        f'certaines variables revelaient directement. Elles sont conservees comme '
        f'point de comparaison, non comme resultat.</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

# ── Modele en production ────────────────────────────────────

if production:
    html('<div class="ia-section">Modele servi par l\'API</div>')
    # Toutes les cartes dans la meme teinte : ailleurs dans le dashboard la
    # couleur porte un sens (rouge = eleve, vert = faux positif). Ici ce ne sont
    # que des mesures du meme modele ; les teinter reviendrait a les juger — la
    # precision en rouge se lirait comme un defaut alors qu'elle vaut 0,949.
    for col, cle in zip(st.columns(5), M.METRIQUES):
        valeur = production.metrique(cle)
        affiche = f"{valeur:.3f}" if valeur is not None else "—"
        with col:
            html(
                f'<div class="kpi-card kpi-blue">'
                f'<div class="kpi-label">{M.LIBELLES_METRIQUES[cle]}</div>'
                f'<div class="kpi-value" style="font-size:22px">{affiche}</div>'
                f'</div>'
            )
    note = production.params.get("note") or ""
    if note:
        html(f'<div class="ia-note">{note}</div>')

st.markdown('<hr class="thin-hr">', unsafe_allow_html=True)

onglet_runs, onglet_comp, onglet_ecart, onglet_cv = st.tabs([
    "Executions",
    "Comparaison",
    "Avant / apres correction",
    "Validation croisee",
])

# ── Onglet 1 : la liste des executions ──────────────────────

with onglet_runs:
    html('<div class="ia-hint">Selectionnez des lignes pour les comparer dans '
         'l\'onglet suivant.</div>')
    df = M.tableau(executions)
    colonnes_metriques = [M.LIBELLES_METRIQUES[m] for m in M.METRIQUES]

    selection = st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="multi-row",
        key="ia_runs",
        column_config={
            c: st.column_config.NumberColumn(c, format="%.4f")
            for c in colonnes_metriques
        },
    )
    lignes = selection["selection"]["rows"] if selection else []
    st.session_state["ia_selection"] = [executions[i].id for i in lignes]

    html(f'<div class="ia-hint">{len(executions)} execution(s) · '
         f'{len(lignes)} selectionnee(s)</div>')

# ── Onglet 2 : comparaison ──────────────────────────────────

with onglet_comp:
    ids = st.session_state.get("ia_selection") or []
    choisies = [e for e in executions if e.id in ids]

    if not choisies:
        # Par defaut, la comparaison qui porte le propos : production contre
        # la meme architecture avant correction.
        choisies = [e for e in executions if e.id in ("production", "avant-correction")]
        html('<div class="ia-hint">Aucune selection : comparaison par defaut entre '
             'le modele de production et sa version d\'avant correction.</div>')

    if not choisies:
        st.info("Selectionnez au moins une execution dans l'onglet precedent.")
    else:
        fig = go.Figure()
        libelles = [M.LIBELLES_METRIQUES[m] for m in M.METRIQUES]
        for e in choisies:
            fig.add_trace(go.Bar(
                name=f"{e.id} ({e.statut})",
                x=libelles,
                y=[e.metrique(m) if e.metrique(m) is not None else 0
                   for m in M.METRIQUES],
                marker_color=e.couleur,
                marker_pattern_shape="/" if e.fuite else "",
                hovertemplate="<b>%{fullData.name}</b><br>%{x} : %{y:.4f}<extra></extra>",
            ))
        fig.update_layout(**cl(
            height=380, barmode="group",
            yaxis_title="Valeur", yaxis=dict(range=[0, 1.05]),
            margin=dict(l=50, r=20, t=20, b=40),
            legend=dict(orientation="h", y=-0.18),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)
        html('<div class="ia-hint">Les barres hachurees signalent une execution '
             'anterieure a la correction de la fuite.</div>')

        # Coordonnees paralleles : la vue de comparaison d'un suivi d'experiences.
        if len(choisies) > 1:
            html('<div class="ia-section">Profil des executions</div>')
            fig_pc = go.Figure(go.Parcoords(
                line=dict(
                    color=list(range(len(choisies))),
                    colorscale=[[0, "#c9a84c"], [0.5, "#805ad5"], [1, "#c53030"]],
                ),
                dimensions=[
                    dict(label=M.LIBELLES_METRIQUES[m], range=[0, 1],
                         values=[e.metrique(m) if e.metrique(m) is not None else 0
                                 for e in choisies])
                    for m in M.METRIQUES
                ],
            ))
            fig_pc.update_layout(**cl(height=330, margin=dict(l=70, r=70, t=40, b=30)))
            st.plotly_chart(fig_pc, use_container_width=True, theme=None)

        # Matrices de confusion, pour les executions qui en portent une.
        avec_confusion = [e for e in choisies if e.confusion]
        if avec_confusion:
            html('<div class="ia-section">Matrices de confusion</div>')
            for col, e in zip(st.columns(min(len(avec_confusion), 4)), avec_confusion):
                c = e.confusion
                total = sum(c.values()) or 1
                with col:
                    html(
                        f'<div class="ia-conf">'
                        f'<div class="ia-conf-t">{e.id}</div>'
                        f'<div class="ia-conf-g">'
                        f'<div class="ia-c ia-c-tp"><b>{c["tp"]}</b><span>Vrais positifs</span></div>'
                        f'<div class="ia-c ia-c-fp"><b>{c["fp"]}</b><span>Faux positifs</span></div>'
                        f'<div class="ia-c ia-c-fn"><b>{c["fn"]}</b><span>Faux negatifs</span></div>'
                        f'<div class="ia-c ia-c-tn"><b>{c["tn"]:,}</b><span>Vrais negatifs</span></div>'
                        f'</div>'
                        f'<div class="ia-conf-f">{total:,} transactions evaluees</div>'
                        f'</div>'
                    )

# ── Onglet 3 : l'ecart avant / apres correction ─────────────

with onglet_ecart:
    ecarts = M.ecart_production_vs_fuite()
    if not ecarts:
        st.info("La sauvegarde d'avant correction est absente de `models/`.")
    else:
        html('<div class="ia-hint">Ce que la correction de la fuite a coute en '
             'apparence, et gagne en realite : un modele a 1,000 ne hierarchise '
             'plus les dossiers.</div>')
        fig = go.Figure()
        libelles = [M.LIBELLES_METRIQUES[m] for m in ecarts]
        fig.add_trace(go.Bar(name="Avant correction (fuite)",
                             x=libelles, y=[v[0] for v in ecarts.values()],
                             marker_color="#c53030", marker_pattern_shape="/",
                             hovertemplate="Avant : %{y:.4f}<extra></extra>"))
        fig.add_trace(go.Bar(name="Apres correction (production)",
                             x=libelles, y=[v[1] for v in ecarts.values()],
                             marker_color="#c9a84c",
                             hovertemplate="Apres : %{y:.4f}<extra></extra>"))
        fig.update_layout(**cl(
            height=360, barmode="group", yaxis=dict(range=[0, 1.05]),
            margin=dict(l=50, r=20, t=20, b=40),
            legend=dict(orientation="h", y=-0.18),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

        detail = pd.DataFrame([
            {"Metrique": M.LIBELLES_METRIQUES[m],
             "Avant correction": f"{avant:.4f}",
             "Apres correction": f"{apres:.4f}",
             "Ecart": f"{apres - avant:+.4f}"}
            for m, (avant, apres) in ecarts.items()
        ])
        st.dataframe(detail, use_container_width=True, hide_index=True)

        exclues = (production.params.get("variables_exclues") if production else 0) or 0
        if exclues:
            html(f'<div class="ia-note">{exclues} variables ont ete exclues du '
                 f'reentrainement : celles croisant le montant et le solde de '
                 f'l\'emetteur, qui revelaient la fraude par construction.</div>')

# ── Onglet 4 : validation croisee ───────────────────────────

with onglet_cv:
    cv = M.validation_croisee()
    if not cv:
        st.info("Aucun resultat de validation croisee dans `models/`.")
    else:
        if cv.get("fuite"):
            html('<div class="ia-note">Ces replis datent eux aussi d\'avant la '
                 'correction de la fuite : ils mesurent la stabilite du decoupage '
                 'temporel, non la performance actuelle du modele.</div>')

        cols = st.columns(len(cv["moyennes"]) or 1)
        for col, (m, moyenne) in zip(cols, cv["moyennes"].items()):
            ecart = cv["ecarts_types"].get(m)
            dispersion = (f'<div class="ia-ecart">ecart-type {ecart:.4f}</div>'
                          if ecart is not None else "")
            with col:
                html(
                    f'<div class="kpi-card kpi-gray">'
                    f'<div class="kpi-label">{M.LIBELLES_METRIQUES.get(m, m)} moyen</div>'
                    f'<div class="kpi-value" style="font-size:22px">{moyenne:.4f}</div>'
                    f'{dispersion}</div>'
                )

        folds = pd.DataFrame(cv["folds"])
        fig = go.Figure()
        for m, couleur in (("auc_pr", "#c9a84c"), ("auc_roc", "#1a1a1a"), ("f1", "#805ad5")):
            if m in folds.columns:
                fig.add_trace(go.Scatter(
                    x=folds["fold"], y=folds[m], name=M.LIBELLES_METRIQUES[m],
                    mode="lines+markers", line=dict(color=couleur, width=2),
                    hovertemplate="Repli %{x} : %{y:.4f}<extra></extra>",
                ))
        fig.update_layout(**cl(
            height=340, xaxis_title="Repli", yaxis_title="Valeur",
            xaxis=dict(dtick=1), yaxis=dict(range=[0.9, 1.01]),
            margin=dict(l=50, r=20, t=20, b=40),
            legend=dict(orientation="h", y=-0.22),
        ))
        st.plotly_chart(fig, use_container_width=True, theme=None)

        colonnes = [c for c in ("fold", "train_size", "test_size", "train_fraud_pct",
                                "test_fraud_pct", "auc_pr", "auc_roc", "f1", "time_s")
                    if c in folds.columns]
        st.dataframe(folds[colonnes], use_container_width=True, hide_index=True)
