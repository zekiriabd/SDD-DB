SET NOCOUNT ON;
SET QUOTED_IDENTIFIER ON;
GO
-- Lectures attendues, pour SQL Server, à jouer après le script du schéma. Elles ne modifient rien.
-- Les valeurs des filtres sont des exemples, à remplacer par des paramètres dans l'application.

-- LEC-001 : La fiche complète du produit VIS-0440, avec son fournisseur habituel
SELECT [produit].[reference] AS [reference],
       [produit].[designation] AS [designation],
       [produit].[categorie] AS [categorie],
       [produit].[unite_de_vente] AS [unite_de_vente],
       [produit].[prix_d_achat_ht] AS [prix_d_achat_ht],
       [produit].[prix_de_vente_ht] AS [prix_de_vente_ht],
       [produit].[quantite_en_stock] AS [quantite_en_stock],
       [produit].[seuil_d_alerte] AS [seuil_d_alerte],
       [produit].[taux_de_tva] AS [taux_de_tva],
       [fournisseur].[code_fournisseur] AS [code_fournisseur]
FROM [produit] [produit]
LEFT JOIN [fournisseur] [fournisseur] ON [fournisseur].[id] = [produit].[fournisseur_id]
WHERE ([produit].[reference] = N'VIS-0440' AND DATALENGTH([produit].[reference]) = DATALENGTH(RTRIM([produit].[reference])));

-- LEC-002 : Une commande avec son client et ses lignes, pour la saisie, le bon de livraison et la facture
SELECT [commande].[numero_de_commande] AS [numero_de_commande],
       [commande].[date_de_commande] AS [date_de_commande],
       [commande].[statut_de_la_commande] AS [statut_de_la_commande],
       [commande].[taux_de_remise] AS [taux_de_remise],
       [client].[code_client] AS [code_client],
       [client].[nom_du_client] AS [nom_du_client],
       [client].[adresse_du_client] AS [adresse_du_client],
       [client].[code_postal_du_client] AS [code_postal_du_client],
       [client].[ville_du_client] AS [ville_du_client],
       [commande].[numero_de_bon_de_livraison] AS [numero_de_bon_de_livraison],
       [commande].[date_de_livraison] AS [date_de_livraison],
       [commande].[numero_de_facture] AS [numero_de_facture],
       [commande].[date_de_facture] AS [date_de_facture],
       [commande].[date_d_echeance] AS [date_d_echeance],
       [commande].[nom_facture] AS [nom_facture],
       [commande].[adresse_facturee] AS [adresse_facturee],
       [commande].[code_postal_facture] AS [code_postal_facture],
       [commande].[ville_facturee] AS [ville_facturee],
       [produit].[reference] AS [reference],
       [produit].[designation] AS [designation],
       [ligne_de_commande].[quantite_commandee] AS [quantite_commandee],
       [ligne_de_commande].[prix_de_vente_ht_applique] AS [prix_de_vente_ht_applique],
       [ligne_de_commande].[taux_de_tva_applique] AS [taux_de_tva_applique]
FROM [commande] [commande]
LEFT JOIN [client] [client] ON [client].[id] = [commande].[client_id]
LEFT JOIN [ligne_de_commande] [ligne_de_commande] ON [ligne_de_commande].[commande_id] = [commande].[id]
LEFT JOIN [produit] [produit] ON [produit].[id] = [ligne_de_commande].[produit_id]
WHERE ([commande].[numero_de_commande] = N'CMD-2026-0157' AND DATALENGTH([commande].[numero_de_commande]) = DATALENGTH(RTRIM([commande].[numero_de_commande])))
ORDER BY CASE WHEN [produit].[reference] IS NULL THEN 1 ELSE 0 END, [produit].[reference];

-- LEC-003 : Les produits avec leur stock, leur seuil et leur fournisseur ; l'application garde ceux dont le stock est plus petit que le seuil
SELECT [produit].[reference] AS [reference],
       [produit].[designation] AS [designation],
       [produit].[quantite_en_stock] AS [quantite_en_stock],
       [produit].[seuil_d_alerte] AS [seuil_d_alerte],
       [fournisseur].[nom_du_fournisseur] AS [nom_du_fournisseur]
FROM [produit] [produit]
LEFT JOIN [fournisseur] [fournisseur] ON [fournisseur].[id] = [produit].[fournisseur_id]
ORDER BY [produit].[reference];

-- LEC-004 : Les commandes du client C-0012, avec leur date, leur statut, leurs produits et leurs quantités
SELECT [commande].[numero_de_commande] AS [numero_de_commande],
       [commande].[date_de_commande] AS [date_de_commande],
       [commande].[statut_de_la_commande] AS [statut_de_la_commande],
       [produit].[reference] AS [reference],
       [ligne_de_commande].[quantite_commandee] AS [quantite_commandee]
FROM [commande] [commande]
LEFT JOIN [ligne_de_commande] [ligne_de_commande] ON [ligne_de_commande].[commande_id] = [commande].[id]
LEFT JOIN [produit] [produit] ON [produit].[id] = [ligne_de_commande].[produit_id]
LEFT JOIN [client] [client] ON [client].[id] = [commande].[client_id]
WHERE ([client].[code_client] = N'C-0012' AND DATALENGTH([client].[code_client]) = DATALENGTH(RTRIM([client].[code_client])))
ORDER BY [commande].[numero_de_commande], CASE WHEN [produit].[reference] IS NULL THEN 1 ELSE 0 END, [produit].[reference];

-- LEC-005 : Les bons d'achat en cours, avec leur date, leur fournisseur, leurs produits et leurs quantités
SELECT [bon_d_achat].[numero_de_bon_d_achat] AS [numero_de_bon_d_achat],
       [bon_d_achat].[date_du_bon_d_achat] AS [date_du_bon_d_achat],
       [fournisseur].[nom_du_fournisseur] AS [nom_du_fournisseur],
       [produit].[reference] AS [reference],
       [ligne_d_achat].[quantite_achetee] AS [quantite_achetee]
FROM [bon_d_achat] [bon_d_achat]
LEFT JOIN [fournisseur] [fournisseur] ON [fournisseur].[id] = [bon_d_achat].[fournisseur_id]
LEFT JOIN [ligne_d_achat] [ligne_d_achat] ON [ligne_d_achat].[bon_d_achat_id] = [bon_d_achat].[id]
LEFT JOIN [produit] [produit] ON [produit].[id] = [ligne_d_achat].[produit_id]
WHERE ([bon_d_achat].[etat_du_bon_d_achat] = N'en cours' AND DATALENGTH([bon_d_achat].[etat_du_bon_d_achat]) = DATALENGTH(RTRIM([bon_d_achat].[etat_du_bon_d_achat])))
ORDER BY [bon_d_achat].[numero_de_bon_d_achat], CASE WHEN [produit].[reference] IS NULL THEN 1 ELSE 0 END, [produit].[reference];
