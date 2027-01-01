# Base de données de gestion de commandes

Je n'ai pas exécuté ces scripts : ils sont relus, pas testés sur une instance.

## 1. Analyse des entrées

### Contradictions
| # | Constat |
|---|---|
| C1 | **Remise** : 20 % maximum (RG11), mais jusqu'à 30 % « exceptionnelle » sur le bon de commande. |
| C2 | **Suppression du client** : il « disparaît » (RG12), alors que ses factures sont figées (RG10) et doivent être conservées (10 ans en France, art. L123-22 du Code de commerce). |
| C3 | **Annulation après facturation** : RG6 n'interdit que l'annulation d'une commande expédiée. Une commande validée est donc annulable, même si sa facture est déjà figée. |
| C4 | **Au moins une ligne** (RG3) : une commande est forcément créée avant sa première ligne. |

### Ambiguïtés
- **« Validée »** désigne à la fois un état de la commande (RG5) et un état de la facture (RG10), qui n'a pas de cycle de vie décrit.
- **« Réserve le stock »** (RG8) : sortie immédiate, ou quantité bloquée jusqu'à l'expédition ?
- **« Donne lieu à une facture »** (RG9) : quand, et une seule ?
- **Remise** : par ligne ou sur la commande entière ?

### Synonymes
| Terme du document | Terme retenu |
|---|---|
| Tiers | Client |
| Compte n° | Numéro de client |
| Bon de commande | Commande |

### Informations manquantes
Dates, transitions entre états, numérotation des factures, date du tarif appliqué, unité des quantités, adresse de livraison, avoirs, paiements, livraisons partielles, utilisateurs et droits.

## 2. Questions au métier et hypothèses retenues

| # | Question | Hypothèse |
|---|---|---|
| H1 | Quel est le plafond de remise ? | 20 % en standard. De plus de 20 % à 30 % : motif et nom de l'autorisateur obligatoires. Au-delà : interdit. |
| H2 | Où s'applique la remise ? | Sur toute la commande, en pourcentage du HT. |
| H3 | Que devient un client supprimé qui a un historique ? | Sans historique : suppression physique. Sinon, ses coordonnées sont effacées de la table client et la facture garde sa copie. Ses brouillons sont supprimés. Refus si une commande validée est en cours. |
| H4 | Que signifie « réserver » ? | On suit un stock physique et un stock réservé. L'expédition diminue les deux, l'annulation libère la réserve. |
| H5 | Quelles transitions sont permises ? | Brouillon → validée ou annulée ; validée → expédiée ou annulée. Expédiée et annulée sont des états finaux. |
| H6 | Quand contrôler « au moins une ligne » ? | À la validation. Un brouillon peut être vide. |
| H7 | Combien de factures, et quand ? | Une seule par commande, créée en brouillon à la validation de la commande, puis validée séparément. |
| H8 | Peut-on annuler une commande dont la facture est validée ? | Non, tant que les avoirs ne sont pas modélisés. Une facture en brouillon est supprimée avec l'annulation. |
| H9 | Quel tarif s'applique ? | Celui en vigueur à la validation. Libellé, prix et TVA sont alors figés sur la ligne. |
| H10 | Un produit peut-il figurer sur deux lignes ? | Non, une ligne par produit et par commande. |
| H11 | Les quantités sont-elles entières ? | Oui, strictement positives. |
| H12 | L'email est-il unique ? | Non, seul le numéro l'est (RG1). |
| H13 | L'adresse de livraison est-elle distincte ? | Non, une seule adresse par client. |
| H14 | Comment numéroter les factures ? | Suite continue par année, attribuée à la validation : `F2026-000001`. |
| H15 | Devise, dépôts, livraisons partielles ? | Euro, un seul dépôt, expédition totale. |

**À trancher en priorité : H1, H3 et H8**, qui ont des conséquences financières ou légales.

## 3. Dictionnaire de données et MCD

