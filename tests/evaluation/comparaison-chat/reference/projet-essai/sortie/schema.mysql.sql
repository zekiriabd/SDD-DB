-- Script MySQL 8.0.16 et plus, à jouer dans une base vide : mysql ma_base < script.sql
-- UUID : lire avec BIN_TO_UUID(colonne, 1), écrire avec UUID_TO_BIN('…', 1).
SET NAMES utf8mb4 COLLATE utf8mb4_0900_as_cs;
SET SESSION sql_mode = 'ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION';

-- Tables
CREATE TABLE `client` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT 'Clé technique',
    `numero_client` VARCHAR(20) NOT NULL COMMENT 'numero_client',
    `nom` VARCHAR(150) NOT NULL COMMENT 'nom',
    `email` VARCHAR(254) NOT NULL COMMENT 'email',
    `rue` VARCHAR(200) NOT NULL COMMENT 'rue',
    `code_postal` VARCHAR(20) NOT NULL COMMENT 'code_postal',
    `ville` VARCHAR(100) NOT NULL COMMENT 'ville',
    `pays` VARCHAR(60) NOT NULL COMMENT 'pays',
    `archive_le` DATETIME(6) NULL COMMENT 'archive_le',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_client_numero_client` (`numero_client`)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs COMMENT='client';

CREATE TABLE `commande` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT 'Clé technique',
    `numero_commande` VARCHAR(20) NOT NULL COMMENT 'numero_commande',
    `date_commande` DATE NOT NULL COMMENT 'date_commande',
    `statut` VARCHAR(20) NOT NULL DEFAULT 'brouillon' COMMENT 'statut',
    `taux_remise` DECIMAL(5,2) NOT NULL DEFAULT 0 COMMENT 'taux_remise',
    `client_id` BIGINT NOT NULL COMMENT 'Association PASSER',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_commande_numero_commande` (`numero_commande`),
    KEY `ix_commande_client_id` (`client_id`),
    CONSTRAINT `ck_commande_taux_remise` CHECK (`taux_remise` >= 0 AND `taux_remise` <= 20),
    CONSTRAINT `ck_commande_statut` CHECK (`statut` IN ('brouillon', 'validée', 'annulée', 'expédiée'))
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs COMMENT='commande';

CREATE TABLE `facture` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT 'Clé technique',
    `numero_facture` VARCHAR(20) NULL COMMENT 'numero_facture',
    `date_facture` DATE NULL COMMENT 'date_facture',
    `statut` VARCHAR(20) NOT NULL DEFAULT 'brouillon' COMMENT 'statut',
    `nom_client_fige` VARCHAR(150) NULL COMMENT 'nom_client_fige',
    `rue_figee` VARCHAR(200) NULL COMMENT 'rue_figee',
    `code_postal_fige` VARCHAR(20) NULL COMMENT 'code_postal_fige',
    `ville_figee` VARCHAR(100) NULL COMMENT 'ville_figee',
    `pays_fige` VARCHAR(60) NULL COMMENT 'pays_fige',
    `total_ht` DECIMAL(14,2) NULL COMMENT 'total_ht',
    `total_tva` DECIMAL(14,2) NULL COMMENT 'total_tva',
    `total_ttc` DECIMAL(14,2) NULL COMMENT 'total_ttc',
    `commande_id` BIGINT NOT NULL COMMENT 'Association FACTURER',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_facture_commande_id` (`commande_id`),
    UNIQUE KEY `uq_facture_numero_facture` (`numero_facture`),
    CONSTRAINT `ck_facture_statut` CHECK (`statut` IN ('brouillon', 'validée'))
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs COMMENT='facture';

CREATE TABLE `produit` (
    `id` BIGINT NOT NULL AUTO_INCREMENT COMMENT 'Clé technique',
    `reference` VARCHAR(30) NOT NULL COMMENT 'reference',
    `libelle` VARCHAR(200) NOT NULL COMMENT 'libelle',
    `prix_ht` DECIMAL(12,2) NOT NULL COMMENT 'prix_ht',
    `taux_tva` DECIMAL(5,2) NOT NULL COMMENT 'taux_tva',
    `stock_physique` INT NOT NULL DEFAULT 0 COMMENT 'stock_physique',
    `stock_reserve` INT NOT NULL DEFAULT 0 COMMENT 'stock_reserve',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_produit_reference` (`reference`),
    CONSTRAINT `ck_produit_stock_reserve` CHECK (`stock_reserve` >= 0),
    CONSTRAINT `ck_produit_stock_reserve_stock_physique` CHECK (`stock_reserve` <= `stock_physique`)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs COMMENT='produit';

