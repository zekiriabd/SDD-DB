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
