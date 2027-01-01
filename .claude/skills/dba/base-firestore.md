<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# Firestore

Projet entièrement NoSQL : le moteur écrit tout, cette fiche ne sert pas. Elle sert quand Firestore s'ajoute à une base SQL.

- Fichiers : `scripts/firestore.rules` et `scripts/firestore.indexes.json`.
- Règles : `rules_version = '2';`, un `match /nom/{id}` par collection. Par défaut, tout est refusé.
- Contrôle les champs dans une fonction par collection : `request.resource.data.keys().hasOnly([…])` et `hasAll([…])`, le type (`is string`, `is int`, `is timestamp`), la longueur (`.size() <= n`), les valeurs (`in […]`), les bornes.
- Cycle de vie et verrou : compare `resource.data` et `request.resource.data`. Référence : `exists(/databases/$(database)/documents/…)`, dix lectures au plus par requête.
- AUTO : la base ne numérote pas. `// NON GARANTI : <clé primaire> : l'application fournit le numéro`.
- Pas de décimal exact : montant en centimes, dans un entier.
- Pas d'unicité : la valeur unique sert d'identifiant du document, sinon `// NON GARANTI`.
- Les règles ne valent pas pour un serveur qui emploie le SDK d'administration : écris-le en commentaire.
- Qui a le droit de lire ou d'écrire n'est pas dans le schéma : laisse `allow read, write: if false;`, commenté « à décider », sauf si une règle le dit.
- Les index vont dans un fichier JSON à part, sans commentaire : les `NON GARANTI` restent dans les règles.
