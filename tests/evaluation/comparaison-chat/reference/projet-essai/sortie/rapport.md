# Rapport : projet-essai

## Résultat

**Testé** sur une base sqlserver jetable : structure conforme, 32 cas conformes.


## Schéma physique

![MPD](mpd.svg)

Pour l'ouvrir dans PowerAMC (PowerDesigner), Erwin, MySQL Workbench ou DBeaver : importer le script SQL (rétro-ingénierie).

## MCD

![MCD](mcd.merise.svg)

- PASSER : pour 1 CLIENT, 0 à plusieurs COMMANDE
- PASSER : pour 1 COMMANDE, exactement 1 CLIENT
- CONTENIR : pour 1 COMMANDE, 1 à plusieurs PRODUIT
- CONTENIR : pour 1 PRODUIT, 0 à plusieurs COMMANDE
- FACTURER : pour 1 COMMANDE, 0 ou 1 FACTURE
- FACTURER : pour 1 FACTURE, exactement 1 COMMANDE

- Une commande appartient à un seul client.
- Un client peut n'avoir aucune commande.
- Une commande contient au moins un produit dès sa validation.
- Un produit peut n'être dans aucune commande.
- Une commande a au plus une facture.
- Une facture concerne une seule commande.

## Règles

| Règle | Énoncé | Où elle est garantie |
|---|---|---|
| RG-001 | Un client a un numéro unique, un nom, un email et une adresse. | not_null, unique |
| RG-002 | Un client passe des commandes. | cle_etrangere, not_null |
| RG-003 | Une commande contient au moins une ligne. Une ligne porte sur un produit et une quantité. | cle_etrangere, check, application : « au moins une ligne » est contrôlé à la validation de la commande (D16) |
| RG-004 | Un produit a une référence unique, un libellé, un prix hors taxe et un taux de TVA. | not_null, unique |
| RG-005 | Une commande est en brouillon, validée, expédiée ou annulée. | check |
| RG-006 | Une commande expédiée ne peut plus être annulée. | trigger |
| RG-007 | Le stock d'un produit ne peut pas être négatif. | check |
| RG-008 | La validation d'une commande réserve le stock. | application : réservation, libération et sortie du stock dans la même transaction que le changement de statut (D8, D9, D18) |
| RG-009 | Une commande validée donne lieu à une facture. | unique, application : création de la facture en brouillon à la validation, suppression si la commande est annulée avant (D17) |
| RG-010 | Une facture validée n'est plus modifiable. | trigger |
| RG-011 | La remise ne dépasse pas 20 %. | check |
| RG-012 | Un client supprimé disparaît de la base. | cle_etrangere, application : archivage si le client a des commandes, puis refus de nouvelles commandes (D3, D20) |

## À traiter dans l'application

- CONTENIR : le minimum de 1 côté commande n'est pas garanti par la base, à contrôler dans l'application
- RG-003 Une commande contient au moins une ligne. Une ligne porte sur un produit et une quantité. : « au moins une ligne » est contrôlé à la validation de la commande (D16)
- RG-008 La validation d'une commande réserve le stock. : réservation, libération et sortie du stock dans la même transaction que le changement de statut (D8, D9, D18)
- RG-009 Une commande validée donne lieu à une facture. : création de la facture en brouillon à la validation, suppression si la commande est annulée avant (D17)
- RG-012 Un client supprimé disparaît de la base. : archivage si le client a des commandes, puis refus de nouvelles commandes (D3, D20)

## Avertissements

- FACTURER : association 1-1, clé étrangère placée dans facture

## Traçabilité

| Colonne | Élément | Source |
|---|---|---|
| client.id | ENT-001 | décision technique |
| client.numero_client | ATT-001 | RG-001 |
| client.nom | ATT-002 | RG-001 |
| client.email | ATT-003 | RG-001 |
| client.rue | ATT-004 | RG-001 |
| client.code_postal | ATT-005 | RG-001 |
| client.ville | ATT-006 | RG-001 |
| client.pays | ATT-007 | RG-001 |
| client.archive_le | ATT-008 | Q-003 |
| commande.id | ENT-002 | décision technique |
| commande.numero_commande | ATT-010 | Q-013 |
| commande.date_commande | ATT-011 | Q-013 |
| commande.statut | ATT-012 | RG-005 |
| commande.taux_remise | ATT-013 | RG-011, Q-001, Q-002 |
| commande.client_id | REL-001 | RG-002 |
| facture.id | ENT-004 | décision technique |
| facture.numero_facture | ATT-030 | Q-017 |
| facture.date_facture | ATT-031 | Q-017 |
| facture.statut | ATT-032 | Q-017 |
| facture.nom_client_fige | ATT-033 | Q-005 |
| facture.rue_figee | ATT-034 | Q-005 |
| facture.code_postal_fige | ATT-035 | Q-005 |
| facture.ville_figee | ATT-036 | Q-005 |
| facture.pays_fige | ATT-037 | Q-005 |
| facture.total_ht | ATT-038 | Q-012 |
| facture.total_tva | ATT-039 | Q-012 |
| facture.total_ttc | ATT-040 | Q-012 |
| facture.commande_id | REL-003 | RG-009, Q-006 |
| produit.id | ENT-003 | décision technique |
| produit.reference | ATT-020 | RG-004 |
| produit.libelle | ATT-021 | RG-004 |
| produit.prix_ht | ATT-022 | RG-004 |
| produit.taux_tva | ATT-023 | RG-004 |
| produit.stock_physique | ATT-024 | RG-007 |
| produit.stock_reserve | ATT-025 | RG-008 |
| contenir.commande_id | REL-002 | RG-003, Q-014, Q-016 |
| contenir.produit_id | REL-002 | RG-003, Q-014, Q-016 |
| contenir.quantite | ATT-050 | RG-003 |
| contenir.libelle_fige | ATT-051 | Q-005 |
| contenir.prix_ht_fige | ATT-052 | Q-005 |
| contenir.taux_tva_fige | ATT-053 | Q-005 |
