<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# SQLite (3.37 et plus)

| Neutre | Script |
|---|---|
| texte(n) | `VARCHAR(n)` : la longueur n'est **pas** contrôlée par la base ; ajoute `CHECK (length(c) <= n)` |
| entier ; grand_entier ; AUTO | `INTEGER` ; `INTEGER` ; `INTEGER PRIMARY KEY` dans la colonne |
| decimal(p,e) | `DECIMAL(p,e)` : la valeur est approchée, une ligne `NON GARANTI` pour chaque montant |
| booleen | `BOOLEAN` avec `CHECK (c IN (0,1))` |
| dates, heures | `DATE`, `TIME`, `DATETIME` : du texte ISO, non contrôlé |
| uuid ; binaire ; json | `TEXT` ; `BLOB` ; `TEXT` avec `CHECK (json_valid(c))` |

- En tête : `PRAGMA foreign_keys = ON;`. Il faut le relancer à **chaque connexion**, sinon aucune clé étrangère ne tient : écris-le dans le script.
- Pas d'`ALTER TABLE … ADD CONSTRAINT` : toutes les contraintes dans le `CREATE TABLE`.
- `UNIQUE` permet plusieurs vides. Avec `si` : index unique avec `WHERE`.
- Calculée : `GENERATED ALWAYS AS (expression) STORED`.
- Trigger : un par événement, `BEFORE … FOR EACH ROW WHEN … BEGIN SELECT RAISE(ABORT, 'nom : message'); END;`.
