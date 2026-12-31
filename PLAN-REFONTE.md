# Refonte de SDD-DB : un agent, des casquettes, un moteur de contrôle

30 décembre 2026. Modèle d'organisation : SDD Lite (`C:\DEV\SDD\sdd-lite`).

Ce plan est écrit pour être exécuté tel quel. La variable `SDDM_DEV` n'existe plus : l'application se modifie librement, sur ordre de l'utilisateur.

## 1. Ce que devient SDD-DB

> **La vitesse d'un chat, avec un système de contrôle que le chat n'a pas.**

| Qui | Fait | Ne fait pas |
|---|---|---|
| **L'agent unique** | lit, comprend, modélise, explique, convertit le schéma physique en script pour n'importe quelle base | se valider lui-même |
| **Le moteur Python** | contrôle le modèle, calcule le schéma physique neutre, compare le script à ce schéma, archive, calcule les évolutions | écrire le script, poser des questions |
| **L'utilisateur** | corrige les hypothèses, tranche, dit oui ou non | ouvrir un terminal, installer un outil |

On **garde** du moteur les contrôles, le calcul du schéma physique et l'historique : rapides et sans jeton. On remplace ce qui coûte cher : le parcours, les consignes, les relectures, les questions, et les traducteurs propres à chaque base.

## 2. Un seul agent, quatre casquettes

Repris de SDD Lite : le moteur rend **une action à la fois** ; l'agent charge la casquette rendue, travaille, enregistre, redemande.

| Casquette (skill) | Travail | Remplace |
|---|---|---|
| `analyste` | lit tout, écrit dictionnaire, règles, dépendances, hypothèses | `cadrer`, `extraire` |
| `modelisateur` | entités, identifiants, associations, cardinalités, contraintes | `proposer-mcd` |
| `controleur` | relit d'un œil neuf avec une liste fixe, trie les questions, présente, fait valider | `questionner`, agents `relecteur` et `testeur` |
| `dba` | choix physiques, conversion du schéma en script pour chaque base, évolution | partie technique de `questionner`, traducteurs |

`modifier` reste, raccourci, pour changer un modèle validé.

**Taille maximale** : 4 Ko par casquette, 5 Ko pour `CLAUDE.md`. Les détails rares vont dans des fiches lues seulement au besoin. `bootstrap.py` refuse tout dépassement.

**La limite, à connaître.** Un agent qui se relit voit moins bien ses erreurs. SDD Lite garde pour cette raison un clone isolé. Ici :

- par défaut, aucun sous-agent : la liste fixe et les contrôles du moteur compensent ;

- avec `exigence: forte` (données sensibles, audit), **une** relecture isolée du modèle, une seule fois.

**La reprise d'une base existante suit la même règle** (demande de l'utilisateur) : les cinq agents `reverse-*` deviennent des casquettes. Le moteur rend un petit lot d'objets à la fois, l'agent unique les traite l'un après l'autre.

## 3. Le nouveau parcours

| Étape | Casquette | Ce que voit l'utilisateur |
|---|---|---|
| 1. `preparer` | aucune, le moteur | un seul écran : anonymisation, Merise ou UML, bases visées |
| 2. `brouillon` | analyste, puis modélisateur | **le diagramme**, et 5 phrases de résumé |
| 3. `decider` | contrôleur | 8 questions au plus, puis un tableau d'hypothèses |
| 4. `valider` | contrôleur | diagramme et schéma physique, puis « Validez-vous ? Oui / Non » |
| 5. `convertir` | dba | un script par base choisie, comparé au schéma validé |
| 6. `fin` | aucune, le moteur | scripts, dessins, rapport d'une page |

Commandes : `/modeliser`, `/statut`, `/modifier`, `/reverse-base`, `/demarrer`. `/analyser` et `/generer` disparaissent.

Règles du parcours :

- **Jamais de retour en arrière automatique.** Une réponse tardive corrige les éléments qui la citent, puis on continue.

- **Une seule validation.** Elle couvre dictionnaire, règles, modèle et schéma physique neutre, montrés ensemble. Le script n'en fait pas partie : il est la traduction du schéma validé, et le moteur vérifie qu'il lui est conforme.

- **Aucune pause imposée**, aucun `/clear` demandé.

## 4. Les questions

1. L'agent choisit toujours une réponse et l'écrit comme hypothèse, avec sa raison et sa source.

2. Le moteur classe les hypothèses : contradiction, puis structure, cardinalité, historique, règle, et enfin détail.

