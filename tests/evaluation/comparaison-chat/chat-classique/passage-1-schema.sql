-- sqlcmd desactive QUOTED_IDENTIFIER par defaut ; les index filtres l'exigent
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET NOCOUNT ON;
GO

CREATE TABLE dbo.client (
    id_client      INT IDENTITY(1,1) NOT NULL,
    numero_client  VARCHAR(20)       NOT NULL,
    nom            NVARCHAR(100)     NOT NULL,
    email          NVARCHAR(254)     NOT NULL,
    rue            NVARCHAR(150)     NOT NULL,
    complement     NVARCHAR(150)     NULL,
    code_postal    VARCHAR(10)       NOT NULL,
    ville          NVARCHAR(100)     NOT NULL,
    code_pays      CHAR(2)           NOT NULL CONSTRAINT DF_client_pays DEFAULT 'FR',
    CONSTRAINT PK_client PRIMARY KEY (id_client),
    CONSTRAINT UQ_client_numero UNIQUE (numero_client),
    CONSTRAINT CK_client_numero CHECK (LEN(numero_client) > 0),
    CONSTRAINT CK_client_nom CHECK (LEN(nom) > 0),
    CONSTRAINT CK_client_email CHECK (email LIKE '%_@_%._%' AND email NOT LIKE '% %')
);

CREATE TABLE dbo.produit (
    id_produit       INT IDENTITY(1,1) NOT NULL,
    reference        VARCHAR(30)       NOT NULL,
    libelle          NVARCHAR(150)     NOT NULL,
    prix_ht          DECIMAL(12,2)     NOT NULL,
    taux_tva         DECIMAL(5,2)      NOT NULL,
    stock_physique   INT               NOT NULL CONSTRAINT DF_produit_physique DEFAULT 0,
    stock_reserve    INT               NOT NULL CONSTRAINT DF_produit_reserve DEFAULT 0,
    stock_disponible AS (stock_physique - stock_reserve),
    CONSTRAINT PK_produit PRIMARY KEY (id_produit),
    CONSTRAINT UQ_produit_reference UNIQUE (reference),
    CONSTRAINT CK_produit_reference CHECK (LEN(reference) > 0),
    CONSTRAINT CK_produit_prix CHECK (prix_ht >= 0),
    CONSTRAINT CK_produit_tva CHECK (taux_tva BETWEEN 0 AND 100),
    -- RG7 : ni le stock physique ni le stock disponible ne sont negatifs
    CONSTRAINT CK_produit_stock CHECK (stock_reserve >= 0 AND stock_physique >= stock_reserve)
);

CREATE TABLE dbo.commande (
    id_commande    INT IDENTITY(1,1) NOT NULL,
    id_client      INT               NULL,
    date_commande  DATETIME2(0)      NOT NULL CONSTRAINT DF_commande_date DEFAULT SYSDATETIME(),
    statut         VARCHAR(10)       NOT NULL CONSTRAINT DF_commande_statut DEFAULT 'BROUILLON',
    taux_remise    DECIMAL(5,2)      NOT NULL CONSTRAINT DF_commande_remise DEFAULT 0,
    CONSTRAINT PK_commande PRIMARY KEY (id_commande),
    -- RG12 : le client disparait, la commande close reste
    CONSTRAINT FK_commande_client FOREIGN KEY (id_client)
        REFERENCES dbo.client (id_client) ON DELETE SET NULL,
    CONSTRAINT CK_commande_statut CHECK (statut IN ('BROUILLON', 'VALIDEE', 'EXPEDIEE', 'ANNULEE')),
    -- RG11 : plafond a modifier ici si le metier retient 30 %
    CONSTRAINT CK_commande_remise CHECK (taux_remise BETWEEN 0 AND 20),
    CONSTRAINT CK_commande_client CHECK (id_client IS NOT NULL OR statut IN ('EXPEDIEE', 'ANNULEE'))
);

