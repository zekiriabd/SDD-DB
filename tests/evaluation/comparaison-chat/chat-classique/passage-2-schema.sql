-- sqlcmd desactive QUOTED_IDENTIFIER par defaut ; l'index filtre l'exige.
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET NOCOUNT ON;
GO

CREATE TABLE dbo.client (
    id_client    INT IDENTITY(1,1) NOT NULL,
    num_client   NVARCHAR(20)  NOT NULL,
    nom          NVARCHAR(100) NOT NULL,
    email        NVARCHAR(254) NOT NULL,
    adresse_rue  NVARCHAR(200) NOT NULL,
    code_postal  NVARCHAR(10)  NOT NULL,
    ville        NVARCHAR(100) NOT NULL,
    pays         CHAR(2)       NOT NULL CONSTRAINT df_client_pays DEFAULT 'FR',
    CONSTRAINT pk_client PRIMARY KEY (id_client),
    CONSTRAINT uq_client_num UNIQUE (num_client),
    CONSTRAINT ck_client_num CHECK (LEN(TRIM(num_client)) > 0),
    CONSTRAINT ck_client_nom CHECK (LEN(TRIM(nom)) > 0),
    CONSTRAINT ck_client_email CHECK (email LIKE N'%_@_%._%' AND email NOT LIKE N'% %')
);

CREATE TABLE dbo.produit (
    id_produit       INT IDENTITY(1,1) NOT NULL,
    reference        NVARCHAR(30)  NOT NULL,
    libelle          NVARCHAR(150) NOT NULL,
    prix_ht          DECIMAL(12,2) NOT NULL,
    taux_tva         DECIMAL(5,2)  NOT NULL,
    stock_physique   INT NOT NULL CONSTRAINT df_produit_physique DEFAULT 0,
    stock_reserve    INT NOT NULL CONSTRAINT df_produit_reserve DEFAULT 0,
    stock_disponible AS (stock_physique - stock_reserve),
    CONSTRAINT pk_produit PRIMARY KEY (id_produit),
    CONSTRAINT uq_produit_reference UNIQUE (reference),
    CONSTRAINT ck_produit_reference CHECK (LEN(TRIM(reference)) > 0),
    CONSTRAINT ck_produit_libelle CHECK (LEN(TRIM(libelle)) > 0),
    CONSTRAINT ck_produit_prix CHECK (prix_ht >= 0),
    CONSTRAINT ck_produit_tva CHECK (taux_tva BETWEEN 0 AND 100),
    -- RG7 : implique aussi stock_physique >= 0 et stock_disponible >= 0
    CONSTRAINT ck_produit_stock CHECK (stock_reserve >= 0 AND stock_reserve <= stock_physique)
);

CREATE TABLE dbo.commande (
    num_commande   INT IDENTITY(1,1) NOT NULL,
    id_client      INT NULL,
    date_commande  DATE NOT NULL CONSTRAINT df_commande_date DEFAULT CAST(SYSDATETIME() AS DATE),
    statut         VARCHAR(10) NOT NULL CONSTRAINT df_commande_statut DEFAULT 'BROUILLON',
    taux_remise    DECIMAL(4,2) NOT NULL CONSTRAINT df_commande_remise DEFAULT 0,
    CONSTRAINT pk_commande PRIMARY KEY (num_commande),
    CONSTRAINT fk_commande_client FOREIGN KEY (id_client)
        REFERENCES dbo.client (id_client) ON DELETE SET NULL,
    CONSTRAINT ck_commande_statut CHECK (statut IN ('BROUILLON', 'VALIDEE', 'EXPEDIEE', 'ANNULEE')),
    -- RG11
    CONSTRAINT ck_commande_remise CHECK (taux_remise BETWEEN 0 AND 20),
    -- RG12 : bloque la suppression d'un client ayant une commande en cours
    CONSTRAINT ck_commande_client CHECK (id_client IS NOT NULL OR statut IN ('EXPEDIEE', 'ANNULEE'))
);

CREATE TABLE dbo.ligne_commande (
    num_commande       INT NOT NULL,
    id_produit         INT NOT NULL,
    quantite           INT NOT NULL,
    libelle_applique   NVARCHAR(150) NOT NULL,
    prix_ht_applique   DECIMAL(12,2) NOT NULL,
    taux_tva_applique  DECIMAL(5,2)  NOT NULL,
    CONSTRAINT pk_ligne_commande PRIMARY KEY (num_commande, id_produit),
    CONSTRAINT fk_ligne_commande FOREIGN KEY (num_commande)
        REFERENCES dbo.commande (num_commande) ON DELETE CASCADE,
    CONSTRAINT fk_ligne_produit FOREIGN KEY (id_produit)
        REFERENCES dbo.produit (id_produit),
    CONSTRAINT ck_ligne_quantite CHECK (quantite > 0),
    CONSTRAINT ck_ligne_prix CHECK (prix_ht_applique >= 0),
    CONSTRAINT ck_ligne_tva CHECK (taux_tva_applique BETWEEN 0 AND 100)
);