### Dictionnaire
| Entité | Donnée | Type | Contraintes |
|---|---|---|---|
| CLIENT | num_client | VARCHAR(20) | Identifiant, unique |
| | nom, email | NVARCHAR | Obligatoires si client actif |
| | adresse, code_postal, ville, code_pays | (N)VARCHAR, CHAR(2) | Obligatoires si client actif |
| | date_suppression | DATETIME2 | Vide si client actif |
| PRODUIT | reference | VARCHAR(30) | Identifiant, unique |
| | libelle | NVARCHAR(200) | Obligatoire |
| | prix_ht | DECIMAL(12,2) | ≥ 0 |
| | taux_tva | DECIMAL(5,2) | 0 à 100 |
| | stock_physique | INT | ≥ 0 |
| | stock_reserve | INT | De 0 à stock_physique |
| | stock_disponible | Calculé | physique − réservé |
| COMMANDE | commande_id | INT | Identifiant, numéro de commande |
| | date_commande | DATETIME2 | Obligatoire |
| | statut | VARCHAR(10) | BROUILLON, VALIDEE, EXPEDIEE, ANNULEE |
| | taux_remise | DECIMAL(5,2) | 0 à 30, selon H1 |
| | remise_motif, remise_autorisee_par | NVARCHAR | Obligatoires au-delà de 20 % |
| | date_validation, date_expedition, date_annulation | DATETIME2 | Cohérentes avec le statut |
| CONTENIR (ligne) | quantite | INT | > 0 |
| | libelle_fige, prix_unitaire_ht, taux_tva | Comme PRODUIT | Vides en brouillon, figés à la validation |
| FACTURE | facture_id | INT | Identifiant |
| | numero | VARCHAR(20) | Unique, attribué à la validation |
| | statut | VARCHAR(10) | BROUILLON, VALIDEE |
| | date_creation, date_validation | DATETIME2 | date_validation vide en brouillon |
| | client_num, client_nom, client_adresse, etc. | (N)VARCHAR | Copie des données du client |

Les montants HT, TVA et TTC sont calculés par une vue à partir de données figées.

### MCD
```
+----------+ 0,n                1,1 +------------+
|  CLIENT  |--------( PASSER )------|  COMMANDE  |
+----------+                        +------------+
                                     | 1,n    | 0,1
                                     |        |
                              ( CONTENIR )  ( FACTURER )
                              quantite        |
                              libelle_fige    | 1,1
                              prix_unitaire_ht|
                              taux_tva      +-----------+
                                     |      |  FACTURE  |
                                     | 0,n  +-----------+
                                +-----------+
                                |  PRODUIT  |
                                +-----------+
```

| Association | Cardinalités | Lecture |
|---|---|---|
| PASSER | CLIENT 0,n / COMMANDE 1,1 | Un client peut n'avoir aucune commande ; une commande a un seul client. |
| CONTENIR | COMMANDE 1,n / PRODUIT 0,n | Au moins un produit par commande (contrôlé à la validation, H6). |
| FACTURER | COMMANDE 0,1 / FACTURE 1,1 | Pas de facture en brouillon, une seule ensuite. |

