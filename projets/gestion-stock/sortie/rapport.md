# Rapport : gestion-stock

## Résultat

**Testé** sur une base sqlserver jetable : structure conforme, 192 cas conformes.


## Cas générés par le moteur

En plus des cas que tu as validés, le moteur essaie d'enfreindre chaque donnée obligatoire, chaque lien, chaque maximum de 1 et chaque cycle de vie du modèle.

**110 prouvés sur 110**, chacun refusé par la base pour la bonne raison.

Garantis par la forme des tables, sans cas possible :

- Fournir : un Produit a au plus un Fournisseur, la colonne produit.fournisseur_id n'en contient qu'un
- Adresser : un Bon d'achat a au plus un Fournisseur, la colonne bon_d_achat.fournisseur_id n'en contient qu'un
- Passer : un Commande a au plus un Client, la colonne commande.client_id n'en contient qu'un

## Lectures

**3 conformes au résultat attendu sur 5**, 5 jouées sur la base jetable.

Requêtes : `lectures.sqlserver.sql`.

| Lecture | Données | Filtre | Tri | Chemin | Résultat |
|---|---|---|---|---|---|
| LEC-001 : La fiche complète du produit VIS-0440, avec son fournisseur habituel | Référence, Désignation, Catégorie, Unité de vente, Prix d'achat HT, Prix de vente HT, Quantité en stock, Seuil d'alerte, Taux de TVA, Code fournisseur | Référence vaut « VIS-0440 » | aucun | Code fournisseur : Produit → REL-001 Fournir → Fournisseur | jouée, sans résultat attendu à comparer, 1 ligne |
| LEC-002 : Une commande avec son client et ses lignes, pour la saisie, le bon de livraison et la facture | Numéro de commande, Date de commande, Statut de la commande, Taux de remise, Code client, Nom du client, Adresse du client, Code postal du client, Ville du client, Numéro de bon de livraison, Date de livraison, Numéro de facture, Date de facture, Date d'échéance, Nom facturé, Adresse facturée, Code postal facturé, Ville facturée, Référence, Désignation, Quantité commandée, Prix de vente HT appliqué, Taux de TVA appliqué | Numéro de commande vaut « CMD-2026-0157 » | Référence croissant | Commande → REL-004 Passer → Client ; Commande → REL-005 Ligne de commande → Produit ; Commande → REL-005 Ligne de commande | jouée, sans résultat attendu à comparer, 2 lignes |
| LEC-003 : Les produits avec leur stock, leur seuil et leur fournisseur ; l'application garde ceux dont le stock est plus petit que le seuil | Référence, Désignation, Quantité en stock, Seuil d'alerte, Nom du fournisseur | aucun | Référence croissant | Nom du fournisseur : Produit → REL-001 Fournir → Fournisseur | conforme au résultat attendu, 4 lignes |
| LEC-004 : Les commandes du client C-0012, avec leur date, leur statut, leurs produits et leurs quantités | Numéro de commande, Date de commande, Statut de la commande, Référence, Quantité commandée | Code client vaut « C-0012 » | Numéro de commande croissant, puis Référence croissant | Commande → REL-005 Ligne de commande → Produit ; Commande → REL-005 Ligne de commande ; Commande → REL-004 Passer → Client | conforme au résultat attendu, 5 lignes |
| LEC-005 : Les bons d'achat en cours, avec leur date, leur fournisseur, leurs produits et leurs quantités | Numéro de bon d'achat, Date du bon d'achat, Nom du fournisseur, Référence, Quantité achetée | État du bon d'achat vaut « en cours » | Numéro de bon d'achat croissant, puis Référence croissant | Nom du fournisseur : Bon d'achat → REL-002 Adresser → Fournisseur ; Référence : Bon d'achat → REL-003 Ligne d'achat → Produit ; Quantité achetée : Bon d'achat → REL-003 Ligne d'achat ; tri sur Référence : Bon d'achat → REL-003 Ligne d'achat → Produit | conforme au résultat attendu, 2 lignes |