CREATE TABLE dbo.facture (
    id_facture          INT IDENTITY(1,1) NOT NULL,
    num_commande        INT NOT NULL,
    num_facture         INT NULL,
    date_facture        DATE NULL,
    statut              VARCHAR(10) NOT NULL CONSTRAINT df_facture_statut DEFAULT 'BROUILLON',
    -- Copie du client : la facture survit a sa suppression (RG10, RG12)
    client_numero       NVARCHAR(20)  NOT NULL,
    client_nom          NVARCHAR(100) NOT NULL,
    client_rue          NVARCHAR(200) NOT NULL,
    client_code_postal  NVARCHAR(10)  NOT NULL,
    client_ville        NVARCHAR(100) NOT NULL,
    client_pays         CHAR(2)       NOT NULL,
    CONSTRAINT pk_facture PRIMARY KEY (id_facture),
    CONSTRAINT uq_facture_commande UNIQUE (num_commande),
    CONSTRAINT fk_facture_commande FOREIGN KEY (num_commande)
        REFERENCES dbo.commande (num_commande),
    CONSTRAINT ck_facture_statut CHECK (statut IN ('BROUILLON', 'VALIDEE')),
    CONSTRAINT ck_facture_numero CHECK (
        (statut = 'BROUILLON' AND num_facture IS NULL AND date_facture IS NULL)
        OR (statut = 'VALIDEE' AND num_facture > 0 AND num_facture IS NOT NULL AND date_facture IS NOT NULL)
    )
);
GO

CREATE INDEX ix_commande_client ON dbo.commande (id_client);
CREATE INDEX ix_ligne_produit ON dbo.ligne_commande (id_produit);
CREATE UNIQUE INDEX ux_facture_numero ON dbo.facture (num_facture) WHERE num_facture IS NOT NULL;
GO

-- Les lignes ne changent que si la commande est en brouillon.
CREATE TRIGGER dbo.trg_ligne_commande_regles ON dbo.ligne_commande
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    -- REPEATABLEREAD : empeche une validation concurrente avant la fin de la transaction
    IF EXISTS (
        SELECT 1
        FROM (SELECT num_commande FROM inserted
              UNION
              SELECT num_commande FROM deleted) x
        JOIN dbo.commande c WITH (REPEATABLEREAD) ON c.num_commande = x.num_commande
        WHERE c.statut <> 'BROUILLON'
    )
        THROW 50010, N'RG10 : les lignes sont figees des que la commande quitte le brouillon.', 1;
END;
GO

CREATE TRIGGER dbo.trg_facture_regles ON dbo.facture
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut = 'VALIDEE')
        THROW 50020, N'RG10 : une facture validee ne peut etre ni modifiee ni supprimee.', 1;

    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN dbo.commande c ON c.num_commande = i.num_commande
        WHERE c.statut NOT IN ('VALIDEE', 'EXPEDIEE')
    )
        THROW 50021, N'RG9 : seule une commande validee ou expediee peut avoir une facture.', 1;

    IF EXISTS (
        SELECT 1
        FROM deleted d
        JOIN dbo.commande c ON c.num_commande = d.num_commande
        WHERE c.statut IN ('VALIDEE', 'EXPEDIEE')
          AND NOT EXISTS (SELECT 1 FROM inserted i WHERE i.num_commande = d.num_commande)
    )
        THROW 50022, N'RG9 : une commande validee ou expediee doit conserver sa facture.', 1;
END;
GO

