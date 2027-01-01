SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET NOCOUNT ON;
GO

/* ===================== TABLES ===================== */

CREATE TABLE dbo.client (
    client_id        INT IDENTITY(1,1) NOT NULL,
    num_client       VARCHAR(20)   NOT NULL,
    nom              NVARCHAR(150) NULL,
    email            NVARCHAR(254) NULL,
    adresse          NVARCHAR(250) NULL,
    code_postal      VARCHAR(10)   NULL,
    ville            NVARCHAR(100) NULL,
    code_pays        CHAR(2)       NULL CONSTRAINT df_client_pays DEFAULT ('FR'),
    date_suppression DATETIME2(0)  NULL,
    CONSTRAINT pk_client PRIMARY KEY (client_id),
    CONSTRAINT uq_client_num UNIQUE (num_client),
    CONSTRAINT ck_client_num CHECK (num_client <> ''),
    CONSTRAINT ck_client_email CHECK (email LIKE N'%_@_%._%'),
    -- Actif : coordonnees completes. Supprime : coordonnees effacees (H3).
    CONSTRAINT ck_client_coordonnees CHECK (
        (date_suppression IS NULL
            AND nom IS NOT NULL AND email IS NOT NULL AND adresse IS NOT NULL
            AND code_postal IS NOT NULL AND ville IS NOT NULL AND code_pays IS NOT NULL)
        OR
        (date_suppression IS NOT NULL
            AND nom IS NULL AND email IS NULL AND adresse IS NULL
            AND code_postal IS NULL AND ville IS NULL AND code_pays IS NULL)
    )
);
GO

CREATE TABLE dbo.produit (
    produit_id       INT IDENTITY(1,1) NOT NULL,
    reference        VARCHAR(30)   NOT NULL,
    libelle          NVARCHAR(200) NOT NULL,
    prix_ht          DECIMAL(12,2) NOT NULL,
    taux_tva         DECIMAL(5,2)  NOT NULL,
    stock_physique   INT NOT NULL CONSTRAINT df_produit_physique DEFAULT (0),
    stock_reserve    INT NOT NULL CONSTRAINT df_produit_reserve DEFAULT (0),
    stock_disponible AS (stock_physique - stock_reserve),
    CONSTRAINT pk_produit PRIMARY KEY (produit_id),
    CONSTRAINT uq_produit_reference UNIQUE (reference),
    CONSTRAINT ck_produit_reference CHECK (reference <> ''),
    CONSTRAINT ck_produit_prix CHECK (prix_ht >= 0),
    CONSTRAINT ck_produit_tva CHECK (taux_tva BETWEEN 0 AND 100),
    -- RG7 : ni le stock physique ni le stock disponible ne sont negatifs.
    CONSTRAINT ck_produit_physique CHECK (stock_physique >= 0),
    CONSTRAINT ck_produit_reserve CHECK (stock_reserve >= 0 AND stock_reserve <= stock_physique)
);
GO

CREATE TABLE dbo.commande (
    commande_id          INT IDENTITY(1,1) NOT NULL,
    client_id            INT           NOT NULL,
    date_commande        DATETIME2(0)  NOT NULL CONSTRAINT df_commande_date DEFAULT (SYSDATETIME()),
    statut               VARCHAR(10)   NOT NULL CONSTRAINT df_commande_statut DEFAULT ('BROUILLON'),
    taux_remise          DECIMAL(5,2)  NOT NULL CONSTRAINT df_commande_remise DEFAULT (0),
    remise_motif         NVARCHAR(200) NULL,
    remise_autorisee_par NVARCHAR(100) NULL,
    date_validation      DATETIME2(0)  NULL,
    date_expedition      DATETIME2(0)  NULL,
    date_annulation      DATETIME2(0)  NULL,
    CONSTRAINT pk_commande PRIMARY KEY (commande_id),
    CONSTRAINT fk_commande_client FOREIGN KEY (client_id) REFERENCES dbo.client (client_id),
    CONSTRAINT ck_commande_statut CHECK (statut IN ('BROUILLON', 'VALIDEE', 'EXPEDIEE', 'ANNULEE')),
    -- RG11 et H1 : 20 maximum, ou 30 avec motif et autorisation.
    CONSTRAINT ck_commande_remise CHECK (
        (taux_remise BETWEEN 0 AND 20
            AND remise_motif IS NULL AND remise_autorisee_par IS NULL)
        OR
        (taux_remise > 20 AND taux_remise <= 30
            AND remise_motif IS NOT NULL AND remise_motif <> N''
            AND remise_autorisee_par IS NOT NULL AND remise_autorisee_par <> N'')
    ),
    CONSTRAINT ck_commande_dates CHECK (
        (statut = 'BROUILLON' AND date_validation IS NULL
            AND date_expedition IS NULL AND date_annulation IS NULL)
        OR
        (statut = 'VALIDEE' AND date_validation IS NOT NULL
            AND date_expedition IS NULL AND date_annulation IS NULL)
        OR
        (statut = 'EXPEDIEE' AND date_validation IS NOT NULL
            AND date_expedition IS NOT NULL AND date_expedition >= date_validation
            AND date_annulation IS NULL)
        OR
        (statut = 'ANNULEE' AND date_annulation IS NOT NULL AND date_expedition IS NULL)
    )
);
GO

