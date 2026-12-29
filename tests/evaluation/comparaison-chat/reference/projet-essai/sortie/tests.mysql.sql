SET NAMES utf8mb4 COLLATE utf8mb4_0900_as_cs;
-- Cas de test pour MySQL. Chaque cas se joue dans une transaction annulée.

-- CAS-001 (la dernière instruction doit être refusée) : Deux clients avec le même numéro : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
ROLLBACK;

-- CAS-002 (la dernière instruction doit être refusée) : Un client sans email : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C2', 'Dupont', NULL, '1 rue de l''Essai', '75000', 'Paris', 'France');
ROLLBACK;

-- CAS-003 (doit passer) : Deux clients avec le même email : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C2', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
ROLLBACK;

-- CAS-004 (la dernière instruction doit être refusée) : Une commande sans client : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O2', '2026-01-15', NULL);
ROLLBACK;

-- CAS-005 (la dernière instruction doit être refusée) : Une quantité nulle : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P2'), 0);
ROLLBACK;

-- CAS-006 (la dernière instruction doit être refusée) : Le même produit deux fois dans une commande : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 1);
ROLLBACK;

-- CAS-007 (doit passer) : Un brouillon vide : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O2', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
ROLLBACK;

-- CAS-008 (la dernière instruction doit être refusée) : Deux produits avec la même référence : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
ROLLBACK;

-- CAS-009 (la dernière instruction doit être refusée) : Un statut inconnu : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'perdue' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-010 (la dernière instruction doit être refusée) : Une commande créée directement validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`, `statut`) VALUES ('O2', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'), 'validée');
ROLLBACK;

-- CAS-011 (doit passer) : Valider puis expédier : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `commande` SET `statut` = 'expédiée' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-012 (la dernière instruction doit être refusée) : Expédier un brouillon : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'expédiée' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-013 (la dernière instruction doit être refusée) : Annuler une commande expédiée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `commande` SET `statut` = 'expédiée' WHERE `numero_commande` = 'O1';
UPDATE `commande` SET `statut` = 'annulée' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-014 (doit passer) : Annuler une commande validée : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `commande` SET `statut` = 'annulée' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-015 (la dernière instruction doit être refusée) : Annuler une commande dont la facture est validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
UPDATE `facture` SET `statut` = 'validée', `numero_facture` = 'F1', `total_ht` = 10 WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
UPDATE `commande` SET `statut` = 'annulée' WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-016 (la dernière instruction doit être refusée) : Un stock négatif : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `produit` SET `stock_physique` = -1 WHERE `reference` = 'P1';
ROLLBACK;

-- CAS-017 (la dernière instruction doit être refusée) : Réserver plus que le stock : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `produit` SET `stock_reserve` = 11 WHERE `reference` = 'P1';
ROLLBACK;

-- CAS-018 (doit passer) : Réserver tout le stock : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `produit` SET `stock_reserve` = 10 WHERE `reference` = 'P1';
ROLLBACK;

-- CAS-019 (la dernière instruction doit être refusée) : Deux factures pour une commande : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
ROLLBACK;

-- CAS-020 (doit passer) : Deux factures en brouillon sans numéro : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O2', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O2'));
ROLLBACK;

-- CAS-021 (doit passer) : Supprimer une facture en brouillon : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
DELETE FROM `facture` WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
ROLLBACK;

-- CAS-022 (la dernière instruction doit être refusée) : Modifier une facture validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
UPDATE `facture` SET `statut` = 'validée', `numero_facture` = 'F1', `total_ht` = 10 WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
UPDATE `facture` SET `total_ht` = 1 WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
ROLLBACK;

-- CAS-023 (la dernière instruction doit être refusée) : Supprimer une facture validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `facture` (`commande_id`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'));
UPDATE `facture` SET `statut` = 'validée', `numero_facture` = 'F1', `total_ht` = 10 WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
DELETE FROM `facture` WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1');
ROLLBACK;

-- CAS-024 (doit passer) : Une remise de 20 % : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `taux_remise` = 20 WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-025 (la dernière instruction doit être refusée) : Une remise de 30 % : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `taux_remise` = 30 WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-026 (la dernière instruction doit être refusée) : Changer la remise d'une commande validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `commande` SET `taux_remise` = 5 WHERE `numero_commande` = 'O1';
ROLLBACK;

-- CAS-027 (la dernière instruction doit être refusée) : Ajouter une ligne à une commande validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P2'), 1);
ROLLBACK;

-- CAS-028 (la dernière instruction doit être refusée) : Modifier une ligne d'une commande validée : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `contenir` SET `quantite` = 9 WHERE `commande_id` = (SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1') AND `produit_id` = (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1');
ROLLBACK;

-- CAS-029 (la dernière instruction doit être refusée) : Supprimer un client qui a des commandes : refusé
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
DELETE FROM `client` WHERE `numero_client` = 'C1';
ROLLBACK;

-- CAS-030 (doit passer) : Supprimer un client sans commande : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C2', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
DELETE FROM `client` WHERE `numero_client` = 'C2';
ROLLBACK;

-- CAS-031 (doit passer) : Archiver un client qui a des commandes : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `client` SET `archive_le` = '2026-02-01 10:00:00' WHERE `numero_client` = 'C1';
ROLLBACK;

-- CAS-032 (doit passer) : Changer le prix d'un produit déjà commandé : accepté
START TRANSACTION;
INSERT INTO `client` (`numero_client`, `nom`, `email`, `rue`, `code_postal`, `ville`, `pays`) VALUES ('C1', 'Dupont', 'a@exemple.test', '1 rue de l''Essai', '75000', 'Paris', 'France');
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P1', 'Stylo', 2.5, 20, 10);
INSERT INTO `produit` (`reference`, `libelle`, `prix_ht`, `taux_tva`, `stock_physique`) VALUES ('P2', 'Stylo', 2.5, 20, 10);
INSERT INTO `commande` (`numero_commande`, `date_commande`, `client_id`) VALUES ('O1', '2026-01-15', (SELECT `id` FROM (SELECT * FROM `client`) AS `client` WHERE `numero_client` = 'C1'));
INSERT INTO `contenir` (`commande_id`, `produit_id`, `quantite`) VALUES ((SELECT `id` FROM (SELECT * FROM `commande`) AS `commande` WHERE `numero_commande` = 'O1'), (SELECT `id` FROM (SELECT * FROM `produit`) AS `produit` WHERE `reference` = 'P1'), 2);
UPDATE `commande` SET `statut` = 'validée' WHERE `numero_commande` = 'O1';
UPDATE `produit` SET `prix_ht` = 3 WHERE `reference` = 'P1';
ROLLBACK;
