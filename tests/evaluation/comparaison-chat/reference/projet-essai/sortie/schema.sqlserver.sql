-- SQL Server 2019 et plus, sur une base vide : sqlcmd -b -I -i <ce fichier>
-- Options exigées par les index filtrés.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET NOCOUNT ON;
GO

CREATE TABLE [dbo].[client] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero_client] NVARCHAR(20) NOT NULL,
    [nom] NVARCHAR(150) NOT NULL,
    [email] NVARCHAR(254) NOT NULL,
    [rue] NVARCHAR(200) NOT NULL,
    [code_postal] NVARCHAR(20) NOT NULL,
    [ville] NVARCHAR(100) NOT NULL,
    [pays] NVARCHAR(60) NOT NULL,
    [archive_le] DATETIME2(7) NULL,
    CONSTRAINT [pk_client] PRIMARY KEY ([id]),
    CONSTRAINT [uq_client_numero_client] UNIQUE ([numero_client])
);
GO

CREATE TABLE [dbo].[commande] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero_commande] NVARCHAR(20) NOT NULL,
    [date_commande] DATE NOT NULL,
    [statut] NVARCHAR(20) NOT NULL CONSTRAINT [df_commande__statut] DEFAULT N'brouillon',
    [taux_remise] DECIMAL(5,2) NOT NULL CONSTRAINT [df_commande__taux_remise] DEFAULT 0,
    [client_id] BIGINT NOT NULL,
    CONSTRAINT [pk_commande] PRIMARY KEY ([id]),
    CONSTRAINT [uq_commande_numero_commande] UNIQUE ([numero_commande]),
    CONSTRAINT [ck_commande_taux_remise] CHECK ([taux_remise] >= 0 AND [taux_remise] <= 20),
    CONSTRAINT [ck_commande_statut] CHECK ([statut] COLLATE Latin1_General_100_BIN2 IN (N'brouillon', N'validée', N'annulée', N'expédiée'))
);
GO

CREATE TABLE [dbo].[facture] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero_facture] NVARCHAR(20) NULL,
    [date_facture] DATE NULL,
    [statut] NVARCHAR(20) NOT NULL CONSTRAINT [df_facture__statut] DEFAULT N'brouillon',
    [nom_client_fige] NVARCHAR(150) NULL,
    [rue_figee] NVARCHAR(200) NULL,
    [code_postal_fige] NVARCHAR(20) NULL,
    [ville_figee] NVARCHAR(100) NULL,
    [pays_fige] NVARCHAR(60) NULL,
    [total_ht] DECIMAL(14,2) NULL,
    [total_tva] DECIMAL(14,2) NULL,
    [total_ttc] DECIMAL(14,2) NULL,
    [commande_id] BIGINT NOT NULL,
    CONSTRAINT [pk_facture] PRIMARY KEY ([id]),
    CONSTRAINT [uq_facture_commande_id] UNIQUE ([commande_id]),
    CONSTRAINT [ck_facture_statut] CHECK ([statut] COLLATE Latin1_General_100_BIN2 IN (N'brouillon', N'validée'))
);
GO

CREATE TABLE [dbo].[produit] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [reference] NVARCHAR(30) NOT NULL,
    [libelle] NVARCHAR(200) NOT NULL,
    [prix_ht] DECIMAL(12,2) NOT NULL,
    [taux_tva] DECIMAL(5,2) NOT NULL,
    [stock_physique] INT NOT NULL CONSTRAINT [df_produit__stock_physique] DEFAULT 0,
    [stock_reserve] INT NOT NULL CONSTRAINT [df_produit__stock_reserve] DEFAULT 0,
    CONSTRAINT [pk_produit] PRIMARY KEY ([id]),
    CONSTRAINT [uq_produit_reference] UNIQUE ([reference]),
    CONSTRAINT [ck_produit_stock_reserve] CHECK ([stock_reserve] >= 0),
    CONSTRAINT [ck_produit_stock_reserve_stock_physique] CHECK ([stock_reserve] <= [stock_physique])
);
GO

