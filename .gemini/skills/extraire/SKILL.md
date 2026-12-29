---
name: "extraire"
description: "Lecture des règles, documents et écrans pour construire le dictionnaire de données et la liste des règles. À utiliser quand le statut rend l'étape « extraire »."
---
<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Extraire

Produis le dictionnaire, les règles, l'inventaire des écrans s'il y en a, et les premières questions. **N'ouvre et n'écris jamais toi-même `dictionnaire.json`, `regles.json`, `ecrans.json` ni `questions.json`**, même la première fois : chaque modification te reviendrait en entier. Écris `modele/lot.json`, puis lance `python .sddm/moteur/projet.py enregistrer <projet>`, qui crée ou complète ces fichiers, tout ou rien :

`{"dictionnaire": {"concepts": […], "donnees": […], "liens": […], "ignores": []}, "regles": {"regles": […]}, "ecrans": {"ecrans": […]}, "questions": {"questions": […]}}`

Un élément connu ne reçoit que les champs donnés ; `"retirer": ["champ"]` enlève un champ, `"supprimer": true` l'élément. Format d'un fichier : `python .sddm/moteur/projet.py format dictionnaire`. Pour relire un élément, recherche ciblée (Grep `"id": "ATT-014"`, avec 25 lignes de suite).

## Où lire

Word, Excel, PDF, CSV et les textes qui ne sont pas en UTF-8 sont convertis par script dans `projets/<projet>/markdown/`, au même chemin que dans `entrees/`, avec `.md` à la fin. **Tout document présent dans `markdown/` se lit là, jamais dans l'original**, et se cite de là : c'est ce que le script vérifie. Seuls les autres (images, HTML, textes) se lisent dans `entrees/`.

- En tête de chaque Markdown, « Non repris » dit ce qui s'est perdu : demande à l'utilisateur si cela compte.
- Dans Excel, une **formule** signale une donnée calculée, une **liste déroulante** une liste de valeurs ou une table de référence, une **règle de saisie** une contrainte.
- `~~texte~~` est barré dans l'original : ce n'est plus une règle. Demande-le si c'est ambigu.
- Une page scannée se lit dans l'original comme une image, avec son numéro dans `lieu` (« page 3, en bas ») : le script n'accepte que les pages déclarées scannées. Une image dans une page de texte se dépose à part.
- Les titres ajoutés par la conversion (« Page 2 », « Plage A1:C9 », « Non repris »…) ne se citent pas.

## Lire selon la nature de la source

| Nature | Ce qu'elle prouve | À demander |
|---|---|---|
| `regle` | une exigence | ce qui est flou ou contradictoire |
| `document` | des données restituées | valeur figée ou recalculée ? |
| `ecran-cible` | le besoin futur | ce que l'écran ne montre pas |
| `ecran-legacy` | l'ancien fonctionnement | garder, changer ou abandonner ? |
| `base-legacy` | l'ancienne structure, pas le besoin | garder, changer ou abandonner ? |

Un écran donne des **indices** : chacun devient une question s'il touche la structure.

| Sur l'écran | Indice |
|---|---|
| liste déroulante | table de référence ou liste de valeurs |
| tableau dans un formulaire | relation un-à-plusieurs |
| choix multiple | relation plusieurs-à-plusieurs |
| total non modifiable | donnée calculée |
| boutons « Valider », « Annuler » | cycle de vie |
| filtre de recherche | index |

### Inventaire de chaque écran (`modele/ecrans.json`)

Un `ECR-nnn` par écran : sa `source`, son `titre`, son `role`, ses `acteurs`, puis **tous** ses champs et toutes ses actions.

