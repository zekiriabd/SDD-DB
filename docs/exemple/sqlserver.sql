-- SQL Server 2019 et plus, sur une base vide : sqlcmd -b -I -i <ce fichier>
-- Options exigées par les index filtrés.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET NOCOUNT ON;
GO

-- Tout est créé, ou rien. Sans la ligne « Terminé » à la fin, rien n'a été créé.
SET XACT_ABORT ON;
BEGIN TRANSACTION;
GO

CREATE TABLE [dbo].[adherent] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [numero] NVARCHAR(10) NOT NULL,
    [nom] NVARCHAR(100) NOT NULL,
    [adresse_mail] NVARCHAR(254) NOT NULL,
    CONSTRAINT [pk_adherent] PRIMARY KEY ([id]),
    CONSTRAINT [uq_adherent_numero] UNIQUE ([numero]),
    CONSTRAINT [uq_adherent_adresse_mail] UNIQUE ([adresse_mail])
);
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

CREATE TABLE [dbo].[livre] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [isbn] NVARCHAR(13) NOT NULL,
    [titre] NVARCHAR(200) NOT NULL,
    [auteur] NVARCHAR(150) NOT NULL,
    CONSTRAINT [pk_livre] PRIMARY KEY ([id]),
    CONSTRAINT [uq_livre_isbn] UNIQUE ([isbn])
);
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

CREATE TABLE [dbo].[exemplaire] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [code_barres] NVARCHAR(20) NOT NULL,
    [etat] NVARCHAR(10) NOT NULL,
    [livre_id] BIGINT NOT NULL,
    CONSTRAINT [pk_exemplaire] PRIMARY KEY ([id]),
    CONSTRAINT [uq_exemplaire_code_barres] UNIQUE ([code_barres]),
    CONSTRAINT [ck_exemplaire_etat] CHECK ([etat] COLLATE Latin1_General_100_BIN2 IN (N'bon', N'abîmé', N'retiré'))
);
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

CREATE TABLE [dbo].[emprunt] (
    [id] BIGINT IDENTITY(1,1) NOT NULL,
    [date_emprunt] DATE NOT NULL,
    [date_retour_prevue] DATE NOT NULL,
    [date_retour] DATE NULL,
    [adherent_id] BIGINT NOT NULL,
    [exemplaire_id] BIGINT NOT NULL,
    CONSTRAINT [pk_emprunt] PRIMARY KEY ([id]),
    CONSTRAINT [ck_emprunt_date_retour_prevue_date_emprunt] CHECK ([date_retour_prevue] > [date_emprunt])
);
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

ALTER TABLE [dbo].[exemplaire] ADD CONSTRAINT [fk_exemplaire_livre_id]
    FOREIGN KEY ([livre_id]) REFERENCES [dbo].[livre] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[emprunt] ADD CONSTRAINT [fk_emprunt_adherent_id]
    FOREIGN KEY ([adherent_id]) REFERENCES [dbo].[adherent] ([id]) ON DELETE NO ACTION;
ALTER TABLE [dbo].[emprunt] ADD CONSTRAINT [fk_emprunt_exemplaire_id]
    FOREIGN KEY ([exemplaire_id]) REFERENCES [dbo].[exemplaire] ([id]) ON DELETE NO ACTION;
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

CREATE INDEX [ix_exemplaire_livre_id] ON [dbo].[exemplaire] ([livre_id]);
CREATE UNIQUE INDEX [uq_emprunt_exemplaire_id] ON [dbo].[emprunt] ([exemplaire_id])
    WHERE [date_retour] IS NULL;
CREATE INDEX [ix_emprunt_adherent_id] ON [dbo].[emprunt] ([adherent_id]);
CREATE INDEX [ix_emprunt_exemplaire_id] ON [dbo].[emprunt] ([exemplaire_id]);
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

