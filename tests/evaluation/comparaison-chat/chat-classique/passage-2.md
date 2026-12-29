# Base de données de gestion de commandes

Je n'ai pas exécuté ces scripts. Ils sont en ASCII pur, ce qui évite les problèmes d'encodage de sqlcmd.

## 1. Analyse des entrées

**Contradictions**

| # | Sources | Problème |
|---|---|---|
| C1 | RG11 / document | La remise est plafonnée à 20 % d'un côté, possible jusqu'à 30 % de l'autre. |
| C2 | RG12 / RG9, RG10 | Le client doit disparaître, mais sa facture figée porte son nom et son adresse. En France, elle se conserve 10 ans. |
| C3 | RG9 / RG5, RG6 | Une commande validée semble annulable, alors qu'elle a déjà une facture, peut-être figée. |

**Ambiguïtés**
- **« Validée »** s'applique à la commande (RG5) et à la facture (RG10) : ce sont deux états distincts.
- **« Stock »** (RG7, RG8) peut désigner le stock physique, réservé ou disponible.
- **« Au moins une ligne »** (RG3) : dès la création ou à la validation ?
- **« Remise »** (RG11) : par ligne ou par commande, en pourcentage ou en montant ?
- **« Prix »** (RG4) : prix courant du catalogue ou prix appliqué à la commande ?

**Synonymes**
- « Bon de commande » = commande.
- « Tiers » = client, probablement (le terme peut aussi couvrir un fournisseur).
- « Compte n° » = numéro de client, probablement (ce peut être un compte comptable, de type 411).

**Informations manquantes**
- Numéro et date de commande.
- Attribut stock, absent de RG4.
- États, numérotation et contenu de la facture.
- Avoirs, paiements, livraisons partielles, adresse de livraison et devise.

## 2. Questions au métier et hypothèses retenues

| # | Question | Hypothèse retenue |
|---|---|---|
| Q1 | Le plafond de remise est-il de 20 % ou de 30 % ? Qui autorise l'exception ? | **20 % strict.** La règle numérotée prime, et assouplir plus tard ne crée pas de données non conformes. |
| Q2 | La remise porte-t-elle sur la ligne ou la commande ? | Un pourcentage par commande, appliqué au total HT. |
| Q3 | Que devient l'historique d'un client supprimé ? | Le client est **supprimé physiquement**. Ses commandes closes perdent le lien, et la facture garde une copie de son identité. |
| Q4 | Peut-on supprimer un client qui a des commandes en cours ? | Non : il faut d'abord clore ses brouillons et ses commandes validées. |
| Q5 | Quelles transitions d'état sont permises ? | Brouillon → validée ou annulée ; validée → expédiée ou annulée. Aucun retour en arrière. |
| Q6 | Quand la facture est-elle créée ? | Automatiquement, en brouillon, à la validation de la commande. |
| Q7 | Peut-on annuler une commande déjà facturée ? | Oui si la facture est en brouillon (elle est supprimée). Non si elle est validée : il faudrait un avoir, hors périmètre. |
| Q8 | Comment numéroter les factures ? | Suite continue, numéro attribué à la validation de la facture. |
| Q9 | Que signifie « réserver » ? | La validation augmente le stock réservé. L'expédition diminue le physique et le réservé. L'annulation libère la réserve. |
| Q10 | Une commande peut-elle être vide ? | Oui en brouillon, non à la validation. |
| Q11 | Quand le prix est-il figé ? | Libellé, prix et TVA sont copiés dans la ligne à la saisie, puis verrouillés à la validation. |
| Q12 | Un produit peut-il figurer deux fois dans une commande ? | Non, on augmente la quantité. |
| Q13 | Les quantités sont-elles entières ? | Oui, strictement positives. |
| Q14 | « Compte n° » et « Tiers » désignent-ils le client ? | Oui. |
| Q15 | L'email est-il unique ? | Non, il est obligatoire mais peut être partagé. |
| Q16 | Y a-t-il plusieurs dépôts, devises, adresses ou livraisons partielles ? | Non : un seul dépôt, l'euro, une adresse, une expédition complète. |
| Q17 | Comment arrondir la TVA ? | Au centime, par taux de TVA. |
| Q18 | Faut-il tracer les dates et auteurs des changements d'état ? | Non, hors périmètre. |

