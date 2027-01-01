<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Cas difficiles de modélisation

Choisis, écris ton choix en hypothèse avec `change`, et le moteur le fera confirmer. « Demande », plus bas, veut dire : écris cette hypothèse, sans t'arrêter.

## Lire une règle

| Dans la phrase | Indice |
|---|---|
| « chaque », « un seul » | maximum 1 |
| « plusieurs », « des » | maximum n |
| « peut », « éventuellement » | minimum 0 |
| « doit », « au moins un » | minimum 1 |
| un nom avec plusieurs informations propres | entité |
| un nom avec une seule valeur | attribut |

Un indice n'est pas une preuve : ce que la phrase ne dit pas devient une question. « Une commande est passée par un client » donne le côté COMMANDE, pas l'autre : un client sans commande est une hypothèse. Une seule question suffit pour tous ces liens.

« Au moins un » du côté « plusieurs » (une commande a au moins une ligne) : aucune clé ne le garantit, car la commande se crée avant ses lignes. PostgreSQL le vérifie à la fin de la transaction : `destination` `["cardinalite", "trigger"]`, avec son `explication`. Ailleurs, le moteur le dit laissé à l'application.

## Chaque donnée à sa place

- **Dans une entité**, une donnée dépend de l'identifiant, de tout l'identifiant et de lui seul. PRODUIT (référence, code catégorie, libellé catégorie) est faux : le libellé dépend du code catégorie, pas de la référence. Il serait recopié sur chaque produit, et un changement de nom en oublierait. Correctif : une entité CATEGORIE (code, libellé), reliée à PRODUIT.
- **Dans une association**, une donnée dépend de **toutes** les pattes à la fois. La quantité dépend de la commande **et** du produit : elle va dans l'association. La date de commande ne dépend que de la commande : elle va dans COMMANDE.
- **Exception** : une valeur copiée à un moment précis (le prix au jour de la vente) dépend bien de la ligne. Marque-la `figee`.

Question à poser : « connaître le code catégorie suffit-il à connaître son libellé ? » La réponse s'écrit dans `dependances` du dictionnaire : le script vérifie ensuite que le modèle la respecte. Il ne voit que ce qui est déclaré.

## La même combinaison peut revenir

Une association plusieurs-à-plusieurs n'accepte **qu'une fois** chaque combinaison. Un adhérent ne pourrait donc pas réemprunter le même livre.

- **Conseillé** : en faire une entité avec son identifiant (EMPRUNT), reliée à chacune par une patte 1,1. Elle peut ensuite être citée par une pénalité ou une facture.
- Autre choix : ajouter une entité DATE à l'association. Limite : une seule fois par jour.

## Deux chemins entre les mêmes entités

Un stage mène à une entreprise directement, et aussi par son tuteur.

- Toujours la même entreprise : un des deux liens est en trop. Retire de préférence le lien direct, qui se retrouve par l'autre chemin.
- Toujours la même, mais le lien direct est gardé pour des requêtes fréquentes : c'est une copie, donc une décision de l'utilisateur. Note la raison dans sa réponse, et crée une règle `application` : les deux chemins doivent rester égaux.
- Elles peuvent différer : garde les deux. Si elles **doivent** être égales, écris une contrainte `meme_lien` : la base le garantit.

## Association à trois ou à deux

À trois seulement si le fait a besoin des trois à la fois : « un employé utilise une compétence sur un projet ». Si une patte a un maximum de 1, deux associations à deux sont plus claires.

## Un pour un, facultatif des deux côtés

Un employé a au plus une voiture de fonction, une voiture a au plus un conducteur (0,1 et 0,1). La clé étrangère reste vide pour chaque employé sans voiture.

- Beaucoup d'éléments sont liés : garde l'association.
- Peu d'éléments sont liés, ou le lien a ses propres données (date de remise) : crée une entité ATTRIBUTION, reliée à chacune en 1,1 / 0,1.

## Liens obligatoires en boucle

