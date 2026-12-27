# FraudScore : détection de fraudes bancaires

[![Tests](https://github.com/MohamedLemine1x/Pfa-Fraude-bancaire-./actions/workflows/tests.yml/badge.svg)](https://github.com/MohamedLemine1x/Pfa-Fraude-bancaire-./actions/workflows/tests.yml)

Projet de fin d'année (PFA 5IIR, EMSI, 2026) : une plateforme qui note chaque transaction selon son risque de fraude, lève des alertes et permet à une cellule fraude de les traiter, du score du modèle jusqu'à la contestation par le client.

**Auteurs** : [Mohamed Lemine Ould Cheikh El Moustaphe](https://github.com/MohamedLemine1x) et [Aymen Nadir](https://github.com/aymennadir)
**Encadrante** : Prof. Houda Orchi

## Ce que fait la plateforme

- **Pipeline ML** sur le jeu PaySim : feature engineering, features de graphe (NetworkX, node2vec), XGBoost, LightGBM, Random Forest et un méta-modèle de stacking, validation croisée, explicabilité SHAP.
- **API REST FastAPI sécurisée** : JWT avec renouvellement et révocation, protection CSRF, limitation de débit, verrouillage après échecs, journal d'audit vérifiable, règles d'accès centralisées dans `src/api/authz.py`.
- **Dashboard Streamlit** de dix écrans : transactions, alertes, graphe transactionnel, assistant, explicabilité, supervision, pilotage, suivi des entraînements (IA Metrics) et espace client.
- **Quatre rôles** avec séparation des pouvoirs : administrateur, responsable de cellule fraude, analyste et client.
- **Boucle de contestation** : le client conteste une alerte, le dossier remonte en file prioritaire et les notifications suivent l'état lu ou non lu.

## Une analyse honnête des résultats

Sur PaySim, les quatre modèles atteignent 1,000 sur toutes les métriques. Ce score vient d'une **fuite de données** du générateur, pas d'une vraie performance : les fraudeurs y vident toujours le compte émetteur. Une fois toutes les variables de solde retirées, avec un découpage chronologique, la performance réaliste est de :

| AUC-PR | F1 | Précision | Rappel |
|---|---|---|---|
| 0,7734 | 0,3318 | 0,2082 | 0,8177 |

L'analyse complète et l'ablation qui le démontre sont dans le rapport (section 15) : `src/audit_leakage.py` et `src/retrain_without_leak.py`.

## Architecture

### Composants et flux de données

```mermaid
flowchart TB
    subgraph nav ["Navigateur"]
        React["React + Vite — :5173<br/>connexion, mot de passe oublié"]
        Stream["Streamlit — :8501<br/>10 écrans d'analyse"]
    end

    subgraph api ["API FastAPI — :8010"]
        MW["Pile d'intergiciels<br/>CORS · CSRF · en-têtes · débit · audit"]
        Routes["25 routes REST<br/>/alerts · /predict · /stats · /api/admin/*"]
        Authz["authz.py<br/>règles d'accès, source unique"]
        Service["fraud_service.py<br/>assemblage des variables, scoring"]
    end

    subgraph data ["Données — jamais lues par le dashboard"]
        Alerts[("alerts.db<br/>alertes, contestations, lectures")]
        Secu[("security.db<br/>comptes, sessions, audit, compteurs")]
        Artefacts["models/ + data/processed/<br/>modèle, variables de graphe,<br/>plongements, tables de fréquence"]
    end

    subgraph offline ["Hors ligne — entraînement"]
        Paysim[/"PaySim<br/>6,36 M transactions"/]
        Pipeline["train_pipeline.py<br/>retrain_without_leak.py<br/>build_frequency_maps.py"]
    end

    React -- "JWT + jeton de remise" --> Stream
    React --> MW
    Stream -- "JWT à chaque appel" --> MW
    MW --> Routes
    Routes --> Authz
    Routes --> Service
    Routes --> Alerts
    Routes --> Secu
    Service --> Artefacts
    Paysim --> Pipeline
    Pipeline --> Artefacts

    style Authz fill:#fde68a,stroke:#b45309,color:#1f2937
    style data fill:#f1f5f9,stroke:#94a3b8,color:#1f2937
    style offline fill:#f8fafc,stroke:#cbd5e1,color:#1f2937
```

**Le dashboard ne lit aucune donnée directement** : ni base, ni parquet, ni modèle. Tout passe par l'API, ce qui garde l'autorisation en un seul endroit. `authz.py` est d'ailleurs importé par les deux : le dashboard l'utilise pour n'afficher que les écrans permis, l'API pour refuser tout le reste. Masquer un bouton n'est pas une protection ; la décision est reprise côté serveur.

### Le passage de React à Streamlit

Deux serveurs distincts, donc deux origines : le JWT obtenu dans l'un ne suit pas dans l'autre. Un jeton de remise à usage unique, valable 60 secondes, fait le pont.

```mermaid
sequenceDiagram
    autonumber
    participant U as Utilisateur
    participant R as React (:5173)
    participant A as FastAPI (:8010)
    participant S as Streamlit (:8501)

    U->>R: identifiants
    R->>A: POST /api/auth/login
    A-->>R: JWT d'accès + cookie de rafraîchissement
    R->>A: POST /api/auth/handoff
    A-->>R: handoff_token (usage unique, 60 s)
    R->>S: redirection vers /?t=handoff_token
    S->>A: POST /api/auth/handoff/consume
    A-->>S: JWT d'accès
    Note over A: le jeton est brûlé —<br/>un rejeu répond 401
    S->>A: GET /alerts (JWT)
    A-->>S: seulement ce que le rôle autorise
```

### La pile d'intergiciels, dans son ordre

L'ordre n'est pas décoratif : deux défauts documentés en découlent (rapport, sections 13 et 37).

```
  requête                                                      réponse
     │                                                            ▲
     ▼  ServerErrorMiddleware  500 lisible, hors de toute la pile │
     ▼  CORS                   ajouté en dernier, exécuté en 1er  │
     ▼  CSRF                   double soumission signée           │
     ▼  En-têtes de sécurité   CSP, nosniff, frame-options        │
     ▼  Limitation de débit    par IP, en-têtes façon Cloudflare  │
     ▼  Journal d'audit        chaîné, vérifiable                 │
     ▼  TrustedHost            hôtes autorisés                    │
     └─────> route ──> authz.py ──> données ────────────────────── 
```

Chaque couche traverse la suivante à l'aller et la retraverse au retour : c'est ainsi que les en-têtes de sécurité se posent sur une réponse déjà écrite par la route.

Le verrouillage après échecs répétés, lui, ne vit pas dans cette pile mais dans le gestionnaire de connexion : il compte par **compte** autant que par adresse, sans quoi changer d'IP suffirait à le contourner.

**CORS est ajouté en dernier pour s'exécuter en premier.** Sans cela, un rejet CSRF, un 429 ou un 401 court-circuite la pile et part sans en-tête `Access-Control-Allow-Origin` : le navigateur affiche une erreur CORS trompeuse à la place du vrai code. Le gestionnaire d'erreur 500, lui, siège **en dehors** de la pile et doit reposer ces en-têtes à la main, pour la même raison.

### Les quatre rôles

| Rôle | Périmètre de données | Actions propres |
|---|---|---|
| `admin` | les agrégats et l'état de la plateforme, **aucune ligne nominative** | comptes, sessions, purge, journal d'audit |
| `responsable` | toutes les transactions et alertes | réaffecter un dossier, clore une contestation, piloter |
| `analyst` | toutes les transactions et alertes | commenter, qualifier, s'attribuer un dossier libre |
| `client` | ses propres opérations et alertes | contester une alerte |

Analyste et responsable partagent le même périmètre de données : on n'arbitre pas des dossiers sur des agrégats. Ce qui les distingue est l'écran de pilotage et le droit de **donner** un dossier à quelqu'un d'autre — celui qui a instruit une décision n'arbitre pas la contestation de sa propre décision.

L'administrateur, lui, n'y figure pas : il exploite la plateforme sans instruire aucun dossier. Un administrateur qui lirait toutes les transactions nominatives **et** pourrait purger le journal d'audit serait en mesure d'effacer la trace de ce qu'il a consulté. La frontière passe entre le dispositif et les données, pas entre les rôles.

## Lancer le projet

```bash
pip install -r requirements.txt -r dashboard/requirements.txt

# Données : PaySim depuis Kaggle (clé API dans ~/.kaggle/kaggle.json)
bash setup_data.sh
python src/train_pipeline.py          # ou : python src/seed_demo.py pour des données de démonstration
python -m src.build_frequency_maps     # tables de fréquence par compte, requises par /predict

# Trois services, dans cet ordre. Les variables de .env doivent être chargées
# pour l'API : set -a && . ./.env && set +a
python -m src.run_api                 # API, joignable en IPv4 et en IPv6
cd dashboard && python -m streamlit run app.py --server.port 8501
cd frontend && npm install && npm run dev

# Puis ouvrir http://localhost:5173
```

**Lancez l'API par `src/run_api.py`, pas par uvicorn directement.** Le serveur Vite annonce `localhost:5173` mais n'écoute qu'en IPv6 (`[::1]`). La page appelle donc l'API sur `localhost:8010`, c'est-à-dire `::1`, où une API lancée sur le port par défaut d'uvicorn — IPv4 seulement — n'écoute pas : le navigateur affiche « Failed to fetch ».

`uvicorn --host ::` corrige ce cas mais pas l'inverse : `asyncio.create_server` pose `IPV6_V6ONLY` sur son socket, si bien que l'API n'écoute **qu'en** IPv6 et que `http://127.0.0.1:8010` refuse la connexion. Rien ne casse en local, Vite étant lui aussi IPv6 seulement, mais sur une machine où `localhost` se résout d'abord en `127.0.0.1` — ce qui arrive sous Windows selon la configuration — l'API serait injoignable, avec le même « Failed to fetch » pour symptôme. `src/run_api.py` crée le socket lui-même, en bi-pile, et les deux familles répondent.

Joindre l'API par une adresse IPv6 **littérale** (`http://[::1]:8010`) répond en revanche 400, et le lanceur n'y change rien : `TrustedHostMiddleware` coupe l'en-tête `Host` au premier deux-points, de sorte que `[::1]:8010` devient `[`. Passez par le nom. Détails au rapport, sections 32 et 40.

**`build_frequency_maps` n'est pas facultatif non plus** si l'on veut utiliser `/predict`. Quatre des 59 variables du modèle comptent les opérations par compte sur la période d'entraînement ; l'entraînement les calculait puis les jetait, et l'API les posait à zéro, ce qui faisait basculer 114 verdicts sur 5000. Le script les reconstitue sans réentraîner — le découpage est temporel, donc reproductible. Détails au rapport, section 38.

**`.env` ne sert qu'à l'amorçage.** Les mots de passe des comptes de démonstration y sont lus (`FRAUDSCORE_PWD_*`, fichier non versionné) pour **créer** un compte absent, puis plus jamais. Toute réinitialisation faite ensuite — écran Supervision ou code à six chiffres — change l'empreinte en base sans toucher au fichier, et c'est voulu : le registre est la seule référence. Pour savoir si une valeur de `.env` ouvre encore la porte, sans l'afficher ni toucher aux compteurs :

```bash
python -m src.verifier_env
```

**Le code de réinitialisation part par courriel** dès que la messagerie est configurée. Cinq variables dans `.env`, plus l'adresse du compte :

```bash
FRAUDSCORE_SMTP_HOTE=smtp.gmail.com
FRAUDSCORE_SMTP_PORT=587                      # 465 pour du TLS implicite
FRAUDSCORE_SMTP_UTILISATEUR=expediteur@example.com
FRAUDSCORE_SMTP_MDP=mot-de-passe-d-application
FRAUDSCORE_SMTP_EXPEDITEUR="FraudGuard <expediteur@example.com>"
```

Les **guillemets** autour de `FRAUDSCORE_SMTP_EXPEDITEUR` ne sont pas décoratifs : `.env` est *sourcé* par le shell (`set -a && . ./.env`), pour qui `<` et `>` sont des redirections. Sans eux, le chargement échoue sur `parse error near \n` et aucune variable n'est posée.

`.env` n'amorce une adresse qu'à la **création** d'un compte absent : les quatre comptes de démonstration existant déjà, l'adresse se pose par la commande dédiée, qui sert aussi d'état des lieux.

```bash
python -m src.definir_email                            # où partirait chaque code
python -m src.definir_email client vous@example.com    # pose l'adresse
python -m src.definir_email client --retirer           # la retire
```

Pour que **tous** les codes partent à une seule boîte, quel que soit le compte visé — commode en démonstration :

```bash
FRAUDSCORE_EMAIL_REDIRECTION=demonstration@example.com
```

Ce réglage l'emporte sur l'adresse des comptes et vaut même pour un compte qui n'en a aucune. Il remettrait, en production, un code valable pour le compte d'autrui à un tiers : il est donc annoncé au démarrage et rappelé à chaque envoi dans le journal, et doit rester absent de tout déploiement réel.

Avec Gmail, `FRAUDSCORE_SMTP_MDP` doit être un **mot de passe d'application** (validation en deux étapes active) : un mot de passe de compte ordinaire est refusé par le serveur. Le chiffrement n'est pas optionnel — TLS implicite sur le port 465, `STARTTLS` partout ailleurs.

Sans `FRAUDSCORE_SMTP_HOTE`, ou pour un compte sans adresse enregistrée, le code retombe dans le terminal du serveur comme auparavant : la démonstration tient sur une machine sans accès SMTP. Une adresse déjà enregistrée n'est jamais réécrite par `.env` au redémarrage suivant. Détails au rapport, section 45.

Cela évite le piège classique : cinq tentatives avec une valeur périmée verrouillent le compte pour quinze minutes. Les plongements node2vec exigent `numpy<2` et s'installent à part avec `requirements-graph.txt` (voir le fichier).

## Tests

```bash
python -m pytest tests/ -ra
```

La suite couvre l'autorisation par rôle, la sécurité des jetons, la contestation, les notifications et le contrôle de qualité des données. Elle tourne à chaque push avec GitHub Actions. Les tests qui interrogent l'API ou Streamlit sont ignorés quand ces services ne sont pas démarrés.

## Documentation

- Rapport d'implémentation : [`rapport/rapport.md`](rapport/rapport.md)
- Rapport PDF : [`rapport/PFA-Rapport-v5.pdf`](rapport/PFA-Rapport-v5.pdf)
- Travaux restants : [`TODO.md`](TODO.md)

## Technologies

Python, scikit-learn, XGBoost, LightGBM, imbalanced-learn, SHAP, NetworkX, node2vec, FastAPI, Streamlit, Plotly, React, Vite, SQLite, pytest, GitHub Actions.
