# User guide

**English** · [Français](guide.fr.md) · [العربية](guide.ar.md) · [Back to home](../README.md)

- [Designing a new database](#designing-a-new-database)
- [When every chosen database is NoSQL](#when-every-chosen-database-is-nosql)
- [Evolving a database designed with SDD-DB](#evolving-a-database-designed-with-sdd-db)
- [Understanding an existing database](#understanding-an-existing-database)

The tool currently talks to you in French: commands, questions and reports.

## Designing a new database

1. Type `/demarrer`, or `/modeliser <project>`.
2. Drop your files in `projets/<project>/entrees/`, or simply describe your need.
3. Answer two screens of questions: Merise or UML, your databases, your documents, then the primary key and who runs the script.
4. Answer the questions about the model, then accept or correct the table of assumptions.
5. Look at the drawings and answer "Oui" (yes) to approve the model.
6. Collect the result in `projets/<project>/sortie/`. Start with `rapport.md`.

**How many questions?** Eight at most about the model. The initial choices, the table of assumptions and the approval come on top.

### The primary key

Asked only if you choose an SQL database:

| Choice | Good for |
|---|---|
| **Automatic number**, the default | the smallest and fastest; it can be guessed in a web address |
| **GUID / UUID** | can be created outside the database, and two databases merge without conflict; twice as big |
| **Both** | a number inside, a UUID to show outside |

A table can be an exception: just say so. Change your mind before the database goes live: after that, the tool refuses to change the type of a key.

### Who runs the script?

By default, **you** do: the tool runs nothing and installs nothing. Review the script, compare it with `mpd.svg`, then run it.

Just before, ask the tool to **check** the script ("vérifier"). It says whether the file is the one it checked, or whether it has changed since.

If you prefer, the tool tries the script on a temporary database, which it then deletes: [what this requires](bases.md#trying-the-scripts).

### Where to put your files

| Folder in `entrees/` | Content |
|---|---|
| `regles` | business rules, notes, specifications |
| `documents` | invoices, slips, Excel or CSV files |
| `ecrans-cibles` | desired mock-ups, as HTML or images |
| `ecrans-legacy` | screenshots of the old application |
| `bases-legacy` | SQL script of the old database, without data |

Formats read: Word (`.docx`), Excel (`.xlsx`), PDF, CSV, text, Markdown, HTML and images. Do **not** put any real customer data there: the AI reads these files.

If a document contains a sentence addressed to the AI, or invisible text, the tool shows it to you and does not follow it. It cannot do this inside an image.

### What you receive

| File in `sortie/` | Content |
|---|---|
| `rapport.md` | **read this first**: the scripts, what was checked, what each database does not guarantee |
| one script per database | creates the database |
| `mcd.merise.svg` or `mcd.uml.svg` | the business model |
| `mpd.svg` | the tables, their keys and their rules |
| `dependances.md` | what each piece of data depends on |
| `dossier.md` | the complete design document |

### Your approvals

Each approval is signed on your machine, in `~/.sddm/`. A project approved on another machine is therefore not recognised: the tool shows you its history and asks whether those approvals are really yours.

### You can also ask for

- a questionnaire for someone else to fill in;
- the history of the model, a comparison of two versions, or a return to a version;
- a quick start, without the model review. By default a second agent, which has seen none of the work, compares the model with your documents once, before the questions. It takes a few minutes.

## When every chosen database is NoSQL

What you approve is then a **document model**, not tables:

- a diagram of the collections: what is embedded, what is referenced, what is copied;
- a developer sheet: the cost of each screen in requests, what each write must update, the fields with the types of your database, one JSON example per collection, the indexes, and the rules left to the application;
- the business model (Merise or UML), only as an appendix.

Data is copied into another document only if a screen needs it, and only after a question to you. For now, the drawing covers neither subcollections nor the access rights of each user.

## Evolving a database designed with SDD-DB

1. Ask for the change with `/modifier <project>`, then approve the new model.
2. Ask for the evolution script. The tool lists what changes and what it costs: data lost, values to provide, rows to check, protections removed.
3. Accept or refuse these consequences. The script is delivered afterwards.
4. Try it on a copy of your database, with its data.

Two limits:

- **The tool starts from the last schema you approved, not from the real database.** If someone changed the database by hand, it does not see it. Nor does it evolve a database it did not design. To start again from an old database, put its SQL script in `entrees/bases-legacy/`: it is then a new project.
- **SQL only.** For a document database, your application has to migrate its documents.

## Understanding an existing database

1. Create the file `.sddm/connexions.env` in your **home folder** (`C:\Users\<name>\.sddm\connexions.env` on Windows), outside the project. Add a line: `ventes = <connection string>`. Sample lines are in [`connexions.exemple.env`](../connexions.exemple.env). The AI is not allowed to open this file. Use a **read-only** account.
2. Install the driver for your database, with `python -m pip install`:

   | Database | Driver |
   |---|---|
   | SQL Server | `pyodbc` |
   | PostgreSQL | `psycopg2-binary` |
   | MySQL 8 | `pymysql cryptography` |
   | Oracle, not yet tried on a real database | `oracledb` |

3. Type `/reverse-base ventes`.
4. Read the database model in `projets/<database name>/modele-existant.md`, then the user stories in `projets/<database name>/us/`.

The model is built from the tables and foreign keys, without AI. It shows what the database **enforces** and points out what deserves a look: a table without a primary key, a likely link without a foreign key, an isolated table.

Each procedure, function, view or trigger gives one user story, and each of its criteria cites the SQL lines that prove it. Only the simplest objects (a list without conditions) are described without AI. The process stops there: it does not produce features.

- **The database is never modified**: only catalog reads are sent. No data from your tables is read.
- **The SQL code of your objects is sent to the AI** you use. Check that you are allowed to do so.
- A database with only tables gives its model but no user story: its rules live in the application.
- Run again later, the command only redoes the objects that changed.