- `champs` : `libelle` exact, `controle`, `obligatoire` (`null` si l'écran ne le dit pas), `lecture_seule` et `destination` : une donnée (`{"type": "donnee", "ref": "ATT-004"}`), une question, ou ignoré avec sa raison. Une destination « question » se remplace par la donnée quand la réponse arrive.
- Image ou PDF scanné : `lieu` dit où se trouve le champ. Recopie ce que tu lis, sans deviner un libellé illisible : pose une question.
- Écran legacy : `reprise` vaut `garder`, `changer` ou `abandonner`. C'est l'utilisateur qui le dit : mets `null` et pose une question de sujet `reprise_existant`, par groupe de champs.
- `actions` : créer, lire, modifier ou supprimer un concept, ou `transition` (`{"type": "transition", "donnee": "ATT-010", "vers": "validée", "libelle": "Valider"}`). Un bouton qui ne change rien dans la base (« Quitter », « Imprimer », « Aide ») se note `{"type": "aucune", "libelle": "Quitter"}`. Un écran de consultation a au moins « lire ».

### Base existante (`brouillon/base-legacy.json`)

Le moteur a joué le script sur une base jetable, puis relu sa structure. Il en a tiré un **brouillon** : concepts, données, liens et questions. Il n'a pas vu les autres sources.

1. Reprends-le par `lot.json`, avec de nouveaux identifiants si le projet en a déjà. Garde ses citations. Donne des noms du métier ; le nom de la table va dans `synonymes`.
2. **Fusionne** avec ce que disent les règles et les écrans : un seul concept par objet, avec toutes ses sources. Un désaccord entre l'ancienne base et une règle devient une question de sujet `contradiction`.
3. Les questions `reprise_existant` se posent à l'utilisateur, groupées par lot de tables proches. Ne décide jamais à sa place de garder une table. Une table abandonnée va dans `ignores`, avec sa raison ; un script vérifie qu'aucune ne disparaît en silence. Retire ses liens du dictionnaire ; leurs questions deviennent `non_applicable`, avec le lien déplacé de `concerne` à `concernait` et la raison.
4. Un `min` à `null` reste à demander : l'ancienne base ne le prouve pas. Un `max` à `n` dit seulement que l'ancienne base le permettait.
5. Lis `a_lire` : valeurs par défaut, contrôles, commentaires et suppressions en cascade sont dans le script, pas dans le brouillon. Chacun devient une règle à confirmer.

N'écris jamais `mcd.json` à partir de ce brouillon : le modèle vient après les réponses et la validation.

## Méthode

1. **Règles** : une entrée par règle, énoncé fidèle, sans la reformuler ni la compléter. `destination` reste `null` à ce stade. `compris` dit **avec tes mots** ce que la règle change pour la base, avec un exemple : c'est ce que l'utilisateur relira pour vérifier ta compréhension. Ne recopie pas l'énoncé. Si tu hésites entre deux sens, ne choisis pas : pose une question.
2. **Concepts** : les objets du métier, avec leurs synonymes probables. Un synonyme supposé est aussi une question.
3. **Données** : chaque donnée est rattachée à un concept, avec un type neutre. Une donnée propre à un couple (la quantité d'un produit **dans** une commande) se rattache au document qui la porte, ici la commande, et sa définition dit « pour chaque produit » : c'est le modèle qui la placera sur le lien. Un élément de document ignoré va dans `ignores`, avec sa raison ; un champ d'écran ignoré le dit dans `ecrans.json`. Quand la source le dit, ajoute `format`, `unite`, `exemple` (toujours fictif), `formule` pour une donnée calculée (avec `calcul`, sa forme structurée, seulement si la source dit que la valeur suit toujours des données du même élément : somme, différence, produit) et `fige_quand` pour une donnée figée.
4. **Sources** : `citation` est un extrait **exact** du fichier, car un script vérifie sa présence. Pour une image ou un PDF, donne la page ou la zone dans `lieu`.
5. **Ce que tu ne trouves pas** ne s'invente pas : ni longueur, ni obligation, ni valeur par défaut. Mets `null` et crée une question si cela compte ; le skill `questionner` dit laquelle se pose et laquelle se propose en hypothèse. `obligatoire: null` n'a pas le même sens partout :
   - dans `dictionnaire.json`, « on ne sait pas encore ». Ce n'est pas `false`, qui veut dire « facultatif, et c'est établi ». La série métier ne se ferme pas tant qu'il en reste sur une donnée non calculée, et la fiche du concept le demande ;
   - dans `ecrans.json`, « l'écran ne le montre pas ». Cela reste `null`, et ne dit rien de la donnée elle-même.

   Une valeur par défaut établie s'écrit dans le type de la donnée (date `AAAA-MM-JJ`). Pour « la date du jour » : `{"fonction": "aujourd_hui"}` sur une `date`. Pour « l'instant de création » : `{"fonction": "maintenant"}` sur une `date_heure`. Jamais de SQL.
6. **Dépendances** (`dependances`, facultatif) : quand une source dit qu'une donnée en fixe une autre (« le taux dépend du code TVA »), écris-le : `{"id": "DEP-001", "determinant": ["ATT-004"], "determine": ["ATT-005"], "sources": […]}`. Rien n'est à déclarer pour l'identifiant évident d'un concept. Si ce n'est pas écrit, c'est une question.
7. **Liens** (`liens`) : un lien `LIE-nnn` par relation entre deux concepts, avant tout modèle. Chaque côté porte un `concept`, un `verbe`, `min`, `max` et ses `sources`. Il répond à : « pour UN élément de ce concept, combien de l'autre ? » La citation d'un côté doit prouver **son** nombre : « un client passe des commandes » ne dit pas si un client sans commande existe, ni si une commande a un seul client. Ce qui n'est pas écrit reste `null`, sans source, avec une question bloquante de sujet `cardinalite` qui `concerne` le lien. Aucun lien : `[]`.
8. **Contradictions** : une question de sujet `contradiction`, qui cite les deux passages, toujours `bloquante: true`. Seule une réponse de l'utilisateur la ferme.
9. **Un schéma fourni en entrée** : en Merise, `0,n` se lit du côté de l'entité ; en UML, `0..*` se lit à l'extrémité opposée. Reformule chaque lien en phrase et fais-le confirmer.

## Un modèle fourni à corriger

Si l'utilisateur dépose un MCD ou un diagramme de classes **et demande de le vérifier**, le fichier est une source comme une autre, dans `entrees/`. Il montre ce que son auteur a dessiné, il ne prouve pas que c'est juste.

1. **Transcris-le tel quel** dans `modele/mcd.json`, erreurs comprises : une clé étrangère dessinée reste une donnée, un lien mal placé reste où il est. Ne corrige rien en recopiant, et ne donne pas l'impression d'avoir corrigé. En UML, seule la place du nombre change (point 9).
2. **Ce que le format ne sait pas écrire** (un seul nombre au lieu de deux, une entité sans identifiant, un symbole illisible) : une question bloquante qui cite l'endroit. N'invente pas la partie manquante.
3. Cite le fichier comme source, avec sa zone dans `lieu`. Un minimum ou un maximum qui ne vient que du dessin reçoit une question de sujet `cardinalite`, sauf si une règle le confirme. S'il contredit une règle : `contradiction`.
4. **Suis les étapes normales.** Relecture, questions et validations restent obligatoires. À l'étape `proposer-mcd`, le script liste les refus ; à l'étape `confirmer-modele`, il pose les alertes.
5. **Rends la correction** à l'étape `proposer-mcd`, avant de modifier `mcd.json`, dans cet ordre :
   - ce qui est juste ;
   - chaque erreur, la plus grave d'abord :

     | Où | Erreur | Règle enfreinte | Ce que cela provoque | Correctif proposé |
     |---|---|---|---|---|

   - ce que seul l'utilisateur peut trancher.

   Le [guide](../proposer-mcd/guide.md) donne les règles et les correctifs. Applique ensuite un correctif à la fois, après l'accord de l'utilisateur, sans changer les identifiants `ENT`, `REL` et `ATT` déjà posés. L'original reste intact dans `entrees/`.

Termine par `python .sddm/moteur/projet.py controler <projet>` et corrige ce qu'il signale.

## Document ajouté ou modifié (étape `reprendre-source`)

Si `convertir` rend `a_relire`, le document n'a pas changé mais son Markdown est plus complet : relis-le et reprends ce qui manquait.

1. Relis le document en entier, puis chaque élément que `problemes` dit concerné : corrige, ajoute, ou retire ce qui n'a plus de source. Garde les identifiants.
2. Une réponse déjà donnée que le document contredit devient une question de sujet `contradiction`.
3. Lance l'agent `relecteur` avec le nom du projet et la phase `extraction`, puis la commande `sceller` donnée dans `message`. L'utilisateur validera de nouveau.
