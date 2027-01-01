# Preuves et limites

[English](preuves.md) · **Français** · [العربية](preuves.ar.md) · [Retour à l'accueil](../README.fr.md)

## Ce qui est prouvé

Essais du 31 décembre 2026, sur un petit projet fictif de dix tables, une clinique vétérinaire :

| Base | Essai | Résultat |
|---|---|---|
| SQL Server, PostgreSQL 18, MySQL 8.4 | script exécuté, puis 48 séries d'écritures, justes ou fausses | 48 sur 48 jugées comme prévu, sur chaque base |
| MongoDB 8.0 | script exécuté, puis 19 cas | 17 tenus par la base, 2 laissés à l'application, comme annoncé |
| Firestore, émulateur | règles chargées, puis 19 cas | 15 tenus par les règles, 4 laissés à l'application, comme annoncé |
| DynamoDB, émulateur | tables créées, puis 19 cas | la base ne contrôle que la clé : 13 cas laissés à l'application, comme annoncé |

## Le parcours complet

Des documents aux scripts, il n'a été mesuré qu'**une fois** d'une seule traite, sur un autre projet fictif : quatorze tables, PostgreSQL et MongoDB, utilisateur simulé.

| Mesure | Résultat |
|---|---|
| Durée | environ 20 minutes |
| Coût | 6,42 $ |
| Validation du modèle | une |
| Questions | onze |

Les onze questions : trois choix au départ, deux contradictions dans les documents, le tableau des hypothèses, deux fois la question de validation, et trois causées par une erreur de l'utilisateur simulé. La limite de huit ne porte que sur les questions de modélisation : il y en a eu deux.

L'outil a beaucoup changé depuis : ces chiffres sont à remesurer.

## Ce qui reste à prouver

- l'exécution d'un script Oracle, MariaDB, SQLite, Cassandra ou d'une base analytique ;
- un vrai gros projet : seules quarante tables fabriquées par répétition ont été créées, sur SQL Server, PostgreSQL et MySQL ;
- l'évolution d'une base du début à la fin, avec votre accord dans le chat ;
- `/reverse-base` avec une vraie IA depuis le passage à un seul agent ; le modèle qu'il dessine n'a été essayé que sur de petites bases SQL Server et PostgreSQL ;
- la recherche des incohérences entre documents, avec une vraie IA ;
- la qualité du modèle, comparée à celle d'un simple chat : elle n'a pas été mesurée ;
- Codex et Gemini CLI.

## Limites connues

- Le contrôle de sécurité ne juge pas la logique, et il n'a pas été vérifié par un expert extérieur.
- Une phrase piégée dans une image n'est pas détectée.
- La logique d'une vue ou d'un trigger écrit par l'IA n'est pas vérifiée.
- Pour un script NoSQL écrit par l'IA, le contrôle cherche surtout des noms.
- Les scripts ne créent pas d'eux-mêmes les rôles ni les droits d'accès.
- L'évolution compare deux schémas validés, jamais la base réelle, et ne couvre pas le NoSQL.
- Une validation est liée au poste où elle a été donnée.
