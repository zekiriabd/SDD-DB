<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# MySQL (8.0.16 et plus)

| Neutre | Script |
|---|---|
| texte(n) ; texte | `VARCHAR(n)` ; `TEXT` |
| entier ; grand_entier ; AUTO | `INT` ; `BIGINT` ; `BIGINT AUTO_INCREMENT` |
| decimal(p,e) ; flottant ; booleen | `DECIMAL(p,e)` ; `DOUBLE` ; `BOOLEAN` |
| date ; heure ; date_heure ; date_heure_fuseau | `DATE` ; `TIME` ; `DATETIME` ; `TIMESTAMP` (jusqu'en 2038 : dis-le) |
| uuid ; binaire ; json | `BINARY(16)` ; `LONGBLOB` ; `JSON` |

- Chaque table : `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`. Casse : `COLLATE utf8mb4_bin` sur la colonne.
- `UNIQUE` permet plusieurs vides. Avec `si` : index unique sur une expression, `CREATE UNIQUE INDEX nom ON t ((CASE WHEN … THEN c END));`.
- Calculée : `GENERATED ALWAYS AS (expression) STORED`.
- Trigger : un par événement (`BEFORE INSERT`, `BEFORE UPDATE`, `BEFORE DELETE`), noms `nom`, `nom_u`, `nom_d` ; `SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'nom : message';`. Entoure-les de `DELIMITER //`.
- Une cascade ne déclenche pas les triggers de la table liée. Un `CHECK` ne peut pas porter sur une colonne dont la clé étrangère a une cascade ou un `SET NULL` : passe par le trigger, ou `NON GARANTI`.
- `MAXIMUM` : `SELECT … FOR UPDATE` sur la ligne parent avant de compter.
- Un `CREATE TABLE` ne s'annule pas : dis en tête de repartir d'une base vide en cas d'échec.
