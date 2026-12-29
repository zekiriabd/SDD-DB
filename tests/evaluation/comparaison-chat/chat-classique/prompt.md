Tu es expert en modélisation de bases de données (Merise) et en SQL Server.

À partir des règles de gestion et de l'extrait de document ci-dessous, conçois la base de données d'une application de gestion de commandes.

1. Analyse les entrées : signale les contradictions, les ambiguïtés, les synonymes et les informations manquantes. Liste les questions que tu poserais au métier.
2. Pour chaque question sans réponse, choisis une hypothèse et indique-la clairement.
3. Donne le dictionnaire de données, puis le MCD avec toutes les cardinalités.
4. Donne le script SQL Server 2019 complet de création (tables, clés, contraintes, index, triggers si nécessaire), dans un seul bloc ```sql.
5. Donne un script de tests, dans un second bloc ```sql : des cas autorisés et des cas interdits.
6. Indique les règles que la base ne garantit pas et où les traiter.

Tu ne peux pas poser de question en retour : réponds en une seule fois. Les scripts seront exécutés avec sqlcmd dans une base vide déjà créée : n'utilise ni CREATE DATABASE ni USE.

--- RÈGLES ---
# Règles de gestion : gestion de commandes

- RG1. Un client a un numéro unique, un nom, un email et une adresse.
- RG2. Un client passe des commandes.
- RG3. Une commande contient au moins une ligne. Une ligne porte sur un produit et une quantité.
- RG4. Un produit a une référence unique, un libellé, un prix hors taxe et un taux de TVA.
- RG5. Une commande est en brouillon, validée, expédiée ou annulée.
- RG6. Une commande expédiée ne peut plus être annulée.
- RG7. Le stock d'un produit ne peut pas être négatif.
- RG8. La validation d'une commande réserve le stock.
- RG9. Une commande validée donne lieu à une facture.
- RG10. Une facture validée n'est plus modifiable.
- RG11. La remise ne dépasse pas 20 %.
- RG12. Un client supprimé disparaît de la base.

--- DOCUMENT ---
# Extrait : bon de commande

Bon de commande. Compte n° : … Tiers : … Remise exceptionnelle possible jusqu'à 30 %.
