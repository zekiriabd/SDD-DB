<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# SQL Server (2016 et plus)

| Neutre | Script |
|---|---|
| texte(n) ; texte | `NVARCHAR(n)` ; `NVARCHAR(MAX)` |
| entier ; grand_entier ; AUTO | `INT` ; `BIGINT` ; `BIGINT IDENTITY(1,1)` |
| decimal(p,e) ; flottant ; booleen | `DECIMAL(p,e)` ; `FLOAT` ; `BIT` |
| date ; heure ; date_heure ; date_heure_fuseau | `DATE` ; `TIME(0)` ; `DATETIME2(0)` ; `DATETIMEOFFSET(0)` |
| uuid ; binaire ; json | `UNIQUEIDENTIFIER` ; `VARBINARY(MAX)` ; `NVARCHAR(MAX)` avec `CHECK (ISJSON(c) = 1)` |

- Textes : préfixe `N'…'`. Casse : `COLLATE Latin1_General_100_BIN2`.
- « Plusieurs vides permis » ou `si` : `CREATE UNIQUE INDEX nom ON t (c) WHERE c IS NOT NULL;` et non une contrainte. Clé d'index de plus de 1 700 octets : impossible, dis-le.
- Calculée : `c AS (expression) PERSISTED`.
- `GO` avant chaque vue ou trigger : ils sont seuls dans leur lot. En tête : `SET XACT_ABORT ON;`.
- Trigger : `AFTER INSERT, UPDATE, DELETE` avec `inserted` et `deleted`, toujours en ensemble, `SET NOCOUNT ON;`, puis `THROW 50001, N'nom : message', 1;`.
- Deux chemins de cascade vers une même table sont refusés par la base : garde `NO ACTION` sur l'un, et écris `NON GARANTI`.
- `MAXIMUM` : compte dans le trigger, lignes parents lues `WITH (UPDLOCK, HOLDLOCK)`.