CREATE TABLE [dbo].[contenir] (
    [commande_id] BIGINT NOT NULL,
    [produit_id] BIGINT NOT NULL,
    [quantite] INT NOT NULL,
    [libelle_fige] NVARCHAR(200) NULL,
    [prix_ht_fige] DECIMAL(12,2) NULL,
    [taux_tva_fige] DECIMAL(5,2) NULL,
    CONSTRAINT [pk_contenir] PRIMARY KEY ([commande_id], [produit_id]),
    CONSTRAINT [ck_contenir_quantite] CHECK ([quantite] > 0)
);
GO

ALTER TABLE [dbo].[commande] ADD CONSTRAINT [fk_commande_client_id]
    FOREIGN KEY ([client_id]) REFERENCES [dbo].[client] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[facture] ADD CONSTRAINT [fk_facture_commande_id]
    FOREIGN KEY ([commande_id]) REFERENCES [dbo].[commande] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[contenir] ADD CONSTRAINT [fk_contenir_commande_id]
    FOREIGN KEY ([commande_id]) REFERENCES [dbo].[commande] ([id]) ON DELETE CASCADE;
ALTER TABLE [dbo].[contenir] ADD CONSTRAINT [fk_contenir_produit_id]
    FOREIGN KEY ([produit_id]) REFERENCES [dbo].[produit] ([id]) ON DELETE NO ACTION;
GO

CREATE INDEX [ix_commande_client_id] ON [dbo].[commande] ([client_id]);
CREATE UNIQUE INDEX [uq_facture_numero_facture] ON [dbo].[facture] ([numero_facture])
    WHERE [numero_facture] IS NOT NULL;
CREATE INDEX [ix_contenir_produit_id] ON [dbo].[contenir] ([produit_id]);
GO

EXEC sys.sp_addextendedproperty N'MS_Description', N'client', N'SCHEMA', N'dbo', N'TABLE', N'client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'numero_client', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'numero_client';
EXEC sys.sp_addextendedproperty N'MS_Description', N'nom', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'nom';
EXEC sys.sp_addextendedproperty N'MS_Description', N'email', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'email';
EXEC sys.sp_addextendedproperty N'MS_Description', N'rue', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'rue';
EXEC sys.sp_addextendedproperty N'MS_Description', N'code_postal', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'code_postal';
EXEC sys.sp_addextendedproperty N'MS_Description', N'ville', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'ville';
EXEC sys.sp_addextendedproperty N'MS_Description', N'pays', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'pays';
EXEC sys.sp_addextendedproperty N'MS_Description', N'archive_le', N'SCHEMA', N'dbo', N'TABLE', N'client', N'COLUMN', N'archive_le';
EXEC sys.sp_addextendedproperty N'MS_Description', N'commande', N'SCHEMA', N'dbo', N'TABLE', N'commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'numero_commande', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'numero_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'date_commande', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'date_commande';
EXEC sys.sp_addextendedproperty N'MS_Description', N'statut', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'statut';
EXEC sys.sp_addextendedproperty N'MS_Description', N'taux_remise', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'taux_remise';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association PASSER', N'SCHEMA', N'dbo', N'TABLE', N'commande', N'COLUMN', N'client_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'facture', N'SCHEMA', N'dbo', N'TABLE', N'facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'numero_facture', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'numero_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'date_facture', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'date_facture';
EXEC sys.sp_addextendedproperty N'MS_Description', N'statut', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'statut';
EXEC sys.sp_addextendedproperty N'MS_Description', N'nom_client_fige', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'nom_client_fige';
EXEC sys.sp_addextendedproperty N'MS_Description', N'rue_figee', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'rue_figee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'code_postal_fige', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'code_postal_fige';
EXEC sys.sp_addextendedproperty N'MS_Description', N'ville_figee', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'ville_figee';
EXEC sys.sp_addextendedproperty N'MS_Description', N'pays_fige', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'pays_fige';
EXEC sys.sp_addextendedproperty N'MS_Description', N'total_ht', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'total_ht';
EXEC sys.sp_addextendedproperty N'MS_Description', N'total_tva', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'total_tva';
EXEC sys.sp_addextendedproperty N'MS_Description', N'total_ttc', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'total_ttc';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association FACTURER', N'SCHEMA', N'dbo', N'TABLE', N'facture', N'COLUMN', N'commande_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'produit', N'SCHEMA', N'dbo', N'TABLE', N'produit';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'reference', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'reference';
EXEC sys.sp_addextendedproperty N'MS_Description', N'libelle', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'libelle';
EXEC sys.sp_addextendedproperty N'MS_Description', N'prix_ht', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'prix_ht';
EXEC sys.sp_addextendedproperty N'MS_Description', N'taux_tva', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'taux_tva';
EXEC sys.sp_addextendedproperty N'MS_Description', N'stock_physique', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'stock_physique';
EXEC sys.sp_addextendedproperty N'MS_Description', N'stock_reserve', N'SCHEMA', N'dbo', N'TABLE', N'produit', N'COLUMN', N'stock_reserve';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association CONTENIR', N'SCHEMA', N'dbo', N'TABLE', N'contenir';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association CONTENIR', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'commande_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association CONTENIR', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'produit_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'quantite', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'quantite';
EXEC sys.sp_addextendedproperty N'MS_Description', N'libelle_fige', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'libelle_fige';
EXEC sys.sp_addextendedproperty N'MS_Description', N'prix_ht_fige', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'prix_ht_fige';
EXEC sys.sp_addextendedproperty N'MS_Description', N'taux_tva_fige', N'SCHEMA', N'dbo', N'TABLE', N'contenir', N'COLUMN', N'taux_tva_fige';
GO