## 3. Dictionnaire de données et MCD

### Dictionnaire

| Entité | Donnée | Type | Contraintes |
|---|---|---|---|
| CLIENT | num_client | texte (20) | **identifiant**, unique |
| | nom | texte (100) | obligatoire |
| | email | texte (254) | obligatoire, format minimal |
| | adresse_rue | texte (200) | obligatoire |
| | code_postal | texte (10) | obligatoire |
| | ville | texte (100) | obligatoire |
| | pays | caractère (2) | obligatoire, FR par défaut |
| PRODUIT | reference | texte (30) | **identifiant**, unique |
| | libelle | texte (150) | obligatoire |
| | prix_ht | décimal (12,2) | ≥ 0 |
| | taux_tva | décimal (5,2) | 0 à 100 |
| | stock_physique | entier | ≥ 0 |
| | stock_reserve | entier | entre 0 et stock_physique |
| COMMANDE | num_commande | entier | **identifiant**, généré |
| | date_commande | date | date du jour par défaut |
| | statut | texte (10) | BROUILLON, VALIDEE, EXPEDIEE, ANNULEE |
| | taux_remise | décimal (4,2) | 0 à 20 |
| CONTENIR | quantite | entier | > 0 |
| | libelle_applique | texte (150) | copie du produit |
| | prix_ht_applique | décimal (12,2) | ≥ 0 |
| | taux_tva_applique | décimal (5,2) | 0 à 100 |
| FACTURE | id_facture | entier | **identifiant**, généré |
| | num_facture | entier | unique, vide en brouillon |
| | date_facture | date | vide en brouillon |
| | statut | texte (10) | BROUILLON, VALIDEE |
| | client_numero, client_nom, client_rue, client_code_postal, client_ville, client_pays | comme CLIENT | copie figée |

**Données calculées, non stockées :** stock disponible (physique − réservé), totaux HT, TVA et TTC.

### MCD

```text
+----------+ 0,n    ________    0,1 +-------------+ 0,1    __________    1,1 +-----------+
|  CLIENT  |-------( PASSER )-------|  COMMANDE   |-------( FACTURER )-------|  FACTURE  |
+----------+                        +-------------+                          +-----------+
                                           | 1,n
                                           |
                                    (  CONTENIR   )  quantite, libelle_applique,
                                    (             )  prix_ht_applique, taux_tva_applique
                                           |
                                           | 0,n
                                    +-------------+
                                    |   PRODUIT   |
                                    +-------------+
```

| Association | Cardinalités | Lecture |
|---|---|---|
| PASSER | CLIENT 0,n / COMMANDE 0,1 | Une commande brouillon ou validée a toujours un client. Le 0 ne vaut que pour une commande close dont le client a été supprimé (Q3). |
| CONTENIR | COMMANDE 1,n / PRODUIT 0,n | Le minimum de 1 est contrôlé à la validation (Q10). |
| FACTURER | COMMANDE 0,1 / FACTURE 1,1 | Seule une commande validée ou expédiée a une facture. |

### MLD