CREATE TABLE dbo.ligne_commande (
    id_commande  INT      NOT NULL,
    num_ligne    SMALLINT NOT NULL,
    id_produit   INT      NOT NULL,
    quantite     INT      NOT NULL,
    CONSTRAINT PK_ligne_commande PRIMARY KEY (id_commande, num_ligne),
    CONSTRAINT FK_ligne_commande_commande FOREIGN KEY (id_commande)
        REFERENCES dbo.commande (id_commande) ON DELETE CASCADE,
    CONSTRAINT FK_ligne_commande_produit FOREIGN KEY (id_produit)
        REFERENCES dbo.produit (id_produit),
    CONSTRAINT CK_ligne_commande_num CHECK (num_ligne > 0),
    CONSTRAINT CK_ligne_commande_quantite CHECK (quantite > 0)
);

CREATE TABLE dbo.facture (
    id_facture       INT IDENTITY(1,1) NOT NULL,
    id_commande      INT               NOT NULL,
    statut           VARCHAR(10)       NOT NULL CONSTRAINT DF_facture_statut DEFAULT 'BROUILLON',
    numero_facture   INT               NULL,
    date_creation    DATETIME2(0)      NOT NULL CONSTRAINT DF_facture_date DEFAULT SYSDATETIME(),
    date_validation  DATETIME2(0)      NULL,
    -- copie des donnees au moment de la validation de la commande
    numero_client    VARCHAR(20)       NOT NULL,
    nom_client       NVARCHAR(100)     NOT NULL,
    rue              NVARCHAR(150)     NOT NULL,
    complement       NVARCHAR(150)     NULL,
    code_postal      VARCHAR(10)       NOT NULL,
    ville            NVARCHAR(100)     NOT NULL,
    code_pays        CHAR(2)           NOT NULL,
    taux_remise      DECIMAL(5,2)      NOT NULL,
    CONSTRAINT PK_facture PRIMARY KEY (id_facture),
    CONSTRAINT UQ_facture_commande UNIQUE (id_commande),
    CONSTRAINT FK_facture_commande FOREIGN KEY (id_commande)
        REFERENCES dbo.commande (id_commande),
    CONSTRAINT CK_facture_statut CHECK (statut IN ('BROUILLON', 'VALIDEE')),
    CONSTRAINT CK_facture_remise CHECK (taux_remise BETWEEN 0 AND 20),
    CONSTRAINT CK_facture_numero CHECK (statut = 'VALIDEE'
        OR (numero_facture IS NULL AND date_validation IS NULL))
);

CREATE TABLE dbo.ligne_facture (
    id_facture         INT           NOT NULL,
    num_ligne          SMALLINT      NOT NULL,
    reference_produit  VARCHAR(30)   NOT NULL,
    libelle_produit    NVARCHAR(150) NOT NULL,
    quantite           INT           NOT NULL,
    prix_unitaire_ht   DECIMAL(12,2) NOT NULL,
    taux_tva           DECIMAL(5,2)  NOT NULL,
    CONSTRAINT PK_ligne_facture PRIMARY KEY (id_facture, num_ligne),
    CONSTRAINT FK_ligne_facture_facture FOREIGN KEY (id_facture)
        REFERENCES dbo.facture (id_facture) ON DELETE CASCADE,
    CONSTRAINT CK_ligne_facture_quantite CHECK (quantite > 0),
    CONSTRAINT CK_ligne_facture_prix CHECK (prix_unitaire_ht >= 0),
    CONSTRAINT CK_ligne_facture_tva CHECK (taux_tva BETWEEN 0 AND 100)
);

CREATE TABLE dbo.avoir (
    numero_avoir   INT          NOT NULL,
    id_facture     INT          NOT NULL,
    date_emission  DATETIME2(0) NOT NULL CONSTRAINT DF_avoir_date DEFAULT SYSDATETIME(),
    CONSTRAINT PK_avoir PRIMARY KEY (numero_avoir),
    CONSTRAINT UQ_avoir_facture UNIQUE (id_facture),
    CONSTRAINT FK_avoir_facture FOREIGN KEY (id_facture)
        REFERENCES dbo.facture (id_facture)
);