3. Les **8 premières au plus** sont posées, en deux lots de quatre, si la source ne tranche pas.

4. Le reste va dans **un tableau** : « ok », ou les lignes à corriger. Une contradiction en trop y figure en tête, marquée « à trancher ».

5. Sont **interdites** : une question sur les limites ou les fichiers de l'outil, une réponse déjà écrite dans les sources, un sujet sans objet.

6. Longueurs, formats, nommage, type de clé, index : valeurs par défaut, jamais demandées, toujours modifiables.

`controles.py` perd ses 15 sujets métier et 7 sujets techniques obligatoires. Ils deviennent une liste de rappel pour le contrôleur.

**Changement assumé** : la règle « une contradiction bloque toujours » devient « une contradiction est toujours montrée ». L'utilisateur peut accepter le tableau en une fois.

## 5. La validation dans le chat

**Exigence de l'utilisateur : la validation reste humaine, et plus rien ne se valide dans un terminal.** Celui qui attend la base (utilisateur métier ou développeur) répond à une question dans le chat.

- La question s'affiche avec l'outil de question du harness, sinon en texte : « Validez-vous ce modèle ? » **Oui** / **Non, je corrige**.

- « Oui » : l'agent enregistre et écrit aussitôt les scripts. « Non » : il demande quoi corriger, corrige, montre ce qui a changé et repose la question.

- L'agent ne répond **jamais** à la place de l'utilisateur. Un silence, une réponse ambiguë ou un accord donné avant la présentation ne valent pas un oui.

- La même question sert après `/modifier`, après une restauration, et avant de livrer une migration qui perd des données ou retire une garantie.

- Disparaissent aussi du terminal : `approuver.py --adopter` et `projet.py importer-reponses`. Leurs besoins passent par une question dans le chat.

- À réécrire en conséquence : règle 7 de `entrypoint.md`, commandes, skills, messages du moteur, garde-fou, README. Plus aucun texte destiné à l'utilisateur ne lui demande d'ouvrir un terminal pour valider.

Le mécanisme :

- `projet.py presenter` fige l'empreinte de ce qui est montré et rend un **repère** de 8 caractères (il existe déjà pour le schéma physique).

- L'agent pose la question avec ce repère : « Validez-vous ce modèle (repère a1b2c3d4) ? ». Sur « oui » : `projet.py valider <projet> <repère>`, qui enregistre auteur, date et empreinte.

- Si le modèle a changé entre les deux, la validation est refusée.

- Sur Claude Code, le garde-fou lit la conversation (`transcript_path`) avant `valider`. Il exige une réponse « Oui » de l'utilisateur à une question qui porte ce repère, ou un message « oui » venu après la présentation. Vérifié : la conversation garde la question, la réponse et l'heure. À prouver au lot 2 : la réponse y est déjà écrite quand le garde-fou lit.

- Codex et Gemini n'ont pas ce contrôle : la documentation le dit.

- `approuver.py` est supprimé, mais son archivage passe dans `moteur/validation.py` : version numérotée, chaînée, signée. `authenticite.py` est **gardé** : il rend visible une validation écrite à la main.

- L'adoption d'anciennes validations et l'import de réponses suivent la même règle : montrer, demander, puis enregistrer.

- Les validations existantes restent reconnues.

## 6. Du schéma physique au script

**Le moteur ne traduit plus.** Il fabrique un schéma physique neutre (`mpd.json`), le même pour toutes les bases. **L'agent, casquette `dba`, le convertit en script** pour chaque base demandée.

1. Le moteur calcule le schéma neutre depuis le modèle : tables, colonnes, types neutres, clés, contrôles, index, vues, et règles à garantir écrites en clair.

2. L'utilisateur valide le modèle et ce schéma, en une fois.

3. L'agent écrit le script de chaque base choisie, dans le dialecte de cette base.

4. Le moteur compare le script au schéma validé, **en lisant le texte** : aucune table, colonne, clé ou règle oubliée, ajoutée ou renommée.

5. Un écart se corrige par l'agent, sans déranger l'utilisateur : ce qu'il a validé n'a pas changé.

Aucun serveur, aucun Docker, aucune installation. Changer de base plus tard, c'est refaire l'étape 3 : le modèle reste validé.

### Ce que le schéma neutre doit savoir dire

