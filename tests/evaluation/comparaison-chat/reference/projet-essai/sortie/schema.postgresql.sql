-- Schéma PostgreSQL (14 et plus). Tout est créé, ou rien : le script tient dans une transaction.
-- Les dates-heures sont sans fuseau : l'application les écrit toujours dans le même fuseau, de préférence UTC.

SET client_encoding = 'UTF8';
BEGIN;

CREATE TABLE "client" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "numero_client" character varying(20) NOT NULL,
    "nom" character varying(150) NOT NULL,
    "email" character varying(254) NOT NULL,
    "rue" character varying(200) NOT NULL,
    "code_postal" character varying(20) NOT NULL,
    "ville" character varying(100) NOT NULL,
    "pays" character varying(60) NOT NULL,
    "archive_le" timestamp without time zone,
    CONSTRAINT "pk_client" PRIMARY KEY ("id"),
    CONSTRAINT "uq_client_numero_client" UNIQUE ("numero_client")
);
COMMENT ON TABLE "client" IS 'client';
COMMENT ON COLUMN "client"."id" IS 'Clé technique';
COMMENT ON COLUMN "client"."numero_client" IS 'numero_client';
COMMENT ON COLUMN "client"."nom" IS 'nom';
COMMENT ON COLUMN "client"."email" IS 'email';
COMMENT ON COLUMN "client"."rue" IS 'rue';
COMMENT ON COLUMN "client"."code_postal" IS 'code_postal';
COMMENT ON COLUMN "client"."ville" IS 'ville';
COMMENT ON COLUMN "client"."pays" IS 'pays';
COMMENT ON COLUMN "client"."archive_le" IS 'archive_le';

CREATE TABLE "commande" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "numero_commande" character varying(20) NOT NULL,
    "date_commande" date NOT NULL,
    "statut" character varying(20) NOT NULL DEFAULT 'brouillon',
    "taux_remise" numeric(5,2) NOT NULL DEFAULT 0,
    "client_id" bigint NOT NULL,
    CONSTRAINT "pk_commande" PRIMARY KEY ("id"),
    CONSTRAINT "uq_commande_numero_commande" UNIQUE ("numero_commande"),
    CONSTRAINT "ck_commande_taux_remise" CHECK ("taux_remise" >= 0 AND "taux_remise" <= 20),
    CONSTRAINT "ck_commande_statut" CHECK ("statut" IN ('brouillon', 'validée', 'annulée', 'expédiée'))
);
CREATE INDEX "ix_commande_client_id" ON "commande" ("client_id");
COMMENT ON TABLE "commande" IS 'commande';
COMMENT ON COLUMN "commande"."id" IS 'Clé technique';
COMMENT ON COLUMN "commande"."numero_commande" IS 'numero_commande';
COMMENT ON COLUMN "commande"."date_commande" IS 'date_commande';
COMMENT ON COLUMN "commande"."statut" IS 'statut';
COMMENT ON COLUMN "commande"."taux_remise" IS 'taux_remise';
COMMENT ON COLUMN "commande"."client_id" IS 'Association PASSER';

CREATE TABLE "facture" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "numero_facture" character varying(20),
    "date_facture" date,
    "statut" character varying(20) NOT NULL DEFAULT 'brouillon',
    "nom_client_fige" character varying(150),
    "rue_figee" character varying(200),
    "code_postal_fige" character varying(20),
    "ville_figee" character varying(100),
    "pays_fige" character varying(60),
    "total_ht" numeric(14,2),
    "total_tva" numeric(14,2),
    "total_ttc" numeric(14,2),
    "commande_id" bigint NOT NULL,
    CONSTRAINT "pk_facture" PRIMARY KEY ("id"),
    CONSTRAINT "uq_facture_commande_id" UNIQUE ("commande_id"),
    CONSTRAINT "uq_facture_numero_facture" UNIQUE ("numero_facture"),
    CONSTRAINT "ck_facture_statut" CHECK ("statut" IN ('brouillon', 'validée'))
);
COMMENT ON TABLE "facture" IS 'facture';
COMMENT ON COLUMN "facture"."id" IS 'Clé technique';
COMMENT ON COLUMN "facture"."numero_facture" IS 'numero_facture';
COMMENT ON COLUMN "facture"."date_facture" IS 'date_facture';
COMMENT ON COLUMN "facture"."statut" IS 'statut';
COMMENT ON COLUMN "facture"."nom_client_fige" IS 'nom_client_fige';
COMMENT ON COLUMN "facture"."rue_figee" IS 'rue_figee';
COMMENT ON COLUMN "facture"."code_postal_fige" IS 'code_postal_fige';
COMMENT ON COLUMN "facture"."ville_figee" IS 'ville_figee';
COMMENT ON COLUMN "facture"."pays_fige" IS 'pays_fige';
COMMENT ON COLUMN "facture"."total_ht" IS 'total_ht';
COMMENT ON COLUMN "facture"."total_tva" IS 'total_tva';
COMMENT ON COLUMN "facture"."total_ttc" IS 'total_ttc';
COMMENT ON COLUMN "facture"."commande_id" IS 'Association FACTURER';