EXEC sys.sp_addextendedproperty N'MS_Description', N'Personne inscrite à la bibliothèque', N'SCHEMA', N'dbo', N'TABLE', N'adherent';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'adherent', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro de l''adhérent', N'SCHEMA', N'dbo', N'TABLE', N'adherent', N'COLUMN', N'numero';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Nom de l''adhérent', N'SCHEMA', N'dbo', N'TABLE', N'adherent', N'COLUMN', N'nom';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Adresse mail de l''adhérent', N'SCHEMA', N'dbo', N'TABLE', N'adherent', N'COLUMN', N'adresse_mail';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Ouvrage au catalogue', N'SCHEMA', N'dbo', N'TABLE', N'livre';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'livre', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Numéro international du livre', N'SCHEMA', N'dbo', N'TABLE', N'livre', N'COLUMN', N'isbn';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Titre du livre', N'SCHEMA', N'dbo', N'TABLE', N'livre', N'COLUMN', N'titre';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Auteur du livre', N'SCHEMA', N'dbo', N'TABLE', N'livre', N'COLUMN', N'auteur';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Copie d''un livre', N'SCHEMA', N'dbo', N'TABLE', N'exemplaire';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'exemplaire', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Code collé sur l''exemplaire', N'SCHEMA', N'dbo', N'TABLE', N'exemplaire', N'COLUMN', N'code_barres';
EXEC sys.sp_addextendedproperty N'MS_Description', N'État de l''exemplaire', N'SCHEMA', N'dbo', N'TABLE', N'exemplaire', N'COLUMN', N'etat';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association POSSEDER', N'SCHEMA', N'dbo', N'TABLE', N'exemplaire', N'COLUMN', N'livre_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Prêt d''un exemplaire à un adhérent', N'SCHEMA', N'dbo', N'TABLE', N'emprunt';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Clé technique', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Jour du prêt', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'date_emprunt';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Dernier jour pour rendre l''exemplaire', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'date_retour_prevue';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Jour où l''exemplaire est rendu, vide tant que le prêt est en cours', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'date_retour';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association EMPRUNTER', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'adherent_id';
EXEC sys.sp_addextendedproperty N'MS_Description', N'Association CONCERNER', N'SCHEMA', N'dbo', N'TABLE', N'emprunt', N'COLUMN', N'exemplaire_id';
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

CREATE TRIGGER [dbo].[tr_emprunt_maximum_adherent_id] ON [dbo].[emprunt]
AFTER INSERT, UPDATE AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @n INT;
    SELECT @n = COUNT(*) FROM [dbo].[adherent] AS p WITH (UPDLOCK, HOLDLOCK) WHERE p.[id] IN (
        SELECT i.[adherent_id] FROM inserted AS i WHERE i.[adherent_id] IS NOT NULL AND i.[date_retour] IS NULL
            AND NOT EXISTS (SELECT 1 FROM deleted AS d WHERE d.[id] = i.[id] AND d.[adherent_id] = i.[adherent_id] AND d.[date_retour] IS NULL));
    IF EXISTS (
        SELECT 1 FROM [dbo].[emprunt] AS x WITH (READCOMMITTEDLOCK)
        WHERE x.[adherent_id] IN (SELECT i.[adherent_id] FROM inserted AS i WHERE i.[adherent_id] IS NOT NULL AND i.[date_retour] IS NULL
            AND NOT EXISTS (SELECT 1 FROM deleted AS d WHERE d.[id] = i.[id] AND d.[adherent_id] = i.[adherent_id] AND d.[date_retour] IS NULL)) AND x.[date_retour] IS NULL
        GROUP BY x.[adherent_id] HAVING COUNT(*) > 5)
        THROW 50001, N'emprunt : au plus 5 lignes par adherent_id (RG-005)', 1;
END;
GO
IF @@ERROR <> 0 OR @@TRANCOUNT = 0 SET NOEXEC ON;
GO

COMMIT TRANSACTION;
PRINT N'Terminé : tout est créé.';
GO
SET NOEXEC OFF;
GO
IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
GO
