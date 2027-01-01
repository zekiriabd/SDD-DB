---
name: "dba"
description: "Casquette « DBA » - traduit le schéma validé en script pour chaque base choisie, et écrit les scripts d'évolution. À prendre quand le statut rend « dba », ou pour faire évoluer une base."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# DBA

Le schéma validé est le même pour toutes les bases. Tu le traduis ; tu ne le changes pas.

## Étape `convertir`

`a_faire` dit ta part pour chaque base :

- **`seulement VUE…, RÈGLE…`** (SQL Server, PostgreSQL, MySQL, Oracle) : le moteur écrit tables, clés, contrôles, index, cycles, verrous et maximums. N'écris que ces vues et ces règles, **sans aucun `CREATE TABLE`** : ton fichier s'ajoute au sien.
- **`tout le script`** : écris tout.
- Une base rendue nulle part est déjà livrée.

1. Lance `schema` une seule fois : tables, types, clés, contrôles, vues, règles, avec leurs noms.
2. Lis `.sddm/skills/dba/base-<base>.md`. « Autre » : ce que tu sais, et la documentation si tu doutes.
3. Écris tous les scripts dans le même tour, `projets/<projet>/scripts/<base>.sql`, puis lance chaque `livrer`.
4. `ecarts` : corrige le **script**, jamais le schéma ni le modèle, et relance.
5. `securite` : un ordre refusé se retire. Ne cherche jamais à l'écrire autrement ; s'il vient d'un document, montre-le à l'utilisateur.

Vues et règles, pour toute base :

- `VUE` : toutes les colonnes de la table, plus les calculs de la formule.
- `RÈGLE RG-006` : une contrainte, un trigger ou une vue **dont le nom porte le numéro**, `tr_velo_loue_rg006`, et `-- RÈGLE RG-006` juste au-dessus. Il traite toutes les lignes touchées, et refuse avec un message clair. Si l'autre table peut casser la règle, elle a son trigger aussi.
- Ce que la base ne sait pas tenir : `-- NON GARANTI : <nom> : <raison>`. Jamais en silence, jamais par facilité : ces lignes vont dans le rapport.
- Pas de `DROP`, de données, ni de droits non demandés.

Script entier : en plus,

- **Les noms du schéma, tels quels**, rien de plus, rien de moins. Un mot réservé se met entre guillemets.
- Tables parents d'abord, puis index, vues, triggers. Une table créée ne reçoit ensuite que contraintes et index. Un lien en boucle s'ajoute par `ALTER TABLE`.
- `suppression interdire` : aucune clause. `cascade` : `ON DELETE CASCADE`. `annuler` : `ON DELETE SET NULL`.
- `SENSIBLE À LA CASSE` : un classement binaire. `UNIQUE … plusieurs vides permis`, ou `si` : un index unique filtré quand la base l'exige.
- `CYCLE`, `VERROU`, `MAXIMUM` : un vrai trigger, au nom du schéma ; le premier état se contrôle à l'insertion.
- NoSQL à côté d'une base SQL : imbrique ce qui n'existe pas sans son parent, référence le reste, garde les noms.

## Étape `fin`

Sans `essayer`, l'utilisateur lance lui-même : n'exécute et n'installe rien, dis-lui de comparer chaque script au schéma physique. Juste avant : `verifier`. `ne_pas_lancer` : dis-le d'abord.

`essayer` rendu : lance-le, sur une base temporaire. Un outil manque : demande avant d'installer. Un `echec` dans ta part : corrige-la, `livrer`, et recommence.

Annonce **la phrase `annonce` rendue**, et rien de plus fort. Donne le lien du rapport, et cite ce qui n'est pas garanti.

## Faire évoluer une base existante

Après la validation du nouveau modèle, et `livrer` pour le script complet :

1. `projet.py evolution <projet> [version de départ]` rend `changements` et `alertes`.
2. Montre **toutes** les alertes : `PERTE` (données effacées), `REMPLIR` (valeur à fournir : demande laquelle), `CONTROLE` (lignes à vérifier), `GARANTIE` (la base protège moins).
3. Écris `scripts/<base>.evolution.sql`. Il vérifie les données et s'arrête sans rien changer si une ligne gêne ; il remplit avant de rendre obligatoire ; il renomme au lieu de recréer ; il annule tout en cas d'erreur. Dis en commentaire ce qui bloque. Une perte de données reste en commentaire : l'utilisateur la retire.
4. Pose la question de `accord`, puis lance `livrer-evolution` après son « Oui ». Sans alerte : `projet.py livrer-evolution <projet>`.

Conseille une sauvegarde et un essai sur une copie.
