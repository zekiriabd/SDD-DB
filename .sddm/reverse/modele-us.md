---
ID: {n}-{m}-{usName}
Module: {n}-{module}
generated-by: sdd-db-reverse
source-proc: {fqProc}
source-object-type: {objectType}
language-detected: {dialect}
Confidence: {confidence}
extraction: analyzed
Status: Draft
---

# US-{m}: {Titre lisible de la capability}

> ⚠️ User Story reverse-engineerée depuis la {objectFamily} `{fqProc}`
> ({dialect}, lecture seule). Décrit le comportement OBSERVÉ, jamais souhaité.

## Story

En tant que **{acteur}**, je veux **{capability}**, afin de **{bénéfice observable}**.

## Acceptance Criteria

<!-- 1 AC par chemin observable dans le corps SQL : nominal + chaque
     précondition/erreur (RAISERROR/THROW/IF EXISTS) = 1 AC négatif.
     Chaque AC porte son evidence + confidence. bias toward present. -->

- AC-1: Given {précondition}, when {sollicitation de l'objet}, then {effet observable
  sur les tables / valeur retournée}. <!-- evidence: {corps}:{début}-{fin} --> <!-- confidence: {confidence} -->

## Data Effects (plomberie démotée)

<!-- tables lues / écrites, paramètres + OUTPUT, transaction, SQL dynamique.
     Démoté ici (pas en règle métier) — sauf logique métier réelle (calcul,
     validation, machine à états) qui remonte en AC/règle ci-dessus. -->

- Lit : {tables_read}
- Écrit : {tables_written}
- Paramètres : {params}
- Transaction : {oui/non} · SQL dynamique : {oui/non}

## Dependencies

<!-- depuis le context pack : ce que l'objet appelle et ce qui l'appelle, avec
     la mention `non résolu` quand c'est le cas. Une dépendance qui ne vit que
     dans le corps SQL est perdue pour le lecteur. -->

- Appelle : {appelés, ou « aucun »}
- Appelé par : {appelants, ou « aucun »}

## Hypothèses métier

<!-- interprétations que le corps ne prouve pas — JAMAIS en Acceptance
     Criteria. « aucune » est une réponse valide. -->

- {hypothèse, ou « aucune »} <!-- kind: hypothesis -->

<!-- Aide, à ne pas recopier. Modèle d'une User Story reprise d'une base, repris de SDD_Pro. Un objet SQL = une User Story.
Remplace chaque {…}. Garde `extraction: analyzed`. Retire tous les commentaires d'aide, mais garde `evidence`, `confidence` et `kind`.
La première ligne de ton fichier est `---`. -->
