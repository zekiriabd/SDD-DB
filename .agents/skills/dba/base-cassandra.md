<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Cassandra (4 et plus)

- Fichier : `scripts/cassandra.cql`.
- Une table **par lecture**, pas par entité. Garde les noms du schéma, puis choisis la clé d'après les recherches connues : `PRIMARY KEY ((partition), tri)`.
- Types : `text`, `int`, `bigint`, `decimal`, `double`, `boolean`, `date`, `time`, `timestamp`, `uuid`, `blob`. Pas de longueur.
- Pas de numéro automatique : `uuid`.
- Ni `NOT NULL`, ni clé étrangère, ni unicité, ni contrôle, ni cascade : une ligne `-- NON GARANTI : <nom> : …` pour chacun. Unicité à la création : `INSERT … IF NOT EXISTS`.
- Une partition reste sous 100 Mo : découpe par période si elle grandit sans fin.
