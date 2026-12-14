import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.style import GLOBAL_CSS, cl, sidebar_nav, html
from utils.auth import require_auth

st.set_page_config(page_title="Explicabilite — FraudScore", layout="wide")
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

require_auth(page="5_Explainability")
with st.sidebar:
    sidebar_nav()

_BASE = Path(__file__).resolve().parent.parent.parent
_MODELS_DIR = _BASE / "models"
_SHAP_SUMMARY = _MODELS_DIR / "shap_summary.json"
_SHAP_VALUES = _MODELS_DIR / "shap_values.npy"
_SHAP_X = _MODELS_DIR / "shap_X_sample.npy"
_CV_RESULTS = _MODELS_DIR / "cv_results.json"
_COMPARISON = _MODELS_DIR / "model_comparison.csv"

METRIC_LABELS = {
    "auc_pr": "AUC-PR", "auc_roc": "AUC-ROC", "f1": "F1-Score",
    "precision": "Precision", "recall": "Recall",
}
MODEL_COLORS = {
    "xgboost": "#c9a84c", "lightgbm": "#1a1a1a",
    "random_forest": "#9a938b", "stacking": "#805ad5",
}
MODEL_LABELS = {
    "xgboost": "XGBoost", "lightgbm": "LightGBM",
    "random_forest": "Random Forest", "stacking": "Stacking Ensemble",
}

html("""
<div class="page-title">Explicabilite · Pourquoi le modele decide-t-il ?</div>
<div class="page-sub">Analyse SHAP, validation croisee temporelle et benchmark comparatif</div>
""")

tab_shap, tab_waterfall, tab_cv, tab_compare = st.tabs([
    "Importance des variables",
    "Analyse par transaction",
    "Validation croisee",
    "Benchmark des modeles",
])

# ────────────────────────────────────────────────────────────
# Tab 1 — SHAP Global Importance
# ────────────────────────────────────────────────────────────
with tab_shap:
    if not _SHAP_SUMMARY.exists():
        st.warning("Donnees SHAP non disponibles. Executez le pipeline d'entrainement.")
        st.stop()

    with open(_SHAP_SUMMARY) as f:
        shap_data = json.load(f)

    features_df = pd.DataFrame(shap_data["features"])
    n_features = len(features_df)

    col_ctrl, col_info = st.columns([1, 2])
    with col_ctrl:
        top_n = st.slider("Variables affichees", 5, min(30, n_features), 15, key="shap_top")
    with col_info:
        html(f'<div style="font-size:12px;color:#9a938b;padding-top:12px">'
             f'{n_features} variables analysees sur {shap_data.get("n_samples", 1000)} transactions</div>')

    top = features_df.head(top_n).iloc[::-1]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=top["mean_abs_shap"],
        y=top["feature"],
        orientation="h",
        marker=dict(
            color=top["mean_abs_shap"],
            colorscale=[[0, "#e8d9b0"], [0.4, "#c9a84c"], [1, "#c53030"]],
            line=dict(width=0),
        ),
        hovertemplate="<b>%{y}</b><br>Importance moyenne : %{x:.4f}<extra></extra>",
    ))
    fig.update_layout(**cl(
        height=max(380, top_n * 26),
        xaxis_title="Importance moyenne (mean |SHAP|)",
        yaxis_title="",
        margin=dict(l=200, r=30, t=10, b=45),
        plot_bgcolor="#faf7f2",
    ))
    fig.update_xaxes(gridcolor="#e5dfd4", zeroline=True, zerolinecolor="#ddd7cc")
    fig.update_yaxes(tickfont=dict(family="JetBrains Mono, monospace", size=11))
    st.plotly_chart(fig, use_container_width=True, theme=None)

    with st.expander("Methodologie SHAP"):
        html("""<div style="font-size:12.5px;color:#6b6560;line-height:1.75">
        L'approche <b>SHAP</b> (Lundberg & Lee, 2017) repose sur les valeurs de Shapley
        issues de la theorie des jeux cooperatifs. Pour chaque prediction, elle attribue
        a chaque variable une contribution marginale mesurant son impact sur la sortie du modele.<br><br>
        L'importance globale correspond a la moyenne des valeurs absolues SHAP sur l'echantillon
        d'evaluation. Les variables en tete du classement sont celles dont la variation modifie
        le plus la probabilite de fraude predite.
        </div>""")


