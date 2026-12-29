# SDD-DB

**English** · [Français](README.fr.md) · [العربية](README.ar.md)

![License](https://img.shields.io/badge/license-Apache%202.0-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Databases](https://img.shields.io/badge/databases-SQL%20Server%20%7C%20PostgreSQL%20%7C%20MySQL%20%7C%20Oracle%20%7C%20MongoDB%20%7C%20Firestore%20%7C%20DynamoDB-informational)

**From business rules to a tested database script, with you approving every step.**

SDD-DB is an agentic database designer. Give it your business rules, documents and screens: it asks the questions that are missing, proposes a Merise or UML model, then generates the database script and tests it on a throwaway database. It can also read an existing database and turn it into user stories.

> **The AI proposes, scripts verify, you decide.**
> The AI never writes the SQL. A Python engine produces it from the model you approved.

## Video presentation

[![Watch the SDD-DB video presentation](https://img.youtube.com/vi/Mc8gRIg_M1Y/hqdefault.jpg)](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

▶ [Watch the video presentation on YouTube](https://www.youtube.com/watch?v=Mc8gRIg_M1Y&list=PLRBNX51aep04&index=19)

## Why SDD-DB

- **No silent guesses.** Whatever your sources do not say becomes a question or a written assumption that you accept or correct.
- **Contradictions stop the process.** You settle them, never the AI.
- **Everything is traceable.** Every entity, attribute and rule cites its source: a document extract, a rule or one of your answers.
- **You sign three times.** The data dictionary, the model and the physical schema are each approved by you, in your own terminal.
- **The script is tested, not just written.** It runs on a throwaway database, with allowed and forbidden cases checked.
- **Merise or UML, relational or NoSQL.** Same process, same checks; only the vocabulary and the drawing change.

## How it works

```mermaid
flowchart LR
    A[Rules, documents,<br/>screens] --> B[Questions<br/>and assumptions]
    B --> C{{You approve<br/>the dictionary}}
    C --> D[Merise or UML<br/>model]
    D --> E{{You approve<br/>the model}}
    E --> F[Script generated<br/>and tested]
    F --> G{{You approve the<br/>physical schema}}
```

A complete worked example is included in [projets/gestion-stock](projets/gestion-stock): source documents, model, SQL Server script, tests and report. All its data is fictitious.

## Quick start

You need Python 3.10 or later, and Claude Code. Codex and Gemini CLI are supported experimentally.

```
python -m pip install jsonschema lxml python-docx pyodbc openpyxl pdfplumber
python bootstrap.py
```

To test PostgreSQL scripts, add `psycopg2-binary`. The MySQL and Oracle drivers are bundled.

Then open Claude Code in this folder and type `/demarrer`.

> The tool currently talks to you in French: commands, questions and reports.

## Commands

| Command | What it does |
|---|---|
| `/demarrer` | **start here**: asks what you want to do, then runs the right workflow |
| `/modeliser <project>` | the whole workflow, from the need to the script |
| `/analyser <project>` | stops once the data dictionary is approved |
| `/generer <project>` | resumes, from the model to the script |
| `/statut <project>` | shows where the project stands |
| `/reverse-base <connection>` | reads an existing database and writes its user stories |

## Design a new database

1. Drop your files in `projets/<project>/entrees/`, or simply answer the questions.
2. Answer the questions, in batches of four at most, then accept or correct the table of assumptions.
3. Approve three times, in your terminal: the dictionary, the model, then the physical schema. The tool gives you the command to run. In fast mode, recommended under 10 entities, the dictionary and the model are approved together.
4. Collect the result in `projets/<project>/sortie/`. Start with `rapport.md`.

| Folder in `entrees/` | Content |
|---|---|
| `regles` | business rules, notes, specifications |
| `documents` | invoices, order forms, Excel or CSV files |
| `ecrans-cibles` | wanted mock-ups, as HTML or images |
| `ecrans-legacy` | screenshots of the old application |
| `bases-legacy` | SQL script of the old database, without data |

Formats read: Word (`.docx`), Excel (`.xlsx`), PDF, CSV, text, Markdown, HTML and images. Put **no real customer data** in them.

Each approval is signed on your machine, in `~/.sddm/`. A project approved with an older version, or on another machine, is therefore not recognised: review its history, then adopt it once, yourself:

```
python .sddm/moteur/projet.py versions <project>
python .sddm/moteur/approuver.py <project> --adopter
```

## Understand an existing database

1. Create the file `.sddm/connexions.env` in your **home folder** (`C:\Users\<name>\.sddm\connexions.env` on Windows), outside the project, and add a line: `ventes = <connection string>`. Sample lines are in `connexions.exemple.env`. The AI is not allowed to open this file. Use a **read-only** account.
2. Type `/reverse-base ventes`.
3. Read the user stories in `projets/<database name>/us/`.

Each procedure, function, view or trigger gives one user story, and each acceptance criterion cites the SQL lines that prove it. Only the simplest objects (a list with no condition) are described without AI. The workflow stops there: it produces no features.

- **The database is never modified**: only catalog reads are sent. No data from your tables is read.
- **The SQL code of your objects is sent to the AI** you use. Check that you are allowed to do so.
- A database that only has tables gives no user story: its rules live in the application.
- Run again later, the command only redoes the objects that changed.

Drivers: `pyodbc` for SQL Server, `psycopg2-binary` for PostgreSQL; MySQL and Oracle are bundled. Oracle has not yet been tried on a real database.

## Supported databases

The database is chosen at the end. All of them stay in the list, even when they are not installed on your machine.

| Database | What you get | To test the script |
|---|---|---|
| SQL Server | SQL script | LocalDB |
| PostgreSQL | SQL script | Docker, image `postgres:18-alpine` |
| MySQL | SQL script | Docker, image `mysql:8.4` |
| Oracle | SQL script | Docker, image `container-registry.oracle.com/database/free:latest-lite` |
| MongoDB | document plan, `schema.mongodb.js` script | Docker, image `mongo:8.0`, and `pymongo` |
| Firestore | document plan, rules and indexes | test tools to install, listed in the report |
| DynamoDB | document plan, tables and reads | test tools to install, listed in the report |
| Elasticsearch, graph, time series… | study and approved model | not possible yet |
| Other relational database | neutral schema, no script | not possible yet |

When a database of the list is not installed, its files are still written. The report then says **"Non testé"** (not tested) and why. Try them on a real database before using them.

For its tests, the tool never connects to your databases: it creates a throwaway database, then deletes it. Only `/reverse-base` reads one of your databases, at your request.

## What "tested" means

The script was run on a throwaway database, its structure was read back, and the allowed and forbidden cases gave the expected result. This proves that the database follows **the approved model**. A rule forgotten in the model stays forgotten: have a DBA review the result before production.

## Not proven yet

We would rather tell you. Status on 29 December 2026.

- **Quality of the AI's work**: not measured yet. Four runs were started and none reached the model. See [tests/evaluation/README.md](tests/evaluation/README.md).
- **Oracle**: script written, never tried on a real database.
- **MongoDB, DynamoDB and Firestore**: our test models pass on MongoDB 8.0 and on the official DynamoDB and Firestore emulators, not on the online services. The Firestore emulator does not check indexes.
- **`/demarrer`**: never played with a real AI.
- **"Each user sees their own rows" permissions**: not proven when the column is shorter than 29 characters, because the test account name does not fit. The report says so.

## Develop SDD-DB

| Folder | Content |
|---|---|
| `.sddm/` | the source: engine, instructions, agents, formats |
| `.claude/`, `.agents/`, `.gemini/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` | generated by `bootstrap.py`, do not edit |
| `projets/` | your projects |
| `tests/` | engine tests, including the sample projects `exemple` and `commandes`, and the AI evaluation projects |

A guard prevents the AI from modifying the application during a project. To develop, open the session with the environment variable `SDDM_DEV=1`, then remove it before resuming a project.

```
python bootstrap.py          # after each change in .sddm/
python -m pytest -q          # the whole suite
```

Tests that need a missing database are skipped, and the end of the run lists them.

To spend less, the tool sometimes suggests a **fresh session**: type `/clear`, then `/modeliser <project>`. Nothing is lost, everything is saved in the project. You can also answer "continue".

## License

SDD-DB is released under the [Apache License 2.0](LICENSE). Parts reused from other projects keep their original license, listed in `.sddm/licences/`.
