<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Série technique d'une base NoSQL

Pour les familles `document` et `cle_valeur`. Les réponses vont dans `modele/decisions.json`. `statut` rend les sujets dans cet ordre, et un champ `propositions` calculé par le moteur : c'est ta source, ne refais pas le calcul.

| Sujet | À éclaircir |
|---|---|
| `moteur` | MongoDB ou Firestore (`document`), DynamoDB (`cle_valeur`), ou « Autre ». Il vient en premier : ses limites servent à juger le plan. Les quatre critères du choix restent les mêmes. Avant de proposer Firestore, cherche les données de type `decimal` (ci-dessous) |
| `version` | version et hébergement |
| `imbrication` | le plan des documents, **une question par collection** (ci-dessous). À reporter dans `documents` |
| `cle_primaire` | `uuid` (conseillé, portable), `natif` (identifiant créé par MongoDB ou Firestore), ou `metier` en exception, pour une entité dont l'identifiant ne change **jamais**. Pas de numéro automatique |
| `nommage` | `snake_case` (conseillé), `camelCase` ou `PascalCase` |
| `transactions` | ce qui réussit ou échoue ensemble. À reporter dans `notes.transactions` |
| `volumes` | index proposés dans `propositions.index`, acceptés en une question. Ils dépendent des formes et des copies : lis-les dans un `statut` relancé après avoir enregistré `documents`. À reporter dans `index`, avec la lecture servie en `justification` ; recopie `attributs` tel quel : `REL-001/ENT-002` désigne un seul côté du lien |
| `exports` | aucun n'est encore disponible en NoSQL : dis-le, et enregistre la question `non_applicable`, sans `auteur`, avec une raison précise (« MongoDB : le moteur n'écrit encore aucun fichier d'export »). `exports` reste vide |

`suppression`, `donnees_personnelles`, `colonnes_techniques` et `notes` suivent les règles habituelles. `schema` et `reprise_existant` n'ont pas d'objet. Le sujet `recherche` (faut-il un moteur de recherche à côté ?) est facultatif : garde la réponse, sans écrire de bloc `recherche`, il n'est pas encore pris en charge.

## Firestore et les nombres décimaux

Firestore n'a pas de nombre décimal exact. Si le dictionnaire en contient (prix, taux, remise…), dis-le **au choix du moteur**, en les citant tous :

> Firestore ne garde pas les montants exacts. Pour prix, taux de TVA et remise, il faudrait un entier dans la plus petite unité (19,90 € s'écrit 1990 centimes), ou un nombre approché. Le dictionnaire, puis le modèle et les cas concrets, seraient à valider de nouveau. MongoDB et DynamoDB gardent les montants exacts.

Ne change aucun type sans sa réponse. S'il garde Firestore, corrige le dictionnaire donnée par donnée, puis les cas, les bornes et les lectures qui s'y rapportent ; tant qu'un `decimal` reste, `statut` refuse la décision.

## Le plan des documents

Pour chaque collection, montre un tableau à confirmer ou à corriger, tiré de `propositions.liens` et `propositions.copies` :

> **COMMANDE**
>
> | Élément lié | Proposition | Raison |
> |---|---|---|
> | Lignes | dans la commande, **combien au plus ?** | une ligne n'existe pas sans sa commande |
> | Client | référence | un client a plusieurs commandes |
> | Nom du client | recopié dans la commande ? | LEC-001 l'affiche ; sans copie, il faut une requête de plus |

Explique les trois formes avec les mots du métier :

- `imbriquer` : l'élément vit dans le document de l'autre (`dans`). Lu et écrit avec lui, supprimé avec lui ;
- `referencer` : un champ garde l'identifiant de l'élément lié. Entre deux « plusieurs », `dans` dit quel côté garde la liste ;
- `collection` : le lien devient une collection à part.

Seul l'utilisateur peut donner, et `a_donner` le rappelle :

- le **maximum** de chaque liste (`max`). Demande un nombre réaliste, jamais atteint, pas une moyenne ;
- pour chaque copie, si un **retard** de mise à jour est accepté : oui, `differee` ; non, `immediate`. Une valeur qui ne doit jamais suivre l'original n'est pas une copie : c'est une donnée figée du dictionnaire.

`nom` est facultatif : le nom du champ qui porte les éléments imbriqués, par exemple `lignes`. Sinon, le nom de l'élément est repris tel quel.

```json
"documents": {
  "liens": [{"association": "REL-002", "forme": "imbriquer", "dans": "ENT-002", "max": 200, "nom": "lignes"},
            {"association": "REL-001", "forme": "referencer"}],
  "copies": [{"donnee": "ATT-002", "dans": "ENT-002", "par": "REL-001", "mise_a_jour": "differee",
              "justification": "LEC-001 affiche le nom du client avec la commande"}]
}
```

Chaque association doit avoir sa forme : sans réponse, le script s'arrête et redit sa proposition. Une décision impossible est refusée avec sa raison ; explique-la et redemande, ne choisis pas à la place de l'utilisateur.

Les suppressions suivent la forme : supprimer un document supprime ce qu'il contient, dis-le. Pour une référence, pose la question habituelle ; sans décision, elle est refusée, et c'est l'application qui le programme.