-- Cycle de vie de la commande : transitions, stock et facture.
CREATE TRIGGER dbo.trg_commande_regles ON dbo.commande
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (
        SELECT 1
        FROM inserted i
        LEFT JOIN deleted d ON d.num_commande = i.num_commande
        WHERE d.num_commande IS NULL AND i.statut <> 'BROUILLON'
    )
        THROW 50001, N'RG5 : une commande est creee en brouillon.', 1;

    IF EXISTS (
        SELECT 1
        FROM deleted d
        LEFT JOIN inserted i ON i.num_commande = d.num_commande
        WHERE i.num_commande IS NULL AND d.statut <> 'BROUILLON'
    )
        THROW 50002, N'RG5 : seule une commande en brouillon peut etre supprimee.', 1;

    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN deleted d ON d.num_commande = i.num_commande
        WHERE i.statut <> d.statut
          AND NOT (d.statut = 'BROUILLON' AND i.statut IN ('VALIDEE', 'ANNULEE'))
          AND NOT (d.statut = 'VALIDEE' AND i.statut IN ('EXPEDIEE', 'ANNULEE'))
    )
        THROW 50003, N'RG6 : transition de statut interdite.', 1;

    -- Le client ne devient NULL que par suppression du client.
    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN deleted d ON d.num_commande = i.num_commande
        WHERE (d.statut <> 'BROUILLON'
               AND (i.date_commande <> d.date_commande
                    OR i.taux_remise <> d.taux_remise
                    OR (i.id_client IS NOT NULL
                        AND (d.id_client IS NULL OR i.id_client <> d.id_client))))
           OR (i.id_client IS NULL
               AND EXISTS (SELECT 1 FROM dbo.client c WHERE c.id_client = d.id_client))
    )
        THROW 50004, N'RG10 : client, date et remise sont figes apres le brouillon.', 1;

    IF EXISTS (
        SELECT 1
        FROM inserted i
        JOIN deleted d ON d.num_commande = i.num_commande
        WHERE d.statut = 'BROUILLON' AND i.statut = 'VALIDEE'
          AND NOT EXISTS (SELECT 1 FROM dbo.ligne_commande l WHERE l.num_commande = i.num_commande)
    )
        THROW 50005, N'RG3 : une commande validee contient au moins une ligne.', 1;

    -- RG8 : ck_produit_stock refuse l'operation si le disponible est insuffisant.
    WITH mouvement AS (
        SELECT l.id_produit,
               SUM(CASE WHEN i.statut = 'VALIDEE' THEN l.quantite ELSE -l.quantite END) AS delta_reserve,
               SUM(CASE WHEN i.statut = 'EXPEDIEE' THEN -l.quantite ELSE 0 END) AS delta_physique
        FROM inserted i
        JOIN deleted d ON d.num_commande = i.num_commande
        JOIN dbo.ligne_commande l ON l.num_commande = i.num_commande
        WHERE i.statut <> d.statut
          AND (i.statut = 'VALIDEE' OR d.statut = 'VALIDEE')
        GROUP BY l.id_produit
    )
    UPDATE p
    SET stock_reserve  = p.stock_reserve + m.delta_reserve,
        stock_physique = p.stock_physique + m.delta_physique
    FROM dbo.produit p
    JOIN mouvement m ON m.id_produit = p.id_produit;

    -- RG9 : facture en brouillon creee a la validation
    INSERT INTO dbo.facture (num_commande, client_numero, client_nom, client_rue,
                             client_code_postal, client_ville, client_pays)
    SELECT i.num_commande, c.num_client, c.nom, c.adresse_rue, c.code_postal, c.ville, c.pays
    FROM inserted i
    JOIN deleted d ON d.num_commande = i.num_commande
    JOIN dbo.client c ON c.id_client = i.id_client
    WHERE d.statut = 'BROUILLON' AND i.statut = 'VALIDEE';

    -- Annulation : trg_facture_regles refuse si la facture est deja validee.
    DELETE f
    FROM dbo.facture f
    JOIN inserted i ON i.num_commande = f.num_commande
    JOIN deleted d ON d.num_commande = i.num_commande
    WHERE d.statut = 'VALIDEE' AND i.statut = 'ANNULEE';
END;
GO

-- Valide une facture et lui attribue le numero suivant, sans trou.
CREATE PROCEDURE dbo.usp_valider_facture
    @id_facture INT
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @num INT;

    BEGIN TRANSACTION;

    SELECT @num = COALESCE(MAX(num_facture), 0) + 1
    FROM dbo.facture WITH (UPDLOCK, HOLDLOCK)
    WHERE num_facture IS NOT NULL;

    UPDATE dbo.facture
    SET statut = 'VALIDEE',
        num_facture = @num,
        date_facture = CAST(SYSDATETIME() AS DATE)
    WHERE id_facture = @id_facture AND statut = 'BROUILLON';

    IF @@ROWCOUNT = 0
        THROW 50030, N'RG10 : facture inexistante ou deja validee.', 1;

    COMMIT TRANSACTION;
END;
GO

-- Totaux apres remise, arrondis au centime par taux de TVA.
CREATE VIEW dbo.v_commande_total
AS
WITH par_taux AS (
    SELECT l.num_commande,
           l.taux_tva_applique,
           CAST(ROUND(CAST(SUM(l.quantite * l.prix_ht_applique) AS DECIMAL(18,2))
                      * (100 - c.taux_remise) / 100, 2) AS DECIMAL(18,2)) AS net_ht
    FROM dbo.ligne_commande l
    JOIN dbo.commande c ON c.num_commande = l.num_commande
    GROUP BY l.num_commande, l.taux_tva_applique, c.taux_remise
),
avec_tva AS (
    SELECT num_commande,
           net_ht,
           CAST(ROUND(net_ht * taux_tva_applique / 100, 2) AS DECIMAL(18,2)) AS tva
    FROM par_taux
)
SELECT num_commande,
       SUM(net_ht) AS total_ht,
       SUM(tva) AS total_tva,
       SUM(net_ht + tva) AS total_ttc
FROM avec_tva
GROUP BY num_commande;
GO
