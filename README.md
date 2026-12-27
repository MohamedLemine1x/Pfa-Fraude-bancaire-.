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

```
Navigateur ──> React + Vite (5173)     authentification
                 │  jeton de remise à usage unique
                 ▼
           Streamlit (8501)           les écrans d'analyse
                 │  JWT à chaque appel
                 ▼
            FastAPI (8010)             autorisation et données
                 │
                 ▼
     SQLite (alertes, sécurité) + parquet + modèle
```

Le dashboard ne lit aucune donnée directement : tout passe par l'API.

## Lancer le projet

```bash
pip install -r requirements.txt -r dashboard/requirements.txt

# Données : PaySim depuis Kaggle (clé API dans ~/.kaggle/kaggle.json)
bash setup_data.sh
python src/train_pipeline.py          # ou : python src/seed_demo.py pour des données de démonstration
python -m src.build_frequency_maps     # tables de fréquence par compte, requises par /predict

# Trois services, dans cet ordre. Les variables de .env doivent être chargées
# pour l'API : set -a && . ./.env && set +a
python -m uvicorn src.api.main:app --host :: --port 8010
cd dashboard && python -m streamlit run app.py --server.port 8501
cd frontend && npm install && npm run dev

# Puis ouvrir http://localhost:5173
```

**`--host ::` n'est pas facultatif.** Le serveur Vite annonce `localhost:5173` mais n'écoute qu'en IPv6 (`[::1]`). La page appelle donc l'API sur `localhost:8010`, c'est-à-dire `::1`, où une API lancée sur le port par défaut d'uvicorn — IPv4 seulement — n'écoute pas : le navigateur affiche « Failed to fetch ». `--host ::` rend l'API joignable par le même nom que la page. Joindre l'API par une adresse IPv6 littérale (`http://[::1]:8010`) répond en revanche 400, et c'est sans remède : `TrustedHostMiddleware` coupe l'en-tête `Host` au premier deux-points. Détails au rapport, section 32.

**`build_frequency_maps` n'est pas facultatif non plus** si l'on veut utiliser `/predict`. Quatre des 59 variables du modèle comptent les opérations par compte sur la période d'entraînement ; l'entraînement les calculait puis les jetait, et l'API les posait à zéro, ce qui faisait basculer 114 verdicts sur 5000. Le script les reconstitue sans réentraîner — le découpage est temporel, donc reproductible. Détails au rapport, section 38.

Les mots de passe des comptes de démonstration sont lus dans `.env` (`FRAUDSCORE_PWD_*`), qui n'est pas versionné. Les plongements node2vec exigent `numpy<2` et s'installent à part avec `requirements-graph.txt` (voir le fichier).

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
