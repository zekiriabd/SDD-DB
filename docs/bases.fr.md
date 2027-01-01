# Bases et essais

[English](bases.md) · **Français** · [العربية](bases.ar.md) · [Retour à l'accueil](../README.fr.md)

## Qui écrit le script ?

| Base | Écriture | Essai réel |
|---|---|---|
| SQL Server, PostgreSQL, MySQL, Oracle | le moteur écrit tables, clés, contrôles, index, cycles de vie et verrous ; l'IA ajoute les vues et les règles particulières | possible |
| MongoDB, DynamoDB, Firestore, dans un projet sans base SQL | le moteur écrit tout | possible |
| MariaDB, SQLite, BigQuery, Snowflake, Redshift, Databricks, Cassandra, toute autre base, et le NoSQL à côté d'une base SQL | l'IA écrit tout, le moteur compare | non |

Les bases analytiques déclarent souvent les clés sans les appliquer. Le rapport dit alors, élément par élément, ce qui reste à contrôler au chargement.

Les scripts ne créent pas d'eux-mêmes les rôles ni les droits d'accès : prévoyez-les avec votre DBA.

## Essayer les scripts

**C'est facultatif, et désactivé par défaut** : vous le choisissez au départ, ou plus tard en le demandant. S'il manque un programme, l'outil vous demande avant de l'installer.

L'essai se fait sur un serveur temporaire, que l'outil lance sur votre machine puis arrête. Il ne touche pas à votre serveur. Pour concevoir, l'outil ne se connecte jamais à vos bases : seul `/reverse-base` en lit une, à votre demande.

L'outil se sert de Docker si l'image de la base est déjà téléchargée, sinon des programmes déjà installés.

| Base | Sans Docker, il faut | Image Docker |
|---|---|---|
| SQL Server | LocalDB (Windows) et `pyodbc` ; l'outil y crée sa propre instance, `SddModelisation`, qui reste en place | aucune |
| PostgreSQL | PostgreSQL installé et `psycopg2-binary` | `postgres:18-alpine` |
| MySQL | MySQL Server installé et `pymysql cryptography` | `mysql:8.4` |
| MongoDB | MongoDB Server et `mongosh` installés, et `pymongo` | `mongo:8.0` |
| DynamoDB | Java et l'émulateur officiel | `amazon/dynamodb-local:3.3.2` |
| Firestore | Java et l'émulateur officiel, celui de `firebase-tools` | aucune |
| Oracle | Docker obligatoire, et `oracledb` | `container-registry.oracle.com/database/free:latest-lite` |

Avec Docker, gardez aussi le module Python cité (`psycopg2-binary`, `pymysql cryptography`, `pymongo` ou `oracledb`).

Sans essai, le script est livré quand même, et le rapport dit « non exécuté ».

Sur SQL Server et PostgreSQL, le script crée tout, ou rien : une erreur annule l'ensemble. MySQL et Oracle ne savent pas annuler une création de table : repartez alors d'une base vide.

## Le contrôle de sécurité

Tout ce que l'IA écrit est contrôlé deux fois : avant la livraison, et avant un essai. L'outil n'accepte que les ordres qu'il connaît. Il refuse par exemple `DROP`, `GRANT`, `EXEC`, la lecture d'un fichier, un texte ambigu ou un caractère invisible, et tout ce qui remplacerait un trigger écrit par le moteur.

Ce contrôle dit ce que le script a le droit de faire, **pas si une règle est juste**.

## Ce que « conforme » veut dire

**Conforme** : le moteur a lu le texte du script. En SQL, tables, colonnes, types, clés, contraintes et index sont ceux du schéma validé. Pour une vue ou un trigger écrit par l'IA, il vérifie les colonnes, les événements et les valeurs citées, **pas la logique**. Pour une base NoSQL dont l'IA a écrit le script, il cherche seulement les noms.

**Exécuté sans erreur** : le script a aussi tourné sur une base vide, et le moteur a relu la structure créée. Cela ne prouve ni la logique des règles écrites par l'IA, ni la vitesse avec vos données.

Le rapport dit, base par base, laquelle des deux phrases s'applique. Dans tous les cas, faites relire le script par un DBA avant la production.
