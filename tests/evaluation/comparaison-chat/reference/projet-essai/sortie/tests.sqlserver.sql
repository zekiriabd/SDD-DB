SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
GO
-- Cas de test pour SQL Server. Chaque cas se joue dans une transaction annulée.

-- CAS-001 (la dernière instruction doit être refusée) : Deux clients avec le même numéro : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-002 (la dernière instruction doit être refusée) : Un client sans email : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C2', N'Dupont', NULL, N'1 rue de l''Essai', N'75000', N'Paris', N'France');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-003 (doit passer) : Deux clients avec le même email : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C2', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-004 (la dernière instruction doit être refusée) : Une commande sans client : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O2', N'2026-01-15', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-005 (la dernière instruction doit être refusée) : Une quantité nulle : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P2'), 0);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-006 (la dernière instruction doit être refusée) : Le même produit deux fois dans une commande : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-007 (doit passer) : Un brouillon vide : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O2', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-008 (la dernière instruction doit être refusée) : Deux produits avec la même référence : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-009 (la dernière instruction doit être refusée) : Un statut inconnu : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'perdue' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-010 (la dernière instruction doit être refusée) : Une commande créée directement validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id], [statut]) VALUES (N'O2', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'), N'validée');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-011 (doit passer) : Valider puis expédier : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [commande] SET [statut] = N'expédiée' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-012 (la dernière instruction doit être refusée) : Expédier un brouillon : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'expédiée' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-013 (la dernière instruction doit être refusée) : Annuler une commande expédiée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [commande] SET [statut] = N'expédiée' WHERE [numero_commande] = N'O1';
UPDATE [commande] SET [statut] = N'annulée' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-014 (doit passer) : Annuler une commande validée : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [commande] SET [statut] = N'annulée' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-015 (la dernière instruction doit être refusée) : Annuler une commande dont la facture est validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
UPDATE [facture] SET [statut] = N'validée', [numero_facture] = N'F1', [total_ht] = 10 WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
UPDATE [commande] SET [statut] = N'annulée' WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-016 (la dernière instruction doit être refusée) : Un stock négatif : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [produit] SET [stock_physique] = -1 WHERE [reference] = N'P1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-017 (la dernière instruction doit être refusée) : Réserver plus que le stock : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [produit] SET [stock_reserve] = 11 WHERE [reference] = N'P1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-018 (doit passer) : Réserver tout le stock : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [produit] SET [stock_reserve] = 10 WHERE [reference] = N'P1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-019 (la dernière instruction doit être refusée) : Deux factures pour une commande : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-020 (doit passer) : Deux factures en brouillon sans numéro : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O2', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O2'));
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-021 (doit passer) : Supprimer une facture en brouillon : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
DELETE FROM [facture] WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-022 (la dernière instruction doit être refusée) : Modifier une facture validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
UPDATE [facture] SET [statut] = N'validée', [numero_facture] = N'F1', [total_ht] = 10 WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
UPDATE [facture] SET [total_ht] = 1 WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-023 (la dernière instruction doit être refusée) : Supprimer une facture validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [facture] ([commande_id]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'));
UPDATE [facture] SET [statut] = N'validée', [numero_facture] = N'F1', [total_ht] = 10 WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
DELETE FROM [facture] WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-024 (doit passer) : Une remise de 20 % : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [taux_remise] = 20 WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-025 (la dernière instruction doit être refusée) : Une remise de 30 % : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [taux_remise] = 30 WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-026 (la dernière instruction doit être refusée) : Changer la remise d'une commande validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [commande] SET [taux_remise] = 5 WHERE [numero_commande] = N'O1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-027 (la dernière instruction doit être refusée) : Ajouter une ligne à une commande validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P2'), 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-028 (la dernière instruction doit être refusée) : Modifier une ligne d'une commande validée : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [contenir] SET [quantite] = 9 WHERE [commande_id] = (SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1') AND [produit_id] = (SELECT [id] FROM [produit] WHERE [reference] = N'P1');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-029 (la dernière instruction doit être refusée) : Supprimer un client qui a des commandes : refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
DELETE FROM [client] WHERE [numero_client] = N'C1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-030 (doit passer) : Supprimer un client sans commande : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C2', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
DELETE FROM [client] WHERE [numero_client] = N'C2';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-031 (doit passer) : Archiver un client qui a des commandes : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [client] SET [archive_le] = N'2026-02-01 10:00:00' WHERE [numero_client] = N'C1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- CAS-032 (doit passer) : Changer le prix d'un produit déjà commandé : accepté
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([numero_client], [nom], [email], [rue], [code_postal], [ville], [pays]) VALUES (N'C1', N'Dupont', N'a@exemple.test', N'1 rue de l''Essai', N'75000', N'Paris', N'France');
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P1', N'Stylo', 2.5, 20, 10);
INSERT INTO [produit] ([reference], [libelle], [prix_ht], [taux_tva], [stock_physique]) VALUES (N'P2', N'Stylo', 2.5, 20, 10);
INSERT INTO [commande] ([numero_commande], [date_commande], [client_id]) VALUES (N'O1', N'2026-01-15', (SELECT [id] FROM [client] WHERE [numero_client] = N'C1'));
INSERT INTO [contenir] ([commande_id], [produit_id], [quantite]) VALUES ((SELECT [id] FROM [commande] WHERE [numero_commande] = N'O1'), (SELECT [id] FROM [produit] WHERE [reference] = N'P1'), 2);
UPDATE [commande] SET [statut] = N'validée' WHERE [numero_commande] = N'O1';
UPDATE [produit] SET [prix_ht] = 3 WHERE [reference] = N'P1';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO
