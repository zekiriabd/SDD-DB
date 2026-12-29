---
name: "modifier"
description: "Modification ciblée d'un modèle déjà validé, demandée en langage naturel. À utiliser quand l'utilisateur veut ajouter, renommer, changer ou retirer quelque chose après une validation. L'agent déclare ce qu'il va toucher, puis un script signale tout ce qui déborde."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Modifier

L'utilisateur décrit un changement avec ses mots. Tu le traduis en éléments précis, tu l'annonces, tu ne touches qu'à cela, et un script vérifie.

Avant toute validation (`projet.py versions` ne rend rien), ce skill ne sert pas : corrige avec le skill de l'étape en cours.

## 1. Comprendre

- Trouve les éléments visés, par une recherche ciblée, dans `dictionnaire.json`, `regles.json`, `mcd.json`, `ecrans.json`, et donne leurs noms à l'utilisateur. Si deux éléments peuvent convenir, demande lequel.
- Ce que la demande ne dit pas devient une question (skill `questionner`) : une nouvelle donnée est-elle obligatoire ? que deviennent les lignes déjà présentes ? Une demande qui contredit une règle ou une réponse est une `contradiction` : l'utilisateur la tranche avant toute modification.
- La demande elle-même est une source : enregistre-la par `modele/lot.json` comme une question répondue, et cite-la dans les éléments touchés.

## 2. Déclarer, avant de modifier

Relève le numéro de la dernière version avec `python .sddm/moteur/projet.py versions <projet>`, puis écris `modele/modification.json` (format : `.sddm/schemas/modification.schema.json`) :

```json
{
  "version": 3,
  "demandes": [
    {
      "demande": "Il faut aussi l'email du client, obligatoire",
      "changements": [
        {"type": "ajouter", "vises": ["ATT-041", "Q-052"], "raison": "l'email, et la réponse qui le justifie"},
        {"type": "modifier", "vises": ["ENT-002"], "champs": ["attributs", "sources"], "raison": "conséquence : l'entité CLIENT porte la donnée, et cite la demande"}
      ]
    }
  ]
}
```

- `ajouter`, `modifier`, `renommer` (seul `nom` change), `supprimer`. Pour `modifier`, limite `champs` à ce qui doit bouger, sans oublier `sources` si tu y cites la demande.
- Déclare aussi les conséquences nécessaires : l'entité qui reçoit la donnée, la règle, le cas concret. `raison` dit laquelle. Une partie sans identifiant se désigne par son nom : `preparation`, `ignores`, ou, dans `decisions.json`, `suppressions`, `cle_primaire`, `index`…
- **Montre cette liste à l'utilisateur et attends son accord**, surtout pour une suppression.
- Une autre demande avant la validation : ajoute-la à `demandes`. Une validation intermédiaire (le dictionnaire, puis le modèle) ne périme que ce qu'elle a validé : garde le fichier et son numéro de version jusqu'au bout. Remplace-le quand tout est validé.

## 3. Modifier

Change seulement les éléments déclarés, un par un, par identifiant. **Ne réécris jamais un fichier entier**, ne renumérote rien, ne corrige rien d'autre au passage : une autre anomalie se signale, elle ne se corrige pas sans demande. Un renommage garde l'identifiant ; sinon la migration y verrait une suppression.

## 4. Vérifier

```
python .sddm/moteur/projet.py verifier-modification <projet>
```

- `debordements` : ce qui a changé sans être déclaré. Annule-le. S'il est vraiment nécessaire, explique pourquoi à l'utilisateur, et ne complète la déclaration qu'après son accord. **Ne complète jamais la déclaration en silence pour faire passer le contrôle.**
- `non_faits` : annoncé mais pas fait. Fais-le, ou retire-le en le disant.
- `non_compares` : ce que le script ne compare pas, par exemple un élément jamais validé. Dis-le : `conforme` ne vaut que pour `compares`.

Recommence jusqu'à `conforme: true`, puis reprends le parcours avec `statut` : l'utilisateur revalide ce qui a changé. Si le schéma physique avait déjà été validé, le script d'évolution d'une base existante s'obtient après la génération (voir « Faire évoluer une base existante »).
