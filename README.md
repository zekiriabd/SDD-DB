# SDD-DB

**English** · [Français](README.fr.md) · [العربية](README.ar.md)

![License](https://img.shields.io/badge/license-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**From business rules to a script for every database you choose, with a single approval of the model.**

Provide your rules, documents and screens. SDD-DB reads them, proposes a Merise or UML model, asks you the questions that matter, then writes the script for each database you want, SQL or NoSQL. It can also read an existing database, draw its model and turn it into user stories.

> **The AI proposes, scripts verify, you decide.**

## Video presentation

[![Watch the SDD-DB video presentation](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Watch the video presentation on YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19). It shows an earlier version: the process is shorter today.

## An example

The tool currently talks to you in French: commands, questions, drawings and reports.

**1. You give your rules**, in your own words. Here, for a library:

> A copy of a book has only one loan in progress at a time.
>
> A member has at most five loans in progress.

**2. You approve a drawing**, not code:

![Schema of a library: book, copy, member and loan, with their keys and rules](docs/exemple/schema.svg)

**3. You receive a script** in which the database enforces each rule. Here, for PostgreSQL:

```sql
-- Only one loan in progress per copy
CREATE UNIQUE INDEX "uq_emprunt_exemplaire_id" ON "emprunt" ("exemplaire_id") WHERE "date_retour" IS NULL;
```

The whole example, in French: [the rules](docs/exemple/regles.md), [the Merise model](docs/exemple/modele.svg), [the PostgreSQL script](docs/exemple/postgresql.sql) and [the SQL Server script](docs/exemple/sqlserver.sql). The model was prepared for this page. The engine drew the diagrams and wrote both scripts, which ran without error on empty throwaway databases.

## Why SDD-DB

- **No silent guesses.** Whatever your sources do not say becomes a question, or an assumption that you accept or correct.
- **Contradictions are never hidden.** You settle them, never the AI.
- **Everything is traceable.** Every element cites its source: a document, a rule or one of your answers.
- **The script is compared with the approved schema.** A forgotten column or a changed key is refused.
- **SQL written by the AI is checked before delivery.** A statement that deletes, grants rights, reads a file or leaves the database is refused.
- **Nothing runs without you.** You review the script and run it yourself. If you ask for it, the tool tries it on a temporary database.
- **Limits are written down.** The report says what each database does not guarantee.

```mermaid
flowchart LR
    A[Rules, documents,<br/>screens] --> B[Complete draft:<br/>dictionary and model]
    B --> C[Questions,<br/>then one table]
    C --> D{{You approve<br/>the model}}
    D --> E[One script per<br/>chosen database]
    E --> F[Comparison with the schema,<br/>then a trial if possible]
```

## Quick start

You need Git, Python 3.10 or later, and Claude Code. Codex and Gemini CLI are supported experimentally.

```
git clone https://github.com/zekiriabd/SDD-DB.git
cd SDD-DB
python -m pip install -r requirements.txt
python bootstrap.py
```

Then open Claude Code in this folder and type `/demarrer`. The tool guides you.

| Command | Purpose |
|---|---|
| `/demarrer` | **start here**: asks what you want to do |
| `/modeliser <project>` | designs a database, or resumes a project already started |
| `/modifier <project>` | changes an approved model without touching the rest |
| `/statut <project>` | shows where the project stands |
| `/reverse-base <connection>` | reads an existing database, draws its model and writes its user stories |

## Supported databases

| Family | Databases |
|---|---|
| SQL | SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite |
| Analytical SQL | BigQuery, Snowflake, Redshift, Databricks |
| NoSQL | MongoDB, Firestore, DynamoDB, Cassandra |

You can also name another database. They are not all at the same level: [who writes the script, and what can be tried](docs/bases.md).

## Before you start

- **SDD-DB is young.** Its trials cover small fictional projects, not yet a real large one: [what is proven, and what is not](docs/preuves.md).
- **Have a DBA review the script** before production. A rule missing from the model stays missing.
- **Your documents are read by the AI** you use. Do not put any real customer data in them.

## Documentation

| Page | For |
|---|---|
| [User guide](docs/guide.md) | designing a database, evolving it, understanding an existing one |
| [Databases and trials](docs/bases.md) | knowing what the tool does for your database |
| [Evidence and limits](docs/preuves.md) | deciding whether the tool suits you |
| [Developing SDD-DB](docs/developper.md) | changing the tool |

## License

SDD-DB is released under the [Apache 2.0 license](LICENSE). Parts taken from other projects keep their original license, listed in [`.sddm/licences/`](.sddm/licences/).
