Je n'ai exécuté aucun des deux scripts : lancez d'abord la création, puis les tests, dans une base vide.

# 1. Analyse des entrées

**Contradictions**
- **Remise** : 20 % maximum (RG11) contre 30 % « exceptionnelle » (document).
- **Suppression du client** : RG12 impose sa disparition, mais RG9 et RG10 imposent des factures intactes, qui mentionnent le client et doivent être conservées.
- **Annulation** : seule l'expédition la bloque (RG6). Une commande validée, donc facturée, reste annulable alors que sa facture peut être figée (RG10). Il manque la notion d'avoir.

**Ambiguïtés**
- **« Validée »** s'applique à la commande (RG5, RG9) et à la facture (RG10) : ce sont deux statuts distincts.
- **« Stock »** peut désigner le stock physique ou le stock disponible, une fois les réservations déduites (RG7, RG8).
- **« Au moins une ligne »** (RG3) : dès la création, ou à la validation ?
- **« La remise »** : par ligne ou par commande, en taux ou en montant ?

**Synonymes probables**
- « Tiers » = client. Le terme peut aussi inclure les fournisseurs.
- « Compte n° » = numéro de client. Il peut aussi s'agir d'un compte comptable auxiliaire.

**Informations manquantes** : identifiant et date de commande, numérotation des factures, arrondis, devise, historique des prix, livraison partielle, paiements.

# 2. Questions au métier et hypothèses retenues

| N° | Question | Hypothèse |
|---|---|---|
| H1 | Le plafond de remise est-il de 20 % ou 30 % ? Qui autorise l'exception ? | 20 % strict. Assouplir plus tard est facile, durcir ne l'est pas. |
| H2 | La remise porte-t-elle sur la ligne ou la commande ? | Un taux unique par commande. |
| H3 | Que devient un client supprimé qui a des commandes ? | Sa fiche est supprimée et ses commandes closes perdent le lien. La facture garde une copie de son nom et de son adresse. Suppression refusée s'il a une commande en brouillon ou validée. |
| H4 | « Compte n° » et « Tiers » désignent-ils bien le client ? | Oui. Numéro alphanumérique, saisi par l'application. |
| H5 | L'email est-il obligatoire et unique ? | Obligatoire, non unique. |
| H6 | Un client a-t-il plusieurs adresses ? | Une seule, structurée. |
| H7 | Un brouillon peut-il être vide ? | Oui. La ligne est exigée à la validation. |
| H8 | Un produit peut-il figurer sur plusieurs lignes d'une commande ? | Oui, les quantités sont cumulées pour le stock. |
| H9 | Quelles transitions de statut sont permises ? | Brouillon → validée ou annulée ; validée → expédiée ou annulée. |
| H10 | Quand le stock physique diminue-t-il ? | À l'expédition, toujours totale. L'annulation libère la réservation. |
| H11 | Quand la facture est-elle créée ? | Automatiquement, en brouillon, à la validation de la commande. Une facture par commande. |
| H12 | Que devient la facture si la commande est annulée ? | En brouillon, elle est supprimée. Validée, elle reste intacte et un avoir total est créé. |
| H13 | Quand le prix est-il figé ? | À la validation de la commande, par copie dans la facture. |
| H14 | Comment numéroter les factures et avoirs ? | Deux séries continues, sans remise à zéro annuelle, attribuées à l'émission. |
| H15 | Comment arrondir ? | HT à la ligne, TVA par taux, à 2 décimales, en euros. |
| H16 | Les quantités sont-elles entières ? | Oui. |

# 3. Dictionnaire de données et MCD

## Dictionnaire