L'ordre d'un tri sur un texte (majuscules, accents, ponctuation) ou sur un uuid dépend de la base et de sa langue : vérifie-le sur ta base.


## Schéma physique

![MPD](mpd.svg)

Pour l'ouvrir dans PowerAMC (PowerDesigner), Erwin, MySQL Workbench ou DBeaver : importer le script SQL (rétro-ingénierie).

## MCD

![MCD](mcd.merise.svg)

- Fournir : chaque Produit est acheté habituellement chez exactement 1 Fournisseur
- Fournir : chaque Fournisseur est le fournisseur habituel de 0 à plusieurs Produit
- Adresser : chaque Bon d'achat est adressé à exactement 1 Fournisseur
- Adresser : chaque Fournisseur reçoit 0 à plusieurs Bon d'achat
- Ligne d'achat : chaque Bon d'achat contient 1 à plusieurs Produit
- Ligne d'achat : chaque Produit figure dans 0 à plusieurs Bon d'achat
- Passer : chaque Commande est passée par exactement 1 Client
- Passer : chaque Client passe 0 à plusieurs Commande
- Ligne de commande : chaque Commande contient 1 à plusieurs Produit
- Ligne de commande : chaque Produit figure dans 0 à plusieurs Commande


## Index

| Index | Justification | Lectures servies |
|---|---|---|
| commande (client_id) | ajouté par le moteur : clé étrangère vers client, pour les recherches et les suppressions | LEC-004 |
| bon_d_achat (fournisseur_id) | ajouté par le moteur : clé étrangère vers fournisseur, pour les recherches et les suppressions | aucune |
| produit (fournisseur_id) | ajouté par le moteur : clé étrangère vers fournisseur, pour les recherches et les suppressions | aucune |
| ligne_d_achat (produit_id) | ajouté par le moteur : clé étrangère vers produit, pour les recherches et les suppressions | aucune |
| ligne_de_commande (produit_id) | ajouté par le moteur : clé étrangère vers produit, pour les recherches et les suppressions | aucune |

## Règles

