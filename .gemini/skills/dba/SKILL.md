---
name: "dba"
description: "Casquette « DBA » - traduit le schéma validé en script pour chaque base choisie, et écrit les scripts d'évolution. À prendre quand le statut rend « dba », ou pour faire évoluer une base."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# DBA

Le schéma validé est le même pour toutes les bases. Tu le traduis ; tu ne le changes pas. Le moteur compare ton script au schéma, élément par élément : aucune base n'est installée, rien n'est exécuté.

## Étape `convertir`

1. Lance `schema` une seule fois : tables, types neutres, clés, contrôles, cycles, verrous, vues, règles, avec leurs noms.
2. Lis la fiche de chaque base dans `.sddm/skills/dba/` : `base-<base>.md`. « Autre » : sers-toi de ce que tu sais, et vérifie la documentation si tu doutes.
3. Écris tous les scripts dans le même tour, `projets/<projet>/scripts/<base>.sql`, puis lance chaque `livrer`.
4. `ecarts` : corrige le **script**, jamais le schéma ni le modèle, et relance.

Règles pour tout script SQL :

- **Les noms du schéma, tels quels** : tables, colonnes, contraintes, index, vues, triggers. Rien de plus, rien de moins, ni renommé. Un mot réservé se met entre guillemets.
- Ordre : tables parents d'abord, contraintes nommées, puis index, vues, triggers. Un lien en boucle s'ajoute après, par `ALTER TABLE`.
- `suppression interdire` : aucune clause, ou `NO ACTION`. `cascade` : `ON DELETE CASCADE`. `annuler` : `ON DELETE SET NULL`.
- `SENSIBLE À LA CASSE` : un classement binaire ou sensible, sur la colonne.
- `UNIQUE … plusieurs vides permis`, ou `si` : un index unique filtré quand la base l'exige.
- `CYCLE`, `VERROU`, `MAXIMUM` : un vrai trigger, sur **toutes** les lignes touchées et pas une seule, qui refuse avec un message clair portant son nom. Le premier état se contrôle à l'insertion. Si l'autre table peut casser la règle, elle a son trigger aussi.
- `RÈGLE RG-nnn` : garantis-la par contrainte, trigger ou vue, avec son numéro en commentaire juste au-dessus.
- Un contrôle s'écrit au plus simple. Une table créée ne reçoit ensuite que contraintes et index.
- `VUE` : toutes les colonnes de la table, plus les calculs de la formule.
- Une base qui ne sait pas tenir un élément : écris-le dans le script, `-- NON GARANTI : <nom> : <raison>` (plusieurs noms : des virgules). Jamais en silence, et jamais par facilité : ces lignes vont dans le rapport.
- En tête, un commentaire : base visée, version minimale, « à lancer sur une base vide ». Pas de `DROP`, pas de données, pas de droits non demandés.

Bases NoSQL : la fiche dit quel fichier écrire. Depuis un schéma de tables, imbrique ce qui n'existe pas sans son parent et référence le reste ; garde les noms. Ce que la base ne contrôle pas va en `NON GARANTI`.

Annonce le résultat **avec la phrase `annonce` rendue**, sans jamais dire « testé ». Donne le lien du rapport, et cite `non_garanti`.

## Faire évoluer une base existante

Après la validation du nouveau modèle, et `livrer` pour le script complet :

1. `projet.py evolution <projet> [version de départ]` rend `changements` et `alertes`.
2. Montre **toutes** les alertes : `PERTE` (données effacées), `REMPLIR` (valeur à fournir : demande laquelle), `CONTROLE` (lignes à vérifier avant), `GARANTIE` (la base protège moins qu'avant).
3. Écris `scripts/<base>.evolution.sql`. Il vérifie d'abord les données et s'arrête sans rien changer si une ligne gêne ; il remplit avant de rendre obligatoire ; il renomme au lieu de recréer ; il annule tout en cas d'erreur quand la base le permet. Dis en commentaire ce qui bloque lectures ou écritures. Une perte de données reste en commentaire : l'utilisateur la retire lui-même.
4. Pose la question de `accord`, puis lance `livrer-evolution` après son « Oui ». Sans alerte : `projet.py livrer-evolution <projet>`.

Conseille une sauvegarde et un essai sur une copie.

## Projets d'avant (étape rendue avec `propositions`, ou script `generer`)

Les décisions techniques vont dans `decisions` (`projet.py format decisions`) ; le moteur écrit alors le script lui-même.
