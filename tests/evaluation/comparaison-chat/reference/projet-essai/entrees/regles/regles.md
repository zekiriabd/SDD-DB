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