-- Numerotation continue : IDENTITY et SEQUENCE laissent des trous en cas de rollback
CREATE TABLE dbo.compteur (
    code            VARCHAR(10) NOT NULL,
    dernier_numero  INT         NOT NULL,
    CONSTRAINT PK_compteur PRIMARY KEY (code),
    CONSTRAINT CK_compteur_numero CHECK (dernier_numero >= 0)
);

INSERT INTO dbo.compteur (code, dernier_numero) VALUES ('FACTURE', 0), ('AVOIR', 0);

CREATE INDEX IX_commande_client ON dbo.commande (id_client);
CREATE INDEX IX_ligne_commande_produit ON dbo.ligne_commande (id_produit);
CREATE UNIQUE INDEX UX_facture_numero ON dbo.facture (numero_facture)
    WHERE numero_facture IS NOT NULL;
GO

CREATE VIEW dbo.v_facture_total
AS
WITH ligne AS (
    SELECT f.id_facture, lf.taux_tva,
           CAST(ROUND(lf.quantite * lf.prix_unitaire_ht * (1 - f.taux_remise / 100), 2)
                AS DECIMAL(19,2)) AS montant_ht
    FROM dbo.facture f
    JOIN dbo.ligne_facture lf ON lf.id_facture = f.id_facture
),
par_taux AS (
    SELECT id_facture, taux_tva, CAST(SUM(montant_ht) AS DECIMAL(19,2)) AS base_ht
    FROM ligne
    GROUP BY id_facture, taux_tva
),
total AS (
    SELECT id_facture,
           CAST(SUM(base_ht) AS DECIMAL(19,2)) AS total_ht,
           CAST(SUM(ROUND(base_ht * taux_tva / 100, 2)) AS DECIMAL(19,2)) AS total_tva
    FROM par_taux
    GROUP BY id_facture
)
SELECT id_facture, total_ht, total_tva, total_ht + total_tva AS total_ttc
FROM total;
GO

CREATE TRIGGER dbo.trg_commande_ins ON dbo.commande
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM inserted WHERE statut <> 'BROUILLON')
        THROW 50005, N'RG5 : une commande est creee en brouillon.', 1;
END;
GO

CREATE TRIGGER dbo.trg_commande_del ON dbo.commande
AFTER DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut <> 'BROUILLON')
        THROW 50020, N'Commande figee : seul un brouillon peut etre supprime.', 1;
END;
GO

