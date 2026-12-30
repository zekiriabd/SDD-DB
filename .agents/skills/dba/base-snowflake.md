<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Snowflake

| Neutre | Script |
|---|---|
| texte(n) ; texte | `VARCHAR(n)` ; `VARCHAR` |
| entier ; grand_entier ; AUTO | `NUMBER(10,0)` ; `NUMBER(19,0)` ; `NUMBER(19,0) IDENTITY` |
| decimal(p,e) ; flottant ; booleen | `NUMBER(p,e)` ; `FLOAT` ; `BOOLEAN` |
| date ; heure ; date_heure ; date_heure_fuseau | `DATE` ; `TIME(0)` ; `TIMESTAMP_NTZ(0)` ; `TIMESTAMP_TZ(0)` |
| uuid ; binaire ; json | `VARCHAR(36)` ; `BINARY` ; `VARIANT` |

- **Seul `NOT NULL` est appliqué** sur une table ordinaire. Déclare quand même clés et unicités, avec leurs noms : elles documentent et servent aux outils.
- Ni index, ni trigger, et ne compte pas sur un `CHECK` : une ligne `-- NON GARANTI : <nom> : …` pour chaque index, contrôle, cycle, verrou, maximum et règle.
- `ON DELETE CASCADE` se déclare mais ne fait rien : `NON GARANTI`.
- Une *hybrid table* applique clés, unicités et index : à proposer seulement pour de la saisie, pas pour de l'analyse.
