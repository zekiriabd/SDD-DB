<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# MongoDB (6 et plus)

- Fichier : `scripts/mongodb.js`.
- Par collection : `db.createCollection("nom", { validator: { $jsonSchema: { bsonType: "object", required: […], additionalProperties: false, properties: {…} } } })`. Laisse passer `_id`.
- Types : texte `string` avec `maxLength` ; entier `int`, grand `long` ; decimal `decimal`, jamais `double` ; booleen `bool` ; dates `date` ; uuid `binData` ; json `object`. Facultatif : `["type", "null"]`.
- Listes de valeurs : `enum`. Bornes : `minimum`, `maximum`. Comparer deux champs : `$expr` à côté de `$jsonSchema`.
- Index et unicités : `createIndex({…}, { name: "nom", unique: true })`. « Plusieurs vides permis » ou `si` : `partialFilterExpression`.
- Éléments imbriqués : un tableau. `maxItems` seulement si le schéma ou une règle donne le nombre : sinon, commente `// À DÉCIDER : nombre maximum`, sans l'inventer. Sa référence vers le parent disparaît : `// IMBRIQUÉ : commande_id`. Une unicité ne vaut pas **dans** un même tableau : `NON GARANTI`.
- La base ne vérifie ni une référence, ni un cycle de vie, ni un verrou, ni une cascade : `// NON GARANTI : <nom ou règle> : à faire dans l'application, dans une transaction`.