| Entité | Donnée | Type | Règle |
|---|---|---|---|
| CLIENT | numero_client | VARCHAR(20) | Identifiant, unique |
| | nom | NVARCHAR(100) | Obligatoire |
| | email | NVARCHAR(254) | Obligatoire, format minimal |
| | rue, complement, code_postal, ville, code_pays | Texte | Complément facultatif |
| PRODUIT | reference | VARCHAR(30) | Identifiant, unique |
| | libelle | NVARCHAR(150) | Obligatoire |
| | prix_ht | DECIMAL(12,2) | ≥ 0 |
| | taux_tva | DECIMAL(5,2) | De 0 à 100 (%) |
| | stock_physique, stock_reserve | INT | 0 ≤ réservé ≤ physique |
| | stock_disponible | INT | Calculé : physique − réservé |
| COMMANDE | id_commande | INT | Identifiant |
| | date_commande | DATETIME2(0) | Date de création par défaut |
| | statut | VARCHAR(10) | BROUILLON, VALIDEE, EXPEDIEE, ANNULEE |
| | taux_remise | DECIMAL(5,2) | De 0 à 20 (%) |
| LIGNE_COMMANDE | num_ligne | SMALLINT | Identifiant relatif à la commande |
| | quantite | INT | > 0 |
| FACTURE | id_facture | INT | Identifiant |
| | numero_facture | INT | Unique, attribué à la validation |
| | statut | VARCHAR(10) | BROUILLON, VALIDEE |
| | date_creation, date_validation | DATETIME2(0) | |
| | numéro, nom et adresse du client, taux_remise | | Copies figées |
| LIGNE_FACTURE | num_ligne | SMALLINT | Identifiant relatif à la facture |
| | référence, libellé, quantité, prix HT, taux de TVA | | Copies figées |
| AVOIR | numero_avoir | INT | Identifiant |
| | date_emission | DATETIME2(0) | |

Les totaux HT, TVA et TTC sont calculés par une vue.

## MCD

| Entité A | Card. A | Association | Card. B | Entité B |
|---|---|---|---|---|
| CLIENT | 0,n | PASSER | 0,1 ⁽¹⁾ | COMMANDE |
| COMMANDE | 0,n ⁽²⁾ | COMPOSER | 1,1 (R) | LIGNE_COMMANDE |
| PRODUIT | 0,n | CONCERNER | 1,1 | LIGNE_COMMANDE |
| COMMANDE | 0,1 ⁽³⁾ | FACTURER | 1,1 | FACTURE |
| FACTURE | 1,n ⁽⁴⁾ | DÉTAILLER | 1,1 (R) | LIGNE_FACTURE |
| FACTURE | 0,1 | CORRIGER | 1,1 | AVOIR |

(R) : identification relative.

1. 1,1 tant que la commande est en brouillon ou validée ; 0 seulement après suppression du client (H3).
2. 1,n dès la validation (RG3, H7).
3. 1,1 pour une commande validée ou expédiée (RG9).
4. Contrôlé à la validation de la facture.

Le script ajoute des clés techniques (`id_client`, `id_produit`) et une table `compteur` pour la numérotation, absentes du MCD.

# 4. Script de création

Un simple `UPDATE commande SET statut = ...` déclenche la réservation du stock, la facture et l'avoir. Les messages sont sans accents pour éviter les problèmes d'encodage avec sqlcmd.

```sql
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
```

# 5. Script de tests

À lancer une seule fois, juste après la création. Chaque cas interdit est annulé après exécution et vérifie la cause du rejet, pas seulement la présence d'une erreur. Le script finit en erreur si un test échoue.