Un service exige un chef, un chef exige un service : la première ligne ne peut jamais être enregistrée. Le script refuse ce modèle. Demande quel lien peut manquer au départ, et mets son minimum à 0. La règle « il doit exister ensuite » va dans `application`.

## Sous-types (héritage)

Personne, étudiant, enseignant. Demande d'abord lequel choisir.

| Choix | Quand | Inconvénient |
|---|---|---|
| une entité par sous-type, dans `specialisations` (**conseillé**) | données, liens ou règles propres | une jointure |
| une seule entité avec une donnée `type`, et une contrainte `condition` par type : ce qui est obligatoire, ce qui reste vide | peu de différences | beaucoup de valeurs vides |
| seulement les sous-types | le parent n'est jamais consulté seul | données répétées |

Demande aussi si un élément peut avoir deux types à la fois (`exclusif: false`), et s'il peut n'en avoir aucun (`total: false`).

```json
{"id": "SPE-001", "nom": "statut", "parent": "ENT-001", "enfants": ["ENT-005", "ENT-006"], "exclusif": true, "total": false, "sources": [...]}
```

- Chaque sous-type est une entité, avec ses seules données propres. Son identifiant est de nature `herite`, ou `metier` s'il en a aussi un à lui. Sa table a la même clé que celle du parent. N'ajoute pas d'association entre les deux.
- **Exclusif** : la base le garantit. Le parent porte une colonne de type, et chaque sous-type la reprend dans sa clé étrangère.
- Une donnée du dictionnaire dit déjà le type : désigne-la dans `discriminant`, avec sa valeur pour chaque enfant. Deux valeurs ne diffèrent pas seulement par la casse, les accents ou les espaces : certaines bases les confondraient. Le script n'ajoute alors pas de colonne au parent.
- **Total** : la base garantit au mieux que le type est choisi, pas que la ligne du sous-type existe. Le rapport le renvoie à l'application : crée la règle `application` correspondante.
- Supprimer le parent supprime ses sous-types : c'est le même élément. Changer de type : supprimer l'ancien sous-type, changer le type, créer le nouveau.

## Donnée calculée

Une donnée `calculee` ne se place pas dans le modèle, sauf si la base doit la calculer elle-même.

- **La base la calcule** : dans le dictionnaire, par le lot, donne-lui un type et un `calcul`, puis place-la dans la même entité que ses données. Le schéma porte alors une colonne calculée, que personne ne peut écrire.

```json
{"calculee": true, "type": "decimal", "precision": 14, "echelle": 2, "formule": "quantité × prix, moins 5 %",
 "calcul": {"operation": "produit", "termes": ["ATT-003", "ATT-004", 0.95]}}
```

  Opérations : `somme`, `difference`, `produit`. Un terme est une donnée, un nombre positif ou une autre opération. Pas de division : un pourcentage est un produit avec 0.01. Seulement des entiers et des décimaux, saisis dans le même élément. Le résultat est vide si une donnée manque, et la ligne est refusée s'il dépasse la précision donnée. Il n'accepte qu'une liste de valeurs, un intervalle ou une comparaison.
- **Une vue la calcule** : tout le reste, dont un total de lignes liées, un âge ou une moyenne. Ne la place pas, mais donne sa `formule` : elle devient une colonne de la vue de son élément.
- **Sa valeur ne doit plus bouger**, comme le montant d'une facture émise : ce n'est pas un calcul mais une copie. `figee: true`, sans `calcul`.

## Garder l'historique d'une valeur

Un prix, un taux ou une adresse change, et il faut retrouver l'ancienne valeur. Demande : l'ancienne valeur sert-elle encore, et depuis quelle date vaut chacune ? Si oui, la valeur sort de son entité. Exemple, le prix d'un PRODUIT devient une entité TARIF :

- TARIF : `début` (date, obligatoire), `fin` (date, facultative), `prix`. Identifiant `relatif` à PRODUIT, avec `début` : pas deux tarifs du même produit au même jour.
- Une association entre TARIF (1,1) et PRODUIT (0,n).
- Deux contraintes : la fin suit le début, et un seul tarif en cours par produit.