CREATE TABLE "produit" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "reference" character varying(30) NOT NULL,
    "libelle" character varying(200) NOT NULL,
    "prix_ht" numeric(12,2) NOT NULL,
    "taux_tva" numeric(5,2) NOT NULL,
    "stock_physique" integer NOT NULL DEFAULT 0,
    "stock_reserve" integer NOT NULL DEFAULT 0,
    CONSTRAINT "pk_produit" PRIMARY KEY ("id"),
    CONSTRAINT "uq_produit_reference" UNIQUE ("reference"),
    CONSTRAINT "ck_produit_stock_reserve" CHECK ("stock_reserve" >= 0),
    CONSTRAINT "ck_produit_stock_reserve_stock_physique" CHECK ("stock_reserve" <= "stock_physique")
);
COMMENT ON TABLE "produit" IS 'produit';
COMMENT ON COLUMN "produit"."id" IS 'Clé technique';
COMMENT ON COLUMN "produit"."reference" IS 'reference';
COMMENT ON COLUMN "produit"."libelle" IS 'libelle';
COMMENT ON COLUMN "produit"."prix_ht" IS 'prix_ht';
COMMENT ON COLUMN "produit"."taux_tva" IS 'taux_tva';
COMMENT ON COLUMN "produit"."stock_physique" IS 'stock_physique';
COMMENT ON COLUMN "produit"."stock_reserve" IS 'stock_reserve';

CREATE TABLE "contenir" (
    "commande_id" bigint NOT NULL,
    "produit_id" bigint NOT NULL,
    "quantite" integer NOT NULL,
    "libelle_fige" character varying(200),
    "prix_ht_fige" numeric(12,2),
    "taux_tva_fige" numeric(5,2),
    CONSTRAINT "pk_contenir" PRIMARY KEY ("commande_id", "produit_id"),
    CONSTRAINT "ck_contenir_quantite" CHECK ("quantite" > 0)
);
CREATE INDEX "ix_contenir_produit_id" ON "contenir" ("produit_id");
COMMENT ON TABLE "contenir" IS 'Association CONTENIR';
COMMENT ON COLUMN "contenir"."commande_id" IS 'Association CONTENIR';
COMMENT ON COLUMN "contenir"."produit_id" IS 'Association CONTENIR';
COMMENT ON COLUMN "contenir"."quantite" IS 'quantite';
COMMENT ON COLUMN "contenir"."libelle_fige" IS 'libelle_fige';
COMMENT ON COLUMN "contenir"."prix_ht_fige" IS 'prix_ht_fige';
COMMENT ON COLUMN "contenir"."taux_tva_fige" IS 'taux_tva_fige';

ALTER TABLE "commande" ADD CONSTRAINT "fk_commande_client_id" FOREIGN KEY ("client_id")
    REFERENCES "client" ("id") ON DELETE NO ACTION;

ALTER TABLE "facture" ADD CONSTRAINT "fk_facture_commande_id" FOREIGN KEY ("commande_id")
    REFERENCES "commande" ("id") ON DELETE NO ACTION;

ALTER TABLE "contenir" ADD CONSTRAINT "fk_contenir_commande_id" FOREIGN KEY ("commande_id")
    REFERENCES "commande" ("id") ON DELETE CASCADE;

ALTER TABLE "contenir" ADD CONSTRAINT "fk_contenir_produit_id" FOREIGN KEY ("produit_id")
    REFERENCES "produit" ("id") ON DELETE NO ACTION;

CREATE FUNCTION "tr_commande_statut"() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $sddm$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF (NEW."statut" IN ('brouillon')) IS NOT TRUE THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'commande', CONSTRAINT = 'tr_commande_statut',
                MESSAGE = 'commande : statut ne peut pas commencer à « ' || coalesce(NEW."statut"::text, 'NULL') || ' » (RG-005, RG-006, Q-010, Q-011)';
        END IF;
    ELSIF NEW."statut" IS DISTINCT FROM OLD."statut" THEN
        IF ((OLD."statut" = 'brouillon' AND NEW."statut" = 'validée') OR (OLD."statut" = 'brouillon' AND NEW."statut" = 'annulée') OR (OLD."statut" = 'validée' AND NEW."statut" = 'expédiée') OR (OLD."statut" = 'validée' AND NEW."statut" = 'annulée')) IS NOT TRUE THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'commande', CONSTRAINT = 'tr_commande_statut',
                MESSAGE = 'commande : statut ne peut pas passer de « ' || coalesce(OLD."statut"::text, 'NULL') || ' » à « ' || coalesce(NEW."statut"::text, 'NULL') || ' » (RG-005, RG-006, Q-010, Q-011)';
        END IF;
        IF NEW."statut" = 'annulée' THEN
            PERFORM 1 FROM "facture" AS lie WHERE lie."commande_id" = NEW."id" FOR SHARE;
            IF EXISTS (SELECT 1 FROM "facture" AS lie WHERE lie."commande_id" = NEW."id" AND lie."statut" IN ('validée')) THEN
                RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'commande', CONSTRAINT = 'tr_commande_statut',
                    MESSAGE = 'commande : statut ne peut pas passer à « annulée », facture.statut l''interdit (RG-005, RG-006, Q-010, Q-011)';
            END IF;
        END IF;
    END IF;
    RETURN NULL;