# ────────────────────────────────────────────────────────────
# Tab 2 — Single Transaction Waterfall
# ────────────────────────────────────────────────────────────
with tab_waterfall:
    if not (_SHAP_VALUES.exists() and _SHAP_X.exists() and _SHAP_SUMMARY.exists()):
        st.warning("Donnees SHAP detaillees non disponibles.")
        st.stop()

    shap_vals = np.load(_SHAP_VALUES)
    shap_X = np.load(_SHAP_X)
    with open(_SHAP_SUMMARY) as f:
        shap_data = json.load(f)

    feature_names = [f["feature"] for f in shap_data["features"]]
    expected = shap_data["expected_value"]
    n_samples = shap_vals.shape[0]

    col_sel, col_space = st.columns([1, 2])
    with col_sel:
        idx = st.number_input("Transaction (index)", 0, n_samples - 1, 0)

    sv = shap_vals[idx]
    xv = shap_X[idx]
    prediction = expected + sv.sum()

    k1, k2, k3, k4 = st.columns(4)
    risk = "ELEVE" if prediction > 0.8 else "MODERE" if prediction > 0.5 else "FAIBLE"
    risk_color = {"ELEVE": "#c53030", "MODERE": "#c9a84c", "FAIBLE": "#48bb78"}[risk]
    k1.metric("Score predit", f"{prediction:.4f}")
    k2.metric("Base (E[f(x)])", f"{expected:.4f}")
    k3.metric("Contribution nette", f"{sv.sum():+.4f}")
    with k4:
        html(f'<div style="padding-top:8px"><span style="display:inline-block;padding:6px 16px;'
             f'border-radius:6px;font-weight:700;font-size:14px;'
             f'background:{risk_color}15;color:{risk_color};border:1px solid {risk_color}30">'
             f'Risque {risk.lower().replace("eleve","eleve").replace("faible","faible")}</span></div>')

    sorted_idx = np.argsort(np.abs(sv))[::-1]
    top_k = 15
    top_indices = sorted_idx[:top_k]

    names = [f"{feature_names[i]} = {xv[i]:.2g}" for i in top_indices]
    values = [sv[i] for i in top_indices]
    colors = ["#c53030" if v > 0 else "#c9a84c" for v in values]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=values[::-1],
        y=names[::-1],
        orientation="h",
        marker=dict(color=colors[::-1], line=dict(width=0)),
        hovertemplate="<b>%{y}</b><br>Contribution : %{x:+.4f}<extra></extra>",
    ))
    fig.update_layout(**cl(
        height=max(380, top_k * 28),
        xaxis_title="Contribution SHAP",
        margin=dict(l=230, r=30, t=10, b=45),
        plot_bgcolor="#faf7f2",
    ))
    fig.update_xaxes(gridcolor="#e5dfd4", zeroline=True, zerolinecolor="#9a938b", zerolinewidth=1.5)
    fig.update_yaxes(tickfont=dict(family="JetBrains Mono, monospace", size=10.5))
    st.plotly_chart(fig, use_container_width=True, theme=None)

    html("""<div style="font-size:11.5px;color:#9a938b;margin-top:-4px">
    Les contributions <span style="color:#c53030;font-weight:600">positives</span> augmentent
    la probabilite de fraude, les <span style="color:#c9a84c;font-weight:600">negatives</span>
    la diminuent. Le score predit = base + somme des contributions.</div>""")


# ────────────────────────────────────────────────────────────
# Tab 3 — Temporal Cross-Validation
# ────────────────────────────────────────────────────────────
with tab_cv:
    if not _CV_RESULTS.exists():
        st.warning("Resultats de validation croisee non disponibles.")
        st.stop()

    with open(_CV_RESULTS) as f:
        cv_data = json.load(f)

    st.write("")
    k1, k2, k3 = st.columns(3)
    k1.metric("AUC-PR", f"{cv_data['auc_pr_mean']:.4f}",
              f"± {cv_data['auc_pr_std']:.4f}")
    k2.metric("AUC-ROC", f"{cv_data['auc_roc_mean']:.4f}",
              f"± {cv_data['auc_roc_std']:.4f}")
    k3.metric("F1-Score", f"{cv_data['f1_mean']:.4f}",
              f"± {cv_data['f1_std']:.4f}")

    folds = pd.DataFrame(cv_data["folds"])

    fig = go.Figure()
    for metric, color, dash in [
        ("auc_pr", "#c9a84c", "solid"),
        ("auc_roc", "#1a1a1a", "dash"),
        ("f1", "#9a938b", "dot"),
    ]:
        fig.add_trace(go.Scatter(
            x=folds["fold"], y=folds[metric],
            mode="lines+markers", name=METRIC_LABELS.get(metric, metric),
            line=dict(color=color, width=2.5, dash=dash),
            marker=dict(size=8, line=dict(width=1.5, color="white")),
        ))
    fig.update_layout(**cl(
        height=360,
        xaxis=dict(title="Fold temporel", dtick=1),
        yaxis=dict(title="Score", range=[
            max(0, folds[["auc_pr", "auc_roc", "f1"]].min().min() - 0.05), 1.02]),
        legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center",
                    bgcolor="rgba(0,0,0,0)"),
        plot_bgcolor="#faf7f2",
    ))
    fig.update_xaxes(gridcolor="#e5dfd4")
    fig.update_yaxes(gridcolor="#e5dfd4")
    st.plotly_chart(fig, use_container_width=True, theme=None)

    st.dataframe(folds, use_container_width=True, hide_index=True,
                  column_config={
                      "fold": "Fold",
                      "train_size": st.column_config.NumberColumn("Entrainement", format="%d"),
                      "test_size": st.column_config.NumberColumn("Evaluation", format="%d"),
                      "train_fraud_pct": st.column_config.NumberColumn("Fraude (train)", format="%.2f %%"),
                      "test_fraud_pct": st.column_config.NumberColumn("Fraude (test)", format="%.2f %%"),
                      "auc_pr": st.column_config.ProgressColumn("AUC-PR", min_value=0, max_value=1, format="%.4f"),
                      "auc_roc": st.column_config.ProgressColumn("AUC-ROC", min_value=0, max_value=1, format="%.4f"),
                      "f1": st.column_config.ProgressColumn("F1", min_value=0, max_value=1, format="%.4f"),
                      "time_s": st.column_config.NumberColumn("Duree (s)", format="%.1f"),
                  })

    with st.expander("Protocole de validation"):
        html("""<div style="font-size:12.5px;color:#6b6560;line-height:1.75">
        La <b>validation croisee temporelle</b> (walk-forward) respecte l'ordre chronologique
        des transactions pour eviter toute fuite de donnees temporelles :<br><br>
        <div style="font-family:monospace;font-size:11px;color:#2d2a26;line-height:1.9;padding-left:8px">
        Fold 1 &nbsp;: [===train===][eval]&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;<br>
        Fold 2 &nbsp;: [======train======][eval]&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;&middot;<br>
        Fold 3 &nbsp;: [==========train==========][eval]&middot;&middot;&middot;&middot;<br>
        </div><br>
        A chaque fold, le modele est entraine exclusivement sur des donnees anterieures
        a la periode d'evaluation. L'ecart-type mesure la stabilite des performances
        dans le temps et constitue un indicateur de robustesse du modele.
        </div>""")


