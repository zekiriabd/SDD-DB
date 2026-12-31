# SDD-DB

[English](README.md) · **Français** · [العربية](README.ar.md)

![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**De vos règles métier à un script pour chaque base choisie, en validant le modèle une seule fois.**

SDD-DB est un concepteur de bases de données agentique. Donnez-lui vos règles, documents et écrans : il lit tout, propose un modèle Merise ou UML, pose au plus huit questions, puis écrit le script de chaque base voulue. Il sait aussi lire une base existante et en tirer des user stories.

> **L'IA propose, des scripts vérifient, vous décidez.**
> Un seul agent change de casquette selon l'étape : analyste, modélisateur, contrôleur, DBA. Un moteur Python calcule le schéma, puis compare chaque script à ce que vous avez validé.

## Présentation en vidéo

[![Voir la présentation vidéo de SDD-DB](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Voir la présentation vidéo sur YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19). Elle montre une version précédente : le parcours est plus court aujourd'hui.

## Pourquoi SDD-DB

- **Aucune supposition silencieuse.** Ce que vos sources ne disent pas devient une question, ou une hypothèse écrite que vous acceptez ou corrigez.
- **Une contradiction ne se cache pas.** C'est vous qui tranchez, jamais l'IA.
- **Tout est traçable.** Chaque entité, attribut et règle cite sa source : un extrait de document, une règle ou une de vos réponses.
- **Une seule validation, dans la conversation.** Vous regardez le dessin et vous répondez « Oui ». Rien à taper dans un terminal.
- **Le script est comparé au schéma validé, puis essayé.** Une colonne oubliée, une clé changée ou un contrôle absent est refusé. Quand la machine le permet, le script est aussi exécuté sur une base jetable. Ce que la base ne sait pas garantir est écrit dans le rapport.
- **Toutes les bases, plusieurs à la fois.** Le même schéma validé sert pour chacune.

## Comment ça marche

```mermaid
flowchart LR
    A[Règles, documents,<br/>écrans] --> B[Brouillon complet :<br/>dictionnaire et modèle]
    B --> C[Huit questions au plus,<br/>puis un tableau]
    C --> D{{Vous validez<br/>le modèle}}
    D --> E[Un script<br/>par base choisie]
    E --> F[Comparaison au schéma,<br/>puis essai si possible]
```

## Démarrage rapide

Il faut Python 3.10 ou plus, et Claude Code. Codex et Gemini CLI sont pris en charge à titre expérimental.

```
python -m pip install jsonschema lxml python-docx openpyxl pdfplumber
python bootstrap.py
```

Ouvrez ensuite Claude Code dans ce dossier et tapez `/demarrer`.

## Commandes

| Commande | Rôle |
|---|---|
| `/demarrer` | **pour commencer** : demande ce que vous voulez faire, puis lance le bon parcours |
| `/modeliser <projet>` | tout le parcours, du besoin au script, ou la suite d'un projet commencé |
| `/modifier <projet>` | change un modèle déjà validé, sans toucher au reste |
| `/statut <projet>` | montre où en est le projet |
| `/reverse-base <connexion>` | lit une base existante et écrit ses user stories |

## Concevoir une nouvelle base

1. Déposez vos fichiers dans `projets/<projet>/entrees/`, ou décrivez simplement votre besoin.
2. Choisissez Merise ou UML, et une ou plusieurs bases.
3. Répondez aux questions, huit au plus, puis acceptez ou corrigez le tableau des hypothèses.
4. Regardez les dessins et répondez « Oui » pour valider le modèle.
5. Récupérez le résultat dans `projets/<projet>/sortie/`. Commencez par `rapport.md`.

| Dossier de `entrees/` | Contenu |
|---|---|
| `regles` | règles de gestion, notes, cahier des charges |
| `documents` | factures, bons, fichiers Excel ou CSV |
| `ecrans-cibles` | maquettes souhaitées, en HTML ou en image |
| `ecrans-legacy` | captures de l'ancienne application |
| `bases-legacy` | script SQL de l'ancienne base, sans données |

Formats lus : Word (`.docx`), Excel (`.xlsx`), PDF, CSV, texte, Markdown, HTML et images. N'y mettez **aucune donnée réelle de client**.

Chaque validation est signée sur votre poste, dans `~/.sddm/`. Un projet validé sur un autre poste n'est donc pas reconnu : l'outil vous montre son historique et vous demande si ce sont bien vos validations.

**Votre base existe déjà ?** Après un changement validé, l'outil liste ce qui change et ce que cela coûte : données perdues, valeurs à fournir, lignes à vérifier, protections retirées. Il écrit ensuite un script d'évolution, que vous essayez sur une copie.

## Comprendre une base existante

1. Créez le fichier `.sddm/connexions.env` dans votre **dossier personnel** (`C:\Users\<nom>\.sddm\connexions.env` sous Windows), hors du projet, puis ajoutez une ligne : `ventes = <chaîne de connexion>`. Les modèles de lignes sont dans `connexions.exemple.env`. L'IA n'a pas le droit d'ouvrir ce fichier. Utilisez un compte **en lecture seule**.
2. Tapez `/reverse-base ventes`.
3. Lisez les user stories dans `projets/<nom de la base>/us/`.

Chaque procédure, fonction, vue ou trigger donne une user story, dont chaque critère cite les lignes SQL qui le prouvent. Seuls les objets les plus simples (une liste sans condition) sont décrits sans IA. Le parcours s'arrête là : il ne produit pas de features.

- **La base n'est jamais modifiée** : seules des lectures de catalogue sont envoyées. Aucune donnée de vos tables n'est lue.
- **Le code SQL de vos objets est envoyé à l'IA** que vous utilisez. Vérifiez que vous en avez le droit.
- Une base qui n'a que des tables ne donne aucune user story : ses règles sont dans l'application.
- Relancée plus tard, la commande ne refait que les objets modifiés.

Pilotes à installer pour cette commande : `pyodbc` pour SQL Server, `psycopg2-binary` pour PostgreSQL, `oracledb` pour Oracle, `cryptography` pour MySQL 8. Oracle n'a pas encore été essayé sur une vraie base.

### Quand toutes les bases choisies sont NoSQL

Vous validez alors un **modèle de documents**, pas des tables :

- un diagramme des collections : ce qui est imbriqué, ce qui est relié, ce qui est recopié ;
- une fiche du développeur : le coût de chaque écran en requêtes, ce que chaque écriture doit mettre à jour, les champs avec les types de votre base, un exemple JSON par collection, les index, et les règles laissées à l'application ;
- le modèle du métier (Merise ou UML), en annexe seulement.

Une donnée n'est recopiée dans un autre document que si un écran en a besoin, et après une question à vous. Pour l'instant, le dessin ne couvre ni les sous-collections, ni les droits d'accès de chaque utilisateur.

## Bases proposées

| Famille | Bases |
|---|---|
| SQL, contraintes appliquées par la base | SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite |
| SQL analytique | BigQuery, Snowflake, Redshift, Databricks |
| NoSQL | MongoDB, Firestore, DynamoDB, Cassandra |
| Autre | toute autre base, SQL ou NoSQL : dites son nom |

Les bases analytiques déclarent souvent les clés sans les appliquer. Le rapport dit alors, élément par élément, ce qui reste à contrôler au chargement.

Qui écrit le script ?

| Base | Écriture | Essai réel |
|---|---|---|
| SQL Server, PostgreSQL, MySQL, Oracle | le moteur écrit tables, clés, contrôles, index, cycles de vie et verrous ; l'IA ajoute les vues et les règles particulières | possible |
| MongoDB, DynamoDB, Firestore, dans un projet sans base SQL | le moteur écrit tout | possible |
| Toutes les autres, et le NoSQL à côté d'une base SQL | l'IA écrit tout, le moteur compare | non |

Pour concevoir, l'outil ne se connecte jamais à vos bases. Seul `/reverse-base` lit une de vos bases, à votre demande.

### Essayer les scripts

L'essai se fait sur un serveur temporaire, que l'outil lance sur votre machine puis arrête. Il se sert de Docker s'il est là, sinon des programmes déjà installés. Il n'installe rien et ne touche pas à votre serveur.

| Base | Il faut |
|---|---|
| SQL Server | LocalDB (Windows) et `pyodbc` ; l'outil y crée sa propre instance, `SddModelisation`, qui reste en place |
| PostgreSQL | PostgreSQL installé et `psycopg2-binary` |
| MySQL | MySQL Server installé et `cryptography` |
| MongoDB | MongoDB Server et `mongosh` installés, et `pymongo` |
| DynamoDB | Java et l'émulateur officiel |
| Firestore | Java et l'émulateur officiel, celui de `firebase-tools` |
| Oracle | Docker et `oracledb` |

Sans cela, le script est livré quand même, et le rapport dit « non exécuté ».

## Ce que « conforme » veut dire

**Conforme** : le moteur a lu le texte du script. En SQL, tables, colonnes, types, clés, contraintes et index sont ceux du schéma validé. Pour une vue ou un trigger écrit par l'IA, il vérifie les colonnes, les événements et les valeurs citées, **pas la logique**. Pour une base NoSQL dont l'IA a écrit le script, il cherche seulement les noms.

**Exécuté sans erreur** : le script a aussi tourné sur une base vide, et le moteur a relu la structure créée. Cela ne prouve ni la logique des règles écrites par l'IA, ni la vitesse avec vos données.

Le rapport dit, base par base, laquelle des deux phrases s'applique. Dans tous les cas, faites relire le script par un DBA avant la production. Une règle oubliée dans le modèle reste oubliée.

## Ce qui est prouvé, et ce qui ne l'est pas

Essais du 31 décembre 2026, sur un petit projet fictif de dix tables, une clinique vétérinaire :

| Base | Essai | Résultat |
|---|---|---|
| SQL Server, PostgreSQL 18, MySQL 8.4 | script exécuté, puis 48 séries d'écritures, justes ou fausses | 48 sur 48 jugées comme prévu, sur chaque base |
| MongoDB 8.0 | script exécuté, puis 19 cas | 17 tenus par la base, 2 laissés à l'application, comme annoncé |
| Firestore, émulateur | règles chargées, puis 19 cas | 15 tenus par les règles, 4 laissés à l'application, comme annoncé |
| DynamoDB, émulateur | tables créées, puis 19 cas | la base ne contrôle que la clé : 13 cas laissés à l'application, comme annoncé |

Le parcours complet, des documents aux scripts, n'a été mesuré qu'**une fois** d'une seule traite, sur un autre projet fictif (quatorze tables, PostgreSQL et MongoDB, utilisateur simulé) : environ 20 minutes, 6,40 $, onze questions, une validation. L'outil a beaucoup changé depuis : ces chiffres sont à remesurer.

Restent à prouver :

- l'exécution d'un script Oracle, MariaDB, SQLite, Cassandra ou d'une base analytique ;
- un vrai gros projet : seules quarante tables fabriquées par répétition ont été créées, sur SQL Server, PostgreSQL et MySQL ;
- l'évolution d'une base du début à la fin, avec votre accord dans le chat ;
- `/reverse-base` avec une vraie IA depuis le passage à un seul agent ;
- Codex et Gemini CLI.

## Développer SDD-DB

| Dossier | Contenu |
|---|---|
| `.sddm/` | la source : moteur, casquettes, commandes, formats |
| `.claude/`, `.agents/`, `.gemini/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | générés par `bootstrap.py`, à ne pas modifier |
| `projets/` | vos projets |

L'IA peut modifier l'application quand vous le lui demandez. Un garde-fou protège toujours vos mots de passe, vos validations et les fichiers calculés par le moteur dans `projets/`. Il vérifie votre « Oui » dans Claude Code ; **sous Codex et Gemini CLI, ce contrôle n'existe pas**.

```
python bootstrap.py          # après chaque changement dans .sddm/
```

`bootstrap.py` refuse une consigne trop longue : une casquette tient en 4 Ko.

## Licence

SDD-DB est distribué sous [licence Apache 2.0](LICENSE). Les éléments repris d'autres projets gardent leur licence d'origine, citée dans `.sddm/licences/`.