CREATE TABLE dbo.ligne_commande (
    commande_id      INT           NOT NULL,
    produit_id       INT           NOT NULL,
    quantite         INT           NOT NULL,
    -- Vides en brouillon, remplis par la validation de la commande (H9).
    libelle_fige     NVARCHAR(200) NULL,
    prix_unitaire_ht DECIMAL(12,2) NULL,
    taux_tva         DECIMAL(5,2)  NULL,
    CONSTRAINT pk_ligne_commande PRIMARY KEY (commande_id, produit_id),
    CONSTRAINT fk_ligne_commande FOREIGN KEY (commande_id)
        REFERENCES dbo.commande (commande_id) ON DELETE CASCADE,
    CONSTRAINT fk_ligne_produit FOREIGN KEY (produit_id) REFERENCES dbo.produit (produit_id),
    CONSTRAINT ck_ligne_quantite CHECK (quantite > 0),
    CONSTRAINT ck_ligne_tarif CHECK (
        (libelle_fige IS NULL AND prix_unitaire_ht IS NULL AND taux_tva IS NULL)
        OR
        (libelle_fige IS NOT NULL AND prix_unitaire_ht IS NOT NULL AND taux_tva IS NOT NULL)
    )
);
GO

CREATE TABLE dbo.facture (
    facture_id         INT IDENTITY(1,1) NOT NULL,
    commande_id        INT           NOT NULL,
    numero             VARCHAR(20)   NULL,
    statut             VARCHAR(10)   NOT NULL CONSTRAINT df_facture_statut DEFAULT ('BROUILLON'),
    date_creation      DATETIME2(0)  NOT NULL CONSTRAINT df_facture_date DEFAULT (SYSDATETIME()),
    date_validation    DATETIME2(0)  NULL,
    client_num         VARCHAR(20)   NOT NULL,
    client_nom         NVARCHAR(150) NOT NULL,
    client_adresse     NVARCHAR(250) NOT NULL,
    client_code_postal VARCHAR(10)   NOT NULL,
    client_ville       NVARCHAR(100) NOT NULL,
    client_code_pays   CHAR(2)       NOT NULL,
    CONSTRAINT pk_facture PRIMARY KEY (facture_id),
    CONSTRAINT uq_facture_commande UNIQUE (commande_id),
    CONSTRAINT fk_facture_commande FOREIGN KEY (commande_id) REFERENCES dbo.commande (commande_id),
    CONSTRAINT ck_facture_statut CHECK (
        (statut = 'BROUILLON' AND numero IS NULL AND date_validation IS NULL)
        OR
        (statut = 'VALIDEE' AND numero IS NOT NULL AND date_validation IS NOT NULL)
    )
);
GO

CREATE TABLE dbo.compteur_facture (
    annee        SMALLINT NOT NULL,
    dernier_rang INT      NOT NULL,
    CONSTRAINT pk_compteur_facture PRIMARY KEY (annee),
    CONSTRAINT ck_compteur_rang CHECK (dernier_rang > 0)
);
GO

/* ===================== INDEX ===================== */

CREATE INDEX ix_commande_client ON dbo.commande (client_id, date_commande);
CREATE INDEX ix_commande_statut ON dbo.commande (statut, date_commande);
CREATE INDEX ix_ligne_produit ON dbo.ligne_commande (produit_id) INCLUDE (quantite);
CREATE UNIQUE INDEX ux_facture_numero ON dbo.facture (numero) WHERE numero IS NOT NULL;
GO

/* ===================== TRIGGERS : COMMANDE ===================== */