| Défaut constaté | Correction |
|---|---|
| jetons et empreintes insensibles à la casse | type `binaire`, et classement sensible pour tout secret |
| adresse chiffrée en texte | type `binaire` variable |
| la décision et sa demande peuvent viser deux contacts | clé étrangère composée, déduite des chemins « toujours le même » |
| « ne contient pas » impossible | nouveau contrôle `exclut` |
| compteurs négatifs acceptés | `>= 0` par défaut sur un nombre d'éléments |
| numéro métier inutile en plus de `id` | clé technique seule, sauf numéro visible par l'utilisateur |
| statuts calculés absents | vues décrites depuis les données calculées |
| noms de 51 caractères | 30 au plus, le nom de la table n'est pas répété |
| règle que le format ne sait pas dire | règle écrite en clair ; l'agent choisit trigger, contrainte ou vue |

Les noms viennent toujours du schéma neutre, jamais de l'agent : c'est ce qui permet de comparer, puis de faire évoluer la base.

## 7. Toutes les bases

Liste montrée au départ, plusieurs choix possibles, modifiable à tout moment. Elle s'affiche en texte numéroté : l'outil de question est limité à quatre choix.

- **SQL :** SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite, BigQuery, Snowflake, Redshift, Databricks, **Autre**.

- **NoSQL :** MongoDB, Firestore, DynamoDB, Cassandra, **Autre**.

Toutes suivent le même chemin : aucune n'est privilégiée. En NoSQL, le schéma neutre est le plan des documents.

- Chaque base a une fiche courte (types, limites, pièges), lue seulement si elle est choisie. Pour « Autre », l'agent se sert de ses connaissances, consulte la documentation si besoin, et le dit.

- Pour une base SQL, un lecteur maison compare le script au schéma, élément par élément. En NoSQL, le moteur cherche chaque nom dans le texte, et le rapport précise que ce contrôle est plus faible.

- Chaque script liste **ce que la base ne garantit pas**. Exemple : BigQuery accepte les clés étrangères mais ne les fait pas respecter.

- Annonce unique : « Conforme au schéma validé. Non exécuté. » Jamais « testé ».

### Évolution d'une base

Le moteur compare deux schémas neutres validés : il donne la liste des changements et les alertes (données perdues, valeurs à fournir, garanties retirées). L'agent écrit le script d'évolution dans le dialecte de la base, et l'utilisateur dit oui ou non aux alertes.

## 8. Les dépendances fonctionnelles

C'est votre méthode, et ce qu'un chat ne montre pas.

1. L'analyste collecte les propriétés, puis déclare les dépendances.

2. Le moteur calcule les clés candidates (`dependances.py` sait déjà le faire) et signale toute propriété sans déterminant.

3. Le modélisateur forme les entités à partir de ces groupes.

4. Le moteur vérifie la troisième forme normale et dessine la matrice des dépendances.

Le champ `dependances` devient obligatoire, pour les nouveaux projets seulement. Une propriété sans dépendance est un avertissement, pas une question.

## 9. Les lots d'exécution

Chaque lot se termine par sa vérification et un commit local. **Pas de répertoire de tests** : l'agent vérifie avec de petits essais jetables, dans le dossier temporaire, sur une copie d'un vrai projet. On ne commence pas le suivant sans cela.

| Lot | Contenu | Terminé quand |
|---|---|---|
| **0. Départ propre** | branche `refonte-agent-unique` ; suppression de `tests/` et des README corrigés, déjà faits, à enregistrer | l'état de départ est dans un commit |
| **1. Agent unique et parcours** | nouvelles étapes dans `projet.py` ; quatre casquettes ; `entrypoint.md` réduit ; `bootstrap.py` ; retrait de `relecteur`, `testeur`, `phrases.py`, des boucles de `relectures.py`, de `/analyser` et `/generer` | une copie d'un vrai projet va de `preparer` à `valider` avec des fichiers préparés |
| **2. Validation dans le chat** | `validation.py`, `presenter`, `valider`, garde-fou ; `approuver.py` supprimé | une vraie conversation d'essai valide par « Oui » ; un « Non », un silence et un modèle modifié après présentation sont refusés ; plus aucun terminal ; les anciennes validations se lisent encore |
| **3. Questions** | classement, plafond de 8, tableau unique ; `hypotheses.py` et `controles.py` simplifiés | une neuvième question est refusée |
| **Point de contrôle** | un essai réel sur un petit projet, 3 $ au plus | parcours complet sans blocage ; sinon, corriger ici avant d'aller plus loin |
| **4. Dépendances** | champ obligatoire pour les nouveaux projets, matrice, troisième forme normale | l'exemple fourni détecte une dépendance mal placée |
| **5. Schéma neutre complet** | tableau de la section 6 dans `mld.py` et le format du schéma | aucun des défauts de l'audit ne revient sur la copie d'un vrai projet |
| **6. Conversion par l'agent** | casquette `dba`, fiches des bases, comparaison du script au schéma, évolution | SQL Server, BigQuery, MongoDB et une base « Autre » donnent un script conforme ; une colonne retirée du script exprès est vue |
| **7. Livrables et garde-fou** | rapport d'une page, dossier court, annexes ; lectures autorisées ; README en trois langues | copier depuis `markdown/` passe, écrire dedans est refusé |
| **8. Preuve** | un petit projet et un vrai projet, trois essais | le tableau de la section 10 est rempli avec des mesures |