CREATE TRIGGER [dbo].[tr_commande_statut] ON [dbo].[commande]
AFTER INSERT, UPDATE AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM deleted) AND EXISTS (
        SELECT 1 FROM inserted AS i
        WHERE i.[statut] COLLATE Latin1_General_100_BIN2 IS NULL OR NOT i.[statut] COLLATE Latin1_General_100_BIN2 IN (N'brouillon'))
        THROW 50001, N'commande : statut initial non permis (RG-005, RG-006, Q-010, Q-011)', 1;
    IF EXISTS (
        SELECT 1 FROM inserted AS i JOIN deleted AS d ON d.[id] = i.[id]
        WHERE EXISTS (SELECT i.[statut] COLLATE Latin1_General_100_BIN2 EXCEPT SELECT d.[statut] COLLATE Latin1_General_100_BIN2) AND NOT EXISTS (SELECT 1 WHERE (d.[statut] COLLATE Latin1_General_100_BIN2 = N'brouillon' AND i.[statut] COLLATE Latin1_General_100_BIN2 = N'validée') OR (d.[statut] COLLATE Latin1_General_100_BIN2 = N'brouillon' AND i.[statut] COLLATE Latin1_General_100_BIN2 = N'annulée') OR (d.[statut] COLLATE Latin1_General_100_BIN2 = N'validée' AND i.[statut] COLLATE Latin1_General_100_BIN2 = N'expédiée') OR (d.[statut] COLLATE Latin1_General_100_BIN2 = N'validée' AND i.[statut] COLLATE Latin1_General_100_BIN2 = N'annulée')))
        THROW 50001, N'commande : passage de statut non permis (RG-005, RG-006, Q-010, Q-011)', 1;
    IF EXISTS (
        SELECT 1 FROM inserted AS i JOIN deleted AS d ON d.[id] = i.[id]
        WHERE EXISTS (SELECT i.[statut] COLLATE Latin1_General_100_BIN2 EXCEPT SELECT d.[statut] COLLATE Latin1_General_100_BIN2) AND i.[statut] COLLATE Latin1_General_100_BIN2 = N'annulée' AND EXISTS (SELECT 1 FROM [dbo].[facture] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[commande_id] = i.[id] AND l.[statut] COLLATE Latin1_General_100_BIN2 IN (N'validée')))
        THROW 50001, N'commande : passage de statut à « annulée » interdit par facture (RG-005, RG-006, Q-010, Q-011)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_commande_verrou_1] ON [dbo].[commande]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_commande]), x.[date_commande], x.[taux_remise], x.[client_id]
        FROM deleted AS x
        WHERE x.[statut] COLLATE Latin1_General_100_BIN2 IN (N'validée', N'expédiée', N'annulée')
        EXCEPT
        SELECT x.[id], x.[numero_commande] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_commande]), x.[date_commande], x.[taux_remise], x.[client_id]
        FROM inserted AS x)
        THROW 50001, N'commande : ligne verrouillée par statut (Q-019)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_facture_verrou_1] ON [dbo].[facture]
