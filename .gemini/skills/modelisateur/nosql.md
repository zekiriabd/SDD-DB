<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Projet entièrement NoSQL

À lire quand toutes les bases choisies sont NoSQL : le schéma est alors un plan de documents, calculé d'après les **lectures**. Avec une seule base SQL dans le choix, il est fait de tables et cette fiche ne sert pas.

## Les lectures décident

Écris dans `exemples` une `lecture` par écran, liste, état ou export demandé. Sans elles, le moteur ne sait pas ce qui se lit ensemble.

```json
{"exemples": {"lectures": [{"id": "LEC-001", "phrase": "Les commandes en attente d'un client, de la plus récente à la plus ancienne", "source": "SRC-001",
  "depuis": "ENT-002", "donnees": ["ATT-010", "ATT-011", "ATT-002"], "filtre": [{"donnee": "ATT-012", "operateur": "=", "valeur": "en attente"}],
  "tri": [{"donnee": "ATT-011", "sens": "decroissant"}]}]}}
```

- `ecran` (`ECR-nnn`) ou `source` : ce qui la demande. `depuis` : l'élément listé.
- « Aucune association ne relie… » : un lien manque dans le modèle.
- « Plusieurs chemins possibles » (le lien direct est pris d'office) : ajoute `chemin` à la donnée : `{"donnee": "ATT-002", "chemin": [{"association": "REL-004", "vers": "payeur"}]}`.

## Les formes

Le moteur en choisit une par association, et crée les index que les lectures demandent. Écris `decisions.documents` seulement pour en changer, ou quand il demande ce qu'il ne peut pas savoir :

- `imbriquer` : l'élément vit dans le document de l'autre (`dans`), lu, écrit et supprimé avec lui. `max` : un nombre réaliste, jamais dépassé.
- `referencer` : un champ garde l'identifiant de l'élément lié.
- `collection` : le lien devient une collection à part.
- `copies` : une donnée recopiée pour éviter une lecture. `mise_a_jour` : `differee` si un retard est accepté, sinon `immediate`. Une valeur qui ne suit jamais l'original n'est pas une copie : c'est une donnée figée.

```json
{"decisions": {"documents": {
  "liens": [{"association": "REL-002", "forme": "imbriquer", "dans": "ENT-002", "max": 200, "nom": "lignes"}, {"association": "REL-001", "forme": "referencer"}],
  "copies": [{"donnee": "ATT-002", "dans": "ENT-002", "par": "REL-001", "mise_a_jour": "differee", "justification": "LEC-001 affiche le nom du client avec la commande"}]}}}
```

`cle_primaire.exceptions` : `{"ENT-003": "metier"}` fait d'un code stable la clé du document ; il ne pourra plus changer.

Un `max` et un retard accepté sont des hypothèses à écrire dans `questions`, sujet `imbrication`.

Firestore n'a pas de décimal exact : dès le dictionnaire, un montant est un `entier` en centimes (`unite` : centimes), avec une hypothèse. Le moteur refuse sinon.