Le retrait des relectures et des phrases est dans le lot 1 : plus tard, le parcours appellerait des agents disparus. Les lots 4 à 6 sont indépendants entre eux.

**Si la session s'arrête :** la section 12 est tenue à jour à chaque commit. Une session neuve la lit et reprend là.

### Précautions

- Un vrai projet n'est **jamais modifié** : les essais se font sur une copie jetable, hors du dépôt.

- **Un projet passé s'oublie** (demande de l'utilisateur) : ni son nom ni son contenu ne restent dans le plan, le code, les documents ou la mémoire.

- Les user stories de `/reverse-base` et leurs contrôles, comme la migration des anciens projets, restent les mêmes ; seul change celui qui les écrit.

- **Anciens projets :** tout champ ajouté à un schéma est facultatif, et les nouvelles exigences ne valent que si `cadrage.parcours` vaut 2. Sinon, les empreintes changeraient et des validations déjà données tomberaient. À vérifier sur une copie : rien n'est à revalider.

- **Dépense des essais :** 3 $ au plus par petit essai, 36 $ au plus en tout, point de contrôle compris. Le script coupe à ces montants. Le travail de refonte lui-même n'est pas compté ici.

## 9 bis. État vérifié le 30 décembre 2026

Avant la suppression de `tests/`, à la demande de l'utilisateur, la suite donnait 2 556 réussites, 10 échecs ou erreurs et 713 tests ignorés. Les 10 venaient d'un serveur arrêté et d'un projet d'exemple absent, pas du moteur. Le répertoire reste dans l'historique git, commit `b7e079e`.

**Sur cette machine**, la suite a été relancée le 30 décembre 2026 avant son retrait : 2 930 réussites, 20 échecs ou erreurs et 1 011 tests ignorés. Les 20 viennent de pilotes ou de serveurs de base absents. Elle reste dans git, commit `a3bf55e`.

## 10. Le produit est réussi si

| Mesure | Avant | Cible | Chat seul |
|---|---|---|---|
| Premier diagramme | plus de 5 h | 15 min au plus | environ 10 min, script compris |
| Questions | 110 | 8 au plus, et un tableau | 0 |
| Validations | 7 | 1 | 0 |
| Sous-agents | 13 | 0 | 0 |
| Coût d'un vrai projet | environ 33 $ | 6 $ au plus | 2,91 $ |
| Contexte maximal | 325 000 jetons | 120 000 | non relevé |
| Consignes chargées | environ 80 Ko | 25 Ko au plus | 1 Ko |
| Écarts avec vos décisions | 0 | 0 | 8 au moins |
| Défauts SQL de l'audit | 8 | 0 | 0 |
| Script comparé au schéma validé | oui | oui | non |

**Où se gagne la différence.** Dans les essais de comparaison, un chat seul obtient 10,5 à 11 points sur 12 et n'oublie aucune règle, mais fait 6 à 10 suppositions sans les signaler. SDD-DB ne gagnera donc pas en « modélisant mieux ». Il gagne sur quatre points : suppositions affichées, script conforme au schéma validé, décisions tenues, évolution sans perte cachée. Ce qui n'aide aucun des quatre est retiré. Mesure ajoutée au lot 8 : **0 supposition non signalée**.

Le lot 8 se joue **trois fois** : un seul essai ne prouve rien. Si le coût ou la qualité manque la cible, on le dit, avec les chiffres.

## 11. Décisions définitives

L'utilisateur a délégué tous les choix techniques le 30 décembre 2026. **Pendant l'exécution, ne lui poser aucune question de conception** : choisir le plus rapide, le moins cher et le plus fiable, noter la décision ici, continuer jusqu'au lot 8. Un commit local par lot, sur la branche `refonte-agent-unique` ; aucun push.

