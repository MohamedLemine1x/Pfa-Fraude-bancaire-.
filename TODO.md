# Travaux à reprendre

Liste destinée au second contributeur. Chaque entrée précise le problème, les
fichiers concernés et le critère permettant de dire que c'est terminé.

Convention du projet : code et interface **sans accents**, rapport **avec**
accents. Toute évolution est documentée dans `rapport/rapport.md`.

---

## Déjà traité

Le détail figure dans `rapport/rapport.md`, sections 19 à 44.

| Point | Section |
|---|---|
| Boucle de contestation client : file prioritaire, notifications, filtre « Contestées par le client », dossier de démonstration | 19.1, 19.2 |
| Écritures du dashboard refusées par l'intergiciel CSRF (403) | 19.1 |
| Renouvellement du jeton d'accès, côté dashboard et côté React | 19.3 |
| Contrôle de qualité de l'échantillon, intégration continue | 19.4, 19.5 |
| `/alerts` en 500 pour le client, compteurs de sa barre latérale | 19.7 |
| Parcours de contestation et expiration du jeton rejoués dans un navigateur | 20.1 |
| Conflit numpy / pyarrow / node2vec (`requirements-graph.txt`) | 20.2 |
| Valeurs manquantes sous pandas 3 (formulaire analyste, espace client, base) | 20.3 |
| Données de démonstration (`src/seed_demo.py`) et script de captures | 20.4 |
| Vocabulaire de la barre latérale du client | 20.5 |
| Purge périodique du journal d'audit, tests d'audit lus via l'API | 20.6 |
| Rapport LaTeX : résultats des modèles, quatre rôles, diagrammes de classes et d'activité alignés sur le code, captures, 262 tests | `PFA.tex`, 26 |
| Notifications : état « lu » persisté en base et servi par l'API, purge des accusés, modèle séparé du rendu, sélecteur CSS mort corrigé, groupement par ancienneté | 21 |
| Écran « IA Metrics » : registre des entraînements, comparaison des exécutions, écart avant/après correction de fuite | 22 |
| Bouton Retour du navigateur sans effet (entrée d'historique fantôme) | 22.8 |
| Reconnexion ramenant à la page quittée, filtrage du paramètre `retour` | 22.9 |
| Audit des liens : déconnexion volontaire sans `retour`, libellé de la cloche côté client | 22.10 |
| Quatrième rôle `responsable` et écran Pilotage ; Supervision recentrée sur la sécurité (onglets Équipe et Modèle retirés) | 23 |
| Scission Explicabilité / IA Metrics : deux onglets redondants retirés, un artefact de modèle n'a plus qu'un lecteur | 24 |
| Séparation des pouvoirs : l'admin perd les données nominatives, le responsable gagne réaffectation et clôture des contestations, accueil par rôle | 25 |
| Tests qui effaçaient la contestation de démonstration : état rétabli, plus aucun test sauté | 25.8 |
| Mise à jour du rapport LaTeX : diagramme de classes, modèle de données | 26 |
| Diagnostic complet : jetons révoqués à la déconnexion et à la désactivation, réaffectation contournée, valeurs libres, commentaire sur le dossier d'un collègue refusé, onglet Comptes planté sur `responsable`, refus muets, connexion React, journaux sous Windows | 27 |
| En-têtes de sécurité : la protection affichée en clair, valeurs brutes dans un dépliant, HSTS signalé hors production | 28 |
| Administration d'un compte : plantage sur le rôle `responsable`, rôle inattribuable, désynchronisation de `.env` signalée | 29 |
| Réinitialisation du mot de passe par code à six chiffres, réservée aux clients, code affiché dans le terminal | 30 |
| Bouton d'affichage du mot de passe sur les trois champs React | 31 |
| « Failed to fetch » : `localhost` résolu en IPv6 alors que l'API n'écoutait qu'en IPv4 ; le front suit l'hôte de la page | 32 |
| Contrat de communication front ↔ API testé : adresse appelée, origines, en-têtes, chemins, préflight CORS, double-submit | 33 |
| Audit de sécurité : 500 sur mot de passe long, énumération par chronométrage, CSRF forgeable, purge du débit | 34 |
| Confirmation de réinitialisation en 500 : le service écrivait dans une façade en lecture seule ; double de test plus complaisant que l'objet réel | 35 |
| Suite de tests portée en mémoire par TestClient : 87 tests ignorés en silence sans serveur, 66 désormais exécutés ; l'autorisation ne dépend plus de `.env` | 36 |
| Gestionnaire d'exception global : une erreur serveur rendait une connexion coupée, donc un message de panne réseau ; en-têtes de sécurité et CORS reposés ; fidélité des doubles en garde-fou | 37 |
| `/predict` n'avait jamais rendu un score : fusion des variables de graphe refaite à la main et fausse, Node2Vec jamais chargé, colonnes retirées au lieu d'être posées à zéro, tables de fréquence jamais persistées (114 verdicts sur 5000) | 38 |
| Schéma d'architecture au README (Mermaid) ; deux affirmations fausses corrigées en le vérifiant : débit par IP seulement, et périmètre de l'analyste | 39 |
| `--host ::` ne rendait l'API joignable qu'en IPv6 : `asyncio.create_server` pose `IPV6_V6ONLY` ; lanceur bi-pile `src/run_api.py`, 127.0.0.1 passe de refusé à 200 | 40 |
| Architecture : `.env` n'est plus une reference durable (diagnostic + invariants), migrations numerotees par `user_version`, routes canoniques sous `/api`, et normalisation des IPv4 mappees du socket bi-pile | 41 |
| Architecture (suite) : version du modele tracee avec chaque score, titulaire d'un dossier par identifiant de compte et non par nom affiche, etat de service porte par `app.state` et injecte | 42 |
| Deconnexion : `st.link_button` ouvre toujours un nouvel onglet, laissant l'ancien sur le dashboard avec sa session Streamlit ; remplace par une ancre du document principal, sans cible | 43 |
| L'ancre sans cible ouvrait encore un onglet : Streamlit impose `target: cible || "_blank"` a tout lien du markdown ; cible explicite `_self`, defaut reproduit et correctif verifies par un clic reel dans un navigateur | 44 |

---

## 1. Vérifier sur l'environnement réel — *avant la soutenance*

Le parcours de contestation et l'expiration du jeton ont été rejoués dans un
navigateur, mais sur les données de démonstration et sans modèle entraîné.
Restent :

- **Intégration continue** : ouvrir l'onglet *Actions* du dépôt et vérifier que
  le workflow `tests` est vert (le dépôt est privé : impossible à lire sans
  authentification).
- **Données réelles** : refaire le parcours avec l'échantillon PaySim et le
  modèle entraîné, et vérifier `/model/info` (ses deux tests sont ignorés sans
  modèle).
- **Captures du rapport** : elles sont faites sur la démonstration ;
  `python scripts/captures_rapport.py --sortie ../rapport/figures` les refait sur
  les données réelles.

*Terminé quand* : workflow vert, parcours validé sur les données réelles.

---

## 2. Compléter l'évaluation du modèle

Le protocole du rapport prévoit deux analyses qui n'ont pas été faites :

- la **comparaison chiffrée avec la règle `isFlaggedFraud`** de PaySim
  (transferts de plus de 200 000) ;
- l'**analyse des erreurs** : profils des faux négatifs et des faux positifs les
  plus fréquents.

Le détecteur d'anomalies (Isolation Forest) n'a pas non plus été évalué
séparément.

*Terminé quand* : les trois résultats figurent dans `rapport.md` (section 15) et
dans `PFA.tex` (section « Résultats et analyse critique »).

---

## 3. Fonctionnalités prévues par le rapport, non réalisées

- **Assistant** : intégration d'un modèle de langage avec recherche augmentée ;
  l'assistant actuel est un moteur à règles.
- **Notifications** : envoi effectif vers un canal de test (courriel ou SMS
  simulé), avec trace consultable.
- **Graphes temporels** G(t1)…G(tn) sur la page Graphe.
- **Écran de connexion React** : aucune capture dans le rapport.
- **Bouton « assigner » sur l'écran Pilotage** : le responsable a le droit de
  réaffecter, mais doit passer par le champ analyste de l'écran Alertes
  (rapport, sections 23.8 et 25.9).
- **Rejouer le banc d'essai et la validation croisée** depuis la correction de
  la fuite : IA Metrics les affiche aujourd'hui comme faussés (section 22.7).
- **Sortir l'onglet Audit de Supervision** en page propre, consultable par le
  responsable sans lui ouvrir la révocation de jetons (section 24.5).

---

## 4. Sécurité et architecture

Huit techniques de durcissement sont détaillées et classées par rapport
gain/coût dans `rapport/rapport.md`, section 34.8. Les trois premières, dans
l'ordre recommandé :

1. **Détection de rejeu d'un jeton de rafraîchissement** : révoquer toute la
   famille de jetons issue d'une même connexion, et non le seul jeton rejoué.
   C'est le signal de compromission le plus fiable, pour peu de code.
2. **Préfixe `__Host-` sur le cookie CSRF** : à poser en même temps que la
   terminaison TLS, dont il dépend.
3. **Second facteur (TOTP) sur les comptes internes** : `admin`, `responsable`
   et `analyst` voient les données nominatives de tous les clients.

- **Authentification à deux facteurs** : absente, ce qu'un jury peut relever sur
  un outil bancaire.
- **Limitation de débit** : par IP plutôt que par utilisateur, et compteurs en
  mémoire du processus, donc ni persistés ni partagés entre instances.
- **Terminaison TLS** devant l'API : signalée au démarrage mais non assurée.
- **Portage React des écrans d'analyse** : les composants existent dans
  `frontend/src/pages/` mais ne sont pas routés (rapport, section 13.6).
- **Horodatages** : tous dérivés du `step` PaySim et situés en janvier 2024,
  ce qui interdit toute analyse de saisonnalité.
- **Test instable** : un échec isolé observé une fois, jamais reproduit en quinze
  exécutions suivantes (rapport, section 27.6). À surveiller dans *Actions*.
---

## Ce qu'il ne faut pas refaire

Pistes explorées puis écartées, et erreurs déjà commises une fois. Les détails
sont dans le rapport.

| Piste ou erreur | Verdict | Section |
|---|---|---|
| Réseau de neurones sur graphe (GNN) | AUC-PR 0,379 contre 0,801 : 94,8 % des comptes PaySim n'apparaissent qu'une fois, il n'existe aucun voisinage à propager | 15.9 |
| Remplacer XGBoost par LightGBM, CatBoost ou autre | Écart de 1,6 point entre méthodes de boosting, soit du bruit ; une régression logistique atteint déjà 0,731 | 15.8 |
| Supprimer les variables de solde du modèle final | Un compte vidé *est* un signal légitime en données réelles ; c'est leur présentation comme performance parfaite qui posait problème | 15.10 |
| Écrire vers l'API avec un simple `requests.patch` | L'intergiciel CSRF refuse la requête (403) : passer par `_ecriture_csrf()` de `data_provider.py` | 19.1 |
| Garder les alertes dans `st.session_state` | La copie n'est jamais rafraîchie : un analyste ne voit pas les contestations arrivées après sa connexion | 19.1 |
| Annoncer un succès sans lire la réponse de l'API | La page Alertes affichait « mise à jour » alors que rien n'était enregistré | 19.1 |
