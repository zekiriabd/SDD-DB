<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# MongoDB (6 et plus)

Projet entièrement NoSQL : le moteur écrit tout, cette fiche ne sert pas. Elle sert quand MongoDB s'ajoute à une base SQL.

- Fichier : `scripts/mongodb.js`.
- Par collection : `db.createCollection("nom", { validator: { $jsonSchema: { bsonType: "object", required: […], additionalProperties: false, properties: {…} } } })`. Laisse passer `_id`.
- Types : texte `string` avec `maxLength` ; entier `int`, grand `long` ; decimal `decimal`, jamais `double` ; booleen `bool` ; dates `date` ; uuid `string` ; json `object`. Facultatif : hors de `required`, et le champ est absent, jamais `null`.
- AUTO : la base ne numérote pas. `// NON GARANTI : <clé primaire> : l'application fournit le numéro`.
- Listes de valeurs : `enum`. Bornes : `minimum`, `maximum`. Comparer deux champs : `$expr` à côté de `$jsonSchema`.
- Index et unicités : `createIndex({…}, { name: "nom", unique: true })`. « Plusieurs vides permis » ou `si` : `partialFilterExpression` (`{ champ: { $exists: true } }`).
- Éléments imbriqués : un tableau, qui garde le nom **exact** de la table, sans pluriel. `maxItems` seulement si le schéma ou une règle donne le nombre : sinon, commente `// À DÉCIDER : nombre maximum`, sans l'inventer. Sa référence vers le parent disparaît : `// IMBRIQUÉ : commande_id`. Une unicité ne vaut pas **dans** un même tableau : `NON GARANTI`.
- Un contrôle tenu par `pattern`, `$expr` ou une condition : cite son nom à côté, `// ck_x`.
- La base ne vérifie ni cycle de vie, ni verrou, ni maximum, ni cascade : `// NON GARANTI : <nom> : à faire dans l'application, dans une transaction`, un par nom du schéma. Les simples références : le rapport les dit déjà, n'écris rien.