| N° | Décision | Pourquoi |
|---|---|---|
| 1 | *Remplacée par la décision 23.* L'agent convertit le schéma en script, pour toutes les bases ; les anciens traducteurs ne servent plus qu'aux anciens projets et ne s'enrichissent plus | demande de l'utilisateur : une seule façon de faire, toutes les bases, rien à installer |
| 2 | Un seul parcours, pas de « mode complet » à côté | deux parcours à maintenir coûteraient plus que le gain |
| 3 | Une relecture isolée seulement avec `exigence: forte` | conforme à « un seul agent », sans l'interdire aux projets sensibles |
| 4 | Une contradiction en trop peut être acceptée dans le tableau | sinon le plafond de 8 ne tient pas |
| 5 | `/reverse-base` passe aussi à l'agent unique ; ses contrôles ne changent pas | demande de l'utilisateur : « un seul agent général, avec des skills, pour la modélisation, la reverse, tout » |
| 6 | Le pilote Oracle s'installe par `pip`, comme les autres | ses fichiers compilés ne sont pas dans git et ne valent que pour une version de Python ; seule `/reverse-base` s'en sert |
| 7 | *Remplacée par la décision 24.* Aucun essai sur un serveur : le script est comparé au schéma validé, par lecture | rapide, gratuit, pareil pour toutes les bases |
| 8 | Valider le schéma neutre, pas le script | changer ou ajouter une base ne redemande aucune validation |
| 9 | Garder la signature des validations | c'est une garantie que le chat n'a pas |
| 10 | Un essai réel dès la fin du lot 3 | découvrir un mauvais parcours au lot 8 coûterait toute la refonte |
| 11 | Pas de répertoire `tests/` | demande de l'utilisateur ; des essais jetables suffisent à vérifier chaque lot |
| 12 | Le script est lu par un petit lecteur maison, pas par une bibliothèque SQL | rien à installer, et il lit aussi une base « Autre » |
| 13 | Une source s'écrit en une ligne (`"SRC-001: citation"`) et une valeur ordinaire ne s'écrit pas | l'agent écrit moins, donc plus vite et moins cher |
| 14 | Les `liens` du dictionnaire sont facultatifs dans le nouveau parcours | le modèle les dit déjà ; les écrire deux fois coûte |
| 15 | En NoSQL, le nombre maximum d'éléments d'une liste est demandé au modélisateur, qui l'écrit en hypothèse | un nombre inventé en silence finirait dans le script |
| 16 | Les lots 1 à 6 sont dans un seul commit | le parcours, la validation et la conversion s'appellent entre eux : séparés, aucun ne marcherait seul |
| 17 | Tout le format du premier lot s'obtient en une commande, `format tout` | l'essai réel a montré des allers-retours inutiles |
| 18 | ORM et IDEF1X ne sont pas ajoutés | ORM demande un autre modèle (faits élémentaires, sans attribut) et reste peu utilisé ; IDEF1X est une vue du schéma physique, déjà dessiné en patte d'oie. À revoir si un client l'exige |
| 19 | Une clé étrangère se nomme par la table visée, puis le rôle (`agent_retour_id`) | le rôle seul faisait croire à une autre table |
| 20 | `/modeliser` tourne en effort moyen | l'essai réel a dépensé l'essentiel de son budget à réfléchir avant d'écrire |
| 21 | Un nom de table ou de colonne perd ses articles (`nom`, `prix_par_jour`, `point_location_id`) | « nom de l'accessoire » donnait `nom_de_l` |
| 22 | Prix, coût, tarif et caution ne sont jamais négatifs ; un montant peut l'être | un avoir est un montant négatif |
| 23 | Les traducteurs sont rebranchés : le moteur écrit les tables en SQL Server, PostgreSQL, MySQL et Oracle, et tout le script en MongoDB, Firestore et DynamoDB quand le projet n'a pas de base SQL | demande de l'utilisateur, le 31 décembre 2026 ; un script écrit par l'IA peut porter des fautes de logique que la lecture ne voit pas |
| 24 | Le moteur essaie un script sur une base jetable, avec Docker ou les programmes déjà installés ; sans eux, il le dit | « conforme » ne prouve pas que le script s'exécute |
| 25 | Quand toutes les bases sont NoSQL, l'utilisateur valide un diagramme de documents ; le modèle Merise ou UML devient une annexe. Une copie se demande toujours | demande de l'utilisateur, le 31 décembre 2026 ; un modèle conceptuel ne dit ni ce qui est imbriqué, ni ce que coûte un écran |

