-- SQL Server 2019 et plus, sur une base vide : sqlcmd -b -I -i <ce fichier>
-- Options exigées par les index filtrés.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET NOCOUNT ON;
GO

CREATE TABLE [dbo].[client] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [code_client] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [nom_du_client] NVARCHAR(100) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [type_de_client] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [adresse_du_client] NVARCHAR(200) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [code_postal_du_client] NVARCHAR(10) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [ville_du_client] NVARCHAR(100) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [email_du_client] NVARCHAR(254) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [telephone_du_client] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [date_de_creation_du_client] DATE NOT NULL CONSTRAINT [df_client__date_de_creation_du_client] DEFAULT CAST(GETDATE() AS DATE),
    CONSTRAINT [pk_client] PRIMARY KEY ([id]),
    CONSTRAINT [uq_client_code_client] UNIQUE ([code_client]),
    CONSTRAINT [ck_client_type_de_client] CHECK ([type_de_client] COLLATE Latin1_General_100_BIN2 IN (N'Pro', N'Particulier'))
);
GO

CREATE TABLE [dbo].[commande] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero_de_commande] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [date_de_commande] DATE NOT NULL CONSTRAINT [df_commande__date_de_commande] DEFAULT CAST(GETDATE() AS DATE),
    [statut_de_la_commande] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL CONSTRAINT [df_commande__statut_de_la_commande] DEFAULT N'en préparation',
    [taux_de_remise] DECIMAL(5,2) NOT NULL CONSTRAINT [df_commande__taux_de_remise] DEFAULT 0,
    [numero_de_bon_de_livraison] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [date_de_livraison] DATE NULL,
    [numero_de_facture] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [date_de_facture] DATE NULL,
    [date_d_echeance] DATE NULL,
    [nom_facture] NVARCHAR(100) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [adresse_facturee] NVARCHAR(200) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [code_postal_facture] NVARCHAR(10) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [ville_facturee] NVARCHAR(100) COLLATE Latin1_General_100_CI_AS_SC NULL,
    [client_id] BIGINT NOT NULL,
    CONSTRAINT [pk_commande] PRIMARY KEY ([id]),
    CONSTRAINT [uq_commande_numero_de_commande] UNIQUE ([numero_de_commande]),
    CONSTRAINT [ck_commande_statut_de_la_commande] CHECK ([statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'en préparation', N'livrée', N'facturée', N'annulée')),
    CONSTRAINT [ck_commande_taux_de_remise] CHECK ([taux_de_remise] >= 0 AND [taux_de_remise] <= 10),
    CONSTRAINT [ck_commande_numero_de_commande_format] CHECK ([numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-1[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-2[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-3[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-4[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-5[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-6[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-7[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-8[0-9][0-9][0-9][0-9]' OR [numero_de_commande] COLLATE Latin1_General_100_BIN2 LIKE N'CMD-[0-9][0-9][0-9][0-9]-9[0-9][0-9][0-9][0-9]'),
    CONSTRAINT [ck_commande_numero_de_bon_de_livraison_format] CHECK ([numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-1[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-2[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-3[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-4[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-5[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-6[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-7[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-8[0-9][0-9][0-9][0-9]' OR [numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2 LIKE N'BL-[0-9][0-9][0-9][0-9]-9[0-9][0-9][0-9][0-9]'),
    CONSTRAINT [ck_commande_numero_de_facture_format] CHECK ([numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-1[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-2[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-3[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-4[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-5[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-6[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-7[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-8[0-9][0-9][0-9][0-9]' OR [numero_de_facture] COLLATE Latin1_General_100_BIN2 LIKE N'FA-[0-9][0-9][0-9][0-9]-9[0-9][0-9][0-9][0-9]'),
    CONSTRAINT [ck_commande_date_de_livraison_date_de_commande] CHECK ([date_de_livraison] >= [date_de_commande]),
    CONSTRAINT [ck_commande_date_de_facture_date_de_livraison] CHECK ([date_de_facture] >= [date_de_livraison]),
    CONSTRAINT [ck_commande_statut_de_la_commande_numero_de_bon_de__238ec8d5] CHECK (NOT ([statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'en préparation', N'annulée')) OR ([numero_de_bon_de_livraison] IS NULL AND [date_de_livraison] IS NULL AND [numero_de_facture] IS NULL AND [date_de_facture] IS NULL AND [date_d_echeance] IS NULL AND [nom_facture] IS NULL AND [adresse_facturee] IS NULL AND [code_postal_facture] IS NULL AND [ville_facturee] IS NULL)),
    CONSTRAINT [ck_commande_statut_de_la_commande_numero_de_bon_de__e14bf7b8] CHECK (NOT ([statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'livrée')) OR ([numero_de_bon_de_livraison] IS NOT NULL AND [date_de_livraison] IS NOT NULL AND [numero_de_facture] IS NULL AND [date_de_facture] IS NULL AND [date_d_echeance] IS NULL AND [nom_facture] IS NULL AND [adresse_facturee] IS NULL AND [code_postal_facture] IS NULL AND [ville_facturee] IS NULL)),
    CONSTRAINT [ck_commande_statut_de_la_commande_numero_de_bon_de__e14b_2] CHECK (NOT ([statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'facturée')) OR ([numero_de_bon_de_livraison] IS NOT NULL AND [date_de_livraison] IS NOT NULL AND [numero_de_facture] IS NOT NULL AND [date_de_facture] IS NOT NULL AND [date_d_echeance] IS NOT NULL AND [nom_facture] IS NOT NULL AND [adresse_facturee] IS NOT NULL AND [code_postal_facture] IS NOT NULL AND [ville_facturee] IS NOT NULL))
);
GO

CREATE TABLE [dbo].[fournisseur] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [code_fournisseur] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [nom_du_fournisseur] NVARCHAR(100) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [email_du_fournisseur] NVARCHAR(254) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [telephone_du_fournisseur] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [delai_de_livraison_du_fournisseur] INT NULL,
    CONSTRAINT [pk_fournisseur] PRIMARY KEY ([id]),
    CONSTRAINT [uq_fournisseur_code_fournisseur] UNIQUE ([code_fournisseur]),
    CONSTRAINT [ck_fournisseur_delai_de_livraison_du_fournisseur] CHECK ([delai_de_livraison_du_fournisseur] >= 0)
);
GO

CREATE TABLE [dbo].[bon_d_achat] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero_de_bon_d_achat] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [date_du_bon_d_achat] DATE NOT NULL CONSTRAINT [df_bon_d_achat__date_du_bon_d_achat] DEFAULT CAST(GETDATE() AS DATE),
    [date_de_livraison_souhaitee] DATE NULL,
    [etat_du_bon_d_achat] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL CONSTRAINT [df_bon_d_achat__etat_du_bon_d_achat] DEFAULT N'en cours',
    [date_de_reception] DATE NULL,
    [fournisseur_id] BIGINT NOT NULL,
    CONSTRAINT [pk_bon_d_achat] PRIMARY KEY ([id]),
    CONSTRAINT [uq_bon_d_achat_numero_de_bon_d_achat] UNIQUE ([numero_de_bon_d_achat]),
    CONSTRAINT [ck_bon_d_achat_etat_du_bon_d_achat] CHECK ([etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'en cours', N'reçu', N'annulé')),
    CONSTRAINT [ck_bon_d_achat_numero_de_bon_d_achat_format] CHECK ([numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-1[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-2[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-3[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-4[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-5[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-6[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-7[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-8[0-9][0-9][0-9][0-9]' OR [numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2 LIKE N'BA-[0-9][0-9][0-9][0-9]-9[0-9][0-9][0-9][0-9]'),
    CONSTRAINT [ck_bon_d_achat_date_de_reception_date_du_bon_d_achat] CHECK ([date_de_reception] >= [date_du_bon_d_achat]),
    CONSTRAINT [ck_bon_d_achat_etat_du_bon_d_achat_date_de_reception] CHECK (NOT ([etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'reçu')) OR ([date_de_reception] IS NOT NULL)),
    CONSTRAINT [ck_bon_d_achat_etat_du_bon_d_achat_date_de_reception_2] CHECK (NOT ([etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'en cours', N'annulé')) OR ([date_de_reception] IS NULL))
);
GO

CREATE TABLE [dbo].[produit] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [reference] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [designation] NVARCHAR(150) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [categorie] NVARCHAR(50) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [unite_de_vente] NVARCHAR(20) COLLATE Latin1_General_100_CI_AS_SC NOT NULL,
    [prix_d_achat_ht] DECIMAL(10,2) NOT NULL,
    [prix_de_vente_ht] DECIMAL(10,2) NOT NULL,
    [quantite_en_stock] DECIMAL(10,2) NOT NULL CONSTRAINT [df_produit__quantite_en_stock] DEFAULT 0,
    [seuil_d_alerte] DECIMAL(10,2) NOT NULL CONSTRAINT [df_produit__seuil_d_alerte] DEFAULT 0,
    [taux_de_tva] DECIMAL(5,2) NOT NULL CONSTRAINT [df_produit__taux_de_tva] DEFAULT 20,
    [fournisseur_id] BIGINT NOT NULL,
    CONSTRAINT [pk_produit] PRIMARY KEY ([id]),
    CONSTRAINT [uq_produit_reference] UNIQUE ([reference]),
    CONSTRAINT [ck_produit_quantite_en_stock] CHECK ([quantite_en_stock] >= 0),
    CONSTRAINT [ck_produit_prix_d_achat_ht] CHECK ([prix_d_achat_ht] >= 0),
    CONSTRAINT [ck_produit_prix_de_vente_ht] CHECK ([prix_de_vente_ht] >= 0),
    CONSTRAINT [ck_produit_seuil_d_alerte] CHECK ([seuil_d_alerte] >= 0),
    CONSTRAINT [ck_produit_taux_de_tva] CHECK ([taux_de_tva] >= 0 AND [taux_de_tva] <= 100)
);
GO

CREATE TABLE [dbo].[ligne_d_achat] (
    [bon_d_achat_id] BIGINT NOT NULL,
    [produit_id] BIGINT NOT NULL,
    [quantite_achetee] DECIMAL(10,2) NOT NULL,
    [prix_d_achat_ht_du_bon] DECIMAL(10,2) NOT NULL,
    CONSTRAINT [pk_ligne_d_achat] PRIMARY KEY ([bon_d_achat_id], [produit_id]),
    CONSTRAINT [ck_ligne_d_achat_prix_d_achat_ht_du_bon] CHECK ([prix_d_achat_ht_du_bon] >= 0),
    CONSTRAINT [ck_ligne_d_achat_quantite_achetee] CHECK ([quantite_achetee] > 0)
);
GO

CREATE TABLE [dbo].[ligne_de_commande] (
    [commande_id] BIGINT NOT NULL,
    [produit_id] BIGINT NOT NULL,
    [quantite_commandee] DECIMAL(10,2) NOT NULL,
    [prix_de_vente_ht_applique] DECIMAL(10,2) NOT NULL,
    [taux_de_tva_applique] DECIMAL(5,2) NOT NULL,
    CONSTRAINT [pk_ligne_de_commande] PRIMARY KEY ([commande_id], [produit_id]),
    CONSTRAINT [ck_ligne_de_commande_prix_de_vente_ht_applique] CHECK ([prix_de_vente_ht_applique] >= 0),
    CONSTRAINT [ck_ligne_de_commande_taux_de_tva_applique] CHECK ([taux_de_tva_applique] >= 0 AND [taux_de_tva_applique] <= 100),
    CONSTRAINT [ck_ligne_de_commande_quantite_commandee] CHECK ([quantite_commandee] > 0)
);
GO

ALTER TABLE [dbo].[commande] ADD CONSTRAINT [fk_commande_client_id]
    FOREIGN KEY ([client_id]) REFERENCES [dbo].[client] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[bon_d_achat] ADD CONSTRAINT [fk_bon_d_achat_fournisseur_id]
    FOREIGN KEY ([fournisseur_id]) REFERENCES [dbo].[fournisseur] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[produit] ADD CONSTRAINT [fk_produit_fournisseur_id]
    FOREIGN KEY ([fournisseur_id]) REFERENCES [dbo].[fournisseur] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[ligne_d_achat] ADD CONSTRAINT [fk_ligne_d_achat_bon_d_achat_id]
    FOREIGN KEY ([bon_d_achat_id]) REFERENCES [dbo].[bon_d_achat] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[ligne_d_achat] ADD CONSTRAINT [fk_ligne_d_achat_produit_id]
    FOREIGN KEY ([produit_id]) REFERENCES [dbo].[produit] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[ligne_de_commande] ADD CONSTRAINT [fk_ligne_de_commande_commande_id]
    FOREIGN KEY ([commande_id]) REFERENCES [dbo].[commande] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[ligne_de_commande] ADD CONSTRAINT [fk_ligne_de_commande_produit_id]
    FOREIGN KEY ([produit_id]) REFERENCES [dbo].[produit] ([id]) ON DELETE NO ACTION;
GO

CREATE UNIQUE INDEX [uq_commande_numero_de_bon_de_livraison] ON [dbo].[commande] ([numero_de_bon_de_livraison])
    WHERE [numero_de_bon_de_livraison] IS NOT NULL;
CREATE UNIQUE INDEX [uq_commande_numero_de_facture] ON [dbo].[commande] ([numero_de_facture])
    WHERE [numero_de_facture] IS NOT NULL;
CREATE INDEX [ix_commande_client_id] ON [dbo].[commande] ([client_id]);
CREATE INDEX [ix_bon_d_achat_fournisseur_id] ON [dbo].[bon_d_achat] ([fournisseur_id]);
CREATE INDEX [ix_produit_fournisseur_id] ON [dbo].[produit] ([fournisseur_id]);
CREATE INDEX [ix_ligne_d_achat_produit_id] ON [dbo].[ligne_d_achat] ([produit_id]);
CREATE INDEX [ix_ligne_de_commande_produit_id] ON [dbo].[ligne_de_commande] ([produit_id]);
GO

EXEC sys.sp_addextendedproperty N'MS_Description', N'Professionnel ou particulier qui achète des produits.', N'SCHEMA', N'dbo', N'TABLE', N'client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code qui identifie le client.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'code_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Nom de l''entreprise ou de la personne.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'nom_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Distingue un client professionnel d''un particulier.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'type_de_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro et rue.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'adresse_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code postal de l''adresse.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'code_postal_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Ville de l''adresse.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'ville_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Adresse électronique du client.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'email_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro de téléphone du client.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'telephone_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Jour où la fiche du client est créée, rempli automatiquement. Elle sert de départ au délai de conservation d''un particulier qui n''a jamais commandé.', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'date_de_creation_du_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Demande de produits passée par un client ; elle est livrée en une fois, puis facturée. Elle porte le numéro et la date de son bon de livraison et de sa facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro qui identifie la commande.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'numero_de_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date à laquelle le client passe la commande.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'date_de_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Avancement de la commande.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'statut_de_la_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Pourcentage de remise accordé sur toute la commande.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'taux_de_remise';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro qui identifie le bon de livraison.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'numero_de_bon_de_livraison';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date à laquelle la commande est livrée au client.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'date_de_livraison';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro qui identifie la facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'numero_de_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date à laquelle la facture est émise.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'date_de_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date limite de paiement : date de facture plus 30 jours, calculée à l''émission puis gardée.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'date_d_echeance';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Nom du client recopié sur la facture ; pour un particulier, remplacé par une valeur neutre 10 ans après la date de facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'nom_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro et rue du client recopiés sur la facture ; pour un particulier, remplacé par une valeur neutre 10 ans après la date de facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'adresse_facturee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code postal du client recopié sur la facture ; pour un particulier, remplacé par une valeur neutre 10 ans après la date de facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'code_postal_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Ville du client recopiée sur la facture ; pour un particulier, remplacé par une valeur neutre 10 ans après la date de facture.', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'ville_facturee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Passer', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'client_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Entreprise auprès de laquelle les produits sont achetés.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code qui identifie le fournisseur.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'code_fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Raison sociale du fournisseur.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'nom_du_fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Adresse électronique du fournisseur.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'email_du_fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro de téléphone du fournisseur.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'telephone_du_fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Nombre de jours entre la commande au fournisseur et sa livraison.', N'SCHEMA', N'dbo', N'TABLE', N'fournisseur', N'COLUMN', N'delai_de_livraison_du_fournisseur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Demande d''achat de produits adressée à un fournisseur.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro qui identifie le bon d''achat.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'numero_de_bon_d_achat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date à laquelle le bon d''achat est établi.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'date_du_bon_d_achat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Date à laquelle on souhaite recevoir les produits du bon d''achat.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'date_de_livraison_souhaitee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Avancement du bon d''achat.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'etat_du_bon_d_achat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Jour où les produits du bon d''achat sont reçus et entrent en stock.', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'date_de_reception';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Adresser', N'SCHEMA', N'dbo', N'TABLE', N'bon_d_achat', N'COLUMN', N'fournisseur_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Article vendu par la quincaillerie et suivi en stock.', N'SCHEMA', N'dbo', N'TABLE', N'produit';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code qui identifie le produit.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'reference';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Nom commercial du produit.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'designation';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Famille à laquelle appartient le produit.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'categorie';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Unité dans laquelle le produit est compté et vendu.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'unite_de_vente';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Prix d''achat actuel d''une unité, hors taxes.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'prix_d_achat_ht';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Prix de vente actuel d''une unité, hors taxes.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'prix_de_vente_ht';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Quantité présente dans le dépôt, dans l''unité de vente.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'quantite_en_stock';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Quantité sous laquelle il faut recommander le produit.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'seuil_d_alerte';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Taux de TVA actuel du produit.', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'taux_de_tva';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Fournir', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'fournisseur_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne d''achat', N'SCHEMA', N'dbo', N'TABLE', N'ligne_d_achat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne d''achat', N'SCHEMA', N'dbo', N'TABLE', N'ligne_d_achat', N'COLUMN', N'bon_d_achat_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne d''achat', N'SCHEMA', N'dbo', N'TABLE', N'ligne_d_achat', N'COLUMN', N'produit_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Quantité demandée au fournisseur, pour chaque produit du bon d''achat, ramenée avant la réception à la quantité réellement arrivée.', N'SCHEMA', N'dbo', N'TABLE', N'ligne_d_achat', N'COLUMN', N'quantite_achetee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Prix d''achat unitaire hors taxes, pour chaque produit du bon d''achat, proposé depuis la fiche du produit et corrigible jusqu''à la réception.', N'SCHEMA', N'dbo', N'TABLE', N'ligne_d_achat', N'COLUMN', N'prix_d_achat_ht_du_bon';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne de commande', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne de commande', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande', N'COLUMN', N'commande_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association Ligne de commande', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande', N'COLUMN', N'produit_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Quantité demandée par le client, pour chaque produit de la commande.', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande', N'COLUMN', N'quantite_commandee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Prix de vente unitaire hors taxes de la fiche, recopié pour chaque produit de la commande, jamais saisi à la main.', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande', N'COLUMN', N'prix_de_vente_ht_applique';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Taux de TVA du produit, gardé pour chaque produit de la commande.', N'SCHEMA', N'dbo', N'TABLE', N'ligne_de_commande', N'COLUMN', N'taux_de_tva_applique';
GO

CREATE TRIGGER [dbo].[tr_commande_statut_de_la_commande] ON [dbo].[commande]
AFTER INSERT, UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM deleted) AND EXISTS (
        SELECT 1 FROM inserted AS i
        WHERE i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IS NULL OR NOT i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'en préparation'))
        THROW 50001, N'commande : statut_de_la_commande initial non permis (RG-014, RG-015, RG-018, RG-033)', 1;
    IF EXISTS (
        SELECT 1 FROM inserted AS i JOIN deleted AS d ON d.[id] = i.[id]
        WHERE EXISTS (SELECT i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 EXCEPT SELECT d.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2) AND NOT EXISTS (SELECT 1 WHERE (d.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'en préparation' AND i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'livrée') OR (d.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'en préparation' AND i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'annulée') OR (d.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'livrée' AND i.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 = N'facturée')))
        THROW 50001, N'commande : passage de statut_de_la_commande non permis (RG-014, RG-015, RG-018, RG-033)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_commande_verrou_1] ON [dbo].[commande]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande])
        FROM deleted AS x
        WHERE x.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'en préparation')
        EXCEPT
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande])
        FROM inserted AS x)
        THROW 50001, N'commande : ligne verrouillée par statut_de_la_commande (RG-040, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_commande_verrou_2] ON [dbo].[commande]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[client_id]
        FROM deleted AS x
        WHERE x.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'livrée')
        EXCEPT
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[client_id]
        FROM inserted AS x)
        THROW 50001, N'commande : ligne verrouillée par statut_de_la_commande (RG-040, RG-041, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_commande_verrou_3] ON [dbo].[commande]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[date_de_commande], x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[date_de_livraison], x.[numero_de_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_facture]), x.[date_de_facture], x.[date_d_echeance], x.[nom_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_facture]), x.[adresse_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[adresse_facturee]), x.[code_postal_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_facture]), x.[ville_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_facturee]), x.[client_id]
        FROM deleted AS x
        WHERE x.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'facturée')
        EXCEPT
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[date_de_commande], x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[date_de_livraison], x.[numero_de_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_facture]), x.[date_de_facture], x.[date_d_echeance], x.[nom_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_facture]), x.[adresse_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[adresse_facturee]), x.[code_postal_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_facture]), x.[ville_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_facturee]), x.[client_id]
        FROM inserted AS x)
        THROW 50001, N'commande : ligne verrouillée par statut_de_la_commande (RG-020, RG-040, RG-041, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_commande_verrou_4] ON [dbo].[commande]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[date_de_commande], x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[date_de_livraison], x.[numero_de_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_facture]), x.[date_de_facture], x.[date_d_echeance], x.[nom_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_facture]), x.[adresse_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[adresse_facturee]), x.[code_postal_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_facture]), x.[ville_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_facturee]), x.[client_id]
        FROM deleted AS x
        WHERE x.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'annulée')
        EXCEPT
        SELECT x.[id], x.[numero_de_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_commande]), x.[date_de_commande], x.[taux_de_remise], x.[numero_de_bon_de_livraison] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_de_livraison]), x.[date_de_livraison], x.[numero_de_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_facture]), x.[date_de_facture], x.[date_d_echeance], x.[nom_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_facture]), x.[adresse_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[adresse_facturee]), x.[code_postal_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_facture]), x.[ville_facturee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_facturee]), x.[client_id]
        FROM inserted AS x)
        THROW 50001, N'commande : ligne verrouillée par statut_de_la_commande (RG-033, RG-040, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_bon_d_achat_etat_du_bon_d_achat] ON [dbo].[bon_d_achat]
AFTER INSERT, UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM deleted) AND EXISTS (
        SELECT 1 FROM inserted AS i
        WHERE i.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IS NULL OR NOT i.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'en cours'))
        THROW 50001, N'bon_d_achat : etat_du_bon_d_achat initial non permis (RG-008, RG-034)', 1;
    IF EXISTS (
        SELECT 1 FROM inserted AS i JOIN deleted AS d ON d.[id] = i.[id]
        WHERE EXISTS (SELECT i.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 EXCEPT SELECT d.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2) AND NOT EXISTS (SELECT 1 WHERE (d.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 = N'en cours' AND i.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 = N'reçu') OR (d.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 = N'en cours' AND i.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 = N'annulé')))
        THROW 50001, N'bon_d_achat : passage de etat_du_bon_d_achat non permis (RG-008, RG-034)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_bon_d_achat_verrou_1] ON [dbo].[bon_d_achat]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat])
        FROM deleted AS x
        WHERE x.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'en cours')
        EXCEPT
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat])
        FROM inserted AS x)
        THROW 50001, N'bon_d_achat : ligne verrouillée par etat_du_bon_d_achat (RG-040, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_bon_d_achat_verrou_2] ON [dbo].[bon_d_achat]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat]), x.[date_de_reception], x.[fournisseur_id]
        FROM deleted AS x
        WHERE x.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'reçu')
        EXCEPT
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat]), x.[date_de_reception], x.[fournisseur_id]
        FROM inserted AS x)
        THROW 50001, N'bon_d_achat : ligne verrouillée par etat_du_bon_d_achat (RG-040, RG-041, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_bon_d_achat_verrou_3] ON [dbo].[bon_d_achat]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat]), x.[date_du_bon_d_achat], x.[date_de_livraison_souhaitee], x.[date_de_reception], x.[fournisseur_id]
        FROM deleted AS x
        WHERE x.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'annulé')
        EXCEPT
        SELECT x.[id], x.[numero_de_bon_d_achat] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_de_bon_d_achat]), x.[date_du_bon_d_achat], x.[date_de_livraison_souhaitee], x.[date_de_reception], x.[fournisseur_id]
        FROM inserted AS x)
        THROW 50001, N'bon_d_achat : ligne verrouillée par etat_du_bon_d_achat (RG-034, RG-040, RG-046)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_ligne_d_achat_verrou_1] ON [dbo].[ligne_d_achat]