CREATE TRIGGER dbo.tr_commande_insert ON dbo.commande
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM inserted WHERE statut <> 'BROUILLON')
    BEGIN
        THROW 50001, N'Une commande est toujours creee en brouillon.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.client c ON c.client_id = i.client_id
               WHERE c.date_suppression IS NOT NULL)
    BEGIN
        THROW 50002, N'Commande impossible : client supprime.', 1;
    END;
END;
GO

CREATE TRIGGER dbo.tr_commande_update ON dbo.commande
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    IF NOT EXISTS (SELECT 1 FROM inserted) RETURN;

    -- RG6
    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.commande_id = i.commande_id
               WHERE d.statut = 'EXPEDIEE' AND i.statut = 'ANNULEE')
    BEGIN
        THROW 50003, N'Une commande expediee ne peut plus etre annulee.', 1;
    END;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut IN ('EXPEDIEE', 'ANNULEE'))
    BEGIN
        THROW 50004, N'Une commande expediee ou annulee n''est plus modifiable.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.commande_id = i.commande_id
               WHERE (d.statut = 'BROUILLON' AND i.statut = 'EXPEDIEE')
                  OR (d.statut = 'VALIDEE' AND i.statut = 'BROUILLON'))
    BEGIN
        THROW 50005, N'Changement de statut non autorise.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.commande_id = i.commande_id
               WHERE d.statut = 'VALIDEE'
                 AND EXISTS (SELECT i.client_id, i.date_commande, i.taux_remise, i.remise_motif,
                                    i.remise_autorisee_par, i.date_validation
                             EXCEPT
                             SELECT d.client_id, d.date_commande, d.taux_remise, d.remise_motif,
                                    d.remise_autorisee_par, d.date_validation))
    BEGIN
        THROW 50006, N'Le contenu d''une commande validee n''est plus modifiable.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.client c ON c.client_id = i.client_id
               WHERE c.date_suppression IS NOT NULL)
    BEGIN
        THROW 50002, N'Commande impossible : client supprime.', 1;
    END;

    -- RG3 : au moins une ligne a la validation.
    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.commande_id = i.commande_id
               WHERE d.statut = 'BROUILLON' AND i.statut = 'VALIDEE'
                 AND NOT EXISTS (SELECT 1 FROM dbo.ligne_commande l
                                 WHERE l.commande_id = i.commande_id))
    BEGIN
        THROW 50007, N'Validation impossible : la commande n''a aucune ligne.', 1;
    END;

    -- H8
    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.commande_id = i.commande_id
               JOIN dbo.facture f ON f.commande_id = i.commande_id
               WHERE d.statut = 'VALIDEE' AND i.statut = 'ANNULEE' AND f.statut = 'VALIDEE')
    BEGIN
        THROW 50015, N'Annulation impossible : la facture est validee, un avoir est necessaire.', 1;
    END;

    -- RG8 : reservation, sortie ou liberation du stock.
    DECLARE @mouvement TABLE (
        produit_id     INT NOT NULL PRIMARY KEY,
        delta_reserve  INT NOT NULL,
        delta_physique INT NOT NULL
    );

    INSERT INTO @mouvement (produit_id, delta_reserve, delta_physique)
    SELECT l.produit_id,
           SUM(CASE WHEN i.statut = 'VALIDEE' THEN l.quantite ELSE -l.quantite END),
           SUM(CASE WHEN i.statut = 'EXPEDIEE' THEN -l.quantite ELSE 0 END)
    FROM inserted i
    JOIN deleted d ON d.commande_id = i.commande_id
    JOIN dbo.ligne_commande l ON l.commande_id = i.commande_id
    WHERE i.statut <> d.statut
      AND NOT (d.statut = 'BROUILLON' AND i.statut = 'ANNULEE')
    GROUP BY l.produit_id;

    IF EXISTS (SELECT 1
               FROM dbo.produit p WITH (UPDLOCK)
               JOIN @mouvement m ON m.produit_id = p.produit_id
               WHERE p.stock_reserve + m.delta_reserve > p.stock_physique + m.delta_physique)
    BEGIN
        THROW 50008, N'Validation impossible : stock disponible insuffisant.', 1;
    END;

    UPDATE p
    SET stock_reserve  = p.stock_reserve + m.delta_reserve,
        stock_physique = p.stock_physique + m.delta_physique
    FROM dbo.produit p
    JOIN @mouvement m ON m.produit_id = p.produit_id;

    -- H9 : gel du tarif.
    UPDATE l
    SET libelle_fige     = p.libelle,
        prix_unitaire_ht = p.prix_ht,
        taux_tva         = p.taux_tva
    FROM dbo.ligne_commande l
    JOIN inserted i ON i.commande_id = l.commande_id
    JOIN deleted d ON d.commande_id = i.commande_id
    JOIN dbo.produit p ON p.produit_id = l.produit_id
    WHERE d.statut = 'BROUILLON' AND i.statut = 'VALIDEE';

    -- RG9 : creation de la facture en brouillon.
    INSERT INTO dbo.facture (commande_id, client_num, client_nom, client_adresse,
                             client_code_postal, client_ville, client_code_pays)
    SELECT i.commande_id, c.num_client, c.nom, c.adresse, c.code_postal, c.ville, c.code_pays
    FROM inserted i
    JOIN deleted d ON d.commande_id = i.commande_id
    JOIN dbo.client c ON c.client_id = i.client_id
    WHERE d.statut = 'BROUILLON' AND i.statut = 'VALIDEE';

    -- Annulation : la facture en brouillon n'a plus d'objet.
    DELETE f
    FROM dbo.facture f
    JOIN inserted i ON i.commande_id = f.commande_id
    JOIN deleted d ON d.commande_id = i.commande_id
    WHERE d.statut = 'VALIDEE' AND i.statut = 'ANNULEE';
