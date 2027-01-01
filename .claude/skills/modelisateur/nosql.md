<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Projet entièrement NoSQL

À lire quand toutes les bases choisies sont NoSQL : le schéma est alors un plan de documents, calculé d'après les **lectures**. Avec une seule base SQL dans le choix, il est fait de tables et cette fiche ne sert pas.

## Les lectures décident

Écris dans `exemples` une `lecture` par écran, liste, état ou export demandé, et une `ecriture` par action qui crée, modifie ou supprime. Sans elles, le moteur ne sait ni ce qui se lit ensemble, ni ce que coûte une copie.

```json
{"exemples": {"lectures": [{"id": "LEC-001", "phrase": "Les commandes en attente d'un client, de la plus récente à la plus ancienne", "source": "SRC-001: liste des commandes en attente",
  "depuis": "ENT-002", "donnees": ["ATT-010", "ATT-011", "ATT-002"], "filtre": [{"donnee": "ATT-012", "operateur": "=", "valeur": "en attente"}],
  "tri": [{"donnee": "ATT-011", "sens": "decroissant"}]}]}}
```

- `ecran` (`ECR-nnn`) ou `source` : ce qui la demande. Un document se cite : `"SRC-001: passage exact"`. Si aucun passage ne la demande, c'est toi qui la supposes : une hypothèse pour toutes, sujet `restitutions`, `change` : `structure`, et son `Q-nnn` en `source`. `depuis` : l'élément listé.
- « Aucune association ne relie… » : un lien manque dans le modèle.
- « Plusieurs chemins possibles » (le lien direct est pris d'office) : ajoute `chemin` à la donnée : `{"donnee": "ATT-002", "chemin": [{"association": "REL-004", "vers": "payeur"}]}`.

```json
{"exemples": {"ecritures": [{"id": "ECT-001", "phrase": "Passer une commande", "source": "RG-004", "type": "creer", "sur": "ENT-002", "avec": ["ENT-004"]},
  {"id": "ECT-002", "phrase": "Changer le nom d'un client", "source": "Q-012", "type": "modifier", "sur": "ENT-001", "donnees": ["ATT-002"]}]}}
```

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

**Une copie se mérite.** Le moteur signale `COPIE:ENT-nnn` quand une lecture ouvre un document de plus par résultat, ou plusieurs pour une fiche. Pose alors la question ; n'en recopie jamais une de toi-même. Garde seulement ce qui s'affiche, et `immediate` pour la santé, la sécurité, l'argent. Une donnée qui change souvent, ou secrète, ne se recopie pas. Une copie qu'aucune lecture n'emploie est refusée.

`cle_primaire.exceptions` : `{"ENT-003": "metier"}` fait d'un code stable la clé du document ; il ne pourra plus changer. Avec Firestore, le moteur forme seul la clé d'un élément `relatif` (contrat + date) : deux ne peuvent pas coexister. `"uuid"` pour l'éviter.

Un `max` et un retard accepté sont des hypothèses à écrire dans `questions`, sujet `imbrication`.

Firestore n'a pas de décimal exact : dès le dictionnaire, un montant est un `entier` en centimes (`unite` : centimes), avec une hypothèse. Le moteur refuse sinon.