- **client** (<u>id_client</u>, num_client, nom, email, adresse_rue, code_postal, ville, pays)
- **produit** (<u>id_produit</u>, reference, libelle, prix_ht, taux_tva, stock_physique, stock_reserve)
- **commande** (<u>num_commande</u>, date_commande, statut, taux_remise, #id_client)
- **ligne_commande** (<u>#num_commande, #id_produit</u>, quantite, libelle_applique, prix_ht_applique, taux_tva_applique)
- **facture** (<u>id_facture</u>, #num_commande, num_facture, date_facture, statut, copie du client)

`id_client` et `id_produit` sont des clés techniques : le numéro de client et la référence restent uniques, mais modifiables.

## 4. Script de création

```sql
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
```

## 5. Script de tests

À lancer une seule fois, sur une base jetable : il laisse ses données, puisqu'une facture validée ne se supprime pas. Chaque cas interdit doit échouer **pour la bonne raison** : le script vérifie le nom de la contrainte ou la règle citée. Si un test est KO, il se termine en erreur.

```sql
SET QUOTED_IDENTIFIER ON;
SET ANSI_NULLS ON;
SET NOCOUNT ON;
GO

CREATE TABLE #resultat (
    id       INT IDENTITY(1,1) PRIMARY KEY,
    test     NVARCHAR(200) NOT NULL,
    resultat CHAR(2) NOT NULL,
    detail   NVARCHAR(2048) NULL
);
GO

-- Execute @sql, puis verifie que @controle est vrai.
CREATE PROCEDURE #accepte
    @test NVARCHAR(200), @sql NVARCHAR(MAX), @controle NVARCHAR(MAX), @id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @res CHAR(2) = 'OK', @msg NVARCHAR(2048) = N'';
    DECLARE @lot NVARCHAR(MAX) = @sql + N' IF NOT (' + @controle
        + N') THROW 50099, N''Etat final inattendu'', 1;';
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC sys.sp_executesql @lot, N'@id INT', @id;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        SELECT @res = 'KO', @msg = ERROR_MESSAGE();
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    END CATCH;
    INSERT INTO #resultat (test, resultat, detail) VALUES (@test, @res, @msg);
END;
GO

-- Execute @sql, qui doit echouer avec un message contenant @motif. Annule toujours.
CREATE PROCEDURE #refuse
    @test NVARCHAR(200), @motif NVARCHAR(100), @sql NVARCHAR(MAX), @id INT = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @msg NVARCHAR(2048) = N'Aucune erreur levee';
    BEGIN TRY
        BEGIN TRANSACTION;
        EXEC sys.sp_executesql @sql, N'@id INT', @id;
    END TRY
    BEGIN CATCH
        SET @msg = ERROR_MESSAGE();
    END CATCH;
    IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
    INSERT INTO #resultat (test, resultat, detail)
    VALUES (@test, CASE WHEN @msg LIKE N'%' + @motif + N'%' THEN 'OK' ELSE 'KO' END, @msg);
END;
GO

DECLARE @cl1 INT, @cl2 INT, @a INT, @vide INT, @trop INT, @annul INT, @max INT;

-- Jeu de donnees
INSERT INTO dbo.client (num_client, nom, email, adresse_rue, code_postal, ville)
VALUES (N'C001', N'Durand SARL', N'contact@durand.example', N'1 rue des Lilas', N'75001', N'Paris');
SET @cl1 = SCOPE_IDENTITY();
INSERT INTO dbo.client (num_client, nom, email, adresse_rue, code_postal, ville)
VALUES (N'C002', N'Martin SA', N'info@martin.example', N'2 rue du Port', N'69001', N'Lyon');
SET @cl2 = SCOPE_IDENTITY();

INSERT INTO dbo.produit (reference, libelle, prix_ht, taux_tva, stock_physique)
VALUES (N'P1', N'Clavier', 100.00, 20.00, 10),
       (N'P2', N'Livre', 10.00, 5.50, 5);

INSERT INTO dbo.commande (id_client, taux_remise) VALUES (@cl1, 10);
SET @a = SCOPE_IDENTITY();
INSERT INTO dbo.commande (id_client) VALUES (@cl1);
SET @vide = SCOPE_IDENTITY();
INSERT INTO dbo.commande (id_client) VALUES (@cl1);
SET @trop = SCOPE_IDENTITY();
INSERT INTO dbo.commande (id_client) VALUES (@cl1);
SET @annul = SCOPE_IDENTITY();
INSERT INTO dbo.commande (id_client) VALUES (@cl2);
SET @max = SCOPE_IDENTITY();

INSERT INTO dbo.ligne_commande (num_commande, id_produit, quantite,
                                libelle_applique, prix_ht_applique, taux_tva_applique)
SELECT v.num_commande, p.id_produit, v.quantite, p.libelle, p.prix_ht, p.taux_tva
FROM (VALUES (@a, N'P1', 4), (@a, N'P2', 2), (@trop, N'P1', 7),
             (@annul, N'P1', 2), (@max, N'P2', 3)) v (num_commande, reference, quantite)
JOIN dbo.produit p ON p.reference = v.reference;

-- Contraintes simples
EXEC #refuse N'RG1 : numero de client en double', N'uq_client_num',
    N'INSERT INTO dbo.client (num_client, nom, email, adresse_rue, code_postal, ville)
      VALUES (N''C001'', N''X'', N''x@x.example'', N''r'', N''1'', N''v'');';
EXEC #refuse N'RG4 : reference produit en double', N'uq_produit_reference',
    N'INSERT INTO dbo.produit (reference, libelle, prix_ht, taux_tva) VALUES (N''P1'', N''X'', 1, 20);';
EXEC #refuse N'RG3 : quantite nulle', N'ck_ligne_quantite',
    N'UPDATE dbo.ligne_commande SET quantite = 0 WHERE num_commande = @id;', @trop;
EXEC #refuse N'RG5 : statut inconnu', N'ck_commande_statut',
    N'UPDATE dbo.commande SET statut = ''LIVREE'' WHERE num_commande = @id;', @vide;
EXEC #refuse N'RG5 : creation directe en validee', N'RG5',
    N'INSERT INTO dbo.commande (id_client, statut) VALUES (@id, ''VALIDEE'');', @cl1;
EXEC #refuse N'RG7 : stock negatif', N'ck_produit_stock',
    N'UPDATE dbo.produit SET stock_physique = -1 WHERE reference = N''P2'';';
EXEC #accepte N'RG11 : remise de 20 %',
    N'UPDATE dbo.commande SET taux_remise = 20 WHERE num_commande = @id;',
    N'EXISTS (SELECT 1 FROM dbo.commande WHERE num_commande = @id AND taux_remise = 20)', @max;
EXEC #refuse N'RG11 : remise de 20,01 %', N'ck_commande_remise',
    N'UPDATE dbo.commande SET taux_remise = 20.01 WHERE num_commande = @id;', @max;
EXEC #refuse N'RG11 : remise de 30 % (document)', N'ck_commande_remise',
    N'UPDATE dbo.commande SET taux_remise = 30 WHERE num_commande = @id;', @max;

-- Validation, reservation et facture
EXEC #refuse N'RG3 : validation sans ligne', N'RG3',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE num_commande = @id;', @vide;
EXEC #accepte N'RG8 : la validation reserve le stock',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE num_commande = @id;',
    N'EXISTS (SELECT 1 FROM dbo.produit
              WHERE reference = N''P1'' AND stock_physique = 10 AND stock_reserve = 4)', @a;
EXEC #accepte N'RG9 : facture en brouillon creee', N'',
    N'EXISTS (SELECT 1 FROM dbo.facture
              WHERE num_commande = @id AND statut = ''BROUILLON'' AND client_nom = N''Durand SARL'')', @a;
EXEC #accepte N'Totaux : remise et TVA par taux', N'',
    N'EXISTS (SELECT 1 FROM dbo.v_commande_total
              WHERE num_commande = @id AND total_ht = 378.00
                AND total_tva = 72.99 AND total_ttc = 450.99)', @a;
EXEC #refuse N'RG8 : stock disponible insuffisant', N'ck_produit_stock',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE num_commande = @id;', @trop;
EXEC #refuse N'RG9 : seconde facture', N'uq_facture_commande',
    N'INSERT INTO dbo.facture (num_commande, client_numero, client_nom, client_rue,
                               client_code_postal, client_ville, client_pays)
      VALUES (@id, N''C001'', N''X'', N''r'', N''1'', N''v'', ''FR'');', @a;
EXEC #refuse N'RG9 : suppression de la facture en brouillon', N'RG9',
    N'DELETE FROM dbo.facture WHERE num_commande = @id;', @a;
EXEC #refuse N'Ligne modifiee apres validation', N'RG10',
    N'UPDATE dbo.ligne_commande SET quantite = 1 WHERE num_commande = @id;', @a;
EXEC #refuse N'Remise modifiee apres validation', N'RG10',
    N'UPDATE dbo.commande SET taux_remise = 5 WHERE num_commande = @id;', @a;
EXEC #refuse N'Retour en brouillon', N'RG6',
    N'UPDATE dbo.commande SET statut = ''BROUILLON'' WHERE num_commande = @id;', @a;
EXEC #refuse N'Suppression d''un produit commande', N'fk_ligne_produit',
    N'DELETE FROM dbo.produit WHERE reference = N''P1'';';

-- Annulation avec facture en brouillon
EXEC #accepte N'Annulation : reserve liberee, facture supprimee',
    N'UPDATE dbo.commande SET statut = ''VALIDEE'' WHERE num_commande = @id;
      UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE num_commande = @id;',
    N'EXISTS (SELECT 1 FROM dbo.produit WHERE reference = N''P1'' AND stock_reserve = 4)
      AND NOT EXISTS (SELECT 1 FROM dbo.facture WHERE num_commande = @id)', @annul;

-- Facture validee
EXEC #accepte N'Validation de la facture avec numero',
    N'DECLARE @f INT = (SELECT id_facture FROM dbo.facture WHERE num_commande = @id);
      EXEC dbo.usp_valider_facture @f;',
    N'EXISTS (SELECT 1 FROM dbo.facture
              WHERE num_commande = @id AND statut = ''VALIDEE'' AND num_facture = 1)', @a;
EXEC #refuse N'RG10 : modification d''une facture validee', N'RG10',
    N'UPDATE dbo.facture SET client_nom = N''Autre'' WHERE num_commande = @id;', @a;
EXEC #refuse N'RG10 : suppression d''une facture validee', N'RG10',
    N'DELETE FROM dbo.facture WHERE num_commande = @id;', @a;
EXEC #refuse N'Annulation d''une commande a facture validee', N'RG10',
    N'UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE num_commande = @id;', @a;
EXEC #refuse N'RG12 : client avec commande en cours', N'ck_commande_client',
    N'DELETE FROM dbo.client WHERE id_client = @id;', @cl1;

-- Expedition
EXEC #accepte N'Expedition : sortie du stock physique',
    N'UPDATE dbo.commande SET statut = ''EXPEDIEE'' WHERE num_commande = @id;',
    N'EXISTS (SELECT 1 FROM dbo.produit
              WHERE reference = N''P1'' AND stock_physique = 6 AND stock_reserve = 0)', @a;
EXEC #refuse N'RG6 : annulation d''une commande expediee', N'RG6',
    N'UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE num_commande = @id;', @a;
EXEC #accepte N'Changement de tarif sans effet sur la commande',
    N'UPDATE dbo.produit SET prix_ht = 150 WHERE reference = N''P1'';',
    N'EXISTS (SELECT 1 FROM dbo.v_commande_total WHERE num_commande = @id AND total_ht = 378.00)', @a;

-- Suppressions
EXEC #accepte N'Suppression d''un brouillon et de ses lignes',
    N'DELETE FROM dbo.commande WHERE num_commande = @id;',
    N'NOT EXISTS (SELECT 1 FROM dbo.ligne_commande WHERE num_commande = @id)', @trop;
EXEC #accepte N'Annulation d''un brouillon vide',
    N'UPDATE dbo.commande SET statut = ''ANNULEE'' WHERE num_commande = @id;',
    N'EXISTS (SELECT 1 FROM dbo.commande WHERE num_commande = @id AND statut = ''ANNULEE'')', @vide;
EXEC #refuse N'Client detache a la main', N'RG10',
    N'UPDATE dbo.commande SET id_client = NULL WHERE num_commande = @id;', @a;
EXEC #accepte N'RG12 : client supprime, facture conservee',
    N'DELETE FROM dbo.client WHERE num_client = N''C001'';',
    N'NOT EXISTS (SELECT 1 FROM dbo.client WHERE num_client = N''C001'')
      AND EXISTS (SELECT 1 FROM dbo.commande WHERE num_commande = @id AND id_client IS NULL)
      AND EXISTS (SELECT 1 FROM dbo.facture WHERE num_commande = @id AND client_nom = N''Durand SARL'')', @a;

-- Bilan
SELECT resultat, CAST(test AS NVARCHAR(60)) AS test, CAST(detail AS NVARCHAR(100)) AS detail
FROM #resultat
ORDER BY id;

IF EXISTS (SELECT 1 FROM #resultat WHERE resultat = 'KO')
    THROW 50100, N'Au moins un test est KO.', 1;

PRINT 'Tous les tests sont OK.';
GO
```

Lancement (l'option `-b` arrête sqlcmd à la première erreur) :

```text
sqlcmd -S <serveur> -d <base> -E -b -i 01_creation.sql
sqlcmd -S <serveur> -d <base> -E -b -i 02_tests.sql
```

## 6. Règles que la base ne garantit pas

| Règle ou risque | Où la traiter |
|---|---|
| Une commande en brouillon peut être vide (RG3). | Application : le signaler avant la validation. |
| Le prix, le libellé et la TVA saisis dans la ligne peuvent différer du catalogue. | Service de saisie : les copier depuis `produit`. |
| `stock_reserve` peut être modifié à la main sans commande correspondante. | Droits : interdire l'UPDATE direct de cette colonne. Ajouter un contrôle périodique. |
| La numérotation continue n'est assurée que par `usp_valider_facture`. La base seule garantit l'unicité. | Droits : EXECUTE sur la procédure, pas d'UPDATE sur `facture`. |
| Un administrateur peut désactiver un trigger ou faire un TRUNCATE (RG10). | Droits restreints et audit SQL Server. |
| La référence produit n'est pas copiée dans la ligne : la renommer change la réédition d'une facture. | Archiver le PDF de la facture à sa validation. |
| La remise exceptionnelle de 30 % est refusée (Q1). | Si le métier la confirme : circuit d'approbation et ajout d'un motif, d'un approbateur et d'une contrainte adaptée. |
| Une facture validée ne peut pas être corrigée ni annulée. | Module d'avoirs à concevoir. |
| Les données du client subsistent dans les factures et les sauvegardes (RG12). | Procédure RGPD : information du client, purge à la fin de la durée légale. |
| L'email peut être fictif et le taux de TVA non légal. | Application : email de confirmation et liste de taux tenue par la comptabilité. |
| Le droit de valider, d'expédier ou d'annuler n'est pas contrôlé. | Rôles applicatifs. |

**Deux points pour les développeurs**
- Les connexions doivent garder `QUOTED_IDENTIFIER ON`, sinon les écritures dans `facture` échouent. C'est le réglage par défaut des pilotes courants, mais pas de sqlcmd (option `-I`).
- Avec EF Core 7 ou plus, déclarez les triggers (`HasTrigger`) : la clause OUTPUT générée par défaut est refusée sur ces tables.

**À trancher en priorité avec le métier :** Q1 (plafond de remise), Q3 (suppression du client) et Q7 (annulation après facturation), car ces réponses peuvent modifier le modèle.