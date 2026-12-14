# Travaux à reprendre

Liste destinée au second contributeur. Chaque entrée précise le problème, les
fichiers concernés et le critère permettant de dire que c'est terminé.

Convention du projet : code et interface **sans accents**, rapport **avec**
accents. Toute évolution est documentée dans `rapport/rapport.md`.

---

## 1 à 4. Traités — voir `rapport/rapport.md`, section 19

| Point | État | Section |
|---|---|---|
| 1. Boucle de contestation client (1.a à 1.d) | Fait. Un défaut bloquant a été corrigé au passage : le `PATCH` du dashboard était refusé par l'intergiciel CSRF (403), donc aucune contestation n'était enregistrée. | 19.1, 19.2 |
| 2. Renouvellement du jeton d'accès | Fait côté dashboard et côté React. Le contournement `ACCESS_TOKEN_EXPIRE=120` est inutile. | 19.3 |
| 3. Contrôle de qualité de l'échantillon | Fait : `src/controle_qualite.py`, appelé par `rebuild_dashboard_sample.py` avant toute écriture. | 19.4 |
| 4. Intégration continue | Fait : `.github/workflows/tests.yml`. | 19.5 |

Reste à vérifier à la main, avec les données et l'API démarrées : le parcours
complet (le client conteste, l'analyste `A.Benali` voit le dossier) et une
session de plus de 20 minutes.

---

## 5. Points plus lointains

- **Conflit de dépendances** : `node2vec` exige `numpy<2`, les versions récentes de
  `pyarrow` exigent `numpy>=2`. Retirer `node2vec` de `requirements.txt` (il ne sert
  qu'au calcul hors ligne du graphe) ou épingler `pyarrow`. Rapport, section 19.5.
- **Rétention du journal d'audit** : il grossit indéfiniment.
  `purger_audit(retention_jours)` existe et rescelle la chaîne, mais n'est
  appelé par aucune tâche périodique.
- **Compteurs de limitation de débit** : seuls états encore en mémoire du
  processus, donc ni persistés ni partagés entre instances.
- **Authentification à deux facteurs** : absente, ce qu'un jury peut relever sur
  un outil bancaire.
- **Portage React des écrans d'analyse** : les composants existent déjà dans
  `frontend/src/pages/` mais ne sont pas routés (rapport, section 13.6).
- **Horodatages** : tous dérivés du `step` PaySim et situés en janvier 2024,
  ce qui interdit toute analyse de saisonnalité.

---

## Ce qu'il ne faut pas refaire

Trois pistes ont été explorées puis écartées, avec les mesures à l'appui. Les
reprendre serait du temps perdu — les détails sont dans le rapport.

| Piste | Verdict | Section |
|---|---|---|
| Réseau de neurones sur graphe (GNN) | AUC-PR 0,379 contre 0,801 : 94,8 % des comptes PaySim n'apparaissent qu'une fois, il n'existe aucun voisinage à propager | 15.9 |
| Remplacer XGBoost par LightGBM, CatBoost ou autre | Écart de 1,6 point entre méthodes de boosting, soit du bruit ; une régression logistique atteint déjà 0,731 | 15.8 |
| Supprimer les variables de solde du modèle final | Un compte vidé *est* un signal légitime en données réelles ; c'est leur présentation comme performance parfaite qui posait problème | 15.10 |
