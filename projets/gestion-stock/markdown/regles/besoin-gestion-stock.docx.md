<!-- Converti de entrees/regles/besoin-gestion-stock.docx : ne pas modifier -->

# Quincaillerie Morel : petit système de gestion de stock

Document de besoin, version 1. Entreprise et personnes fictives.

## 1. Pourquoi ce projet

La Quincaillerie Morel vend de l'outillage et des fournitures à des clients professionnels et particuliers. Aujourd'hui, le stock est suivi dans une vieille application et dans des fichiers Excel. On veut une petite base simple et fiable pour suivre les produits, les achats, les ventes et le stock.

## 2. Les produits

- Chaque produit a une référence unique, une désignation, une catégorie et une unité de vente.

- Un produit a un prix d'achat et un prix de vente hors taxes.

- Le stock d'un produit ne peut jamais être négatif.

- Quand le stock d'un produit passe sous son seuil d'alerte, il faut le commander chez le fournisseur.

- Un produit est acheté chez un seul fournisseur habituel.

## 3. Les fournisseurs et les achats

- Un fournisseur a un code, un nom, un email et un téléphone.

- Un bon d'achat est adressé à un seul fournisseur. Il contient un ou plusieurs produits, avec la quantité et le prix d'achat.

- Un bon d'achat est en cours, reçu ou annulé.

- Quand un bon d'achat est reçu, les quantités entrent en stock.

## 4. Les clients et les commandes

- Un client a un code client, un nom, une adresse, un email et un téléphone.

- Une commande est passée par un seul client. Elle contient au moins un produit.

- Pour chaque produit commandé, on garde la quantité et le prix de vente.

- Une remise peut être accordée sur la commande. Elle ne dépasse jamais 10 %.

- Une commande est en préparation, livrée, facturée ou annulée.

- Une commande livrée ne peut plus être annulée.

## 5. La livraison et la facture

- La livraison d'une commande donne lieu à un bon de livraison.

- Quand la commande est livrée, les quantités sortent du stock.

- Une commande livrée donne lieu à une facture.

- La facture est payable à 30 jours.

- Une facture émise ne doit plus changer.

## 6. Ce qu'on veut consulter

| Liste | Contenu attendu |
|---|---|
| Produits à commander | référence, désignation, stock, seuil d'alerte, fournisseur |
| Commandes d'un client | numéro, date, statut, produits et quantités |
| Achats en cours | numéro, date, fournisseur, produits et quantités |

## 7. Hors du projet

La comptabilité, la paie et le paiement en ligne ne font pas partie de ce projet. Il y a un seul dépôt.
