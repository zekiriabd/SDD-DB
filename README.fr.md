# SDD-DB

[English](README.md) · **Français** · [العربية](README.ar.md)

![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Bases](https://img.shields.io/badge/bases-SQL%20Server%20%7C%20PostgreSQL%20%7C%20MySQL%20%7C%20Oracle%20%7C%20MongoDB%20%7C%20Firestore%20%7C%20DynamoDB-informational)

**De vos règles métier à un script de base de données testé, en validant chaque étape.**

SDD-DB est un concepteur de bases de données agentique. Donnez-lui vos règles, documents et écrans : il pose les questions qui manquent, propose un modèle Merise ou UML, puis génère le script de la base et le teste sur une base jetable. Il sait aussi lire une base existante et en tirer des user stories.

> **L'IA propose, des scripts vérifient, vous décidez.**
> L'IA n'écrit jamais le SQL. Un moteur Python le produit à partir du modèle que vous avez validé.

## Présentation en vidéo

[![Voir la présentation vidéo de SDD-DB](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Voir la présentation vidéo sur YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

## Pourquoi SDD-DB

- **Aucune supposition silencieuse.** Ce que vos sources ne disent pas devient une question, ou une hypothèse écrite que vous acceptez ou corrigez.
- **Une contradiction arrête le parcours.** C'est vous qui tranchez, jamais l'IA.
- **Tout est traçable.** Chaque entité, attribut et règle cite sa source : un extrait de document, une règle ou une de vos réponses.
- **Vous signez trois fois.** Le dictionnaire, le modèle et le schéma physique sont validés par vous, dans votre propre terminal.
- **Le script est testé, pas seulement écrit.** Il est joué sur une base jetable, avec des cas autorisés et des cas interdits.
- **Merise ou UML, relationnel ou NoSQL.** Même parcours, mêmes contrôles ; seuls changent les mots et le dessin.

## Comment ça marche

```mermaid
flowchart LR
    A[Règles, documents,<br/>écrans] --> B[Questions<br/>et hypothèses]
    B --> C{{Vous validez<br/>le dictionnaire}}
    C --> D[Modèle Merise<br/>ou UML]
    D --> E{{Vous validez<br/>le modèle}}
    E --> F[Script généré<br/>et testé]
    F --> G{{Vous validez le<br/>schéma physique}}
```

Un exemple complet est fourni dans [projets/gestion-stock](projets/gestion-stock) : documents sources, modèle, script SQL Server, tests et rapport. Toutes ses données sont fictives.

## Démarrage rapide

Il faut Python 3.10 ou plus, et Claude Code. Codex et Gemini CLI sont pris en charge à titre expérimental.

```
python -m pip install jsonschema lxml python-docx pyodbc openpyxl pdfplumber
python bootstrap.py
```

Pour tester les scripts PostgreSQL, ajoutez `psycopg2-binary`. Les pilotes MySQL et Oracle sont fournis.

Ouvrez ensuite Claude Code dans ce dossier et tapez `/demarrer`.

## Commandes

| Commande | Rôle |
|---|---|
| `/demarrer` | **pour commencer** : demande ce que vous voulez faire, puis lance le bon parcours |
| `/modeliser <projet>` | tout le parcours, du besoin au script |
| `/analyser <projet>` | s'arrête quand le dictionnaire est validé |
| `/generer <projet>` | reprend, du modèle au script |
| `/statut <projet>` | montre où en est le projet |
| `/reverse-base <connexion>` | lit une base existante et écrit ses user stories |

## Concevoir une nouvelle base

1. Déposez vos fichiers dans `projets/<projet>/entrees/`, ou répondez simplement aux questions.
2. Répondez aux questions, par lots de quatre au plus, puis acceptez ou corrigez le tableau des hypothèses.
3. Validez trois fois, dans votre terminal : le dictionnaire, le modèle, puis le schéma physique. L'outil vous donne la commande à lancer. En mode rapide, conseillé sous 10 entités, le dictionnaire et le modèle se valident ensemble.
4. Récupérez le résultat dans `projets/<projet>/sortie/`. Commencez par `rapport.md`.

| Dossier de `entrees/` | Contenu |
|---|---|
| `regles` | règles de gestion, notes, cahier des charges |
| `documents` | factures, bons, fichiers Excel ou CSV |
| `ecrans-cibles` | maquettes souhaitées, en HTML ou en image |
| `ecrans-legacy` | captures de l'ancienne application |
| `bases-legacy` | script SQL de l'ancienne base, sans données |

Formats lus : Word (`.docx`), Excel (`.xlsx`), PDF, CSV, texte, Markdown, HTML et images. N'y mettez **aucune donnée réelle de client**.

Chaque validation est signée sur votre poste, dans `~/.sddm/`. Un projet validé avec une ancienne version, ou sur un autre poste, n'est donc pas reconnu : relisez son historique, puis adoptez-le une fois, vous-même :

```
python .sddm/moteur/projet.py versions <projet>
python .sddm/moteur/approuver.py <projet> --adopter
```

## Comprendre une base existante

1. Créez le fichier `.sddm/connexions.env` dans votre **dossier personnel** (`C:\Users\<nom>\.sddm\connexions.env` sous Windows), hors du projet, puis ajoutez une ligne : `ventes = <chaîne de connexion>`. Les modèles de lignes sont dans `connexions.exemple.env`. L'IA n'a pas le droit d'ouvrir ce fichier. Utilisez un compte **en lecture seule**.
2. Tapez `/reverse-base ventes`.
3. Lisez les user stories dans `projets/<nom de la base>/us/`.

Chaque procédure, fonction, vue ou trigger donne une user story, dont chaque critère cite les lignes SQL qui le prouvent. Seuls les objets les plus simples (une liste sans condition) sont décrits sans IA. Le parcours s'arrête là : il ne produit pas de features.

- **La base n'est jamais modifiée** : seules des lectures de catalogue sont envoyées. Aucune donnée de vos tables n'est lue.
- **Le code SQL de vos objets est envoyé à l'IA** que vous utilisez. Vérifiez que vous en avez le droit.
- Une base qui n'a que des tables ne donne aucune user story : ses règles sont dans l'application.
- Relancée plus tard, la commande ne refait que les objets modifiés.

Pilotes : `pyodbc` pour SQL Server, `psycopg2-binary` pour PostgreSQL ; MySQL et Oracle sont fournis. Oracle n'a pas encore été essayé sur une vraie base.

## Bases proposées

La base se choisit à la fin. Toutes restent dans la liste, même si elles ne sont pas installées sur votre poste.

| Base | Ce qui est livré | Pour tester le script |
|---|---|---|
| SQL Server | script SQL | LocalDB |
| PostgreSQL | script SQL | Docker, image `postgres:18-alpine` |
| MySQL | script SQL | Docker, image `mysql:8.4` |
| Oracle | script SQL | Docker, image `container-registry.oracle.com/database/free:latest-lite` |
| MongoDB | plan des documents, script `schema.mongodb.js` | Docker, image `mongo:8.0`, et `pymongo` |
| Firestore | plan des documents, règles et index | outils d'essai à installer, indiqués dans le rapport |
| DynamoDB | plan des documents, tables et lectures | outils d'essai à installer, indiqués dans le rapport |
| Elasticsearch, graphe, séries temporelles… | étude et modèle validé | pas encore possible |
| Autre base relationnelle | schéma neutre, sans script | pas encore possible |

Si une base de la liste n'est pas installée, ses fichiers sont quand même écrits. Le rapport indique alors **« Non testé »** et la raison. Essayez-les sur une vraie base avant de les utiliser.

Pour ses essais, l'outil ne se connecte jamais à vos bases : il crée une base jetable, puis la supprime. Seul `/reverse-base` lit une de vos bases, à votre demande.

## Ce que « testé » veut dire

Le script a été joué sur une base jetable, sa structure a été relue, et les cas autorisés et interdits ont donné le résultat attendu. Cela prouve que la base suit **le modèle validé**. Une règle oubliée dans le modèle reste oubliée : faites relire le résultat par un DBA avant la production.

## Ce qui n'est pas encore prouvé

Nous préférons vous le dire. État au 29 décembre 2026.

- **La qualité du travail de l'IA** : pas encore mesurée. Quatre parcours ont été lancés, aucun n'est allé jusqu'au modèle. Voir [tests/evaluation/README.md](tests/evaluation/README.md).
- **Oracle** : script écrit, jamais essayé sur une vraie base.
- **MongoDB, DynamoDB et Firestore** : nos modèles d'essai passent sur MongoDB 8.0 et sur les émulateurs officiels de DynamoDB et de Firestore, pas sur les services en ligne. L'émulateur de Firestore ne vérifie pas les index.
- **`/demarrer`** : jamais joué avec une vraie IA.
- **Droits « chacun ses lignes »** : pas prouvés quand la colonne fait moins de 29 caractères, car le nom du compte d'essai n'y tient pas. Le rapport le dit.

## Développer SDD-DB

| Dossier | Contenu |
|---|---|
| `.sddm/` | la source : moteur, consignes, agents, formats |
| `.claude/`, `.agents/`, `.gemini/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | générés par `bootstrap.py`, à ne pas modifier |
| `projets/` | vos projets |
| `tests/` | tests du moteur, dont les projets d'exemple `exemple` et `commandes`, et projets d'évaluation de l'IA |

Un garde-fou empêche l'IA de modifier l'application pendant un projet. Pour développer, ouvrez la session avec la variable d'environnement `SDDM_DEV=1`, puis retirez-la avant de reprendre un projet.

```
python bootstrap.py          # après chaque changement dans .sddm/
python -m pytest -q          # toute la suite
```

Les tests qui demandent une base absente sont ignorés, et la fin de la suite les liste.

Pour dépenser moins, l'outil propose de temps en temps une **session neuve** : tapez `/clear`, puis `/modeliser <projet>`. Rien n'est perdu, tout est enregistré dans le projet. Vous pouvez aussi répondre « continue ».

## Licence

SDD-DB est distribué sous [licence Apache 2.0](LICENSE). Les éléments repris d'autres projets gardent leur licence d'origine, citée dans `.sddm/licences/`.