| Règle | Énoncé | Où elle est garantie |
|---|---|---|
| RG-001 | Chaque produit a une référence unique, une désignation, une catégorie et une unité de vente. | unique, not_null |
| RG-002 | Un produit a un prix d'achat et un prix de vente hors taxes. | not_null |
| RG-003 | Le stock d'un produit ne peut jamais être négatif. | check |
| RG-004 | Quand le stock d'un produit passe sous son seuil d'alerte, il faut le commander chez le fournisseur. | application : La base garde le stock et le seuil ; l'application les compare et propose le bon d'achat. |
| RG-005 | Un produit est acheté chez un seul fournisseur habituel. | not_null, cle_etrangere |
| RG-006 | Un fournisseur a un code, un nom, un email et un téléphone. | not_null |
| RG-007 | Un bon d'achat est adressé à un seul fournisseur. Il contient un ou plusieurs produits, avec la quantité et le prix d'achat. | cardinalite, not_null, cle_etrangere, application : La base garantit le lien unique et obligatoire vers le client ou le fournisseur. L'application vérifie qu'il y a au moins une ligne, en enregistrant l'en-tête et les lignes dans la même transaction. Elle refuse aussi de retirer la dernière ligne (Q-079). |
| RG-008 | Un bon d'achat est en cours, reçu ou annulé. | check |
| RG-009 | Quand un bon d'achat est reçu, les quantités entrent en stock. | application : À la réception, l'application ajoute les quantités au stock et passe le bon à « reçu » dans la même transaction, une seule fois. La base ne fait pas ce mouvement. |
| RG-010 | Un client a un code client, un nom, une adresse, un email et un téléphone. | not_null |
| RG-011 | Une commande est passée par un seul client. Elle contient au moins un produit. | cardinalite, not_null, cle_etrangere, application : La base garantit le lien unique et obligatoire vers le client ou le fournisseur. L'application vérifie qu'il y a au moins une ligne, en enregistrant l'en-tête et les lignes dans la même transaction. Elle refuse aussi de retirer la dernière ligne (Q-079). |
| RG-012 | Pour chaque produit commandé, on garde la quantité et le prix de vente. | not_null |
| RG-013 | Une remise peut être accordée sur la commande. Elle ne dépasse jamais 10 %. | check |
| RG-014 | Une commande est en préparation, livrée, facturée ou annulée. | check |
| RG-015 | Une commande livrée ne peut plus être annulée. | trigger |
| RG-016 | La livraison d'une commande donne lieu à un bon de livraison. | check, unique |
| RG-017 | Quand la commande est livrée, les quantités sortent du stock. | application : À la livraison, l'application retire les quantités du stock et passe la commande à « livrée » dans la même transaction. La base refuse seulement un stock négatif (RG-003). |
| RG-018 | Une commande livrée donne lieu à une facture. | trigger, unique |
| RG-019 | La facture est payable à 30 jours. | application : L'application calcule l'échéance, date de facture plus 30 jours, à l'émission. La base l'exige et la fige, mais ne vérifie pas les 30 jours. |
| RG-020 | Une facture émise ne doit plus changer. | trigger, application : La base fige toute la commande facturée et ses lignes, nom et adresse facturés compris. L'anonymisation après 10 ans demande donc une opération de maintenance qui lève ce blocage. La désignation du produit reste modifiable : l'application rappelle qu'on n'y corrige qu'une faute. |
| RG-021 | Le magasinier fait un inventaire une fois par an. Il corrige alors le stock à la main. | application : Correction directe de la quantité en stock ; aucune trace n'est gardée. La base refuse seulement une quantité négative. |
| RG-022 | le prix de vente change souvent, les anciennes commandes doivent garder leur prix. | trigger, application : Le prix est gardé sur la ligne, séparé de la fiche ; la base le fige à la livraison ou à l'annulation. Avant, l'application ne permet pas de le changer. |
| RG-023 | On ne supprime pas un client qui a déjà commandé. | cle_etrangere |
| RG-024 | Il arrive qu'un client commande sans avoir d'email. | not_null : L'email est la seule donnée du client à saisir qui peut rester vide. |
| RG-025 | La gérante veut savoir qui a changé un prix, et quand. À voir plus tard, pas dans la première version. | application : Reporté à une prochaine version : rien à programmer maintenant. |
| RG-026 | On reçoit presque toujours un bon d'achat en une seule fois. À préciser pour les livraisons clients. | application : L'application fait ramener chaque ligne à la quantité arrivée avant la réception. La base n'a qu'un état « reçu » et aucune quantité livrée ou reçue à part. |
| RG-027 | Produits à commander : référence, désignation, stock, seuil d'alerte, fournisseur | application : Lecture : l'application garde les produits dont le stock est plus petit que le seuil. |
| RG-028 | Commandes d'un client : numéro, date, statut, produits et quantités | application : Lecture LEC-004, à partir du client. |
| RG-029 | Achats en cours : numéro, date, fournisseur, produits et quantités | application : Lecture LEC-005, filtrée sur l'état « en cours ». |
| RG-030 | La comptabilité, la paie et le paiement en ligne ne font pas partie de ce projet. Il y a un seul dépôt. | application : Rien à contrôler : une seule quantité par produit et aucune donnée de paiement n'existent dans le modèle. |
| RG-031 | Un produit ou un fournisseur utilisé dans une commande, un achat ou une fiche ne se supprime pas. | cle_etrangere |
| RG-032 | Un produit apparaît une seule fois dans une commande et une seule fois dans un bon d'achat. | unique |
| RG-033 | Une commande passe d'en préparation à livrée, puis à facturée ; elle ne s'annule qu'en préparation et ne revient jamais en arrière. | trigger |
| RG-034 | Un bon d'achat passe d'en cours à reçu ou à annulé ; ces deux états sont définitifs. | trigger |
| RG-035 | Une quantité commandée ou achetée est toujours supérieure à zéro ; un prix, un seuil, une remise ou un délai n'est jamais négatif ; un taux de TVA est compris entre 0 et 100. | check |
| RG-036 | La livraison ne précède pas la commande, la facture ne précède pas la livraison, la réception ne précède pas le bon d'achat ; le même jour est permis. | check |
| RG-037 | Les numéros de documents s'écrivent avec un préfixe (BA, CMD, BL, FA), l'année, puis quatre chiffres, ou cinq au-delà de 9999. | check |
| RG-038 | Une commande livrée a un numéro et une date de bon de livraison ; une commande facturée a en plus un numéro et une date de facture, une échéance, un nom et une adresse facturés. | check |
| RG-039 | Les coordonnées de la fiche d'un client particulier sont anonymisées 3 ans après sa dernière commande, ou 3 ans après la création de sa fiche s'il n'a jamais commandé ; son nom et son adresse recopiés sur une facture le sont 10 ans après la date de facture. | application : L'application anonymise les fiches après 3 ans, selon la dernière commande ou la date de création, pour les particuliers seulement. Pour les factures de plus de 10 ans, une opération de maintenance lève le blocage de la base. |
| RG-040 | Une commande ou un bon d'achat ne se supprime pas, il s'annule. | trigger |
| RG-041 | Les lignes, la remise et le client d'une commande se figent à la livraison, sa date de livraison à la facture ; les lignes, le fournisseur et la date de réception d'un bon d'achat se figent à la réception. | trigger |
| RG-042 | La date de réception est obligatoire quand le bon d'achat est reçu, et vide sinon. | check |
| RG-043 | Le prix de vente et le taux de TVA d'une ligne de commande sont ceux de la fiche du produit au moment où il est ajouté ; ils ne se saisissent pas et ne changent plus. | application : L'application recopie le prix et le taux de la fiche quand le produit est ajouté, sans permettre de les saisir. La base ne compare pas la ligne à la fiche. |
| RG-044 | Le prix d'achat d'une ligne de bon d'achat est proposé depuis la fiche du produit ; il se corrige jusqu'à la réception. | trigger, application : L'application propose le prix de la fiche ; la base le fige à la réception ou à l'annulation. |
| RG-045 | Le code d'un fournisseur, le code d'un client et les numéros de bon d'achat, de commande, de bon de livraison et de facture sont uniques. | unique |
| RG-046 | Le numéro d'une commande ou d'un bon d'achat ne change jamais, dès sa création. Un autre code ou numéro employé dans un document ne change plus. Aucun n'est jamais redonné ; le code d'une fiche jamais utilisée puis supprimée peut resservir. | trigger, application : La base fige le numéro d'une commande et d'un bon d'achat dès leur création, celui du bon de livraison dès la livraison et celui de la facture dès l'émission. L'application empêche de changer le code d'un client, d'un fournisseur ou d'un produit déjà cité. |

