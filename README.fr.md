# SDD-DB

[English](README.md) · **Français** · [العربية](README.ar.md)

![Licence](https://img.shields.io/badge/licence-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**De vos règles métier à un script pour chaque base choisie, en validant le modèle une seule fois.**

Donnez vos règles, vos documents et vos écrans. SDD-DB les lit, propose un modèle Merise ou UML, vous pose les questions utiles, puis écrit le script de chaque base voulue, SQL ou NoSQL. Il sait aussi lire une base existante, dessiner son modèle et en tirer des user stories.

> **L'IA propose, des scripts vérifient, vous décidez.**

## Présentation en vidéo

[![Voir la présentation vidéo de SDD-DB](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Voir la présentation vidéo sur YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19). Elle montre une version précédente : le parcours est plus court aujourd'hui.

## Un exemple

**1. Vous donnez vos règles**, avec vos mots :

> Un exemplaire n'a qu'un seul emprunt en cours à la fois.
>
> Un adhérent a cinq emprunts en cours au plus.

**2. Vous validez un dessin**, pas du code :

![Schéma d'une bibliothèque : livre, exemplaire, adhérent et emprunt, avec leurs clés et leurs règles](docs/exemple/schema.svg)

**3. Vous recevez un script** où chaque règle est tenue par la base. Ici, pour PostgreSQL :

```sql
-- Un seul emprunt en cours par exemplaire
CREATE UNIQUE INDEX "uq_emprunt_exemplaire_id" ON "emprunt" ("exemplaire_id") WHERE "date_retour" IS NULL;
```

Tout l'exemple : [les règles](docs/exemple/regles.md), [le modèle Merise](docs/exemple/modele.svg), [le script PostgreSQL](docs/exemple/postgresql.sql) et [le script SQL Server](docs/exemple/sqlserver.sql). Le modèle a été préparé pour cette page. Le moteur a dessiné les schémas et écrit les deux scripts, qui se sont exécutés sans erreur sur des bases jetables vides.

## Pourquoi SDD-DB

- **Aucune supposition silencieuse.** Ce que vos sources ne disent pas devient une question, ou une hypothèse que vous acceptez ou corrigez.
- **Une contradiction ne se cache pas.** C'est vous qui tranchez, jamais l'IA.
- **Tout est traçable.** Chaque élément cite sa source : un document, une règle ou une de vos réponses.
- **Le script est comparé au schéma validé.** Une colonne oubliée ou une clé changée est refusée.
- **Le SQL écrit par l'IA est contrôlé avant d'être livré.** Un ordre qui efface, donne des droits, lit un fichier ou sort de la base est refusé.
- **Rien ne s'exécute sans vous.** Vous relisez le script et vous le lancez. Si vous le demandez, l'outil l'essaie sur une base temporaire.
- **Les limites sont écrites.** Le rapport dit ce que chaque base ne garantit pas.

```mermaid
flowchart LR
    A[Règles, documents,<br/>écrans] --> B[Brouillon complet :<br/>dictionnaire et modèle]
    B --> C[Questions,<br/>puis un tableau]
    C --> D{{Vous validez<br/>le modèle}}
    D --> E[Un script<br/>par base choisie]
    E --> F[Comparaison au schéma,<br/>contrôle de sécurité]
```

## Démarrage rapide

Il faut Git, Python 3.10 ou plus, et Claude Code. Codex et Gemini CLI sont pris en charge à titre expérimental.

```
git clone https://github.com/zekiriabd/SDD-DB.git
cd SDD-DB
python -m pip install -r requirements.txt
python bootstrap.py
```

Ouvrez ensuite Claude Code dans ce dossier et tapez `/demarrer`. L'outil vous guide.

| Commande | Rôle |
|---|---|
| `/demarrer` | **pour commencer** : demande ce que vous voulez faire |
| `/modeliser <projet>` | conçoit une base, ou reprend un projet commencé |
| `/modifier <projet>` | change un modèle déjà validé, sans toucher au reste |
| `/statut <projet>` | montre où en est le projet |
| `/reverse-base <connexion>` | lit une base existante, dessine son modèle et écrit ses user stories |

## Bases proposées

| Famille | Bases |
|---|---|
| SQL | SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite |
| SQL analytique | BigQuery, Snowflake, Redshift, Databricks |
| NoSQL | MongoDB, Firestore, DynamoDB, Cassandra |

Vous pouvez aussi nommer une autre base. Toutes ne sont pas au même niveau : [qui écrit le script, et ce qui peut être essayé](docs/bases.fr.md).

## À savoir avant de commencer

- **SDD-DB est jeune.** Ses essais portent sur de petits projets fictifs, pas encore sur un vrai gros projet : [ce qui est prouvé, et ce qui ne l'est pas](docs/preuves.fr.md).
- **Faites relire le script par un DBA** avant la production. Une règle oubliée dans le modèle reste oubliée.
- **Vos documents sont lus par l'IA** que vous utilisez. N'y mettez aucune donnée réelle de client.

## Documentation

| Page | Pour |
|---|---|
| [Guide d'utilisation](docs/guide.fr.md) | concevoir une base, la faire évoluer, comprendre une base existante |
| [Bases et essais](docs/bases.fr.md) | savoir ce que l'outil fait pour votre base |
| [Preuves et limites](docs/preuves.fr.md) | juger si l'outil vous convient |
| [Développer SDD-DB](docs/developper.fr.md) | modifier l'outil |

## Licence

SDD-DB est distribué sous [licence Apache 2.0](LICENSE). Les éléments repris d'autres projets gardent leur licence d'origine, citée dans [`.sddm/licences/`](.sddm/licences/).
