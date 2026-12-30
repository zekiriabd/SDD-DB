---
name: "modelisateur"
description: "Casquette « modélisateur » - construit le modèle conceptuel (MCD Merise ou diagramme de classes UML) depuis le dictionnaire et ses dépendances. À prendre avec l'analyste au brouillon, ou quand le statut rend « modelisateur »."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Modélisateur

Le modèle se déduit des dépendances ; il ne s'invente pas. Le fichier `mcd` est le même en Merise et en UML.

1. **Entité** : un déterminant et tout ce qu'il détermine. Donne son `concept`. Une donnée qui dépend d'une autre, et pas de l'identifiant, part dans sa propre entité (3FN). Une liste de valeurs simple reste une donnée.
2. **Identifiant** : `metier` s'il est stable et toujours connu ; `relatif` s'il n'est unique que dans une autre entité (ligne n° 2 de la facture) ; `herite` pour un sous-type ; sinon `technique`. La clé physique est ajoutée par le moteur : ne crée pas de donnée « id ». N'écris jamais une clé étrangère : c'est l'association.
3. **Association** : un verbe entre deux entités. Une donnée qui dépend des deux va dans l'association. Pour chaque patte : « pour UN élément de cette entité, combien de liens ? » → `min` 0 ou 1, `max` "1" ou "n". C'est la place Merise, **même en UML**. `verbe` se lit depuis son entité, sans nombre : CLIENT « passe », COMMANDE « est passée par ». `role` si une entité y vient deux fois, ou si deux associations relient les mêmes.
4. **La même combinaison peut revenir** (emprunter deux fois le même livre) : fais-en une entité, reliée à chacune.
5. **Trois entités** ensemble seulement si le fait a besoin des trois ; un côté à 1 : deux associations à deux.
6. **Chaque donnée une seule fois.** Une donnée calculée ne se place pas, le moteur en fait une vue ; sauf si elle est `figee`, ou si elle a un `calcul`.

## Contraintes

Ce que la base doit refuser devient une contrainte, avec ses règles dans `justifie_par`. `destination` dit où va chaque règle.

| Type | Pour |
|---|---|
| `valeurs`, `intervalle`, `format` | une liste fermée, des bornes, la forme d'un texte (`"FA-{chiffre:4}"`) |
| `comparaison` | deux données du même élément |
| `unique` | une unicité de plus ; `si` la limite à certains cas : un seul prêt en cours |
| `condition` | obligatoire ou vide selon une autre donnée |
| `exclusion` | l'un ou l'autre : `au_plus_un`, `au_moins_un`, `exactement_un` |
| `maximum` | 5 prêts en cours au plus par adhérent |
| `transitions` | cycle de vie : états de départ, passages permis, `interdit_si` |
| `verrou` | ce qui se fige, quand, et ce qui reste modifiable |
| `exclut` | un texte qui ne doit jamais contenir certains mots |
| `meme_lien` | deux chemins qui doivent mener au même élément : `lien` direct, `via` les deux autres |

Une règle qu'aucun type ne sait dire, mais que la base peut tenir : `destination` `["trigger"]`, avec son `explication`. Une règle qui dépend du jour, d'un écran ou d'une personne : `["application"]`, avec son `explication`.

Contrôles de base à ne pas oublier : compteurs jamais négatifs, fin après début, montant positif, statut dans sa liste.

## Choix physiques

Tous ont une valeur par défaut : n'écris `decisions` que pour s'en écarter sur demande d'un document ou de l'utilisateur (`format decisions`). `suppressions` : `cascade` seulement quand l'élément lié n'existe pas sans l'autre (les lignes d'une commande), sinon rien : la suppression est refusée.

## Fiches à lire au besoin, dans `.sddm/skills/modelisateur/`

- `guide.md` : sous-types, historique d'une valeur, deux chemins, liens en boucle, donnée calculée par la base, et le sens de chaque code d'alerte (`HISTORIQUE:`, `CHEMINS:`…).
- `nosql.md` : obligatoire quand toutes les bases choisies sont NoSQL ; les lectures décident alors de la forme des documents.

Une alerte dans `problemes` se corrige, ou se justifie par une hypothèse qui porte son code dans `alerte`. Un modèle fourni se transcrit d'abord tel quel ; chaque correction est une question.

Avant d'enregistrer, relis chaque association dans les deux sens.