# ────────────────────────────────────────────────────────────
# Tab 4 — Model Benchmark
# ────────────────────────────────────────────────────────────
with tab_compare:
    if not _COMPARISON.exists():
        st.warning("Resultats de benchmark non disponibles.")
        st.stop()

    comp = pd.read_csv(_COMPARISON)
    if "split" in comp.columns:
        split_sel = st.radio(
            "Jeu d'evaluation",
            ["val", "test"],
            horizontal=True,
            format_func=lambda s: "Validation" if s == "val" else "Test (donnees non vues)",
        )
        comp = comp[comp["split"] == split_sel].reset_index(drop=True)

    metrics = ["auc_pr", "auc_roc", "f1", "precision", "recall"]
    display_metrics = [METRIC_LABELS[m] for m in metrics]

    fig = go.Figure()
    for _, row in comp.iterrows():
        name = row["model"]
        fig.add_trace(go.Bar(
            name=MODEL_LABELS.get(name, name),
            x=display_metrics,
            y=[row[m] for m in metrics],
            marker=dict(color=MODEL_COLORS.get(name, "#6b7280"),
                        line=dict(width=0)),
            text=[f"{row[m]:.3f}" for m in metrics],
            textposition="outside",
            textfont=dict(size=10),
        ))
    fig.update_layout(**cl(
        height=420,
        barmode="group",
        yaxis=dict(range=[0, 1.12], title="Score"),
        xaxis=dict(title=""),
        legend=dict(orientation="h", y=1.12, x=0.5, xanchor="center",
                    bgcolor="rgba(0,0,0,0)"),
        plot_bgcolor="#faf7f2",
        bargap=0.2,
        bargroupgap=0.08,
    ))
    fig.update_yaxes(gridcolor="#e5dfd4")
    st.plotly_chart(fig, use_container_width=True, theme=None)

    display_comp = comp.copy()
    display_comp["model"] = display_comp["model"].map(MODEL_LABELS).fillna(display_comp["model"])
    st.dataframe(
        display_comp[["model"] + metrics + ["threshold", "tp", "fp", "fn", "tn"]],
        use_container_width=True, hide_index=True,
        column_config={
            "model": "Modele",
            "auc_pr": st.column_config.ProgressColumn("AUC-PR", min_value=0, max_value=1, format="%.4f"),
            "auc_roc": st.column_config.ProgressColumn("AUC-ROC", min_value=0, max_value=1, format="%.4f"),
            "f1": st.column_config.ProgressColumn("F1-Score", min_value=0, max_value=1, format="%.4f"),
            "precision": st.column_config.ProgressColumn("Precision", min_value=0, max_value=1, format="%.4f"),
            "recall": st.column_config.ProgressColumn("Recall", min_value=0, max_value=1, format="%.4f"),
            "threshold": st.column_config.NumberColumn("Seuil", format="%.3f"),
            "tp": "VP", "fp": "FP", "fn": "FN", "tn": "VN",
        },
    )
