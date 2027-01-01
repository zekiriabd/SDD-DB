# Evidence and limits

**English** · [Français](preuves.fr.md) · [العربية](preuves.ar.md) · [Back to home](../README.md)

## What is proven

Trials of 31 December 2026, on a small fictional project of ten tables, a veterinary clinic:

| Database | Trial | Result |
|---|---|---|
| SQL Server, PostgreSQL 18, MySQL 8.4 | script executed, then 48 series of writes, valid or invalid | 48 out of 48 judged as expected, on each database |
| MongoDB 8.0 | script executed, then 19 cases | 17 held by the database, 2 left to the application, as announced |
| Firestore, emulator | rules loaded, then 19 cases | 15 held by the rules, 4 left to the application, as announced |
| DynamoDB, emulator | tables created, then 19 cases | the database only checks the key: 13 cases left to the application, as announced |

## The full path

From documents to scripts, it has been measured in one go only **once**, on another fictional project: fourteen tables, PostgreSQL and MongoDB, simulated user.

| Measure | Result |
|---|---|
| Duration | about 20 minutes |
| Cost | $6.42 |
| Approval of the model | one |
| Questions | eleven |

The eleven questions: three initial choices, two contradictions in the documents, the table of assumptions, the approval question twice, and three caused by a mistake of the simulated user. The limit of eight only applies to questions about the model: there were two.

The tool has changed a lot since: these figures need to be measured again.

## Still to be proven

- running a script for Oracle, MariaDB, SQLite, Cassandra or an analytical database;
- a real large project: only forty tables made by repetition were created, on SQL Server, PostgreSQL and MySQL;
- evolving a database from start to finish, with your approval in the chat;
- `/reverse-base` with a real AI since the move to a single agent; the model it draws was tried only on small SQL Server and PostgreSQL databases;
- the search for inconsistencies between documents, with a real AI;
- the quality of the model compared with a plain chat: it has not been measured;
- Codex and Gemini CLI.

## Known limits

- The security check does not judge the logic, and no outside expert has reviewed it.
- A booby-trapped sentence inside an image is not detected.
- The logic of a view or a trigger written by the AI is not checked.
- For a NoSQL script written by the AI, the check mostly looks for names.
- The scripts do not create roles or access rights on their own.
- Evolution compares two approved schemas, never the real database, and does not cover NoSQL.
- An approval is tied to the machine where it was given.