### MLD
- **client** (<u>client_id</u>, num_client, …)
- **produit** (<u>produit_id</u>, reference, …)
- **commande** (<u>commande_id</u>, #client_id, …)
- **ligne_commande** (<u>#commande_id, #produit_id</u>, quantite, …)
- **facture** (<u>facture_id</u>, #commande_id unique, …)
- **compteur_facture** (<u>annee</u>, dernier_rang) : table technique, absente du MCD

## 4. Script de création

Les scripts sont sans accents pour éviter les problèmes d'encodage. `SET QUOTED_IDENTIFIER ON` est indispensable, car sqlcmd le désactive par défaut et l'index filtré l'exige.

```sql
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
```

## 5. Script de tests

À lancer une seule fois, juste après la création. Les cas autorisés laissent leurs données en base ; les cas interdits sont toujours annulés. Chaque cas interdit vérifie le **numéro d'erreur attendu**, pas seulement la présence d'une erreur.

```sql
SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET NOCOUNT ON;
GO

CREATE TABLE #resultat (
    ordre   INT IDENTITY(1,1) PRIMARY KEY,
    code    VARCHAR(5),
    libelle NVARCHAR(100),
    verdict VARCHAR(5),
    detail  NVARCHAR(2048)
);
-- Memorise les commandes creees par les tests.
CREATE TABLE #cas (nom VARCHAR(5) PRIMARY KEY, commande_id INT NOT NULL);
GO

-- Execute @sql, puis controle que la condition @verif est vraie.
CREATE PROCEDURE #autorise
    @code VARCHAR(5), @libelle NVARCHAR(100), @sql NVARCHAR(MAX), @verif NVARCHAR(MAX)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @ok BIT = 0, @detail NVARCHAR(2048) = N'';
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC sys.sp_executesql @sql;
        COMMIT TRANSACTION;
        SET @verif = N'IF ' + @verif + N' SET @ok = 1; ELSE SET @ok = 0;';
        EXEC sys.sp_executesql @verif, N'@ok BIT OUTPUT', @ok = @ok OUTPUT;
        IF @ok = 0 SET @detail = N'Execute, mais resultat inattendu';
    END TRY
    BEGIN CATCH
        SET @ok = 0;
        SET @detail = CONCAT(ERROR_NUMBER(), N' : ', ERROR_MESSAGE());
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    END CATCH;
    INSERT INTO #resultat (code, libelle, verdict, detail)
    VALUES (@code, @libelle, CASE WHEN @ok = 1 THEN 'OK' ELSE 'ECHEC' END, @detail);
END;
GO

-- Execute @sql, qui doit echouer avec l'erreur @erreur. Tout est annule.
CREATE PROCEDURE #interdit
    @code VARCHAR(5), @libelle NVARCHAR(100), @sql NVARCHAR(MAX), @erreur INT
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @numero INT = 0, @detail NVARCHAR(2048) = N'Accepte a tort';
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC sys.sp_executesql @sql;
        ROLLBACK TRANSACTION;
    END TRY
    BEGIN CATCH
        SET @numero = ERROR_NUMBER();
        SET @detail = CONCAT(ERROR_NUMBER(), N' : ', ERROR_MESSAGE());
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
    END CATCH;
    INSERT INTO #resultat (code, libelle, verdict, detail)
    VALUES (@code, @libelle, CASE WHEN @numero = @erreur THEN 'OK' ELSE 'ECHEC' END, @detail);
END;
GO

/* ===================== CAS AUTORISES ===================== */

EXEC #autorise 'A01', N'Creer clients et produits', N'
INSERT INTO dbo.client (num_client, nom, email, adresse, code_postal, ville) VALUES
    (''CL001'', N''Alice Durand'', N''alice@example.com'', N''1 rue A'', ''75001'', N''Paris''),
    (''CL002'', N''Societe Beta'', N''contact@example.com'', N''2 rue B'', ''69001'', N''Lyon''),
    (''CL003'', N''Client Sans Commande'', N''sans@example.com'', N''3 rue C'', ''59000'', N''Lille'');
INSERT INTO dbo.produit (reference, libelle, prix_ht, taux_tva, stock_physique) VALUES
    (''P1'', N''Produit 1'', 100.00, 20.0, 10),
    (''P2'', N''Produit 2'', 50.00, 5.5, 5),
    (''P3'', N''Produit 3'', 10.00, 20.0, 0);',
N'(SELECT COUNT(*) FROM dbo.client) = 3 AND (SELECT COUNT(*) FROM dbo.produit) = 3';

EXEC #autorise 'A02', N'Brouillon C1 : deux lignes, remise 10, rien de reserve', N'
INSERT INTO dbo.commande (client_id, taux_remise)
SELECT client_id, 10 FROM dbo.client WHERE num_client = ''CL001'';
INSERT INTO #cas VALUES (''C1'', SCOPE_IDENTITY());
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, CASE p.reference WHEN ''P1'' THEN 2 ELSE 1 END
FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C1'' AND p.reference IN (''P1'', ''P2'');',
N'(SELECT COUNT(*) FROM dbo.ligne_commande) = 2 AND (SELECT SUM(stock_reserve) FROM dbo.produit) = 0';

EXEC #autorise 'A03', N'Valider C1 : stock reserve, facture creee (RG8, RG9)', N'
UPDATE dbo.commande SET statut = ''VALIDEE'', date_validation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');',
N'EXISTS (SELECT 1 FROM dbo.produit WHERE reference = ''P1'' AND stock_reserve = 2
          AND stock_physique = 10 AND stock_disponible = 8)
  AND EXISTS (SELECT 1 FROM dbo.facture f JOIN #cas c ON c.commande_id = f.commande_id
              WHERE c.nom = ''C1'' AND f.statut = ''BROUILLON'')';

EXEC #autorise 'A04', N'Changer un tarif sans toucher la commande validee', N'
UPDATE dbo.produit SET prix_ht = 120.00 WHERE reference = ''P1'';',
N'EXISTS (SELECT 1 FROM dbo.ligne_commande l
          JOIN #cas c ON c.commande_id = l.commande_id
          JOIN dbo.produit p ON p.produit_id = l.produit_id
          WHERE c.nom = ''C1'' AND p.reference = ''P1'' AND l.prix_unitaire_ht = 100.00)';

EXEC #autorise 'A05', N'Valider la facture de C1 : numero et total TTC 263,48', N'
DECLARE @id INT = (SELECT f.facture_id FROM dbo.facture f
                   JOIN #cas c ON c.commande_id = f.commande_id WHERE c.nom = ''C1'');
EXEC dbo.usp_facture_valider @facture_id = @id;',
N'EXISTS (SELECT 1 FROM dbo.facture WHERE statut = ''VALIDEE'' AND numero LIKE ''F%-000001'')
  AND (SELECT SUM(m.base_ht + m.montant_tva) FROM dbo.v_facture_montant m
       JOIN dbo.facture f ON f.facture_id = m.facture_id
       JOIN #cas c ON c.commande_id = f.commande_id WHERE c.nom = ''C1'') = 263.48';

EXEC #autorise 'A06', N'Expedier C1 : le stock physique sort', N'
UPDATE dbo.commande SET statut = ''EXPEDIEE'', date_expedition = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');',
N'EXISTS (SELECT 1 FROM dbo.produit WHERE reference = ''P1''
          AND stock_physique = 8 AND stock_reserve = 0)';

EXEC #autorise 'A07', N'Annuler un brouillon (C2)', N'
INSERT INTO dbo.commande (client_id) SELECT client_id FROM dbo.client WHERE num_client = ''CL002'';
INSERT INTO #cas VALUES (''C2'', SCOPE_IDENTITY());
UPDATE dbo.commande SET statut = ''ANNULEE'', date_annulation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C2'');',
N'EXISTS (SELECT 1 FROM dbo.commande o JOIN #cas c ON c.commande_id = o.commande_id
          WHERE c.nom = ''C2'' AND o.statut = ''ANNULEE'')';

EXEC #autorise 'A08', N'Annuler une commande validee (C3) : stock libere', N'
INSERT INTO dbo.commande (client_id) SELECT client_id FROM dbo.client WHERE num_client = ''CL002'';
INSERT INTO #cas VALUES (''C3'', SCOPE_IDENTITY());
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, 3 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C3'' AND p.reference = ''P1'';
UPDATE dbo.commande SET statut = ''VALIDEE'', date_validation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C3'');
UPDATE dbo.commande SET statut = ''ANNULEE'', date_annulation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C3'');',
N'EXISTS (SELECT 1 FROM dbo.produit WHERE reference = ''P1''
          AND stock_physique = 8 AND stock_reserve = 0)
  AND NOT EXISTS (SELECT 1 FROM dbo.facture f JOIN #cas c ON c.commande_id = f.commande_id
                  WHERE c.nom = ''C3'')';

EXEC #autorise 'A09', N'Remise exceptionnelle de 25 motivee et autorisee (C4)', N'
INSERT INTO dbo.commande (client_id, taux_remise, remise_motif, remise_autorisee_par)
SELECT client_id, 25, N''Geste commercial'', N''Direction commerciale''
FROM dbo.client WHERE num_client = ''CL002'';
INSERT INTO #cas VALUES (''C4'', SCOPE_IDENTITY());',
N'EXISTS (SELECT 1 FROM dbo.commande WHERE taux_remise = 25)';

EXEC #autorise 'A10', N'Brouillon vide (C5)', N'
INSERT INTO dbo.commande (client_id) SELECT client_id FROM dbo.client WHERE num_client = ''CL002'';
INSERT INTO #cas VALUES (''C5'', SCOPE_IDENTITY());',
N'EXISTS (SELECT 1 FROM #cas WHERE nom = ''C5'')';

EXEC #autorise 'A11', N'Commande validee, facture en brouillon (C6)', N'
INSERT INTO dbo.commande (client_id) SELECT client_id FROM dbo.client WHERE num_client = ''CL002'';
INSERT INTO #cas VALUES (''C6'', SCOPE_IDENTITY());
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, 1 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C6'' AND p.reference = ''P1'';
UPDATE dbo.commande SET statut = ''VALIDEE'', date_validation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C6'');',
N'EXISTS (SELECT 1 FROM dbo.produit WHERE reference = ''P1'' AND stock_reserve = 1)';

EXEC #autorise 'A12', N'Supprimer un client sans commande : disparition totale (RG12)', N'
EXEC dbo.usp_client_supprimer @num_client = ''CL003'';',
N'NOT EXISTS (SELECT 1 FROM dbo.client WHERE num_client = ''CL003'')';
GO

/* ===================== CAS INTERDITS ===================== */

EXEC #interdit 'I01', N'Numero de client en double (RG1)', N'
INSERT INTO dbo.client (num_client, nom, email, adresse, code_postal, ville)
VALUES (''CL001'', N''Doublon'', N''d@example.com'', N''x'', ''75001'', N''Paris'');', 2627;

EXEC #interdit 'I02', N'Reference produit en double (RG4)', N'
INSERT INTO dbo.produit (reference, libelle, prix_ht, taux_tva)
VALUES (''P1'', N''Doublon'', 1, 20);', 2627;

EXEC #interdit 'I03', N'Quantite nulle (RG3)', N'
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, 0 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C5'' AND p.reference = ''P1'';', 547;

EXEC #interdit 'I04', N'Remise de 25 sans motif (RG11)', N'
UPDATE dbo.commande SET taux_remise = 25
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C5'');', 547;

EXEC #interdit 'I05', N'Remise de 35, meme motivee', N'
UPDATE dbo.commande SET taux_remise = 35
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C4'');', 547;

EXEC #interdit 'I06', N'Statut inconnu (RG5)', N'
UPDATE dbo.commande SET statut = ''PAYEE''
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C5'');', 547;

EXEC #interdit 'I07', N'Commande creee directement validee', N'
INSERT INTO dbo.commande (client_id, statut, date_validation)
SELECT client_id, ''VALIDEE'', SYSDATETIME() FROM dbo.client WHERE num_client = ''CL002'';', 50001;

EXEC #interdit 'I08', N'Valider une commande sans ligne (RG3)', N'
UPDATE dbo.commande SET statut = ''VALIDEE'', date_validation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C5'');', 50007;

EXEC #interdit 'I09', N'Valider au-dela du stock disponible (RG7, RG8)', N'
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, 8 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C5'' AND p.reference = ''P1'';
UPDATE dbo.commande SET statut = ''VALIDEE'', date_validation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C5'');', 50008;

EXEC #interdit 'I10', N'Stock physique negatif (RG7)', N'
UPDATE dbo.produit SET stock_physique = -1 WHERE reference = ''P3'';', 547;

EXEC #interdit 'I11', N'Annuler une commande expediee : contrainte (RG6)', N'
UPDATE dbo.commande SET statut = ''ANNULEE'', date_annulation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');', 547;

EXEC #interdit 'I12', N'Annuler une commande expediee : trigger (RG6)', N'
UPDATE dbo.commande SET statut = ''ANNULEE'', date_annulation = SYSDATETIME(), date_expedition = NULL
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');', 50003;

EXEC #interdit 'I13', N'Expedier un brouillon', N'
UPDATE dbo.commande SET statut = ''EXPEDIEE'',
    date_validation = ''2026-01-10T10:00:00'', date_expedition = ''2026-01-11T10:00:00''
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C5'');', 50005;

EXEC #interdit 'I14', N'Modifier une ligne de commande validee', N'
UPDATE dbo.ligne_commande SET quantite = 2
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C6'');', 50009;

EXEC #interdit 'I15', N'Ajouter une ligne a une commande validee', N'
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite)
SELECT c.commande_id, p.produit_id, 1 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C6'' AND p.reference = ''P2'';', 50009;

EXEC #interdit 'I16', N'Changer la remise d''une commande validee', N'
UPDATE dbo.commande SET taux_remise = 5
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C6'');', 50006;

EXEC #interdit 'I17', N'Imposer un prix dans un brouillon', N'
INSERT INTO dbo.ligne_commande (commande_id, produit_id, quantite, libelle_fige, prix_unitaire_ht, taux_tva)
SELECT c.commande_id, p.produit_id, 1, N''x'', 1, 20 FROM #cas c CROSS JOIN dbo.produit p
WHERE c.nom = ''C5'' AND p.reference = ''P1'';', 50010;

EXEC #interdit 'I18', N'Modifier une facture validee (RG10)', N'
UPDATE dbo.facture SET client_nom = N''Autre''
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');', 50011;

EXEC #interdit 'I19', N'Supprimer une facture validee (RG10)', N'
DELETE FROM dbo.facture
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C1'');', 50011;

EXEC #interdit 'I20', N'Supprimer la facture d''une commande validee (RG9)', N'
DELETE FROM dbo.facture
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C6'');', 50013;

EXEC #interdit 'I21', N'Deuxieme facture pour une commande', N'
INSERT INTO dbo.facture (commande_id, client_num, client_nom, client_adresse,
                         client_code_postal, client_ville, client_code_pays)
SELECT commande_id, ''X'', N''X'', N''X'', ''X'', N''X'', ''FR'' FROM #cas WHERE nom = ''C6'';', 2627;

EXEC #interdit 'I22', N'Facturer un brouillon (RG9)', N'
INSERT INTO dbo.facture (commande_id, client_num, client_nom, client_adresse,
                         client_code_postal, client_ville, client_code_pays)
SELECT commande_id, ''X'', N''X'', N''X'', ''X'', N''X'', ''FR'' FROM #cas WHERE nom = ''C5'';', 50012;

EXEC #interdit 'I23', N'Supprimer une commande annulee', N'
DELETE FROM dbo.commande
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C3'');', 50014;

EXEC #interdit 'I24', N'DELETE direct d''un client avec historique', N'
DELETE FROM dbo.client WHERE num_client = ''CL001'';', 547;

EXEC #interdit 'I25', N'Supprimer un client avec commande validee en cours', N'
EXEC dbo.usp_client_supprimer @num_client = ''CL002'';', 50030;
GO

/* ===================== FIN DE SCENARIO ===================== */

EXEC #autorise 'A13', N'Valider la facture de C6 : numero suivant', N'
DECLARE @id INT = (SELECT f.facture_id FROM dbo.facture f
                   JOIN #cas c ON c.commande_id = f.commande_id WHERE c.nom = ''C6'');
EXEC dbo.usp_facture_valider @facture_id = @id;',
N'EXISTS (SELECT 1 FROM dbo.facture f JOIN #cas c ON c.commande_id = f.commande_id
          WHERE c.nom = ''C6'' AND f.statut = ''VALIDEE'')';

EXEC #interdit 'I26', N'Annuler une commande dont la facture est validee (H8)', N'
UPDATE dbo.commande SET statut = ''ANNULEE'', date_annulation = SYSDATETIME()
WHERE commande_id = (SELECT commande_id FROM #cas WHERE nom = ''C6'');', 50015;

EXEC #autorise 'A14', N'Supprimer un client avec historique : facture intacte', N'
EXEC dbo.usp_client_supprimer @num_client = ''CL001'';',
N'EXISTS (SELECT 1 FROM dbo.client WHERE num_client = ''CL001''
          AND nom IS NULL AND email IS NULL AND date_suppression IS NOT NULL)
  AND EXISTS (SELECT 1 FROM dbo.facture WHERE client_num = ''CL001'' AND client_nom = N''Alice Durand'')';

EXEC #interdit 'I27', N'Commande pour un client supprime', N'
INSERT INTO dbo.commande (client_id) SELECT client_id FROM dbo.client WHERE num_client = ''CL001'';', 50002;

EXEC #autorise 'A15', N'Coherence : reserve = somme des commandes validees', N'
DECLARE @rien INT;',
N'NOT EXISTS (SELECT 1 FROM dbo.produit p
              WHERE p.stock_reserve <> (SELECT COALESCE(SUM(l.quantite), 0)
                                        FROM dbo.ligne_commande l
                                        JOIN dbo.commande c ON c.commande_id = l.commande_id
                                        WHERE l.produit_id = p.produit_id AND c.statut = ''VALIDEE''))';
GO

/* ===================== BILAN ===================== */

SELECT code, verdict, libelle, LEFT(detail, 150) AS detail FROM #resultat ORDER BY ordre;
SELECT verdict, COUNT(*) AS nombre FROM #resultat GROUP BY verdict;

IF EXISTS (SELECT 1 FROM #resultat WHERE verdict = 'ECHEC')
    THROW 50099, N'Au moins un test est en echec.', 1;
GO
```

Exécution, avec un code retour non nul en cas d'échec :

```
sqlcmd -S <serveur> -d <base> -E -b -i creation.sql
sqlcmd -S <serveur> -d <base> -E -b -i tests.sql
```

Résultat attendu : 42 tests `OK` (15 autorisés, 27 interdits).

## 6. Ce que la base ne garantit pas

| Règle ou risque | Limite | Où le traiter |
|---|---|---|
| RG3, au moins une ligne | Un brouillon peut rester vide. | Application : avertissement et purge des vieux brouillons |
| RG11, remise exceptionnelle | La base exige un nom, mais ne vérifie pas que cette personne a le droit d'autoriser. | Application : rôles et circuit d'approbation |
| RG12, disparition du client | Avec un historique, une ligne sans coordonnées subsiste, et le nom reste sur les factures. Ce n'est pas une anonymisation complète. | Décision juridique/DPO, puis traitement planifié en fin de conservation |
| RG9, facture à terme | La facture existe, mais rien n'oblige à la valider, même après l'expédition. | Application ou alerte planifiée |
| Annulation après facturation | Bloquée, sans solution dans ce périmètre. | Évolution du modèle : ajouter les avoirs |
| Stock réservé | Un `UPDATE` direct de `stock_reserve` peut le fausser dans les limites des contraintes. | Droits SQL et contrôle périodique (requête du test A15) |
| Numérotation continue | Un `UPDATE` direct peut valider une facture avec un numéro arbitraire. | Droits SQL : passer uniquement par `usp_facture_valider` |
| RG10 face aux administrateurs | Un compte à privilèges élevés peut désactiver un trigger ou faire un `TRUNCATE`. | Séparation des droits, audit SQL Server, archivage des factures |
| Email et taux de TVA | Seuls le format sommaire et l'intervalle 0 à 100 sont contrôlés. | Application : email de confirmation, liste des taux légaux |