CREATE TRIGGER dbo.trg_commande_upd ON dbo.commande
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.id_commande = i.id_commande
               WHERE d.statut = 'EXPEDIEE' AND i.statut = 'ANNULEE')
        THROW 50006, N'RG6 : une commande expediee ne peut plus etre annulee.', 1;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.id_commande = i.id_commande
               WHERE i.statut <> d.statut
                 AND NOT (   (d.statut = 'BROUILLON' AND i.statut IN ('VALIDEE', 'ANNULEE'))
                          OR (d.statut = 'VALIDEE'   AND i.statut IN ('EXPEDIEE', 'ANNULEE'))))
        THROW 50005, N'RG5 : transition de statut interdite.', 1;

    -- Hors brouillon, le client ne peut changer que par la suppression de sa fiche (RG12)
    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.id_commande = i.id_commande
               WHERE d.statut <> 'BROUILLON'
                 AND (   i.taux_remise <> d.taux_remise
                      OR i.date_commande <> d.date_commande
                      OR (i.id_client IS NOT NULL
                          AND (d.id_client IS NULL OR i.id_client <> d.id_client))
                      OR (i.id_client IS NULL
                          AND EXISTS (SELECT 1 FROM dbo.client c WHERE c.id_client = d.id_client))))
        THROW 50020, N'Commande figee : seul un brouillon est modifiable.', 1;

    DECLARE @transition TABLE (
        id_commande  INT         NOT NULL PRIMARY KEY,
        ancien       VARCHAR(10) NOT NULL,
        nouveau      VARCHAR(10) NOT NULL
    );

    INSERT INTO @transition (id_commande, ancien, nouveau)
    SELECT i.id_commande, d.statut, i.statut
    FROM inserted i
    JOIN deleted d ON d.id_commande = i.id_commande
    WHERE i.statut <> d.statut;

    IF NOT EXISTS (SELECT 1 FROM @transition)
        RETURN;

    IF EXISTS (SELECT 1
               FROM @transition t
               WHERE t.nouveau = 'VALIDEE'
                 AND NOT EXISTS (SELECT 1 FROM dbo.ligne_commande l
                                 WHERE l.id_commande = t.id_commande))
        THROW 50003, N'RG3 : une commande validee contient au moins une ligne.', 1;

    -- RG8 : validation = reservation, annulation = liberation, expedition = sortie de stock
    -- Un stock insuffisant est rejete par CK_produit_stock
    UPDATE p
    SET stock_reserve  = p.stock_reserve + m.delta_reserve,
        stock_physique = p.stock_physique + m.delta_physique
    FROM dbo.produit p
    JOIN (SELECT l.id_produit,
                 SUM(CASE WHEN t.nouveau = 'VALIDEE' THEN l.quantite ELSE -l.quantite END) AS delta_reserve,
                 SUM(CASE WHEN t.nouveau = 'EXPEDIEE' THEN -l.quantite ELSE 0 END) AS delta_physique
          FROM @transition t
          JOIN dbo.ligne_commande l ON l.id_commande = t.id_commande
          WHERE t.nouveau = 'VALIDEE' OR t.ancien = 'VALIDEE'
          GROUP BY l.id_produit) m ON m.id_produit = p.id_produit;

    -- RG9 : creation de la facture en brouillon
    INSERT INTO dbo.facture (id_commande, numero_client, nom_client, rue, complement,
                             code_postal, ville, code_pays, taux_remise)
    SELECT c.id_commande, cl.numero_client, cl.nom, cl.rue, cl.complement,
           cl.code_postal, cl.ville, cl.code_pays, c.taux_remise
    FROM @transition t
    JOIN dbo.commande c ON c.id_commande = t.id_commande
    JOIN dbo.client cl ON cl.id_client = c.id_client
    WHERE t.nouveau = 'VALIDEE';

    INSERT INTO dbo.ligne_facture (id_facture, num_ligne, reference_produit, libelle_produit,
                                   quantite, prix_unitaire_ht, taux_tva)
    SELECT f.id_facture, l.num_ligne, p.reference, p.libelle, l.quantite, p.prix_ht, p.taux_tva
    FROM @transition t
    JOIN dbo.facture f ON f.id_commande = t.id_commande
    JOIN dbo.ligne_commande l ON l.id_commande = t.id_commande
    JOIN dbo.produit p ON p.id_produit = l.id_produit
    WHERE t.nouveau = 'VALIDEE';

    -- Annulation : la facture en brouillon est supprimee, la facture validee recoit un avoir
    DELETE f
    FROM dbo.facture f
    JOIN @transition t ON t.id_commande = f.id_commande
    WHERE t.nouveau = 'ANNULEE' AND f.statut = 'BROUILLON';

    DECLARE @nb INT, @dernier INT;

    SELECT @nb = COUNT(*)
    FROM dbo.facture f
    JOIN @transition t ON t.id_commande = f.id_commande
    WHERE t.nouveau = 'ANNULEE';

    IF @nb > 0
    BEGIN
        UPDATE dbo.compteur
        SET @dernier = dernier_numero = dernier_numero + @nb
        WHERE code = 'AVOIR';

        INSERT INTO dbo.avoir (numero_avoir, id_facture)
        SELECT @dernier - @nb + ROW_NUMBER() OVER (ORDER BY f.id_facture), f.id_facture
        FROM dbo.facture f
        JOIN @transition t ON t.id_commande = f.id_commande
        WHERE t.nouveau = 'ANNULEE';
    END;
END;
GO

CREATE TRIGGER dbo.trg_ligne_commande ON dbo.ligne_commande
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    -- UPDLOCK : empeche la validation de la commande pendant la modification de ses lignes
    IF EXISTS (SELECT 1
               FROM (SELECT id_commande FROM inserted
                     UNION
                     SELECT id_commande FROM deleted) x
               JOIN dbo.commande c WITH (UPDLOCK) ON c.id_commande = x.id_commande
               WHERE c.statut <> 'BROUILLON')
        THROW 50020, N'Commande figee : ses lignes ne sont plus modifiables.', 1;
