# Guide d'utilisation

[English](guide.md) · **Français** · [العربية](guide.ar.md) · [Retour à l'accueil](../README.fr.md)

- [Concevoir une nouvelle base](#concevoir-une-nouvelle-base)
- [Quand toutes les bases choisies sont NoSQL](#quand-toutes-les-bases-choisies-sont-nosql)
- [Faire évoluer une base conçue avec SDD-DB](#faire-évoluer-une-base-conçue-avec-sdd-db)
- [Comprendre une base existante](#comprendre-une-base-existante)

## Concevoir une nouvelle base

1. Tapez `/demarrer`, ou `/modeliser <projet>`.
2. Déposez vos fichiers dans `projets/<projet>/entrees/`, ou décrivez simplement votre besoin.
3. Répondez à deux écrans de questions : Merise ou UML, vos bases, vos documents, puis la clé primaire et l'exécution du script.
4. Répondez aux questions sur le modèle, puis acceptez ou corrigez le tableau des hypothèses.
5. Regardez les dessins et répondez « Oui » pour valider le modèle.
6. Récupérez le résultat dans `projets/<projet>/sortie/`. Commencez par `rapport.md`.

**Combien de questions ?** Huit au plus sur le modèle. S'y ajoutent les choix du départ, le tableau des hypothèses et la validation.

### La clé primaire

Demandée seulement si une base SQL est choisie :

| Choix | Pour qui |
|---|---|
| **Numéro automatique**, par défaut | le plus petit et le plus rapide ; il se devine dans une adresse web |
| **GUID / UUID** | peut être créé hors de la base, et deux bases se fusionnent sans conflit ; deux fois plus gros |
| **Les deux** | un numéro à l'intérieur, un UUID à montrer dehors |

Une table peut faire exception : dites-le simplement. Changez d'avis avant la mise en service : après, l'outil refuse de changer le type d'une clé.

### Qui exécute le script ?

Par défaut, **vous** : l'outil n'exécute rien et n'installe rien. Relisez le script, comparez-le à `mpd.svg`, puis lancez-le.

Juste avant, demandez à l'outil de **vérifier** le script. Il dit si le fichier est bien celui qu'il a contrôlé, ou s'il a été modifié depuis.

Si vous préférez, l'outil essaie le script sur une base temporaire, qu'il supprime ensuite : [ce qu'il faut pour cela](bases.fr.md#essayer-les-scripts).

### Où déposer vos fichiers

| Dossier de `entrees/` | Contenu |
|---|---|
| `regles` | règles de gestion, notes, cahier des charges |
| `documents` | factures, bons, fichiers Excel ou CSV |
| `ecrans-cibles` | maquettes souhaitées, en HTML ou en image |
| `ecrans-legacy` | captures de l'ancienne application |
| `bases-legacy` | script SQL de l'ancienne base, sans données |

Formats lus : Word (`.docx`), Excel (`.xlsx`), PDF, CSV, texte, Markdown, HTML et images. N'y mettez **aucune donnée réelle de client** : l'IA lit ces fichiers.

Si un document contient une phrase qui s'adresse à l'IA, ou un texte invisible, l'outil vous la montre et ne la suit pas. Il ne sait pas le faire dans une image.

### Ce que vous recevez

| Fichier de `sortie/` | Contenu |
|---|---|
| `rapport.md` | **à lire en premier** : les scripts, ce qui a été vérifié, ce que chaque base ne garantit pas |
| un script par base | la création de la base |
| `mcd.merise.svg` ou `mcd.uml.svg` | le modèle du métier |
| `mpd.svg` | les tables, leurs clés et leurs règles |
| `dependances.md` | de quoi dépend chaque donnée |
| `dossier.md` | le dossier de conception complet |

### Vos validations

Chaque validation est signée sur votre poste, dans `~/.sddm/`. Un projet validé sur un autre poste n'est donc pas reconnu : l'outil vous montre son historique et vous demande si ce sont bien vos validations.

### Vous pouvez aussi demander

- un questionnaire à faire remplir par quelqu'un d'autre ;
- l'historique du modèle, la comparaison de deux versions, ou le retour à une version ;
- un départ rapide, sans la relecture du modèle. Par défaut, un second agent, qui n'a rien vu du travail, compare une fois le modèle à vos documents avant les questions. Il prend quelques minutes.

## Quand toutes les bases choisies sont NoSQL

Vous validez alors un **modèle de documents**, pas des tables :

- un diagramme des collections : ce qui est imbriqué, ce qui est relié, ce qui est recopié ;
- une fiche du développeur : le coût de chaque écran en requêtes, ce que chaque écriture doit mettre à jour, les champs avec les types de votre base, un exemple JSON par collection, les index, et les règles laissées à l'application ;
- le modèle du métier (Merise ou UML), en annexe seulement.

Une donnée n'est recopiée dans un autre document que si un écran en a besoin, et après une question à vous. Pour l'instant, le dessin ne couvre ni les sous-collections, ni les droits d'accès de chaque utilisateur.

## Faire évoluer une base conçue avec SDD-DB

1. Demandez le changement avec `/modifier <projet>`, puis validez le nouveau modèle.
2. Demandez le script d'évolution. L'outil liste ce qui change et ce que cela coûte : données perdues, valeurs à fournir, lignes à vérifier, protections retirées.
3. Acceptez ou refusez ces conséquences. Le script est livré ensuite.
4. Essayez-le sur une copie de votre base, avec ses données.

Deux limites :

- **L'outil part du dernier schéma que vous avez validé, pas de la base réelle.** Si quelqu'un a changé la base à la main, il ne le voit pas. Il ne fait pas non plus évoluer une base qu'il n'a pas conçue. Pour repartir d'une ancienne base, déposez son script SQL dans `entrees/bases-legacy/` : c'est alors un nouveau projet.
- **SQL seulement.** Pour une base de documents, c'est à votre application de migrer ses documents.

## Comprendre une base existante

1. Créez le fichier `.sddm/connexions.env` dans votre **dossier personnel** (`C:\Users\<nom>\.sddm\connexions.env` sous Windows), hors du projet. Ajoutez une ligne : `ventes = <chaîne de connexion>`. Les modèles de lignes sont dans [`connexions.exemple.env`](../connexions.exemple.env). L'IA n'a pas le droit d'ouvrir ce fichier. Utilisez un compte **en lecture seule**.
2. Installez le pilote de votre base, avec `python -m pip install` :

   | Base | Pilote |
   |---|---|
   | SQL Server | `pyodbc` |
   | PostgreSQL | `psycopg2-binary` |
   | MySQL 8 | `pymysql cryptography` |
   | Oracle, pas encore essayé sur une vraie base | `oracledb` |

3. Tapez `/reverse-base ventes`.
4. Lisez le modèle de la base dans `projets/<nom de la base>/modele-existant.md`, puis les user stories dans `projets/<nom de la base>/us/`.

Le modèle est tiré des tables et des clés étrangères, sans IA. Il montre ce que la base **impose** et signale ce qui mérite un regard : table sans clé primaire, lien probable sans clé étrangère, table isolée.

Chaque procédure, fonction, vue ou trigger donne une user story, dont chaque critère cite les lignes SQL qui le prouvent. Seuls les objets les plus simples (une liste sans condition) sont décrits sans IA. Le parcours s'arrête là : il ne produit pas de features.

- **La base n'est jamais modifiée** : seules des lectures de catalogue sont envoyées. Aucune donnée de vos tables n'est lue.
- **Le code SQL de vos objets est envoyé à l'IA** que vous utilisez. Vérifiez que vous en avez le droit.
- Une base qui n'a que des tables donne son modèle, mais aucune user story : ses règles sont dans l'application.
- Relancée plus tard, la commande ne refait que les objets modifiés.