AFTER INSERT, UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[bon_d_achat_id], x.[produit_id], x.[quantite_achetee], x.[prix_d_achat_ht_du_bon]
        FROM deleted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[bon_d_achat] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[bon_d_achat_id] AND l.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'reçu', N'annulé'))
        EXCEPT
        SELECT x.[bon_d_achat_id], x.[produit_id], x.[quantite_achetee], x.[prix_d_achat_ht_du_bon]
        FROM inserted AS x) OR EXISTS (
        SELECT x.[bon_d_achat_id], x.[produit_id], x.[quantite_achetee], x.[prix_d_achat_ht_du_bon]
        FROM inserted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[bon_d_achat] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[bon_d_achat_id] AND l.[etat_du_bon_d_achat] COLLATE Latin1_General_100_BIN2 IN (N'reçu', N'annulé'))
        EXCEPT
        SELECT x.[bon_d_achat_id], x.[produit_id], x.[quantite_achetee], x.[prix_d_achat_ht_du_bon]
        FROM deleted AS x)
        THROW 50001, N'ligne_d_achat : ligne verrouillée par etat_du_bon_d_achat de bon_d_achat (RG-034, RG-041, RG-044)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_ligne_de_commande_verrou_1] ON [dbo].[ligne_de_commande]
AFTER INSERT, UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[commande_id], x.[produit_id], x.[quantite_commandee], x.[prix_de_vente_ht_applique], x.[taux_de_tva_applique]
        FROM deleted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[commande] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[commande_id] AND l.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'livrée', N'facturée', N'annulée'))
        EXCEPT
        SELECT x.[commande_id], x.[produit_id], x.[quantite_commandee], x.[prix_de_vente_ht_applique], x.[taux_de_tva_applique]
        FROM inserted AS x) OR EXISTS (
        SELECT x.[commande_id], x.[produit_id], x.[quantite_commandee], x.[prix_de_vente_ht_applique], x.[taux_de_tva_applique]
        FROM inserted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[commande] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[commande_id] AND l.[statut_de_la_commande] COLLATE Latin1_General_100_BIN2 IN (N'livrée', N'facturée', N'annulée'))
        EXCEPT
        SELECT x.[commande_id], x.[produit_id], x.[quantite_commandee], x.[prix_de_vente_ht_applique], x.[taux_de_tva_applique]
        FROM deleted AS x)
        THROW 50001, N'ligne_de_commande : ligne verrouillée par statut_de_la_commande de commande (RG-020, RG-022, RG-033, RG-041)', 1;
END;
GO
