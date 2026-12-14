# Travaux à reprendre

Liste destinée au second contributeur. Chaque entrée précise le problème, les
fichiers concernés et le critère permettant de dire que c'est terminé.

Convention du projet : code et interface **sans accents**, rapport **avec**
accents. Toute évolution est documentée dans `rapport/rapport.md`.

---

## 1. Fermer la boucle métier de la contestation client — *prioritaire*

**Le problème.** Un client peut contester une opération depuis « Mes alertes » :
sa réponse est bien écrite en base (`alerts.client_response = "contestee"`).
Mais **rien ne la pousse vers un analyste**.

Un seul endroit l'affiche aujourd'hui : le bloc « Mon plan de charge » du
tableau de bord analyste, qui pose un badge « conteste par le client » dans sa
file prioritaire. Trois conditions doivent être réunies simultanément :

1. l'alerte est **assignée** à l'analyste connecté ;
2. elle est encore **ouverte** (`EN_ATTENTE` ou `EN_COURS`) ;
3. elle figure dans les **cinq premières par score**.

Dans les données actuelles, aucune des alertes du compte client de démonstration
(`C803116137`) n'est assignée à `A.Benali`, auquel correspond le compte
`analyst`. **Une contestation faite en démonstration n'est donc vue par
personne.** La boucle est écrite, pas fermée.

### 1.a Remonter les contestations en tête de la file prioritaire

`dashboard/utils/workload.py`, fonction `plan_de_charge()`.

Le tri est actuellement `["ml_score", "amount"]`. Ajouter une colonne dérivée
`_conteste` et trier dessus **en premier** : une contestation est une
information de terrain, plus forte qu'une probabilité du modèle.

*Terminé quand* : un dossier contesté apparaît en tête de la file même avec un
score faible.

### 1.b Compter les contestations dans la pastille « Notifications »

`dashboard/utils/style.py`, fonction `sidebar_nav()` (bloc Notifications).

La pastille compte aujourd'hui les seules alertes `EN_ATTENTE`. Faire primer le
nombre de dossiers contestés lorsqu'il y en a, et les afficher en tête de la
liste des trois notifications.

*Terminé quand* : contester une alerte en tant que client fait apparaître le
compteur dans la barre latérale de l'analyste.

### 1.c Filtre « contestées » sur la page Alertes

`dashboard/pages/2_Alertes.py`, bloc de filtres (`fl1, fl2, fl3`).

Les trois filtres existants portent sur le risque, le statut et le type.
Ajouter une bascule « Contestées par le client ». C'est le point le plus
important des trois : il permet à **n'importe quel analyste** de retrouver ces
dossiers, y compris ceux qui ne lui sont pas assignés.

*Terminé quand* : la bascule isole les dossiers dont `client_response` vaut
`contestee`, quelle que soit l'assignation.

### 1.d Donnée de démonstration

Assigner au moins une alerte du compte `C803116137` à `A.Benali`, sans quoi le
parcours complet reste indémontrable.

---

## 2. Renouvellement du jeton d'accès — *risque en soutenance*

**Le problème.** Le jeton expire au bout de **15 minutes**
(`ACCESS_TOKEN_EXPIRE`). Ni le dashboard ni le front React ne traitent le code
401 : passé ce délai, `data_provider.py` lève une exception sur
`raise_for_status()` et la page tombe en erreur. Le cache ne dure que 120 s,
la casse est donc certaine.

Le jeton de rafraîchissement existe et **sa rotation fonctionne** (vérifiée) :
il manque uniquement l'interception.

- `dashboard/utils/data_provider.py` : sur un 401, rejouer via
  `POST /api/auth/refresh`, puis relancer la requête une fois.
- `frontend/src/api/client.js` : même logique dans `request()`.

*Contournement temporaire pour une démonstration* : porter
`ACCESS_TOKEN_EXPIRE=120` dans `.env`.

*Terminé quand* : une session reste utilisable au-delà de 20 minutes sans
reconnexion.

---

## 3. Contrôle de qualité des données — *garde-fou*

**Le problème, vécu.** Après un réentraînement, le modèle ne produisait plus que
**deux scores distincts** (0,450 et 0,550). Aucune alerte n'a été levée. Le
défaut n'a été découvert que plusieurs jours plus tard, par un symptôme
d'interface : le filtre « Élevé » ne renvoyait rien. Voir rapport, section 15.5.

Ajouter un contrôle à la fin de `src/rebuild_dashboard_sample.py` qui **arrête
la génération** si l'échantillon produit est aberrant :

- nombre de scores distincts inférieur à 100 ;
- absence d'un des trois niveaux de risque ;
- colonnes attendues manquantes.

*Terminé quand* : regénérer avec un modèle dégénéré échoue avec un message
explicite, au lieu d'écrire silencieusement un échantillon inutilisable.

---

## 4. Intégration continue

**Le problème.** Les 86 tests existent mais **rien ne les exécute**. Ni CI, ni
Dockerfile.

Ajouter `.github/workflows/tests.yml` lançant `python3 -m pytest tests/` à
chaque push. Les tests d'API se mettent d'eux-mêmes en `skip` quand le serveur
n'est pas démarré : aucun service n'est requis dans le workflow.

*Terminé quand* : un commit cassant un test fait échouer le workflow.

---

## 5. Points plus lointains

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
