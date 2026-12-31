---
name: "modifier"
description: "Casquette « modifier » - changement ciblé d'un modèle déjà validé, demandé en langage naturel. Tu déclares ce que tu vas toucher, puis un script signale tout ce qui déborde."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Modifier

Un changement après une validation touche ce qu'il faut, et rien d'autre. Sans version validée (`projet.py versions <projet>`), corrige simplement avec la casquette de l'étape.

1. **Comprendre.** Trouve les éléments visés par une recherche ciblée dans `modele/` (`"id": "ENT-002"`, 25 lignes de suite), ou par `projet.py resume <projet>`. Deux éléments possibles : demande lequel. Ce que la demande ne dit pas devient une hypothèse, sauf si elle contredit une règle ou une réponse : l'utilisateur tranche d'abord. La demande est une source : elle entre dans le lot du point 3 comme une question `repondue`, `"origine": "utilisateur"`, et tu la cites.

2. **Déclarer**, avant de toucher : `modele/modification.json`, avec le numéro de la dernière version.

```json
{"version": 3, "demandes": [{"demande": "Il faut aussi l'email du client, obligatoire", "changements": [
  {"type": "ajouter", "vises": ["ATT-041", "Q-052"], "raison": "l'email, et la demande"},
  {"type": "modifier", "vises": ["ENT-002"], "champs": ["attributs", "sources"], "raison": "CLIENT porte la donnée"}]}]}
```

   Types : `ajouter`, `modifier`, `renommer`, `supprimer`. Déclare aussi les conséquences : dépendance, règle, contrainte. Annonce la liste en une phrase ; **attends l'accord pour une suppression**.

3. **Modifier** par un seul lot : seulement les éléments déclarés, avec leurs identifiants. Renommer garde l'identifiant. Une autre erreur vue au passage se signale, elle ne se corrige pas.

4. **Vérifier** : `enregistrer` rend le contrôle dans `modification` ; sinon `projet.py verifier-modification <projet>`.
   - `debordements` : changé sans être déclaré. Annule-le, ou explique-le à l'utilisateur avant de le déclarer. Jamais en silence.
   - `non_faits` : annoncé, pas fait.
   - `non_compares` : ce que le script ne sait pas comparer. Dis-le.

5. `conforme: true` : suis l'étape rendue. L'utilisateur revalide ce qui a changé, puis la casquette `dba` refait les scripts et, si la base existe déjà, le script d'évolution.
