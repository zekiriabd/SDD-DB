# MCD de référence : gestion de commandes

Statut : **validé par l'utilisateur le 2026-12-28**. Ce fichier sert à noter l'outil. Il ne doit jamais être lu par sa partie IA.

![MCD](mcd-reference.svg)

## 1. Réponses du métier (proposées, à valider)

Les règles laissent ces points ouverts. Ces réponses joueront le rôle du client pendant les essais.

| N° | Question | Réponse proposée |
|---|---|---|
| D1 | Remise maximale : 20 % (RG11) ou 30 % (bon de commande) ? | 20 %, sans exception |
| D2 | Remise sur la ligne ou sur la commande ? | Sur la commande |
| D3 | Que devient un client supprimé qui a des commandes ? | Il est archivé et n'apparaît plus. Sans commande, il est réellement supprimé |
| D4 | Client, tiers et compte ? | Un seul concept : le client. « Compte n° » est son numéro |
| D5 | Quelles valeurs sont figées ? | Libellé, prix et TVA à la validation de la commande ; nom et adresse du client à la validation de la facture |
| D6 | Combien de factures par commande, et l'inverse ? | Une facture au plus par commande, une seule commande par facture |
| D7 | Un ou plusieurs dépôts ? | Un seul stock par produit |
| D8 | Que devient le stock réservé en cas d'annulation ? | Il est libéré |
| D9 | Deux commandes pour le dernier article ? | La première validée l'obtient, la seconde est refusée |
| D10 | Transitions de statut ? | brouillon → validée ou annulée ; validée → expédiée ou annulée. Expédiée et annulée sont définitifs |
| D11 | Annuler une commande dont la facture est validée ? | Interdit. L'avoir est hors périmètre |
| D12 | Totaux calculés ou enregistrés ? | Calculés pour la commande, enregistrés sur la facture à sa validation |
| D13 | Qu'est-ce qui identifie une commande ? | Un numéro de commande unique (absent des règles) |
| D14 | Le même produit deux fois dans une commande ? | Non, on augmente la quantité |
| D15 | Deux clients peuvent-ils avoir le même email ? | Oui, aucune règle ne l'interdit |
| D16 | Un brouillon peut-il être vide ? | Oui. Au moins une ligne est exigée à la validation |
| D17 | Cycle de vie de la facture ? | Créée en brouillon à la validation de la commande, puis validée : elle reçoit alors son numéro et sa date. Si la commande est annulée avant, la facture en brouillon est supprimée |
| D18 | Effet de l'expédition sur le stock ? | Le stock physique et le stock réservé baissent de la quantité expédiée |
| D19 | Que peut-on modifier après la validation d'une commande ? | Son statut seulement : client, date, remise et lignes sont figés |
| D20 | Un client archivé peut-il commander ? | Non |

**D3 déroge à RG12** (« disparaît de la base ») : un client qui a des commandes reste enregistré, mais invisible.

## 2. Entités

| ID | Entité | Identifiant | Autres attributs |
|---|---|---|---|
| ENT-001 | CLIENT | numero_client | nom, email, rue, code_postal, ville, pays, archive_le |
| ENT-002 | COMMANDE | numero_commande | date_commande, statut, taux_remise |
| ENT-003 | PRODUIT | reference | libelle, prix_ht, taux_tva, stock_physique, stock_reserve |
| ENT-004 | FACTURE | technique | numero_facture, date_facture, statut, nom_client_fige, rue_figee, code_postal_fige, ville_figee, pays_fige, total_ht, total_tva, total_ttc |

FACTURE n'a pas d'identifiant métier dès sa création : son numéro est attribué à la validation. Elle reçoit donc une clé technique, et le numéro est unique dès qu'il existe. Variante acceptée dans la notation : identifier la facture par sa commande.

Ajouts absents des règles : `numero_commande`, `date_commande`, `archive_le`, `numero_facture`, `date_facture`, le statut et les totaux de la facture, les valeurs figées, l'adresse en quatre champs, le stock séparé en physique et réservé.

## 3. Associations

| ID | Association | Cardinalités | Attributs |
|---|---|---|---|
| REL-001 | PASSER | CLIENT (0,n) ; COMMANDE (1,1) | |
| REL-002 | CONTENIR | COMMANDE (1,n) ; PRODUIT (0,n) | quantite, libelle_fige, prix_ht_fige, taux_tva_fige |
| REL-003 | FACTURER | COMMANDE (0,1) ; FACTURE (1,1) | |

### En phrases

- Une commande appartient à un seul client. Un client peut n'avoir aucune commande.
- Une commande contient au moins un produit dès sa validation ; un brouillon peut être vide (D16). Un produit peut n'être dans aucune commande.
- Une commande a au plus une facture. Une facture concerne une seule commande.

## 4. Destination des règles

| Règle | Destination |
|---|---|
| RG1, RG4 | numero_client et reference : UNIQUE et NOT NULL. Autres attributs : NOT NULL. L'email n'est pas unique (D15) |
| RG2 | clé étrangère NOT NULL |
| RG3 | clés étrangères et CHECK (quantité > 0). « Au moins une ligne » : application, contrôlé à la validation |
| RG5 | CHECK et NOT NULL sur le statut |
| RG6 | trigger de transitions (D10), qui refuse aussi l'annulation si la facture est validée (D11) |
| RG7 | CHECK : 0 ≤ stock_reserve ≤ stock_physique, colonnes NOT NULL |
| RG8 | application : réservation dans la même transaction que la validation ; libération (D8) et sortie du stock (D18) de la même façon |
| RG9 | UNIQUE sur la commande facturée ; création et suppression de la facture en brouillon dans l'application (D17). numero_facture : index unique filtré (`IS NOT NULL`), car SQL Server n'accepte qu'un seul NULL dans une contrainte UNIQUE |
| RG10 | CHECK sur le statut de la facture ; trigger de blocage sur la facture validée, et sur l'en-tête (hors statut) et les lignes d'une commande sortie du brouillon (D19) |
| RG11 | CHECK : taux_remise entre 0 et 20, NOT NULL |
| RG12 | clé étrangère sans cascade ; archivage et refus de commande dans l'application (D3, D20) |

## 5. Copies volontaires et redondance

- **Libellé, prix et TVA sur la ligne, nom et adresse sur la facture** : valeurs figées à une date. Elles ne violent pas la troisième forme normale.
- **total_ttc** : vraie redondance (HT + TVA), acceptée car une facture validée est figée (RG10).