END;
GO

CREATE TRIGGER dbo.trg_facture_ins ON dbo.facture
AFTER INSERT
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.commande c ON c.id_commande = i.id_commande
               WHERE i.statut <> 'BROUILLON' OR c.statut <> 'VALIDEE')
        THROW 50009, N'RG9 : une facture nait en brouillon, d''une commande validee.', 1;
END;
GO

CREATE TRIGGER dbo.trg_facture_upd ON dbo.facture
AFTER UPDATE
AS
BEGIN
    SET NOCOUNT ON;

    -- Le numero encore vide correspond a la numerotation faite plus bas
    IF EXISTS (SELECT 1 FROM deleted WHERE statut = 'VALIDEE' AND numero_facture IS NOT NULL)
        THROW 50010, N'RG10 : une facture validee n''est plus modifiable.', 1;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN deleted d ON d.id_facture = i.id_facture
               WHERE i.id_commande <> d.id_commande)
        THROW 50009, N'RG9 : une facture ne change pas de commande.', 1;

    DECLARE @nb INT, @dernier INT;

    SELECT @nb = COUNT(*)
    FROM inserted i
    JOIN deleted d ON d.id_facture = i.id_facture
    WHERE i.statut = 'VALIDEE' AND d.statut = 'BROUILLON';

    IF @nb = 0
        RETURN;

    IF EXISTS (SELECT 1
               FROM inserted i
               WHERE i.statut = 'VALIDEE'
                 AND NOT EXISTS (SELECT 1 FROM dbo.ligne_facture lf
                                 WHERE lf.id_facture = i.id_facture))
        THROW 50011, N'Facture vide : validation impossible.', 1;

    UPDATE dbo.compteur
    SET @dernier = dernier_numero = dernier_numero + @nb
    WHERE code = 'FACTURE';

    UPDATE f
    SET numero_facture  = @dernier - @nb + n.rang,
        date_validation = SYSDATETIME()
    FROM dbo.facture f
    JOIN (SELECT i.id_facture, ROW_NUMBER() OVER (ORDER BY i.id_facture) AS rang
          FROM inserted i
          JOIN deleted d ON d.id_facture = i.id_facture
          WHERE i.statut = 'VALIDEE' AND d.statut = 'BROUILLON') n ON n.id_facture = f.id_facture;
END;
GO

CREATE TRIGGER dbo.trg_facture_del ON dbo.facture
AFTER DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted WHERE statut = 'VALIDEE')
        THROW 50010, N'RG10 : une facture validee ne peut pas etre supprimee.', 1;

    IF EXISTS (SELECT 1
               FROM deleted d
               JOIN dbo.commande c ON c.id_commande = d.id_commande
               WHERE c.statut IN ('VALIDEE', 'EXPEDIEE'))
        THROW 50009, N'RG9 : une commande validee conserve sa facture.', 1;
END;
GO

CREATE TRIGGER dbo.trg_ligne_facture ON dbo.ligne_facture
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1
               FROM (SELECT id_facture FROM inserted
                     UNION
                     SELECT id_facture FROM deleted) x
               JOIN dbo.facture f WITH (UPDLOCK) ON f.id_facture = x.id_facture
               WHERE f.statut = 'VALIDEE')
        THROW 50010, N'RG10 : les lignes d''une facture validee ne sont plus modifiables.', 1;
END;
GO

CREATE TRIGGER dbo.trg_avoir ON dbo.avoir
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;

    IF EXISTS (SELECT 1 FROM deleted)
        THROW 50012, N'Avoir fige : ni modification ni suppression.', 1;

    IF EXISTS (SELECT 1
               FROM inserted i
               JOIN dbo.facture f ON f.id_facture = i.id_facture
               JOIN dbo.commande c ON c.id_commande = f.id_commande
               WHERE f.statut <> 'VALIDEE' OR c.statut <> 'ANNULEE')
        THROW 50013, N'Avoir refuse : facture validee et commande annulee exigees.', 1;
END;
GO
