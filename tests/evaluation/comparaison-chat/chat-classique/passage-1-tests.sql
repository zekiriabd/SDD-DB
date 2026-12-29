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