## À traiter dans l'application

- Ligne d'achat : le minimum de 1 côté bon_d_achat n'est pas garanti par la base, à contrôler dans l'application
- Ligne de commande : le minimum de 1 côté commande n'est pas garanti par la base, à contrôler dans l'application
- RG-004 Quand le stock d'un produit passe sous son seuil d'alerte, il faut le commander chez le fournisseur. : La base garde le stock et le seuil ; l'application les compare et propose le bon d'achat.
- RG-007 Un bon d'achat est adressé à un seul fournisseur. Il contient un ou plusieurs produits, avec la quantité et le prix d'achat. : La base garantit le lien unique et obligatoire vers le client ou le fournisseur. L'application vérifie qu'il y a au moins une ligne, en enregistrant l'en-tête et les lignes dans la même transaction. Elle refuse aussi de retirer la dernière ligne (Q-079).
- RG-009 Quand un bon d'achat est reçu, les quantités entrent en stock. : À la réception, l'application ajoute les quantités au stock et passe le bon à « reçu » dans la même transaction, une seule fois. La base ne fait pas ce mouvement.
- RG-011 Une commande est passée par un seul client. Elle contient au moins un produit. : La base garantit le lien unique et obligatoire vers le client ou le fournisseur. L'application vérifie qu'il y a au moins une ligne, en enregistrant l'en-tête et les lignes dans la même transaction. Elle refuse aussi de retirer la dernière ligne (Q-079).
- RG-017 Quand la commande est livrée, les quantités sortent du stock. : À la livraison, l'application retire les quantités du stock et passe la commande à « livrée » dans la même transaction. La base refuse seulement un stock négatif (RG-003).
- RG-019 La facture est payable à 30 jours. : L'application calcule l'échéance, date de facture plus 30 jours, à l'émission. La base l'exige et la fige, mais ne vérifie pas les 30 jours.
- RG-020 Une facture émise ne doit plus changer. : La base fige toute la commande facturée et ses lignes, nom et adresse facturés compris. L'anonymisation après 10 ans demande donc une opération de maintenance qui lève ce blocage. La désignation du produit reste modifiable : l'application rappelle qu'on n'y corrige qu'une faute.
- RG-021 Le magasinier fait un inventaire une fois par an. Il corrige alors le stock à la main. : Correction directe de la quantité en stock ; aucune trace n'est gardée. La base refuse seulement une quantité négative.
- RG-022 le prix de vente change souvent, les anciennes commandes doivent garder leur prix. : Le prix est gardé sur la ligne, séparé de la fiche ; la base le fige à la livraison ou à l'annulation. Avant, l'application ne permet pas de le changer.
- RG-025 La gérante veut savoir qui a changé un prix, et quand. À voir plus tard, pas dans la première version. : Reporté à une prochaine version : rien à programmer maintenant.
- RG-026 On reçoit presque toujours un bon d'achat en une seule fois. À préciser pour les livraisons clients. : L'application fait ramener chaque ligne à la quantité arrivée avant la réception. La base n'a qu'un état « reçu » et aucune quantité livrée ou reçue à part.
- RG-027 Produits à commander : référence, désignation, stock, seuil d'alerte, fournisseur : Lecture : l'application garde les produits dont le stock est plus petit que le seuil.
- RG-028 Commandes d'un client : numéro, date, statut, produits et quantités : Lecture LEC-004, à partir du client.
- RG-029 Achats en cours : numéro, date, fournisseur, produits et quantités : Lecture LEC-005, filtrée sur l'état « en cours ».
- RG-030 La comptabilité, la paie et le paiement en ligne ne font pas partie de ce projet. Il y a un seul dépôt. : Rien à contrôler : une seule quantité par produit et aucune donnée de paiement n'existent dans le modèle.
- RG-039 Les coordonnées de la fiche d'un client particulier sont anonymisées 3 ans après sa dernière commande, ou 3 ans après la création de sa fiche s'il n'a jamais commandé ; son nom et son adresse recopiés sur une facture le sont 10 ans après la date de facture. : L'application anonymise les fiches après 3 ans, selon la dernière commande ou la date de création, pour les particuliers seulement. Pour les factures de plus de 10 ans, une opération de maintenance lève le blocage de la base.
- RG-043 Le prix de vente et le taux de TVA d'une ligne de commande sont ceux de la fiche du produit au moment où il est ajouté ; ils ne se saisissent pas et ne changent plus. : L'application recopie le prix et le taux de la fiche quand le produit est ajouté, sans permettre de les saisir. La base ne compare pas la ligne à la fiche.
- RG-044 Le prix d'achat d'une ligne de bon d'achat est proposé depuis la fiche du produit ; il se corrige jusqu'à la réception. : L'application propose le prix de la fiche ; la base le fige à la réception ou à l'annulation.
- RG-046 Le numéro d'une commande ou d'un bon d'achat ne change jamais, dès sa création. Un autre code ou numéro employé dans un document ne change plus. Aucun n'est jamais redonné ; le code d'une fiche jamais utilisée puis supprimée peut resservir. : La base fige le numéro d'une commande et d'un bon d'achat dès leur création, celui du bon de livraison dès la livraison et celui de la facture dès l'émission. L'application empêche de changer le code d'un client, d'un fournisseur ou d'un produit déjà cité.
- client.nom_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- client.adresse_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- client.code_postal_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- client.ville_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- client.email_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- client.telephone_du_client : donnée personnelle, conservation : 3 ans après la dernière commande d'un particulier, ou après la création de sa fiche s'il n'a jamais commandé, puis anonymisation
- commande.nom_facture : donnée personnelle, conservation : Pour un particulier : 10 ans après la date de la facture, puis anonymisation par une opération de maintenance contrôlée
- commande.adresse_facturee : donnée personnelle, conservation : Pour un particulier : 10 ans après la date de la facture, puis anonymisation par une opération de maintenance contrôlée
- commande.code_postal_facture : donnée personnelle, conservation : Pour un particulier : 10 ans après la date de la facture, puis anonymisation par une opération de maintenance contrôlée
- commande.ville_facturee : donnée personnelle, conservation : Pour un particulier : 10 ans après la date de la facture, puis anonymisation par une opération de maintenance contrôlée
- transactions : En-tête et lignes d'une commande ou d'un bon d'achat dans la même transaction. Passage à « livrée » et sortie de stock dans la même transaction ; passage à « reçu » et entrée de stock dans la même transaction, une seule fois.
- acces_simultanes : Retirer la quantité dans la base même (stock = stock - quantité), jamais lire, calculer puis écrire ; si la base refuse un stock négatif, annuler toute la livraison. Sur une fiche, n'écrire que les champs changés, jamais le stock avec le reste.
- volumes : Hypothèse haute de 40 commandes par jour. Le numéro 157 au 02/11/2026 suggère environ 190 commandes par an : à confirmer par le métier.
- tracabilite : Pas d'auteur ni de date de modification dans cette version (Q-032).
- droits : Pas de droits différents dans la base : les 5 utilisateurs voient tout (Q-034).
- donnees_personnelles : Anonymisation à programmer. Celle des factures lève un instant le blocage du nom et de l'adresse facturés (Q-085).

