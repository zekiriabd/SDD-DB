SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
GO
-- Cas générés par le moteur, non validés par l'utilisateur, à jouer sur des tables vides, pour SQL Server. Chaque cas se joue dans une transaction annulée.

-- GEN-001 (la dernière instruction doit être refusée) : Produit sans « Référence » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([reference], [fournisseur_id], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-002 (la dernière instruction doit être refusée) : Produit sans « Désignation » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([designation], [fournisseur_id], [reference], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-003 (la dernière instruction doit être refusée) : Produit sans « Catégorie » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([categorie], [fournisseur_id], [reference], [designation], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-004 (la dernière instruction doit être refusée) : Produit sans « Unité de vente » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([unite_de_vente], [fournisseur_id], [reference], [designation], [categorie], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-005 (la dernière instruction doit être refusée) : Produit sans « Prix d'achat HT » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([prix_d_achat_ht], [fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-006 (la dernière instruction doit être refusée) : Produit sans « Prix de vente HT » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([prix_de_vente_ht], [fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-007 (la dernière instruction doit être refusée) : Produit sans « Quantité en stock » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([quantite_en_stock], [fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-008 (la dernière instruction doit être refusée) : Produit sans « Seuil d'alerte » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([seuil_d_alerte], [fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [taux_de_tva]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-009 (la dernière instruction doit être refusée) : Produit sans « Taux de TVA » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([taux_de_tva], [fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-010 (la dernière instruction doit être refusée) : Fournisseur sans « Code fournisseur » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur], [delai_de_livraison_du_fournisseur]) VALUES (NULL, N'A01', N'A01', N'A01', 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-011 (la dernière instruction doit être refusée) : Fournisseur sans « Nom du fournisseur » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([nom_du_fournisseur], [code_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (NULL, N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-012 (la dernière instruction doit être refusée) : Fournisseur sans « Email du fournisseur » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([email_du_fournisseur], [code_fournisseur], [nom_du_fournisseur], [telephone_du_fournisseur]) VALUES (NULL, N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-013 (la dernière instruction doit être refusée) : Fournisseur sans « Téléphone du fournisseur » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([telephone_du_fournisseur], [code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur]) VALUES (NULL, N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-014 (la dernière instruction doit être refusée) : Bon d'achat sans « Numéro de bon d'achat » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([numero_de_bon_d_achat], [fournisseur_id], [date_du_bon_d_achat], [date_de_livraison_souhaitee], [etat_du_bon_d_achat], [date_de_reception]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'2026-01-02', N'2026-01-02', N'en cours', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-015 (la dernière instruction doit être refusée) : Bon d'achat sans « Date du bon d'achat » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([date_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'en cours', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-016 (la dernière instruction doit être refusée) : Bon d'achat sans « État du bon d'achat » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (NULL, (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-017 (la dernière instruction doit être refusée) : Ligne d'achat sans « Quantité achetée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_d_achat] ([quantite_achetee], [bon_d_achat_id], [produit_id], [prix_d_achat_ht_du_bon]) VALUES (NULL, (SELECT [id] FROM [bon_d_achat] WHERE [numero_de_bon_d_achat] = N'BA-0000-0001'), (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-018 (la dernière instruction doit être refusée) : Ligne d'achat sans « Prix d'achat HT du bon » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_d_achat] ([prix_d_achat_ht_du_bon], [bon_d_achat_id], [produit_id], [quantite_achetee]) VALUES (NULL, (SELECT [id] FROM [bon_d_achat] WHERE [numero_de_bon_d_achat] = N'BA-0000-0001'), (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-019 (la dernière instruction doit être refusée) : Client sans « Code client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [email_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-020 (la dernière instruction doit être refusée) : Client sans « Nom du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([nom_du_client], [code_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-021 (la dernière instruction doit être refusée) : Client sans « Type de client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([type_de_client], [code_client], [nom_du_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'A01', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-022 (la dernière instruction doit être refusée) : Client sans « Adresse du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([adresse_du_client], [code_client], [nom_du_client], [type_de_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-023 (la dernière instruction doit être refusée) : Client sans « Code postal du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_postal_du_client], [code_client], [nom_du_client], [type_de_client], [adresse_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-024 (la dernière instruction doit être refusée) : Client sans « Ville du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([ville_du_client], [code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-025 (la dernière instruction doit être refusée) : Client sans « Téléphone du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([telephone_du_client], [code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [date_de_creation_du_client]) VALUES (NULL, N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-026 (la dernière instruction doit être refusée) : Commande sans « Numéro de commande » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_commande], [client_id], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (NULL, (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-027 (la dernière instruction doit être refusée) : Commande sans « Date de commande » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([date_de_commande], [client_id], [numero_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (NULL, (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-028 (la dernière instruction doit être refusée) : Commande sans « Statut de la commande » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (NULL, (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'BL-0000-0001', N'2026-01-02', N'FA-0000-0001', N'2026-01-02', N'2026-01-02', N'A01', N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-029 (la dernière instruction doit être refusée) : Commande sans « Taux de remise » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([taux_de_remise], [client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (NULL, (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-030 (la dernière instruction doit être refusée) : Ligne de commande sans « Quantité commandée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES ((SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_de_commande] ([quantite_commandee], [commande_id], [produit_id], [prix_de_vente_ht_applique], [taux_de_tva_applique]) VALUES (NULL, (SELECT [id] FROM [commande] WHERE [numero_de_commande] = N'CMD-0000-0001'), (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-031 (la dernière instruction doit être refusée) : Ligne de commande sans « Prix de vente HT appliqué » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES ((SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_de_commande] ([prix_de_vente_ht_applique], [commande_id], [produit_id], [quantite_commandee], [taux_de_tva_applique]) VALUES (NULL, (SELECT [id] FROM [commande] WHERE [numero_de_commande] = N'CMD-0000-0001'), (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-032 (la dernière instruction doit être refusée) : Ligne de commande sans « Taux de TVA appliqué » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES ((SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_de_commande] ([taux_de_tva_applique], [commande_id], [produit_id], [quantite_commandee], [prix_de_vente_ht_applique]) VALUES (NULL, (SELECT [id] FROM [commande] WHERE [numero_de_commande] = N'CMD-0000-0001'), (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-033 (la dernière instruction doit être refusée) : Client sans « Date de création du client » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([date_de_creation_du_client], [code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client]) VALUES (NULL, N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-034 (la dernière instruction doit être refusée) : Fournir : Produit lié à un Fournisseur qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (2147483647, N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-035 (la dernière instruction doit être refusée) : Fournir : Produit sans Fournisseur est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES (NULL, N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-036 (la dernière instruction doit être refusée) : Adresser : Bon d'achat lié à un Fournisseur qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES (2147483647, N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-037 (la dernière instruction doit être refusée) : Adresser : Bon d'achat sans Fournisseur est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES (NULL, N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-038 (la dernière instruction doit être refusée) : Ligne d'achat : Ligne d'achat lié à un Bon d'achat qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_d_achat] ([bon_d_achat_id], [produit_id], [quantite_achetee], [prix_d_achat_ht_du_bon]) VALUES (2147483647, (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-039 (la dernière instruction doit être refusée) : Ligne d'achat : Ligne d'achat sans Bon d'achat est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_d_achat] ([bon_d_achat_id], [produit_id], [quantite_achetee], [prix_d_achat_ht_du_bon]) VALUES (NULL, (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-040 (la dernière instruction doit être refusée) : Ligne d'achat : Ligne d'achat lié à un Produit qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
INSERT INTO [ligne_d_achat] ([produit_id], [bon_d_achat_id], [quantite_achetee], [prix_d_achat_ht_du_bon]) VALUES (2147483647, (SELECT [id] FROM [bon_d_achat] WHERE [numero_de_bon_d_achat] = N'BA-0000-0001'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-041 (la dernière instruction doit être refusée) : Ligne d'achat : Ligne d'achat sans Produit est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'en cours', NULL);
INSERT INTO [ligne_d_achat] ([produit_id], [bon_d_achat_id], [quantite_achetee], [prix_d_achat_ht_du_bon]) VALUES (NULL, (SELECT [id] FROM [bon_d_achat] WHERE [numero_de_bon_d_achat] = N'BA-0000-0001'), 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-042 (la dernière instruction doit être refusée) : Passer : Commande lié à un Client qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (2147483647, N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-043 (la dernière instruction doit être refusée) : Passer : Commande sans Client est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (NULL, N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-044 (la dernière instruction doit être refusée) : Ligne de commande : Ligne de commande lié à un Commande qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_de_commande] ([commande_id], [produit_id], [quantite_commandee], [prix_de_vente_ht_applique], [taux_de_tva_applique]) VALUES (2147483647, (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-045 (la dernière instruction doit être refusée) : Ligne de commande : Ligne de commande sans Commande est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [produit] ([fournisseur_id], [reference], [designation], [categorie], [unite_de_vente], [prix_d_achat_ht], [prix_de_vente_ht], [quantite_en_stock], [seuil_d_alerte], [taux_de_tva]) VALUES ((SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'A01', N'A01', N'A01', N'A01', 1, 1, 1, 1, 1);
INSERT INTO [ligne_de_commande] ([commande_id], [produit_id], [quantite_commandee], [prix_de_vente_ht_applique], [taux_de_tva_applique]) VALUES (NULL, (SELECT [id] FROM [produit] WHERE [reference] = N'A01'), 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-046 (la dernière instruction doit être refusée) : Ligne de commande : Ligne de commande lié à un Produit qui n'existe pas est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES ((SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO [ligne_de_commande] ([produit_id], [commande_id], [quantite_commandee], [prix_de_vente_ht_applique], [taux_de_tva_applique]) VALUES (2147483647, (SELECT [id] FROM [commande] WHERE [numero_de_commande] = N'CMD-0000-0001'), 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-047 (la dernière instruction doit être refusée) : Ligne de commande : Ligne de commande sans Produit est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([client_id], [numero_de_commande], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES ((SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
INSERT INTO [ligne_de_commande] ([produit_id], [commande_id], [quantite_commandee], [prix_de_vente_ht_applique], [taux_de_tva_applique]) VALUES (NULL, (SELECT [id] FROM [commande] WHERE [numero_de_commande] = N'CMD-0000-0001'), 1, 1, 1);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-048 (la dernière instruction doit être refusée) : CTR-013 : Bon d'achat avec numero_de_bon_d_achat d'une autre forme est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([numero_de_bon_d_achat], [fournisseur_id], [date_du_bon_d_achat], [etat_du_bon_d_achat], [date_de_reception]) VALUES (N'?', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'2026-01-02', N'en cours', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-049 (la dernière instruction doit être refusée) : CTR-014 : Commande avec numero_de_commande d'une autre forme est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_commande], [client_id], [date_de_commande], [statut_de_la_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'?', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'2026-01-02', N'en préparation', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-050 (la dernière instruction doit être refusée) : CTR-015 : Commande avec numero_de_bon_de_livraison d'une autre forme est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'?', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-051 (la dernière instruction doit être refusée) : CTR-016 : Commande avec numero_de_facture d'une autre forme est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'?', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-052 (la dernière instruction doit être refusée) : CTR-022 : Commande avec numero_de_bon_de_livraison (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'BL-0000-0001');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-053 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_de_livraison (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [date_de_livraison]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-054 (la dernière instruction doit être refusée) : CTR-022 : Commande avec numero_de_facture (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_facture]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'FA-0000-0001');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-055 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_de_facture (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [date_de_facture]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-056 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_d_echeance (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [date_d_echeance]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-057 (la dernière instruction doit être refusée) : CTR-022 : Commande avec nom_facture (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [adresse_facturee], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [nom_facture]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-058 (la dernière instruction doit être refusée) : CTR-022 : Commande avec adresse_facturee (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [code_postal_facture], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [adresse_facturee]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-059 (la dernière instruction doit être refusée) : CTR-022 : Commande avec code_postal_facture (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [ville_facturee], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [code_postal_facture]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-060 (la dernière instruction doit être refusée) : CTR-022 : Commande avec ville_facturee (quand statut_de_la_commande vaut « en préparation »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [ville_facturee]) VALUES (NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-061 (la dernière instruction doit être refusée) : CTR-022 : Commande avec numero_de_bon_de_livraison (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = N'BL-0000-0001' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-062 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_de_livraison (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [date_de_livraison] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-063 (la dernière instruction doit être refusée) : CTR-022 : Commande avec numero_de_facture (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_facture] = N'FA-0000-0001' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-064 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_de_facture (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [date_de_facture] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-065 (la dernière instruction doit être refusée) : CTR-022 : Commande avec date_d_echeance (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [date_d_echeance] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-066 (la dernière instruction doit être refusée) : CTR-022 : Commande avec nom_facture (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [nom_facture] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-067 (la dernière instruction doit être refusée) : CTR-022 : Commande avec adresse_facturee (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [adresse_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-068 (la dernière instruction doit être refusée) : CTR-022 : Commande avec code_postal_facture (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [code_postal_facture] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-069 (la dernière instruction doit être refusée) : CTR-022 : Commande avec ville_facturee (quand statut_de_la_commande vaut « annulée »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-070 (la dernière instruction doit être refusée) : CTR-023 : Commande sans numero_de_bon_de_livraison, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [date_de_livraison] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-071 (la dernière instruction doit être refusée) : CTR-023 : Commande sans date_de_livraison, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-072 (la dernière instruction doit être refusée) : CTR-023 : Commande avec numero_de_facture, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = N'FA-0000-0001' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-073 (la dernière instruction doit être refusée) : CTR-023 : Commande avec date_de_facture, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [date_de_facture] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-074 (la dernière instruction doit être refusée) : CTR-023 : Commande avec date_d_echeance, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [date_d_echeance] = N'2026-01-02' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-075 (la dernière instruction doit être refusée) : CTR-023 : Commande avec nom_facture, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [nom_facture] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-076 (la dernière instruction doit être refusée) : CTR-023 : Commande avec adresse_facturee, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [adresse_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-077 (la dernière instruction doit être refusée) : CTR-023 : Commande avec code_postal_facture, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [code_postal_facture] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-078 (la dernière instruction doit être refusée) : CTR-023 : Commande avec ville_facturee, alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-079 (la dernière instruction doit être refusée) : CTR-024 : Commande sans numero_de_bon_de_livraison, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_bon_de_livraison] = NULL, [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-080 (la dernière instruction doit être refusée) : CTR-024 : Commande sans date_de_livraison, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [date_de_livraison] = NULL, [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-081 (la dernière instruction doit être refusée) : CTR-024 : Commande sans numero_de_facture, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-082 (la dernière instruction doit être refusée) : CTR-024 : Commande sans date_de_facture, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-083 (la dernière instruction doit être refusée) : CTR-024 : Commande sans date_d_echeance, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-084 (la dernière instruction doit être refusée) : CTR-024 : Commande sans nom_facture, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-085 (la dernière instruction doit être refusée) : CTR-024 : Commande sans adresse_facturee, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-086 (la dernière instruction doit être refusée) : CTR-024 : Commande sans code_postal_facture, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-087 (la dernière instruction doit être refusée) : CTR-024 : Commande sans ville_facturee, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-088 (la dernière instruction doit être refusée) : CTR-025 : Bon d'achat sans date_de_reception, alors que la condition l'exige, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'reçu' WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-089 (la dernière instruction doit être refusée) : CTR-026 : Bon d'achat avec date_de_reception (quand etat_du_bon_d_achat vaut « en cours »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-090 (la dernière instruction doit être refusée) : CTR-026 : Bon d'achat avec date_de_reception (quand etat_du_bon_d_achat vaut « annulé »), alors que la condition l'interdit, est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'annulé', [date_de_reception] = N'2026-01-02' WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-091 (la dernière instruction doit être refusée) : CTR-027 : Commande à l'état « livrée » dès la création est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'livrée', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'BL-0000-0001', N'2026-01-02', NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-092 (la dernière instruction doit être refusée) : CTR-027 : Commande à l'état « annulée » dès la création est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'annulée', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-093 (la dernière instruction doit être refusée) : CTR-027 : Commande à l'état « facturée » dès la création est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'facturée', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'BL-0000-0001', N'2026-01-02', N'FA-0000-0001', N'2026-01-02', N'2026-01-02', N'A01', N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-094 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « en préparation » à « facturée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-095 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « livrée » à « en préparation » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'en préparation', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-096 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « livrée » à « annulée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-097 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « annulée » à « en préparation » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'en préparation', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-098 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « annulée » à « livrée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-099 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « annulée » à « facturée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-100 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « facturée » à « en préparation » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'en préparation', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-101 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « facturée » à « livrée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-102 (la dernière instruction doit être refusée) : CTR-027 : Commande de l'état « facturée » à « annulée » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'en préparation', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL);
UPDATE [commande] SET [statut_de_la_commande] = N'livrée', [numero_de_bon_de_livraison] = N'BL-0000-0001', [date_de_livraison] = N'2026-01-02', [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'facturée', [numero_de_facture] = N'FA-0000-0001', [date_de_facture] = N'2026-01-02', [date_d_echeance] = N'2026-01-02', [nom_facture] = N'A01', [adresse_facturee] = N'A01', [code_postal_facture] = N'A01', [ville_facturee] = N'A01' WHERE [numero_de_commande] = N'CMD-0000-0001';
UPDATE [commande] SET [statut_de_la_commande] = N'annulée', [numero_de_bon_de_livraison] = NULL, [date_de_livraison] = NULL, [numero_de_facture] = NULL, [date_de_facture] = NULL, [date_d_echeance] = NULL, [nom_facture] = NULL, [adresse_facturee] = NULL, [code_postal_facture] = NULL, [ville_facturee] = NULL WHERE [numero_de_commande] = N'CMD-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-103 (la dernière instruction doit être refusée) : CTR-027 : Commande à l'état inconnu « ? » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [client] ([code_client], [nom_du_client], [type_de_client], [adresse_du_client], [code_postal_du_client], [ville_du_client], [telephone_du_client], [date_de_creation_du_client]) VALUES (N'A01', N'A01', N'Pro', N'A01', N'A01', N'A01', N'A01', N'2026-01-02');
INSERT INTO [commande] ([statut_de_la_commande], [client_id], [numero_de_commande], [date_de_commande], [taux_de_remise], [numero_de_bon_de_livraison], [date_de_livraison], [numero_de_facture], [date_de_facture], [date_d_echeance], [nom_facture], [adresse_facturee], [code_postal_facture], [ville_facturee]) VALUES (N'?', (SELECT [id] FROM [client] WHERE [code_client] = N'A01'), N'CMD-0000-0001', N'2026-01-02', 1, N'BL-0000-0001', N'2026-01-02', N'FA-0000-0001', N'2026-01-02', N'2026-01-02', N'A01', N'A01', N'A01', N'A01');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-104 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat à l'état « reçu » dès la création est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'reçu', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-105 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat à l'état « annulé » dès la création est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'annulé', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-106 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat de l'état « reçu » à « en cours » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'reçu', [date_de_reception] = N'2026-01-02' WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'en cours', [date_de_reception] = NULL WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-107 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat de l'état « reçu » à « annulé » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'reçu', [date_de_reception] = N'2026-01-02' WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'annulé', [date_de_reception] = NULL WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-108 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat de l'état « annulé » à « en cours » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'annulé', [date_de_reception] = NULL WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'en cours', [date_de_reception] = NULL WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-109 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat de l'état « annulé » à « reçu » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'en cours', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', NULL);
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'annulé', [date_de_reception] = NULL WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
UPDATE [bon_d_achat] SET [etat_du_bon_d_achat] = N'reçu', [date_de_reception] = N'2026-01-02' WHERE [numero_de_bon_d_achat] = N'BA-0000-0001';
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO

-- GEN-110 (la dernière instruction doit être refusée) : CTR-028 : Bon d'achat à l'état inconnu « ? » est refusé
BEGIN TRANSACTION;
GO
INSERT INTO [fournisseur] ([code_fournisseur], [nom_du_fournisseur], [email_du_fournisseur], [telephone_du_fournisseur]) VALUES (N'A01', N'A01', N'A01', N'A01');
INSERT INTO [bon_d_achat] ([etat_du_bon_d_achat], [fournisseur_id], [numero_de_bon_d_achat], [date_du_bon_d_achat], [date_de_reception]) VALUES (N'?', (SELECT [id] FROM [fournisseur] WHERE [code_fournisseur] = N'A01'), N'BA-0000-0001', N'2026-01-02', N'2026-01-02');
GO
IF @@TRANCOUNT > 0 ROLLBACK;
GO
