# Rapport d'implémentation — Phase 2
## FraudScore : Plateforme intelligente de détection de fraudes bancaires
### PFA 5IIR — 2026

**Auteurs** : Mohamed Lemine Ould Cheikh El Moustaphe, Aymen Nadir  
**Encadrante** : Prof. Houda Orchi  
**Date** : Décembre 2026

---

## Table des matières

1. [Introduction](#1-introduction)
2. [Architecture générale](#2-architecture-générale)
3. [Design System et interface utilisateur](#3-design-system-et-interface-utilisateur)
4. [Dashboard — Page principale](#4-dashboard--page-principale)
5. [Pages fonctionnelles](#5-pages-fonctionnelles)
6. [Responsive design](#6-responsive-design)
7. [Sécurité — Recommandations Cloudflare](#7-sécurité--recommandations-cloudflare)
8. [API FastAPI sécurisée](#8-api-fastapi-sécurisée)
9. [Pipeline ML](#9-pipeline-ml)
10. [Structure du projet](#10-structure-du-projet)
11. [Technologies utilisées](#11-technologies-utilisées)
12. [Contrôle d'accès par rôle](#12-contrôle-daccès-par-rôle)
13. [Migration vers React](#13-migration-vers-react)
14. [Corrections de sécurité post-audit](#14-corrections-de-sécurité-post-audit)
15. [Analyse critique du modèle](#15-analyse-critique-du-modèle)
16. [Suite de tests et mise en service](#16-suite-de-tests-et-mise-en-service)
17. [Synthèse — architecture et sécurité](#17-synthèse--architecture-et-sécurité)
18. [Conclusion](#18-conclusion)
19. [Fermeture de la boucle de contestation et garde-fous](#19-fermeture-de-la-boucle-de-contestation-et-garde-fous)
20. [Seconde liste de travaux](#20-seconde-liste-de-travaux)
21. [Système de notifications : persistance et interface](#21-système-de-notifications--persistance-et-interface)
22. [Écran « IA Metrics » : registre et comparaison des entraînements](#22-écran--ia-metrics--registre-et-comparaison-des-entraînements)
23. [Quatrième rôle : le responsable de cellule et l'écran de pilotage](#23-quatrième-rôle--le-responsable-de-cellule-et-lécran-de-pilotage)
24. [Scission des écrans : un écran, un métier](#24-scission-des-écrans--un-écran-un-métier)
25. [Chaque acteur dans son rôle : restrictions par rôle](#25-chaque-acteur-dans-son-rôle--restrictions-par-rôle)
26. [Mise à jour du rapport LaTeX après les sections 21 à 25](#26-mise-à-jour-du-rapport-latex-après-les-sections-21-à-25)
27. [Diagnostic complet et corrections](#27-diagnostic-complet-et-corrections)
28. [En-têtes de sécurité : afficher l'intention, pas la valeur](#28-en-têtes-de-sécurité--afficher-lintention-pas-la-valeur)
29. [Administration d'un compte : défauts relevés et corrigés](#29-administration-dun-compte--défauts-relevés-et-corrigés)
30. [Réinitialisation du mot de passe par code à six chiffres](#30-réinitialisation-du-mot-de-passe-par-code-à-six-chiffres)
31. [Affichage du mot de passe saisi](#31-affichage-du-mot-de-passe-saisi)
32. [« Failed to fetch » : IPv6 et résolution de `localhost`](#32--failed-to-fetch--ipv6-et-résolution-de-localhost)
33. [Test du contrat de communication front ↔ API](#33-test-du-contrat-de-communication-front--api)
34. [Audit des mécanismes de sécurité : cinq défauts, quatre corrigés ici](#34-audit-des-mécanismes-de-sécurité--cinq-défauts-quatre-corrigés-ici)
35. [La confirmation de réinitialisation n'avait jamais abouti](#35-la-confirmation-de-réinitialisation-navait-jamais-abouti)
36. [La suite de tests ne dépend plus d'un serveur lancé](#36-la-suite-de-tests-ne-dépend-plus-dun-serveur-lancé)
37. [Une erreur serveur se présente enfin comme une erreur serveur](#37-une-erreur-serveur-se-présente-enfin-comme-une-erreur-serveur)
38. [`/predict` n'avait jamais rendu un score](#38-predict-navait-jamais-rendu-un-score)
39. [Un schéma d'architecture, et ce qu'il a fallu vérifier pour l'écrire](#39-un-schéma-darchitecture-et-ce-quil-a-fallu-vérifier-pour-lécrire)
40. [`--host ::` ne rendait l'API joignable qu'en IPv6](#40---host--ne-rendait-lapi-joignable-quen-ipv6)
41. [Trois corrections d'architecture, et une quatrième que la première a révélée](#41-trois-corrections-darchitecture-et-une-quatrième-que-la-première-a-révélée)
42. [Les trois corrections d'architecture restantes](#42-les-trois-corrections-darchitecture-restantes)
43. [La déconnexion laissait un onglet orphelin derrière elle](#43-la-déconnexion-laissait-un-onglet-orphelin-derrière-elle)
44. [Le correctif précédent était incomplet : Streamlit impose `_blank`](#44-le-correctif-précédent-était-incomplet--streamlit-impose-_blank)

---

## 1. Introduction

Ce rapport documente l'ensemble des implémentations réalisées dans la Phase 2 du projet FraudScore. La Phase 1 avait posé les bases conceptuelles (analyse du dataset PaySim, choix des algorithmes, architecture cible). La Phase 2 concrétise ces choix à travers :

- Un **dashboard interactif** Streamlit avec un design system professionnel
- Un **pipeline ML complet** (prétraitement, entraînement, évaluation, explicabilité)
- Une **API REST sécurisée** FastAPI avec authentification JWT
- Une **couche de sécurité** conforme aux recommandations Cloudflare
- Un **design responsive** adapté aux différentes tailles d'écran

Le projet a été renommé de FraudGuard à **FraudScore** pour mieux refléter la dimension scoring/notation du système.

---

## 2. Architecture générale

```
FraudScore/
├── frontend/                   # React (Vite) — authentification
│   └── src/
│       ├── components/Login.jsx, Logo.jsx, Layout.jsx
│       ├── pages/              # Écrans portés, non routés (section 13.6)
│       ├── api/client.js       # CSRF double-submit + JWT
│       └── styles/tokens.css   # Design system en variables CSS
├── dashboard/                  # Streamlit — les écrans d'analyse
│   ├── app.py                  # Accueil, adapté au rôle
│   ├── pages/                  # 8 sous-pages
│   │   ├── 1_Transactions.py … 5_Explainability.py   # analyse
│   │   ├── 6_Supervision.py    # administration (5 onglets)
│   │   └── 7_Mes_Operations.py, 8_Mes_Alertes.py     # espace client
│   └── utils/
│       ├── auth.py             # Session, remise React → Streamlit
│       ├── data_provider.py    # Client de l'API (123 lignes)
│       ├── client_space.py     # Vues du rôle client
│       ├── workload.py         # Plan de charge de l'analyste
│       └── style.py            # Design system (868 lignes)
├── src/                        # Backend, sécurité et ML
│   ├── api/
│   │   ├── main.py             # FastAPI (763 lignes)
│   │   ├── security.py         # Jetons, sessions, verrouillages (682 lignes)
│   │   ├── authz.py            # **Source unique des règles d'accès**
│   │   └── schemas.py, fraud_service.py
│   ├── db/
│   │   ├── database.py         # Alertes (SQLite)
│   │   ├── session_store.py    # Sessions persistées, identifiants hachés
│   │   └── security_store.py   # Verrouillages, révocations, audit
│   ├── models/, preprocessing/, graph/
│   ├── retrain_without_leak.py # Réentraînement sans la famille fuitée
│   ├── audit_leakage.py        # Audit du pouvoir discriminant
│   ├── compare_algorithms.py   # Comparaison d'algorithmes
│   ├── gnn_prototype.py        # Prototype GraphSAGE
│   └── rebuild_dashboard_sample.py
├── tests/                      # 71 tests (pytest)
├── models/, data/
└── requirements.txt
```

**Volume de code** : environ **9 400 lignes Python** (dashboard, API, ML, tests) et
**1 000 lignes** pour le front React.

### 2.1 Chaîne d'exécution

```
Navigateur ──> React (5173)          authentification
                 │  jeton de remise à usage unique
                 ▼
           Streamlit (8501)         les 10 écrans
                 │  jeton JWT porté à chaque appel
                 ▼
            FastAPI (8010)           autorisation + données
                 │
                 ▼
     SQLite (alerts.db, security.db) + parquet + modèle
```

Le dashboard **ne lit plus aucune donnée directement** : tout transite par l'API, qui
applique les règles de `src/api/authz.py` (sections 14.9 et 14.12).

---

## 3. Design System et interface utilisateur

### 3.1 Palette de couleurs — Warm Beige/Gold

Le design system est centralisé dans `dashboard/utils/style.py` et utilise une palette chaleureuse beige/or inspirée de dashboards de référence professionnels.

| Token CSS | Valeur | Usage |
|-----------|--------|-------|
| `GOLD` | `#c9a84c` | Couleur primaire, accents, navigation active |
| `GOLD_LIGHT` | `#f5edda` | Cellules heatmap faible intensité |
| `GOLD_BG` | `#fdf8ef` | Fond des KPI ambre, badges modérés |
| `BG` | `#f5f0e8` | Arrière-plan principal |
| `CARD_BG` | `#ffffff` | Fond des cartes |
| `BORDER` | `#e5dfd4` | Bordures de cartes et tables |
| `TEXT_PRIMARY` | `#1a1a1a` | Texte principal |
| `TEXT_SECONDARY` | `#6b6560` | Texte secondaire |
| `TEXT_MUTED` | `#9a938b` | Texte atténué, labels |
| Rouge alerte | `#c53030` | Fraudes, risque élevé |
| Vert succès | `#48bb78` | Risque faible, confirmations |

### 3.2 Configuration Streamlit (`.streamlit/config.toml`)

```toml
[theme]
base = "light"
primaryColor = "#c9a84c"        # Gold — widgets natifs (sliders, selectbox, etc.)
backgroundColor = "#f5f0e8"      # Beige chaud
secondaryBackgroundColor = "#ece7de"  # Sidebar
textColor = "#1a1a1a"

[client]
showSidebarNavigation = false    # Navigation custom via style.py
toolbarMode = "minimal"
```

La propriété `primaryColor` contrôle la couleur de tous les widgets natifs Streamlit (filtres, multiselect, toggles, sliders), assurant une cohérence totale avec le design system.

### 3.3 Composants CSS implémentés

Le fichier `style.py` exporte une constante `GLOBAL_CSS` injectée via `st.markdown(GLOBAL_CSS, unsafe_allow_html=True)` sur chaque page. Les composants suivants sont définis :

| Composant | Classe CSS | Description |
|-----------|-----------|-------------|
| **KPI Sparkline** | `.kpi-ref` | Carte avec icône circulaire, valeur 36px bold, sparkline SVG, delta avec flèche |
| **KPI classique** | `.kpi-card` | Carte colorée avec label, valeur, delta (variantes : pink, blue, amber, green, purple) |
| **Heatmap** | `.hm-table` | Table avec `border-collapse:separate; border-spacing:3px` pour cellules arrondies, gradient gold |
| **Barres horizontales** | `.hbar-wrap` | Label (110px) + track + valeur, style compact |
| **Matrice colorée** | `.matrix-table` | Cellules good/warn/bad/neutral avec fond coloré |
| **Table de données** | `.fr-table` | Table responsive avec header sticky, hover row |
| **Navigation pill** | `.sb-brand`, `.sb-section` | Logo gradient, profil utilisateur, sections avec séparateur |
| **Badges** | `.badge-eleve/modere/faible` | Pills colorées par niveau de risque |
| **Chat** | `.msg-row`, `.msg-bubble` | Bulles de chat avec avatars gradient |
| **Card headers** | `.card-head` | Titre + sous-titre italique + tag droit |
| **Info circle** | `.info-circle` | Icône fixée en bas à gauche |
| **Toolbar** | `.tb-btn`, `.tb-info` | Boutons toggle et icônes d'info |

### 3.4 Navigation sidebar

La fonction `sidebar_nav()` dans `style.py` génère dynamiquement :

1. **Logo FraudScore** — SVG shield avec gradient `#d4b050 → #9a7a1c`
2. **Profil utilisateur** — Avatar avec indicateur en ligne (vert), nom, rôle, badge ADMIN
3. **Liens de navigation** — pages filtrées selon le rôle (7 pour l'administrateur, 6 pour l'analyste, 3 pour le client), icônes Material, pilule dorée active (`background: #c9a84c; color: #fff`)
4. **Badge d'alertes** — Compteur rouge sur le lien "Alertes" via `::after` pseudo-élément
5. **Aperçu live** — 3 barres de progression (transactions, fraudes, alertes en attente)
6. **Footer** — Version et année

La détection de la page active utilise `inspect.stack()` pour identifier le fichier appelant et applique le style actif via un sélecteur CSS `a[href="..."]`.

### 3.5 Plotly chart theme

La fonction `cl(**overrides)` fournit un layout Plotly cohérent :

```python
colorway = ["#c9a84c", "#1a1a1a", "#9a938b", "#c53030", "#48bb78", "#805ad5"]
plot_bgcolor = "#ffffff"
gridcolor = "#f2ede5"
hoverlabel = dict(bgcolor="white", bordercolor="#e5dfd4")
```

---

## 4. Dashboard — Page principale

**Fichier** : `dashboard/app.py` (383 lignes)

### 4.1 KPI Cards avec sparklines

4 cartes en ligne, chacune contenant :

- **Icône SVG circulaire** (alerte, clipboard, bell, euro)
- **Valeur principale** en 36px bold
- **Sparkline SVG** générée dynamiquement depuis un tableau numpy (31 bins temporels)
- **Delta** avec flèche directionnelle (up/down/flat)

La fonction `spark_svg(data, color, w, h)` génère un SVG inline avec un polygone rempli (opacity 0.10) et une polyline pour la courbe.

### 4.2 Graphique d'évolution (trend chart)

- **Type** : `go.Scatter` avec fill "tozeroy"
- **Lissage** : Rolling mean (fenêtre 3, centrée)
- **Ligne cible** : Moyenne en pointillés noirs
- **Bullets** : Moyenne/jour, pic, score moyen

### 4.3 Barres horizontales — Concentration de fraude

Distribution de la fraude par type de transaction (`TRANSFER`, `CASH_OUT`, etc.) avec pourcentage de fraude par type et barres proportionnelles dorées.

### 4.4 Heatmap temporelle

Table HTML avec cellules arrondies (border-spacing: 3px) montrant le volume de transactions par semaine × tranche horaire (6 bins de 4h). Le gradient va de `#faf7f2` (faible) à `#c9a84c` (fort, fond doré avec texte blanc).

### 4.5 Donut chart — Répartition par risque

`go.Pie` avec `hole=0.6`, annotation centrale (total), légende custom HTML avec carrés colorés.

### 4.6 Matrice des scores

Table HTML `matrix-table` croisant type d'opération × niveau de risque. Les cellules `matrix-cell-bad` (risque élevé, score > 0.7) apparaissent en rouge plein (`background: #c53030; color: #fff`).

### 4.7 Top 5 alertes + Table TOP 10

- Mini-barres pour les 5 alertes les plus critiques
- Table complète TOP 10 avec colonnes : ID, compte émetteur, type, montant, score (cellule colorée), statut (pill), barre de niveau

---

## 5. Pages fonctionnelles

### 5.1 Transactions (`1_Transactions.py`)

- **Filtres avancés** : multiselect type, risque, slider montant, recherche texte
- **4 KPI** : nombre de transactions filtrées, fraudes, score moyen, montant total
- **Histogramme** : distribution des scores ML par niveau de risque
- **Box plot** : score ML par type de transaction
- **DataTable interactive** : sélection single-row avec détail expandé (transaction, comptes, score)

### 5.2 Alertes (`2_Alertes.py`)

- **Gestion des alertes** : changement de statut, assignation d'analyste, commentaires
- **Graphiques** : répartition par statut (donut), évolution temporelle (bar chart)
- **Table interactive** avec badges de risque colorés

### 5.3 Graphe transactionnel (`3_Graphe.py`)

- **Visualisation NetworkX → Plotly** : graphe interactif des transactions suspectes
- **Inspecteur de compte** : analyse des flux entrants/sortants d'un compte
- **Détection de patterns** : cycles, fan-out, fan-in, comptes mules
- **Couleurs de risque** : `ELEVE=#c53030`, `MODERE=#c9a84c`, `FAIBLE=#9a938b`

### 5.4 Assistant interactif (`4_Assistant.py`)

- **Interface chat** avec bulles stylisées (gradient doré pour utilisateur, blanc pour bot)
- **Modes d'analyse** : Général, Alerte spécifique, Compte
- **Réponses contextuelles** : statistiques, risques, patterns, recommandations
- **En-tête** : "FraudScore — Analyse interactive" avec indicateur d'activité

### 5.5 Explicabilité (`5_Explainability.py`)

- **Importance des variables** : valeurs SHAP globales, la grille de lecture du score
- **Analyse par transaction** : waterfall SHAP d'un dossier, contributions positives et négatives

> Les onglets *Validation croisée* et *Benchmark des modèles* ont été retirés de cet écran :
> ils relevaient du niveau modèle et faisaient double emploi avec l'écran IA Metrics
> (section 24).

---

## 6. Responsive design

**Fichier** : `dashboard/utils/style.py` — section `@media` queries

4 breakpoints implémentés pour une adaptation fluide :

| Breakpoint | Cible | Adaptations clés |
|------------|-------|-------------------|
| **≤ 1200px** | Grand écran | Padding réduit, KPI value 28px, labels compacts |
| **≤ 992px** | Tablette | KPI 2/ligne (`flex: 1 1 calc(50% - 8px)`), sidebar 220px, tables scrollables horizontalement |
| **≤ 768px** | Petite tablette | Tout en colonne unique, stat-row empilé verticalement, sidebar max 80vw |
| **≤ 480px** | Téléphone | Layout minimal, KPI value 20px, tables très compactes (min-width + scroll) |

### Points techniques notables :

- **Columns Streamlit** : `[data-testid="stHorizontalBlock"]` avec `flex-wrap: wrap !important` pour le stacking
- **Tables larges** : `overflow-x: auto; -webkit-overflow-scrolling: touch` avec `min-width` pour préserver la lisibilité
- **Scrollbar custom** : scrollbar dorée discrète (6px, `#ddd7cc`) via `::-webkit-scrollbar`
- **Sidebar adaptative** : collapse automatique sur mobile, max `80vw` quand ouverte

---

### 6.3 Filtres : un filtre vide ne doit pas tout masquer

La page Transactions affichait « Aucune transaction ne correspond à ces filtres » avec
les compteurs à zéro, alors que les 5 000 transactions étaient bien chargées. Les
sélecteurs **Type** et **Risque** étaient simplement vides — `isin([])` ne retient aucune
ligne.

**La cause tient au fonctionnement de Streamlit** : l'état d'un widget est conservé d'une
visite à l'autre dans la session du navigateur. Une sélection vidée une fois — par
inadvertance, ou parce que les options étaient momentanément absentes lors d'un
rechargement de données — le restait ensuite, et la page paraissait cassée alors que
seules les cases avaient été décochées.

Un filtre vide est désormais interprété comme **« aucune restriction »** plutôt que comme
« ne rien afficher » :

```python
if not types_sel:
    types_sel = TOUS_TYPES
if not risks_sel:
    risks_sel = TOUS_RISQUES
```

C'est aussi la convention la plus courante dans les interfaces d'analyse : décocher tout
revient à ne pas filtrer. Le message d'absence de résultat ne mentionne plus le type ni
le risque, qui ne peuvent plus en être la cause, et renvoie vers les deux seuls critères
encore restrictifs — la plage de montant et la recherche de compte.

**Vérification.** Les quatre combinaisons de sélections vides ou partielles appliquent
bien le périmètre attendu. La page affiche 5 000 transactions à l'ouverture, et 77 après
recherche du compte `C803116137`. Le pilotage du widget lui-même n'a pas pu être
automatisé — le harnais de test ne parvient pas à retirer les étiquettes du sélecteur
multiple —, la logique a donc été validée séparément.

### 6.4 Logo

Le logo initial — un bouclier portant une coche — était le symbole générique de tout
produit de sécurité : il ne disait rien de la détection de fraude, ni du scoring, ni de la
marque. Il a été remplacé par un dessin qui encode les deux moitiés du nom.

**Construction.** Un arc de jauge ouvert en bas, terminé par un curseur circulaire, évoque
le *score* de risque ; le `S` de la marque en occupe le centre. Le tracé est défini sur une
grille 24 × 24, en traits (`stroke`) plutôt qu'en aplats, afin de rester lisible aux
petites tailles.

```html
<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round">
  <path d="M5.64 18.36A9 9 0 1 1 18.36 18.36" opacity=".5"/>   <!-- arc de jauge -->
  <circle cx="18.36" cy="18.36" r="1.7" fill="#fff" stroke="none"/>  <!-- curseur -->
  <path d="M15.1 8.6c0-1.5-1.4-2.3-3.1-2.3s-3.1.8-3.1 2.2c0 3 6.4 1.9 6.4 5
           0 1.5-1.5 2.3-3.3 2.3s-3.2-.8-3.2-2.2" stroke-width="2.2"/>  <!-- S -->
</svg>
```

**Déclinaisons.** Le logo est appliqué aux quatre emplacements de la marque : écran de
connexion React, écran de redirection, écran de connexion Streamlit et barre latérale. Une
variante sur fond or plein sert de favicon (`frontend/public/favicon.svg`), et l'onglet du
navigateur porte désormais le titre « FraudScore ».

**Lisibilité.** Le dessin a été contrôlé à 16, 32 et 64 px : l'arc et le `S` restent
distincts à 16 px, taille à laquelle le bouclier précédent devenait illisible. Ce critère
avait guidé le choix de cette piste plutôt qu'un motif de graphe de transactions, plus
évocateur mais trop dense en favicon.

### 6.5 Animation de la marque

Le `S` de **FraudScore** est mis en valeur dans les deux applications : agrandi à 1,45 em,
rempli d'un dégradé or appliqué au texte (`background-clip: text`), il entre en scène au
chargement puis est balayé par un reflet toutes les 4,5 secondes.

```css
.auth-s {
    background: linear-gradient(100deg, #b8942e, #d4b050, #fff4d2, #d4b050, #9a7a1c);
    background-size: 280% 100%;
    background-clip: text;
    color: transparent;
    animation: s-entree 900ms cubic-bezier(.2,.9,.25,1.2) both,
               s-reflet 4.5s ease-in-out 900ms infinite;
}
```

L'animation est désactivée pour les utilisateurs ayant exprimé la préférence système
`prefers-reduced-motion: reduce`, une animation en boucle pouvant gêner les personnes
sensibles au mouvement.

Vérification en navigateur : l'animation d'entrée est à l'état `finished` et le reflet à
l'état `running` sur l'écran de connexion React (`40,5 px`), les deux animations étant
également présentes sur la marque de la barre latérale Streamlit (`23,2 px`).

---

### 6.6 Repli de la barre latérale

Le repli de la barre latérale laissait une bande vide de 260 px sur la gauche : la page
paraissait déformée et la zone principale ne récupérait pas l'espace libéré.

**Cause.** Le CSS imposait la largeur en toutes circonstances :

```css
section[data-testid="stSidebar"] { min-width: 260px !important; max-width: 260px !important; }
```

Au repli, Streamlit translate la barre hors de l'écran (`transform: translateX(-256px)`)
mais ne modifie pas sa largeur. La déclaration `!important` empêchait donc la mise en page
de reprendre les 260 px, qui restaient réservés à un élément devenu invisible.

**Correction.** La largeur n'est plus imposée que dans l'état déployé, l'attribut
`aria-expanded` servant de discriminant :

```css
section[data-testid="stSidebar"][aria-expanded="true"]  { min-width: 260px !important; max-width: 260px !important; }
section[data-testid="stSidebar"][aria-expanded="false"] { min-width: 0 !important;     max-width: 0 !important; }
```

Les deux règles des points de rupture tablette et mobile présentaient le même défaut et
ont été corrigées de la même manière.

**Vérification** (navigateur réel, mesures en pixels) :

| Largeur de fenêtre | Déployée | Repliée |
|---|---|---|
| 1440 px | barre 260, contenu 260 → 1180 | barre 0, contenu 0 → 1440 |
| 1200 px | barre 260, contenu 260 → 940 | barre 0, contenu 0 → 1200 |
| 900 px | barre 220, contenu 220 → 680 | barre 0, contenu 0 → 900 |

---

## 7. Sécurité — Recommandations Cloudflare

**Fichier** : `src/api/security.py` (514 lignes)

L'ensemble des recommandations de sécurité Cloudflare pour les applications web a été implémenté dans un module dédié. Voici les 17 mesures de sécurité actives. Les sections 7.18 a 7.21 presentent l'audit de verification de ces mesures, les ecarts constates, le perimetre reel couvert par le code et l'authentification du dashboard.

### 7.1 Authentification JWT (JSON Web Tokens)

```
Algorithme : HS256
Access token  : expiration 15 minutes
Refresh token : expiration 24 heures
```

- **Double token** : access token court (15min) + refresh token long (24h)
- **Rotation automatique** : à chaque refresh, l'ancien refresh token est révoqué
- **Claims sécurisés** : `sub` (user ID), `role`, `type` (access/refresh), `jti` (unique ID), `iat`, `exp`
- **Token revocation store** : ensemble en mémoire des JTI révoqués (Redis en production)

### 7.2 Protection CSRF (Cross-Site Request Forgery)

**Pattern** : Double-submit cookie

1. Le serveur envoie un cookie `fraudscore_csrf` (`HttpOnly=false` pour lecture JS)
2. Le client renvoie la valeur dans le header `X-CSRF-Token`
3. Le middleware valide la correspondance via `hmac.compare_digest()` (timing-safe)
4. Les méthodes sûres (`GET`, `HEAD`, `OPTIONS`) sont exemptées

### 7.3 Rate Limiting (limitation de débit)

```
Limite    : 100 requêtes / 60 secondes (par IP)
Algorithme : Sliding window
```

- **Par IP** : détection via `CF-Connecting-IP` → `X-Forwarded-For` → `request.client.host`
- **Headers de réponse** : `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
- **Réponse 429** : `Too Many Requests` avec header `Retry-After: 60`

### 7.4 Protection contre la force brute

```
Tentatives max : 5
Verrouillage   : 15 minutes (par IP)
```

- Compteur par IP des tentatives échouées dans une fenêtre glissante
- Après 5 échecs : blocage total du login pendant 15 minutes
- Réponse 429 avec `Retry-After` indiquant le temps restant
- Reset automatique après login réussi

### 7.5 Headers de sécurité HTTP

8 headers injectés sur chaque réponse via `SecurityHeadersMiddleware` :

| Header | Valeur | Protection |
|--------|--------|------------|
| `X-Content-Type-Options` | `nosniff` | Empêche le MIME sniffing |
| `X-Frame-Options` | `DENY` | Empêche le clickjacking (iframe) |
| `X-XSS-Protection` | `0` | Désactivé (CSP le remplace) |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Limite les fuites de referrer |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()...` | Bloque les API sensibles |
| `Cache-Control` | `no-store, no-cache, must-revalidate, private` | Pas de mise en cache de données sensibles |
| `Pragma` | `no-cache` | Compatibilité HTTP/1.0 |
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; frame-ancestors 'none'...` | Prévention XSS et injection |

### 7.6 HSTS (HTTP Strict Transport Security)

Activé en mode production :

```
Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
```

Force le navigateur à n'utiliser que HTTPS pendant 1 an, avec inclusion de tous les sous-domaines et éligibilité à la preload list de Chrome/Firefox.

### 7.7 Gestion des sessions

```
Idle timeout    : 30 minutes d'inactivité
Absolute timeout : 8 heures maximum
```

- **Fingerprint** : hash SHA-256 de IP + User-Agent + Accept-Language
- **Détection de hijacking** : si le User-Agent change en cours de session → destruction immédiate
- **Nettoyage automatique** : `cleanup_expired_sessions()` au shutdown de l'API

### 7.8 Hachage de mots de passe

```
Algorithme : bcrypt
Rounds     : 12
Librairie  : passlib avec auto-upgrade
```

Les mots de passe ne sont jamais stockés en clair. `passlib` gère automatiquement la migration vers des rounds plus élevés si nécessaire.

### 7.9 Sanitisation des entrées

Le module `sanitize_input()` détecte et bloque :

- **XSS** : `<script>`, `javascript:`, `on*=` handlers, `<iframe>`, `<object>`
- **SQL injection** : `UNION SELECT`, `DROP TABLE`, `INSERT INTO`, `DELETE FROM`
- **Code execution** : `exec()`, `eval()`, `alert()`, `document.`
- **Null bytes** : supprimés silencieusement
- **Longueur** : tronqué à 500 caractères par défaut

### 7.10 CORS restrictif

Avant (vulnérable) :
```python
allow_origins=["*"]  # DANGEREUX : accepte toute origine
```

Après (sécurisé) :
```python
allow_origins=["http://localhost:8501", "http://localhost:8000"]
allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"]
allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"]
```

### 7.11 Trusted Host Middleware

Whitelist des hôtes autorisés pour prévenir les attaques host header injection :

```python
allowed_hosts=["localhost", "127.0.0.1", "*.fraudscore.local"]
```

### 7.12 Cookies sécurisés

| Cookie | HttpOnly | Secure | SameSite | Path | Max-Age |
|--------|----------|--------|----------|------|---------|
| `fraudscore_access` | ✅ | Prod only | Strict | `/` | 15min |
| `fraudscore_refresh` | ✅ | Prod only | Strict | `/api/auth/refresh` | 24h |
| `fraudscore_csrf` | ❌ (JS read) | Prod only | Strict | `/` | 1h |

Le refresh token est scopé uniquement au path `/api/auth/refresh` pour limiter son exposition.

### 7.13 Audit logging

Chaque requête est loguée avec :

```
AUDIT | POST /predict | ip=192.168.1.1 | status=200 | 45.3ms | ua=Mozilla/5.0...
```

### 7.14 Contrôle d'accès basé sur les rôles (RBAC)

```python
@app.get("/api/admin/sessions")
async def admin_sessions(user = Depends(require_role("admin"))):
    ...
```

Deux rôles : `admin` (accès complet) et `analyst` (opérations standard).

### 7.15 Désactivation des docs en production

```python
docs_url="/docs" if not IS_PRODUCTION else None
redoc_url="/redoc" if not IS_PRODUCTION else None
openapi_url="/openapi.json" if not IS_PRODUCTION else None
```

Les endpoints Swagger/ReDoc sont masqués en production pour réduire la surface d'attaque.

### 7.16 Request fingerprinting

```python
def request_fingerprint(request):
    raw = f"{ip}:{user_agent}:{accept_language}"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]
```

Chaque réponse inclut un `X-Request-ID` pour le traçage et la détection d'anomalies.

### 7.17 Configuration par variables d'environnement

Aucun secret n'est hardcodé. Toutes les valeurs sensibles proviennent de l'environnement :

| Variable | Défaut | Description |
|----------|--------|-------------|
| `FRAUDGUARD_SECRET_KEY` | Généré aléatoirement | Clé de signature JWT access |
| `FRAUDGUARD_REFRESH_SECRET` | Généré aléatoirement | Clé de signature JWT refresh |
| `FRAUDGUARD_ENV` | `development` | Mode d'exécution |
| `ALLOWED_ORIGINS` | `localhost:8501,8000` | Origins CORS |
| `MAX_LOGIN_ATTEMPTS` | `5` | Tentatives avant lockout |
| `RATE_LIMIT_REQUESTS` | `100` | Requêtes max par fenêtre |
| `SESSION_IDLE_TIMEOUT` | `1800` | Timeout inactivité (30min) |

### 7.18 Audit de conformite — verification empirique

Les 17 mesures ci-dessus sont presentes dans le code. Pour verifier qu'elles sont
reellement **actives a l'execution**, un audit en deux volets a ete mene :

**Volet 1 — tests unitaires des primitives** : 62 assertions executees directement
contre les fonctions de `src/api/security.py` (bcrypt, JWT, sessions, CSRF, rate
limit, lockout, sanitisation, schemas Pydantic).

**Volet 2 — tests boite noire sur l'API** : instance `uvicorn` lancee sur un port
dedie (8010 en mode `development`, 8011 avec `FRAUDGUARD_ENV=production`), puis
31 requetes `curl` / `requests` verifiant les reponses HTTP reelles.

#### Tableau de conformite

| Mesure Cloudflare | Implementation dans FraudScore | Fichier:ligne | Statut verifie | Preuve |
|---|---|---|---|---|
| Hachage des mots de passe | bcrypt, cost 12, via passlib | `security.py:68-80` | **Conforme** | Deux appels a `hash_password()` sur le meme mot de passe donnent deux hashs distincts prefixes `$2b$12$` ; `verify_password()` accepte le bon mot de passe et refuse le mauvais |
| Jetons d'acces courts | JWT HS256, `exp` a 15 min | `security.py:98-125` | **Conforme** | Un jeton forge avec `expires_delta=-10s` est refuse : `401 Invalid token: Signature has expired` |
| Integrite des jetons | Verification de signature HS256 | `security.py:116` | **Conforme** | Jeton dont les 3 derniers caracteres sont modifies -> `401 Signature verification failed` ; `curl -H "Authorization: Bearer not.a.jwt" /stats` -> `401` |
| Separation access / refresh | Deux secrets distincts + claim `type` | `security.py:42-43, 117, 131` | **Conforme** | `curl -H "Authorization: Bearer <refresh_token>" /stats` -> `401` ; `decode_refresh_token(access_token)` -> `401` |
| Revocation de jetons | Store de `jti` revoques | `security.py:141-150` | **Partiel** | `revoke_token(jti)` puis `is_token_revoked(jti)` -> `True`, mais seul `get_current_user()` consulte le store (voir ecart E-2 et E-3) |
| Rotation du refresh token | Ancien `jti` revoque a chaque refresh | `main.py:330-338` | **Non effectif** | Le meme refresh token rejoue deux fois de suite renvoie `200` les deux fois : `decode_refresh_token()` ne consulte jamais `is_token_revoked()` (ecart E-2) |
| Sessions avec timeout d'inactivite | `last_activity` + 30 min | `security.py:182-185` | **Conforme** | `last_activity` recule de 1801 s -> `validate_session()` renvoie `None` et purge la session |
| Sessions avec timeout absolu | `created_at` + 8 h | `security.py:187-190` | **Conforme** | `created_at` recule de 28801 s -> `validate_session()` renvoie `None` |
| Detection de detournement de session | Comparaison du hash du User-Agent | `security.py:192-196` | **Conforme** | Meme `session_id` avec un autre User-Agent -> `None` + session detruite cote serveur |
| Protection CSRF | Double-submit cookie, `hmac.compare_digest` | `security.py:243-253`, `main.py:134-148` | **Conforme** | `POST /api/auth/login` sans en-tete -> `403 CSRF token missing or invalid` ; avec un `X-CSRF-Token` ne correspondant pas au cookie -> `403` ; avec cookie et en-tete concordants -> `200` ; `GET` exempte |
| Rate limiting par IP | Fenetre glissante 100 req / 60 s | `security.py:270-282`, `main.py:106-126` | **Conforme** | 100 appels successifs a `check_rate_limit()` acceptes, le 101e refuse ; en HTTP, la 429 arrive une fois le quota de la fenetre consomme, avec `Retry-After: 60` |
| En-tetes de quota | `X-RateLimit-Limit/Remaining/Reset` | `security.py:285-296` | **Partiel** | Les trois en-tetes sont bien renvoyes sur chaque reponse (`X-RateLimit-Remaining` decroit a chaque appel), mais `X-RateLimit-Reset` vaut l'instant courant et non la fin de fenetre (ecart E-4) |
| Verrouillage anti-force brute | 5 echecs / 15 min par IP | `security.py:303-325`, `main.py:271-278` | **Conforme** | 6 `POST /api/auth/login` avec un mauvais mot de passe : les 5 premiers renvoient `401`, le 6e `429 Account locked. Retry in 899 seconds.` ; apres vieillissement de la fenetre, `is_login_locked()` repasse a `False` |
| En-tetes de securite HTTP | 8 en-tetes injectes par middleware | `security.py:332-354`, `main.py:84-98` | **Conforme** | `curl -D - /health` renvoie effectivement `x-content-type-options`, `x-frame-options`, `x-xss-protection`, `referrer-policy`, `permissions-policy`, `cache-control`, `pragma` et `content-security-policy` — y compris sur une reponse `429` |
| HSTS | `max-age=31536000; includeSubDomains; preload` | `security.py:356`, `main.py:93-94` | **Conforme** | Absent en `development` ; present avec `FRAUDGUARD_ENV=production` |
| CSP | `default-src 'self'`, `frame-ancestors 'none'` | `security.py:343-353` | **Partiel** | En-tete bien renvoye, mais `style-src` autorise `'unsafe-inline'` (ecart E-5) |
| CORS restrictif | Liste blanche d'origines | `main.py:241-249` | **Conforme** | Preflight depuis `https://evil.com` -> aucune en-tete `access-control-allow-origin` ; depuis `http://localhost:8501` -> `access-control-allow-origin: http://localhost:8501` |
| Protection Host header | `TrustedHostMiddleware` | `main.py:251-254` | **Non effectif** | `curl -H "Host: evil.com"` renvoie bien `400`, mais la configuration livree fait echouer **toutes** les requetes en `500` (anomalie bloquante A-1) |
| Cookies securises | `HttpOnly`, `Secure`, `SameSite=Strict`, path scope | `security.py:478-502` | **Conforme** | `Set-Cookie` observes : `fraudguard_access` et `fraudguard_refresh` en `HttpOnly; SameSite=strict`, le refresh limite a `Path=/api/auth/refresh` ; le flag `Secure` apparait bien en mode production |
| Authentification obligatoire | `Depends(get_current_user)` | `main.py:390-522` | **Conforme** | `GET /stats` sans en-tete `Authorization` -> `401 Missing authentication token` ; avec un access token valide -> `200` |
| RBAC | `require_role("admin")` | `security.py:463-471`, `main.py:530-563` | **Conforme** | `GET /api/admin/sessions` avec le jeton `analyst` -> `403 Role 'analyst' not authorized` ; avec le jeton `admin` -> `200` |
| Sanitisation des entrees | Liste noire d'expressions regulieres | `security.py:363-388` | **Partiel** | 11 charges XSS et SQLi bloquees en `400` (y compris via l'API : `GET /alerts?risk_level=<script>alert(1)</script>` -> `400`), mais plusieurs injections classiques passent (ecart E-6) |
| Validation des entrees d'authentification | Schema Pydantic + regex | `security.py:395-404` | **Conforme** | Les 4 cas testes (utilisateur trop court, avec espace, mot de passe < 8 caracteres, utilisateur contenant `'--`) sont rejetes avant d'atteindre le handler |
| Reduction de la surface d'attaque | Docs desactivees en production | `main.py:234-236` | **Conforme** | `/docs` et `/openapi.json` -> `404` avec `FRAUDGUARD_ENV=production`, `200` en `development` |
| Journal d'audit | `AuditLogMiddleware` | `main.py:156-175` | **Conforme** | Chaque requete produit une ligne `AUDIT \| GET /health \| ip=127.0.0.1 \| status=200 \| 1.2ms \| ua=curl/8.x` dans le log serveur |
| Identifiant de correlation | `X-Request-ID` | `security.py:509-514`, `main.py:96` | **Partiel** | En-tete present, mais c'est un hash du client (IP + UA + langue), donc identique pour toutes les requetes d'un meme client : utile comme empreinte, inutilisable comme identifiant de requete |
| Secrets hors du code | Variables d'environnement | `security.py:42-61` | **Partiel** | Aucun secret en dur, mais le repli genere une cle aleatoire a chaque import (ecart E-1) |
| WAF, anti-DDoS L3/L7, bot management, mTLS, Turnstile | — | — | **Hors perimetre code** | Mesures d'infrastructure, non implementables dans l'application (voir 7.20) |

### 7.19 Ecarts constates

L'audit a mis en evidence une anomalie bloquante et six ecarts. Ils sont
documentes ici sans etre masques : un audit credible expose ses limites.

**A-1 — `TrustedHostMiddleware` rend l'API totalement indisponible (bloquant).**
Les motifs `"10.*"` et `"192.168.*"` de `main.py:253` sont invalides pour Starlette,
qui n'accepte un joker qu'en tete de domaine (`*.exemple.com`). A la premiere
requete, la construction de la pile de middlewares leve
`AssertionError: Domain wildcard patterns must be like '*.example.com'` et **toute**
requete renvoie `500`, y compris `/health`. Les tests du volet 2 n'ont pu etre menes
qu'apres neutralisation en memoire de ces deux motifs, sans modification du fichier.
Correctif : retirer `"10.*"` et `"192.168.*"` de la liste.

**E-1 — Secrets JWT regeneres a chaque demarrage.** Sans `FRAUDGUARD_SECRET_KEY`
ni `FRAUDGUARD_REFRESH_SECRET`, `security.py:42-43` retombe sur
`secrets.token_urlsafe(64)`. Deux imports successifs du module produisent deux cles
differentes (verifie) : tous les jetons emis sont invalides apres un redemarrage, et
avec plusieurs workers `uvicorn` un jeton emis par un worker est rejete par les autres.

**E-2 — La rotation du refresh token n'empeche pas le rejeu.** `main.py:330-332`
appelle bien `revoke_token(old_jti)`, mais `decode_refresh_token()` ne consulte
jamais `is_token_revoked()`. Preuve : le meme refresh token rejoue renvoie `200` et
un nouveau couple de jetons. La rotation est donc declarative.

**E-3 — La deconnexion ne revoque rien.** `POST /api/auth/logout` (`main.py:353-360`)
se contente de supprimer les cookies. Preuve : apres un `logout` renvoyant `200`, le
meme access token presente en `Authorization: Bearer` obtient `200` sur `/stats`. La
session serveur n'est pas detruite non plus : `/api/admin/sessions` indique toujours
3 sessions actives apres 3 connexions et 1 deconnexion. Correctif : revoquer le `jti`
du jeton courant et appeler `destroy_session()`.

**E-4 — `X-RateLimit-Reset` incorrect.** `security.py:291` calcule
`int(cutoff + RATE_LIMIT_WINDOW)`, soit l'instant courant et non la fin de la fenetre.
Un client qui respecte l'en-tete rejouera immediatement.

**E-5 — CSP permissive sur les styles.** `style-src` autorise `'unsafe-inline'` et
`fonts.googleapis.com`, ce qui reduit la protection contre l'injection de CSS. La
directive `object-src 'none'` est par ailleurs absente.

**E-6 — Sanitisation par liste noire contournable.** Les charges testees
`' OR 1=1--`, `admin'--` et `1 or sleep(5)` traversent `sanitize_input()` sans
declencher d'erreur. Le filtrage par expressions regulieres est une defense en
profondeur, pas la protection principale : la securite effective contre l'injection
SQL repose sur les requetes parametrees de `src/db/database.py`.

**E-7 — Le filtre CSRF precede le compteur de debit.** Dans l'ordre
`CSRF -> SecurityHeaders -> RateLimit`, une requete rejetee pour CSRF n'incremente
jamais la fenetre glissante. Preuve : pendant qu'une IP est deja limitee (`429` sur
`/health`), un `POST /api/auth/login` sans jeton CSRF renvoie `403` et non `429`. Un
flot de requetes d'ecriture sans jeton CSRF n'est donc pas comptabilise.

**Remarques secondaires.** Le verrouillage et le rate limiting sont indexes sur l'IP
issue de `CF-Connecting-IP` puis `X-Forwarded-For` (`security.py:263-267`) :
hors d'un reverse proxy de confiance, ces en-tetes sont falsifiables par le client et
suffisent a reinitialiser les compteurs. Le verrouillage est par IP et non par compte,
donc insensible a une attaque distribuee sur un seul identifiant. `validate_session()`
n'est appele par aucun endpoint de l'API : les timeouts de session sont effectifs pour
le dashboard (7.21) mais pas pour l'API, dont la duree de vie effective est celle du
JWT. Enfin, les mots de passe par defaut sont en clair dans `security.py:424-435`.

### 7.20 Limites et perimetre

Le perimetre de ce travail est le **code applicatif**. Plusieurs recommandations
Cloudflare relevent de l'infrastructure et ne peuvent pas etre implementees dans
FastAPI ; elles sont hors perimetre et le rapport ne les revendique pas :

| Mesure | Pourquoi hors perimetre code |
|---|---|
| WAF (regles OWASP managees) | Inspection en bordure de reseau, avant que la requete n'atteigne l'application |
| Protection DDoS L3/L4 et L7 | Absorption volumetrique a l'echelle d'un reseau anycast ; un compteur en memoire dans le processus ne protege pas de la saturation de la bande passante |
| Bot management / Turnstile | Necessite la telemetrie navigateur et la reputation d'IP de Cloudflare |
| mTLS / Cloudflare Access (Zero Trust) | Terminaison TLS et verification de certificats client au niveau du proxy |
| Terminaison TLS, HSTS reellement applique, rotation de certificats | HSTS n'a d'effet que derriere HTTPS : l'en-tete est emis, mais en developpement le transport reste en clair |
| Geoblocage, listes de reputation IP | Donnees externes a l'application |

**Consequences des stores en memoire.** Les sessions (`_sessions`), les jetons
revoques (`_revoked_tokens`), les compteurs de debit (`_rate_store`), les tentatives
de connexion (`_login_attempts`) et les comptes (`_USERS`) sont des structures Python
en memoire de processus. En production cela implique quatre limites :

1. **Pas de persistance** : un redemarrage vide les sessions, les revocations et les
   verrouillages — un attaquant verrouille est libere par un simple redemarrage.
2. **Pas de partage entre instances** : avec plusieurs workers ou replicas, chaque
   processus possede ses propres compteurs. La limite reelle devient
   `100 x nombre de workers`, et une session creee sur un worker est inconnue des autres.
3. **Croissance non bornee** : `_rate_store` et `_login_attempts` sont des
   `defaultdict` dont les cles (IP) ne sont jamais supprimees ; seules les valeurs sont
   purgees. `_revoked_tokens` ne l'est jamais, meme apres l'expiration du jeton.
4. **Pas de verrou** : les lectures-modifications-ecritures ne sont pas atomiques, ce
   qui autorise de legers depassements de quota en concurrence.

> **Depuis cet audit**, les sessions, les verrouillages, les jetons revoques et le
> journal d'audit ont ete persistes en SQLite, avec purge des enregistrements perimes
> et identifiants stockes haches (sections 14.6 et 14.9). Subsistent en memoire les
> compteurs de debit (`_rate_store`) et le registre des comptes (`_USERS`). Redis
> garderait son interet pour le partage entre plusieurs instances et l'expiration
> native.

### 7.21 Authentification du dashboard Streamlit

**Fichier** : `dashboard/utils/auth.py`

Le dashboard ne dispose d'aucune protection native : tout visiteur du port 8501
accede aux pages. Un module d'authentification dedie a donc ete ajoute, qui
**reutilise les primitives de `src/api/security.py`** plutot que de redefinir une
logique de securite parallele — un seul magasin de comptes, un seul store de
sessions, un seul compteur de force brute pour l'API et pour l'interface.

**Conception**

1. **Verrou par page.** Chaque page appelle `require_auth()` immediatement apres
   `st.set_page_config()` et avant tout chargement de donnees : `dashboard/app.py:15`,
   `1_Transactions.py:14`, `2_Alertes.py:14`, `3_Graphe.py:19`, `4_Assistant.py:20`,
   `5_Explainability.py:18`. Streamlit permettant d'atteindre une page par URL directe,
   le controle doit etre repete sur chaque page — un verrou place uniquement sur
   `app.py` serait contournable.
2. **Revalidation a chaque rerun.** `require_auth()` relit l'identifiant de session
   dans `st.session_state` et le soumet a `validate_session()`, qui applique les memes
   timeouts que l'API (inactivite 30 min, duree absolue 8 h) et la detection de
   changement de User-Agent. Si la session est refusee, l'etat local est purge, un
   message explicite est memorise et le formulaire de connexion remplace la page via
   `st.stop()` — le script de la page n'est jamais execute.
3. **Formulaire de connexion.** `login_form()` affiche un `st.form` centre aux
   couleurs beige/or du design system, masque la barre laterale, et delegue a
   `_handle_login()` : `sanitize_input()` sur l'identifiant, validation par la regex
   `^[a-zA-Z0-9._-]{3,50}$`, puis verification du mot de passe par `verify_password()`
   contre le hash bcrypt de `_USERS`. Le champ mot de passe est en `type="password"`
   et aucun message ne distingue un utilisateur inconnu d'un mot de passe errone.
4. **Force brute.** Chaque echec appelle `record_failed_login(ip)`. Des que
   `is_login_locked(ip)` est vrai, le bouton de soumission est desactive et
   `get_lockout_remaining()` affiche le temps restant. Un succes appelle
   `clear_login_attempts(ip)`. Le compteur etant partage avec l'API, des tentatives
   echouees sur le dashboard verrouillent aussi `POST /api/auth/login`.
5. **Empreinte stable.** Streamlit ne garantit pas la presence de `st.context` a
   chaque rerun. L'IP et le User-Agent sont donc resolus une seule fois puis memorises
   dans `st.session_state` (`_fingerprint()`), afin que la valeur fournie a
   `create_session()` soit identique a celle de tous les `validate_session()` suivants
   et que la detection de detournement ne produise pas de faux positifs.
6. **Deconnexion.** La barre laterale (`dashboard/utils/style.py:613-615`) affiche un
   bouton « Se deconnecter » qui appelle `auth.logout()` : `destroy_session()` cote
   serveur, purge des cles d'authentification de `st.session_state`, puis `st.rerun()`.
   Le bloc de session affiche egalement l'heure de connexion et la derniere activite
   via `current_user()` et `fmt_time()`.
7. **Role.** Le role est conserve dans `st.session_state` et expose par
   `current_user()`. Le cloisonnement fin par role, signale ici comme restant a faire,
   a depuis ete implemente : voir la section 12.

**Limites — etat a la redaction de cette section.** Trois d'entre elles ont depuis ete
levees et sont conservees ici pour retracer la progression :

| Limite initiale | Etat |
|---|---|
| Un redemarrage deconnecte tous les utilisateurs | **Corrige** : sessions persistees (14.6) |
| Le partage du store suppose un processus unique | **Corrige** : magasin SQLite commun |
| Le mot de passe est valide localement, hors API | **Corrige** : `POST /api/auth/login` (14.12) |

Subsiste : `st.session_state` reste lie a l'onglet du navigateur, donc un rechargement
de page ramene au formulaire tant que la restauration par jeton de rafraichissement
n'est pas implementee (section 13.5).

---

## 8. API FastAPI sécurisée

**Fichier** : `src/api/main.py` (563 lignes)

### 8.1 Endpoints d'authentification

| Méthode | Endpoint | Description | Auth requise |
|---------|----------|-------------|--------------|
| `POST` | `/api/auth/login` | Connexion (retourne access + refresh tokens) | ❌ |
| `POST` | `/api/auth/refresh` | Renouvellement des tokens (rotation) | ❌ |
| `POST` | `/api/auth/logout` | Déconnexion (supprime cookies) | ✅ |
| `GET` | `/api/csrf-token` | Obtenir un token CSRF | ❌ |

### 8.2 Endpoints protégés

| Méthode | Endpoint | Description | Auth requise |
|---------|----------|-------------|--------------|
| `GET` | `/health` | État du serveur | ❌ |
| `POST` | `/predict` | Scoring de transactions | ✅ |
| `GET` | `/alerts` | Liste des alertes (filtres, pagination) | ✅ |
| `GET` | `/alerts/{id}` | Détail d'une alerte | ✅ |
| `PATCH` | `/alerts/{id}` | Mise à jour (statut, analyste, commentaire) | ✅ |
| `GET` | `/model/info` | Informations sur le modèle | ✅ |
| `GET` | `/stats` | Statistiques globales | ✅ |

### 8.3 Endpoints administrateur

| Méthode | Endpoint | Description | Rôle requis |
|---------|----------|-------------|-------------|
| `GET` | `/api/admin/sessions` | Sessions actives | admin |
| `POST` | `/api/admin/cleanup-sessions` | Nettoyage sessions expirées | admin |
| `GET` | `/api/admin/security-status` | État de sécurité (rate limits, lockouts, tokens révoqués) | admin |

### 8.4 Stack de middlewares

L'ordre d'exécution est critique (dernier ajouté = premier exécuté) :

```
Request → CSRF → SecurityHeaders → RateLimit → AuditLog → CORS → TrustedHost → Handler
```

1. **CSRFMiddleware** — Valide le double-submit cookie sur les méthodes d'écriture
2. **SecurityHeadersMiddleware** — Injecte les 8 headers Cloudflare
3. **RateLimitMiddleware** — Vérifie la limite par IP, retourne 429 si dépassée
4. **AuditLogMiddleware** — Log chaque requête (méthode, path, IP, durée)
5. **CORSMiddleware** — Vérifie l'origine de la requête
6. **TrustedHostMiddleware** — Vérifie le header Host

---

## 9. Pipeline ML

**Fichier** : `src/train_pipeline.py` + modules `src/models/`, `src/preprocessing/`, `src/graph/`

### 9.1 Étapes du pipeline

1. **Chargement** des données PaySim (CSV)
2. **Feature engineering** : création de features dérivées (ratios, différences de soldes, indicateurs temporels)
3. **Analyse de graphe** : construction du graphe transactionnel NetworkX, extraction de features node2vec
4. **Splitting** : train/test stratifié sur la classe de fraude
5. **Entraînement** : XGBoost, LightGBM, Random Forest
6. **Stacking** : méta-modèle combinant les 3 classifieurs de base
7. **Cross-validation** : évaluation K-fold avec métriques AUC-PR, AUC-ROC, F1
8. **Sélection** : choix du meilleur modèle selon AUC-PR
9. **Explicabilité** : valeurs SHAP globales et locales
10. **Sérialisation** : sauvegarde joblib + métadonnées JSON
11. **Export** : sample pour le dashboard

### 9.2 Modèles entraînés

| Modèle | Couleur dashboard | Rôle |
|--------|-------------------|------|
| XGBoost | `#c9a84c` (gold) | Modèle principal |
| LightGBM | `#1a1a1a` (noir) | Modèle secondaire |
| Random Forest | `#9a938b` (gris) | Baseline |
| Stacking | `#805ad5` (violet) | Méta-modèle |

### 9.3 Avertissement sur les métriques

> **Les métriques produites par ce pipeline ne doivent pas être lues isolément.**
> Les quatre modèles atteignent des scores de 1,000 sur l'ensemble des métriques. Ce
> résultat ne traduit pas une performance de détection mais un artefact du générateur
> PaySim, dont les agents frauduleux vident systématiquement le compte émetteur.
> L'analyse complète, l'ablation qui le démontre et la performance réaliste du modèle
> (AUC-PR 0,7734) figurent en [section 15](#15-analyse-critique-du-modèle).

### 9.4 Découpage train/test

L'étape 4 réalise un découpage **stratifié** sur la classe de fraude. Pour une tâche
comportant une dimension temporelle, un découpage **chronologique** est méthodologiquement
préférable : il évite d'entraîner le modèle sur des transactions postérieures à celles du
jeu de test. L'analyse de la section 15 a donc été conduite sur un découpage temporel
(70 % des pas de temps en entraînement), ce qui explique l'écart entre ses chiffres et
ceux de `models/best_model.json`.

---

## 10. Structure du projet

### 10.1 Dépendances (`requirements.txt`)

| Catégorie | Packages | Version min |
|-----------|----------|-------------|
| Data | pandas, numpy, kaggle | 2.0, **2.0**, 1.6 |
| ML | scikit-learn, xgboost, lightgbm, imbalanced-learn | 1.3, 2.0, 4.0, 0.11 |
| Graph | networkx (node2vec dans `requirements-graph.txt`, section 20.2) | 3.1 |
| Explicabilité | shap | 0.43 |
| Visualisation | matplotlib, seaborn, plotly | 3.7, 0.12, 5.15 |
| Dashboard | streamlit | 1.28 |
| API | fastapi, uvicorn, pydantic | 0.104, 0.24, 2.5 |
| **Sécurité** | **python-jose[cryptography], passlib[bcrypt], bcrypt** | **3.3, 1.7, 4.0** |
| Serialisation | pyarrow | 14.0 |

### 10.2 Base de données

SQLite avec le schéma suivant pour les alertes :

```sql
CREATE TABLE alerts (
    alert_id   TEXT PRIMARY KEY,
    tx_id      TEXT,
    risk_level TEXT,       -- ELEVE, MODERE, FAIBLE
    amount     REAL,
    nameOrig   TEXT,
    nameDest   TEXT,
    ml_score   REAL,       -- 0.0 à 1.0
    type       TEXT,
    step       INTEGER,
    timestamp  TEXT,
    status     TEXT DEFAULT 'EN_ATTENTE',  -- EN_ATTENTE, EN_COURS, CONFIRME, FAUX_POSITIF
    analyst    TEXT,
    comment    TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
```

Index sur `status`, `risk_level`, et `created_at DESC` pour des requêtes performantes.

---

## 11. Technologies utilisées

| Couche | Technologie | Version | Rôle |
|--------|------------|---------|------|
| Frontend | Streamlit | ≥ 1.28 | Framework dashboard |
| Styling | CSS3 custom + Inter font | — | Design system complet |
| Charts | Plotly.js | ≥ 5.15 | Graphiques interactifs |
| Backend | FastAPI | ≥ 0.104 | API REST asynchrone |
| Auth | python-jose + passlib | ≥ 3.3 | JWT + bcrypt hashing |
| ML | XGBoost + LightGBM + scikit-learn | ≥ 2.0 | Modèles de détection |
| Graph | NetworkX | ≥ 3.1 | Analyse transactionnelle |
| Explicabilité | SHAP | ≥ 0.43 | Interprétabilité |
| BDD | SQLite | 3.x | Persistance alertes |
| Validation | Pydantic | ≥ 2.5 | Schémas d'API |
| Langage | Python | 3.9+ | Langage principal |

---


---

## 12. Contrôle d'accès par rôle

### 12.1 Motivation

L'authentification seule ne suffit pas : savoir *qui* se connecte n'a d'intérêt que si
l'application en tire des conséquences. La première version du dashboard authentifiait
l'utilisateur mais affichait exactement le même contenu à tous les rôles, le badge de
rôle dans la barre latérale étant la seule différence visible. Trois profils ont donc
été définis, avec des périmètres de données disjoints.

| Rôle | Périmètre | Pages accessibles |
|---|---|---|
| `admin` | Tout, plus la supervision technique | 7 pages |
| `analyst` | Toutes les données de fraude | 6 pages |
| `client` | **Son seul compte bancaire** | 3 pages |

Un quatrième rôle, `responsable`, a été ajouté par la suite : voir la section 23.

### 12.2 Le contrôle est côté serveur, pas à l'affichage

Masquer un lien de navigation ne protège rien : il suffit de saisir l'URL. La fonction
`require_auth(role=...)` de `dashboard/utils/auth.py` effectue donc le contrôle **avant
tout rendu**, et interrompt le script par `st.stop()` si le rôle ne correspond pas.

```python
def require_auth(role: str | tuple[str, ...] | None = None) -> dict:
    ...
    allowed = (role,) if isinstance(role, str) else role
    if allowed and user["role"] not in allowed:
        _deny(user, allowed)   # message d'erreur puis st.stop()
```

**Redirection plutôt qu'impasse.** Une première version affichait un message d'erreur et
un lien de retour, laissant l'utilisateur bloqué sur la page interdite. Le cas le plus
fréquent n'était pas une tentative d'intrusion mais une **connexion depuis l'URL d'une
page restreinte** : le formulaire s'affiche à la place de la page courante, si bien
qu'après authentification l'utilisateur restait sur cette page et se voyait refuser
l'accès. Le refus déclenche désormais `st.switch_page("app.py")` vers l'accueil du rôle,
le motif étant reporté et affiché une fois à l'arrivée.

Vérifié en navigateur sur trois scénarios de connexion depuis une URL interdite :

| Rôle | URL demandée | Résultat |
|---|---|---|
| `analyst` | `/Supervision` | redirigé vers `/`, avertissement affiché |
| `client` | `/Alertes` | redirigé vers « Mon compte », avertissement affiché |
| `analyst` | `/Mes_Alertes` | redirigé vers `/`, avertissement affiché |

La navigation normale ne produit aucun refus : 7 pages pour l'administrateur, 6 pour
l'analyste, 3 pour le client, sans erreur JavaScript.

Chaque page déclare son exigence : `require_auth(role="admin")` pour la supervision,
`require_auth(role=("admin", "analyst"))` pour les pages d'analyse,
`require_auth(role="client")` pour l'espace client.

### 12.3 Cloisonnement des données du rôle client

Le point le plus délicat ne concerne pas les pages mais la **barre latérale**, commune à
tous les rôles. Elle affichait le volume total de transactions, le nombre de fraudes et
les alertes en attente — c'est-à-dire des données globales qu'un client ne doit jamais
voir. Le filtrage est donc appliqué dans `sidebar_nav()` avant tout calcul d'indicateur :

```python
if user["role"] == "client":
    acct = user.get("account", "")
    df = df[(df["nameOrig"] == acct) | (df["nameDest"] == acct)]
    al = al[(al["nameOrig"] == acct) | (al["nameDest"] == acct)]
```

L'espace client restitue par ailleurs les statuts en langage métier (« En cours
d'examen » plutôt que `EN_ATTENTE`) et **n'expose pas le score du modèle**, qui relève du
dispositif interne de lutte contre la fraude.

### 12.4 Espace client : une interface de relevé, pas d'analyse

La première version de l'espace client réutilisait les tableaux de l'interface analyste.
Le résultat était inadapté : montants bruts (`7335355.5`), statuts techniques, et un
indicateur « Signalées · 100,0 % » qui, sur un compte ne comptant qu'une opération,
alarmait sans informer. L'écran a été repensé autour de la question que se pose
réellement un client : *mon compte va-t-il bien ?*

**Bandeau d'état en tête de page.** Vert si aucune opération n'est signalée, ambre si une
vérification est en cours, rouge si une fraude est confirmée. Le message indique
explicitement si une action est attendue de la part du client.

**Vocabulaire bancaire.** Les états internes sont traduits : `EN_ATTENTE` et `EN_COURS`
deviennent « En cours d'examen », `FAUX_POSITIF` devient « Opération validée ». Les
montants sont formatés à la française (`7 335 355,50 EUR`), les opérations distinguent
débit et crédit par la couleur et le signe, et la contrepartie est affichée en clair.

**Le score du modèle n'est jamais communiqué**, conformément au principe retenu en 12.3 :
il relève du dispositif interne de lutte contre la fraude.

**Une action réelle, persistée en base.** Sur une opération en cours d'examen, le client
peut répondre « Je reconnais cette opération » ou « Je ne reconnais pas cette
opération ». La réponse est écrite dans le champ `comment` de l'alerte via
`update_alert()` et devient immédiatement visible par l'analyste dans la page Alertes.
L'écriture en base a été vérifiée, puis l'état initial restauré :

```
commentaire avant : ''
commentaire apres : 'Le client declare NE PAS reconnaitre cette operation.'
```

Ce point ferme la boucle métier du projet : le modèle signale, l'analyste investigue, le
client confirme ou conteste, et sa réponse alimente l'instruction du dossier.

### 12.5 Relevé des opérations

Le passage de 1 à 77 opérations (section 12.6) a rendu visible une faiblesse de
présentation : la liste occupait **5 398 pixels de hauteur** sur la page d'accueil, soit
plus de cinq écrans à faire défiler avant d'atteindre les alertes.

**Aperçu borné sur l'accueil.** Seules les six opérations les plus récentes sont
affichées, suivies d'un renvoi vers la page dédiée (« 71 autres opérations — voir Mes
opérations »). La hauteur passe de 5 398 à **453 pixels**.

**Groupement par mois.** Chaque mois forme un en-tête portant son total cumulé, repère de
lecture indispensable dans un relevé long.

**Hiérarchie visuelle.** Chaque ligne porte une icône typée (Material Symbols) selon la
nature de l'opération, le sens et la contrepartie en information secondaire, et le montant
en gras coloré — vert au crédit, rouge au débit. Une opération faisant l'objet d'une alerte
porte en outre un marqueur « signalée ».

**Filtres sur la page dédiée.** Un sélecteur multiple par type d'opération et une bascule
« opérations signalées uniquement ». Les indicateurs de synthèse se recalculent sur la
sélection courante.

Vérification en navigateur : 77 opérations et 2 marqueurs sans filtre ; après activation
de la bascule, 2 opérations, 2 marqueurs, et l'indicateur « Opérations » passe à 2.

**Incident de développement.** La première version échouait avec
`TypeError: unsupported operand type(s) for |`. L'annotation `limite: int | None` n'est pas
évaluable sous Python 3.9 sans `from __future__ import annotations`, absent de ce module.
Les autres modules du projet portent cet import, ce qui avait masqué la contrainte.

### 12.6 Page « Mes alertes »

**Synthèse en tête.** Quatre compteurs — total, en cours d'examen, fraudes confirmées,
levées — donnent la situation d'ensemble avant le détail dossier par dossier.

**Carte par dossier.** Une bordure latérale colorée selon l'état rend celui-ci lisible
d'un coup d'œil : ambre en cours d'examen, rouge pour une fraude confirmée, vert pour une
opération levée. Chaque carte rappelle **l'opération concernée** — type, date, sens et
contrepartie — afin que le client puisse la reconnaître sans consulter son relevé.

**Correction d'un défaut de conception.** La réponse du client était jusque-là déduite en
cherchant une phrase dans le champ `comment`, en texte libre. Ce mécanisme présentait deux
faiblesses : la réponse était **irréversible**, et un commentaire d'analyste contenant
cette phrase aurait suffi à la simuler.

Une colonne dédiée `client_response` a donc été ajoutée à la table `alerts`, avec
migration automatique des bases existantes :

```python
colonnes = {r[1] for r in conn.execute("PRAGMA table_info(alerts)")}
if "client_response" not in colonnes:
    conn.execute("ALTER TABLE alerts ADD COLUMN client_response TEXT DEFAULT ''")
```

**Parcours de modification.** Une première version effaçait la réponse dès le clic sur
« Modifier », laissant le dossier sans réponse si le client renonçait. Le parcours a été
repris autour d'un mode édition explicite :

1. la réponse en vigueur est rappelée dans la carte ;
2. « Modifier ma réponse » ouvre le choix, **sans rien effacer** ;
3. la réponse actuelle y apparaît cochée et mise en avant en or, l'autre en bouton neutre ;
4. « Annuler » referme le choix en conservant la réponse d'origine.

Le bloc de réponse est rattaché visuellement à sa carte par une marge négative, pour ne
pas flotter comme un élément indépendant.

Aucune légende n'accompagne les deux boutons : le bouton coché et mis en avant en or
suffit à désigner la réponse en vigueur. Une première version affichait une consigne
« Choisissez votre réponse », qui se retrouvait orpheline sous la carte.

Parcours vérifié en navigateur : aucune réponse → « Je reconnais » → pastille verte et
bouton « Modifier » → mode édition avec la réponse cochée → « Annuler » → réponse
conservée. Aucune erreur JavaScript.

**Une seule page porte l'action.** Les cartes d'alerte étaient rendues à l'identique sur
« Mon compte » et sur « Mes alertes » : les boutons de réponse et le message « Vous avez
reconnu cette opération » apparaissaient donc en double, à deux endroits du parcours. La
page d'accueil n'affiche plus qu'un **aperçu en lecture seule**, suivi d'un lien
« Répondre à mes alertes ». L'action et son retour visuel vivent sur la seule page dédiée.

Vérifié en navigateur : « Mon compte » rend 2 cartes, 0 bouton de réponse et 0 pastille ;
« Mes alertes » rend les mêmes 2 cartes avec l'action. Une réponse donnée sur la page
dédiée ne réapparaît pas sur l'accueil.

Un contrôle a par ailleurs confirmé qu'aucun de ces messages ne fuit vers les écrans
analyste ou administrateur : les treize pages des deux rôles ont été parcourues sans
occurrence.

**Note sur le cache.** `get_alerts()` conserve les alertes dans une variable de module,
invalidée par `update_alert()`. Une écriture en base effectuée depuis un **autre
processus** ne peut donc pas être vue par l'application tant qu'elle n'est pas relancée.
Ce comportement, normal, a d'abord été pris à tort pour une anomalie d'affichage lors des
vérifications.

Cette colonne ouvre par ailleurs une perspective analyste : filtrer les dossiers où le
client conteste, qui sont les plus urgents à instruire.

**Défaut corrigé en cours de route.** Le rappel de l'opération affichait les deux comptes
concaténés (`C168686866C803116137`) : la contrepartie doit être déterminée *relativement au
compte du client*, ce que la première version ne faisait pas.

### 12.7 Reconstruction de l'échantillon autour de comptes actifs

L'espace client restait visuellement vide, pour une raison tenant aux données et non à
l'interface : l'échantillon de 5 000 lignes était un **tirage uniforme** sur 6,36 millions
de transactions, si bien qu'aucun compte n'y apparaissait plus de deux fois. Le compte de
démonstration ne comptait qu'une opération et une alerte.

Pire, cette alerte référençait `TX-207` alors que la seule opération du compte était
`TX-92` : la base d'alertes avait été initialisée à partir d'un échantillon antérieur, et
les identifiants avaient divergé lors d'une regénération ultérieure.

**Démarche.** Un script dédié, `src/rebuild_dashboard_sample.py`, conserve l'intégralité
de l'historique de comptes choisis puis complète par un tirage aléatoire :

```bash
python3 -m src.rebuild_dashboard_sample --accounts C803116137 C667346055 C932583850
```

Le point méthodologique important est que **les scores ne sont pas inventés** : les
nouvelles lignes sont scorées par le modèle réellement entraîné
(`models/best_model.joblib`), avec les variables de graphe et les plongements node2vec
déjà calculés (`data/processed/*.parquet`). La présence des comptes retenus dans le graphe
a été vérifiée au préalable.

Les alertes ont ensuite été régénérées à partir du nouvel échantillon, ce qui rétablit la
cohérence entre alertes et transactions.

**Résultat pour le compte client `C803116137` :**

| Avant | Après |
|---|---|
| 1 opération | **77 opérations** |
| 1 alerte, pointant vers une transaction absente | **2 alertes**, toutes deux liées à une opération réelle du compte |
| 1 type d'opération | 4 types (CASH_IN, CASH_OUT, DEBIT, TRANSFER) |

**Une limite structurelle de PaySim subsiste.** Dans ce jeu de données, les comptes
récurrents n'apparaissent **jamais comme émetteurs** : `nameOrig` est quasiment unique à
chaque ligne, et seuls les comptes destinataires se répètent. Un indicateur « Total
débité » afficherait donc un zéro permanent pour tout compte actif. Les indicateurs de
l'espace client ont été adaptés en conséquence — volume cumulé et nombre de contreparties
distinctes — plutôt que de présenter une valeur structurellement nulle.

### 12.8 Plan de charge de l'analyste

Jusqu'ici, analyste et administrateur voyaient un tableau de bord **rigoureusement
identique** : seule la page Supervision les distinguait. Or les deux rôles n'ont pas la
même question en tête. L'administrateur pilote l'ensemble — il dispose pour cela de
l'onglet Équipe de la Supervision. L'analyste, lui, arrive avec une question unique :
*quels dossiers dois-je traiter, et par lequel commencer ?*

**Rattachement du compte aux dossiers.** La table `alerts` porte une colonne `analyst`
renseignée avec des noms (`A.Benali`, `S.Ould`, `F.Mansouri`), sans lien avec les comptes
de connexion. Un champ `analyst_name` a donc été ajouté au compte `analyst`, propagé
jusqu'au dashboard par `/api/auth/me` et par la remise de session.

**Contenu du bloc**, affiché en tête du tableau de bord pour le seul rôle analyste :

| Indicateur | Valeur mesurée |
|---|---|
| Mes dossiers | 62 assignés |
| À traiter | 48, soit 27 % de la file de l'équipe |
| Traités | 14, taux de traitement 23 % |
| Faux positifs | 4, soit 29 % des dossiers clos |

Suit une **file prioritaire** des cinq dossiers ouverts les mieux classés par score du
modèle puis par montant, chacun portant son niveau de risque, sa date, son type et son
état. Un dossier **contesté par le client** (section 12.6) y est signalé : c'est le plus
urgent à instruire, puisque le client affirme ne pas reconnaître l'opération. La colonne
`client_response` trouve ici son second usage.

La vue d'ensemble globale reste affichée en dessous : le plan de charge la précède, il ne
la remplace pas.

**Vérification.** Rôle `analyste` : bloc présent, intitulé « Mon plan de charge ·
A.Benali », 4 indicateurs, 5 lignes de file. Rôle `admin` : bloc absent, tableau de bord
global inchangé. Aucune erreur JavaScript dans les deux cas.

### 12.9 Page Supervision (administrateur)

La page `6_Supervision.py` est organisée en cinq onglets :

| Onglet | Contenu |
|---|---|
| Sécurité | Sessions actives, purge des sessions expirées, verrouillages d'IP et levée, politique de sécurité, en-têtes HTTP |
| Comptes | Changement de rôle, activation/désactivation, réinitialisation de mot de passe |
| Équipe | Charge par analyste et par statut, taux de traitement, taux de faux positifs |
| Modèle | Matrice de confusion, top SHAP, modèles candidats, plis de validation croisée |
| Système | Présence, taille et date des artefacts, volumétrie |

Toute action sensible sur un compte (changement de rôle, réinitialisation) **détruit les
sessions serveur ouvertes** de l'utilisateur concerné. Un garde-fou empêche un
administrateur de modifier son propre rôle ou de désactiver son propre compte, ce qui
supprimerait le dernier accès d'administration.

L'onglet Équipe exploite des données réelles et révèle un déséquilibre de charge :

| Analyste | En attente | En cours | Confirmé | Faux positif |
|---|---|---|---|---|
| A. Benali | 29 | 12 | 8 | 5 |
| S. Ould | 19 | 13 | 10 | 5 |
| F. Mansouri | 11 | 7 | 10 | 2 |

### 12.10 Validation

Les règles d'accès sont vérifiées par des tests exécutant réellement les pages via
`streamlit.testing.v1.AppTest` : le client est refusé sur les six pages d'analyse et
d'administration **y compris par URL directe**, l'analyste est refusé sur les deux pages
client, et aucune volumétrie globale n'apparaît dans les indicateurs du client.

---

## 13. Migration vers React

### 13.1 Justification et périmètre

Le cahier des charges impose un front-end React. La migration a été engagée de manière
**incrémentale** : le dashboard Streamlit reste fonctionnel et sert de référence, tandis
que le front React est construit écran par écran. Cette approche garantit qu'une
démonstration fonctionnelle est disponible à tout moment.

L'écran de connexion a été porté en premier, car il concentre la difficulté réelle de la
migration : le flux d'authentification dans le navigateur, que Streamlit masquait
entièrement.

### 13.2 Portabilité du design system

Le design n'était pas lié à Streamlit : il s'agissait de CSS écrit à la main. Les jetons
ont été extraits dans `frontend/src/styles/tokens.css`, qui devient la source de vérité
unique des couleurs :

```css
:root {
    --gold: #c9a84c;
    --bg: #f5f0e8;
    --sidebar-bg: #ece7de;
    --border: #e5dfd4;
    --gold-gradient: linear-gradient(135deg, #d4b050 0%, #b8942e 55%, #9a7a1c 100%);
}
```

En revanche, **toute la couche de contournement du DOM Streamlit disparaît** : sélecteurs
`[data-testid="stSidebar"]`, `!important` en cascade, classes `.st-key-nav-*` créées pour
simuler un état actif, règle masquant l'infobulle « Press Enter to submit form ». Les
trois défauts visuels corrigés durant le projet — pastille de navigation débordant de son
conteneur, bouton de déconnexion aplati, infobulle superposée au champ mot de passe —
provenaient tous du fait que l'on stylait un DOM non maîtrisé. Ce problème n'existe plus.

### 13.3 Couche d'accès à l'API

Le module `frontend/src/api/client.js` encapsule trois contraintes du backend :

- **Jeton en mémoire uniquement.** Le jeton d'accès n'est écrit ni dans `localStorage` ni
  dans `sessionStorage`, afin qu'une XSS persistante ne puisse pas l'exfiltrer. Vérifié :
  les deux stockages sont vides après connexion.
- **Double-submit CSRF.** Le jeton est obtenu via `/api/csrf-token` et renvoyé dans
  l'en-tête `X-CSRF-Token`, avec `credentials: "include"` pour transmettre le cookie.
- **Renouvellement du cookie à chaque écriture.** Le serveur régénère le cookie CSRF à
  chaque requête d'écriture ; le cache client est donc invalidé après chaque `POST`, sans
  quoi la requête suivante échouerait.

Un endpoint `/api/auth/me` a été ajouté : le JWT porte l'identifiant et le rôle, mais pas
le compte bancaire rattaché, dont le front a besoin pour router le rôle client.

### 13.4 Deux défauts détectés uniquement par le navigateur

Les tests en ligne de commande (`curl`) passaient intégralement alors que l'interface
échouait à chaque tentative de connexion. Une vérification en navigateur réel (Chrome
piloté par `puppeteer-core`) a mis au jour deux problèmes invisibles autrement.

**Cookie CSRF non transmis.** Le cookie est posé avec `SameSite=strict`. Le front
appelait l'API sur `127.0.0.1:8010` depuis `localhost:5173` : pour le navigateur il
s'agit de deux sites distincts, le cookie n'était donc jamais renvoyé et le serveur
refusait systématiquement. Correction : le front cible `localhost:8010` — le port
n'intervient pas dans la notion de *same-site*.

**Ordre des middlewares masquant les vraies erreurs.** Le `CORSMiddleware` était déclaré
en premier, donc exécuté en dernier. Tout rejet CSRF, 401 ou 429 court-circuitait la pile
avant lui et partait sans en-tête `Access-Control-Allow-Origin`. Le navigateur affichait
alors « blocked by CORS policy » à la place du code d'erreur réel : un analyste verrouillé
après cinq tentatives aurait vu une erreur CORS incompréhensible plutôt que son message
de verrouillage. Le CORS est désormais la couche la plus externe.

### 13.5 Vérification des routes après authentification

Un comportement signalé — « page blanche après connexion en tant qu'administrateur » — a
donné lieu à une campagne de vérification en navigateur réel, portant sur les deux
applications.

**Dashboard Streamlit : aucune anomalie.** Les sept pages accessibles à un administrateur
ont été parcourues par clic sur les liens de navigation, et toutes rendent leur contenu :

| Page | Caractères rendus dans la zone principale |
|---|---|
| Tableau de bord | 2 147 |
| Graphe transactionnel | 1 179 |
| Assistant | 809 |
| Alertes | 799 |
| Supervision | 612 |
| Explicabilité | 563 |
| Transactions | 558 |

Aucune erreur JavaScript n'a été relevée.

**Front React : comportement attendu, non un défaut.** L'écran affiché après connexion
est l'espace de remplacement provisoire du socle, qui n'affiche que le nom de
l'utilisateur, son rôle et le bouton de déconnexion. Sur un fond beige en pleine page,
il donne l'impression d'une page vide. Les écrans d'analyse n'ont pas encore été portés
(voir 13.6).

**Défaut réel identifié : la session ne survit pas à un rechargement.** Dans les deux
applications, un rafraîchissement du navigateur ou l'ouverture directe d'une URL ramène
au formulaire de connexion.

- *Streamlit* : `st.session_state` est lié à la connexion WebSocket. Un rechargement crée
  une nouvelle session applicative, donc un état vide. Mesuré : après rechargement sur
  `/Supervision`, la zone principale ne contient plus que le formulaire de connexion
  (183 caractères) et la barre latérale est masquée.
- *React* : le jeton d'accès est délibérément conservé en mémoire seulement (voir 13.3),
  ce qui protège d'une exfiltration par XSS mais implique sa perte au rechargement.

Dans les deux cas, la restauration de session passerait par le jeton de rafraîchissement
stocké dans un cookie `HttpOnly`, rejoué au démarrage de l'application. Ce mécanisme
n'est pas implémenté ; il est lié au point ouvert décrit en 13.6.

### 13.6 Écrans portés

Le socle provisoire a été remplacé par une application structurée : routage
`react-router-dom`, mise en page avec barre latérale reprenant le design Streamlit, et
navigation dérivée du rôle.

| Écran | Source de données | Rôles |
|---|---|---|
| Tableau de bord | `GET /stats` | admin, analyste |
| Alertes (table filtrable par état) | `GET /alerts?limit=100&status=` | admin, analyste |
| Supervision | `/api/admin/sessions`, `/api/admin/security-status`, `/model/info` | admin |
| Mon compte | — | client |

**Double contrôle d'accès.** Le composant `RequireRole` évite d'afficher un écran
interdit, mais il ne constitue pas la protection : celle-ci reste la garde
`_deny_client()` côté API (section 14.5). La navigation est elle aussi dérivée du rôle,
de sorte qu'un client ne voit qu'une seule entrée.

**Cohérence avec l'analyse critique du modèle.** L'écran Supervision affiche un
avertissement lorsque l'AUC-PR rapportée dépasse 0,999, renvoyant à la section 15. Les
métriques parfaites ne sont donc jamais présentées sans leur mise en garde, y compris
dans l'interface.

Vérification en navigateur réel, pour les trois rôles :

| Rôle | Entrées de navigation | Écran d'accueil | Erreurs console |
|---|---|---|---|
| `admin` | Tableau de bord, Alertes (78), Supervision | 4 KPI : 5 000 / 141 / 181 / 78 | 0 |
| `analyst` | Tableau de bord, Alertes (78) | Identique | 0 |
| `client` | Mon compte | Mon compte | 0 |

La table des alertes affiche 100 lignes et la page Supervision 17 lignes de session et de
métriques.

### 13.7 Un seul écran de connexion

Le dashboard portait son **propre formulaire de connexion**, en plus de celui de React.
Les deux étaient visuellement identiques — même design, même animation de la marque — et
devaient donc être modifiés de concert à chaque évolution. Surtout, deux écrans de
connexion signifient deux chemins d'authentification à sécuriser.

Le formulaire Streamlit a été supprimé (183 lignes, dont `login_form()`, `_handle_login()`
et sa feuille de style). Quand aucune session valide n'est trouvée, le dashboard affiche
un écran de renvoi portant la marque et un bouton vers l'écran React.

**Pourquoi un bouton et non une redirection automatique.** Streamlit exécute ses
composants HTML dans une **iframe en bac à sable**, sans droit de navigation : un
`window.top.location` y est silencieusement bloqué. La première version ne redirigeait
donc rien, tout en affichant « Redirection en cours ». Un `st.link_button` est fiable en
toutes circonstances, au prix d'un clic.

Conséquence directe : les primitives d'authentification importées par le dashboard —
`verify_password`, `record_failed_login`, `is_login_locked`, `sanitize_input` et les
autres — sont devenues inutiles et ont été retirées. **La protection anti-force brute
n'existe plus qu'à un seul endroit, l'API**, qui est désormais seule à authentifier.

| | Avant | Après |
|---|---|---|
| Écrans de connexion | 2 (React + Streamlit) | **1 (React)** |
| Chemins d'authentification | 2 | **1 (`POST /api/auth/login`)** |
| `dashboard/utils/auth.py` | 502 lignes | **323 lignes** |

### 13.8 Architecture retenue : React pour l'authentification, Streamlit pour les écrans

L'architecture a été révisée. Plutôt que de porter progressivement dix écrans — ce qui
aurait laissé pendant plusieurs semaines une application React incomplète à côté d'un
dashboard Streamlit complet —, le périmètre de chaque technologie a été clarifié :

| Brique | Rôle |
|---|---|
| React (port 5173) | Authentification : écran de connexion et remise de session |
| FastAPI (port 8010) | Authentification, autorisation, données |
| Streamlit (port 8501) | Les dix écrans d'analyse, de pilotage, d'administration et d'espace client |

Les composants React déjà écrits (`Dashboard.jsx`, `Alertes.jsx`, `Supervision.jsx`,
`Layout.jsx`) sont **conservés dans `src/pages/` mais ne sont plus routés**. Ils
constituent la base d'un portage ultérieur et témoignent de la faisabilité démontrée en
13.6.

#### Remise de session à usage unique

Le problème posé par cette architecture est l'authentification double : sans mécanisme de
liaison, l'utilisateur devrait saisir son mot de passe une fois dans React puis une
seconde fois dans Streamlit. Un mécanisme de remise de session (*handoff*) a donc été
implémenté.

1. Après authentification, React appelle `POST /api/auth/handoff` et reçoit un jeton à
   **usage unique**, valable **60 secondes**.
2. React redirige vers `http://localhost:8501/?t=<jeton>`.
3. Au démarrage, `require_auth()` détecte le paramètre, appelle
   `POST /api/auth/handoff/consume` **depuis le serveur Streamlit** (et non depuis le
   navigateur), ouvre la session applicative, puis **retire le paramètre de l'URL** afin
   qu'il ne subsiste pas dans l'historique du navigateur.

```python
def consume_handoff_token(token: str) -> str | None:
    entry = _handoff.pop(token, None)      # retrait immediat : usage unique
    if not entry:
        return None
    user_id, expires = entry
    for t, (_, exp) in list(_handoff.items()):   # purge des jetons perimes
        if exp < time.time():
            _handoff.pop(t, None)
    return user_id if expires >= time.time() else None
```

Le jeton transite par l'URL, ce qui constitue en soi une exposition. Trois propriétés la
rendent acceptable : il est détruit dès la première lecture, sa fenêtre de validité est
de 60 secondes, et il est retiré de l'URL immédiatement après consommation. Contrairement
aux autres registres en mémoire du projet, celui-ci **se purge de lui-même** à chaque
consommation.

#### Vérifications

| Contrôle | Résultat |
|---|---|
| Connexion React → dashboard Streamlit, rôle `admin` | 7 entrées de navigation, aucune reconnexion demandée |
| Connexion React → dashboard Streamlit, rôle `client` | 3 entrées (Mon compte, Mes opérations, Mes alertes) |
| Paramètre `?t=` après redirection | Retiré de l'URL |
| Rejeu du même jeton | 401 |
| Jeton inexistant | 401 |
| `POST /api/auth/handoff` sans authentification | 403 |
| Erreurs JavaScript | 0 |

Un incident de vérification mérite d'être noté : le mécanisme a d'abord semblé défaillant
alors que le code était correct. Le serveur Streamlit, démarré avant la modification du
module `utils/auth.py`, n'avait pas rechargé celui-ci — l'endpoint de consommation n'était
jamais appelé. Un redémarrage a suffi. Streamlit recharge les scripts de page, mais pas
systématiquement les modules importés.

### 13.9 État et limite connue

| Élément | État |
|---|---|
| Socle Vite + React, build de production | Opérationnel |
| Jetons de design extraits | Opérationnel |
| Écran de connexion | Opérationnel, sans erreur console |
| Flux CSRF + JWT + `/me` | Opérationnel |
| Écrans d'analyse (tableau de bord, alertes, supervision) | Opérationnels |
| Espace client React | Écran d'attente — l'API n'expose pas encore d'endpoint restreint au compte |
| **Renouvellement automatique du jeton** | **Non implémenté** |

Le jeton d'accès expire au bout de 15 minutes et le client ne traite pas encore le code
401 : au-delà de ce délai, l'application échoue silencieusement. Le jeton de
rafraîchissement et sa rotation fonctionnent ; il manque l'interception du 401 pour
rejouer la requête. Ce point est prioritaire pour la suite.

---

## 14. Corrections de sécurité post-audit

L'audit de conformité (section 7) avait relevé des écarts entre les mesures déclarées et
leur effectivité réelle. Trois d'entre eux ont été corrigés, car ils devenaient
exploitables dès lors qu'un front React porte un jeton `Bearer`.

### 14.1 API totalement indisponible

Le `TrustedHostMiddleware` était configuré avec `allowed_hosts=[..., "10.*", "192.168.*"]`.
Starlette n'accepte le joker qu'en tête de domaine et lève une `AssertionError` à la
première requête : **toute** requête, `/health` comprise, renvoyait 500. Les motifs
invalides ont été retirés.

### 14.2 Déconnexion sans effet serveur

L'endpoint `/api/auth/logout` se contentait de supprimer les cookies. Avec un client qui
transmet le jeton en en-tête `Bearer`, celui-ci restait **valide jusqu'à son expiration**,
soit 15 minutes après la déconnexion. Reproduit avant correction : `200` sur un endpoint
protégé après un logout réussi.

Deux causes : le logout ne révoquait pas le jeton, et `decode_access_token()` ne
consultait jamais la liste de révocation. Les deux fonctions de décodage interrogent
désormais `is_token_revoked()`, et le logout révoque le jeton puis détruit les sessions
serveur de l'utilisateur. Vérifié après correction : **401**.

### 14.3 Rotation du jeton de rafraîchissement déclarative

`/api/auth/refresh` appelait bien `revoke_token(old_jti)`, mais
`decode_refresh_token()` ne vérifiait pas la révocation : le même jeton de
rafraîchissement pouvait être rejoué indéfiniment. Vérifié après correction : le premier
usage renvoie `200`, le rejeu `401`.

### 14.4 Contrôles de non-régression

| Contrôle | Résultat |
|---|---|
| Endpoint protégé sans jeton | 401 |
| Jeton malformé | 401 |
| Jeton après déconnexion | 401 |
| Rejeu d'un jeton de rafraîchissement | 401 au second usage |
| Verrouillage anti-force brute | Déclenché à la 6ᵉ tentative, refuse même le mot de passe correct |
| En-têtes de sécurité | 8 présents |
| CORS depuis une origine non autorisée | Aucun `Access-Control-Allow-Origin` |
| Secrets dans le bundle front | Aucun |
| Jeton dans `localStorage` / `sessionStorage` | Aucun |

### 14.5 Autorisation absente de l'API — faille critique

Le contrôle d'accès décrit en section 12 avait été implémenté **uniquement dans le
dashboard Streamlit**. Une campagne de tests menée après la migration React a révélé que
les endpoints de l'API ne vérifiaient que l'*authentification*, jamais l'*autorisation* :
tout utilisateur porteur d'un jeton valide accédait à toutes les données.

Comportement reproduit avec un jeton de rôle `client` :

| Appel | Avant correction | Donnée exposée |
|---|---|---|
| `GET /alerts?limit=200` | 200 | **181 alertes**, soit la totalité de la base |
| `GET /stats` | 200 | Statistiques globales de fraude |
| `GET /model/info` | 200 | Caractéristiques du modèle |
| `GET /api/admin/sessions` | 403 | — (seul endpoint déjà protégé par `require_role`) |

La gravité tenait au contexte : tant que seul Streamlit consommait les données, le
filtrage applicatif suffisait en pratique. Dès lors qu'un front React interroge l'API
directement, ce filtrage devient contournable par une simple requête HTTP. Le cloisonnement
décrit en section 12 était donc contredit par l'API elle-même.

**Correction.** Une garde `_deny_client()` a été ajoutée aux endpoints d'analyse globale,
et la consultation d'une alerte unitaire est désormais restreinte au compte de
l'utilisateur :

```python
def _deny_client(user: UserInfo) -> None:
    if user.role == "client":
        raise HTTPException(status_code=403, detail="Role 'client' not authorized...")

# Consultation unitaire : 404 et non 403, pour ne pas confirmer l'existence
# d'une alerte portant sur le compte d'un tiers.
if user.role == "client":
    account = _USERS.get(user.user_id, {}).get("account", "")
    if account not in (row.get("nameOrig"), row.get("nameDest")):
        raise HTTPException(404, f"Alert {alert_id} not found")
```

Matrice d'accès après correction, vérifiée par requêtes réelles :

| Endpoint | `client` | `analyst` | `admin` |
|---|---|---|---|
| `GET /alerts` | 403 | 200 | 200 |
| `GET /stats` | 403 | 200 | 200 |
| `GET /model/info` | 403 | 200 | 200 |
| `GET /api/admin/sessions` | 403 | 403 | 200 |
| `GET /alerts/{id}` d'un tiers | 404 | 200 | 200 |

Le choix du code **404 plutôt que 403** pour une alerte appartenant à un tiers est
délibéré : un 403 confirmerait l'existence de la ressource et permettrait d'énumérer les
identifiants d'alertes.

### 14.6 Persistance de l'état de sécurité

La déconnexion de tous les utilisateurs à chaque redémarrage n'était pas une mesure de
sécurité mais un **défaut de persistance** — et, sur un point au moins, un affaiblissement
réel : un attaquant verrouillé après cinq tentatives retrouvait ses droits dès le
redémarrage suivant.

Deux causes distinctes ont été corrigées.

**Clés de signature régénérées à chaque import.** `SECRET_KEY` et `REFRESH_SECRET`
retombaient sur `secrets.token_urlsafe(64)` en l'absence de variable d'environnement : une
nouvelle clé à chaque démarrage, invalidant tous les jetons émis précédemment, et des clés
différentes d'une instance à l'autre derrière un répartiteur de charge. Les clés sont
désormais lues dans l'environnement, puis dans `.env` (ignoré par git, permissions `600`),
et générées une seule fois à défaut.

Vérifié : deux processus distincts chargent la même empreinte de clé (`51c3378dee85aba7`).

**Sessions en mémoire du processus.** Le dictionnaire `_sessions` a été remplacé par un
magasin SQLite, `src/db/session_store.py`, adossé à `data/security.db`.

```python
CREATE TABLE IF NOT EXISTS sessions (
    id_hash         TEXT PRIMARY KEY,   -- empreinte SHA-256, jamais l'identifiant
    user_id         TEXT NOT NULL,
    created_at      REAL NOT NULL,
    last_activity   REAL NOT NULL,
    ip              TEXT,
    user_agent_hash TEXT
);
```

**L'identifiant de session n'est jamais stocké en clair.** Seule son empreinte SHA-256
l'est, exactement comme pour un mot de passe : une copie de `security.db` ne livre aucun
identifiant rejouable, l'original n'existant que dans le cookie du porteur. La déconnexion
globale travaille donc sur les empreintes (`destroy_sessions_of`), l'application n'ayant
aucun moyen de retrouver les identifiants en clair.

Le même traitement a été appliqué au **jeton de remise de session** (section 13.7), qui
transite par l'URL : le magasin n'en conserve que l'empreinte.

Vérifications :

| Contrôle | Résultat |
|---|---|
| Clé de signature identique entre deux processus | Oui |
| Session créée dans un processus, validée dans un autre | Oui |
| Session détruite puis revalidée | `None` |
| Identifiant en clair présent dans `security.db` | Non |

**Ce qui reste en mémoire.** Les verrouillages anti-force brute, la fenêtre de limitation
de débit et la liste de révocation n'ont pas été migrés : ils repartent encore à zéro au
redémarrage. Le magasin introduit ici fournit le modèle pour le faire.

### 14.9 Renforcements de sécurité et d'architecture

Cinq faiblesses identifiées lors de la revue ont été traitées.

#### 1. Source unique des règles d'autorisation

Le cloisonnement était écrit **deux fois** : une garde côté API, et un filtrage manuel
dans le dashboard, qui lit les données directement sans passer par l'API. C'est
exactement ce qui avait produit la faille de la section 14.5 — règles correctes d'un
côté, absentes de l'autre.

Un module unique, `src/api/authz.py`, porte désormais les règles. L'API et le dashboard
l'appellent tous les deux :

```python
ACCES_PAGES = {
    "1_Transactions": ROLES_ANALYSE,
    "6_Supervision":  ROLE_ADMIN,
    "8_Mes_Alertes":  ROLE_CLIENT,
}

def roles_autorises(page: str) -> tuple[str, ...]:
    return ACCES_PAGES.get(page, ())   # page inconnue -> fermee
```

Chaque page déclare désormais son nom (`require_auth(page="6_Supervision")`) plutôt que
ses rôles. **Une page ajoutée sans être déclarée est fermée par défaut**, au lieu d'être
ouverte par omission — le défaut bascule du côté sûr.

#### 2. Persistance des états de sécurité

Trois états vivaient en mémoire et repartaient à zéro au redémarrage. Pour les
verrouillages, cette absence de persistance **affaiblissait** la sécurité : un attaquant
bloqué retrouvait ses droits au moindre redéploiement.

`src/db/security_store.py` les persiste dans `data/security.db` : tentatives de connexion,
jetons révoqués, journal d'audit. Comme pour les sessions, **les clés sont stockées
hachées** — ni adresse IP ni nom de compte en clair. Une purge (`purge_security_stores`)
borne les registres : un jeton expiré n'a plus besoin d'être révoqué.

#### 3. Verrouillage par compte, et non par IP seule

Le verrou était indexé sur l'adresse IP : quelques centaines d'adresses suffisaient à ne
jamais le déclencher, alors que c'est précisément le scénario du bourrage d'identifiants.
Les tentatives sont désormais comptées **sur l'IP et sur le compte visé**.

Par ailleurs, `X-Forwarded-For` et `CF-Connecting-IP` n'étaient pas vérifiables : un
client pouvait les forger et contourner la limitation de débit. Ces en-têtes ne sont
désormais lus que si `TRUST_PROXY=1` déclare explicitement un proxy de confiance en
amont ; **par défaut, seule l'adresse de la connexion fait foi**.

#### 4. Journal d'audit persisté

Le middleware d'audit écrivait dans les logs applicatifs, donc volatils — alors que la
page Supervision permet de changer un rôle, désactiver un compte ou réinitialiser un mot
de passe. Une table `audit_log` conserve désormais horodatage, acteur, action, cible, IP
et détails. Sont tracés : connexions réussies et échouées, déconnexions, changements de
rôle, activations, réinitialisations et purges.

Un onglet **Audit** a été ajouté à la page Supervision (filtrable par action), et un
endpoint `GET /api/admin/audit` l'expose.

#### 5. Cookies et HTTPS

L'API ne chiffre rien elle-même : en production elle doit être placée derrière une
terminaison TLS. L'attribut `Secure` des cookies suit désormais une variable dédiée
(`COOKIES_SECURE`), forçable par `FORCE_SECURE_COOKIES=1` pour tester derrière un proxy
TLS. Surtout, **l'écart est signalé au démarrage** plutôt que tu :

```
Mode developpement : HTTP en clair, cookies sans attribut Secure.
```

#### Vérifications

15 tests dédiés (`tests/test_hardening.py`), portant alors la suite à **66 tests** (**71** après la migration décrite en 14.12) :

| Contrôle | Résultat |
|---|---|
| Page non déclarée dans `authz` | fermée par défaut |
| Client sans compte rattaché / rôle inconnu | aucune donnée visible |
| Révocation vue par une autre instance du magasin | oui |
| Jeton révoqué puis expiré | purgé |
| IP et compte dans `login_attempts` | jamais en clair |
| 5 tentatives réparties sur 5 adresses | aucun verrou IP, **compte verrouillé** |
| Confiance au proxy par défaut | désactivée |
| Entrée d'audit écrite puis relue | oui |

Vérification en navigateur : 7 pages pour l'administrateur dont l'onglet Audit peuplé de
12 entrées, 6 pour l'analyste, 3 pour le client, aucun refus sur la navigation normale,
aucune erreur JavaScript.

### 14.12 Migration du dashboard vers l'API

La section 14.9 avait supprimé la **duplication des règles** d'autorisation, sans
supprimer la duplication du **chemin de données** : le dashboard continuait de lire le
parquet et SQLite directement. Cette dernière étape a été franchie.

#### Avant / après

| | Avant | Après |
|---|---|---|
| Transactions | `pd.read_parquet(...)` | `GET /transactions` |
| Alertes | `AlertDatabase.get_alerts()` | `GET /alerts` |
| Statistiques | `AlertDatabase.get_stats()` | `GET /stats` |
| Mise à jour d'alerte | `AlertDatabase.update_alert()` | `PATCH /alerts/{id}` |
| Autorisation | appliquée **deux fois** | appliquée **une fois**, côté serveur |

#### Endpoints ajoutés ou revus

- `GET /transactions` : nouveau, filtré par `authz.filtrer_transactions`.
- `GET /alerts` et `GET /stats` : **ne refusent plus le client, ils le filtrent**. Fermer
  ces endpoints aurait rendu l'espace client impossible à servir par l'API ; le périmètre
  est donc restreint plutôt que l'accès interdit.
- `POST /api/auth/handoff/consume` : renvoie désormais un jeton d'accès. Le dashboard ne
  connaît pas le mot de passe de l'utilisateur après une remise de session ; sans jeton il
  ne pourrait rien lire.

#### Faille découverte pendant la migration

`PATCH /alerts/{id}` ne portait **aucun contrôle d'autorisation** : tout utilisateur
authentifié, y compris un client, pouvait modifier le statut, l'analyste assigné ou le
commentaire de **n'importe quelle** alerte. Le défaut était masqué tant que le dashboard
écrivait en base directement.

Chaque rôle ne peut désormais modifier que ce qui le concerne :

| Appelant | Champ | Résultat |
|---|---|---|
| client, sa propre alerte | `client_response` | **200** |
| client, sa propre alerte | `status` | **403** |
| client, alerte d'un tiers | `client_response` | **404** |
| analyste | `status` | 200 |
| analyste | `client_response` | **403** — c'est la parole du client |

#### Conséquence mesurée : la limitation de débit

Chaque rendu de page consomme désormais du quota API. Les 100 requêtes par minute et par
IP étaient atteintes dès la navigation normale, et les tests échouaient en `429`. Le
plafond par défaut a été porté à 600, et le dashboard met les réponses en cache
(`st.cache_data`, 120 s pour les transactions, 60 s pour les alertes), avec une **clé de
cache par rôle et par compte** afin que deux profils ne partagent jamais de données.

Ce point mérite d'être retenu : derrière un proxy partagé, tous les utilisateurs
présentent la même adresse. Un plafond par IP devient alors un plafond collectif, et le
trafic interne doit être exempté ou identifié autrement.

#### Vérifications

| Contrôle | Résultat |
|---|---|
| `GET /transactions` — analyste / client | 5 000 / 77 lignes |
| `GET /stats` — analyste / client | 5 000 tx, 296 alertes / 77 tx, 3 alertes |
| Alertes servies au client | toutes rattachées à son compte |
| Matrice du `PATCH` | conforme au tableau ci-dessus |
| Navigation complète, trois rôles | 7 / 6 / 3 pages, aucun refus, aucune erreur |
| Aperçu de la barre latérale | 5 000 transactions pour l'analyste, **77 pour le client** |

Suite portée à **71 tests**.

### 14.13 Traçabilité des accès aux données

Le journal d'audit couvrait les actions d'administration et les connexions. Une
plateforme manipulant des **données financières nominatives** doit aussi pouvoir
répondre à la question « qui a consulté quoi ». Chaque lecture est donc tracée.

| Action journalisée | Déclencheur | Détails enregistrés |
|---|---|---|
| `consultation_transactions` | `GET /transactions` | nombre de lignes, périmètre, décalage |
| `consultation_alertes` | `GET /alerts` | nombre de lignes, périmètre, filtres |
| `consultation_alerte` | `GET /alerts/{id}` | identifiant du dossier |
| `consultation_refusee` | accès hors périmètre | identifiant visé |
| `login_reussi`, `login_echoue` | `POST /api/auth/login` | motif de l'échec |
| `deconnexion` | API **et dashboard** | origine |
| `modification_alerte` | `PATCH /alerts/{id}` | champs modifiés |
| `changement_role`, `activation_compte`, `reinitialisation_mdp` | Supervision | cible, nouvelle valeur |

Le **périmètre** figure dans chaque trace : `global` pour un analyste, le numéro de
compte pour un client. Une consultation anormalement large par un compte habituellement
restreint devient donc visible.

**`consultation_refusee` est le signal le plus utile.** Une tentative d'accès à un
dossier hors périmètre ne se contente pas d'être bloquée : elle laisse une trace
nominative. Un client qui essaierait d'énumérer des identifiants d'alertes apparaîtrait
immédiatement dans le journal.

Un oubli a été corrigé au passage : la **déconnexion depuis le dashboard** n'était pas
tracée, alors que celle passant par l'API l'était — le journal donnait donc une vision
incomplète des fins de session.

Extrait réel après une séquence de test :

```
consultation_refusee       client   ALT-1000
consultation_alerte        client   ALT-1003
consultation_alertes       client   {"lignes": 1, "perimetre": "C803116137"}
consultation_alertes       analyst  {"lignes": 5, "perimetre": "global"}
consultation_transactions  client   {"lignes": 10, "perimetre": "C803116137"}
consultation_transactions  analyst  {"lignes": 10, "perimetre": "global"}
```

Six tests couvrent cette traçabilité.

#### Scellement du journal

Un journal d'audit modifiable ne prouve rien : un administrateur disposant d'un accès à
la base pouvait effacer la trace de ses propres actions. Chaque entrée **scelle la
précédente** par une empreinte chaînée :

```python
def _sceau(precedent, instant, acteur, action, cible, ip, details):
    brut = "|".join([precedent, f"{instant:.6f}", acteur, action, cible, ip, details])
    return hashlib.sha256(brut.encode()).hexdigest()
```

Toute modification change l'empreinte de l'entrée ; toute suppression rompt le lien avec
la suivante. `verifier_integrite()` rejoue la chaîne et **désigne l'entrée fautive** :

| Scénario | Résultat |
|---|---|
| Journal intact | `intacte: True`, 139 entrées |
| Champ `acteur` modifié sur l'entrée 41 | `rupture: 41`, motif **contenu modifié** |
| Entrée 41 supprimée | `rupture: 42`, motif **chaînon manquant ou réordonné** |

Les 139 entrées antérieures à cette évolution ont été scellées par une migration unique
au premier démarrage.

**Purge et rétention.** Une purge rompt nécessairement le chaînage. Plutôt que de laisser
une chaîne invalide, `purger_audit()` consigne l'opération — nombre d'entrées retirées et
**empreinte de la dernière supprimée, qui sert d'ancrage vérifiable** — puis rescelle la
chaîne restante. La trace de la purge est elle-même dans le journal.

L'état du scellement est affiché en tête de l'onglet Audit et exposé par
`GET /api/admin/audit/integrity`. Vérifié en navigateur : « Journal scellé et vérifié :
178 entrées, chaînage intact. »

Quatre tests supplémentaires couvrent le scellement — altération, suppression et purge —
portant la suite à **81 tests**.

**Limite assumée.** Le scellement rend la falsification *détectable*, non *impossible* :
un attaquant disposant d'un accès en écriture complet pourrait recalculer toute la
chaîne. Une protection forte supposerait un journal en écriture seule, externalisé, ou
un ancrage périodique signé.

### 14.14 Campagne de tests de non-régression

| Famille | Portée | Résultat |
|---|---|---|
| Cloisonnement par rôle (Streamlit) | 5 scénarios via `AppTest` | Conforme |
| Page Supervision | 4 scénarios, 13 sections rendues | Conforme |
| Pages servies | 9 pages Streamlit | 200 |
| Matrice d'accès API | 4 endpoints × 3 rôles | Conforme |
| Front React | Connexion complète en Chrome | 0 erreur console |
| Dépendances front | `npm audit` | 0 vulnérabilité |

### 14.15 Écarts subsistants

La **croissance non bornée du registre de révocation**, relevée plus haut, est corrigée
par la persistance et la purge décrites en 14.9. Reste un défaut de conception à trancher :

- **Déconnexion globale.** La correction décrite en 14.2 détruit *toutes* les sessions
  serveur de l'utilisateur. Une déconnexion depuis React ferme donc également une session
  Streamlit ouverte en parallèle. Le comportement est défendable mais doit être un choix
  explicite, non un effet de bord.
Les écarts suivants ont été corrigés depuis (section 14.9) : verrouillage indexé sur
l'IP seule, confiance aveugle aux en-têtes de proxy, absence de journal d'audit
persisté, et attribut `Secure` des cookies non configurable.

Restent assumés à ce stade du projet, et documentés pour la transparence :
`X-RateLimit-Reset`
renvoie l'instant courant au lieu de la fin de fenêtre ; la CSP autorise
`style-src 'unsafe-inline'` ; les mots de passe par défaut figurent en clair dans le
code et le registre `_USERS` vit en mémoire ; les compteurs de limitation de débit ne
sont ni persistés ni partagés entre instances ; l'API n'assure pas elle-même la
terminaison TLS.

---

## 15. Analyse critique du modèle

### 15.1 Le signal d'alerte

Les quatre modèles entraînés (XGBoost, LightGBM, Random Forest, Stacking) affichent des
métriques **toutes égales à 1,000** sur le jeu de test, avec zéro faux positif et zéro
faux négatif. En détection de fraude, où le déséquilibre de classes est extrême
(0,129 % de fraudes sur 6 362 620 transactions), un tel résultat ne traduit jamais une
performance : il signale un artefact.

L'analyse SHAP confirmait le soupçon : `amount_equals_balance` pèse 0,198 quand la
variable suivante est à 0,004, soit **cinquante fois moins**.

### 15.2 Mesure du pouvoir discriminant

Sur le jeu de données complet :

| `amount_equals_balance` | Légitimes | Fraudes |
|---|---|---|
| 0 | 6 354 326 | 179 |
| 1 | **81** | **8 034** |

- `P(fraude | amount_equals_balance = 1)` = **99,00 %**
- `P(amount_equals_balance = 1 | fraude)` = **97,82 %**

Autrement dit, la règle triviale `si montant == solde alors fraude` atteint à elle seule
une **précision de 0,990, un rappel de 0,978 et un F1 de 0,984**. Une ligne de code égale
pratiquement le modèle entraîné.

### 15.3 Une fuite structurelle, non une variable fautive

La suppression de `amount_equals_balance` **ne dégrade pas** les performances : la
variable `orig_balance_ratio`, définie comme `montant / solde_initial`, vaut exactement
1,0 dans le même cas et reconstruit l'information à l'identique. Il en va de même pour
`balance_error_orig`.

Ablation progressive, découpage **temporel** (70 % des pas de temps en entraînement),
1 899 033 transactions de test dont 4 570 fraudes :

| Variables retenues | AUC-PR | F1 | Précision | Rappel |
|---|---|---|---|---|
| Toutes | 0,9998 | 0,9989 | 0,9985 | 0,9993 |
| Sans `amount_equals_balance` | 1,0000 | 0,9997 | 0,9993 | 1,0000 |
| Sans le ratio non plus | 1,0000 | 0,9996 | 0,9991 | 1,0000 |
| **Sans toute la famille solde** | **0,7734** | **0,3318** | **0,2082** | **0,8177** |

La cause est le générateur PaySim lui-même : ses agents frauduleux **vident toujours le
compte intégralement**. Toute variable croisant `amount` et `oldbalanceOrg` révèle donc la
fraude par construction. Le modèle n'a pas appris la fraude, il a appris une règle du
simulateur.

### 15.4 Performance réaliste et arbitrage métier

En écartant la famille de variables de solde de l'émetteur, et après optimisation du
seuil :

- **AUC-PR : 0,7734**
- Seuil optimal 0,998 → **F1 0,785, précision 0,909, rappel 0,691**

Les variables qui portent alors le signal sont `is_cashout` (0,369), `is_transfer`
(0,298) et `dest_unchanged` (0,242) — des motifs de comportement, et non une égalité
comptable.

L'arbitrage opérationnel est plus instructif que toute métrique agrégée :

| Rappel visé | Précision | Alertes à traiter (sur 1,9 M transactions) |
|---|---|---|
| 69 % (seuil optimal) | 0,909 | ~3 500 |
| 80 % | 0,414 | 8 824 |
| 90 % | 0,020 | **202 714** |

Viser 90 % de rappel génère un volume d'alertes inexploitable par une équipe de trois
analystes. C'est précisément le compromis que doit trancher une direction de la lutte
contre la fraude.

### 15.5 Conséquence opérationnelle : un modèle incapable de hiérarchiser

L'artefact ne faussait pas seulement les métriques : il rendait le modèle **inutilisable
en production**. Mesuré sur le modèle initial, pour 300 transactions :

| Sortie du modèle | Valeur |
|---|---|
| Probabilités distinctes | **2** |
| Fraudes | toutes à 0,550 |
| Transactions légitimes | toutes à 0,450 |

Les 31 arbres votaient à l'identique, la séparation étant parfaite. Le modèle répondait
donc « fraude / pas fraude » sans jamais ordonner les dossiers — alors qu'un moteur de
score sert précisément à dire *lequel instruire en premier*.

Cela s'est traduit à l'écran : les seuils de niveau de risque étant fixés à 0,50 et 0,80,
**aucune transaction ne pouvait atteindre le niveau Élevé**. Le filtre correspondant
renvoyait systématiquement un tableau vide, défaut initialement pris pour un bug
d'interface.

### 15.6 Réentraînement sans la famille fuitée

Le script `src/retrain_without_leak.py` réentraîne en écartant les cinq variables dérivées
de la relation montant / solde émetteur :

```python
FUITE = ["amount_equals_balance", "orig_balance_ratio",
         "balance_error_orig", "balance_delta_orig", "orig_emptied"]
```

Découpage temporel du projet (train 6 044 570 / test 196 601, 1,09 % de fraudes dans le
test), négatifs d'entraînement sous-échantillonnés au dixième, jeu de test intégral.

| | Modèle initial | Modèle corrigé |
|---|---|---|
| AUC-PR | 1,000 | **0,801** |
| AUC-ROC | 1,000 | 0,974 |
| F1 (seuil optimal) | 1,000 | 0,801 |
| Précision | 1,000 | 0,949 |
| Rappel | 1,000 | 0,693 |
| **Probabilités distinctes** | **2** | **1 001** |
| Étendue des scores | 0,450 – 0,550 | 0,000 – 1,000 |

Les métriques baissent, et c'est le résultat attendu : elles mesurent désormais une
capacité de détection et non la restitution d'une règle du simulateur. Surtout, le modèle
**ordonne** les dossiers, ce qui rend exploitables la file prioritaire de l'analyste
(section 12.8) et les niveaux de risque.

L'échantillon du dashboard et la base d'alertes ont été régénérés avec ce modèle :
232 alertes de niveau Élevé et 64 de niveau Modéré, pour 1 290 scores distincts. Les
artefacts du modèle initial sont conservés dans `models/_avant_correction_fuite/` à des
fins de comparaison.

### 15.7 Audit de fuite residuelle

Pour verifier qu'aucune autre variable ne derive de la cible, le pouvoir discriminant de
chacune a ete mesure **isolement** sur le jeu de test
(`src/audit_leakage.py`, 196 601 lignes, 2 148 fraudes).

Avant exclusion, deux variables depassent 0,95 d'AUC-ROC en solo :

| Variable | AUC-ROC seule | AUC-PR seule |
|---|---|---|
| `amount_equals_balance` | **0,9870** | **0,9724** |
| `balance_delta_orig` | **0,9651** | 0,6566 |

Ce sont exactement deux des cinq variables deja ecartees. **Apres exclusion, aucune
variable ne depasse 0,95** : la plus discriminante est `amount` a 0,8004 d'AUC-ROC pour
0,1808 d'AUC-PR, ce qui est le comportement attendu d'une variable legitime — les gros
montants sont plus risques, sans etre determinants.

**Effet de bord revele par l'audit : cinq variables sont constantes sur le jeu de test**
et n'apportent donc aucune information au moment de la prediction :

`orig_tx_count`, `orig_betweenness`, `orig_in_cycle`, `dest_betweenness`, `dest_in_cycle`

La cause est methodologiquement interessante : les variables de graphe sont calculees sur
le graphe d'**entrainement** (pas de temps 1–490), alors que les comptes du jeu de test
(pas de temps 551–744) n'y figurent pas. C'est un probleme de **demarrage a froid** : le
dispositif ne sait rien d'un compte qu'il n'a jamais vu, ce qui est precisement la
situation d'une fraude sur un compte nouvellement ouvert.

### 15.8 Un algorithme plus puissant que XGBoost ?

La question a ete tranchee par la mesure plutot que par reputation
(`src/compare_algorithms.py`) : meme decoupage temporel, memes variables assainies, meme
jeu de test integral.

| Algorithme | AUC-PR | AUC-ROC | F1 | Precision | Rappel | Duree |
|---|---|---|---|---|---|---|
| **XGBoost** | **0,8010** | 0,9736 | 0,8009 | 0,9490 | 0,6927 | 4,8 s |
| HistGradientBoosting | 0,7981 | **0,9784** | **0,8101** | 0,8893 | **0,7439** | 4,2 s |
| LightGBM | 0,7850 | 0,9729 | 0,7870 | 0,9070 | 0,6951 | 4,8 s |
| Random Forest | 0,7596 | 0,9666 | 0,7356 | 0,8795 | 0,6322 | 39,9 s |
| Regression logistique | 0,7313 | 0,9693 | 0,7245 | 0,8640 | 0,6238 | 1,9 s |

**Conclusion : aucun algorithme ne fait mieux.** Les trois methodes de boosting se tiennent
en 1,6 point d'AUC-PR, soit l'ordre de grandeur du bruit d'echantillonnage. Sur donnees
tabulaires, le gradient boosting constitue l'etat de l'art ; LightGBM et CatBoost en sont
des pairs, non des successeurs.

Le resultat le plus instructif est celui de la **regression logistique** : 0,7313, a peine
7 points sous XGBoost. L'essentiel du signal est donc lineairement accessible. Le plafond
n'est pas fixe par l'algorithme mais par les **variables disponibles** — et c'est la que se
situe le gain possible.

**Piste recommandee : un reseau de neurones sur graphe (GNN).** Elle ne consiste pas a
changer de classifieur mais de *representation*. Sa pertinence tient a trois constats
etablis plus haut :

1. cinq variables de graphe sont inertes sur le jeu de test (demarrage a froid) ;
2. les plongements node2vec sont statiques et calcules une fois sur le graphe
   d'entrainement ;
3. la fraude est un phenomene **relationnel** — chaines de transfert, comptes receveurs
   mutualises —, mal capte par des variables agregees par ligne.

Un GNN apprend la representation d'un compte a partir de son voisinage courant, ce que ni
les degres ni les plongements figes ne font. C'est la piste deja inscrite dans les
perspectives du projet.

> **Cette recommandation a ete testee puis invalidee** sur ce jeu de donnees : voir la
> section 15.9, qui en donne la mesure et la raison.

### 15.9 Prototype GNN : la piste recommandee ne tient pas sur ces donnees

La piste du reseau de neurones sur graphe a ete prototypee plutot que supposee
(`src/gnn_prototype.py`) : deux couches GraphSAGE produisent un plongement par compte,
un MLP classe chaque arete a partir de `[emetteur, destinataire, variables de la
transaction]`. Decoupage temporel identique, famille fuitee exclue, propagation limitee
aux aretes de la periode d'entrainement.

| | AUC-PR | AUC-ROC | F1 |
|---|---|---|---|
| XGBoost | **0,8010** | 0,9736 | 0,8009 |
| GNN (GraphSAGE) | **0,3789** | 0,8911 | 0,3889 |

**Le GNN fait deux fois moins bien.** La cause n'est ni l'implementation ni le
dimensionnement : elle tient a la structure du jeu de donnees.

| Mesure sur PaySim | Valeur |
|---|---|
| Comptes n'apparaissant **qu'une seule fois** | **94,8 %** |
| Occurrences par compte (mediane) | **1** |
| Emetteurs du test deja vus a l'entrainement | **0,3 %** |
| Destinataires du test deja vus | 53,9 % |
| Aretes de test dont **les deux** comptes sont connus | **311 / 196 601, soit 0,16 %** |

Un reseau sur graphe apprend la representation d'un noeud a partir de son voisinage. Or
ici, au moment de predire, **le compte emetteur n'a jamais ete observe dans 99,7 % des
cas** : il n'existe aucun voisinage a propager. Le GNN se rabat alors sur les seules
variables de l'arete, avec un modele bien plus lourd et moins adapte qu'un gradient
boosting — d'ou l'effondrement de l'AUC-PR.

Ce resultat explique retrospectivement l'observation de la section 15.7 : si cinq
variables de graphe sont constantes sur le jeu de test, c'est pour la meme raison.

**Portee de la conclusion.** Elle vaut pour PaySim tel qu'il est genere, non pour la
detection de fraude en general. Sur des donnees bancaires reelles, un client emet des
centaines d'operations sur plusieurs annees et le graphe est dense et persistant : les
methodes relationnelles y sont pertinentes, et c'est d'ailleurs l'etat de l'art du
secteur. La limite est celle du jeu de donnees academique, pas celle de l'approche.

**Enseignement de methode.** Une piste recommandee sur la base d'arguments theoriques
solides — nature relationnelle de la fraude, variables de graphe inertes, plongements
figes — s'est revelee inapplicable des qu'elle a ete mesuree. Le prototype a coute
trente secondes d'entrainement et a evite d'engager des semaines sur une voie sans issue.

### 15.10 Position retenue

Les variables de solde **ne sont pas supprimées** du modèle final : dans de vraies données
bancaires, un compte vidé constitue un signal de fraude légitime et informatif. Ce qui
serait méthodologiquement contestable, c'est de présenter des scores de 1,000 comme une
performance.

Le rapport conserve donc les deux lectures : les métriques brutes, et l'ablation qui en
révèle l'origine. Cette démarche — détecter l'artefact, en chiffrer l'impact, proposer une
performance réaliste — vaut mieux qu'un tableau de scores parfaits dont aucun ne serait
transposable à des données réelles.

---

## 16. Suite de tests et mise en service

### 16.1 Suite de tests

Les vérifications menées tout au long du projet vivaient dans un répertoire temporaire et
disparaissaient à chaque fin de session. Elles ont été rapatriées dans `tests/`, exécutables
par `python3 -m pytest tests/`.

| Fichier | Portée | Tests |
|---|---|---|
| `tests/test_security.py` | Primitives : bcrypt, JWT, révocation, sessions, verrouillage, remise de session, sanitisation, en-têtes | 16 |
| `tests/test_api_rbac.py` | Matrice d'autorisation de l'API, cycle de vie et renouvellement des jetons, CORS, CSRF, traçabilité des accès | 35 |
| `tests/test_dashboard_rbac.py` | Cloisonnement par rôle dans Streamlit, via `AppTest` | 13 |
| `tests/test_hardening.py` | Autorisation unifiée, persistance, verrouillage par compte, audit et sa purge périodique, cookies | 26 |
| `tests/test_contestation.py` | Boucle de contestation client, dossier de démonstration, valeurs manquantes sous pandas 3 (sections 19 et 20) | 12 |
| `tests/test_controle_qualite.py` | Contrôle de qualité de l'échantillon (section 19.4) | 5 |
| `tests/test_renouvellement_jeton.py` | Renouvellement du jeton et écritures CSRF du dashboard (section 19.3) | 8 |
| `tests/test_seed_demo.py` | Données de démonstration (section 20.4) | 2 |
| **Total** | | **117** |

Les effectifs sont ceux que collecte `pytest --collect-only` ; les tests paramétrés comptent pour autant de cas.

Les tests d'API, ainsi que les tests du dashboard qui chargent des données, sont
automatiquement ignorés (`skip`) si le serveur n'est pas démarré, afin que la suite reste
exécutable hors environnement complet et en intégration continue (section 19.5).

Trois propriétés méritent d'être soulignées, car elles correspondent aux défauts
réellement rencontrés :

- `test_jeton_invalide_apres_deconnexion` échouait avant la correction de la section 14.2 ;
- `test_refresh_non_rejouable` échouait avant celle de la section 14.3 ;
- `test_client_refuse_sur_les_pages_analyse` et les tests de la matrice d'API couvrent la
  faille de la section 14.5, qui n'avait été détectée que tardivement.

### 16.2 Mise en service

La plateforme repose sur trois services, à démarrer dans cet ordre :

```bash
# 1. API (authentification, autorisation, donnees)
python3 -m uvicorn src.api.main:app --port 8010

# 2. Dashboard Streamlit (les neuf ecrans)
cd dashboard && python3 -m streamlit run app.py --server.port 8501

# 3. Front React (authentification)
cd frontend && npm run dev        # http://localhost:5173
```

Le parcours nominal débute sur `http://localhost:5173` : connexion React, puis remise de
session automatique vers le dashboard Streamlit (section 13.7).

| Compte | Rôle | Périmètre |
|---|---|---|
| `mohamed` | Administrateur | 2 écrans : état de la plateforme et Supervision (section 25) |
| `responsable` | Responsable cellule fraude | 8 écrans, dont Pilotage (section 23) |
| `analyst` | Analyste fraude | 7 écrans |
| `client` | Client | 3 écrans, limités au compte `C735323689` |

Les mots de passe proviennent de `.env` (`FRAUDSCORE_PWD_*`), lu par `mot_de_passe_amorce()` et absent du dépôt. Le compte de démonstration `admin` initial a été supprimé au profit de `mohamed`. Les empreintes sont hachées en base ; la conservation des mots de passe d'amorçage en clair dans `.env` reste un écart
assumé pour un projet académique (section 14.7) : en production, ils proviendraient d'une
base ou d'un gestionnaire de secrets.

Deux points d'attention en démonstration : cinq tentatives échouées verrouillent l'adresse
IP pendant quinze minutes, y compris pour le mot de passe correct ; et les registres étant
en mémoire, un redémarrage des services remet tous les compteurs à zéro.

---

## 17. Synthèse — architecture et sécurité

Cette section rassemble en une page ce que les sections 12 à 16 détaillent
chronologiquement. Elle est destinée à une lecture d'ensemble.

### 17.1 Architecture

Trois services, avec une responsabilité unique chacun.

```
Navigateur ─> React (5173)      authentification, rien d'autre
                 │ jeton de remise à usage unique, 60 s
                 ▼
           Streamlit (8501)    les 10 écrans
                 │ jeton JWT porté à chaque appel
                 ▼
            FastAPI (8010)      autorisation + données
                 ▼
     alerts.db · security.db · parquet · modèle
```

Deux principes structurent l'ensemble.

**Le dashboard ne lit plus aucune donnée directement** : tout passe par l'API, qui
applique les règles (section 14.12).

**Ces règles vivent dans un seul fichier**, `src/api/authz.py`, consulté aussi bien par
l'API que par le dashboard. Une page qui n'y est pas déclarée est fermée par défaut
(section 14.9).

Ces deux principes résultent d'une correction, non d'une conception initiale : le
cloisonnement était auparavant écrit deux fois, et c'est précisément ce qui avait laissé
passer une faille — un client pouvait lire les 181 alertes via l'API pendant que le
dashboard l'en empêchait (section 14.5).

### 17.2 Sécurité

| Couche | Mesures |
|---|---|
| **Authentification** | bcrypt ; JWT d'accès 15 min et de rafraîchissement 24 h avec rotation effective ; verrouillage après 5 tentatives **par IP et par compte** ; sessions à double délai, 30 min d'inactivité et 8 h absolu |
| **Autorisation** | trois rôles contrôlés côté serveur avant tout rendu ; un client ne modifie que sa propre réponse sur sa propre alerte, un analyste ne peut pas la falsifier |
| **Transport** | CSRF en double-submit ; CORS restreint et placé en couche la plus externe, pour qu'un 401 ou un 429 reste lisible ; 12 en-têtes de sécurité |
| **Traçabilité** | journal persistant **scellé par chaînage d'empreintes** : toute modification ou suppression est détectée et localisée ; connexions, échecs, déconnexions, consultations avec leur périmètre, actions d'administration |
| **Persistance** | sessions, verrouillages et révocations survivent au redémarrage, identifiants stockés hachés |

### 17.3 Faiblesses relevées, puis traitées

Les trois faiblesses identifiées dans cette synthèse ont été corrigées.

#### Aucun secret dans le dépôt

Les comptes vivaient dans un dictionnaire Python, mots de passe en clair au milieu du
code — donc versionnés, donc présents dans l'historique Git même après suppression.

Un registre persistant (`src/db/user_store.py`) les stocke désormais en base, hachés par
bcrypt. Les mots de passe d'amorçage sont lus dans `.env`, ignoré par git ; un mot de
passe absent est **généré aléatoirement, écrit dans ce fichier et signalé dans les
logs**. Le code ne contient plus que le nom de la variable d'environnement.

Conséquence pour l'administration : modifier un rôle, désactiver un compte ou
réinitialiser un mot de passe **persiste** désormais, là où ces actions ne vivaient qu'en
mémoire du processus et disparaissaient au redémarrage.

Un test parcourt l'ensemble de `src/` et `dashboard/` pour vérifier qu'aucun mot de passe
n'y figure, et les tests eux-mêmes lisent leurs identifiants depuis `.env`.

#### Limitation de débit par utilisateur

Le plafond était indexé sur l'adresse IP : derrière un proxy partagé, tous les
utilisateurs présentent la même adresse et se bloquent mutuellement. La clé de comptage
est désormais **l'utilisateur authentifié**, l'adresse ne servant que pour le trafic
anonyme :

```python
def cle_de_debit(request):
    entete = request.headers.get("Authorization", "")
    if entete.startswith("Bearer "):
        payload = jwt.decode(entete[7:], SECRET_KEY, ...)
        if payload.get("sub"):
            return f"user:{payload['sub']}"
    return f"ip:{_get_client_ip(request)}"
```

Vérifié : deux utilisateurs authentifiés depuis la même adresse disposent chacun de leur
quota (599 restantes pour l'un comme pour l'autre), tandis que le trafic anonyme partage
un compteur par adresse. Un jeton invalide retombe sur l'adresse.

L'en-tête `X-RateLimit-Reset`, qui renvoyait l'instant courant — donc une valeur toujours
périmée —, indique maintenant la fin réelle de la fenêtre glissante.

#### HTTPS

L'API ne chiffre toujours rien par elle-même : c'est le rôle d'une terminaison TLS en
amont. Elle peut désormais **refuser le trafic en clair** lorsque `ENFORCE_HTTPS=1`, et
continue de signaler au démarrage qu'elle tourne en HTTP lorsque ce n'est pas le cas.

#### Ce qui reste

Le scellement du journal rend la falsification **détectable, non impossible** : quelqu'un
disposant d'un accès complet en écriture pourrait recalculer toute la chaîne. Une
protection forte supposerait un journal externalisé en écriture seule, ou un ancrage
périodique signé.

Les compteurs de limitation de débit restent en mémoire du processus : ils ne sont ni
persistés ni partagés entre instances.

Cinq tests supplémentaires couvrent ces renforcements, portant la suite à **86 tests**.

---

## 18. Conclusion

La Phase 2 du projet FraudScore a permis de passer d'une conception théorique à une plateforme fonctionnelle et sécurisée :

- **Dashboard professionnel** : 8 pages — dont la supervision et l'espace client — avec un design system cohérent (warm beige/gold), des KPI sparklines, des heatmaps, des graphes interactifs et un assistant d'analyse
- **Pipeline ML** : 4 modèles entraînés avec validation croisée, stacking et explicabilité SHAP, puis **réentraînés sans la famille de variables fuitée** (AUC-PR 0,801, section 15.6)
- **API sécurisée** : 17 mesures de sécurité Cloudflare implémentées (JWT, CSRF, rate limiting, brute force protection, security headers, HSTS, session management, input sanitization, CORS restrictif, etc.)
- **Responsive design** : 4 breakpoints assurant une utilisation sur desktop, tablette et mobile
- **Renommage** : transition de FraudGuard vers FraudScore sur l'ensemble de la codebase
- **Contrôle d'accès par rôle** : trois profils (administrateur, analyste, client) aux périmètres de données disjoints, contrôlés côté serveur et non à l'affichage
- **Journal d'audit scellé** : chaînage par empreinte rendant toute altération détectable, avec purge consignée
- **Architecture hybride React / Streamlit** : React porte l'authentification, Streamlit les dix écrans, reliés par une remise de session à usage unique
- **Suite de tests** : **117 tests**, exécutés à chaque *push* par intégration continue, couvrant les primitives de sécurité, la matrice d'autorisation de l'API, le cloisonnement du dashboard et les renforcements
- **Autorisation centralisée** : les règles vivent dans un module unique (`src/api/authz.py`) et le dashboard lit ses données **via l'API**, de sorte que le cloisonnement ne soit plus écrit deux fois (sections 14.9 et 14.12)
- **État de sécurité persisté** : sessions, verrouillages, jetons révoqués et journal d'audit survivent au redémarrage, identifiants stockés hachés
- **Analyse critique du modèle** : identification et quantification d'une fuite structurelle du générateur PaySim, avec proposition d'une performance réaliste

### Enseignements méthodologiques

Trois constats dépassent le cadre technique de ce projet.

**Des métriques parfaites sont un signal d'alerte, pas un résultat.** Les 1,000 obtenus
par les quatre modèles ne mesuraient pas une capacité de détection mais une règle du
simulateur. Sans l'ablation menée en section 15, le rapport aurait présenté comme
performance ce qui n'était qu'un artefact de génération des données.

**Une mesure de sécurité déclarée n'est pas une mesure de sécurité effective.** L'audit a
montré que la révocation de jetons, la rotation du jeton de rafraîchissement et la
déconnexion existaient dans le code sans produire aucun effet. Seule une vérification
empirique, requête par requête, a permis de les distinguer des mesures réellement
actives.

**Une piste bien argumentée peut être fausse ; seule la mesure tranche.** Le réseau de
neurones sur graphe était recommandé par trois arguments solides. Prototypé, il obtient
0,379 d'AUC-PR contre 0,801 pour XGBoost — parce que 94,8 % des comptes de PaySim
n'apparaissent qu'une fois et qu'il n'existe donc aucun voisinage à propager. Trente
secondes d'entraînement ont évité des semaines d'impasse (section 15.9).

**Certains défauts ne se révèlent que dans l'environnement réel.** Les tests en ligne de
commande validaient intégralement une chaîne d'authentification que le navigateur
refusait, pour deux raisons — politique `SameSite` et ordre des middlewares — qu'aucun
test hors navigateur ne pouvait exposer.

### Perspectives

- **Déploiement** : containerisation Docker, déploiement continu (l'intégration continue est en place, section 19.5), déploiement cloud (Azure/AWS)
- **Données temps réel** : intégration Kafka/Redis pour le streaming de transactions
- **Modèle GNN** : *écarté sur ces données* (section 15.9) ; pertinent en revanche sur des données bancaires réelles, où le graphe est dense et persistant
- **Monitoring** : Grafana + Prometheus pour le suivi des performances du modèle en production
- **Redis** : les sessions, verrouillages, révocations et le journal d'audit sont désormais persistés en SQLite (sections 14.6 et 14.9) ; Redis reste pertinent pour le partage entre plusieurs instances et l'expiration native

### Travaux prioritaires

Par ordre de criticité pour la suite du projet :

1. ~~**Renouvellement automatique du jeton côté React et côté dashboard**~~ — *traité, section 19.2*
2. **Limitation de débit par utilisateur plutôt que par IP** — derrière un proxy partagé, le plafond devient collectif ; le passage du dashboard par l'API a rendu ce point concret (section 14.12)
3. **Portage progressif des écrans restants en React**, en s'appuyant sur les composants déjà écrits (section 13.6)
4. **Terminaison TLS** devant l'API, aujourd'hui signalée au démarrage mais non assurée (section 14.9)
5. **Registre d'utilisateurs persisté** — `_USERS` reste en mémoire, et les mots de passe par défaut figurent en clair dans le code

Les travaux suivants, inscrits ici dans les versions précédentes, sont **achevés** :
reconstruction de l'échantillon autour de comptes actifs (12.7), persistance de l'état de
sécurité et journal d'audit (14.6 et 14.9), rapatriement de la suite de tests (16.1),
centralisation de l'autorisation (14.9), migration du dashboard vers l'API (14.12),
puis fermeture de la boucle de contestation client, contrôle de qualité de l'échantillon et
intégration continue (section 19).


---

## 19. Fermeture de la boucle de contestation et garde-fous

Cette section traite les quatre premiers points de `TODO.md`. En les traitant, un défaut plus grave que ceux qui étaient listés est apparu : il est décrit en premier, car il rendait le premier point impossible à atteindre.

### 19.1 Un défaut bloquant : aucune écriture du dashboard n'aboutissait

L'intergiciel CSRF de l'API (section 14.9) refuse toute requête `POST`, `PATCH` ou `DELETE` qui ne présente pas à la fois le cookie `fraudguard_csrf` et l'en-tête `X-CSRF-Token` correspondant. Depuis la migration du dashboard vers l'API (section 14.12), la fonction `update_alert` de `dashboard/utils/data_provider.py` envoyait son `PATCH` avec le seul jeton d'accès. L'API répondait donc systématiquement **403**.

Deux conséquences en découlaient :

- **ni la contestation d'un client, ni la décision d'un analyste n'étaient enregistrées** en base ;
- la page Alertes ne lisait pas la réponse de l'API : elle modifiait sa copie locale et affichait « Alerte mise à jour ». L'échec était donc invisible.

La correction comporte deux volets. Une fonction `_ecriture_csrf()` ouvre une session HTTP, obtient un jeton par `GET /api/csrf-token`, puis le place dans l'en-tête de toutes les écritures. La page Alertes n'affiche plus le succès que si l'API l'a confirmé ; dans le cas contraire, elle indique que rien n'a été enregistré.

Un second défaut, plus discret, masquait lui aussi les contestations. Les pages lisaient les alertes **une seule fois par session** dans `st.session_state`. Un analyste connecté avant qu'un client conteste ne voyait jamais cette contestation. Les pages `app.py`, `2_Alertes.py`, `4_Assistant.py` et la barre latérale relisent désormais les alertes à chaque affichage, à travers le cache de 60 secondes de `data_provider`.

### 19.2 Contestation client : de l'écriture à l'analyste

Le critère de reconnaissance d'une contestation est isolé dans un module unique, `dashboard/utils/contestation.py`, afin qu'il ne soit pas réécrit à chaque écran. Une alerte est contestée lorsque `client_response` vaut `contestee`, et reste à traiter tant que son statut est `EN_ATTENTE` ou `EN_COURS`.

| Point | Fichier | Comportement |
|---|---|---|
| 1.a | `dashboard/utils/workload.py` | La file prioritaire de l'analyste trie d'abord sur la contestation, puis sur le score et le montant : un dossier contesté passe en tête même avec un score faible. |
| 1.b | `dashboard/utils/style.py` | La pastille « Notifications » compte les contestations ouvertes lorsqu'il y en a, sinon les alertes en attente. Les contestations sont listées en tête, en rouge. Le profil client n'est pas concerné. |
| 1.c | `dashboard/pages/2_Alertes.py` | Une bascule « Contestées par le client » isole ces dossiers **quelle que soit l'assignation** ; les autres filtres sont neutralisés tant qu'elle est active. Une colonne « Client » et la réponse du client dans le détail complètent l'écran. |
| 1.d | `src/db/database.py`, `src/api/main.py` | Au démarrage de l'API, hors production, une alerte ouverte du compte client de démonstration est assignée à l'analyste de démonstration si aucune ne l'est déjà. |

Pour le point 1.d, les deux identifiants ne sont pas écrits en dur : ils sont lus dans le registre des utilisateurs (compte du profil `client`, nom du profil `analyst`). La méthode `assurer_dossier_demo` est idempotente. Elle choisit de préférence une alerte encore ouverte, au score le plus élevé ; elle ne rouvre une alerte close que s'il n'en existe aucune autre.

Le parcours complet est désormais démontrable : le client conteste depuis « Mes alertes », l'écriture aboutit (19.1), et l'analyste voit le dossier en tête de son plan de charge, dans sa pastille de notifications et sous la bascule de la page Alertes.

### 19.3 Renouvellement du jeton d'accès

Le jeton d'accès expire après 15 minutes. Passé ce délai, le dashboard tombait en erreur et le front React perdait sa session. Le jeton de rafraîchissement et sa rotation fonctionnaient déjà (section 14.3) ; il manquait l'interception du code 401.

**Dashboard.** La remise de session de React vers Streamlit (`/api/auth/handoff/consume`) ne transmettait que le jeton d'accès. Elle transmet désormais aussi un jeton de rafraîchissement. Toutes les lectures et écritures de `data_provider` passent par `_avec_renouvellement` : sur un 401, la fonction appelle `POST /api/auth/refresh`, enregistre les deux nouveaux jetons et rejoue la requête **une seule fois**. Si le renouvellement échoue, l'utilisateur est déconnecté avec un message explicite plutôt que de voir une trace d'erreur.

**Front React.** La fonction `request()` de `frontend/src/api/client.js` applique la même règle. Plusieurs requêtes qui reçoivent un 401 en même temps partagent un seul échange de renouvellement. Sans cette précaution, la rotation invaliderait le jeton de rafraîchissement dès le premier échange, et les suivants échoueraient. Ce comportement a été vérifié avec Node, en simulant les réponses de l'API.

Le contournement `ACCESS_TOKEN_EXPIRE=120` proposé dans `TODO.md` n'a plus lieu d'être.

### 19.4 Contrôle de qualité de l'échantillon

L'incident de la section 15.5 (un modèle réentraîné ne produisant plus que deux scores distincts, découvert plusieurs jours plus tard) n'avait déclenché aucune alerte. Le module `src/controle_qualite.py` arrête désormais `src/rebuild_dashboard_sample.py` **avant l'écriture** du fichier si l'échantillon :

- compte moins de 100 scores distincts (seuil réglable par `--min-scores`) ;
- ne contient pas les trois niveaux de risque ;
- n'a pas toutes les colonnes attendues par le dashboard.

Tous les défauts sont relevés en une seule fois. Sur le cas réel de la section 15.5, le message obtenu est le suivant :

```
Echantillon refuse, rien n'a ete ecrit :
  - 2 score(s) distinct(s) seulement (minimum 100) : 0.450, 0.550 ...
  - niveau(x) de risque absent(s) : ELEVE
```

### 19.5 Intégration continue

Le fichier `.github/workflows/tests.yml` lance `python3 -m pytest tests/` à chaque `push` et à chaque *pull request*, sous Python 3.12. Les tests d'API se mettent d'eux-mêmes en `skip` en l'absence de serveur : le workflow n'a besoin d'aucun service. Les trois nouveaux fichiers de tests ne dépendent ni du serveur ni des données. Ils s'exécutent donc réellement en intégration continue, contrairement à une partie de la suite existante.

La première exécution locale a révélé deux obstacles qui auraient rendu le workflow inutilisable :

- **cinq tests de `test_dashboard_rbac.py` échouaient sans API**, déjà sur `main` : ils affichent des écrans qui chargent des données, et l'erreur de connexion faisait échouer le test au lieu de l'ignorer. Un workflow toujours rouge n'aurait rien signalé. Une fixture `api_requise` (dans `tests/conftest.py`) les met désormais en `skip` lorsque l'API est absente. Les tests de refus d'accès, eux, n'ont pas besoin de l'API puisque le contrôle a lieu avant tout chargement : ils restent exécutés ;
- **`requirements.txt` contient un conflit de versions** : `node2vec` exige `numpy<2`, tandis que les versions récentes de `pyarrow`, indispensable à la lecture des fichiers parquet, exigent `numpy>=2`. Selon l'ordre de résolution, l'environnement obtenu ne lit pas le parquet. Ce point est tranché à la section 20.2.

### 19.6 Tests ajoutés

| Fichier | Portée | Tests |
|---|---|---|
| `tests/test_contestation.py` | Reconnaissance d'une contestation, ordre de la file prioritaire, dossier de démonstration (choix, idempotence, cas limites) | 9 |
| `tests/test_controle_qualite.py` | Échantillon sain accepté ; scores dégénérés, niveau absent et colonnes manquantes refusés | 5 |
| `tests/test_renouvellement_jeton.py` | Rejeu unique après un 401, déconnexion si le renouvellement échoue, absence de boucle, en-tête CSRF des écritures | 8 |
| `tests/test_api_rbac.py` | Remise de session renouvelable (et rotation effective), écriture du dashboard acceptée par l'intergiciel CSRF | +2 |

La suite passe ainsi de 86 à **110 tests**. Résultats :

| Environnement | Réussis | Ignorés | Échecs |
|---|---|---|---|
| Sans API (cas de l'intégration continue) | 70 | 40 | 0 |
| API démarrée sur des données factices | 107 | 0 | 3 |

Les trois échecs du second cas tiennent aux données factices et non au code : l'absence de modèle entraîné rend `/model/info` indisponible (503, deux tests), et la première alerte de l'échantillon factice appartient au client de démonstration, ce qu'exclut l'hypothèse du test `test_alerte_d_un_tiers_invisible_au_client`. Dans ce même environnement, le démarrage de l'API a bien rattaché à `A.Benali` l'alerte ouverte la plus risquée du compte `C803116137`.

Deux vérifications restent à mener à la main sur l'environnement complet : le parcours de contestation dans le navigateur, et une session prolongée au-delà de 20 minutes.

### 19.7 Deux défauts révélés par les captures d'écran du rapport

Les captures du rapport LaTeX ont été refaites avec le nouveau design, sur l'échantillon de démonstration de `dashboard/utils/mock_data.py` (425 transactions, cycles et comptes mules injectés). Leur réalisation, pilotée par un navigateur automatisé, a fait apparaître deux défauts de l'espace client.

**`/alerts` répondait 500 au client.** Depuis pandas 3, une valeur `NULL` lue en base devient `NaN` dans un `DataFrame`, le type chaîne étant désormais celui par défaut. Or les alertes d'un client passent par un `DataFrame` pour être filtrées sur son compte, et Pydantic refuse `NaN` pour le champ `analyst: Optional[str]`. Il suffisait donc qu'une seule alerte du client ne soit assignée à aucun analyste pour que toute la page « Mes alertes » tombe en erreur. Les tests ne l'avaient pas vu, car dans les données de test toutes les alertes du client étaient assignées. La fonction `enregistrements()` de `src/api/schemas.py` remplace désormais les valeurs manquantes par `None`, et un test de non-régression a été ajouté.

**Les compteurs de la barre latérale du client étaient incohérents avec sa page.** Le bloc « Aperçu » affichait sous « Signalées » la somme de la colonne `isFraud`, c'est-à-dire l'étiquette de vérité du jeu PaySim, qui n'est pas une information dont le client dispose ; et « Mes alertes ouvertes » ne comptait que les alertes `EN_ATTENTE`, alors que la page compte aussi les alertes `EN_COURS`. Sur l'échantillon, la barre affichait 6 signalées et 2 alertes ouvertes, contre 7 et 5 sur la page. Pour le client, la barre compte désormais ses alertes et celles encore ouvertes, selon la même règle que la page.

La suite compte désormais **111 tests** (71 réussis et 40 ignorés sans API).

---

## 20. Seconde liste de travaux

Cette section traite la liste de `TODO.md` établie après la section 19.

### 20.1 Vérification de bout en bout dans un navigateur

Le parcours a été rejoué dans Chrome, piloté par Playwright, sur une copie de l'application amorcée par les données de démonstration (section 20.4). Pour vérifier le renouvellement des jetons sans attendre quinze minutes, l'API a été démarrée avec `ACCESS_TOKEN_EXPIRE=1`.

| Étape | Résultat |
|---|---|
| Le client clique « Je ne reconnais pas cette opération » | Contestation écrite en base (4 → 5 contestations), message « Vous avez contesté » affiché |
| L'analyste ouvre la page Alertes | Bascule « Contestées par le client (5) » ; le dossier est listé sous la bascule bien qu'assigné à un autre analyste, et figure en tête des notifications |
| Session de l'analyste au-delà de l'expiration du jeton (80 s) | `/alerts` répond 401, `/api/auth/refresh` 200, la page Transactions s'affiche sans erreur |

Le premier passage de l'intégration continue n'a pas pu être vérifié d'ici : le dépôt étant privé, l'état des *workflows* n'est pas lisible sans authentification.

### 20.2 Conflit de dépendances numpy

`pyarrow` **ne déclare pas** sa dépendance à numpy dans ses métadonnées : pip installait donc sans erreur un pyarrow récent à côté du numpy 1.x imposé par `node2vec`, et la lecture du parquet échouait à l'exécution. `node2vec` n'est importé qu'à l'intérieur de `compute_node2vec_embeddings`, et l'entraînement saute l'étape correspondante en son absence ; l'API et le dashboard ne lisent que les plongements déjà calculés.

- `requirements.txt` impose `numpy>=2.0` et ne contient plus `node2vec` ;
- `requirements-graph.txt` regroupe `node2vec` et `numpy<2`, à installer dans un environnement dédié à l'entraînement.

`pip check` ne signale plus aucun conflit, et pyarrow se charge avec numpy 2.5.

### 20.3 Valeurs manquantes sous pandas 3

L'audit des conversions `DataFrame` → dictionnaire, prolongeant la section 19.7, a révélé deux autres occurrences du même défaut, côté dashboard :

- `2_Alertes.py` passait `row["analyst"] or ""` au formulaire : `NaN` étant « vrai », le champ recevait un nombre dès qu'une alerte n'était assignée à personne ;
- `client_space.py` appliquait la même construction à la réponse du client avant `.strip()`.

Une fonction `texte()` de `data_provider.py` rend une chaîne vide pour `None` comme pour `NaN`. Côté base, `_sanitize_value` enregistre désormais un `NaN` comme `NULL`. pandas n'est pas épinglé : les conversions concernées sont protégées et testées.

### 20.4 Données de démonstration reproductibles

`src/seed_demo.py` écrit l'échantillon et la base d'alertes à partir du générateur `dashboard/utils/mock_data.py`, dont les types d'opération suivent désormais PaySim (`CASH_OUT`, `CASH_IN`). Il rattache le compte du client de démonstration à un compte du jeu, assigne un de ses dossiers à l'analyste de démonstration et ajoute quelques réponses de clients ; les comptes sont lus dans `PROFILS_INITIAUX`. Le script **refuse d'écraser** des données existantes sans `--force`.

`scripts/captures_rapport.py` produit les captures d'écran du rapport LaTeX (Playwright, Chrome installé) ; il peut être relancé sur les données réelles.

### 20.5 Ce que voit le client

La page « Mes alertes » précise que le score du modèle n'est pas communiqué au client, mais le bloc « Notifications » de sa barre latérale affichait encore le niveau (`ELEVE`) et le score. Pour le client, il affiche désormais « En cours d'examen » et le montant, sur ses alertes encore ouvertes, les plus récentes d'abord.

### 20.6 Journal d'audit et tests d'audit

- **Purge périodique** : `purger_audit` n'était appelé par rien. L'API le lance au démarrage puis chaque jour, avec la rétention `AUDIT_RETENTION_JOURS` (90 jours par défaut, 0 pour désactiver). La purge consigne ce qu'elle retire et rescelle la chaîne (section 14.9).
- **Tests d'audit** : ils lisaient le fichier `data/security.db` du dossier local, et échouaient dès que l'API testée tournait ailleurs. Ils interrogent désormais `/api/admin/audit`, qui accepte un filtre `action`.
- **`/model/info`** : le test est ignoré lorsque `/health` indique qu'aucun modèle n'est chargé, au lieu d'échouer sur un 503 légitime.

### 20.7 Résultats

| Environnement | Réussis | Ignorés | Échecs |
|---|---|---|---|
| Sans API (intégration continue) | 77 | 40 | 0 |
| API démarrée sur les données de démonstration | 115 | 2 | 0 |

Les deux tests ignorés dans le second cas sont ceux de `/model/info`, faute de modèle entraîné dans la copie de démonstration.

Restent ouverts : l'authentification à deux facteurs, la limitation de débit par utilisateur, la terminaison TLS, le portage React des écrans et les horodatages (voir `TODO.md`).

---

## 21. Système de notifications : persistance et interface

Le système de notifications existait déjà (section 19.2, point 1.b) : une cloche en haut à droite, un compteur, une liste des contestations clients pour l'équipe interne et des alertes ouvertes pour le client. Son défaut n'était pas visible à l'usage immédiat, mais le rendait inutilisable sur la durée d'une vraie session de travail.

### 21.1 Le défaut principal : l'état « lu » ne survivait à rien

L'ensemble des accusés de lecture était conservé dans `st.session_state`, sous la clé `notif_read_<utilisateur>` :

```python
read_state_key = f"notif_read_{user['username']}"
read_set: set[str] = st.session_state.setdefault(read_state_key, set())
```

Streamlit remet cet état à zéro au moindre rechargement de page, à la reconnexion et au redémarrage du service. Un analyste qui traitait ses contestations puis actualisait son navigateur retrouvait **toutes ses notifications en non lu**. Le bouton « Tout marquer comme lu » n'avait donc aucun effet durable, et le compteur ne mesurait rien.

La correction persiste l'état en base, par compte. Une table dédiée est ajoutée dans `data/alerts.db` :

```sql
CREATE TABLE IF NOT EXISTS notification_reads (
    username   TEXT NOT NULL,
    notif_key  TEXT NOT NULL,
    alert_id   TEXT NOT NULL,
    read_at    TEXT NOT NULL,
    PRIMARY KEY (username, notif_key)
);
```

Conformément au principe retenu depuis la section 14.12, le dashboard n'écrit pas directement en base : deux endpoints exposent cet état, et c'est l'API qui en décide le périmètre.

| Endpoint | Rôle |
|---|---|
| `GET /api/notifications/reads` | Accusés du compte appelant |
| `POST /api/notifications/reads` | Marque des notifications lues (`lues`) ou non lues (`non_lues`) |

Le compte propriétaire **ne figure pas dans le corps de la requête** : il est déduit du jeton. Sans cette précaution, un appelant authentifié pourrait marquer lues les notifications d'un autre compte, exactement le type de faille corrigé en section 14.5. Un appel est borné à 500 accusés (`_NOTIF_MAX_PAR_APPEL`), ce qui limite le coût d'un « tout marquer comme lu » sur un grand périmètre.

### 21.2 Identité d'une notification, et l'auteur de sa propre modification

Une notification est identifiée par l'alerte **et** son horodatage de dernière modification, et non par le seul `alert_id` : une alerte modifiée après avoir été lue est un fait nouveau, qui doit re-solliciter l'analyste. Ce format vit dans un module partagé, `src/notifications.py`, appelé par l'API comme par le dashboard — s'il était composé des deux côtés, la moindre divergence rendrait tout non lu en permanence, sans erreur visible.

Ce choix produisait toutefois un effet indésirable : en enregistrant un commentaire, l'analyste modifiait `updated_at`, et l'alerte lui réapparaissait aussitôt comme non lue — à lui-même, qui venait de la traiter. `PATCH /alerts/{id}` pose donc d'office l'accusé de l'auteur sur la version qu'il vient d'écrire. Les autres analystes, eux, y restent sollicités.

### 21.3 Croissance de la table et purge

Chaque modification d'une alerte crée une clé ; les versions précédentes ne seront plus jamais consultées, et une alerte supprimée laisse les siennes derrière elle. Sans purge, la table croît indéfiniment. `purger_accuses_orphelins` retire les deux cas — alerte disparue, version périmée — et s'exécute au démarrage puis chaque jour, greffée sur la tâche qui purge déjà le journal d'audit (section 20.6).

### 21.4 Séparation du modèle et du rendu

La règle métier — qui voit quoi, dans quel ordre, avec quel libellé — était écrite au milieu de `dashboard/utils/style.py`, entremêlée avec le rendu, sur environ 120 lignes. Un correctif sur le comptage n'avait aucune chance d'être reporté sur le libellé ou sur le filtre de la page Alertes.

Un module `dashboard/utils/notifications.py` porte désormais ce modèle, sur le modèle de `contestation.py` : `selectionner` dit ce qui est notifiable pour un rôle, `flux` y ajoute l'état de lecture, `grouper` range par ancienneté, `nouvelles_depuis` repère les arrivées. Il ne connaît pas Streamlit au-delà du dictionnaire de session, et se teste donc sans lancer le dashboard. `style.py` ne fait plus que l'afficher.

### 21.5 Un défaut d'interface préexistant : un sélecteur CSS mort

Tout le style de la cloche — pilule blanche, bordure, ombre, couleur de l'icône — était écrit sous ce sélecteur :

```css
.st-key-top-notif-bar [data-testid="stPopover"] > button
```

Or le bouton porte `data-testid="stPopoverButton"`, et l'attribut `help=` interpose trois conteneurs d'infobulle entre lui et `stPopover`. L'enfant direct n'existait donc pas : **aucune de ces six règles ne s'appliquait**, et la cloche affichait le bouton par défaut de Streamlit. Le sélecteur a été corrigé en `[data-testid="stPopoverButton"]`, qui ne dépend pas de la présence de l'infobulle. Un fragment de déclarations orphelines (sans sélecteur) suivi de quinze lignes dupliquées a également été retiré de la feuille.

### 21.6 Améliorations d'interface

- **La cloche signale son état.** Portant du non lu, elle passe en ambre ; à zéro, elle reste neutre. Rien ne distinguait auparavant 0 de 12 avant d'ouvrir le menu.
- **Groupement par ancienneté.** Les entrées sont rangées sous « Aujourd'hui », « Cette semaine », « Plus ancien », tranches vides omises. Une date incomprise est rangée avec les plus anciennes plutôt que masquée : sinon le compteur mentirait.
- **La gravité se lit sur la carte.** Le bord gauche prend la couleur du risque (`RISK_COLOR`, partagée avec le reste du dashboard) et s'efface en gris une fois l'entrée lue. Une pastille en position absolue avait été essayée d'abord : elle se décalait dès que la carte changeait de hauteur.
- **Annonce des arrivées.** Une contestation reçue pendant que l'analyste travaille sur un autre écran déclenche un `st.toast`. Le premier affichage d'une session n'annonce rien, faute de quoi toute connexion produirait une annonce inutile.
- **Au-delà de cinq entrées.** Un bouton « Voir N de plus » étend la liste sans quitter la page ; la cloche en montrait cinq, sans indiquer qu'il en existait d'autres.
- **Repli silencieux.** Si l'API est injoignable, les accusés sont considérés absents plutôt que de faire tomber la page.

### 21.7 Tests

`tests/test_notifications.py` ajoute 25 tests, en deux volets comme ailleurs dans ce projet : les règles elles-mêmes, sans serveur, exécutables en intégration continue ; les accusés servis par l'API, qui exigent qu'elle tourne.

| Propriété vérifiée | Défaut qu'elle garde |
|---|---|
| `test_api_accuse_survit_a_une_nouvelle_session` | Le défaut de la section 21.1 |
| `test_api_accuses_cloisonnes_par_compte` | Un compte lisant l'état d'un autre |
| `test_api_auteur_d_une_modification_n_est_pas_renotifie` | L'effet décrit en 21.2 |
| `test_purge_ne_garde_que_la_version_courante` | La croissance décrite en 21.3 |
| `test_aucune_notification_perdue_si_la_date_est_illisible` | Un compteur qui ne correspond plus à la liste |
| `test_premier_affichage_n_annonce_rien` | Une annonce à chaque connexion |

Le parcours a par ailleurs été rejoué dans un navigateur, pour les deux rôles : la cloche de l'analyste n'affiche que les contestations ouvertes, celle du client ses propres dossiers sans score ni niveau de risque (section 20.5) ; une notification marquée lue le reste **après reconnexion dans un contexte de navigation neuf**, ce qui est précisément ce que l'ancienne version ne faisait pas.

| Environnement | Réussis | Échecs |
|---|---|---|
| API démarrée sur les données de démonstration | 142 | 0 |

Les 117 tests antérieurs passent sans modification.

---

## 22. Écran « IA Metrics » : registre et comparaison des entraînements

### 22.1 Intention et choix technique

Les résultats d'entraînement du projet existaient, mais dispersés dans quatre fichiers de `models/` qu'il fallait ouvrir à la main, et partiellement repris dans deux onglets de la page Explicabilité. Aucun écran ne permettait de **comparer des entraînements entre eux**.

La demande portait sur un suivi d'expériences à la manière de **MLflow**. MLflow n'a pas été ajouté aux dépendances : son apport — un serveur de suivi, un dépôt `mlruns/`, l'instrumentation du pipeline — supposerait de relancer un entraînement complet pour disposer de la moindre donnée, alors que les artefacts existants suffisent à la comparaison recherchée. L'écran en reprend donc la **forme** (liste d'exécutions sélectionnables, comparaison métrique par métrique, coordonnées parallèles) en lisant les fichiers déjà produits. Le passage à un véritable MLflow reste ouvert : il suffirait de substituer la source dans `dashboard/utils/ml_metrics.py`, le reste de l'écran n'en dépendant pas.

### 22.2 Un écueil : trois sources sur quatre sont antérieures à la correction de la fuite

C'est le point qui a déterminé la conception de l'écran. Les artefacts de `models/` n'ont pas tous le même statut :

| Source | Date | AUC-PR | Statut |
|---|---|---|---|
| `models/best_model.json` | 13 déc. | 0,8010 | Modèle servi par l'API |
| `models/_avant_correction_fuite/best_model.json` | 13 déc. | 1,0000 | Sauvegarde d'avant correction |
| `models/model_comparison.csv` | 10 déc. | 1,0000 | Banc d'essai, antérieur |
| `models/cv_results.json` | 10 déc. | 0,9801 | Validation croisée, antérieure |

Les trois dernières datent d'avant la correction de la fuite décrite en section 15 : le générateur PaySim vide intégralement le compte émetteur lors d'une fraude, si bien que toute variable croisant `amount` et `oldbalanceOrg` révélait la fraude par construction.

Leur provenance n'est pas supposée. Le seuil de décision de la sauvegarde d'avant correction — `0,5496426820755005` — est **exactement** celui de la ligne `xgboost / test` du banc d'essai : les deux viennent du même entraînement. Les dates de fichiers le confirment.

Afficher ces chiffres à côté de ceux du modèle de production, sans rien dire, aurait produit un écran où neuf exécutions sur dix affichent des métriques parfaites — c'est-à-dire exactement l'erreur de lecture que la section 15 s'emploie à corriger. Chaque exécution porte donc un indicateur `fuite`, un bandeau ouvre l'écran, les barres des exécutions concernées sont hachurées, et la colonne « Statut » distingue *Production*, *Fuite* et *Archive*.

### 22.3 Organisation de l'écran

Le modèle de données est isolé dans `dashboard/utils/ml_metrics.py`, qui ne connaît pas Streamlit et se teste donc sans lancer le dashboard — même principe que `contestation.py` et `notifications.py`. Une exécution y est un enregistrement figé : identifiant, modèle, jeu d'évaluation, métriques, matrice de confusion, paramètres, et les deux drapeaux `production` et `fuite`.

La page `dashboard/pages/9_IA_Metrics.py` se limite à l'affichage, en quatre onglets :

| Onglet | Contenu |
|---|---|
| **Exécutions** | Les dix exécutions en tableau sélectionnable, avec leurs cinq métriques et leur fichier d'origine |
| **Comparaison** | Barres groupées des exécutions choisies, coordonnées parallèles au-delà de deux, matrices de confusion |
| **Avant / après correction** | L'écart métrique par métrique entre le modèle servi et sa version d'avant correction |
| **Validation croisée** | Les cinq replis temporels, moyennes et écarts-types |

En haut de l'écran, cinq cartes donnent les métriques du modèle réellement servi par l'API. Elles sont toutes de la même teinte : ailleurs dans le dashboard la couleur porte un sens (rouge pour un risque élevé, vert pour un faux positif), et une précision de 0,949 affichée en rouge se serait lue comme un défaut.

### 22.4 Ce que montre l'onglet « Avant / après »

| Métrique | Avant correction | Après correction | Écart |
|---|---|---|---|
| AUC-PR | 1,0000 | 0,8010 | −0,1990 |
| AUC-ROC | 1,0000 | 0,9736 | −0,0264 |
| F1-Score | 1,0000 | 0,8009 | −0,1991 |
| Précision | 1,0000 | 0,9490 | −0,0510 |
| Rappel | 1,0000 | 0,6927 | −0,3073 |

La lecture naïve serait celle d'une dégradation. C'est l'inverse : le modèle d'avant correction ne produisait que deux probabilités (0,450 et 0,550) et ne hiérarchisait donc aucun dossier, ce qui rendait la file prioritaire de l'analyste sans objet. Le modèle actuel écarte 94,9 % de faux positifs sur les dossiers qu'il signale, au prix d'un rappel de 0,693. L'onglet porte cette explication, de façon qu'un écart négatif ne soit pas pris pour une régression.

### 22.5 Accès et navigation

La page est ouverte aux rôles d'analyse (`admin`, `analyst`, et depuis la section 23 `responsable`) et fermée au client, par une entrée dans `ACCES_PAGES` de `src/api/authz.py` — la source unique des règles d'accès (section 14.5). Le lien figure dans la section *Investigation* de la barre latérale, après Explicabilité. Le contrôle a lieu avant tout rendu : masquer le lien ne protégerait rien, l'URL restant atteignable.

### 22.6 Tests

`tests/test_ml_metrics.py` ajoute 11 tests, et la page est versée aux tests de cloisonnement existants, qui vérifient qu'un client y est refusé.

| Propriété vérifiée | Ce qu'elle garde |
|---|---|
| `test_execution_de_production_est_unique_et_non_fuitee` | Une seule exécution marquée production, et non faussée |
| `test_les_executions_du_benchmark_sont_marquees_fuitees` | Un banc d'essai présenté comme un résultat courant |
| `test_la_production_n_atteint_pas_des_metriques_parfaites` | Garde-fou : une métrique à 1,000 en production signalerait une nouvelle fuite |
| `test_provenance_du_benchmark_etablie_par_le_seuil` | La correspondance de seuil qui établit la provenance (22.2) |
| `test_artefact_tronque_est_ignore` | Un JSON incomplet faisant tomber l'écran entier |
| `test_client_refuse_sur_les_pages_analyse[9_IA_Metrics]` | L'accès de la page par un client |

| Environnement | Réussis | Échecs |
|---|---|---|
| API démarrée sur les données de démonstration | 154 | 0 |

### 22.7 Limites

- Les exécutions sont **reconstituées** à partir d'artefacts, non journalisées au moment de l'entraînement : ni durée, ni horodatage précis, ni hyperparamètres complets. Un véritable MLflow les apporterait.
- Le banc d'essai et la validation croisée n'ont pas été rejoués depuis la correction de la fuite ; les relancer donnerait une comparaison entre algorithmes enfin exploitable, et vaudrait mieux que les exécutions marquées *Fuite*.
- Les matrices de confusion comparées portent sur des volumes très différents (194 373 transactions pour le modèle de production, 3 097 pour la sauvegarde d'avant correction) : leurs effectifs bruts ne sont pas directement comparables, seules leurs proportions le sont.

### 22.8 Correctif : le bouton Retour du navigateur restait sans effet

Signalé après coup, ce défaut touchait tout le dashboard, pas seulement le nouvel écran.

Le front React redirige vers Streamlit par `window.location.replace` (`frontend/src/App.jsx`), ce qui retire la page de connexion de l'historique — c'est le comportement voulu. Le dashboard retirait ensuite le jeton de l'URL par `st.query_params.clear()`, dans `_consume_handoff` de `dashboard/utils/auth.py`. Or cette méthode **empile** une entrée d'historique au lieu de remplacer la courante. L'historique contenait donc deux entrées pointant sur le même écran :

```
[ /?t=<jeton> ]  →  [ / ]
```

Le premier appui sur Retour revenait sur `/?t=<jeton>`, qui affiche exactement la même page. L'utilisateur voyait l'URL changer et le contenu rester identique : le bouton paraissait cassé. Mesure avant correctif : `history.length = 3` dès l'arrivée, pour une seule page réellement visitée.

La correction remplace l'appel par `_nettoyer_url_jeton()`, qui exécute `history.replaceState` et réécrit l'entrée courante sans en créer :

```javascript
const u = new URL(window.parent.location.href);
if (u.searchParams.has('t')) {
    u.searchParams.delete('t');
    window.parent.history.replaceState(null, '', u.toString());
}
```

Le script passe par `components.html`, seul moyen d'exécuter du JavaScript depuis Streamlit — `st.markdown` neutralise les balises `<script>`. Il s'exécute dans une iframe, d'où `window.parent`.

Un effet de bord a dû être traité. Même à hauteur nulle, le conteneur du composant compte pour un enfant du bloc vertical et en prend l'interligne : le titre de la page descendait de 16 px au premier chargement. Le sortir du flux ne suffisait pas, Streamlit l'enveloppant dans deux blocs eux-mêmes en flux ; la règle de `GLOBAL_CSS` vise donc le conteneur **et** ses enveloppes. Elle vit dans la feuille globale et non dans `auth.py`, car un `st.markdown` y ajouterait à son tour un enfant au flux — première tentative qui portait le décalage à 32 px.

| Mesure | Avant | Après |
|---|---|---|
| `history.length` à l'arrivée | 3 | 2 |
| Effet du premier Retour | aucun (même écran) | sortie du dashboard |
| Décalage du titre au premier chargement | 0 px (défaut absent) | 0 px |

La navigation entre écrans était, elle, déjà correcte : les liens de la barre latérale et `st.switch_page` empilent une entrée chacun, et le retour parcourt bien `Alertes → Transactions → accueil`. Le jeton de remise ne figure plus dans l'historique du navigateur, ce que le commentaire du code affirmait déjà sans que ce fût le cas.

### 22.9 Reconnexion : revenir à la page quittée

Recharger une page du dashboard ferme la session Streamlit, dont l'état vit dans la connexion WebSocket. L'écran de reconnexion s'affiche alors — comportement attendu. Mais son bouton renvoyait vers `REACT_URL` sans rien d'autre, et React redirigeait systématiquement vers la racine :

```javascript
window.location.replace(`${STREAMLIT_URL}/?t=${handoff_token}`);
```

Recharger `/IA_Metrics` ramenait donc sur le tableau de bord, à charge pour l'utilisateur de renaviguer. Sur une session de travail, le réflexe de recharger une page coûtait deux clics à chaque fois.

**Transmission de la page.** `require_auth(page=...)` connaît déjà le nom de la page appelante ; `chemin_page()` en déduit son chemin URL en retirant le préfixe numérique, Streamlit servant `9_IA_Metrics.py` sur `/IA_Metrics`. Ce chemin part vers React en paramètre `retour`, et le bouton annonce la destination : *« Vous serez ramené à IA Metrics »*. L'URL est reconstruite côté serveur plutôt que lue dans le navigateur, qui n'est pas accessible de façon stable depuis Streamlit.

**Filtrage, côté React.** Le paramètre vient de l'URL, donc de l'extérieur. Le recopier tel quel ferait une **redirection ouverte** : une valeur comme `//evil.com` ou `https://evil.com` emmènerait l'utilisateur sur un site tiers **avec son jeton de remise de session dans l'URL**. Seule la forme d'un nom de page Streamlit est acceptée, toute autre valeur retombant sur la racine :

```javascript
const PAGE_VALIDE = /^\/[A-Za-z0-9_]*$/;
```

**Vérification.** `tests/test_retour_connexion.py` ajoute 29 tests. Le motif n'y est pas recopié mais **relu depuis `App.jsx`** : une divergence entre la règle testée et la règle appliquée serait invisible, et il s'agit d'une règle de sécurité. Onze valeurs hostiles sont vérifiées (`//evil.com`, `https://evil.com`, `javascript:`, `/../../etc/passwd`, chemin à plusieurs segments, paramètre ou ancre ajoutés), et un test confirme que tous les chemins réellement produits par `ACCES_PAGES` passent le filtre — sans quoi le retour serait silencieusement perdu.

**Texte du bouton.** « Aller a la page de connexion » devient « Se connecter », la ligne « Authentification sur l'ecran de connexion FraudScore » — redondante avec le bouton — étant remplacée par « Reconnectez-vous pour reprendre votre travail ».

Le parcours a été rejoué dans un navigateur : rechargement de `/IA_Metrics`, clic sur le bouton, saisie des identifiants, retour sur `/IA_Metrics`.

| Environnement | Réussis | Échecs |
|---|---|---|
| API démarrée sur les données de démonstration | 183 | 0 |

Reste ouvert : la session elle-même ne survit pas à un rechargement, l'état de Streamlit vivant dans la connexion WebSocket. La porter dans un cookie signé l'y ferait survivre et supprimerait l'écran de reconnexion dans ce cas ; c'est un chantier distinct, noté dans `TODO.md`.

### 22.10 Audit du système de liens

Le paramètre `retour` introduit en 22.9 touchant à la navigation, l'ensemble des liens de l'application a été relu : les sept liens de la barre latérale pour les rôles d'analyse, les trois de l'espace client, ceux de la cloche de notifications, de la file prioritaire et de l'écran de reconnexion. Chacun a été relevé dans le DOM rendu, pour les deux rôles, et sa cible vérifiée.

Les cibles étaient toutes correctes. Deux défauts de **comportement** ont été corrigés.

**Une déconnexion volontaire ramenait à la page quittée.** `logout()` vide la session puis relance la page ; `require_auth` n'y trouve plus de session et affiche l'écran de reconnexion — en reportant la page d'origine, comme pour une session perdue. Se déconnecter depuis *IA Metrics* promettait donc *« Vous serez ramené à IA Metrics »*, et le lien portait `?retour=/IA_Metrics`.

C'est confondre deux situations opposées : une session perdue est subie, et revenir à sa place rend service ; une déconnexion est un départ voulu. Sur un poste partagé, le collègue qui se connecte ensuite atterrissait sur l'écran du précédent. `logout()` pose désormais une marque, hors des clés d'authentification pour survivre au nettoyage de l'état, et la reconnexion repart de l'accueil.

| Situation | Lien proposé | Retour annoncé |
|---|---|---|
| Rechargement, session perdue | `…:5173/?retour=/IA_Metrics` | « Vous serez ramené à IA Metrics » |
| Déconnexion volontaire | `…:5173` | aucun |

**Le lien de la cloche annonçait au client les alertes des autres.** Il affichait « Voir toutes les alertes » pour les deux rôles, alors qu'il mène à *Mes alertes* pour un client — restreint à son seul compte. Le libellé suit maintenant la cible : « Voir toutes **mes** alertes ». La formulation précédente laissait entendre un périmètre que le cloisonnement interdit (section 12), sur l'écran même où la section 20.5 avait déjà corrigé le vocabulaire destiné au client.

La construction de l'URL de connexion a été extraite dans `url_connexion_react()`, fonction sans effet de bord, pour être vérifiable sans lancer le dashboard. `tests/test_retour_connexion.py` compte 34 tests.

| Environnement | Réussis | Échecs |
|---|---|---|
| API démarrée sur les données de démonstration | 188 | 0 |

---

## 23. Quatrième rôle : le responsable de cellule et l'écran de pilotage

### 23.1 Le besoin et ce qui existait déjà

L'énoncé attend quatre interfaces distinctes : administrateur, analyste, client externe et
**responsable**. Les trois premières existaient (section 12). La quatrième, en revanche,
n'était pas absente : elle était *dissimulée dans l'administrateur*.

L'écran Supervision comptait six onglets qui mélangeaient deux métiers sans rapport :

| Onglet | Question à laquelle il répondait | Métier |
|---|---|---|
| Sécurité | Qui est connecté, qu'est-ce qui est verrouillé ? | Administrateur |
| Comptes | Qui a un accès, avec quel rôle ? | Administrateur |
| Audit | Le journal est-il intègre ? | Administrateur |
| Système | Les artefacts sont-ils en place ? | Administrateur |
| **Équipe** | **La charge est-elle bien répartie ?** | **Responsable** |
| **Modèle** | **Le modèle en production tient-il ?** | Analyste / Data |

Un administrateur système n'a aucune raison d'arbitrer la charge des analystes, et un
responsable de cellule n'a aucune raison de lire le journal d'audit ou de révoquer des
jetons. Les deux derniers onglets n'étaient là que parce qu'il n'existait aucun écran où
les mettre. Le rôle était donc déjà présent dans le produit, sous la forme d'une
fonctionnalité logée au mauvais endroit — l'ajouter relevait moins d'un ajout que d'une
remise en ordre.

### 23.2 Périmètre de données retenu

Deux lectures du rôle étaient défendables :

1. **Agrégats seulement** — le responsable voit des volumes et des délais, jamais une
   transaction nominative. Cloisonnement maximal, mais il ne peut alors pas instruire un
   dossier escaladé par un analyste.
2. **Même périmètre qu'un analyste, plus le pilotage** — il porte la responsabilité des
   décisions de la cellule, il doit donc pouvoir ouvrir le dossier contesté dont son
   analyste lui parle.

La seconde a été retenue : un responsable qui ne peut pas rouvrir un dossier litigieux ne
peut pas assumer la décision. Concrètement, `ROLES_ANALYSE` dans `src/api/authz.py` passe
de `("admin", "analyst")` à `("admin", "analyst", "responsable")`, ce qui ouvre d'un coup
les six écrans d'analyse sans toucher aux dix-sept règles qui en dépendent — bénéfice
direct de la source unique d'autorisation (section 14.9).

La réciproque n'est pas vraie : l'écran de pilotage est fermé à l'analyste.

```python
ROLES_PILOTAGE = ("admin", "responsable")
```

Le pilotage affiche le rendement nominatif de chaque analyste — nombre de dossiers,
délai, taux de faux positifs. Ouvrir cela à l'analyste reviendrait à publier dans
l'équipe un classement individuel, ce qui modifierait les pratiques d'instruction avant
de modifier quoi que ce soit d'autre. C'est un choix de produit, pas une contrainte
technique.

| Rôle | Écrans | Périmètre de données | Pilotage | Supervision |
|---|---|---|---|---|
| `admin` | 9 | Tout | oui | oui |
| `responsable` | 8 | Tout, comme l'analyste | oui | non |
| `analyst` | 7 | Toutes les données de fraude | non | non |
| `client` | 3 | Son seul compte | non | non |

> Cette matrice a été resserrée depuis : l'administrateur a perdu les écrans d'analyse et
> les données nominatives, et le pilotage est revenu au seul responsable (section 25).

### 23.3 L'écran Pilotage

`dashboard/pages/10_Pilotage.py` répond à trois questions, et à elles seules : la charge
est-elle tenable, est-elle bien répartie, les dossiers sortent-ils assez vite ?

**Chiffres de tête** — dossiers à traiter, dossiers non assignés, contestations ouvertes,
délai médian, taux de traitement. Lorsque des dossiers ouverts n'ont pas d'analyste, un
bandeau rouge les signale : c'est le seul indicateur sur lequel le responsable peut agir
immédiatement, sans instruire aucun dossier.

**Onglet « Répartition de la charge »** — histogramme empilé par analyste et par statut,
puis le tableau chiffré. Les quatre statuts sont toujours présents dans le tableau, même
à zéro : une colonne absente ferait disparaître une série du graphe selon le jeu de
données du jour, et un lecteur ne verrait pas la différence entre « aucun faux positif »
et « colonne manquante ».

**Onglet « Délais de traitement »** — médiane, moyenne et neuvième décile, puis la
distribution. La médiane est affichée en premier : quelques dossiers très anciens
suffisent à tirer la moyenne et à donner une image fausse du quotidien. L'écart entre les
deux est en soi une information, d'où leur présence côte à côte.

**Onglet « Dossiers en souffrance »** — les dix dossiers ouverts depuis le plus
longtemps, les plus anciens d'abord, avec l'indication de ceux qui sont contestés. Un
dossier contesté *et* toujours ouvert est le cas le plus coûteux : le client attend une
réponse qu'aucun compteur de l'écran Alertes ne met en évidence.

### 23.4 Trois définitions qui méritaient d'être écrites

Les calculs vivent dans `dashboard/utils/pilotage.py`, hors de Streamlit, pour être
vérifiables sans lancer le dashboard — même principe que `contestation.py` et
`notifications.py`. Trois décisions y sont explicites.

**Un dossier sans analyste est une ligne du tableau, pas une valeur manquante.** Un
`groupby` ordinaire sur `analyst` écarte silencieusement les valeurs nulles. Le dossier
que personne n'a pris disparaîtrait donc exactement de l'écran destiné à le faire
remonter. La fonction `_analyste()` les regroupe sous le libellé `(non assigné)`.

**Les dossiers ouverts sont exclus du délai de traitement.** Les compter avec la date du
jour ferait varier la médiane à chaque consultation de la page, sans qu'aucun dossier
n'ait bougé. Les clôtures antérieures à l'ouverture et les horodatages illisibles sont
écartés de la même façon, plutôt que de polluer la distribution.

**Un dénominateur nul vaut 0 %, pas `NaN`.** Un analyste sans dossier clos n'a pas de
taux de faux positifs. Une division directe afficherait `NaN` dans le tableau. Le calcul
passe par un unique helper `_taux()` qui s'appuie sur `.where()` — et non sur `.fillna()`,
déprécié en pandas 3 ; un test vérifie qu'aucun `FutureWarning` n'est émis, pour que la
régression soit détectée avant la mise à jour de la bibliothèque.

### 23.5 Supervision recentrée sur la sécurité

L'onglet **Équipe** est devenu l'onglet « Répartition de la charge » du pilotage.
L'onglet **Modèle** a été purement supprimé : il faisait désormais double emploi avec
l'écran IA Metrics (section 22), qui présente les mêmes métriques en plus détaillé et
comparées entre entraînements. Le déplacer aurait dupliqué une source de vérité ; un
renvoi vers les deux écrans a été mis à sa place.

Supervision passe de six onglets à quatre — Sécurité, Comptes, Audit, Système — et son
sous-titre devient « Sessions, comptes, journal d'audit et santé technique ». L'écran dit
maintenant une chose et une seule. Les imports devenus inutiles (`plotly`, `CHART_LAYOUT`)
ont été retirés, ainsi que le chargement de `best_model.json` qui ne servait plus.

### 23.6 Création du compte sur une base déjà en service

`PROFILS_INITIAUX` reçoit le profil `responsable`, mais l'amorçage du registre ne se
déclenchait que si la table `users` était **vide** : sur l'installation existante, le
nouveau profil n'aurait jamais été créé, et le compte n'aurait existé que sur une base
neuve. La condition est devenue « amorcer dès qu'un profil initial manque », l'insertion
étant déjà idempotente (`INSERT OR IGNORE`) :

```python
manquants = [p for p in PROFILS_INITIAUX if p["username"] not in presents]
if manquants and hacher:
    self._amorcer(hacher, manquants)
```

Le mot de passe suit le mécanisme existant : lu dans `FRAUDSCORE_PWD_RESPONSABLE`, et
généré puis écrit dans `.env` à défaut — aucun secret n'entre dans le dépôt.

### 23.7 Vérification

Connexion réelle des trois rôles non-administrateurs contre l'API, périmètre comparé :

| Compte | Alertes visibles | Transactions | `/api/admin/sessions` |
|---|---|---|---|
| `responsable` | 296 | 500 | 403 |
| `analyst` | 296 | 500 | 403 |
| `client` | 3 | 77 | 403 |

Le responsable obtient bien le périmètre de l'analyste, le client reste cloisonné sur son
compte, et aucun des deux n'atteint les points d'administration.

Côté dashboard, les tests `AppTest` vérifient que `/Pilotage` s'affiche pour `admin` et
`responsable`, est refusé à `analyst` et à `client`, et que `responsable` accède à l'écran
Alertes. `tests/test_pilotage.py` ajoute 27 tests sur les définitions elles-mêmes :
regroupement, tri, statuts toujours présents, dénominateur nul, exclusion des dossiers
ouverts, clôture antérieure à l'ouverture, horodatage illisible, plafonnement, tableau
vide.

| Environnement | Réussis | Échecs |
|---|---|---|
| Trois services démarrés sur les données de démonstration | 221 | 0 |

### 23.8 Ce que l'ajout n'a pas résolu

Le responsable **consulte** mais n'**agit** pas : il voit les dossiers non assignés sans
pouvoir les attribuer depuis l'écran. L'affectation reste manuelle sur l'écran Alertes.
Une action « assigner » depuis le pilotage serait la suite logique, mais elle suppose un
point d'API d'affectation en masse qui n'existe pas.

---

## 24. Scission des écrans : un écran, un métier

### 24.1 Le doublon resté en place

La section 23 a retiré de Supervision l'onglet *Modèle*, devenu redondant avec l'écran IA
Metrics. Le même raisonnement n'avait pas été appliqué à l'écran Explicabilité, qui
comptait quatre onglets :

| Onglet | Portée | Doublon avec IA Metrics |
|---|---|---|
| Importance des variables | le modèle, vu par variable | non |
| Analyse par transaction | **un dossier** | non |
| Validation croisée | le modèle | onglet *Validation croisée* |
| Benchmark des modèles | les algorithmes | onglet *Comparaison* |

Deux fichiers étaient donc lus par deux pages à la fois : `cv_results.json` et
`model_comparison.csv`. Le problème n'est pas seulement la duplication de code. Les deux
artefacts datent du 10 décembre, c'est-à-dire **d'avant la correction de la fuite de
données** (section 15) : toutes leurs métriques valent 1,000. L'écran IA Metrics les
marque comme tels, avec un drapeau `fuite` et un onglet « Avant / après correction » qui
explique l'écart. L'écran Explicabilité, lui, affichait les mêmes chiffres **sans cet
avertissement** — un benchmark où quatre algorithmes obtiennent un F1 de 1,000, présenté
comme un résultat.

Supprimer ces deux onglets ne déplace donc pas une fonctionnalité : cela retire une
présentation trompeuse et conserve la seule qui soit annotée.

### 24.2 Le critère de découpage

Un écran répond à une question, pour un rôle. Appliqué aux deux écrans concernés :

- **Explicabilité → « Pourquoi *cette transaction* a-t-elle été signalée ? »** C'est
  l'outil de l'analyste devant un dossier. Deux onglets : l'importance globale des
  variables, qui donne la grille de lecture, et l'analyse d'une transaction, qui
  l'applique.
- **IA Metrics → « Le *modèle* tient-il ? »** Niveau modèle, comparaison entre
  entraînements, distinction avant/après fuite.

L'écran passe de 319 à 165 lignes. Les constantes devenues inutiles
(`METRIC_LABELS`, `MODEL_COLORS`, `MODEL_LABELS`, et les deux chemins d'artefacts) ont
été retirées, ainsi que le sous-titre qui annonçait encore « validation croisée
temporelle et benchmark comparatif ».

### 24.3 Un artefact, un seul lecteur

Le découpage ne tient que s'il ne se défait pas. L'onglet *Système* de Supervision
citait `model_comparison.csv` en clair pour en constater la présence ; ce chemin vient
désormais de `ml_metrics.FICHIER_BENCHMARK`, seul module à connaître les artefacts de banc
d'essai. Un test verrouille l'invariant :

```python
@pytest.mark.parametrize("artefact", ["cv_results.json", "model_comparison.csv"])
def test_un_artefact_de_modele_n_est_lu_que_par_un_module(artefact):
    attendu = ["dashboard/utils/ml_metrics.py", "src/train_pipeline.py"]
```

`train_pipeline.py` les écrit : c'est leur producteur, pas un lecteur. Tout autre fichier
qui les citerait fait échouer le test — c'est-à-dire qu'un écran ne peut plus
réintroduire une lecture directe, donc une présentation sans l'avertissement de fuite.

### 24.4 État des écrans après scission

| Écran | Onglets | Question à laquelle il répond | Rôles |
|---|---|---|---|
| Accueil | — | Où en est la détection ? | tous (contenu adapté) |
| Transactions | — | Que s'est-il passé ? | analyse |
| Alertes | — | Quels dossiers instruire ? | analyse |
| Graphe | 3 | Qui est relié à qui ? | analyse |
| Assistant | — | Retrouver une transaction | analyse |
| **Explicabilité** | **2** | Pourquoi *ce dossier* ? | analyse |
| IA Metrics | 4 | Le *modèle* tient-il ? | analyse |
| Pilotage | 3 | La cellule tient-elle la charge ? | admin, responsable |
| Supervision | 4 | La plateforme est-elle saine ? | admin |
| Mes opérations / Mes alertes | — | Mon compte | client |

| Environnement | Réussis | Échecs |
|---|---|---|
| Trois services démarrés sur les données de démonstration | 223 | 0 |

### 24.5 Ce qui reste à découper

Deux scissions ont été identifiées et non faites :

- **L'accueil sert quatre rôles dans un seul fichier de 420 lignes**, avec deux
  branchements sur le rôle. Le client est déjà délégué à `utils/client_space.py` ; le
  motif gagnerait à être complété pour les trois autres, `app.py` ne gardant que
  l'aiguillage. En l'état, l'administrateur et le responsable voient l'accueil de
  l'analyste privé de son plan de charge, soit un écran conçu pour quelqu'un d'autre.
- **L'onglet *Audit* de Supervision** est une pièce de conformité logée dans l'écran de
  celui qu'elle surveille. En faire une page le rendrait consultable par le responsable
  sans lui ouvrir la révocation de jetons.

---

## 25. Chaque acteur dans son rôle : restrictions par rôle

### 25.1 Le constat

Après l'ajout du responsable (section 23), la matrice des droits présentait deux défauts
que la seule lecture des écrans ne révélait pas.

**L'administrateur cumulait les quatre métiers.** Il accédait aux neuf écrans, donc à
toutes les transactions nominatives, **et** pouvait purger le journal d'audit. Un
administrateur en mesure d'effacer la trace de ce qu'il a consulté est exactement ce que
la séparation des pouvoirs interdit en banque. Ce n'était pas un rôle : c'était l'absence
de rôle.

**Le responsable n'était qu'un analyste avec un écran de plus.** En écriture, les deux
rôles étaient strictement identiques : mêmes champs modifiables, mêmes dossiers. Aucune
activité ne lui appartenait en propre, alors que son écran de pilotage lui montrait
précisément ce qu'il n'avait pas le pouvoir de corriger.

La cause commune : `ACCES_PAGES` dit qui **voit** un écran, et rien ne disait qui **agit**.

### 25.2 Deux couches d'autorisation

`src/api/authz.py` porte désormais deux tables. La première existait déjà et dit qui voit
quoi. La seconde est nouvelle et dit qui fait quoi :

```python
ACCES_ACTIONS: dict[str, tuple[str, ...]] = {
    "commenter":          ROLES_ANALYSE,     # instruire un dossier
    "qualifier":          ROLES_ANALYSE,     # confirmé / faux positif
    "sattribuer":         ROLES_ANALYSE,     # prendre un dossier à son nom
    "reaffecter":         ROLES_PILOTAGE,    # le donner à quelqu'un d'autre
    "clore_contestation": ROLES_PILOTAGE,    # arbitrer une contestation
    "contester":          ROLE_CLIENT,
    "exploiter":          ROLE_ADMIN,        # sessions, comptes, purge
}
```

Et `ROLES_ANALYSE` perd l'administrateur, `ROLES_PILOTAGE` aussi :

```python
ROLES_ANALYSE = ("analyst", "responsable")
ROLES_PILOTAGE = ("responsable",)
```

### 25.3 Où passe la frontière pour l'administrateur

Le retirer purement des données aurait cassé son propre écran : Supervision affichait sa
volumétrie en comptant des lignes. La frontière retenue n'est donc pas « tout ou rien »,
mais **entre le dispositif et les données** :

| Ressource | Nature | Administrateur |
|---|---|---|
| `/alerts`, `/transactions` | lignes nominatives | **403** |
| `/stats` | agrégats | 200 |
| `/model/info` | description du modèle (variables, seuil) | 200 |
| `/api/admin/*` | exploitation | 200 |

Il garde ce qui décrit le système et perd ce qui décrit les clients. `/model/info` était
fermé par `_deny_client()`, qui s'appuyait sur `peut_voir_donnees_globales()` : la
fonction a été ramenée à ce que son nom annonce — elle ne refuse que le client, car un
seuil de décision n'est pas une donnée personnelle.

Le refus est journalisé (`acces_refuse_donnees`). Une tentative répétée est en soi un
signal : c'est la contrepartie de la confiance retirée.

**Conséquences côté dashboard.** Supervision lit maintenant `/stats` au lieu de compter
des lignes, et `get_transactions()` / `get_alerts()` s'arrêtent avant l'appel HTTP pour un
rôle sans périmètre d'instruction, plutôt que de provoquer un 403 à chaque rendu.

### 25.4 Un accueil par rôle

L'administrateur voyait l'accueil de l'analyste — volumétrie des fraudes, répartition des
scores, derniers dossiers — c'est-à-dire un écran conçu pour quelqu'un d'autre, désormais
vide de données. `dashboard/utils/accueil_admin.py` rend à la place l'**état de la
plateforme** : sessions actives, verrouillages, jetons révoqués, comptes, présence des
artefacts, et la volumétrie agrégée. `app.py` ne garde que l'aiguillage, sur le modèle du
client déjà délégué à `client_space.py`.

Menus obtenus, vérifiés par `AppTest` :

| Rôle | Sections de la barre latérale | Titre de l'accueil |
|---|---|---|
| `admin` | Exploitation | Etat de la plateforme |
| `responsable` | Analyse · Investigation · Pilotage | Vue d'ensemble |
| `analyst` | Analyse · Investigation | Vue d'ensemble |
| `client` | Mon espace | Mon compte |

### 25.5 Deux activités propres au responsable

**Réaffecter.** Prendre un dossier à son nom est à la portée de tout analyste ; le donner
à quelqu'un d'autre est l'acte même de répartir la charge. `PATCH /alerts/{id}` compare
donc la valeur demandée au `analyst_name` de l'appelant : égale, c'est une
auto-attribution ; différente, il faut le droit `reaffecter`.

**Clore une contestation.** L'analyste qui a instruit un dossier ne doit pas arbitrer la
contestation de sa propre décision. Lorsque `client_response == "contestee"` et que le
statut demandé est final, la clôture exige le droit `clore_contestation`. Commenter reste
permis : seule la décision est réservée, pour que l'analyste puisse transmettre son avis.

### 25.6 Vérification sur l'API en service

Lecture :

| Compte | `/alerts` | `/transactions` | `/stats` | `/api/admin/sessions` |
|---|---|---|---|---|
| `mohamed` (admin) | **403** | **403** | 5 000 | 200 |
| `responsable` | 296 | 5 000 | 5 000 | 403 |
| `analyst` | 296 | 5 000 | 5 000 | 403 |
| `client` | 3 | 77 | 77 | 403 |

Écriture, sur un dossier contesté et ouvert :

| Compte | Action | Code |
|---|---|---|
| `analyst` | commenter | 200 |
| `analyst` | s'attribuer à son nom | 200 |
| `analyst` | réaffecter à un collègue | **403** |
| `analyst` | clore un dossier contesté | **403** |
| `responsable` | réaffecter à un collègue | 200 |
| `responsable` | clore un dossier contesté | 200 |
| `mohamed` (admin) | modifier un dossier | **403** |
| `client` | changer le statut | **403** |

### 25.7 Statuts de dossier : une définition, pas trois

`("EN_ATTENTE", "EN_COURS")` et `("CONFIRME", "FAUX_POSITIF")` étaient écrits dans
`contestation.py`, dans `pilotage.py`, et sur le point de l'être dans l'API. Ils
rejoignent `authz.py` sous les noms `STATUTS_OUVERTS` et `STATUTS_CLOS` : clore un dossier
est une action soumise à autorisation, les statuts ont donc leur place auprès des règles
qui s'en servent.

### 25.8 Un test qui abîmait les données de démonstration

Deux tests de `test_api_rbac.py` plaçaient `client_response` à `reconnue` sans jamais
rétablir la valeur de départ. Chaque exécution de la suite effaçait donc la contestation
de démonstration — le cas le plus parlant du produit. Avec les tests de la section 25.5,
le défaut cessait d'être cosmétique : le test de la clôture réservée ne trouvait plus de
dossier contesté et **se contentait de sauter**, c'est-à-dire qu'une vérification
disparaissait en silence.

Les deux tests rétablissent désormais l'état de départ dans un bloc `finally`. La suite a
été exécutée deux fois de suite : l'alerte `ALT-1003` revient identique, et plus aucun
test n'est sauté.

| Environnement | Réussis | Ignorés | Échecs |
|---|---|---|---|
| Trois services démarrés sur les données de démonstration | 243 | 0 | 0 |

### 25.9 Ce qui reste ouvert

Le responsable détient le droit de réaffecter, mais **aucun écran ne l'expose** : il faut
passer par le champ analyste de l'écran Alertes. Un bouton « assigner » depuis l'écran
Pilotage, là où les dossiers non assignés sont justement signalés, reste la suite logique.

---

## 26. Mise à jour du rapport LaTeX après les sections 21 à 25

Le rapport LaTeX (`PFA.tex`, hors dépôt) intègre les quatre rôles, les deux couches d'autorisation, l'écran de pilotage, le registre des entraînements et la persistance des notifications. Deux points de l'application ont été touchés à cette occasion.

- **Diagramme de classes aligné sur le code.** Il ignorait le responsable, décrivait cinq statuts d'alerte au lieu des quatre de `STATUTS_OUVERTS` et `STATUTS_CLOS`, et un historique d'alerte qui n'existe pas : la trace est portée par le journal d'audit chaîné. Il comporte désormais le responsable (spécialisation de l'analyste), les énumérations `Role` et `StatutAlerte`, le journal d'audit et l'accusé de lecture. Le tableau du modèle de données décrit les tables réellement créées (`alerts`, `notification_reads`, `users`, `sessions`, `revoked_tokens`, `login_attempts`, `audit_log`) et l'échantillon parquet.
- **Données de démonstration datées.** `src/seed_demo.py` créait toutes les alertes à l'instant de l'amorçage : l'écran Pilotage affichait un délai de traitement nul et aucun dossier en souffrance. Ouvertures et clôtures sont désormais étalées sur deux semaines.
- **Captures.** `scripts/captures_rapport.py` couvre aussi les écrans Pilotage, Accueil administrateur et IA Metrics ; ce dernier reste vide sans les artefacts de `models/`, et n'est donc pas repris dans le rapport.
- **Deux défauts de tests.** `test_execution_de_production_est_unique_et_non_fuitee` et `test_tableau_contient_une_ligne_par_execution` échouaient sans le dossier `models/`, donc en intégration continue, alors que les autres tests du fichier s'ignorent dans ce cas ; ils sont désormais ignorés de même. `test_un_artefact_de_modele_n_est_lu_que_par_un_module` comparait des chemins écrits avec `/` à ceux que `relative_to` rend sous Windows, avec `\` ; la comparaison passe par `as_posix()`. Sans API ni modèles : 179 réussis, 64 ignorés, 0 échec.

---

## 27. Diagnostic complet et corrections

### 27.1 Méthode

Le diagnostic a porté sur l'application entière, sur une copie amorcée par les données de démonstration (section 20.4), avec les trois services démarrés :

- **parcours automatisé de l'interface** (Playwright, Chrome) : chaque écran pour chacun des quatre rôles, soit 44 combinaisons, en cliquant chaque onglet, bascule et bouton, et en relevant exceptions Streamlit, messages d'erreur et erreurs JavaScript ;
- **balayage de l'API** : chaque point d'accès pour chaque rôle, puis des corps de requête invalides ;
- **connexion réelle par l'écran React**, redirection vers Streamlit comprise ;
- **analyse statique** : `ruff` sur le Python, `oxlint` et compilation pour le front ;
- **suite de tests** exécutée quinze fois, pour repérer une instabilité.

Ce qui fonctionnait déjà : aucune exception sur les écrans, chaque écran interdit renvoyé à l'accueil, aucune erreur 500 dans l'API, entrées invalides rejetées, front compilé sans erreur, jeton retiré de l'URL après connexion.

### 27.2 Défauts de sécurité

Tous ont été reproduits sur l'API en service avant d'être corrigés.

| Défaut | Effet | Correction |
|---|---|---|
| Le jeton de rafraîchissement survivait à la déconnexion | Après un logout, il donnait de nouveaux accès pendant 24 h ; la déconnexion du dashboard ne révoquait aucun jeton | Révocation par compte (table `revocations_compte`) : la déconnexion refuse tout jeton de rafraîchissement émis avant elle ; le dashboard appelle désormais `/api/auth/logout`, après renouvellement si son jeton a expiré |
| Un compte désactivé gardait son accès | Ni `get_current_user` ni le rafraîchissement ne consultaient l'état du compte ; le rôle était lu dans le jeton | Le compte et son rôle sont lus dans le registre à chaque requête. Désactivation, changement de rôle ou de mot de passe révoquent tous les jetons du compte, accès compris, et ferment ses sessions : une réactivation ne fait pas revivre les anciens jetons |
| Un analyste pouvait prendre le dossier d'un collègue | Mettre son nom, ou vider le champ puis se l'attribuer : la réaffectation, réservée au responsable, était contournée | Sans le droit de réaffecter, deux mouvements seulement : prendre à son nom un dossier libre, ou rendre le sien |
| L'API acceptait n'importe quelle valeur | Un statut inconnu (`XYZ`) faisait ensuite tomber le formulaire de la page Alertes ; la réponse du client était libre, et modifiable sur un dossier clos | Validateurs du schéma `AlertUpdate` (quatre statuts ; `contestee`, `reconnue` ou vide) ; réponse sur un dossier clos refusée (409) |

Les jetons portent désormais un horodatage précis (`emis`) : `iat`, arrondi à la seconde, aurait fait refuser un jeton émis dans la même seconde qu'une déconnexion. La déconnexion ne révoque que les jetons de rafraîchissement ; les autres jetons d'accès du compte expirent d'eux-mêmes en quinze minutes, ce qui laisse intactes les autres sessions jusqu'à leur prochain renouvellement.

### 27.3 Défauts fonctionnels

- **L'analyste ne pouvait pas commenter le dossier d'un collègue.** Le formulaire de la page Alertes renvoyait l'analyste affiché, que l'API prenait pour une réaffectation : tout l'enregistrement était refusé. Le formulaire n'envoie plus que les champs modifiés (`champs_modifies`), et l'API ne contrôle que les changements effectifs d'affectation et de statut.
- **L'onglet Comptes de Supervision plantait sur le compte `responsable`** : la liste des rôles, écrite en dur, ignorait ce rôle (`.index` sur une valeur absente). Elle provient désormais de `ROLE_LABELS`.
- **Les refus étaient muets.** La page Alertes affichait « refusée par l'API » sans motif, et l'espace client ignorait le résultat de l'écriture : un refus laissait croire au client que sa réponse était prise. `modifier_alerte` rend le motif de l'API, affiché dans les deux écrans.
- **Écran de connexion React** : message d'erreur en anglais (« Invalid credentials »), « [object Object] » lorsque l'API rejetait la saisie (liste d'erreurs de validation), et sous-titre réservant l'accès « aux analystes ». Les messages sont traduits selon le code de réponse.
- **Journaux perdus sous Windows** : le séparateur « │ » n'existe pas en cp1252, et chaque ligne de journal du dashboard se perdait sur une erreur d'encodage (52 occurrences pendant le diagnostic). Séparateur ASCII, et sortie tolérante à tout caractère. Un `print` de `train_pipeline.py` contenant « → » aurait de même fait échouer l'entraînement à sa toute fin.

### 27.4 Nettoyage

Dix-sept imports inutilisés et un import en double retirés, deux f-strings sans variable corrigées, `datetime.utcnow()` (déprécié) remplacé sans changer le format stocké, et les trois avertissements du front levés : `useAuth` séparé du composant `AuthProvider`, `useApi` sans remise à zéro synchrone dans son effet, import inutilisé retiré.

### 27.5 Tests

| Fichier | Ajouts |
|---|---|
| `test_security.py` | Révocation à la déconnexion, compte désactivé puis réactivé, rôle lu dans le registre, compte inconnu (+4) |
| `test_api_rbac.py` | Rafraîchissement refusé après logout, réaffectation contournée, commentaire sur le dossier d'un collègue, valeurs inconnues, réponse sur un dossier clos (+5) |
| `test_hardening.py` | Valeurs refusées et acceptées par le schéma, format des journaux (+4) |
| `test_dashboard_rbac.py` | Onglet Comptes pour chaque compte, `responsable` compris (+3) |
| `test_renouvellement_jeton.py` | Motif d'un refus, erreurs de validation (+2) |
| `test_contestation.py` | Formulaire limité aux champs modifiés (+1) |

Quatre tests existants ont été adaptés : trois tests d'API choisissaient « la première alerte » et dépendaient de l'ordre des données, ou visaient un dossier clos où la réponse est désormais refusée ; un test de révocation créait un jeton pour un compte absent du registre. La fixture `session_streamlit` émet ses jetons au nom d'un compte réel, l'API vérifiant désormais leur existence.

| Environnement | Réussis | Ignorés | Échecs |
|---|---|---|---|
| Sans API ni modèles (intégration continue) | 190 | 72 | 0 |
| Trois services démarrés, données de démonstration | 252 | 10 | 0 |

Les dix tests ignorés dans le second cas exigent un modèle entraîné. Chaque correction a par ailleurs été vérifiée dans le navigateur : commentaire enregistré sur le dossier d'un collègue, refus motivé de la clôture d'un dossier contesté, onglet Comptes sur le compte `responsable`, révocation à la déconnexion du dashboard, messages de connexion.

### 27.6 Ce qui reste

- **Un test instable** : un échec isolé lors d'une exécution, jamais reproduit en quinze exécutions suivantes ; il n'a pas pu être identifié.
- **Avertissements de style non traités** : `Depends(...)` en valeur par défaut (usage normal de FastAPI), `zip()` sans `strict=`, assertions sur `Exception` générique dans quatre tests.

## 28. En-têtes de sécurité : afficher l'intention, pas la valeur

### 28.1 Le problème

L'onglet *Sécurité* de la Supervision affichait les huit en-têtes dans un tableau brut,
nom et valeur. Dans une colonne étroite, cela donnait notamment :

```
Content-Security-Policy | default-src 'self'; script-src 'self'; style-src 'self'
'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com;
img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self';
form-action 'self'
```

Neuf directives dans une cellule. Un administrateur qui ouvre cet écran ne cherche pas à
auditer la syntaxe d'une CSP : il veut savoir **ce qui est protégé**. La valeur brute
occupait toute la place sans répondre à cette question, et `X-XSS-Protection: 0` donnait
même l'impression d'une protection absente, alors que le zéro est délibéré — la CSP
remplace cet ancien filtre.

### 28.2 Ce qui est affiché

Chaque en-tête est désormais accompagné d'une ligne décrivant ce qu'il empêche, déclarée
dans `SECURITY_HEADERS_ROLE` aux côtés du dictionnaire lui-même :

| Protection affichée | En-tête |
|---|---|
| Interdit au navigateur de deviner le type d'un fichier servi | `X-Content-Type-Options` |
| Interdit l'affichage du site dans un cadre tiers (clickjacking) | `X-Frame-Options` |
| Ancien filtre désactivé à dessein : la CSP le remplace | `X-XSS-Protection` |
| Ne transmet pas l'URL complète aux sites tiers | `Referrer-Policy` |
| Coupe caméra, micro, géolocalisation, paiement et USB | `Permissions-Policy` |
| Aucune mise en cache des réponses, y compris par les relais | `Cache-Control`, `Pragma` |
| N'autorise que les ressources du domaine, et aucun cadre parent | `Content-Security-Policy` |

Huit en-têtes se lisent donc en **sept lignes** : `Cache-Control` et `Pragma` servent la
même fin et partagent un libellé, les présenter séparément n'aurait fait que répéter.

Les valeurs brutes n'ont pas disparu — elles sont dans un dépliant « Valeurs brutes des
8 en-têtes », consultable quand c'est la syntaxe qui est en cause et non la protection.

### 28.3 HSTS, posé seulement en production

`Strict-Transport-Security` n'est pas dans `SECURITY_HEADERS` : le middleware ne l'ajoute
que si `IS_PRODUCTION`. L'écran le reflète — la protection n'apparaît dans la liste qu'en
production, et une note explique en développement pourquoi elle est absente : imposer
HTTPS pendant un an sur une machine de développement rendrait le site inaccessible en
HTTP, y compris après retrait de l'en-tête, le navigateur ayant mémorisé la consigne.

### 28.4 Un en-tête ne peut plus être ajouté sans explication

Le risque de cette présentation est qu'un en-tête ajouté plus tard n'ait pas de libellé :
il serait affiché muet, ou disparaîtrait de la liste selon le sens de la valeur par
défaut. Un test apparie les deux dictionnaires et nomme l'écart dans les deux sens :

```python
def test_chaque_entete_de_securite_est_explique():
    assert set(sec.SECURITY_HEADERS) == set(sec.SECURITY_HEADERS_ROLE)
```

| Environnement | Réussis | Échecs |
|---|---|---|
| Trois services démarrés sur les données de démonstration | 244 | 0 |

---

## 29. Administration d'un compte : défauts relevés et corrigés

L'onglet *Comptes* de la Supervision a été repris point par point. Quatre défauts, dont
un plantage reproductible.

### 29.1 Sélectionner le compte « responsable » plantait la page

La liste déroulante des rôles était écrite à la main :

```python
new_role = st.selectbox("Role", ["admin", "analyst", "client"],
                        index=["admin", "analyst", "client"].index(entry["role"]))
```

Après l'ajout du quatrième rôle (section 23), cette liste était restée à trois entrées.
Choisir le compte `responsable` faisait donc lever `ValueError: 'responsable' is not in
list` **avant tout rendu** de la section. Le défaut passait inaperçu parce que le compte
proposé par défaut est le premier dans l'ordre alphabétique, `analyst` : il fallait
dérouler la liste pour atteindre le plantage.

Deuxième conséquence, moins visible : le rôle `responsable` était **inattribuable** depuis
l'application. Le compte n'existait que parce qu'il figurait dans `PROFILS_INITIAUX`.

La liste part désormais de `authz.ROLES`, nouvelle déclaration unique des rôles du
produit, et affiche les libellés lisibles plutôt que les identifiants techniques. Un test
vérifie que tout rôle apparaissant dans `ACCES_PAGES` ou `ACCES_ACTIONS` y figure, et un
second qu'il possède un libellé : un cinquième rôle ne pourra plus être ajouté à moitié.

### 29.2 Un changement de rôle restait sans effet immédiat

`get_current_user()` lit le rôle **dans le jeton** :

```python
return UserInfo(user_id=payload["sub"], role=payload["role"])
```

Changer le rôle d'un utilisateur connecté n'avait donc aucun effet tant que son jeton
d'accès restait valide — jusqu'à quinze minutes pendant lesquelles un compte rétrogradé
conservait ses anciens droits. Le renouvellement, lui, relit bien le rôle en base : la
situation se résorbait seule, mais avec retard, et sans que rien ne l'annonce.

L'écran ferme désormais les sessions de l'intéressé après le changement, comme il le
faisait déjà pour la désactivation et la réinitialisation, et annonce le nombre de
sessions fermées. Le `st.rerun()` manquant est ajouté : le tableau du dessus affichait
l'ancien rôle jusqu'à l'interaction suivante.

### 29.3 Désactiver un compte ne suffisait pas à l'empêcher de revenir

La désactivation détruisait les sessions ouvertes, et la connexion vérifie bien
`active`. Mais le **renouvellement de jeton** ne le vérifiait pas :

```python
user = _USERS.get(user_id)
role = user["role"] if user else "analyst"
```

Deux failles dans ces deux lignes :

1. Un compte désactivé pouvait continuer à se forger des jetons d'accès avec son jeton de
   rafraîchissement, jusqu'à expiration de ce dernier. La désactivation n'était pas
   immédiate, alors que c'est précisément l'action qu'on attend immédiate.
2. Un compte **supprimé** recevait le rôle de repli `"analyst"` — c'est-à-dire le
   périmètre d'analyse complet, attribué par défaut à un identifiant inconnu. Un défaut
   qui ouvre plutôt qu'il ne ferme.

Le renouvellement exige désormais un compte existant et actif, refuse en 401 sinon, et
journalise le refus (`renouvellement_refuse`). Vérifié en service : un jeton de
rafraîchissement cryptographiquement valide, émis pour un identifiant inexistant, reçoit
401 et non plus un jeton d'accès.

### 29.4 Une réinitialisation désynchronise `.env` sans le dire

C'est le défaut qui s'est manifesté en premier, et le plus désorientant.

Les mots de passe d'amorçage vivent dans `.env` (`FRAUDSCORE_PWD_*`), lus par
`mot_de_passe_amorce()` **au seul moment de l'amorçage**. Une réinitialisation depuis
l'écran Supervision écrit la nouvelle empreinte en base et ne touche pas à `.env`. Les
deux divergent alors en silence.

Les conséquences ne se voient pas sur l'écran, qui affiche « mot de passe réinitialisé »
à juste titre, mais ailleurs : `tests/conftest.py` construit ses comptes avec
`mot_de_passe_amorce()`, et la procédure de démonstration documentée renvoie à `.env`.
Une réinitialisation du compte `analyst` a ainsi fait échouer **43 tests** sur
« connexion refusée », sans qu'aucun message ne relie la cause à l'effet.

Deux corrections, aucune ne rendant l'écran moins utile :

- l'écran avertit, après la réinitialisation, que `FRAUDSCORE_PWD_<COMPTE>` contient
  toujours l'ancienne valeur et que la démonstration s'y réfère ;
- `test_comptes_par_defaut` nommait son échec par un `assert False` illisible ; il énumère
  désormais les comptes en désaccord et rappelle la cause et le remède.

Réécrire `.env` automatiquement a été écarté : ce fichier porte aussi les clés de
signature, et une page web qui réécrit le fichier de secrets du serveur est un mécanisme
dont le coût dépasse le confort qu'il apporte.

### 29.5 État vérifié

Les quatre comptes ont été ouverts un par un dans l'écran, par `AppTest`, les fonctions
d'écriture étant neutralisées pour que la vérification ne modifie rien :

| Compte sélectionné | Erreur | Rôles proposés |
|---|---|---|
| `analyst` | aucune | les 4, libellés |
| `client` | aucune | les 4, libellés |
| `mohamed` | aucune | les 4, libellés |
| `responsable` | aucune (plantait avant) | les 4, libellés |

### 29.6 Ce qui reste manuel

Aucun écran ne permet de **créer** ou de **supprimer** un compte : la liste vient de
`PROFILS_INITIAUX` et ne se modifie qu'en base. Pour un projet à quatre rôles de
démonstration, c'est un choix assumé plutôt qu'un oubli — mais le défaut du §27.3, qui
attribuait le périmètre d'analyse à un identifiant supprimé, montre que le code
anticipait une suppression que l'interface ne propose pas.

---

## 30. Réinitialisation du mot de passe par code à six chiffres

### 30.1 Pour qui, et pourquoi pas pour tout le monde

La procédure est **réservée aux comptes clients**. Ce n'est pas une limite
d'implémentation mais le cœur de la décision.

Un analyste, un responsable ou un administrateur accède aux données de tous les clients.
Une récupération en libre-service, sur un canal de remise non vérifié, ne convient pas à
ce niveau d'accès : celui qui contrôle le canal contrôle le compte. Ces comptes passent
donc par l'écran Supervision, c'est-à-dire par un collègue identifié qui engage sa
responsabilité et laisse une trace nominative dans le journal d'audit (section 29).

Le client, lui, n'a personne à qui s'adresser. Lui refuser la récupération reviendrait à
lui faire perdre son compte à la première erreur de mémoire.

### 30.2 Le code dans le terminal

Le code à six chiffres est **affiché dans le terminal du serveur**, à la place de l'envoi
par SMS ou courriel qu'un déploiement réel utiliserait :

```
==============================================
  CODE DE REINITIALISATION
  compte : client
  code   : 418305
  valide : 10 minutes
==============================================
```

Il faut être clair sur ce que cela vaut. Le canal de remise est la **seule** pièce
manquante : tout le reste de la procédure — durée de vie, plafond d'essais, usage unique,
non-énumération, journalisation — est celui qu'on garderait en production. Brancher un
envoi réel consiste à remplacer un `log.warning` par un appel au fournisseur ; aucune
autre ligne ne change. En revanche, tant que le code passe par le terminal, la procédure
suppose que le client a accès à ce terminal : elle est démontrable, pas déployable.

### 30.3 Ce qui protège un code de six chiffres

Six chiffres, c'est un million de combinaisons — quelques minutes pour un script. Le code
seul ne protège rien ; ce sont les règles autour qui le font.

| Règle | Valeur | Ce qu'elle empêche |
|---|---|---|
| Durée de vie | 10 min | Un code lu sur un écran laissé sans surveillance |
| Plafond d'essais | 5, puis destruction du code | Le parcours exhaustif des combinaisons |
| Usage unique | code effacé à la réussite | Le rejeu |
| Un code à la fois | la demande remplace la précédente | Deux codes valides simultanés |
| Délai entre demandes | 60 s | L'inondation du terminal, et le renouvellement indéfini de la fenêtre |
| Empreinte salée par compte | SHA-256 de `compte:code` | Le code en clair en mémoire, et une table précalculée de six chiffres |
| Comparaison à temps constant | `secrets.compare_digest` | La mesure du temps de réponse |
| Vérification de l'éligibilité à la confirmation | rejouée | Un compte désactivé entre la demande et la confirmation |
| Sessions fermées après le changement | `destroy_sessions_of` | Une session volée qui survit au changement — souvent sa raison même |

Les codes vivent en mémoire du processus et ne sont pas persistés : un code de six
chiffres valable dix minutes n'a aucune raison de survivre à un redémarrage, et le
redémarrage les annule tous, ce qui est le comportement souhaitable.

### 30.4 Ne pas transformer la page en annuaire des comptes

La demande répond **la même chose dans tous les cas** :

> Si ce compte peut être réinitialisé de cette façon, un code à six chiffres vient d'être
> remis à son titulaire.

Vérifié sur l'API en service, pour cinq comptes de natures différentes :

| Compte visé | Réponse HTTP | Message | Code émis |
|---|---|---|---|
| `client` | 200 | identique | **oui** |
| `analyst` | 200 | identique | non |
| `responsable` | 200 | identique | non |
| `mohamed` (admin) | 200 | identique | non |
| `compte_inexistant` | 200 | identique | non |

Répondre « compte inconnu » ferait de cette page un annuaire des comptes ; répondre
« réservé aux clients » révélerait le rôle de chacun. Le motif réel n'est écrit que dans
le journal d'audit, que seul l'administrateur consulte :

```
analyst      {"accepte": false, "motif": "compte inconnu, inactif ou non client"}
client       {"accepte": true,  "motif": "code genere"}
```

Le refus à la confirmation est identique pour un compte interne et pour un compte
inexistant — « aucun code en attente » dans les deux cas — et un test le vérifie par
comparaison directe des deux messages.

À l'étape de confirmation, en revanche, le motif **est** rendu : « code expiré », « trois
essais restants ». À ce stade le demandeur détient déjà un code, ces indications lui sont
nécessaires, et aucune d'elles ne dit si le compte existe.

### 30.5 Un compteur propre, pour ne pas se fermer sa propre porte

Premier jet : la page utilisait le compteur de tentatives de la connexion. Conséquence
constatée à l'essai — cinq saisies refusées sur la réinitialisation verrouillaient
l'accès au **dashboard** pour quinze minutes, pour l'auteur des saisies comme pour toute
personne derrière la même adresse. Un agent essayant la procédure par curiosité se
fermait ainsi sa propre porte.

La page a donc son propre plafond (`RESET_MAX_TENTATIVES`, scopes `reset_ip` et
`reset_compte`), plus haut que celui de la connexion : le parcours comporte légitimement
plusieurs appels, et le code lui-même est déjà plafonné à cinq essais. Un test vérifie
qu'après cinq refus de réinitialisation, la connexion du compte répond toujours 200.

### 30.6 Architecture et vérification

Le cœur vit dans `src/api/reset_mdp.py`, qui ne connaît ni FastAPI ni la base : le
registre et l'écriture du mot de passe lui sont passés. Il se vérifie donc **sans serveur
et sans toucher à un compte réel** — c'est ce qui permet de tester le plafond d'essais et
l'expiration sans attendre dix minutes.

`tests/test_reset_mdp.py` compte 45 tests : 28 sur le service contre un registre factice,
14 sur la couche HTTP, et 3 sur le câblage réel.

> **Ces trois derniers manquaient, et leur absence a coûté cher.** Un chemin n'était
> délibérément pas rejoué contre l'API : la confirmation réussie, qui aurait changé pour
> de bon le mot de passe du compte `client` — le mot de passe d'amorçage de `.env` (neuf
> caractères) ne repassant pas la politique de douze, la procédure de démonstration
> serait devenue irrécupérable, exactement le défaut de la section 29.4. La prudence était
> fondée, la conclusion ne l'était pas : ce chemin était **le seul qui comptait**, et il
> était cassé. Le service écrivait dans une façade en lecture seule, et la confirmation
> répondait 500. Récit complet et correction en **section 35** ; la réserve se lève avec
> un compte client jetable, sans approcher le compte de démonstration.

### 30.7 Côté écran

`frontend/src/components/ResetMotDePasse.jsx` ajoute un parcours en deux étapes sous le
lien « Mot de passe oublié ? » de la page de connexion.

L'écran **ne cache pas** que la procédure est réservée aux clients, il l'écrit. Masquer le
formulaire selon le rôle supposerait de connaître ce rôle avant la connexion, ce qui
reviendrait à le publier. Le sous-titre de la page de connexion, qui annonçait encore un
« accès réservé aux analystes fraude » alors que le client se connecte par la même page,
a été corrigé.

Rien n'a été ajouté côté dashboard : l'analyste et le responsable n'y voient aucune
mention de cette procédure, qui ne les concerne pas.

| Environnement | Réussis | Échecs |
|---|---|---|
| `tests/test_reset_mdp.py`, trois services démarrés | 42 | 0 |

### 30.8 Ce qui reste à faire

- Brancher un canal de remise réel (SMS ou courriel) à la place du terminal. Un
  `log.warning` à remplacer, rien d'autre.
- Les mots de passe d'amorçage de `.env` font neuf caractères et ne passeraient pas la
  politique de douze que cette procédure impose. L'incohérence est sans danger — ils ne
  transitent jamais par elle — mais elle mérite d'être levée.

---

## 31. Affichage du mot de passe saisi

### 31.1 Le besoin

Trois champs de mot de passe existent côté React : celui de la connexion, et les deux de
la réinitialisation (nouveau mot de passe, confirmation). Tous masquaient la saisie sans
possibilité de la relire.

C'est surtout pénalisant sur l'écran de réinitialisation, où la politique impose douze
caractères et où l'on saisit **deux fois** un mot de passe qu'on vient d'inventer : sans
relecture, une faute de frappe ne se révèle qu'au message « les deux mots de passe ne
correspondent pas », sans indiquer lequel des deux est fautif.

### 31.2 Un composant, trois champs

`frontend/src/components/ChampMotDePasse.jsx` porte le label, le champ et le bouton. Les
trois champs en dérivent, plutôt que de répéter trois fois le même bouton et le même état.

Trois points méritent d'être relevés.

**`type="button"` sur le bouton.** Sans cet attribut, un `<button>` dans un `<form>` vaut
soumission : cliquer sur l'œil enverrait le formulaire de connexion. C'est l'erreur
classique de ce composant.

**L'état revient à « masqué » à chaque montage**, et n'est jamais mémorisé. Un champ qui
rouvrirait en clair exposerait le mot de passe sans que personne l'ait demandé — sur un
poste partagé, c'est exactement ce qu'on cherche à éviter.

**Le dessin est marqué `aria-hidden`**, le sens étant porté par l'`aria-label` du bouton,
qui change avec l'état (« Afficher le mot de passe » / « Masquer le mot de passe »), avec
`aria-pressed` pour l'état courant. Sans cela un lecteur d'écran annoncerait un graphique
sans fonction.

### 31.3 Positionnement

Le bouton est posé **dans** le champ, en position absolue. Deux détails de mise en forme :

- la marge basse passe du champ au conteneur. Laissée sur le champ, elle serait incluse
  dans la boîte de référence et le bouton se centrerait trop bas ;
- le champ reçoit un `padding-right` de 40 px, sans quoi un mot de passe long passerait
  sous l'œil.

Le contour de focus du champ englobe déjà le bouton : lui en donner un second le
doublerait, il n'apparaît donc qu'au clavier (`:focus-visible`).

### 31.4 Côté Streamlit, rien à faire

Le champ « Nouveau mot de passe » de l'écran Supervision est un `st.text_input(type=
"password")`. Streamlit 1.50 fournit déjà le bouton d'affichage — ses libellés
`Show password` / `Hide password` figurent dans les fichiers statiques livrés avec le
paquet. En ajouter un second aurait fait doublon.

### 31.5 Vérification

Le projet n'a pas d'outil de test JavaScript (`package.json` ne déclare ni Vitest ni
Testing Library, et le script `lint` est inutilisable faute de `eslint.config.*` — défaut
antérieur). La vérification tient donc au build et au rechargement à chaud :

- `vite build` passe sans erreur ;
- le serveur de développement a appliqué les trois mises à jour à chaud
  (`Login.css`, `Login.jsx`, `ResetMotDePasse.jsx`) sans erreur ;
- plus aucun `type="password"` écrit en dur ne subsiste dans `frontend/src` : les trois
  champs passent par le composant.

---

## 32. « Failed to fetch » : IPv6 et résolution de `localhost`

### 32.1 Le symptôme

Sur l'écran de réinitialisation, la demande de code aboutissait, puis la confirmation
échouait avec « Failed to fetch ». Le message venait du navigateur, pas de l'API : `fetch`
ne rejette ainsi que lorsque la requête **n'aboutit pas du tout**.

Le journal d'audit l'a confirmé. Des demandes enregistrées à 15:03:29, 15:06:26, 15:14:04,
et **aucune confirmation** après 14:54 : la requête n'arrivait jamais jusqu'au serveur.

### 32.2 La cause

```
resolution de localhost :    AF_INET6 ('::1', 8010)      <- essaye en premier
                             AF_INET  ('127.0.0.1', 8010)

http://[::1]:8010/health      -> 000   (connexion refusee)
http://127.0.0.1:8010/health  -> 200

ecoute reelle : Python 10741  IPv4  TCP 127.0.0.1:8010 (LISTEN)
```

Sur macOS, `localhost` se résout **d'abord en `::1`**, l'adresse de boucle locale IPv6.
Uvicorn, lancé sans `--host`, n'écoute qu'en IPv4. Le navigateur tentait donc `::1`,
n'obtenait rien, et rendait « Failed to fetch ».

Ce qui explique aussi l'intermittence : `curl` et `requests` se rabattent sur IPv4 — c'est
pourquoi tous mes essais en ligne de commande, le dashboard Streamlit et la suite de tests
fonctionnaient sans rien soupçonner. Un navigateur, lui, ne se rabat pas systématiquement.

### 32.3 La correction

**Le front appelle l'API sur l'hôte d'où la page a été servie**, au lieu d'un `localhost`
écrit en dur :

```javascript
const HOTE = typeof window === "undefined" ? "localhost" : window.location.hostname;
const BASE = import.meta.env.VITE_API_URL || `http://${HOTE}:8010`;
```

Une page ouverte sur `http://127.0.0.1:5173` appelle donc `http://127.0.0.1:8010`, en
IPv4, sur l'interface où l'API écoute réellement.

Cette ligne règle du même coup un second piège que le commentaire d'origine signalait sans
le résoudre : le cookie CSRF est `SameSite=strict`, et une page servie sur `127.0.0.1:5173`
qui appelait `localhost:8010` voyait son cookie écarté, les deux étant considérés comme
deux sites différents. Suivre l'hôte de la page supprime l'écart dans les deux sens.

`"::1"` a par ailleurs été ajouté aux `allowed_hosts` du `TrustedHostMiddleware` : une API
lancée avec `--host ::` recevait un en-tête `Host: [::1]` et répondait 400 « Invalid host
header », ce qui aurait déplacé le problème sans le résoudre.

Vérification, depuis l'origine `http://127.0.0.1:5173` et en IPv4 :

| Requête | Code |
|---|---|
| Préflight `OPTIONS /api/auth/reset/request` | 200, origine autorisée |
| `GET /api/csrf-token` | 200 |
| `POST /api/auth/reset/request` | 200 |
| `POST /api/auth/reset/confirm` | 400 « code invalide (4 essai(s) restant(s)) » |

La confirmation atteint enfin le serveur et reçoit un refus argumenté, au lieu de
disparaître.

### 32.4 Message d'erreur

« Failed to fetch » remontait tel quel jusqu'à l'écran, en anglais et sans indiquer la
marche à suivre. `request()` et `ensureCsrf()` distinguent désormais l'échec réseau du
refus applicatif :

> Le serveur ne repond pas (http://127.0.0.1:8010). Verifiez que l'API est demarree.

Le message nomme l'adresse réellement appelée — ce qui, dans ce cas précis, aurait suffi à
faire voir le problème.

### 32.5 Précautions pour la démonstration

- **Ouvrir le front sur la même forme d'adresse que l'API.** Avec l'API sur `127.0.0.1`
  (défaut d'uvicorn), ouvrir `http://127.0.0.1:5173`. Pour utiliser `localhost`, lancer
  l'API avec `--host ::`.
- **Les codes vivent en mémoire du processus.** Redémarrer l'API entre la demande et la
  confirmation les annule tous ; la confirmation répondra « aucun code en attente ».

### 32.6 Ce que le lancement suivant a appris

Au démarrage suivant des trois services, le défaut s'est reproduit — dans l'autre sens, ce
qui achève de montrer que l'écart n'est pas du côté d'une seule brique.

**Le serveur Vite n'écoute qu'en IPv6.** Il annonce `http://localhost:5173/`, mais
`lsof` montre `[::1]:5173` : une requête vers `http://127.0.0.1:5173` n'aboutit pas. Le
navigateur qui ouvre `localhost` arrive donc sur `::1`, et la page appelle à son tour
`http://localhost:8010` — c'est-à-dire `::1` — où l'API lancée sur son port par défaut
n'écoute pas. **La parade reste la même : lancer l'API avec `--host ::`.** Les deux bouts
sont alors joignables par le même nom.

**Une adresse IPv6 littérale ne peut pas être autorisée.** Avec `--host ::`,
`http://localhost:8010/health` répond 200 mais `http://[::1]:8010/health` répond **400**.
Ajouter `"[::1]"` à `allowed_hosts` n'y change rien : `TrustedHostMiddleware` coupe
l'en-tête `Host` au premier deux-points —

```python
host = headers.get("host", "").split(":")[0]
```

— de sorte que `[::1]:8010` devient `[`. Aucune entrée ne peut correspondre, ni `::1` ni
`[::1]`. Ce n'est donc pas un oubli de configuration mais une limite de la bibliothèque :
**l'API doit être jointe par son nom, jamais par une adresse IPv6 littérale.** L'entrée
`"[::1]"` ajoutée un moment a été retirée, et le constat consigné en commentaire à côté de
la liste — une entrée de configuration sans effet est pire qu'absente, elle laisse croire
que le cas est couvert.

**Parcours vérifié de bout en bout**, depuis l'origine `http://localhost:5173` :

| Étape | Résultat |
|---|---|
| Préflight CORS sur `/api/auth/login` | 200, origine rendue |
| `/api/csrf-token` | jeton signé (section 34.5) |
| Connexion `client` | 200 |
| `/api/auth/me`, `/alerts`, `/stats` | 200 — rôle `client`, 3 alertes, périmètre respecté |
| `/api/auth/handoff` puis `/consume` | 200, les deux jetons transmis |
| Rejeu du même jeton de remise | **401** — usage unique confirmé |

---

## 33. Test du contrat de communication front ↔ API

### 33.1 Pourquoi une famille de tests à part

Les trois pannes des sections 13, 28 et 30 ont un trait commun : **aucune ne vient du
code métier**. La règle d'autorisation était juste, la vérification du code à six
chiffres aussi, la requête n'arrivait simplement jamais — mauvaise adresse, origine non
déclarée, en-tête non autorisé au préflight, hôte refusé par `TrustedHostMiddleware`.
Les 268 tests existants interrogent l'API avec `requests`, c'est-à-dire sans navigateur :
ils ne voient ni le préflight CORS, ni `SameSite`, ni la résolution de `localhost`. Ces
pannes n'étaient donc visibles qu'à l'œil, dans un navigateur, et seulement sur la
machine où l'écart se produisait.

`tests/test_communication_api.py` couvre ce qui se situe **entre** les deux moitiés du
projet : ce que `frontend/src/api/client.js` appelle, et ce que `src/api/main.py` accepte.

### 33.2 Deux niveaux, une seule intention

| Niveau | Nombre | Service requis | Ce qu'il vérifie |
|---|---|---|---|
| Statique | 14 | aucun | Le front et l'API se déclarent la même chose |
| En service | 7 | API sur `:8010` | Le transport se comporte comme déclaré |

Les tests statiques lisent les sources : ils tournent en intégration continue, où aucun
service n'est lancé. Les sept autres utilisent la fixture `api_anonyme`, qui saute si
`/health` ne répond pas — le contrat de transport se vérifie **avant toute connexion**,
donc sans identifiant.

### 33.3 Ce qui est verrouillé

**L'adresse appelée.**

- `test_le_front_appelle_lhote_de_la_page` : `client.js` dérive son adresse de
  `window.location.hostname`, et aucune adresse `localhost`/`127.0.0.1` n'y est écrite en
  dur. C'est la correction de la section 32 ; sans ce test, un copier-coller la défait.
- `test_ladresse_de_lapi_reste_surchargeable` : `VITE_API_URL` reste prioritaire, pour
  déployer l'API ailleurs que sur la machine qui sert la page.
- `test_les_deux_noms_de_la_boucle_locale_sont_des_hotes_de_confiance` : `localhost`,
  `127.0.0.1` et `::1` figurent dans `allowed_hosts`. L'omission de `::1` donnait un 400
  « Invalid host header », indiscernable d'un serveur arrêté vu du navigateur.

**Les origines et les en-têtes.** Les deux origines du serveur Vite
(`http://localhost:5173` et `http://127.0.0.1:5173`) sont déclarées, et chacun des trois
en-têtes que pose `client.js` — `Content-Type`, `Authorization`, `X-CSRF-Token` — figure
dans `allow_headers`. Un garde-fou complète la paire :
`test_aucun_entete_du_front_nest_oublie_dans_la_liste` relève par expression régulière
tout en-tête `X-…` écrit dans `client.js` et exige qu'il soit déclaré dans le test. Un
en-tête ajouté au front sans être autorisé côté API échouerait au préflight, sans que
l'API soit même atteinte.

**Les chemins appelés.** `test_chaque_chemin_appele_par_le_front_existe_sur_lapi` collecte
tous les `/api/…` écrits dans `frontend/src` — les huit de `client.js`, `App.jsx`,
`AuthContext.jsx` et `Supervision.jsx` — et vérifie que chacun est une route enregistrée
de `app.routes`. Un chemin renommé d'un côté et oublié de l'autre ne se voyait qu'à
l'exécution, en 404, sur l'écran concerné. Un second test
(`test_le_front_appelle_bien_des_chemins_connus`) contrôle le collecteur lui-même : s'il
ne trouvait plus rien, le premier passerait à vide.

**Le message d'erreur réseau.** Trois tests tiennent la correction de la section 32.4 : le
message français est présent sur **les deux** chemins réseau (`request` et `ensureCsrf`),
il cite l'adresse appelée, et il porte le statut `0` — aucune réponse HTTP n'a eu lieu,
ce qui distingue une API arrêtée d'un 500 et évite que l'écran propose de réessayer la
connexion.

**Le transport réel.** Le préflight répond 200 pour chacune des deux origines, renvoie
l'origine et `Access-Control-Allow-Credentials: true`, et autorise `X-CSRF-Token` ; une
origine inconnue ne reçoit pas son origine en retour. Un test reproduit la cause de la
section 13 : une écriture sans jeton CSRF est refusée en 403, et la réponse **porte quand
même** `Access-Control-Allow-Origin` — sans quoi le navigateur masque le vrai code
derrière une erreur CORS trompeuse. Enfin le double-submit est rejoué de bout en bout :
`/api/csrf-token` pose le cookie *et* rend le même jeton, puis une écriture munie des deux
n'est plus refusée en 403 mais en 401.

### 33.4 Un test qui ne devait pas abîmer les autres

Le dernier test provoque un vrai 401. Cet échec compte dans le verrou anti-force brute, et
ce compteur est partagé par toute la suite via `data/security.db` : cinq exécutions
auraient suffi à bloquer les connexions des autres fichiers de test — exactement la panne
décrite en section 30.5, mais causée cette fois par un test. L'échec est donc annulé en
sortie, dans un bloc `finally`, pour les deux adresses de la boucle locale.

### 33.5 Vérification

Les tests ont été éprouvés par mutation : en réintroduisant l'adresse en dur
(`const BASE = "http://localhost:8010";`) et en renommant un chemin
(`/api/auth/reset/request` → `/api/auth/reset/demande`) dans `client.js`, trois tests
passent au rouge — `test_le_front_appelle_lhote_de_la_page`,
`test_ladresse_de_lapi_reste_surchargeable` et
`test_chaque_chemin_appele_par_le_front_existe_sur_lapi`. Les sources ont été restaurées
ensuite.

| Exécution | Résultat |
|---|---|
| Fichier seul, API en service | 21 réussis |
| Fichier seul, API arrêtée | 14 réussis, 7 sautés |
| Mutation de `client.js` | 3 échecs ciblés, 18 réussis |
| Suite complète | 268 réussis (contre 247), aucun nouvel échec |

Les 3 échecs et 40 erreurs de la suite complète restent ceux de la section 29.4 : 41
« connexion analyst refusee : 429 » et 2 « mot de passe de .env different », tous dus à
la divergence entre `.env` et l'empreinte stockée du compte `analyst`. Ce fichier n'en
ajoute aucun.

---

## 34. Audit des mécanismes de sécurité : cinq défauts, quatre corrigés ici

### 34.1 Méthode

Les douze mécanismes annoncés en tête de `src/api/security.py` ont été repris un par un et
**éprouvés en service**, non relus : pour chacun, une tentative réelle contre l'API lancée,
avant toute correction. Les surfaces revues : signature et cycle de vie des jetons, sessions,
CSRF, limitation de débit, verrou anti-force brute, en-têtes, hachage des mots de passe,
assainissement des entrées, cookies, empreinte de requête, autorisation par rôle, et
construction des requêtes SQL.

Deux surfaces sont ressorties saines et sont rapportées comme telles :

- **Injection SQL** : aucun nom de colonne ne vient de l'extérieur. Les filtres de
  `get_alerts` et les champs de `update_alert` sont confrontés à une liste blanche
  (`{"risk_level", "status", "analyst", "type"}` et `{"status", "analyst", "comment",
  "client_response"}`) avant d'entrer dans la requête ; les valeurs passent toutes par des
  paramètres `?`. Le seul `f"…"` de `src/db/security_store.py:69` interpole un nom tiré
  d'un tuple littéral.
- **Autorisation des routes d'administration** : les six routes `/api/admin/*` portent
  toutes `Depends(require_role("admin"))`.

Les cinq défauts qui suivent ont tous été reproduits, puis corrigés, puis rejoués.

### 34.2 Défaut 1 — un jeton d'accès survivait à la révocation des droits

**Trouvé ici, corrigé ailleurs.** Ce défaut a été relevé au cours de cet audit et confirmé
en service, mais le second contributeur l'avait découvert en parallèle et corrigé dans la
section 27.2. Le constat est conservé parce qu'il a été mesuré ; l'implémentation retenue
est la sienne, qui est la plus complète des deux.

**Le constat.** L'autorisation était lue dans le jeton, donc figée à son émission.
`get_current_user` décodait la signature, vérifiait la révocation du `jti`, et rendait
`UserInfo(user_id=payload["sub"], role=payload["role"])` — sans jamais rouvrir le registre.
Mesuré contre l'API lancée :

| Action de l'administrateur | Effet constaté sur le jeton déjà émis |
|---|---|
| Désactivation du compte `client` | `/api/auth/me`, `/alerts`, `/stats` : **200** |
| `responsable` rétrogradé en `client` | `/alerts` : **200, 296 alertes nominatives** |
| Changement du mot de passe | aucun effet : le jeton dérobé reste utilisable |

Les trois actions ferment pourtant les sessions Streamlit de la cible (section 29.2). Mais
un JWT est autonome : `destroy_sessions_of` ne l'atteint pas.

**Pourquoi la correction de la section 27.2 l'emporte.** Deux implémentations ont existé
quelques heures, et une seule a été gardée. Celle de cet audit ajoutait une colonne
`jetons_invalides_avant` à la table `users`, comparée à `iat` ; celle retenue tient dans une
table dédiée `revocations_compte` et vaut mieux sur trois points :

- **Deux seuils au lieu d'un.** `rafraichissement_avant` et `acces_avant` sont distincts :
  la déconnexion ne révoque que les jetons de rafraîchissement, tandis qu'une désactivation
  révoque aussi les jetons d'accès. Avec un seuil unique, la déconnexion aurait dû choisir
  entre ne rien révoquer et tout révoquer.
- **Une précision sous la seconde.** Un *claim* `emis` est ajouté aux jetons, `iat` étant
  arrondi à la seconde. L'autre implémentation contournait le même écueil en ajoutant une
  seconde au seuil — ce qui invalidait au passage les jetons émis dans cette seconde-là.
- **Une faille de plus fermée.** Le jeton de rafraîchissement survivait à la déconnexion et
  permettait d'obtenir de nouveaux accès pendant vingt-quatre heures. Cet audit ne l'avait
  pas vue.

La colonne `jetons_invalides_avant` et les huit tests qui l'éprouvaient ont donc été
retirés ; les quatre tests de comportement de la section 27.2 les remplacent. Seuls restent
dans `test_durcissement_jetons.py` deux contrôles de bout en bout, qui éprouvent le
mécanisme retenu sur un registre substitué plutôt que sur un compte réel.

**Leçon de méthode.** Deux contributeurs ont audité la même surface à quelques heures
d'intervalle et trouvé le même défaut — ce qui confirme qu'il était visible — mais ont
produit deux mécanismes incompatibles. Une relecture de `origin/main` avant d'écrire aurait
économisé l'une des deux.

### 34.3 Défaut 2 — un mot de passe de 73 octets faisait répondre 500

bcrypt n'utilise que les 72 premiers octets du secret, et la bibliothèque installée
**lève `ValueError`** au-delà plutôt que de tronquer en silence. Or `LoginRequest` accepte
jusqu'à 128 caractères.

```
mot de passe de  72 octets -> 401
mot de passe de  73 octets -> 500  (connexion réinitialisée par le serveur)
```

Une erreur serveur sur la route d'authentification, atteignable **sans être authentifié** :
le seul préalable est un jeton CSRF, que l'API délivre à qui le demande. Le même défaut
interrompait la confirmation de réinitialisation **après** que le code eut été reconnu
valide, et faisait afficher une trace Python à la place d'un message sur l'écran
Supervision.

**Correction.** `verify_password` rend `False` — un candidat hors borne est faux, pas une
erreur — et `hash_password` lève un `ValueError` explicite comme dernière ligne de défense.
La politique de `reset_mdp` gagne `LONGUEUR_MDP_MAX_OCTETS = 72`, comptée **en octets et
non en caractères** : un accent occupe deux octets en UTF-8, donc quarante caractères
accentués en font quatre-vingts. Le refus arrive désormais avant le hachage, avec sa
raison, et le code reste utilisable pour un second essai.

L'écran Supervision recopiait par ailleurs le minimum de douze caractères sans connaître le
maximum ; il appelle maintenant `valider_mot_de_passe` — une seule politique pour les deux
écrans.

### 34.4 Défaut 3 — la connexion révélait l'existence d'un compte

Un compte inconnu était refusé immédiatement ; un compte connu passait par bcrypt. L'écart
se mesure au chronomètre, depuis le réseau :

| Compte visé | Médiane sur 5 tentatives |
|---|---|
| `compte_inexistant` | **4 ms** |
| `client` | **172 ms** |

Un facteur 40. Il permettait de dresser la liste des comptes sans jamais deviner un mot de
passe, et **annulait tout le soin pris en section 30.4** à ne rien révéler sur la page de
réinitialisation : ce que cette page cachait, la page de connexion le disait.

**Correction.** Une empreinte de référence est calculée au démarrage, et
`verifier_a_temps_constant` la vérifie quand le compte n'existe pas. Le résultat est
toujours faux, mais le temps passé est le même.

| Compte visé | Après correction |
|---|---|
| `compte_inexistant` | 173 ms |
| `client` | 178 ms |

### 34.5 Défaut 4 — le double-submit CSRF acceptait une valeur inventée

`validate_csrf` comparait le cookie et l'en-tête sans rien vérifier de la valeur elle-même.
C'est la faiblesse connue du motif : **qui peut écrire le cookie choisit la même valeur des
deux côtés**, et la paire est acceptée. Un sous-domaine compromis ou un intermédiaire sur
une liaison en clair suffit — `SameSite=strict` gêne la lecture, pas l'écriture.

**Correction.** Le jeton est désormais signé : `graine.HMAC-SHA256(clé, graine)`.
`csrf_token_valide` rejette toute valeur dont la signature n'a pas été émise par ce
serveur. Le front n'a rien à changer, il recopie le jeton tel qu'il le reçoit.

```
paire cookie = en-tête mais non signée -> 403 CSRF token missing or invalid
```

### 34.6 Défaut 5 — le registre de limitation de débit n'était jamais purgé

`purge_security_stores` vidait les tentatives, les jetons révoqués et les sessions, mais
pas `_rate_store` : une entrée par adresse et par compte vus depuis le démarrage y restait,
même sans aucune requête récente. Sans conséquence de sécurité, mais c'est une fuite de
mémoire proportionnelle au nombre de visiteurs distincts. La purge retire les clés dont
l'horodatage le plus récent sort de la fenêtre glissante.

### 34.7 Vérification

`tests/test_durcissement_jetons.py` — **18 tests**, dont 14 sans service et 4 portant
l'application en mémoire par `TestClient`, ce qui les rend indépendants du redémarrage de
l'API. Les tests travaillent sur un **registre factice** substitué par `monkeypatch` :
aucun compte réel n'est modifié.

| Défaut | Tests |
|---|---|
| Longueur du mot de passe | 4 (octets vs caractères, refus clair) |
| Chronométrage | 3 (écart, résultat, justesse préservée) |
| CSRF signé | 6 (émis, forgé ×4, altéré) |
| Purge du débit | 1 |
| Bout en bout | 4 (500 corrigé, CSRF forgé, compte désactivé, rôle annoncé) |

Les huit tests du cinquième défaut ont été retirés avec le mécanisme qu'ils éprouvaient
(34.2) ; les quatre tests de comportement de la section 27.2 les remplacent.

**Un test existant décrivait l'implémentation, non le comportement.**
`test_le_renouvellement_verifie_l_activite_du_compte` lisait le *texte source* de
`refresh_tokens` à la recherche de la chaîne `'not user.get("active")'`. Déplacer ce
contrôle le faisait échouer alors même que la protection se renforçait. Le second
contributeur l'a supprimé au profit de quatre tests de comportement (section 27.2) ; c'est
la bonne réponse, et elle rappelle qu'un test qui lit du code plutôt que de l'exécuter
mesure la forme et non l'effet.

Comme en section 33.4, les deux tests qui provoquent un refus de connexion alimentent le
compteur anti-force brute partagé via `data/security.db` — ici sous l'adresse `testclient`.
Sans remise à zéro, quelques exécutions suffisaient à les faire échouer eux-mêmes en 429 ;
la remise a lieu avant et après chaque test, et la suite a été lancée trois fois de suite
pour le vérifier.

| Exécution | Résultat |
|---|---|
| `test_durcissement_jetons.py` seul, deux fois de suite | 28 réussis |
| Suite complète, trois fois de suite | **296 réussis** (contre 268), résultat identique |

Les 3 échecs et 40 erreurs restants sont ceux de la section 29.4 : 41 « connexion analyst
refusee : 429 » et 2 « mot de passe de .env different ».

> **L'API doit être redémarrée** pour que ces correctifs prennent effet : le processus en
> cours porte encore l'ancien code, et le jeton CSRF signé n'est pas reconnu par lui.

### 34.8 Techniques suggérées, non mises en œuvre

Classées par rapport entre le gain et le coût.

| # | Technique | Ce qu'elle apporte ici |
|---|---|---|
| 1 | **Détection de rejeu d'un jeton de rafraîchissement** | La rotation révoque l'ancien jeton, mais un rejeu échoue sans rien déclencher. Un vol se reconnaît pourtant à ce rejeu : la bonne réponse est de révoquer *toute la famille* de jetons issue de la même connexion, pas seulement celui-ci. Peu de code, et c'est le signal de compromission le plus fiable dont dispose un système à jetons. |
| 2 | **Préfixe `__Host-` sur le cookie CSRF** | Interdit au navigateur qu'un sous-domaine pose ce cookie — la voie d'attaque que la signature (32.5) rend inoffensive mais n'empêche pas. Exige `Secure` et `Path=/`, donc applicable seulement derrière TLS : à poser en même temps que la terminaison TLS de production. |
| 3 | **Second facteur (TOTP) sur les comptes internes** | `admin`, `responsable` et `analyst` donnent accès aux données nominatives de tous les clients. Un mot de passe seul y est peu proportionné, alors que le client, lui, ne voit que son propre compte. |
| 4 | **Argon2id à la place de bcrypt** | Supprime la limite des 72 octets à l'origine du défaut 2, et resiste mieux au calcul sur carte graphique. `passlib` le gère ; la migration peut être progressive, `deprecated="auto"` réhachant à la connexion suivante. |
| 5 | **Verrou progressif au lieu d'un palier** | Cinq tentatives puis quinze minutes fermes se retourne contre l'utilisateur légitime (c'est la panne de la section 30.5) sans gêner une attaque distribuée. Un délai qui double à chaque échec freine le script et reste indolore pour qui se trompe deux fois. |
| 6 | **Ancrage externe du journal d'audit** | Le chaînage par empreinte détecte déjà une altération ponctuelle, mais celui qui tient la base peut réécrire toute la chaîne. Publier chaque jour la dernière empreinte ailleurs rend cette réécriture détectable. |
| 7 | **Signature asymétrique (EdDSA) et identifiant de clé** | HS256 impose la même clé pour signer et vérifier : tout service qui vérifie peut aussi forger. Un `kid` dans l'en-tête permettrait en outre de changer de clé sans invalider les jetons en circulation. |
| 8 | **CSP par `nonce` plutôt que `'unsafe-inline'`** | La CSP autorise encore les styles en ligne, nécessaires à Streamlit. Un `nonce` par réponse rendrait la directive stricte sans casser le rendu. |

Deux constats mineurs relevés et laissés en l'état, faute d'impact démontrable :
`cle_de_debit` décode le jeton sans vérifier son échéance, de sorte qu'un jeton périmé
consomme encore le quota de son titulaire ; et `validate_session` enregistre l'adresse IP
sans la comparer, seul l'agent utilisateur étant confronté — un choix défendable, une
adresse changeant légitimement en cours de session.

---

## 35. La confirmation de réinitialisation n'avait jamais abouti

### 35.1 Le symptôme, et pourquoi il désignait la mauvaise cause

À l'usage, la confirmation du code affichait :

> Le serveur ne repond pas (http://localhost:8010). Verifiez que l'API est demarree.

Or l'API répondait : `GET /health` rendait 200, et un seul processus tenait le port 8010.
Le message est celui ajouté en section 32.4 pour remplacer « Failed to fetch » ; il décrit
fidèlement ce que voit le navigateur — `fetch` a échoué sans réponse HTTP — mais désigne
une cause qui n'était pas la bonne. Le journal de l'API donnait la vraie :

```
File "src/api/reset_mdp.py", line 194, in confirmer
    self._registre.set_password_hash(username, self._hacher(nouveau_mdp))
AttributeError: 'RegistreUtilisateurs' object has no attribute 'set_password_hash'
```

`POST /api/auth/reset/confirm` tombait en 500, l'exception remontait à travers
`BaseHTTPMiddleware` et la connexion était réinitialisée — d'où un `fetch` en échec plutôt
qu'une réponse 500 lisible. C'est le même enchaînement que le défaut de la section 34.3 :
une erreur serveur sur cette pile d'intergiciels ne se présente pas comme une erreur
serveur, mais comme une absence de serveur.

### 35.2 La cause

`RegistreUtilisateurs` est une façade **en lecture seule**, et son docstring le dit :

> Les modifications passent en revanche par les fonctions dédiées de `security.py`, afin
> qu'elles soient persistées et tracées.

Elle n'expose que `get`, `items`, `keys` et `values`. Le service de réinitialisation, lui,
écrivait directement dans le registre. **La confirmation n'a donc jamais fonctionné** : la
procédure savait émettre un code, le faire expirer, compter les essais, refuser un mauvais
code et ne rien révéler sur l'existence d'un compte — mais elle n'a jamais changé un seul
mot de passe. La fonctionnalité documentée en section 30 était complète partout sauf à son
dernier geste.

### 35.3 Pourquoi quarante-deux tests ne l'ont pas vu

C'est la leçon de ce défaut, et elle vaut plus que le défaut lui-même.

**1. Le double de test était plus complaisant que l'objet réel.** `RegistreFactice` portait
une méthode `set_password_hash` que `RegistreUtilisateurs` n'a pas. Les vingt-huit tests
unitaires passaient donc sur un registre qui acceptait l'écriture, contre un registre réel
qui la refuse. Un double doit refléter la *surface* de ce qu'il remplace, pas celle dont le
code appelant aurait besoin — sans quoi il ne valide plus l'intégration, il la masque.

**2. Le seul chemin jamais éprouvé était celui qui était cassé.** Les quatorze tests HTTP
s'arrêtaient volontairement avant une confirmation réussie, pour ne pas changer le mot de
passe du compte `client` de démonstration. Cette prudence se défendait, mais elle laissait
hors d'épreuve la dernière étape — et c'était la seule qui comptait. La réserve se lève
sans risque avec un **compte client jetable**, créé puis supprimé par le test : le même
procédé que la fixture `compte_temporaire` de la section 27.2.

### 35.4 La correction

Le service reçoit désormais un écrivain injecté plutôt que d'écrire dans le registre :

```python
_reset = ServiceReinitialisation(registre=_USERS, enregistrer=set_user_password)
```

`set_user_password` hache le mot de passe, l'enregistre, **révoque les jetons du compte et
ferme ses sessions** (section 27.2). Une réinitialisation par code a donc exactement les
mêmes effets qu'une réinitialisation faite depuis l'écran Supervision — ce qui est la
propriété qu'on veut, et que l'écriture directe dans le registre n'aurait pas eue : elle
aurait contourné le hachage, la trace et la fermeture des sessions.

Le paramètre `hacher` disparaît, devenu inutile, et `enregistrer` rendant un booléen, un
compte supprimé entre la demande et la confirmation donne un refus propre au lieu d'une
exception.

### 35.5 Vérification

Trois tests ajoutés à `tests/test_reset_mdp.py`, qui passe de 42 à **45** :

| Test | Ce qu'il tient |
|---|---|
| `test_le_service_de_lapi_ecrit_sans_toucher_au_registre` | Le service réellement instancié par l'API aboutit, sur un compte client jetable |
| `test_la_facade_du_registre_n_a_aucune_methode_d_ecriture` | `RegistreUtilisateurs` n'expose que `get`, `items`, `keys`, `values` |
| `test_un_compte_disparu_entre_les_deux_etapes_ne_consomme_pas_le_code` | Un échec d'écriture est un refus, pas une exception |

Le double a perdu sa méthode d'écriture, pour refléter la façade réelle.

**Épreuve par mutation.** En rétablissant l'écriture directe dans le registre, **7 tests
passent au rouge** — contre **zéro** auparavant.

**Parcours rejoué contre l'API**, sur un compte client jetable :

| Étape | Résultat |
|---|---|
| `POST /api/auth/reset/request` | 200 |
| Code lu dans le terminal | `960809` |
| `POST /api/auth/reset/confirm` | 200 — « Mot de passe change. » |
| `POST /api/auth/login` avec le nouveau mot de passe | **200** |
| Rejeu du même code | 400 — « aucun code en attente » |

### 35.6 La procédure a ensuite servi pour de bon, et a désynchronisé `.env`

Après correction, la réinitialisation a été refaite depuis le navigateur, et le journal
d'audit en porte la trace :

```
reset_confirme | acteur=client | ip=::1 | {"accepte": true, "motif": "mot de passe change"}
```

C'est la première réussite de cette procédure depuis son écriture — et la meilleure preuve
qu'elle fonctionne. Elle a aussi produit, immédiatement, l'effet de bord annoncé en
section 29.4 : le mot de passe du compte `client` ne correspond plus à
`FRAUDSCORE_PWD_CLIENT`. Deux comptes de démonstration sur quatre divergent désormais de
`.env`.

| Compte | `.env` ouvre-t-il le compte ? | Cause |
|---|---|---|
| `mohamed` (admin) | oui | — |
| `responsable` | oui | — |
| `analyst` | **non** | réinitialisation depuis Supervision (section 29.4) |
| `client` | **non** | réinitialisation par code, ci-dessus |

**Ce n'est pas un défaut de la procédure** : changer un mot de passe doit changer le mot de
passe. C'est un défaut de la **procédure de démonstration**, qui lit ses identifiants dans
`.env` sans que rien ne tienne les deux en accord. Les deux écrans affichent désormais
l'avertissement, mais un avertissement n'est pas un mécanisme.

Un test de plus est passé au rouge, et son message désignait la mauvaise cause : il
annonçait « la connexion est verrouillée par des refus de réinitialisation » alors que la
réponse était 401 et non 429. Il distingue maintenant les deux et nomme le remède — même
correction que pour `test_comptes_par_defaut` en section 29.4. Un test qui échoue doit dire
quoi faire, surtout quand la cause est extérieure au code.

**Les deux sorties possibles**, au choix : remettre le mot de passe du compte depuis l'écran
Supervision à la valeur de `.env`, ou reporter dans `.env` celui qui vient d'être choisi. La
seconde suppose qu'on s'en souvienne ; la première ne suppose rien, et c'est pourquoi
l'écran Supervision reste la voie recommandée pour les comptes de démonstration.

### 35.7 Ce qu'il resterait à faire

Le message d'erreur du front reste à nuancer. Il affirme que le serveur ne répond pas, alors
qu'un `fetch` en échec peut aussi venir d'une erreur serveur qui réinitialise la connexion —
c'est le cas ici, et c'était déjà le cas pour le mot de passe de 73 octets (section 34.3).
Distinguer les deux demanderait de ne plus laisser une exception traverser
`BaseHTTPMiddleware` : un gestionnaire d'exception global rendrait un 500 en JSON, que le
front pourrait présenter comme une erreur du serveur plutôt que comme son absence. Tant que
ce n'est pas fait, le premier réflexe devant ce message doit être de **lire le journal de
l'API**, et non de vérifier qu'elle est démarrée.

---

## 36. La suite de tests ne dépend plus d'un serveur lancé

### 36.1 Un quart de la suite était inerte, sans que rien ne le signale

Le constat est venu d'un hasard : l'API s'était arrêtée d'elle-même entre deux séances, et
la suite est passée de 301 réussis à **262 réussis et 87 ignorés — sans un seul échec**.

C'est la pire forme de défaut dans une suite de tests : elle ne ment pas, elle se tait.
`pytest -q` affiche une ligne verte, et il faut lire le décompte pour voir que **25 % des
tests n'ont rien vérifié**. En intégration continue, où aucun service n'est démarré, c'était
l'état permanent : le workflow `tests` était vert en prouvant un quart de moins qu'il n'y
paraissait.

Deux conséquences se sont par ailleurs matérialisées pendant ces séances :

1. **Le serveur pouvait porter un autre code que les sources.** C'est arrivé deux fois : un
   correctif était « vérifié » contre un processus démarré avant lui. Il a fallu lancer une
   seconde API sur le port 8011 pour éprouver le code réel.
2. **La suite dépendait de `.env`.** Quarante-cinq tests se connectaient en `analyst` ; une
   réinitialisation faite depuis l'interface désynchronisait le mot de passe, et ces
   quarante-cinq tests tombaient en 429, le verrou anti-force brute s'ajoutant à l'échec
   initial (sections 29.4 et 35.6). Un détail étranger au code testé rougissait un sixième
   de la suite.

### 36.2 La correction : porter l'application en mémoire

`TestClient` exécute l'application dans le processus de test, sans ouvrir de socket. Le
procédé était déjà employé dans `test_durcissement_jetons.py` (section 34.7) ; il a suffi de
le remonter dans **la fixture `api` de `conftest.py`**, que quatre fichiers partagent. Les
corps de test n'ont pas bougé : la fixture rend un objet de même surface.

```python
with TestClient(app, base_url="http://localhost") as http:
    yield _Client(http, prefixe="")
```

Le gestionnaire de contexte déclenche le cycle de vie — base et modèle — sans quoi `/alerts`
et `/stats` répondraient 500.

**Deux fixtures, parce que deux besoins.** `TestClient` n'ouvre aucune socket : il ne peut
donc pas éprouver ce qui tient au transport — préflight CORS réel, résolution IPv4/IPv6, API
effectivement joignable. Ces tests-là gardent un vrai serveur, via une fixture `api_http`
qui conserve l'ancien comportement et s'ignore si rien n'écoute. La frontière est explicite
plutôt que subie.

### 36.3 Ne plus faire dépendre l'autorisation de l'authentification

Les tests d'autorisation vérifient *qui a le droit de quoi*, pas la vérification d'un mot de
passe. Les faire passer par une connexion réelle les rendait solidaires de `.env`.

La fixture rend désormais un jeton forgé directement :

```python
def jeton(self, user: str) -> str:
    compte = _USERS.get(user)
    return create_access_token(user, compte["role"])
```

Ce n'est pas un contournement. Depuis la section 27.2, **le rôle est relu dans le registre à
chaque requête** : un jeton forgé ici vaut exactement celui qu'une connexion rendrait, et
tout ce que le jeton prétend par ailleurs est ignoré.

Les quelques tests qui éprouvent réellement l'authentification — jeton invalidé après
déconnexion, rafraîchissement non rejouable, connexion et déconnexion tracées, échec tracé
avec son motif — passent sur un **compte jetable** créé par la session avec un mot de passe
qu'elle tire elle-même, et détruit ensuite. Même procédé pour le test qui vérifiait que les
refus de réinitialisation ne verrouillent pas la connexion.

### 36.4 Résultats

| | Avant | Après |
|---|---|---|
| **Sans serveur** (l'état de l'intégration continue) | 262 réussis, **87 ignorés**, 1 échec | **328 réussis**, 21 ignorés, 1 échec |
| **Avec le serveur** | 301 réussis, 5 échecs, **44 erreurs** | **349 réussis, 1 échec, 0 ignoré** |

**66 tests** sont passés d'ignorés en silence à réellement exécutés, et le résultat est
stable d'une exécution à l'autre. Les 21 ignorés restants sans serveur sont les seuls tests
de transport, qui en ont légitimement besoin.

L'unique échec est `test_comptes_par_defaut`, dont c'est précisément le rôle : il compare
`.env` au registre et signale la divergence des comptes `analyst` et `client`. Il doit
rester rouge tant qu'elle dure — c'est le seul test de la suite que `.env` concerne encore.

### 36.5 Trois pièges rencontrés, et ce qu'ils apprennent

- **`TestClient` se présente sous l'adresse `testclient`.** Les compteurs anti-force brute
  et anti-réinitialisation sont indexés par adresse et persistés dans `data/security.db` :
  les fixtures qui les remettent à zéro ne connaissaient que `127.0.0.1` et `::1`, de sorte
  que les tests de réinitialisation répondaient 429 dès leur première exécution réelle. Un
  compteur partagé entre les tests et l'application doit être remis à zéro pour **toutes**
  les adresses que l'un comme l'autre peuvent présenter.
- **Python 3.9 évalue les annotations à la définition.** `str | None` dans la signature
  d'une méthode faisait échouer la collecte entière avec `TypeError: unsupported operand
  type(s) for |`. `from __future__ import annotations` suffit, mais l'erreur ne désigne pas
  sa cause.
- **Des tests jusque-là ignorés ne sont pas des tests qui passent.** Les douze tests HTTP de
  `test_reset_mdp.py` ont échoué à leur première exécution véritable. Ils n'étaient pas
  cassés par la migration : ils n'avaient simplement jamais tourné. C'est la même leçon
  qu'en section 35.3 — un chemin non éprouvé n'est pas un chemin qui fonctionne.

---

## 37. Une erreur serveur se présente enfin comme une erreur serveur

### 37.1 La même méprise, deux fois

Deux défauts sans rapport ont été diagnostiqués à côté cette semaine, et pour la même
raison : tous deux se présentaient comme une panne de réseau.

| Défaut | Ce que le front affichait |
|---|---|
| Mot de passe de plus de 72 octets (34.3) | « Le serveur ne repond pas » |
| Confirmation de réinitialisation (35.1) | « Le serveur ne repond pas » |

Dans les deux cas l'exception traversait `BaseHTTPMiddleware`, la connexion était
réinitialisée, `fetch` échouait sans réponse HTTP — et le message de la section 32.4, exact
sur le symptôme, désignait une cause fausse. Le temps perdu l'a été à vérifier que l'API
était démarrée, alors qu'elle répondait et venait d'échouer.

Un message d'erreur qui désigne la mauvaise cause coûte plus cher qu'un message vague.

### 37.2 Le gestionnaire

```python
@app.exception_handler(Exception)
async def erreur_non_prevue(request: Request, exc: Exception) -> JSONResponse:
```

Il journalise la trace complète, consigne l'incident à l'audit (`erreur_serveur`) et rend un
500 en JSON. Le corps ne dit **rien** de l'erreur — ni type, ni trace, ni message, qui
n'apprendraient qu'à un attaquant — mais porte l'identifiant de requête, qui permet de
retrouver la trace dans le journal. Le client obtient de quoi signaler l'incident, et rien
de plus.

### 37.3 Deux en-têtes qu'il a fallu reposer à la main

Un piège, découvert en vérifiant plutôt qu'en relisant : ce gestionnaire est installé dans
`ServerErrorMiddleware`, qui **enveloppe toute la pile**. Sa réponse ne repasse donc par
aucun de nos intergiciels, et n'héritait ni des en-têtes de sécurité ni de CORS.

Le second manque était le plus grave. Sans `Access-Control-Allow-Origin`, le navigateur
masque le 500 derrière une erreur CORS trompeuse : **le défaut de la section 13 serait
réapparu à l'endroit même censé le rendre lisible.** La correction aurait remplacé un
message faux par un autre.

Les deux sont donc reposés dans le gestionnaire, l'origine n'étant renvoyée que si elle
figure dans `ALLOWED_ORIGINS`.

### 37.4 Vérification

`tests/test_erreurs_serveur.py` — **15 tests**, sur une route qui échoue délibérément :
le 500 est bien rendu, le corps est du JSON exploitable, il ne révèle ni le message ni le
type ni la trace, l'identifiant de requête relie la réponse à l'audit, les huit en-têtes de
sécurité sont présents, et l'en-tête CORS n'est renvoyé qu'à une origine connue.

**Épreuve par mutation.** En neutralisant le décorateur, **12 tests sur 15** passent au
rouge.

### 37.5 Un piège de partage d'application

Le premier jet de ces tests ouvrait son client avec un gestionnaire de contexte, comme la
fixture `api` (section 36.2). Or `app` est partagée par toute la session de test : la
**fermeture d'un second cycle de vie** remet `_db` et `_service` à `None`, et cinq tests
d'autres modules tombaient ensuite en erreur — en passant parfaitement lorsqu'on exécutait
leur fichier seul.

La règle qui s'en dégage : **un seul cycle de vie par session**. Les tests qui n'ont besoin
ni de la base ni du modèle construisent leur `TestClient` sans gestionnaire de contexte.

### 37.6 Fidélité des doubles de test, en garde-fou

La leçon de la section 35.3 est désormais tenue par un test plutôt que par la vigilance.
`tests/test_hardening.py` vérifie, pour chaque double de `RegistreUtilisateurs`, que sa
surface publique n'offre **rien que l'objet réel n'ait pas** :

```python
en_trop = surface - reelle
assert not en_trop
```

Un double doit refléter la surface de ce qu'il remplace, et non celle dont le code appelant
aurait besoin : sinon il ne valide plus l'intégration, il la masque. Le défaut de la
section 35 tenait entièrement à cet écart.

### 37.7 État de la suite

| | Résultat |
|---|---|
| Sans serveur | 343 réussis, 21 ignorés, 1 échec |
| Avec le serveur | 364 réussis, 1 échec, 0 ignoré |

L'unique échec reste `test_comptes_par_defaut`, qui signale la divergence de `.env`
(sections 29.4 et 35.6) et doit rester rouge tant qu'elle dure.

---

## 38. `/predict` n'avait jamais rendu un score

### 38.1 Le diagnostic a changé de nature

L'intention de départ était de reconstruire le pipeline de variables de graphe :
`graph_features.parquet` ne contient pas de colonne `nameOrig`, et le service joignait
dessus. La reconstruction s'est révélée inutile. **Les artefacts sont corrects et les
fonctions de jointure existent déjà** — `merge_graph_features` et
`merge_node2vec_features`, dans `src/graph/`, utilisées par le script d'entraînement comme
par celui qui reconstruit l'échantillon du tableau de bord.

`src/api/fraud_service.py` ne les appelait pas. Il refaisait la fusion à la main, et la
refaisait faux :

```python
featured = featured.merge(self.graph_features, on="nameOrig", how="left")
```

Les deux tables sont indexées par `account`, pas par `nameOrig` : `KeyError`, donc 500, donc
« Le serveur ne repond pas » au front. Le défaut n'était pas dans le pipeline mais dans sa
duplication.

Et une jointure unique n'aurait pas suffi. Le modèle attend chaque variable **deux fois**,
une fois par l'émetteur et une fois par le destinataire : `orig_pagerank` et
`dest_pagerank`, `orig_n2v_0` à `dest_n2v_15`. C'est précisément ce que font les fonctions
de `src/graph/`.

### 38.2 Quatre défauts, dont trois cachés derrière le premier

| | Défaut | Conséquence |
|---|---|---|
| 1 | Fusion refaite à la main, `on="nameOrig"` | `KeyError` → 500 |
| 2 | Plongements Node2Vec jamais chargés | 32 des 59 variables à zéro |
| 3 | Colonnes manquantes **retirées** au lieu d'être posées à zéro | matrice décalée, score faux et plausible |
| 4 | Tables de fréquence jamais persistées | 4 variables à zéro |

Le défaut n° 3 est le plus insidieux :

```python
cols = [c for c in self.feature_names if c in featured.columns]
```

Retirer une colonne décale toutes les suivantes. Le modèle reçoit alors `dest_pagerank` à
la place de `orig_betweenness`, rend un score parfaitement plausible, et **rien ne le
signale**. Le code qui reconstruit l'échantillon du tableau de bord, lui, posait bien les
absentes à zéro en gardant l'ordre : la bonne version existait à vingt lignes de là.

### 38.3 Pourquoi 42 tests ne l'avaient pas vu

Pour la même raison qu'à la section 35 : le seul chemin qui exerçait le scoring
l'esquivait. L'amorcage de la démonstration lit `dashboard_sample.parquet`, dont les scores
sont **déjà calculés** :

```python
scored = _service.score_transactions(df) if "ml_score" not in df.columns else df
```

La colonne est présente, donc la branche n'est jamais prise. Le modèle était chargé, l'API
répondait, le tableau de bord affichait 296 alertes — et aucune ligne de scoring ne
s'exécutait.

### 38.4 Ce que l'absence des tables de fréquence coûtait, mesuré

Quatre variables — `orig_tx_count`, `orig_avg_amount`, `dest_tx_count`, `dest_avg_amount` —
comptent les opérations par compte sur la période d'entraînement.
`src/retrain_without_leak.py` les calcule puis les jette : l'API n'avait aucun moyen de les
reconstituer.

L'échantillon du tableau de bord porte les scores calculés à l'entraînement, ce qui donne
une référence. Sur ses 5000 lignes :

| Tables de fréquence | Écart moyen | Écart max | Verdicts qui basculent |
|---|---|---|---|
| Absentes (état constaté) | 0,0456 | **0,9919** | **114 / 5000** |
| Complètes | 0,0035 | 0,3508 | 12 / 5000 |
| Élaguées (retenu) | 0,0036 | 0,5249 | 12 / 5000 |

Un écart maximal de 0,99 : le score pouvait être l'exact inverse du bon.

**Les tables sont reproductibles sans réentraîner.** Le découpage est temporel — étapes 1 à
490 — et non aléatoire : `src/build_frequency_maps.py` relit le jeu brut et recalcule
exactement la même population. Confirmation : le découpage rend 196 601 lignes de test, et
`best_model.json` totalise `tp + fp + fn + tn = 1488 + 80 + 660 + 194373 = 196 601`.

**Élagage.** Seuls les comptes vus plus d'une fois sont conservés ; pour les autres,
`apply_frequency_features` retombe sur un compte à 1 et une moyenne égale au montant
présenté, ce qui est déjà la valeur juste d'un compte inconnu. Le tableau ci-dessus montre
que l'écart est nul. Le gain est considérable : 6 036 138 comptes émetteurs ramenés à
**8 419**, 2 580 756 destinataires à 436 509.

Un détail d'implémentation valait d'être corrigé : l'index hérite du type `category` de
`nameOrig` et traîne ses six millions de modalités, soit 47 Mo pour 8 419 lignes. Converti
en chaînes, le fichier tombe à 0,14 Mo.

### 38.5 Le résidu de 12 lignes s'explique entièrement

Avec les tables, 12 verdicts sur 5000 s'écartaient encore de la référence. En recalculant
les tables sur **tout** le jeu — ce que fait `src/rebuild_dashboard_sample.py` à sa ligne
71 — la reproduction devient **exacte : 0 désaccord sur 5000, écart maximal 0,0000**.

Le résidu venait donc entièrement de là, et il désigne une inconsistance méthodologique du
script d'échantillonnage, non du service : compter les opérations sur la période de test
revient à y regarder pour scorer. **L'API conserve les tables d'entraînement**, qui sont
celles que le modèle a vues. Les scores stockés dans l'échantillon sont, eux, très
légèrement optimistes.

### 38.6 Le gestionnaire d'exception a payé le jour même

Une fois la fusion corrigée, `/predict` a rendu non pas un score mais ceci :

```json
{"detail": "Erreur interne du serveur. L'incident est journalise.",
 "request_id": "7b7a12c42cc08a50b3a54a84"}
```

C'est la section 37 à l'œuvre : un 500 lisible au lieu d'une connexion coupée, et un
identifiant pour retrouver la trace. Le défaut suivant est apparu immédiatement au lieu de
se déguiser une troisième fois en panne de réseau.

`get_alerts` lisait `tx["timestamp"]`, colonne qu'une requête de prédiction ne porte pas :
elle décrit une opération par son `step`, l'heure simulée. L'horodatage s'en déduit, suivant
la convention du script d'entraînement.

### 38.7 Deux comportements de démonstration qui fuyaient en production

En réparant ce chemin, deux défauts de fond sont apparus dans `get_alerts`, tous deux nés
de la confusion entre peupler une démonstration et enregistrer une vraie alerte.

**Les identifiants entraient en collision.** Ils étaient toujours `ALT-1000`, `ALT-1001`...
Or l'amorcage occupe déjà ces numéros, et `insert_alerts` écrit en `INSERT OR IGNORE` :
toute alerte prédite était **perdue en silence**. L'appelant fournit désormais un préfixe
horodaté.

**Les statuts et les analystes étaient tirés au sort.** Acceptable pour meubler un tableau
de bord crédible ; appliqué à une prédiction réelle, cela inventait un dossier déjà
instruit — parfois `CONFIRME` — et l'attribuait à un analyste au hasard. Une alerte prédite
naît désormais `EN_ATTENTE` et sans analyste. Le paramètre `amorcage` nomme la distinction
plutôt que de la laisser implicite.

### 38.8 Vérification

Bout en bout, sur une transaction connue du graphe et une transaction anodine :

```
200  C1013293880 → 0,9959  ELEVE
     C999999999 → 0,0001  FAIBLE
ALT-P20261227173942080345-1 | EN_ATTENTE | analyste : aucun | 2024-01-01 01:00:00
```

`tests/test_scoring.py` — **18 tests** : la jointure des deux côtés vérifiée par égalité
avec la table plutôt que par « non nul » (un `in_degree` de 0 est la valeur juste d'un
compte qui n'émet que) ; les plongements distincts de part et d'autre ; un compte inconnu
reçoit zéro sans erreur ; l'ordre des colonnes préservé même en retirant deux variables ;
le scoring discrimine ; la reproduction de l'échantillon ; l'horodatage déduit du `step` ;
l'alerte prédite `EN_ATTENTE` et sans collision ; `/predict` bout en bout.

**Épreuve par mutation.** Chacun des quatre défauts est attrapé :

| Mutation rétablie | Tests rouges |
|---|---|
| Fusion d'origine, sans Node2Vec | 5 / 18 |
| Ne garder que les colonnes présentes | 5 / 18 |
| Tirage au sort pour toute alerte | 2 / 18 |
| Tables de fréquence ignorées | 2 / 18 |

Suite complète : **384 réussis, 1 échec** — toujours `test_comptes_par_defaut` et la
divergence de `.env`.

### 38.9 Les tables restent solidaires du modèle

`src/retrain_without_leak.py` persiste désormais les tables qu'il calcule. Sans cela, un
réentraînement laisserait en place des comptes d'opérations établis pour un autre
découpage : le service servirait des variables périmées sans que rien ne le signale, ce qui
est exactement la forme de panne que cette section documente.

---

## 39. Un schéma d'architecture, et ce qu'il a fallu vérifier pour l'écrire

### 39.1 Ce qui a été ajouté

Le README ne portait qu'un schéma de quatre lignes. Il en porte désormais trois, en
Mermaid — rendu nativement par GitHub, donc lisible sans image à maintenir :

1. **Composants et flux de données** : les deux interfaces, la pile de l'API, les deux bases
   SQLite, les artefacts, et la chaîne d'entraînement hors ligne qui les produit.
2. **Le passage de React à Streamlit** : un diagramme de séquence du jeton de remise à usage
   unique, qui est la pièce la moins évidente du dispositif.
3. **La pile d'intergiciels dans son ordre**, en ASCII, avec le chemin aller et retour.

S'y ajoutent le tableau des quatre rôles et l'invariant central : le dashboard ne lit ni
base, ni parquet, ni modèle.

### 39.2 Deux affirmations fausses, attrapées en vérifiant

Un schéma d'architecture se rédige de mémoire et c'est là son danger : il décrit alors
l'intention, pas le code. Deux énoncés du premier jet étaient faux.

**« Limitation de débit par IP et par compte. »** `RateLimitMiddleware` ne compte que par
adresse. Le verrouillage par compte existe bien, mais il vit dans le gestionnaire de
connexion, pas dans la pile. Les confondre aurait laissé croire que changer d'adresse ne
contourne rien, alors que c'est précisément la raison pour laquelle le second mécanisme
existe.

**« L'analyste voit les alertes de son portefeuille. »** Faux : `ROLES_ANALYSE` donne à
l'analyste le même périmètre de données qu'au responsable. Ce qui les sépare est l'écran de
pilotage et le droit de réaffecter un dossier. Un lecteur du README aurait déduit un
cloisonnement par portefeuille qui n'est pas implémenté.

Les deux ont été corrigées contre `src/api/main.py` et `src/api/authz.py`.

### 39.3 Vérification du rendu

Un diagramme que GitHub refuse d'afficher est un défaut visible. Les deux blocs Mermaid ont
donc été passés à l'analyseur de Mermaid lui-même, et non relus à l'œil :

```
bloc 1 : analyse OK      (flowchart TB)
bloc 2 : analyse OK      (sequenceDiagram)
```

Les balises `<i>` et `<b>` du premier jet ont par ailleurs été retirées : seul `<br/>` est
garanti dans un libellé Mermaid.

---

## 40. `--host ::` ne rendait l'API joignable qu'en IPv6

### 40.1 Une question a suffi à rouvrir le dossier

La section 32 tenait le défaut « Failed to fetch » pour résolu : Vite n'écoute qu'en IPv6,
`localhost` se résout d'abord en `::1`, et `uvicorn --host ::` met l'API sur la même famille
que la page. C'est exact, et vérifié de nouveau. Mais en le re-vérifiant sur les services en
marche, un fait est apparu qui n'avait jamais été mesuré :

```
http://localhost:8010/health   HTTP 200
http://127.0.0.1:8010/health   HTTP 000   connexion refusée
```

**`--host ::` ne rend pas l'API bi-pile, mais IPv6 seulement.** La section 32 avait corrigé
un sens et laissé l'autre fermé, sans le dire, parce que personne n'avait essayé l'adresse
IPv4.

### 40.2 La cause, cherchée et non supposée

L'explication paraissait évidente — « `::` est une adresse IPv6, donc le socket est IPv6 » —
et elle est fausse. Un socket `AF_INET6` lié à `::` est **bi-pile par défaut** sur cette
machine, ce qu'une épreuve directe confirme :

```
V6ONLY après bind : 0
[::1]      joignable
127.0.0.1  joignable
```

Le système ne demandait donc rien de tel : `net.inet6.ip6.v6only` vaut 0. La restriction
vient d'`asyncio.create_server`, qu'uvicorn appelle à la place de construire son socket, et
qui pose `IPV6_V6ONLY` sur le sien. Un grep dans uvicorn ne montre rien, puisque ce n'est
pas uvicorn qui le pose.

### 40.3 Pourquoi rien ne cassait, et pourquoi cela ne tient pas

Le serveur Vite est lui aussi IPv6 seulement : `http://127.0.0.1:5173` ne sert même pas la
page. Les deux bouts étaient cohérents **par accident**, et aucun chemin documenté ne
passait par IPv4.

Le risque est ailleurs. Sur une machine où `localhost` se résout d'abord en `127.0.0.1` — ce
qui arrive sous Windows selon la configuration — l'API eût été injoignable, et le symptôme
aurait été exactement le « Failed to fetch » de la section 32. Le défaut serait réapparu
chez le second contributeur, avec un diagnostic déjà écrit mais désignant la mauvaise moitié
du problème.

### 40.4 Le lanceur

`src/run_api.py` construit le socket lui-même plutôt que de laisser uvicorn le faire :

```python
socket.create_server(("::", port), family=socket.AF_INET6, dualstack_ipv6=True, ...)
```

Il le confie ensuite à `uvicorn.Server.run(sockets=...)`. Sur une plateforme sans socket
bi-pile, il en ouvre deux, un par famille, sur le même port. La commande du README devient
`python -m src.run_api`, et `--host ::` cesse d'être une subtilité à retenir.

### 40.5 Vérification

Sur un port libre d'abord, puis sur le port de service :

| Adresse | Avant | Après |
|---|---|---|
| `http://localhost:8010/health` | 200 | 200 |
| `http://127.0.0.1:8010/health` | **000** | **200** |
| `localhost` forcé en IPv4 (`curl -4`) | **000** | **200** |
| `localhost` forcé en IPv6 (`curl -6`) | 200 | 200 |

`tests/test_lancement_reseau.py` — **6 tests**. Ils ouvrent de vrais sockets sur un port
attribué par le système et s'y connectent par les deux familles : relire une option de
socket ne prouverait pas la joignabilité. Ils vérifient aussi que les deux familles
atteignent le **même** port — sans quoi le front et un client IPv4 ne parleraient pas au même
service — et qu'un port déjà pris échoue franchement au lancement plutôt que de livrer un
service à moitié joignable.

**Épreuve par mutation.** En remettant `dualstack_ipv6=False`, c'est-à-dire le comportement
d'uvicorn, **3 tests sur 6** passent au rouge.

### 40.6 Ce qui reste, et qui est sans remède ici

`http://[::1]:8010` répond toujours 400, et le lanceur n'y change rien : la cause est
`TrustedHostMiddleware`, qui coupe l'en-tête `Host` au premier deux-points, de sorte que
`[::1]:8010` devient `[`. Aucune entrée d'`allowed_hosts` ne peut correspondre — c'est déjà
la conclusion de la section 32.5, et elle tient. L'API se joint par son nom.

Le remède existerait : remplacer cet intergiciel par une vérification qui sait lire un hôte
IPv6 entre crochets. Le cas est assez rare pour ne pas justifier d'écrire soi-même un
contrôle de sécurité que Starlette fournit, mais c'est un arbitrage, pas une fatalité.

---

## 41. Trois corrections d'architecture, et une quatrième que la première a révélée

### 41.1 `.env` était traité comme une référence durable

La divergence de `.env` a mordu trois fois dans la même journée : `analyst` verrouillé
760 s, `client` verrouillé 880 s, et un test rouge en permanence. Ce n'était pas trois
accidents mais un seul défaut de conception.

La lecture de `src/db/user_store.py` montre que l'amorcage est correct : `.env` ne sert qu'à
**créer** un compte absent, jamais à réécrire un compte existant. Le problème est que deux
choses continuaient de traiter le fichier comme une source de vérité :

| | Ce qui s'y fiait | Conséquence |
|---|---|---|
| 1 | `conftest.login()`, par défaut `COMPTES[user]` | cinq échecs verrouillaient le compte, et la suite se punissait d'une divergence sans rapport |
| 2 | `test_comptes_par_defaut` | rouge en permanence |

**Le test rouge l'était pour un comportement correct.** Une réinitialisation faite depuis
l'interface change l'empreinte sans toucher au fichier : c'est attendu. Un test qui échoue
sur du code juste use la confiance dans toute la suite — on finit par lire « 1 failed »
comme « normal », ce qui est exactement la condition dans laquelle un vrai défaut passe
inaperçu.

### 41.2 Ce qui a remplacé l'assertion

Supprimer une assertion gênante serait une tricherie. Elle a été remplacée par ce qui doit
être vrai en toute circonstance :

- les quatre profils initiaux existent, actifs, avec leur rôle ;
- le client est rattaché à un compte, l'analyste porte son nom d'assignation ;
- **l'amorcage ne réécrit jamais un mot de passe existant.**

Ce dernier point est l'invariant qui rend `.env` inoffensif une fois les comptes créés, et
il n'était vérifié nulle part. S'il tombait, toute réinitialisation faite par un
administrateur serait annulée au redémarrage suivant de l'API, en silence.

La vérification utile pour la personne qui se connecte est devenue un diagnostic à la
demande, `python -m src.verifier_env`, qui n'affiche aucun mot de passe :

```
analyst      analyst       DIVERGE — mot de passe reinitialise depuis l'interface
client       client        DIVERGE — mot de passe reinitialise depuis l'interface
mohamed      admin         concorde
responsable  responsable   concorde
```

**Épreuve par mutation, et ce qu'elle a appris.** En remplaçant `INSERT OR IGNORE` par
`INSERT OR REPLACE`, le test reste vert. En retirant le filtre des profils manquants, il
reste vert aussi. Il ne devient rouge qu'en cassant **les deux** : la propriété est tenue par
deux garde-fous indépendants, et le test porte bien sur leur conjonction. Une mutation qui
ne casse rien n'est pas toujours un test faible ; ici elle a documenté une redondance utile.

### 41.3 Le schéma évoluait par sondage de colonnes

Deux endroits sondaient les colonnes à chaque démarrage pour décider d'un `ALTER TABLE`.
Cela fonctionne, mais rien n'enregistrait l'état d'une base : impossible de savoir si une
migration était passée, d'en enchaîner une autre sans écrire un second sondage, ou de voir
qu'une base de développement était restée en arrière. **Une colonne ajoutée par l'un des
contributeurs et absente chez l'autre ne se voit qu'au premier plantage** — c'est
précisément ce qui s'est produit avec `jetons_invalides_avant`.

`src/db/migrations.py` porte désormais la version dans `PRAGMA user_version`, un entier que
SQLite garde dans l'en-tête du fichier, sans table ni dépendance. Les migrations restent
**idempotentes** : les bases existantes sont en version 0 tout en ayant déjà reçu les
anciens `ALTER TABLE`, et rejouer un ajout de colonne échouerait. Les deux bases du projet
sont passées en version 1 sans incident.

### 41.4 Les chemins de routes étaient mélangés

`/alerts`, `/stats`, `/transactions`, `/predict`, `/model/info` d'un côté ;
`/api/auth/login`, `/api/admin/audit`, `/api/notifications/reads` de l'autre. Rien ne disait
laquelle des deux formes adopter en ajoutant une route, et les clients devaient connaître
les deux.

Les chemins canoniques sont désormais sous `/api/`, les anciens restant en alias
`include_in_schema=False` : un client déjà déployé ne casse pas. Six appels côté front et
dashboard ont été repointés. `/health` reste volontairement à la racine — une sonde de
disponibilité s'y attend.

Un test tient la convention pour les routes à venir, et **il a trouvé quelque chose dès sa
première exécution complète** : `tests/test_erreurs_serveur.py` greffe une route d'épreuve
sur l'application partagée, et celle-ci apparaissait dans la documentation publique de
l'API. Elle en est sortie.

### 41.5 Le socket bi-pile comptait la même machine deux fois

La section 40 a mis l'API sur un socket bi-pile. Un test de communication s'est alors mis à
échouer **par intermittence** : vert seul, rouge dans la suite complète, vert à la seconde
exécution. Un test vert à la seconde tentative est un test qui ment, et celui-ci disait
quelque chose.

Sur un socket bi-pile, un client IPv4 ne se présente pas en `127.0.0.1` mais en
`::ffff:127.0.0.1`. Vérifié dans le journal d'audit :

```
action login_echoue | ip vue par l API : '::ffff:127.0.0.1'
```

Deux conséquences. La première est le test intermittent : les nettoyages de compteurs
listent `("127.0.0.1", "::1")` et ne connaissaient pas la forme mappée, si bien que les
tentatives s'accumulaient jusqu'au verrou. La seconde est une **régression de sécurité
introduite par la section 40** : le verrou anti-force brute étant indexé sur l'adresse,
**la même machine comptait pour deux** et offrait dix tentatives au lieu de cinq à qui
alterne les deux familles.

`normaliser_ip` ramène toute IPv4 mappée à sa forme IPv4, en ne tronquant que la forme
pointée — `::ffff:1:2` est une adresse IPv6 ordinaire. Quatre tests sur dix-sept passent au
rouge si on la retire.

### 41.6 État de la suite

| | Avant | Après |
|---|---|---|
| Tests | 384 réussis, 1 échec permanent | **411 réussis, 0 échec** |
| Stabilité | un test intermittent | trois exécutions consécutives identiques |

C'est la première suite entièrement verte du projet. L'échec permanent n'a pas été masqué :
il portait sur un comportement correct, et ce qu'il surveillait vraiment est devenu un
diagnostic et trois assertions d'invariants.

### 41.7 Ce qui reste des suggestions

Trois propositions d'architecture n'ont pas été suivies, sciemment :

- **`_db` et `_service` en variables globales de module.** C'est la cause du défaut de la
  section 37.5. Les porter par `app.state` avec injection par `Depends` reste la bonne
  réponse ; le coût est moyen et le bénéfice invisible depuis l'interface.
- **Aucune trace du modèle ayant produit un score.** Sur une plateforme de détection de
  fraude, c'est la première question d'un auditeur. Une colonne `model_version` remplie
  depuis `best_model.json` coûterait peu.
- **`alerts.analyst` est un nom d'affichage libre**, rapproché du `analyst_name` du
  registre. Renommer un analyste orphelinise ses dossiers en silence.

Et une observation de fond qu'il vaut mieux assumer que défaire : le projet porte **deux
interfaces**, React pour l'authentification et Streamlit pour les écrans, et tout le
mécanisme de jeton de remise n'existe que pour franchir cette frontière. Un front unique le
ferait disparaître, mais c'est une réécriture sans rapport d'ampleur avec le reste, pour un
gain surtout esthétique.

---

## 42. Les trois corrections d'architecture restantes

Les trois propositions laissées ouvertes à la section 41.7 ont été traitées. Chacune a
révélé un fait que la proposition elle-même n'annonçait pas.

### 42.1 Aucune trace du modèle ayant produit un score

La table `alerts` gardait `ml_score` sans dire quel modèle l'avait produit. Sur une
plateforme de détection de fraude, c'est la première question d'un auditeur, et le projet a
déjà changé de modèle une fois — la correction de la fuite, section 15. Après ce
remplacement, plus personne ne pouvait dire quels dossiers venaient de l'ancien.

**Aucun artefact ne porte de numéro de version.** `best_model.json` contient des métriques,
pas une identité. Lire une version dans ce fichier la rendrait mensongère dès qu'un
`.joblib` serait remplacé sans mise à jour du JSON : les deux peuvent diverger. La version
est donc **calculée sur le contenu du modèle servi** :

```
XGBClassifier@55d5f6e11b4a
```

Elle change au réentraînement, et seulement là. Chaque alerte la porte, `/api/model/info`
l'expose. Un service construit sans modèle — les doubles de test — obtient la chaîne vide :
un dossier sans version est un fait constatable, un dossier portant une version inventée est
un fait faux, et il se propagerait à l'audit.

### 42.2 Le titulaire d'un dossier était un nom d'affichage

`alerts.analyst` portait « A.Benali », rapproché du `analyst_name` du registre. En lisant le
code de plus près, un point a changé la nature du problème : **cette comparaison porte une
décision d'autorisation**, celle de savoir qui peut prendre ou rendre un dossier.

Deux conséquences, vérifiées en base :

- **renommer un analyste orphelinisait ses dossiers** — le nom stocké ne correspondait plus
  à personne, et il perdait le droit d'agir sur son propre portefeuille ;
- deux analystes homonymes étaient strictement indistinguables.

Et un état de fait que le rattachement a chiffré : l'amorcage de la démonstration tire des
analystes au hasard parmi trois noms, dont **un seul a un compte**.

```
Titulaires rattaches : 76 dossier(s) ; 138 assigne(s) a un analyste
absent du registre, laisses en l'etat
```

Ces 138 dossiers n'ont pas reçu d'identifiant inventé. Leur en fabriquer un serait créer une
donnée fausse ; les traiter comme libres permettrait à un analyste de se les approprier,
alors que seul le responsable réaffecte. Ils restent donc assignés à l'affichage, et
inappropriables — ce qu'un test vérifie par l'API.

Le choix d'implémentation mérite d'être nommé : « libre » se juge sur le **nom affiché**, et
non sur l'identifiant résolu. Un dossier tenu par un analyste absent du registre résout vers
une chaîne vide ; le déclarer libre sur ce seul motif rouvrirait exactement le trou que la
correction ferme.

### 42.3 `_db` et `_service` étaient des variables globales de module

C'est la cause du défaut de la section 37.5. En migrant, un fait a reconfiguré l'analyse :
`AlertDatabase._connect()` ouvre **une connexion par appel**. La remise à `None` au shutdown
ne libérait donc rien — ni connexion, ni descripteur, ni fil d'exécution. C'était une
cérémonie sans objet, au prix d'un défaut réel.

L'état vit désormais sur `app.state`, posé par le cycle de vie, et parvient aux treize
fonctions concernées par injection : `Depends(obtenir_db)` et `Depends(obtenir_service)` pour
les huit gestionnaires, un paramètre explicite pour les cinq aides d'amorcage. Deux gains
distincts :

| | Avant | Après |
|---|---|---|
| Dépendance | implicite, invisible dans la signature | déclarée |
| Appel avant amorcage | `AttributeError` sur `None` → **500 opaque** | **503** qui nomme la cause |
| Second cycle de vie | détruisait l'état du premier | sans effet |

`/health` échappe volontairement à l'injection : une sonde de disponibilité doit répondre
200 en disant `model_loaded: false`, non refuser 503. C'est tout son objet.

### 42.4 Vérification

`tests/test_titulaire_dossier.py` (16 tests), `tests/test_etat_application.py` (7 tests) et
six tests ajoutés à `tests/test_scoring.py`.

**Épreuves par mutation.** Chacune des trois corrections est tenue :

| Mutation | Tests rouges |
|---|---|
| L'identifiant n'est plus posé à l'écriture | 1 |
| Un nom inconnu résout vers un titulaire inventé | 2 |
| L'arrêt détruit de nouveau l'état | **6 échecs et 5 erreurs** |

La dernière reproduit le défaut d'origine à l'identique, **y compris les cinq mêmes tests de
notifications** qu'à la section 37.5. Un test de régression qui retrouve précisément la
panne qu'il surveille est la meilleure preuve qu'il surveille la bonne chose.

Suite complète : **440 réussis, 0 échec**, stable sur plusieurs exécutions.

### 42.5 Ce qui reste, et qui est un arbitrage

Le projet porte **deux interfaces** — React pour l'authentification, Streamlit pour les
écrans — et tout le mécanisme de jeton de remise n'existe que pour franchir cette frontière.
Un front unique le ferait disparaître, avec ses 60 secondes, son usage unique et les tests
qui les gardent. C'est une réécriture sans rapport d'ampleur avec le reste, pour un gain
surtout esthétique, et elle n'est pas entreprise. Le choix est assumé, non subi.

---

## 43. La déconnexion laissait un onglet orphelin derrière elle

### 43.1 Le signalement

« Lors de la déconnexion, je suis redirigé vers une page qui donne un bouton vers l'accueil ;
après, il me crée une nouvelle page qui perd les ressources. »

Le diagnostic n'a demandé aucune hypothèse : la réponse est dans la documentation de
Streamlit, à l'entrée `st.link_button`.

> *When clicked, **a new tab will be opened** to the specified URL. This will create a new
> session for the user if directed within the app.*

L'écran de sortie présentait précisément un `st.link_button`. Cliquer dessus ouvrait React
dans un **nouvel onglet**, et laissait l'ancien sur le dashboard déconnecté. Se reconnecter
ensuite y ajoutait une session de plus.

### 43.2 Ce que l'onglet orphelin retenait vraiment

Il faut être exact sur l'ampleur, car le signalement parle de ressources perdues.

| | Dupliqué par l'onglet orphelin ? |
|---|---|
| Les transactions et alertes en cache | **non** — `@st.cache_data` est global au serveur, partagé entre sessions |
| La session Streamlit (WebSocket, exécuteur de script, file de messages) | **oui**, une par onglet |
| `st.session_state` | oui, mais il ne porte que dix-neuf clés scalaires |
| Les jetons d'API | **non** — `logout` les révoque avant d'oublier |

Le coût réel n'est donc pas la mémoire des données mais une session inactive par onglet
abandonné, conservée tant que l'onglet n'est pas fermé à la main — et, surtout, la confusion
de se retrouver avec deux onglets dont l'un ment sur l'état de la connexion. Du point de vue
de la sécurité, l'onglet orphelin est inoffensif : il ne porte plus aucun jeton.

### 43.3 Pourquoi un bouton, à l'origine

Le choix n'était pas arbitraire. Un commentaire du code l'expliquait : une redirection
automatique depuis un composant Streamlit est bloquée, l'iframe étant en bac à sable. C'est
exact, et le bac à sable a été relu :

```
["allow-forms", "allow-modals", "allow-popups", "allow-popups-to-escape-sandbox",
 "allow-same-origin", "allow-scripts", "allow-downloads"]
```

`allow-top-navigation` n'y figure pas : une iframe de composant ne peut pas faire naviguer
la fenêtre principale. Le raisonnement d'origine tenait. Ce qui lui manquait, c'est qu'une
troisième voie existe.

### 43.4 La troisième voie, vérifiée et non supposée

Une ancre posée par `st.markdown(unsafe_allow_html=True)` vit dans le **document
principal**, pas dans une iframe. Sans attribut `target`, elle navigue dans l'onglet
courant.

Restait une inconnue : Streamlit réécrit-il la cible des liens ? La réponse est dans son
assainisseur, et elle est conditionnelle :

```js
addHook("afterSanitizeAttributes", function (a) {
  a instanceof HTMLElement && a.hasAttribute(Pe) &&
    (a.setAttribute("target", "_blank"), ...)
})
```

avec `Pe = "data-temp-href-target"`, un marqueur interne que Streamlit ajoute à ses
**propres** liens markdown. Une ancre brute ne le porte pas : sa cible n'est pas touchée.
Le point méritait d'être lu dans le code plutôt que supposé, car tout le correctif en
dépend.

### 43.5 Vérification

`tests/test_retour_apres_deconnexion.py` — 6 tests sur le HTML rendu. Ils ne remplacent pas
un essai au navigateur, et le rapport le dit : ils tiennent la propriété vérifiée une fois
dans l'assainisseur, à savoir qu'une ancre sans `target` reste dans l'onglet. Ils vérifient
que le retour est bien une ancre, qu'elle ne porte **aucune** cible, qu'elle pointe vers le
front, que l'URL est échappée dans l'attribut, et qu'aucun `st.link_button` ne réapparaît
nulle part dans le dashboard.

Le dernier point est le garde-fou qui compte : le défaut ne venait pas d'une erreur de
raisonnement mais d'un comportement par défaut non documenté à l'endroit de l'appel. Un test
qui nomme la cause épargne de le redécouvrir.

**Épreuves par mutation.** Réintroduire `st.link_button` : 1 test rouge. Poser
`target="_blank"` sur l'ancre : 1 test rouge, celui qui porte exactement sur ce point.

Suite complète : **446 réussis, 0 échec**.


---

## 44. Le correctif précédent était incomplet : Streamlit impose `_blank`

### 44.1 Le signalement, répété

La section 43 remplaçait `st.link_button` par une ancre brute et concluait à la
vérification. L'utilisateur a répondu deux fois, en substance : *« lorsque je
clique sur se connecter, un nouvel onglet s'ouvre »*. Le défaut n'avait pas
bougé.

### 44.2 Ce que mes vérifications ne pouvaient pas voir

Les tests de la section 43 portaient sur le HTML **émis par le serveur**. Ils
étaient verts, et ils avaient raison de l'être : le document envoyé ne contient
aucun attribut `target`. J'avais aussi relu l'assainisseur de Streamlit et
conclu que les liens du markdown n'étaient pas re-ciblés.

Cette conclusion était fausse. Le raisonnement portait sur `st.html`, dont
l'assainisseur emploie le marqueur `data-temp-href-target` — un chemin de code
qui n'est pas celui de `st.markdown`. Toute la démonstration reposait sur la
lecture du mauvais composant.

Le défaut de méthode est net : une propriété qui concerne le **navigateur**
avait été vérifiée sur le **serveur**, puis étayée par une lecture de code au
lieu d'une mesure. Aucune des deux ne pouvait révéler l'erreur.

### 44.3 Un vrai clic

Un navigateur piloté a été lancé sur l'écran de sortie, pour y cliquer comme un
utilisateur. Avant correctif :

```
ancre trouvee : 1
  href   : http://localhost:5173
  target : '_blank'          <-- alors que le serveur n'en envoie aucun
onglets avant le clic : 1
>>> UN NOUVEL ONGLET S'EST OUVERT : http://localhost:5173/
onglets apres le clic : 2
  onglet 0 : http://localhost:8501/
  onglet 1 : http://localhost:5173/
l'onglet d'origine a-t-il navigue ? non
```

Le défaut était reproduit en une mesure, après deux sections de raisonnement
qui l'avaient manqué.

### 44.4 La cause

Le composant React qui rend les liens du markdown de Streamlit construit
l'ancre ainsi :

```js
const { title, children, target, rel, ...reste } = props;
return jsx("a", { href, title, target: target || "_blank",
                  rel: rel || "noopener noreferrer", ...reste });
```

`target || "_blank"` : une ancre **sans** cible reçoit `_blank`. L'absence
d'attribut, que la section 43 tenait pour la solution, est précisément le cas
que Streamlit remplace. Cela vaut pour tout lien du markdown, y compris le HTML
brut passé par `unsafe_allow_html`.

Ce même `||` donne le remède : une cible explicite est conservée telle quelle.

### 44.5 Le correctif

```python
st.markdown(
    f'<a class="redir-bouton" target="_self"'
    f' href="{escape(url_connexion, quote=True)}">'
    ...
)
```

Un attribut, `target="_self"`. Après redémarrage du serveur — le changement
touche un module importé, que le rechargement à chaud de Streamlit ne
réimporte pas — le même clic piloté donne :

```
  target : '_self'
>>> aucun nouvel onglet
onglets apres le clic : 1
  onglet 0 : http://localhost:5173/
l'onglet d'origine a-t-il navigue ? http://localhost:8501/ -> http://localhost:5173/
```

Un seul onglet, qui navigue sur place. La session Streamlit de l'onglet quitté
est libérée au lieu de survivre à la déconnexion.

### 44.6 Vérification

Les six tests de la section 43 ont été repris : celui qui exigeait *l'absence*
de cible demande maintenant `target="_self"`, et le commentaire du code, qui
invoquait le marqueur `data-temp-href-target`, a été corrigé — il décrivait un
mécanisme qui n'intervient pas ici.

Un septième test a été ajouté comme **sentinelle** : il cherche le motif
`target:<var>||"_blank"` dans le bundle de Streamlit. Si une version future
cessait d'imposer `_blank`, ce test tomberait et signalerait que `target="_self"`
est devenu superflu. Un correctif de contournement doit savoir annoncer sa
propre péremption.

Suite complète : **446 réussis, 0 échec**.

**Ce que cette section retient.** Une vérification doit porter sur la couche où
vit la propriété. Le HTML rendu par le serveur ne dit rien de ce que le
navigateur en fait, et la lecture d'un code tiers n'est une preuve que si l'on
a identifié le bon chemin de code. L'utilisateur, lui, mesurait au bon
endroit — il a fallu deux allers-retours pour l'écouter.

## 45. Le code de réinitialisation est enfin remis à son destinataire

### 45.1 La pièce qui manquait

La section 28 avait doté la réinitialisation de mot de passe de tout ce qu'une
procédure sérieuse demande : code à six chiffres tiré de `secrets`, durée de vie
de dix minutes, usage unique, plafond de cinq essais, délai entre deux demandes,
et une réponse strictement identique quel que soit le compte visé, pour que la
page ne devienne pas un annuaire des comptes.

Une seule pièce manquait, et elle était signalée comme telle dans l'en-tête du
module :

> Le code est **affiché dans le terminal du serveur**, à la place de l'envoi par
> SMS ou courriel qu'un déploiement réel utiliserait.

Le défaut n'est pas théorique. Le terminal du serveur est l'écran de
l'administrateur ; le client, lui, n'y a aucun accès. La procédure était donc
complète et inutilisable à la fois : pour l'éprouver, il fallait être
simultanément le client qui demande et l'administrateur qui lit. L'utilisateur
l'a formulé directement — *« si je veux que le code sera envoyé à mon mail »*.

### 45.2 Où ranger l'adresse

Le registre des comptes (`src/db/user_store.py`) ne portait aucune adresse. Il a
fallu une colonne, et c'est là qu'une difficulté s'est présentée, que le schéma
versionné de la section 42 rendait visible.

`PRAGMA user_version` est un compteur **par fichier**, et `security.db` est
ouvert par trois magasins : `SecurityStore`, `SessionStore` et `UserStore`. La
numérotation des migrations leur est donc commune, alors que chacun déclare la
sienne. Deux pièges en découlaient :

1. Déclarer la nouvelle migration sous le numéro 1 — numéro libre du point de
   vue de `UserStore`, qui n'en avait aucune — l'aurait rendue **inapplicable** :
   la base était déjà en version 1, posée par `SecurityStore`, et `appliquer`
   saute tout numéro inférieur ou égal à la version courante. La colonne n'aurait
   jamais été créée, sans la moindre erreur.
2. Déclarer la migration chez `SecurityStore`, propriétaire historique du
   compteur, l'aurait fait échouer sur une base neuve : ce magasin est instancié
   le premier (`security.py:247`), avant que `UserStore` (ligne 770) ne crée la
   table `users`. Un `ALTER TABLE users` s'y serait heurté à *« no such
   table »*.

La migration porte donc le numéro **2** et vit chez `UserStore`, avec le
commentaire qui explique pourquoi la prochaine migration de `security.db`
portera le numéro 3 quel que soit le magasin qui la déclare :

```python
class UserStore:
    MIGRATIONS = [
        (2, "adresse de remise du code de reinitialisation",
         ajouter_colonne("users", "email", "TEXT DEFAULT ''")),
    ]
```

Vérification sur la base de développement, qui précédait la fonctionnalité :

```
users colonnes : [..., 'email', ...]
PRAGMA user_version : 1 -> 2
SELECT username, role, email, active FROM users;
  mohamed|admin||1      analyst|analyst||1
  responsable|...||1    client|client||1
```

Les quatre comptes ont survécu, empreintes comprises. Un test rejoue ce cas
exact — table `users` d'avant, `user_version` à 1 — et vérifie que la colonne
apparaît sans que le compte existant soit touché.

### 45.3 Une adresse ne s'invente pas

L'amorçage depuis `.env` suit la règle établie pour les mots de passe, à une
différence près. Un mot de passe absent est **généré** et écrit dans `.env` ;
une adresse absente ne peut pas l'être — on ne fabrique pas une boîte aux
lettres. Le compte reste donc sans adresse, et le code retombe dans le terminal.

L'invariant de la section sur l'amorçage vaut ici aussi, et il est testé :
`.env` sert à **créer** un compte absent, jamais à redéfinir un compte existant.
Une adresse changée depuis l'interface survit au redémarrage.

Cet invariant, correct, ouvrait cependant un piège, repéré avant livraison. Les
quatre comptes de démonstration **existent déjà** : poser
`FRAUDSCORE_EMAIL_CLIENT` dans `.env` serait donc resté sans aucun effet sur
eux, et la réinitialisation aurait continué d'écrire le code dans le seul
terminal — sans erreur, sans avertissement, exactement le défaut que cette
section corrige. Il manquait un moyen de poser l'adresse d'un compte en place.
D'où `src/definir_email.py` :

```
$ python -m src.definir_email
compte         role         adresse de remise
------------------------------------------------------------
analyst        analyst      — non concerne, passe par Supervision
client         client       — aucune : le code reste dans le terminal
mohamed        admin        — non concerne, passe par Supervision
responsable    responsable  — non concerne, passe par Supervision
```

La commande refuse une adresse malformée, un compte inconnu, et un rôle qui ne
reçoit pas de code. Ce dernier refus n'est pas un simple avertissement :
enregistrer une adresse sur un compte d'analyste laisserait croire que la
réinitialisation en libre-service lui est ouverte, alors que la section 28 la
réserve aux clients.

### 45.4 Le canal de remise

`src/api/courriel.py` ne connaît ni FastAPI, ni le registre, ni la route : il
reçoit une adresse et un code, et rend un `Envoi` qui dit ce qui s'est passé. Il
se teste donc sans serveur et sans serveur SMTP, en lui passant un transport
factice — même principe que `reset_mdp.py`, pour la même raison.

Quatre décisions méritent d'être relevées.

**TLS non négociable.** Le port décide du mode : 465 ouvre en TLS implicite,
tout autre port exige `STARTTLS`. Il n'y a pas de variable pour s'en passer ;
sans chiffrement, le code *et* le mot de passe SMTP circuleraient en clair.

**Aucun lien dans le message.** Le courriel ne nomme pas le compte et ne porte
aucune URL. Il était d'abord en texte seul ; la section 45.9 lui a ajouté une
version mise en page, sans rien changer à cette règle. Rien à cliquer, donc rien à imiter dans un
courriel contrefait — et un message qui prévient que *« personne ne vous
demandera jamais ce code »* ne peut pas, lui-même, demander de cliquer.

**L'envoi ne lève jamais.** Il rend son motif d'échec, parce que l'appelant est
une tâche de fond où une exception passerait inaperçue.

**Un échec n'est pas rendu au demandeur.** Le distinguer d'un succès
révélerait qu'une adresse est enregistrée pour ce compte, ce que la réponse
neutre de la section 28 s'emploie précisément à taire. L'échec part au journal,
pour l'administrateur, avec l'adresse masquée (`c****@example.com`) : le journal
est lu par les administrateurs, l'adresse appartient au client.

### 45.5 Pourquoi l'envoi est en tâche de fond

`smtplib` est bloquant. Appelé directement dans la coroutine de la route, il
aurait immobilisé le serveur entier le temps de la poignée de main TLS — une
seconde ou deux, pour tout le monde.

Mais la raison décisive est ailleurs. Attendre l'envoi aurait fait de la
**durée de réponse** un indicateur de l'existence du compte : quelques
millisecondes pour un compte inconnu, deux secondes pour un client dont le code
part réellement. La réponse neutre aurait été contredite par son propre délai.
L'envoi est donc confié à un fil d'exécution et la réponse part immédiatement,
identique dans les deux cas :

```python
asyncio.create_task(
    asyncio.to_thread(_remettre_code, username, resultat.code, adresse))
```

### 45.6 Le terminal reste, en repli

L'affichage dans le terminal n'a pas été supprimé : il devient le canal de
secours. Il sert quand la messagerie n'est pas configurée — une soutenance hors
ligne, une machine sans accès SMTP — et quand le compte n'a pas d'adresse
enregistrée. Sans ce repli, une messagerie configurée à moitié aurait rendu la
réinitialisation impossible sans aucune trace exploitable.

C'est aussi ce qui fait que `FRAUDSCORE_SMTP_HOTE` absent ne casse rien : le
dépôt se clone et se démontre comme avant.

### 45.7 « Toujours à la même boîte »

L'utilisateur a demandé ensuite que le code parte **toujours** à une adresse
unique. Poser cette adresse sur le compte `client` y suffisait presque — c'est
le seul rôle éligible, donc le seul à recevoir un code — mais « toujours » ne
tenait pas tout à fait : un second compte client ajouté pour la démonstration
aurait renvoyé le sien dans le terminal, et un compte sans adresse également.

D'où une variable qui détourne tous les codes vers une seule boîte, quel que
soit le compte visé :

```bash
FRAUDSCORE_EMAIL_REDIRECTION=demonstration@example.com
```

Trois décisions en découlent.

**La redirection est appliquée dans l'envoi**, et pas seulement chez l'appelant :
un appel qui ignorerait `destination()` ne doit pas pouvoir la contourner. Un
test l'éprouve en passant directement une autre adresse à `envoyer_code`.

**Elle vaut même sans adresse de compte.** Sinon « tous les codes » n'en serait
pas tout à fait un, et c'est précisément le cas de la mise en service : la
redirection est posée avant qu'aucune adresse ne soit enregistrée. Un test de
bout en bout rejoue ce scénario sur la vraie route.

**Une valeur malformée est ignorée, bruyamment, au lieu d'être retenue.**
Retenue, elle ferait échouer *tous* les envois, alors qu'ignorée elle laisse
chaque code suivre l'adresse de son compte. Le second comportement dégrade, le
premier casse.

Reste que ce dispositif remettrait, en production, un code valable pour le
compte d'autrui à un tiers. Il est donc annoncé au démarrage **et rappelé à
chaque envoi** — un serveur qui tourne depuis des jours a fait défiler son
message d'amorçage depuis longtemps :

```
WARNING Redirection active : TOUS les codes de reinitialisation partiront a
        <adresse>, quel que soit le compte. Dispositif de demonstration —
        a retirer de tout deploiement reel.
```

Un avertissement qui ne paraît qu'une fois, au démarrage, n'avertit personne.

### 45.8 Vérification

Cinquante-neuf tests ont été ajoutés, répartis sur deux fichiers.

`tests/test_adresse_remise.py` (16) porte sur le stockage et sur la
commande, sur une base
temporaire : la suite ne touche jamais `data/security.db`, donc jamais un compte
du dépôt. Base neuve, migration d'une base existante, non-rejeu de la migration,
amorçage depuis l'environnement puis depuis `.env`, adresse non inventée,
amorçage qui n'écrase pas une adresse choisie, pose et retrait, puis les
quatre refus de la commande et son affichage d'état.

`tests/test_courriel.py` (43) porte sur le canal. Configuration inactive sans
hôte, identifiant SMTP comme expéditeur par défaut, authentification facultative
pour un relais local. Forme de l'adresse, dont le refus d'un saut de ligne —
par lequel on injecterait un en-tête, un `Bcc` vers un tiers par exemple.
Contenu du message. Redirection : elle l'emporte sur l'adresse du compte,
vaut sans adresse, ne se contourne pas, s'annonce au démarrage et se rappelle
à chaque envoi, et une valeur malformée est ignorée sans être fatale.
Session refermée même lorsque l'envoi échoue, sans quoi un
descripteur fuirait à chaque panne. Trois pannes distinctes rendues et non
levées, dont l'authentification refusée, cas le plus fréquent avec Gmail quand
un mot de passe de compte est employé au lieu d'un mot de passe d'application.

Deux de ces tests traversent la **vraie route**, avec le vrai service de
réinitialisation et le vrai registre ; seul le transport SMTP est doublé, rien
ne sort de la machine. Le premier vérifie que le code part à l'adresse
enregistrée du compte et que le code de l'objet est bien celui du corps. Le
second compare la réponse rendue pour un client servi et pour un compte
inexistant : même statut, même texte, et le nom soumis n'apparaît nulle part.

La confirmation n'est volontairement pas appelée depuis ces deux tests : elle
changerait pour de bon le mot de passe du compte `client` du dépôt. Elle reste
éprouvée sur un registre factice dans `test_reset_mdp.py`.

Les tests de route ont d'abord souffert d'un défaut d'isolation, apparu à la
troisième exécution consécutive de la suite : un `429 Too Many Requests` là où
le test attendait `200`. La cause n'était pas dans le code mais dans les tests
eux-mêmes. Les compteurs de verrouillage de la réinitialisation vivent **en
base**, donc ils survivent au processus de test ; et le délai de soixante
secondes entre deux demandes faisait refuser la seconde exécution, ce que
`record_failed_reset` comptabilisait. Au bout de cinq passages, le compte était
verrouillé. Les tests partent désormais d'un service de réinitialisation neuf et
remettent ces compteurs à zéro avant et après — et la suite a été rejouée trois
fois de suite pour le vérifier, puisque c'est la répétition qui révélait le
défaut.

Au passage, ce service de test reçoit un `enregistrer` factice. Ces tests
n'appellent jamais la confirmation, mais un service branché sur
`set_user_password` pourrait, à la faveur d'une erreur de maintenance, changer
pour de bon le mot de passe du compte `client` du dépôt.

Un détail de méthode mérite d'être noté, parce qu'il aurait pu passer pour un
défaut du code. Deux tests ont d'abord échoué sur `set_user_email`. La cause
était dans le **double de test** : son `set_email` factice renvoyait
`pose.setdefault(u, e) is None`, donc toujours `False`, puisque `setdefault`
rend la valeur qu'il vient de poser. Le code vérifié était correct ; c'est la
vérification qui mentait. Le double a été remplacé par une fonction explicite.

Suite complète : **505 réussis, 0 échec**.

### 45.9 La mise en page du message

Le message partait en texte seul. Je l'avais justifié dans la section 45.4 — un
courriel de sécurité n'a pas besoin de HTML — et cet argument reste vrai pour le
*contenu*, mais il escamotait la question posée : un code de vérification est
recopié à la main, et sa présentation décide du temps qu'on met à le lire.

Le message est désormais en `multipart/alternative`, texte seul **puis** HTML.
L'ordre est porteur de sens : le client affiche la dernière version qu'il sait
rendre. Le texte seul n'est donc pas un résidu, c'est le recours — et il reste
complet, testé comme tel.

Le balisage HTML serait inexcusable dans une page web : tableaux imbriqués,
styles en ligne, aucune feuille externe. Trois contraintes propres au courriel
l'imposent.

1. **Outlook rend le HTML par le moteur de Word**, qui ignore l'essentiel de la
   mise en page moderne. D'où les tableaux plutôt que `flex` ou `grid`.
2. **Gmail retire la balise `<style>`** dans plusieurs de ses interfaces. Un
   style en ligne, lui, survit partout.
3. **Aucune ressource distante.** Pas d'image, pas de police chargée : les
   clients les bloquent par défaut, et surtout une image appelée à l'ouverture
   signalerait au serveur que le message a été lu. Un test interdit `<img>`,
   `<link>`, `url(` et `@import`.

La palette est reprise de `frontend/src/styles/tokens.css`, pour que le courriel
et l'application se ressemblent — crème `#f5f0e8`, carte blanche, accents or
`#9a7a1c`. Une couleur du thème n'a **pas** été reprise : `--text-muted`
(`#9a938b`) plafonne à 3,0:1 sur fond blanc, sous le seuil de 4,5:1 exigé pour
du petit texte. Tout le texte secondaire emploie `#6b6560`, à 5,7:1.

Le fond clair est déclaré par `color-scheme` : sans cette annonce, plusieurs
clients inversent eux-mêmes les couleurs en mode sombre, ce qui donne un gris
sale sur une palette chaude. Et comme la version texte, le HTML ne porte **aucun
lien** et ne nomme pas le compte : un message qui prévient que personne ne
demandera jamais ce code ne peut pas, lui-même, inviter à cliquer.

Le rendu a été **mesuré, pas supposé** : le HTML a été ouvert dans un navigateur
piloté et capturé à deux largeurs, 620 px et 400 px. C'est la leçon de la
section 44, appliquée d'emblée cette fois — une propriété visuelle se vérifie en
regardant, pas en relisant le balisage. La capture a d'ailleurs révélé un défaut
que la lecture du code n'aurait pas signalé, traité juste en dessous.

**Les accents.** Vu en grand, le message sautait aux yeux : « Reinitialisation »,
« demande a reinitialiser », « telephone ». Les sources de ce dépôt sont en
ASCII, convention que l'interface web suit aussi, et j'avais d'abord aligné le
courriel dessus. C'était une erreur de cadrage : ce message est la seule prose
qui quitte le système pour la boîte aux lettres d'un client, et du français sans
accents y passe pour un défaut d'encodage. Le texte destiné au client est donc
accentué, les commentaires du module restant en ASCII.

L'encodage a été vérifié sur les octets qui partent réellement, et non sur
l'objet Python : le message est reconstruit depuis `as_bytes()` et l'on y relit
les accents de l'objet, du texte et du HTML. Un `charset` mal posé ne se verrait
pas autrement qu'à la lecture, dans la boîte du destinataire.

L'interface web, elle, reste non accentuée. La reprendre est un chantier à part,
qui n'appartient pas à ce module, et je ne l'ai pas entamé sans qu'on me le
demande — mais le défaut est réel et vaut d'être signalé ici.

### 45.10 Ce qu'il reste à faire pour s'en servir

Cinq variables dans `.env` pour la messagerie, puis une commande pour l'adresse
du compte :

```bash
python -m src.definir_email client destinataire@example.com
```

Avec Gmail, le mot de passe doit être un **mot de passe d'application** — la
validation en deux étapes doit être active, et un mot de passe de compte
ordinaire est refusé par le serveur, avec un motif que le module nomme
explicitement pour éviter de chercher du côté du réseau.

L'API doit être **redémarrée** : les réglages SMTP sont lus une fois, au
démarrage.

**Ce que cette section retient.** Une procédure de sécurité complète à une pièce
près peut être entièrement inutilisable, et le rapport le disait depuis la
section 28 sans que cela remonte. Par ailleurs, un compteur de schéma partagé
entre plusieurs magasins est un piège silencieux : le numéro qui paraît libre
depuis l'un d'eux est déjà pris, et la migration est alors sautée sans erreur.
La seule parade est de documenter la numérotation là où le prochain
contributeur la lira — c'est-à-dire dans le code qui la déclare.

## 46. L'interface client, et trois silences du système de notification

### 46.1 Ce qui a été demandé

Deux demandes successives : améliorer l'écran client *Mes alertes*, puis
vérifier comment un client notifie un analyste. La seconde a révélé des manques
que la première n'avait pas touchés.

### 46.2 L'interface client

Je n'ai pas pu me connecter en tant que client : le mot de passe de ce compte
avait été changé depuis l'interface, lors de l'essai de réinitialisation de la
section 45 — preuve au passage que cette procédure fonctionne de bout en bout.
Les composants ont donc été rendus hors ligne, avec le vrai balisage produit par
`client_space.py`, puis photographiés dans un navigateur. La mesure, encore,
plutôt que la lecture.

Elle a montré six défauts, dont le premier sautait aux yeux une fois la page
affichée en grand.

**Aucun accent.** « Operations signalees », « Fraude confirmee », « equipes
verifient ». Le constat de la section 45.9 vaut ici avec plus de force encore :
cet écran est lu par le titulaire du compte, et du français sans accents y passe
pour un défaut d'encodage. Tout le texte client est désormais accentué, sur les
trois pages et l'accueil ; les commentaires du code restent en ASCII.

**Une contradiction.** La carte d'une alerte en attente affichait « Aucune
action n'est requise de votre part », alors que deux boutons, juste en dessous,
demandent au client s'il reconnaît l'opération. Le message contredisait
l'interface, et c'est le message qui avait tort : la réponse du client oriente
l'analyse. Il invite maintenant à répondre.

**Le jargon de PaySim.** Le client lisait « Transfer », « Cash Out »,
« Payment » — les types bruts du jeu de données. Il lit **Virement**,
**Retrait**, **Paiement**, **Dépôt**, **Prélèvement**.

**Les montants et les dates.** `18 450,00 EUR` devient `18 450,00 €`, avec une
espace insécable avant le symbole — sans elle, le « € » peut partir seul à la
ligne sur une carte étroite. Les dates d'alerte s'affichaient en ISO,
`2026-12-21`, par simple troncature de chaîne : c'est le format d'une base de
données, et il jurait avec le détail de l'opération juste en dessous, déjà en
`%d/%m/%Y`.

**Les accords.** « 1 operation(s) ont ete reconnues frauduleuses ». La
parenthèse évite d'accorder le nom, mais elle se voit, et le verbe restait au
pluriel quel que soit le nombre.

**Le contraste.** Le gris `#9a938b` habillait dates, références et notes de
cartes, à 10,5 et 11,5 px. Mesuré : **3,0:1** sur blanc et **2,7:1** sur le
crème du fond, là où 4,5:1 est exigé pour du petit texte. Remplacé, dans le bloc
client, par `#6b6560` — 5,7:1 et 5,1:1.

Un test est tombé à cette occasion : `test_client_voit_son_espace` comparait le
libellé exact « Vos dernieres operations ». Il a été rendu insensible aux
accents plutôt que mis à jour mot pour mot — il porte sur ce que le client voit,
pas sur la typographie d'un titre, et il serait retombé au prochain remaniement.

### 46.3 Comment un client notifie un analyste

La chaîne, vérifiée contre l'API en fonctionnement :

```
Client « Je ne reconnais pas cette opération »     (Mes alertes)
  └─ modifier_alerte()              jeton du client
      └─ PATCH /api/alerts/{id}     {"client_response": "contestee"}
          ├─ l'API vérifie que l'appelant EST le client
          ├─ refuse si le dossier est clos (409)
          ├─ écrit, journalise à l'audit, pose l'accusé de lecture
          │  de l'auteur sur la nouvelle clé
          └─ invalide le cache du dashboard
  └─ sélection des notifiables → cloche de l'équipe
```

Quatre propriétés ont été éprouvées en conditions réelles, et non lues :

| Contrôle | Résultat |
|---|---|
| Un analyste pose `client_response` | **403** — « ne peut être modifiée que par le client » |
| PATCH mixte réponse + statut | **403 en bloc**, statut inchangé : pas d'écriture partielle |
| Contestation close | **sort** de la cloche de l'équipe |
| Accusés de lecture entre deux comptes | **isolés** : posés pour `analyst`, absents chez `responsable` |

Le compte est pris dans le jeton, jamais dans la requête. Et l'auteur d'une
modification est marqué lu d'office sur la clé nouvellement forgée : enregistrer
un commentaire ne fait pas réapparaître l'alerte comme non lue à celui-là même
qui vient de la traiter.

### 46.4 Trois silences

**« Je reconnais cette opération » ne notifiait personne.** Seules les
contestations remontaient. Or un client qui confirme être l'auteur du paiement
produit une information forte : le dossier est le plus souvent un faux positif,
prêt à être clos. Aucun signal n'était émis, et le dossier restait ouvert
jusqu'à ce qu'un analyste tombe dessus.

La sélection retient donc maintenant **tout dossier ouvert sur lequel le client
s'est prononcé**, les contestations en tête — l'une ouvre une enquête, l'autre
invite à clore. `sort_values` étant stable, trier d'abord sur le score puis sur
la priorité laisse le score ordonner à l'intérieur de chaque groupe.

**Aucun filtre « Reconnues ».** La page Alertes offrait une bascule
« Contestées par le client », sans pendant. Ces dossiers n'étaient repérables
qu'à l'œil, dans la colonne « Client ». La bascule devient un contrôle à trois
positions — Toutes, Contestées, Reconnues — qui conserve la règle d'origine :
ce filtre prime sur les autres, grisés tant qu'il est actif.

**La clôture ne parvenait pas au client.** C'est le plus sérieux des trois.
Mesuré avant correction :

```
dossier EN_COURS   cloche client : 1   cloche analyste : 1
dossier CONFIRME   cloche client : 0   cloche analyste : 0
```

Le client contestait, puis sa notification **disparaissait en silence** au
moment précis où il attendait une réponse. Le verdict figurait bien sur la page
*Mes alertes*, mais rien ne l'y ramenait.

Les dossiers clos restent désormais dans sa cloche jusqu'à lecture, et la
cloche en porte le verdict : « FRAUDE CONFIRMÉE » ou « ALERTE LEVÉE ».

Aucune liste ne s'allonge pour autant, et le mécanisme était déjà là : la clé de
notification porte `updated_at`, de sorte que la clôture en forge une nouvelle,
non lue ; une fois lue, le dossier clos sort de la liste. Un dossier rouvert
puis reclos forge une clé de plus, et le client est prévenu du nouveau verdict —
c'est testé.

Deux broutilles ont suivi le même chemin : la cloche annonçait « 1
contestation(s) non lue(s) », et `Notification.couleur` retombait sur le
`#9a938b` écarté plus haut pour insuffisance de contraste.

### 46.5 Vérification

Les tests du système de notification encodaient l'ancienne règle : quatre sont
tombés, ce qui était le signe attendu d'un changement de comportement voulu. Ils
ont été repris, et quinze ont été ajoutés — le verdict qui parvient au client,
le dossier clos qui sort une fois lu, la clôture rejouée qui redevient non lue,
l'ordre contestations-puis-reconnaissances, et le refus d'une valeur de réponse
inconnue.

Un de ces tests nouveaux a échoué au premier jet. L'attente était fausse, pas le
code : j'y espérais `["A1", "A2"]` alors que A2 est contestée et passe donc
devant A1, simplement reconnue. C'est exactement la règle que le test voulait
établir.

Suite complète : **520 réussis, 0 échec**.

**Ce que cette section retient.** Un système de notification se juge autant sur
ce qu'il tait que sur ce qu'il annonce. Les trois défauts trouvés ici ne sont
pas des pannes — aucun code n'était faux, aucun test ne tombait — mais trois
informations qui n'arrivaient à personne, dont une que le destinataire attendait
explicitement. Et la vérification n'a porté ses fruits qu'en interrogeant l'API
qui tourne : les garde-fous, eux, étaient déjà bons, et seule la mesure permet
de le dire.

---

## 47. L'intégration continue était rouge, et elle avait raison une fois sur deux

### 47.1 Le constat

Le workflow *Tests* échouait sur la branche principale : 13 échecs, 436
réussites, 56 tests ignorés. La suite passait pourtant sur le poste de
développement. La différence tient aux données : ni PaySim, ni la base
d'alertes, ni le modèle ne sont versionnés.

Les 13 échecs ont été reproduits à l'identique dans un clone propre, avec les
versions de la CI (Python 3.12, Streamlit 1.69), avant toute correction.

### 47.2 Quatre causes

| Cause | Nature | Correction |
|---|---|---|
| Aucune alerte ni transaction en CI | Environnement | Le workflow lance `src/seed_demo.py` avant les tests |
| `/stats` répondait 500 à un client (`KeyError: 'nameOrig'`) | Défaut réel | `filtrer_transactions` et `filtrer_alertes` rendent telle quelle une table vide |
| `/model/info` répondait 503 à un client au lieu de 403 | Défaut réel | Le contrôle du rôle devient une dépendance, résolue avant celle du modèle |
| Le test sentinelle de la section 44 ne trouvait plus `_blank` | Test trop étroit | Le motif reconnaît les trois écritures relevées |

Les deux défauts réels n'apparaissaient que sur une installation sans données,
donc jamais sur le poste de développement. Le second laissait un client déduire
de la réponse si un modèle était chargé.

### 47.3 Streamlit impose toujours `_blank`

La sentinelle annonçait que `target="_self"` était peut-être devenu superflu.
C'était faux : seule l'écriture du code compilé avait changé.

| Version | Code compilé |
|---|---|
| 1.50 | `target:N\|\|"_blank"` |
| 1.57 | ``target:i\|\|`_blank` `` |
| 1.69 | ``target:xr(i)?`_blank`:i`` |

La mesure a été faite au navigateur, sous Streamlit 1.69 : un clic sur l'ancre
portant `_self` laisse un seul onglet, un clic sur l'ancre sans cible en ouvre
un second. Le correctif de la section 44 reste donc nécessaire.

### 47.4 Vérification

Trois cas de test ont été ajoutés : `/stats` sans échantillon, pour le client et
pour l'analyste, et le refus 403 sur `/model/info` en l'absence de modèle.

Sur GitHub : **460 réussis, 0 échec, 48 ignorés**. Une partie des tests ignorés
exige le modèle entraîné ou un serveur réellement lancé : la CI ne les éprouve
toujours pas, et le résumé du workflow en donne la liste.

**Ce que cette section retient.** Une suite verte sur un poste qui possède déjà
les données ne dit rien d'une installation neuve. C'est l'environnement le plus
pauvre, ici la CI, qui a révélé les deux défauts.
