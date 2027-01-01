# Databases and trials

**English** · [Français](bases.fr.md) · [العربية](bases.ar.md) · [Back to home](../README.md)

## Who writes the script?

| Database | Written by | Real trial |
|---|---|---|
| SQL Server, PostgreSQL, MySQL, Oracle | the engine writes tables, keys, checks, indexes, life cycles and locks; the AI adds views and special rules | possible |
| MongoDB, DynamoDB, Firestore, in a project with no SQL database | the engine writes everything | possible |
| MariaDB, SQLite, BigQuery, Snowflake, Redshift, Databricks, Cassandra, any other database, and NoSQL next to a SQL database | the AI writes everything, the engine compares | no |

Analytical databases often declare keys without enforcing them. The report then lists, item by item, what remains to be checked at load time.

The scripts do not create roles or access rights on their own: plan them with your DBA.

## Trying the scripts

**This is optional, and off by default**: you choose it at the start, or later by asking. If a program is missing, the tool asks you before installing it.

The trial runs on a temporary server that the tool starts on your machine, then stops. It does not touch your own server. To design, the tool never connects to your databases: only `/reverse-base` reads one, at your request.

The tool uses Docker if the image of the database is already downloaded, otherwise the programs already installed.

| Database | Without Docker, you need | Docker image |
|---|---|---|
| SQL Server | LocalDB (Windows) and `pyodbc`; the tool creates its own instance there, `SddModelisation`, which stays in place | none |
| PostgreSQL | PostgreSQL installed and `psycopg2-binary` | `postgres:18-alpine` |
| MySQL | MySQL Server installed and `pymysql cryptography` | `mysql:8.4` |
| MongoDB | MongoDB Server and `mongosh` installed, and `pymongo` | `mongo:8.0` |
| DynamoDB | Java and the official emulator | `amazon/dynamodb-local:3.3.2` |
| Firestore | Java and the official emulator, the one from `firebase-tools` | none |
| Oracle | Docker is required, with `oracledb` | `container-registry.oracle.com/database/free:latest-lite` |

With Docker, you still need the Python module listed (`psycopg2-binary`, `pymysql cryptography`, `pymongo` or `oracledb`).

Without a trial, the script is still delivered, and the report says "non exécuté" (not executed).

On SQL Server and PostgreSQL, the script creates everything or nothing: an error cancels it all. MySQL and Oracle cannot undo the creation of a table: start again from an empty database.

## The security check

Everything the AI writes is checked twice: before delivery, and before a trial. The tool only accepts statements it knows. For example, it refuses `DROP`, `GRANT`, `EXEC`, reading a file, ambiguous text or an invisible character, and anything that would replace a trigger written by the engine.

This check says what the script is allowed to do, **not whether a rule is right**.

## What "compliant" means

**Compliant** ("conforme"): the engine read the text of the script. In SQL, tables, columns, types, keys, constraints and indexes are those of the approved schema. For a view or a trigger written by the AI, it checks the columns, the events and the values mentioned, **not the logic**. For a NoSQL database whose script the AI wrote, it only looks for the names.

**Executed without error** ("exécuté sans erreur"): the script also ran on an empty database, and the engine read back the structure it created. This proves neither the logic of the rules written by the AI, nor the speed with your data.

The report says, database by database, which of the two applies. In all cases, have a DBA review the script before production.