```sql
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET NOCOUNT ON;
GO

CREATE TABLE #resultat (
    num      INT IDENTITY(1,1) PRIMARY KEY,
    type_cas VARCHAR(10)    NOT NULL,
    nom      NVARCHAR(100)  NOT NULL,
    verdict  VARCHAR(6)     NOT NULL,
    detail   NVARCHAR(2048) NULL
);
GO

-- Execute @sql, le conserve, puis evalue la condition @controle
CREATE PROCEDURE #autorise @nom NVARCHAR(100), @sql NVARCHAR(MAX), @controle NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @ok BIT = 0, @detail NVARCHAR(2048) = NULL, @test NVARCHAR(MAX);

    BEGIN TRY
        EXEC sys.sp_executesql @sql;
        SET @test = N'SET @ok = CASE WHEN ' + @controle + N' THEN 1 ELSE 0 END;';
        EXEC sys.sp_executesql @test, N'@ok BIT OUTPUT', @ok = @ok OUTPUT;
        IF @ok = 0 SET @detail = N'Controle non verifie';
    END TRY
    BEGIN CATCH
        SET @ok = 0;
        SET @detail = ERROR_MESSAGE();
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    END CATCH;

    INSERT INTO #resultat (type_cas, nom, verdict, detail)
    VALUES ('AUTORISE', @nom, CASE WHEN @ok = 1 THEN 'OK' ELSE 'ECHEC' END, @detail);
END;
GO

-- Execute @sql, l'annule toujours, et verifie que l'erreur contient @attendu
CREATE PROCEDURE #interdit @nom NVARCHAR(100), @sql NVARCHAR(MAX), @attendu NVARCHAR(200)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @detail NVARCHAR(2048) = N'Aucune erreur levee';

    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC sys.sp_executesql @sql;
        ROLLBACK TRANSACTION;
    END TRY
    BEGIN CATCH
        SET @detail = ERROR_MESSAGE();
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    END CATCH;

    INSERT INTO #resultat (type_cas, nom, verdict, detail)
    VALUES ('INTERDIT', @nom, CASE WHEN CHARINDEX(@attendu, @detail) > 0 THEN 'OK' ELSE 'ECHEC' END, @detail);
END;
GO

-- Jeu de donnees
SET IDENTITY_INSERT dbo.client ON;
INSERT INTO dbo.client (id_client, numero_client, nom, email, rue, code_postal, ville)
VALUES (1, 'C001', N'Martin SARL', N'contact@martin.example', N'1 rue A', '75001', N'Paris'),
       (2, 'C002', N'Durand',      N'durand@mail.example',    N'2 rue B', '69001', N'Lyon'),
       (3, 'C003', N'Petit',       N'petit@mail.example',     N'3 rue C', '59000', N'Lille');
SET IDENTITY_INSERT dbo.client OFF;

SET IDENTITY_INSERT dbo.produit ON;
INSERT INTO dbo.produit (id_produit, reference, libelle, prix_ht, taux_tva, stock_physique)
VALUES (1, 'REF-A', N'Clavier', 50.00, 20.00, 10),
       (2, 'REF-B', N'Livre',   10.00,  5.50,  5);
SET IDENTITY_INSERT dbo.produit OFF;

SET IDENTITY_INSERT dbo.commande ON;
INSERT INTO dbo.commande (id_commande, id_client, taux_remise)
VALUES (101, 1, 10), (102, 1, 0), (103, 1, 0), (104, 1, 0),
       (105, 1, 0),  (106, 3, 0), (107, 1, 0), (108, 1, 0);
SET IDENTITY_INSERT dbo.commande OFF;

-- 102 reste vide ; 103 depasse le stock
INSERT INTO dbo.ligne_commande (id_commande, num_ligne, id_produit, quantite)
VALUES (101, 1, 1, 2), (101, 2, 2, 1), (101, 3, 1, 1),
       (103, 1, 2, 50),
       (104, 1, 1, 1),
       (105, 1, 1, 1),
       (106, 1, 2, 1),
       (107, 1, 1, 1),
       (108, 1, 1, 1);
GO

-- Clients et produits
EXEC #interdit N'RG1 numero client en double',
    N'INSERT INTO dbo.client (numero_client, nom, email, rue, code_postal, ville)
      VALUES (''C001'', N''X'', N''x@mail.example'', N''r'', ''75001'', N''Paris'');',
    N'UQ_client_numero';
EXEC #interdit N'RG1 email absent',
    N'INSERT INTO dbo.client (numero_client, nom, email, rue, code_postal, ville)
      VALUES (''C009'', N''X'', NULL, N''r'', ''75001'', N''Paris'');',
    N'email';
EXEC #interdit N'RG1 email mal forme',
    N'UPDATE dbo.client SET email = N''invalide'' WHERE id_client = 1;',
    N'CK_client_email';
EXEC #interdit N'RG4 reference produit en double',
    N'INSERT INTO dbo.produit (reference, libelle, prix_ht, taux_tva) VALUES (''REF-A'', N''X'', 1, 20);',
    N'UQ_produit_reference';
EXEC #interdit N'RG4 prix negatif',
    N'UPDATE dbo.produit SET prix_ht = -1 WHERE id_produit = 1;',
    N'CK_produit_prix';
EXEC #interdit N'RG7 stock negatif',
    N'UPDATE dbo.produit SET stock_physique = -1 WHERE id_produit = 1;',
    N'CK_produit_stock';
EXEC #interdit N'Suppression d''un produit commande',
    N'DELETE FROM dbo.produit WHERE id_produit = 1;',
    N'FK_ligne_commande_produit';

-- Brouillon
EXEC #autorise N'RG11 remise de 20 %',
    N'UPDATE dbo.commande SET taux_remise = 20 WHERE id_commande = 102;',
    N'(SELECT taux_remise FROM dbo.commande WHERE id_commande = 102) = 20';
EXEC #interdit N'RG11 remise de 30 % (document)',
    N'UPDATE dbo.commande SET taux_remise = 30 WHERE id_commande = 102;',
    N'CK_commande_remise';
EXEC #interdit N'RG3 quantite nulle',
    N'INSERT INTO dbo.ligne_commande VALUES (102, 1, 1, 0);',
    N'CK_ligne_commande_quantite';
EXEC #interdit N'RG5 statut inconnu',
    N'UPDATE dbo.commande SET statut = ''LIVREE'' WHERE id_commande = 102;',
    N'CK_commande_statut';
EXEC #interdit N'RG5 creation directe en validee',
    N'INSERT INTO dbo.commande (id_client, statut) VALUES (1, ''VALIDEE'');',
    N'RG5';
EXEC #interdit N'RG5 brouillon vers expediee',
    N'UPDATE dbo.commande SET statut = ''EXPEDIEE'' WHERE id_commande = 104;',
    N'RG5';
EXEC #interdit N'RG2 brouillon sans client',
    N'INSERT INTO dbo.commande (id_client) VALUES (NULL);',
    N'CK_commande_client';
EXEC #interdit N'RG9 facture sur une commande en brouillon',
    N'INSERT INTO dbo.facture (id_commande, numero_client, nom_client, rue, code_postal, ville, code_pays, taux_remise)
      VALUES (104, ''C001'', N''X'', N''r'', ''75001'', N''Paris'', ''FR'', 0);',
    N'RG9';

-- Validation
EXEC #interdit N'RG3 validation d''une commande vide',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 102;',
    N'RG3';
EXEC #interdit N'RG7/RG8 validation avec stock insuffisant',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 103;',
    N'CK_produit_stock';
EXEC #autorise N'RG8 la validation reserve le stock',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 101;',
    N'EXISTS (SELECT 1 FROM dbo.produit WHERE id_produit = 1 AND stock_physique = 10 AND stock_reserve = 3)
      AND EXISTS (SELECT 1 FROM dbo.produit WHERE id_produit = 2 AND stock_physique = 5 AND stock_reserve = 1)';
EXEC #autorise N'RG9 facture creee en brouillon avec 3 lignes',
    N'SELECT 1 WHERE 1 = 0;',
    N'(SELECT COUNT(*) FROM dbo.facture f JOIN dbo.ligne_facture l ON l.id_facture = f.id_facture
       WHERE f.id_commande = 101 AND f.statut = ''BROUILLON'' AND f.numero_facture IS NULL) = 3';
EXEC #autorise N'Totaux inchanges apres hausse du prix catalogue',
    N'UPDATE dbo.produit SET prix_ht = 60 WHERE id_produit = 1;',
    N'EXISTS (SELECT 1 FROM dbo.v_facture_total v JOIN dbo.facture f ON f.id_facture = v.id_facture
       WHERE f.id_commande = 101 AND v.total_ht = 144.00 AND v.total_tva = 27.50 AND v.total_ttc = 171.50)';
EXEC #interdit N'Ligne d''une commande validee modifiee',
    N'UPDATE dbo.ligne_commande SET quantite = 9 WHERE id_commande = 101 AND num_ligne = 1;',
    N'Commande figee';
EXEC #interdit N'Lignes d''une commande validee supprimees',
    N'DELETE FROM dbo.ligne_commande WHERE id_commande = 101;',
    N'Commande figee';
EXEC #interdit N'Remise d''une commande validee modifiee',
    N'UPDATE dbo.commande SET taux_remise = 5 WHERE id_commande = 101;',
    N'Commande figee';
EXEC #interdit N'Client retire a la main d''une commande validee',
    N'UPDATE dbo.commande SET id_client = NULL WHERE id_commande = 101;',
    N'CK_commande_client';
EXEC #interdit N'Suppression d''une commande validee',
    N'DELETE FROM dbo.facture WHERE id_commande = 101; DELETE FROM dbo.commande WHERE id_commande = 101;',
    N'RG9';

-- Facture
EXEC #autorise N'Validation de la facture : numero 1',
    N'UPDATE dbo.facture SET statut = ''VALIDEE'' WHERE id_commande = 101;',
    N'EXISTS (SELECT 1 FROM dbo.facture WHERE id_commande = 101 AND statut = ''VALIDEE''
       AND numero_facture = 1 AND date_validation IS NOT NULL)';
EXEC #interdit N'RG10 modification d''une facture validee',
    N'UPDATE dbo.facture SET nom_client = N''Autre'' WHERE id_commande = 101;',
    N'RG10';
EXEC #interdit N'RG10 retour de la facture en brouillon',
    N'UPDATE dbo.facture SET statut = ''BROUILLON'', numero_facture = NULL, date_validation = NULL
      WHERE id_commande = 101;',
    N'RG10';
EXEC #interdit N'RG10 modification d''une ligne de facture validee',
    N'UPDATE l SET prix_unitaire_ht = 1 FROM dbo.ligne_facture l
      JOIN dbo.facture f ON f.id_facture = l.id_facture WHERE f.id_commande = 101;',
    N'RG10';
EXEC #interdit N'RG10 suppression d''une facture validee',
    N'DELETE FROM dbo.facture WHERE id_commande = 101;',
    N'RG10';

-- Annulation
EXEC #autorise N'Annulation avec facture en brouillon : stock libere, facture supprimee',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 104;
      UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE id_commande = 104;',
    N'NOT EXISTS (SELECT 1 FROM dbo.facture WHERE id_commande = 104)
      AND (SELECT stock_reserve FROM dbo.produit WHERE id_produit = 1) = 3';
EXEC #autorise N'Annulation avec facture validee : avoir cree, facture intacte',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 105;
      UPDATE dbo.facture SET statut = ''VALIDEE'' WHERE id_commande = 105;
      UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE id_commande = 105;',
    N'EXISTS (SELECT 1 FROM dbo.avoir a JOIN dbo.facture f ON f.id_facture = a.id_facture
       WHERE f.id_commande = 105 AND f.statut = ''VALIDEE'' AND f.numero_facture = 2 AND a.numero_avoir = 1)
      AND (SELECT stock_reserve FROM dbo.produit WHERE id_produit = 1) = 3';
EXEC #interdit N'Suppression d''un avoir',
    N'DELETE FROM dbo.avoir;',
    N'Avoir fige';
EXEC #interdit N'RG5 reouverture d''une commande annulee',
    N'UPDATE dbo.commande SET statut = ''BROUILLON'' WHERE id_commande = 104;',
    N'RG5';

-- Mise a jour de plusieurs commandes en une instruction
EXEC #autorise N'Validation de deux commandes en un seul UPDATE',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande IN (107, 108);',
    N'(SELECT COUNT(*) FROM dbo.facture WHERE id_commande IN (107, 108)) = 2
      AND (SELECT stock_reserve FROM dbo.produit WHERE id_produit = 1) = 5';

-- Expedition
EXEC #autorise N'L''expedition sort le stock physique',
    N'UPDATE dbo.commande SET statut = ''EXPEDIEE'' WHERE id_commande = 101;',
    N'EXISTS (SELECT 1 FROM dbo.produit WHERE id_produit = 1 AND stock_physique = 7 AND stock_reserve = 2)
      AND EXISTS (SELECT 1 FROM dbo.produit WHERE id_produit = 2 AND stock_physique = 4 AND stock_reserve = 0)';
EXEC #interdit N'RG6 annulation d''une commande expediee',
    N'UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE id_commande = 101;',
    N'RG6';

-- Suppression de clients
EXEC #autorise N'RG12 suppression d''un client sans commande',
    N'DELETE FROM dbo.client WHERE id_client = 2;',
    N'NOT EXISTS (SELECT 1 FROM dbo.client WHERE id_client = 2)';
EXEC #interdit N'RG12 suppression d''un client avec commandes en cours',
    N'DELETE FROM dbo.client WHERE id_client = 1;',
    N'CK_commande_client';
EXEC #autorise N'RG12 client supprime, commande et facture conservees',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE id_commande = 106;
      UPDATE dbo.facture SET statut = ''VALIDEE'' WHERE id_commande = 106;
      UPDATE dbo.commande SET statut = ''EXPEDIEE'' WHERE id_commande = 106;
      DELETE FROM dbo.client WHERE id_client = 3;',
    N'NOT EXISTS (SELECT 1 FROM dbo.client WHERE id_client = 3)
      AND EXISTS (SELECT 1 FROM dbo.commande WHERE id_commande = 106 AND id_client IS NULL)
      AND EXISTS (SELECT 1 FROM dbo.facture WHERE id_commande = 106 AND nom_client = N''Petit'')';
EXEC #interdit N'Client retire a la main d''une commande expediee',
    N'UPDATE dbo.commande SET id_client = NULL WHERE id_commande = 101;',
    N'Commande figee';
GO

SELECT num, type_cas, CAST(nom AS NVARCHAR(75)) AS nom, verdict,
       CAST(detail AS NVARCHAR(120)) AS detail
FROM #resultat
ORDER BY num;

SELECT COUNT(*) AS nb_tests,
       SUM(CASE WHEN verdict = 'ECHEC' THEN 1 ELSE 0 END) AS nb_echecs
FROM #resultat;

IF EXISTS (SELECT 1 FROM #resultat WHERE verdict = 'ECHEC')
    THROW 50999, N'Au moins un test a echoue.', 1;
GO
```