```json
{"id": "CTR-001", "type": "comparaison", "gauche": "ATT-012", "operateur": ">", "droite": "ATT-011", "justifie_par": ["RG-004"]}
{"id": "CTR-002", "type": "unique", "attributs": ["REL-002"], "si": {"attribut": "ATT-012", "vide": true}, "justifie_par": ["RG-004"]}
```

Le moteur calcule la table et ses contrôles comme pour toute entité. La base ne garantit pas que deux périodes closes ne se chevauchent pas, ni qu'il n'y a pas de trou : crée la règle `application` correspondante. Changer de prix : remplir `fin` de l'ancien, puis ajouter le nouveau, dans la même transaction.

Si seule compte la valeur au moment d'une opération, comme le prix d'une ligne de commande, une donnée `figee` suffit.

## Erreurs courantes et correctifs

Le code est celui de l'alerte rendue dans `problemes`. Corrige si les sources le montrent. Sinon, garde le modèle et écris une hypothèse avec ce code entier dans `alerte` (`HISTORIQUE:REL-003`) : elle ferme l'alerte et sera montrée à l'utilisateur.

| Code | Signe | Correctif, si c'est bien une erreur |
|---|---|---|
| `RENVOI` | une entité répète l'identifiant d'une autre | retire la donnée : l'association porte le lien |
| `DERIVEE` | un total, un âge, un nombre | `calculee: true` ; ou `figee: true` si la valeur est copiée à un moment précis |
| `LISTE` | « téléphones », « téléphone1, téléphone2 » | une entité à part, reliée par une association |
| `COMPOSE` | une adresse ou un nom complet en une seule donnée | une donnée par morceau utilisé seul |
| `TRANSITIVE` | un libellé à côté de son code | une entité à part, qui porte le code et le libellé |
| `PLACE` | une donnée rangée ailleurs que dans l'élément dont elle dépend | déplace-la, ou corrige la dépendance |
| `CLE` | une dépendance déclarée identifie l'élément, sans que la base le garantisse | une contrainte `unique`, ou un identifiant plus court |
| `HISTORIQUE` | une date sur une association plusieurs-à-plusieurs | une entité avec son identifiant (voir plus haut) |
| `CHEMINS` | deux suites de liens entre les mêmes entités | retire le lien en trop, ou garde-le avec sa raison |
| `DEPENDANCE` | une association à trois avec un maximum de 1 | des associations à deux |
| `FUSION` | deux entités toujours par paire (1,1 et 1,1) | une seule entité |
| `VIDE` | une entité sans donnée, ou réduite à son identifiant | un attribut ailleurs, ou les données qui manquent |

Ces erreurs-là, le script les refuse :

| Refus | Correctif |
|---|---|
| des attributs sur une association dont un côté est à 1 | place-les dans l'entité de ce côté |
| une donnée placée deux fois | deux sens : deux données, avec deux noms (`nom_client`, `nom_fournisseur`) ; un seul sens : une seule place |
| une entité isolée | ajoute le lien qui manque, ou justifie l'isolement |
| des liens obligatoires en boucle | un minimum à 0 (voir plus haut) |

Une cardinalité écrite du mauvais côté ne se voit pas toujours : relis chaque phrase à voix haute, « pour UN client, combien de commandes ? ».

## Avant de rendre le modèle

- Une adresse utilisée par morceaux se découpe ; une liste ne tient jamais dans un seul attribut.
- Un total, un âge ou un nombre se calcule. Il ne se stocke que s'il est figé à un moment précis, ou si la base le calcule (`calcul`).
- Aucun attribut ne répète l'identifiant d'une autre entité : c'est le rôle de l'association.

*Guide inspiré de [merise-modeling](https://github.com/JulesROGUE/merise-modeling-skill), de Jules ROGUE, licence MIT. La table des erreurs, l'exemple de la catégorie et le lien direct gardé en sont traduits et adaptés.*