END;
$sddm$;
CREATE TRIGGER "tr_commande_statut" AFTER INSERT OR UPDATE ON "commande"
    FOR EACH ROW EXECUTE FUNCTION "tr_commande_statut"();

CREATE FUNCTION "tr_commande_verrou_1"() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $sddm$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF ROW(OLD."id", OLD."numero_commande", OLD."date_commande", OLD."taux_remise", OLD."client_id")
            IS NOT DISTINCT FROM ROW(NEW."id", NEW."numero_commande", NEW."date_commande", NEW."taux_remise", NEW."client_id") THEN
            RETURN NULL;
        END IF;
    END IF;
    IF OLD."statut" IN ('validée', 'expédiée', 'annulée') THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'commande', CONSTRAINT = 'tr_commande_verrou_1',
            MESSAGE = 'commande : ligne verrouillée par statut, ni modification ni suppression (Q-019)';
    END IF;
    RETURN NULL;
END;
$sddm$;
CREATE TRIGGER "tr_commande_verrou_1" AFTER UPDATE OR DELETE ON "commande"
    FOR EACH ROW EXECUTE FUNCTION "tr_commande_verrou_1"();

CREATE FUNCTION "tr_facture_verrou_1"() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $sddm$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF ROW(OLD."id", OLD."numero_facture", OLD."date_facture", OLD."statut", OLD."nom_client_fige", OLD."rue_figee", OLD."code_postal_fige", OLD."ville_figee", OLD."pays_fige", OLD."total_ht", OLD."total_tva", OLD."total_ttc", OLD."commande_id")
            IS NOT DISTINCT FROM ROW(NEW."id", NEW."numero_facture", NEW."date_facture", NEW."statut", NEW."nom_client_fige", NEW."rue_figee", NEW."code_postal_fige", NEW."ville_figee", NEW."pays_fige", NEW."total_ht", NEW."total_tva", NEW."total_ttc", NEW."commande_id") THEN
            RETURN NULL;
        END IF;
    END IF;
    IF OLD."statut" IN ('validée') THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'facture', CONSTRAINT = 'tr_facture_verrou_1',
            MESSAGE = 'facture : ligne verrouillée par statut, ni modification ni suppression (RG-010)';
    END IF;
    RETURN NULL;
END;
$sddm$;
CREATE TRIGGER "tr_facture_verrou_1" AFTER UPDATE OR DELETE ON "facture"
    FOR EACH ROW EXECUTE FUNCTION "tr_facture_verrou_1"();

CREATE FUNCTION "tr_contenir_verrou_1"() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $sddm$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF ROW(OLD."commande_id", OLD."produit_id", OLD."quantite", OLD."libelle_fige", OLD."prix_ht_fige", OLD."taux_tva_fige")
            IS NOT DISTINCT FROM ROW(NEW."commande_id", NEW."produit_id", NEW."quantite", NEW."libelle_fige", NEW."prix_ht_fige", NEW."taux_tva_fige") THEN
            RETURN NULL;
        END IF;
    END IF;
    IF TG_OP <> 'INSERT' THEN
        PERFORM 1 FROM "commande" AS lie WHERE lie."id" = OLD."commande_id" FOR SHARE;
        IF EXISTS (SELECT 1 FROM "commande" AS lie WHERE lie."id" = OLD."commande_id" AND lie."statut" IN ('validée', 'expédiée', 'annulée')) THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'contenir', CONSTRAINT = 'tr_contenir_verrou_1',
                MESSAGE = 'contenir : ligne verrouillée par commande.statut (Q-019)';
        END IF;
    END IF;
    IF TG_OP <> 'DELETE' THEN
        PERFORM 1 FROM "commande" AS lie WHERE lie."id" = NEW."commande_id" FOR SHARE;
        IF EXISTS (SELECT 1 FROM "commande" AS lie WHERE lie."id" = NEW."commande_id" AND lie."statut" IN ('validée', 'expédiée', 'annulée')) THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'contenir', CONSTRAINT = 'tr_contenir_verrou_1',
                MESSAGE = 'contenir : ligne verrouillée par commande.statut (Q-019)';
        END IF;
    END IF;
    RETURN NULL;
END;
$sddm$;
CREATE TRIGGER "tr_contenir_verrou_1" AFTER INSERT OR UPDATE OR DELETE ON "contenir"
    FOR EACH ROW EXECUTE FUNCTION "tr_contenir_verrou_1"();

COMMIT;