AFTER UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[id], x.[numero_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_facture]), x.[date_facture], x.[statut] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[statut]), x.[nom_client_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_client_fige]), x.[rue_figee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[rue_figee]), x.[code_postal_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_fige]), x.[ville_figee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_figee]), x.[pays_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[pays_fige]), x.[total_ht], x.[total_tva], x.[total_ttc], x.[commande_id]
        FROM deleted AS x
        WHERE x.[statut] COLLATE Latin1_General_100_BIN2 IN (N'validée')
        EXCEPT
        SELECT x.[id], x.[numero_facture] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[numero_facture]), x.[date_facture], x.[statut] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[statut]), x.[nom_client_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[nom_client_fige]), x.[rue_figee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[rue_figee]), x.[code_postal_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[code_postal_fige]), x.[ville_figee] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[ville_figee]), x.[pays_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[pays_fige]), x.[total_ht], x.[total_tva], x.[total_ttc], x.[commande_id]
        FROM inserted AS x)
        THROW 50001, N'facture : ligne verrouillée par statut (RG-010)', 1;
END;
GO

CREATE TRIGGER [dbo].[tr_contenir_verrou_1] ON [dbo].[contenir]
AFTER INSERT, UPDATE, DELETE AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (
        SELECT x.[commande_id], x.[produit_id], x.[quantite], x.[libelle_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[libelle_fige]), x.[prix_ht_fige], x.[taux_tva_fige]
        FROM deleted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[commande] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[commande_id] AND l.[statut] COLLATE Latin1_General_100_BIN2 IN (N'validée', N'expédiée', N'annulée'))
        EXCEPT
        SELECT x.[commande_id], x.[produit_id], x.[quantite], x.[libelle_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[libelle_fige]), x.[prix_ht_fige], x.[taux_tva_fige]
        FROM inserted AS x) OR EXISTS (
        SELECT x.[commande_id], x.[produit_id], x.[quantite], x.[libelle_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[libelle_fige]), x.[prix_ht_fige], x.[taux_tva_fige]
        FROM inserted AS x
        WHERE EXISTS (SELECT 1 FROM [dbo].[commande] AS l WITH (READCOMMITTEDLOCK)
            WHERE l.[id] = x.[commande_id] AND l.[statut] COLLATE Latin1_General_100_BIN2 IN (N'validée', N'expédiée', N'annulée'))
        EXCEPT
        SELECT x.[commande_id], x.[produit_id], x.[quantite], x.[libelle_fige] COLLATE Latin1_General_100_BIN2, DATALENGTH(x.[libelle_fige]), x.[prix_ht_fige], x.[taux_tva_fige]
        FROM deleted AS x)
        THROW 50001, N'contenir : ligne verrouillée par statut de commande (Q-019)', 1;
END;
GO
