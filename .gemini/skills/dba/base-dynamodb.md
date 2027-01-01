<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# DynamoDB

Projet entièrement NoSQL : le moteur écrit tout, cette fiche ne sert pas. Elle sert quand DynamoDB s'ajoute à une base SQL.

- Fichiers : `scripts/dynamodb.json` (CloudFormation) et `scripts/dynamodb.md` (champs, lectures, ce qui n'est pas garanti).
- Une table par collection, sauf demande contraire : `KeySchema`, `AttributeDefinitions` (clés et index **seulement**), `BillingMode: PAY_PER_REQUEST`.
- Un index secondaire (`GlobalSecondaryIndexes`) par lecture qui ne part pas de la clé. Clé de tri pour un ordre ou une période.
- Dans le `.md`, décris chaque champ : nom, type (`S`, `N`, `BOOL`, `M`, `L`), obligatoire ou non, et les lectures avec leur clé.
- La base ne contrôle que la clé. Tout le reste s'écrit `NON GARANTI : <nom> : …`, avec la condition d'écriture à programmer : `attribute_not_exists(pk)` pour l'unicité, une transaction pour plusieurs éléments.
- AUTO : la base ne numérote pas. `NON GARANTI : <clé primaire> : l'application fournit le numéro`.
- Un élément pèse 400 Ko au plus : une longue liste ne s'imbrique pas.
