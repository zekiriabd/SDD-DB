<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# BigQuery

| Neutre | Script |
|---|---|
| texte(n) ; texte | `STRING(n)` ; `STRING` |
| entier ; grand_entier ; AUTO | `INT64` ; `INT64` ; `INT64`, sans numérotation |
| decimal(p,e) ; flottant ; booleen | `NUMERIC(p,e)` (e ≤ 9 et p ≤ e + 29), sinon `BIGNUMERIC(p,e)` ; `FLOAT64` ; `BOOL` |
| date ; heure ; date_heure ; date_heure_fuseau | `DATE` ; `TIME` ; `DATETIME` ; `TIMESTAMP` |
| uuid ; binaire ; json | `STRING(36)` ; `BYTES` ; `JSON` |

- **Seul `NOT NULL` est appliqué.** Les clés se déclarent `NOT ENFORCED` : `PRIMARY KEY (id) NOT ENFORCED`, `CONSTRAINT nom FOREIGN KEY (c) REFERENCES t (id) NOT ENFORCED`. Pas de cascade : une ligne `NON GARANTI` par clé en cascade.
- Ni `UNIQUE`, ni `CHECK`, ni index, ni trigger, ni colonne calculée : une ligne `-- NON GARANTI : <nom> : contrôle à faire au chargement` pour chacun, index compris.
- AUTO : `-- NON GARANTI : <clé primaire> : le chargement fournit le numéro`.
- `CLUSTER BY` sur les colonnes d'index (quatre au plus) ; `PARTITION BY` sur une date si la table est très grande.
- Le jeu de données se précise au lancement : pas de préfixe dans les noms.
