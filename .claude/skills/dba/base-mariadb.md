<!-- GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer -->
# MariaDB (10.6 et plus)

Comme MySQL (lis `base-mysql.md`), sauf :

- `uuid` : type `UUID` depuis 10.7, sinon `CHAR(36)`. `json` est un `LONGTEXT` contrôlé par `JSON_VALID`.
- Pas d'index sur une expression. Unicité avec `si` : un trigger qui porte le nom de l'unicité. Il ne protège pas de deux écritures simultanées : dis-le en commentaire.