## 12. Avancement

Les essais se font sur des copies jetables. Aucun projet n'est cité ici.

| Lot | État | Notes |
|---|---|---|
| 0 | fait | garde-fou sans `SDDM_DEV` ; huit fichiers du moteur ne se lisaient qu'avec Python 3.12 ou plus, alors que le README promet 3.10 : corrigés ; `tests/` retiré |
| 1 | fait | six casquettes, chacune sous 4 Ko, reverse compris ; un ancien projet se lit encore |
| 2 | fait | un vrai « Oui », donné dans la fenêtre de questions, accepté dans deux essais ; depuis, seule une réponse entière à la question qui montre le repère compte |
| 3 | fait | deux lots de quatre, puis un tableau ; une neuvième question n'est jamais posée ; une réponse à une question jamais montrée est refusée |
| 4 | fait | obligatoires pour un nouveau projet, matrice, donnée mal rangée signalée |
| 5 | fait | les défauts de la section 6 sont traités |
| 6 | fait | scripts SQL Server, BigQuery et DuckDB (« Autre ») déclarés conformes, script abîmé refusé ; scripts PostgreSQL et MongoDB écrits et déclarés conformes en essai réel, jamais exécutés ; comparaison d'évolution vérifiée, son accord dans le chat non essayé |
| 7 | fait | essais réels, puis deux relectures par des agents neufs ; leurs défauts vérifiés sont corrigés |
| 8 | **en partie** | un parcours complet mesuré d'une traite sur trois prévus : le budget d'essai (36 $) est atteint |
| 9 | fait | audit général, fautes corrigées en SQL et en NoSQL, traducteurs et essais réels rebranchés ; résultats dans le README |
| 10 | **en partie** | diagramme de documents, fiche du développeur, écritures, copies soumises à question, clés composées ; restent les sous-collections, les droits d'accès par utilisateur, le tableau des clés DynamoDB et Cassandra |

### Mesures du parcours complet (lot 8, un seul essai)

Projet fictif de quatorze tables, deux bases, utilisateur simulé, avant les corrections de la seconde relecture.

| Mesure | Cible | Obtenu | |
|---|---|---|---|
| Modèle prêt à valider | 15 min au plus | environ 14 min | tenu |
| Documents aux deux scripts | non fixée | 20 min 40 | |
| Questions | 8 au plus, et un tableau | 11 en tout : 3 au départ, 2 contradictions, le tableau, 2 fois la validation, 3 dues à une erreur de l'utilisateur simulé | tenu pour les questions de modélisation |
| Validations | 1 | 1 | tenu |
| Sous-agents | 0 | 0 | tenu |
| Coût | 6 $ au plus | 6,42 $ | **manqué de peu** |
| Contexte maximal | 120 000 jetons | environ 164 000 | **manqué** |

Trois autres essais se sont arrêtés avant la fin : budget, défaut du moteur, modification du moteur pendant l'essai. Les deux contradictions placées dans les documents ont été trouvées à chaque essai complet.

### Ce que la seconde relecture a corrigé

- Un contrôle SQL se compare par son sens, essayé sur des valeurs : `<= 0` au lieu de `>= 0`, une valeur en trop ou un `NOT IN` ne passent plus. Types, valeurs par défaut, numéros automatiques, index partiels et triggers aussi.
- Le rapport montre toutes les lignes `NON GARANTI`, et les références que MongoDB ne vérifie pas.
- Un accord ne compte que s'il est entier et répond à la question qui montre le repère ; le tableau d'hypothèses a le sien.
- L'évolution garde le même repère d'un lancement à l'autre, et voit une patte retirée, une précision réduite ou une formule changée.
- Une contradiction tranchée ne laisse plus deux règles contraires dans le dossier.
- Une mise à jour de l'outil ne défait plus une validation.

### Limites connues

- Pour un script NoSQL écrit par l'IA, le contrôle cherche surtout des noms.
- La logique d'une vue ou d'un trigger écrits par l'IA n'est pas vérifiée.
- Une entité identifiée par rapport à un parent auquel elle est reliée deux fois est refusée, sans remède proposé.

Non-régression : les anciens tests, relancés dans une copie jetable sur le nouveau moteur. Reverse : 507 réussites, 13 échecs qui cherchent les anciens noms d'agents. Le reste échoue surtout sur le nom des étapes et des fonctions remplacées ; les échecs hors de ce cas ont été lus par groupes, et trois vrais défauts en ont été corrigés.