## Avertissements

- bon_d_achat.Date du bon d'achat : « aujourd'hui » est le jour vu par la base, selon son fuseau horaire
- client.Date de création du client : « aujourd'hui » est le jour vu par la base, selon son fuseau horaire
- commande.Date de commande : « aujourd'hui » est le jour vu par la base, selon son fuseau horaire
- LEC-005 (Les bons d'achat en cours, avec leur date, leur fournisseur, leurs produits et leurs quantités) : lecture filtrée sans index utile ; à proposer si la table est grande et la lecture fréquente : bon_d_achat (etat_du_bon_d_achat, numero_de_bon_d_achat) ; à lire avec Q-097 « Non, aucun pour l'instant »

## Traçabilité

| Colonne | Élément | Source |
|---|---|---|
| client.id | ENT-004 | décision technique |
| client.code_client | ATT-023 | RG-010, SRC-006, Q-015, Q-064 |
| client.nom_du_client | ATT-024 | RG-010, Q-064 |
| client.type_de_client | ATT-025 | SRC-006, SRC-001, Q-037, Q-064 |
| client.adresse_du_client | ATT-026 | RG-010, SRC-006, Q-064 |
| client.code_postal_du_client | ATT-027 | SRC-006, Q-064 |
| client.ville_du_client | ATT-028 | SRC-006, Q-064 |
| client.email_du_client | ATT-029 | RG-010, RG-024, Q-004, Q-064 |
| client.telephone_du_client | ATT-030 | RG-010, Q-064 |
| client.date_de_creation_du_client | ATT-055 | Q-070, Q-064 |
| commande.id | ENT-005 | décision technique |
| commande.numero_de_commande | ATT-031 | SRC-004, RG-028, Q-015, Q-053, Q-054, Q-065 |
| commande.date_de_commande | ATT-032 | SRC-004, RG-028, Q-065 |
| commande.statut_de_la_commande | ATT-033 | RG-014, SRC-004, Q-017, Q-030, Q-065 |
| commande.taux_de_remise | ATT-034 | RG-013, SRC-004, Q-001, Q-057, Q-065 |
| commande.numero_de_bon_de_livraison | ATT-043 | SRC-005, Q-005, Q-015, Q-054, Q-065 |
| commande.date_de_livraison | ATT-044 | SRC-005, Q-005, Q-065 |
| commande.numero_de_facture | ATT-046 | SRC-007, Q-005, Q-015, Q-054, Q-014, Q-065 |
| commande.date_de_facture | ATT-047 | SRC-007, Q-005, Q-065 |
| commande.date_d_echeance | ATT-048 | SRC-007, RG-019, Q-003, Q-051, Q-065 |
| commande.nom_facture | ATT-050 | Q-023, Q-056, Q-065, Q-069 |
| commande.adresse_facturee | ATT-051 | Q-023, Q-056, Q-065, Q-069 |
| commande.code_postal_facture | ATT-052 | Q-023, Q-056, Q-065, Q-069 |
| commande.ville_facturee | ATT-053 | Q-023, Q-056, Q-065, Q-069 |
| commande.client_id | REL-004 | RG-011 |
| fournisseur.id | ENT-002 | décision technique |
| fournisseur.code_fournisseur | ATT-010 | RG-006, SRC-006, Q-015, Q-062 |
| fournisseur.nom_du_fournisseur | ATT-011 | RG-006, Q-062 |
| fournisseur.email_du_fournisseur | ATT-012 | RG-006, Q-062 |
| fournisseur.telephone_du_fournisseur | ATT-013 | RG-006, Q-062 |
| fournisseur.delai_de_livraison_du_fournisseur | ATT-014 | SRC-006, Q-047, Q-062 |
| bon_d_achat.id | ENT-003 | décision technique |
| bon_d_achat.numero_de_bon_d_achat | ATT-015 | SRC-003, Q-015, Q-054, Q-063 |
| bon_d_achat.date_du_bon_d_achat | ATT-016 | SRC-003, RG-029, Q-063 |
| bon_d_achat.date_de_livraison_souhaitee | ATT-017 | SRC-003, Q-063 |
| bon_d_achat.etat_du_bon_d_achat | ATT-018 | RG-008, SRC-003, Q-018, Q-063 |
| bon_d_achat.date_de_reception | ATT-054 | Q-052, Q-063 |
| bon_d_achat.fournisseur_id | REL-002 | RG-007, SRC-003 |
| produit.id | ENT-001 | décision technique |
| produit.reference | ATT-001 | RG-001, SRC-008, Q-015, Q-061 |
| produit.designation | ATT-002 | RG-001, Q-061 |
| produit.categorie | ATT-003 | RG-001, SRC-009, Q-029, Q-039, Q-061 |
| produit.unite_de_vente | ATT-004 | RG-001, Q-039, Q-061 |
| produit.prix_d_achat_ht | ATT-005 | RG-002, Q-028, Q-057, Q-061 |
| produit.prix_de_vente_ht | ATT-006 | RG-002, Q-028, Q-057, Q-061 |
| produit.quantite_en_stock | ATT-007 | RG-003, SRC-008, Q-002, Q-027, Q-061 |
| produit.seuil_d_alerte | ATT-008 | RG-004, SRC-008, Q-027, Q-029, Q-057, Q-061 |
| produit.taux_de_tva | ATT-009 | SRC-008, Q-057, Q-061 |
| produit.fournisseur_id | REL-001 | RG-005, SRC-008 |
| ligne_d_achat.bon_d_achat_id | REL-003 | RG-007 |
| ligne_d_achat.produit_id | REL-003 | RG-007 |
| ligne_d_achat.quantite_achetee | ATT-019 | RG-007, Q-027, Q-057, Q-063, Q-066 |
| ligne_d_achat.prix_d_achat_ht_du_bon | ATT-020 | RG-007, SRC-003, Q-021, Q-028, Q-057, Q-063, Q-068 |
| ligne_de_commande.commande_id | REL-005 | RG-011 |
| ligne_de_commande.produit_id | REL-005 | RG-011 |
| ligne_de_commande.quantite_commandee | ATT-035 | RG-012, Q-027, Q-057, Q-065 |
| ligne_de_commande.prix_de_vente_ht_applique | ATT-036 | RG-012, RG-022, Q-020, Q-028, Q-057, Q-065, Q-067 |
| ligne_de_commande.taux_de_tva_applique | ATT-049 | Q-022, Q-057, Q-065 |
