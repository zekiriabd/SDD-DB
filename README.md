# SDD-DB

**English** · [Français](README.fr.md) · [العربية](README.ar.md)

![License](https://img.shields.io/badge/license-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)

**From business rules to a script for every database you choose, with a single approval of the model.**

SDD-DB is an agentic database designer. Give it your business rules, documents and screens: it reads everything, proposes a Merise or UML model, asks at most eight questions, then writes the script for each database you want. It can also read an existing database and turn it into user stories.

> **The AI proposes, scripts verify, you decide.**
> A single agent changes hats as it goes: analyst, modeler, controller, DBA. A Python engine computes the schema, then compares each script with what you approved.

## Video presentation

[![Watch the SDD-DB video presentation](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Watch the video presentation on YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19). It shows an earlier version: the process is shorter today.

## Why SDD-DB

- **No silent guesses.** Whatever your sources do not say becomes a question or a written assumption that you accept or correct.
- **Contradictions are never hidden.** You settle them, never the AI.
- **Everything is traceable.** Every entity, attribute and rule cites its source: a document extract, a rule or one of your answers.
- **One approval, in the conversation.** You look at the drawing and answer "Oui" (yes). Nothing to type in a terminal.
- **The script is compared with the approved schema, then tried.** A forgotten column, a changed key or a missing check is refused. When the machine allows it, the script is also run on a throwaway database. Whatever the database cannot guarantee is written in the report.
- **Any database, several at once.** The same approved schema serves them all.

## How it works

```mermaid
flowchart LR
    A[Rules, documents,<br/>screens] --> B[Complete draft:<br/>dictionary and model]
    B --> C[Eight questions at most,<br/>then one table]
    C --> D{{You approve<br/>the model}}
    D --> E[One script per<br/>chosen database]
    E --> F[Comparison with the schema,<br/>then a trial if possible]
```

## Quick start

You need Python 3.10 or later, and Claude Code. Codex and Gemini CLI are supported experimentally.

```
python -m pip install jsonschema lxml python-docx openpyxl pdfplumber
python bootstrap.py
```

Then open Claude Code in this folder and type `/demarrer`.

> The tool currently talks to you in French: commands, questions and reports.

## Commands

| Command | Purpose |
|---|---|
| `/demarrer` | **start here**: asks what you want to do, then launches the right process |
| `/modeliser <project>` | the whole process, from need to script, or the rest of a project already started |
| `/modifier <project>` | changes an approved model without touching the rest |
| `/statut <project>` | shows where the project stands |
| `/reverse-base <connection>` | reads an existing database and writes its user stories |

## Designing a new database

1. Drop your files in `projets/<project>/entrees/`, or simply describe your need.
2. Choose Merise or UML, and one or more databases.
3. Answer the questions, eight at most, then accept or correct the table of assumptions.
4. Look at the drawings and answer "Oui" to approve the model.
5. Collect the result in `projets/<project>/sortie/`. Start with `rapport.md`.

| Folder in `entrees/` | Content |
|---|---|
| `regles` | business rules, notes, specifications |
| `documents` | invoices, slips, Excel or CSV files |
| `ecrans-cibles` | desired mock-ups, as HTML or images |
| `ecrans-legacy` | screenshots of the old application |
| `bases-legacy` | SQL script of the old database, without data |

Formats read: Word (`.docx`), Excel (`.xlsx`), PDF, CSV, text, Markdown, HTML and images. Do **not** put any real customer data there.

Each approval is signed on your machine, in `~/.sddm/`. A project approved on another machine is therefore not recognised: the tool shows you its history and asks whether those approvals are really yours.

**Does your database already exist?** After an approved change, the tool lists what changes and what it costs: data lost, values to provide, rows to check, protections removed. It then writes an evolution script, which you try on a copy.

## Understanding an existing database

1. Create the file `.sddm/connexions.env` in your **home folder** (`C:\Users\<name>\.sddm\connexions.env` on Windows), outside the project, then add a line: `ventes = <connection string>`. Sample lines are in `connexions.exemple.env`. The AI is not allowed to open this file. Use a **read-only** account.
2. Type `/reverse-base ventes`.
3. Read the user stories in `projets/<database name>/us/`.

Each procedure, function, view or trigger gives one user story, and each of its criteria cites the SQL lines that prove it. Only the simplest objects (a list without conditions) are described without AI. The process stops there: it does not produce features.

- **The database is never modified**: only catalog reads are sent. No data from your tables is read.
- **The SQL code of your objects is sent to the AI** you use. Check that you are allowed to do so.
- A database with only tables gives no user story: its rules live in the application.
- Run again later, the command only redoes the objects that changed.

Drivers to install for this command: `pyodbc` for SQL Server, `psycopg2-binary` for PostgreSQL, `oracledb` for Oracle, `cryptography` for MySQL 8. Oracle has not yet been tried on a real database.

### When every chosen database is NoSQL

What you approve is then a **document model**, not tables:

- a diagram of the collections: what is embedded, what is referenced, what is copied;
- a developer sheet: the cost of each screen in requests, what each write must update, the fields with the types of your database, one JSON example per collection, the indexes, and the rules left to the application;
- the conceptual model (Merise or UML), only as an appendix.

Data is copied into another document only if a screen needs it, and only after a question to you. For now, the drawing covers neither subcollections nor the access rights of each user.

## Supported databases

| Family | Databases |
|---|---|
| SQL, constraints enforced by the database | SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite |
| Analytical SQL | BigQuery, Snowflake, Redshift, Databricks |
| NoSQL | MongoDB, Firestore, DynamoDB, Cassandra |
| Other | any other database, SQL or NoSQL: give its name |

Analytical databases often declare keys without enforcing them. The report then lists, item by item, what remains to be checked at load time.

Who writes the script?

| Database | Written by | Real trial |
|---|---|---|
| SQL Server, PostgreSQL, MySQL, Oracle | the engine writes tables, keys, checks, indexes, life cycles and locks; the AI adds views and special rules | possible |
| MongoDB, DynamoDB, Firestore, in a project with no SQL database | the engine writes everything | possible |
| All others, and NoSQL next to a SQL database | the AI writes everything, the engine compares | no |

To design, the tool never connects to your databases. Only `/reverse-base` reads one of your databases, at your request.

### Trying the scripts

The trial runs on a temporary server that the tool starts on your machine, then stops. It uses Docker if present, otherwise the programs already installed. It installs nothing and does not touch your own server.

| Database | You need |
|---|---|
| SQL Server | LocalDB (Windows) and `pyodbc`; the tool creates its own instance there, `SddModelisation`, which stays in place |
| PostgreSQL | PostgreSQL installed and `psycopg2-binary` |
| MySQL | MySQL Server installed and `cryptography` |
| MongoDB | MongoDB Server and `mongosh` installed, and `pymongo` |
| DynamoDB | Java and the official emulator |
| Firestore | Java and the official emulator, the one from `firebase-tools` |
| Oracle | Docker and `oracledb` |

Without these, the script is still delivered, and the report says "non exécuté" (not executed).

## What "compliant" means

**Compliant** ("conforme"): the engine read the text of the script. In SQL, tables, columns, types, keys, constraints and indexes are those of the approved schema. For a view or a trigger written by the AI, it checks the columns, the events and the values mentioned, **not the logic**. For a NoSQL database whose script the AI wrote, it only looks for the names.

**Executed without error** ("exécuté sans erreur"): the script also ran on an empty database, and the engine read back the structure it created. This proves neither the logic of the rules written by the AI, nor the speed with your data.

The report says, database by database, which of the two applies. In all cases, have a DBA review the script before production. A rule missing from the model stays missing.

## What is proven, and what is not

Trials of 31 December 2026, on a small fictional project of ten tables, a veterinary clinic:

| Database | Trial | Result |
|---|---|---|
| SQL Server, PostgreSQL 18, MySQL 8.4 | script executed, then 48 series of writes, valid or invalid | 48 out of 48 judged as expected, on each database |
| MongoDB 8.0 | script executed, then 19 cases | 17 held by the database, 2 left to the application, as announced |
| Firestore, emulator | rules loaded, then 19 cases | 15 held by the rules, 4 left to the application, as announced |
| DynamoDB, emulator | tables created, then 19 cases | the database only checks the key: 13 cases left to the application, as announced |

The full path, from documents to scripts, has been measured in one go only **once**, on another fictional project (fourteen tables, PostgreSQL and MongoDB, simulated user): about 20 minutes, $6.40, eleven questions, one approval. The tool has changed a lot since: these figures need to be measured again.

Still to be proven:

- running a script for Oracle, MariaDB, SQLite, Cassandra or an analytical database;
- a real large project: only forty tables made by repetition were created, on SQL Server, PostgreSQL and MySQL;
- evolving a database from start to finish, with your approval in the chat;
- `/reverse-base` with a real AI since the move to a single agent;
- Codex and Gemini CLI.

## Developing SDD-DB

| Folder | Content |
|---|---|
| `.sddm/` | the source: engine, hats, commands, formats |
| `.claude/`, `.agents/`, `.gemini/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | generated by `bootstrap.py`, do not edit |
| `projets/` | your projects |

The AI may modify the application when you ask it to. A guard always protects your passwords, your approvals and the files computed by the engine in `projets/`. It verifies your "Oui" in Claude Code; **under Codex and Gemini CLI, this check does not exist**.

```
python bootstrap.py          # after every change in .sddm/
```

`bootstrap.py` refuses instructions that are too long: a hat fits in 4 KB.

## License

SDD-DB is released under the [Apache 2.0 license](LICENSE). Parts taken from other projects keep their original license, listed in `.sddm/licences/`.