END;
GO

CREATE TRIGGER dbo.tr_commande_delete ON dbo.commande
AFTER DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut <> 'BROUILLON')
    BEGIN
        THROW 50014, N'Seule une commande en brouillon peut etre supprimee.', 1;
    END;
END;
GO

/* ===================== TRIGGER : LIGNES ===================== */

CREATE TRIGGER dbo.tr_ligne_commande ON dbo.ligne_commande
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    -- Lignes modifiees ou supprimees hors brouillon.
    -- Seule exception : le gel du tarif fait par tr_commande_update.
    IF EXISTS (SELECT 1
               FROM deleted d
               JOIN dbo.commande c WITH (UPDLOCK) ON c.commande_id = d.commande_id
               LEFT JOIN inserted i ON i.commande_id = d.commande_id
                                   AND i.produit_id = d.produit_id
               WHERE c.statut <> 'BROUILLON'
                 AND NOT (c.statut = 'VALIDEE'
                          AND i.commande_id IS NOT NULL
                          AND d.prix_unitaire_ht IS NULL
                          AND i.prix_unitaire_ht IS NOT NULL
                          AND i.quantite = d.quantite))
    BEGIN
        THROW 50009, N'Les lignes ne sont modifiables que sur une commande en brouillon.', 1;
    END;

    -- Lignes ajoutees hors brouillon.
    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.commande c WITH (UPDLOCK) ON c.commande_id = i.commande_id
               LEFT JOIN deleted d ON d.commande_id = i.commande_id
                                  AND d.produit_id = i.produit_id
               WHERE c.statut <> 'BROUILLON' AND d.commande_id IS NULL)
    BEGIN
        THROW 50009, N'Les lignes ne sont modifiables que sur une commande en brouillon.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.commande c ON c.commande_id = i.commande_id
               WHERE c.statut = 'BROUILLON' AND i.prix_unitaire_ht IS NOT NULL)
    BEGIN
        THROW 50010, N'Le tarif est fixe par la validation, pas par la saisie.', 1;
    END;
END;
GO

/* ===================== TRIGGERS : FACTURE ===================== */

CREATE TRIGGER dbo.tr_facture_insert ON dbo.facture
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.commande c ON c.commande_id = i.commande_id
               WHERE i.statut <> 'BROUILLON' OR c.statut NOT IN ('VALIDEE', 'EXPEDIEE'))
    BEGIN
        THROW 50012, N'Une facture est creee en brouillon, pour une commande validee.', 1;
    END;
END;
GO

CREATE TRIGGER dbo.tr_facture_update ON dbo.facture
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    -- RG10
    IF EXISTS (SELECT 1 FROM deleted WHERE statut = 'VALIDEE')
    BEGIN
        THROW 50011, N'Une facture validee n''est ni modifiable ni supprimable.', 1;
    END;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.facture_id = i.facture_id
               WHERE i.commande_id <> d.commande_id)
    BEGIN
        THROW 50016, N'Une facture ne change pas de commande.', 1;
    END;
