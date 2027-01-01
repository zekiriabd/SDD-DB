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
