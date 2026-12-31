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
- **The script is compared with the approved schema.** A forgotten column, a changed key or a missing check is refused. Whatever the database cannot guarantee is written in the report.
- **Any database, several at once.** The same approved schema serves them all.

## How it works

```mermaid
flowchart LR
    A[Rules, documents,<br/>screens] --> B[Complete draft:<br/>dictionary and model]
    B --> C[Eight questions at most,<br/>then one table]
    C --> D{{You approve<br/>the model}}
    D --> E[One script per<br/>chosen database]
    E --> F[Comparison with the<br/>approved schema]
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

Drivers to install for this command only: `pyodbc` for SQL Server, `psycopg2-binary` for PostgreSQL, `oracledb` for Oracle, `cryptography` for MySQL 8. Oracle has not yet been tried on a real database.

## Supported databases

| Family | Databases |
|---|---|
| SQL, constraints enforced by the database | SQL Server, PostgreSQL, MySQL, MariaDB, Oracle, SQLite |
| Analytical SQL | BigQuery, Snowflake, Redshift, Databricks |
| NoSQL | MongoDB, Firestore, DynamoDB, Cassandra |
| Other | any other database, SQL or NoSQL: give its name |

Analytical databases often declare keys without enforcing them. The report then lists, item by item, what remains to be checked at load time.

To design, the tool connects to no database and installs none. Only `/reverse-base` reads one of your databases, at your request.

## What "compliant" means

The engine read the text of the script: tables, columns, types, keys, constraints and indexes are those of the approved schema. For a trigger, it checks that it exists and mentions the right values, **not its logic**. For a NoSQL database, it only checks that every name is present.

**The script has not been executed.** Try it on an empty database, and have a DBA review it before production. A rule missing from the model stays missing.

## What is not proven yet

The full path, from documents to scripts, has been measured in one go only **once**, on a small fictional project (fourteen tables, PostgreSQL and MongoDB, simulated user): about 20 minutes, $6.40, eleven questions, one approval. A single run does not prove an average, and fixes made since then have not been measured.

Still to be proven:

- running the scripts on a real database;
- evolving a database from start to finish, with your approval in the chat;
- a NoSQL-only project;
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