Commandes à lancer (`-b` arrête sqlcmd à la première erreur) :

```
sqlcmd -S serveur -d base -E -b -f 65001 -i 01_creation.sql
sqlcmd -S serveur -d base -E -b -f 65001 -i 02_tests.sql
```

# 6. Règles non garanties par la base

| Point non garanti | Où le traiter |
|---|---|
| RG3 : un brouillon peut être vide | Alerte dans l'application ; la base bloque à la validation. |
| RG8 : `stock_reserve` et `compteur` restent modifiables par un `UPDATE` direct | Droits SQL : interdire l'écriture directe sur ces données. Ajouter un contrôle périodique comparant le stock réservé aux commandes validées. |
| RG10 : un administrateur peut désactiver un trigger ou lancer `TRUNCATE` sur `ligne_facture` | Aucun droit `ALTER` pour le compte applicatif, et audit SQL Server. |
| RG10 : une facture en brouillon peut être modifiée et s'écarter de la commande | Écran de facturation, avec contrôle avant validation. |
| RG11 : remise exceptionnelle à 30 % | Si le métier la confirme : circuit d'approbation dans l'application, puis modification de `CK_commande_remise` et `CK_facture_remise`. |
| RG12 : nom et adresse restent dans les factures | Durée de conservation à fixer avec le juridique ou le DPO, puis purge planifiée. Prévoir aussi les sauvegardes. |
| RG1 : un numéro de client supprimé peut être réattribué | Générateur de numéros dans l'application. |
| RG1 : existence réelle de l'email | Message de confirmation envoyé par l'application. |
| RG4 : taux de TVA légalement valide | Liste dans l'application, ou table de référence si le métier fournit les taux. |

**À trancher en priorité avec le métier** : H1 (plafond de remise), H3 (suppression du client) et H12 (avoir). Ce sont les hypothèses qui changeraient le plus les règles appliquées par la base.