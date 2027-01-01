# Règles de location

- Un client a un code client unique, une raison sociale et un téléphone. Le téléphone est facultatif.
- Le catalogue contient des modèles : référence unique, désignation et tarif journalier. Le tarif journalier est strictement positif.
- Nous possédons plusieurs exemplaires d'un modèle. Chaque exemplaire porte un numéro d'exemplaire dans son modèle, et une date d'achat.
- Une location est faite par un seul client. Elle a un numéro de location unique, une date de départ et une date de retour prévue. La date de retour prévue ne précède pas la date de départ.
- Une location comprend au moins un exemplaire ; un même exemplaire ne peut pas être dans deux locations en même temps. On note la date de retour réelle de chaque exemplaire.
- Chaque location a une adresse de livraison et une adresse de facturation (rue, code postal, ville). L'adresse de facturation peut être différente de l'adresse de livraison.