CREATE TABLE `contenir` (
    `commande_id` BIGINT NOT NULL COMMENT 'Association CONTENIR',
    `produit_id` BIGINT NOT NULL COMMENT 'Association CONTENIR',
    `quantite` INT NOT NULL COMMENT 'quantite',
    `libelle_fige` VARCHAR(200) NULL COMMENT 'libelle_fige',
    `prix_ht_fige` DECIMAL(12,2) NULL COMMENT 'prix_ht_fige',
    `taux_tva_fige` DECIMAL(5,2) NULL COMMENT 'taux_tva_fige',
    PRIMARY KEY (`commande_id`, `produit_id`),
    KEY `ix_contenir_produit_id` (`produit_id`),
    CONSTRAINT `ck_contenir_quantite` CHECK (`quantite` > 0)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs COMMENT='Association CONTENIR';

-- Clés étrangères
ALTER TABLE `commande` ADD CONSTRAINT `fk_commande_client_id` FOREIGN KEY (`client_id`) REFERENCES `client` (`id`) ON DELETE RESTRICT;
ALTER TABLE `facture` ADD CONSTRAINT `fk_facture_commande_id` FOREIGN KEY (`commande_id`) REFERENCES `commande` (`id`) ON DELETE RESTRICT;
ALTER TABLE `contenir` ADD CONSTRAINT `fk_contenir_commande_id` FOREIGN KEY (`commande_id`) REFERENCES `commande` (`id`) ON DELETE CASCADE;
ALTER TABLE `contenir` ADD CONSTRAINT `fk_contenir_produit_id` FOREIGN KEY (`produit_id`) REFERENCES `produit` (`id`) ON DELETE RESTRICT;

-- Règles
DELIMITER $$
CREATE TRIGGER `tr_commande_statut_ins` BEFORE INSERT ON `commande` FOR EACH ROW
BEGIN
    IF (NEW.`statut` IN ('brouillon')) IS NOT TRUE THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'commande : valeur initiale de statut interdite (RG-005, RG-006, Q-010, Q-011)';
    END IF;
END$$

CREATE TRIGGER `tr_commande_statut_upd` BEFORE UPDATE ON `commande` FOR EACH ROW
BEGIN
    IF NOT (NEW.`statut` <=> OLD.`statut`) AND ((OLD.`statut` = 'brouillon' AND NEW.`statut` = 'validée') OR (OLD.`statut` = 'brouillon' AND NEW.`statut` = 'annulée') OR (OLD.`statut` = 'validée' AND NEW.`statut` = 'expédiée') OR (OLD.`statut` = 'validée' AND NEW.`statut` = 'annulée')) IS NOT TRUE THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'commande : changement de statut interdit (RG-005, RG-006, Q-010, Q-011)';
    END IF;
    IF NOT (NEW.`statut` <=> OLD.`statut`) AND NEW.`statut` = 'annulée' AND EXISTS (SELECT 1 FROM `facture` AS lie WHERE ((lie.`commande_id` = NEW.`id`)) AND lie.`statut` IN ('validée') FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'commande : passage à « annulée » interdit par facture (RG-005, RG-006, Q-010, Q-011)';
    END IF;
END$$

CREATE TRIGGER `tr_commande_verrou_1_upd` BEFORE UPDATE ON `commande` FOR EACH ROW
BEGIN
    IF NOT (NEW.`id` <=> OLD.`id`
        AND CAST(NEW.`numero_commande` AS BINARY) <=> CAST(OLD.`numero_commande` AS BINARY)
        AND NEW.`date_commande` <=> OLD.`date_commande`
        AND NEW.`taux_remise` <=> OLD.`taux_remise`
        AND NEW.`client_id` <=> OLD.`client_id`)
        AND OLD.`statut` IN ('validée', 'expédiée', 'annulée') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'commande : modification verrouillée par statut (Q-019)';
    END IF;
END$$

CREATE TRIGGER `tr_commande_verrou_1_del` BEFORE DELETE ON `commande` FOR EACH ROW
BEGIN
    IF OLD.`statut` IN ('validée', 'expédiée', 'annulée') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'commande : suppression verrouillée par statut (Q-019)';
    END IF;
END$$

CREATE TRIGGER `tr_facture_verrou_1_upd` BEFORE UPDATE ON `facture` FOR EACH ROW
BEGIN
    IF NOT (NEW.`id` <=> OLD.`id`
        AND CAST(NEW.`numero_facture` AS BINARY) <=> CAST(OLD.`numero_facture` AS BINARY)
        AND NEW.`date_facture` <=> OLD.`date_facture`
        AND CAST(NEW.`statut` AS BINARY) <=> CAST(OLD.`statut` AS BINARY)
        AND CAST(NEW.`nom_client_fige` AS BINARY) <=> CAST(OLD.`nom_client_fige` AS BINARY)
        AND CAST(NEW.`rue_figee` AS BINARY) <=> CAST(OLD.`rue_figee` AS BINARY)
        AND CAST(NEW.`code_postal_fige` AS BINARY) <=> CAST(OLD.`code_postal_fige` AS BINARY)
        AND CAST(NEW.`ville_figee` AS BINARY) <=> CAST(OLD.`ville_figee` AS BINARY)
        AND CAST(NEW.`pays_fige` AS BINARY) <=> CAST(OLD.`pays_fige` AS BINARY)
        AND NEW.`total_ht` <=> OLD.`total_ht`
        AND NEW.`total_tva` <=> OLD.`total_tva`
        AND NEW.`total_ttc` <=> OLD.`total_ttc`
        AND NEW.`commande_id` <=> OLD.`commande_id`)
        AND OLD.`statut` IN ('validée') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'facture : modification verrouillée par statut (RG-010)';
    END IF;
END$$

CREATE TRIGGER `tr_facture_verrou_1_del` BEFORE DELETE ON `facture` FOR EACH ROW
BEGIN
    IF OLD.`statut` IN ('validée') THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'facture : suppression verrouillée par statut (RG-010)';
    END IF;
END$$

CREATE TRIGGER `tr_contenir_verrou_1_ins` BEFORE INSERT ON `contenir` FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM `commande` AS lie WHERE ((lie.`id` = NEW.`commande_id`)) AND lie.`statut` IN ('validée', 'expédiée', 'annulée') FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'contenir : ajout verrouillé par commande (Q-019)';
    END IF;
END$$

CREATE TRIGGER `tr_contenir_verrou_1_upd` BEFORE UPDATE ON `contenir` FOR EACH ROW
BEGIN
    IF NOT (NEW.`commande_id` <=> OLD.`commande_id`
        AND NEW.`produit_id` <=> OLD.`produit_id`
        AND NEW.`quantite` <=> OLD.`quantite`
        AND CAST(NEW.`libelle_fige` AS BINARY) <=> CAST(OLD.`libelle_fige` AS BINARY)
        AND NEW.`prix_ht_fige` <=> OLD.`prix_ht_fige`
        AND NEW.`taux_tva_fige` <=> OLD.`taux_tva_fige`)
        AND EXISTS (SELECT 1 FROM `commande` AS lie WHERE ((lie.`id` = OLD.`commande_id`) OR (lie.`id` = NEW.`commande_id`)) AND lie.`statut` IN ('validée', 'expédiée', 'annulée') FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'contenir : modification verrouillée par commande (Q-019)';
    END IF;
END$$

CREATE TRIGGER `tr_contenir_verrou_1_del` BEFORE DELETE ON `contenir` FOR EACH ROW
BEGIN
    IF EXISTS (SELECT 1 FROM `commande` AS lie WHERE ((lie.`id` = OLD.`commande_id`)) AND lie.`statut` IN ('validée', 'expédiée', 'annulée') FOR SHARE) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'contenir : suppression verrouillée par commande (Q-019)';
    END IF;
END$$

DELIMITER ;