END;
GO

CREATE TRIGGER dbo.tr_facture_delete ON dbo.facture
AFTER DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut = 'VALIDEE')
    BEGIN
        THROW 50011, N'Une facture validee n''est ni modifiable ni supprimable.', 1;
    END;

    -- RG9 : une commande validee ou expediee garde sa facture.
    IF EXISTS (SELECT 1
               FROM deleted d
               JOIN dbo.commande c ON c.commande_id = d.commande_id
               WHERE c.statut IN ('VALIDEE', 'EXPEDIEE'))
    BEGIN
        THROW 50013, N'Une commande validee doit conserver sa facture.', 1;
    END;
END;
GO

/* ===================== PROCEDURES ===================== */

-- Valide une facture et lui attribue le numero suivant, sans trou (H14).
CREATE PROCEDURE dbo.usp_facture_valider
    @facture_id INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @maintenant DATETIME2(0) = SYSDATETIME();
    DECLARE @annee SMALLINT = YEAR(@maintenant);
    DECLARE @rang INT;

    BEGIN TRANSACTION;

    IF NOT EXISTS (SELECT 1
                   FROM dbo.facture WITH (UPDLOCK, HOLDLOCK)
                   WHERE facture_id = @facture_id AND statut = 'BROUILLON')
    BEGIN
        THROW 50020, N'Facture inexistante ou deja validee.', 1;
    END;

    UPDATE dbo.compteur_facture WITH (UPDLOCK, HOLDLOCK)
    SET @rang = dernier_rang = dernier_rang + 1
    WHERE annee = @annee;

    IF @rang IS NULL
    BEGIN
        SET @rang = 1;
        INSERT INTO dbo.compteur_facture (annee, dernier_rang) VALUES (@annee, @rang);
    END;

    UPDATE dbo.facture
    SET statut          = 'VALIDEE',
        numero          = CONCAT('F', @annee, '-', FORMAT(@rang, '000000')),
        date_validation = @maintenant
    WHERE facture_id = @facture_id;

    COMMIT TRANSACTION;
END;
GO

-- RG12 et H3 : suppression physique, ou effacement des coordonnees s'il reste un historique.
CREATE PROCEDURE dbo.usp_client_supprimer
    @num_client VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @client_id INT;

    BEGIN TRANSACTION;

    SELECT @client_id = client_id
    FROM dbo.client WITH (XLOCK, HOLDLOCK)
    WHERE num_client = @num_client AND date_suppression IS NULL;

    IF @client_id IS NULL
    BEGIN
        THROW 50031, N'Client inexistant ou deja supprime.', 1;
    END;

    IF EXISTS (SELECT 1 FROM dbo.commande WHERE client_id = @client_id AND statut = 'VALIDEE')
    BEGIN
        THROW 50030, N'Suppression impossible : une commande validee est en cours.', 1;
    END;

    DELETE FROM dbo.commande WHERE client_id = @client_id AND statut = 'BROUILLON';

    IF EXISTS (SELECT 1 FROM dbo.commande WHERE client_id = @client_id)
        UPDATE dbo.client
        SET nom = NULL, email = NULL, adresse = NULL, code_postal = NULL,
            ville = NULL, code_pays = NULL, date_suppression = SYSDATETIME()
        WHERE client_id = @client_id;
    ELSE
        DELETE FROM dbo.client WHERE client_id = @client_id;

    COMMIT TRANSACTION;
END;
GO

/* ===================== VUE ===================== */

-- Montants par facture et par taux de TVA, remise deduite.
CREATE VIEW dbo.v_facture_montant
AS
WITH base AS (
    SELECT f.facture_id,
           l.taux_tva,
           CAST(ROUND(CAST(SUM(l.quantite * l.prix_unitaire_ht) AS DECIMAL(18,2))
                      * (1 - c.taux_remise / 100), 2) AS DECIMAL(18,2)) AS base_ht
    FROM dbo.facture f
    JOIN dbo.commande c ON c.commande_id = f.commande_id
    JOIN dbo.ligne_commande l ON l.commande_id = c.commande_id
    GROUP BY f.facture_id, l.taux_tva, c.taux_remise
)
SELECT facture_id,
       taux_tva,
       base_ht,
       CAST(ROUND(base_ht * taux_tva / 100, 2) AS DECIMAL(18,2)) AS montant_tva
FROM base;
GO
