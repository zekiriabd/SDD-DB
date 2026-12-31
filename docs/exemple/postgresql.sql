-- Schéma PostgreSQL (14 et plus). Tout est créé, ou rien : le script tient dans une transaction.

SET client_encoding = 'UTF8';
BEGIN;

CREATE TABLE "adherent" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "numero" character varying(10) NOT NULL,
    "nom" character varying(100) NOT NULL,
    "adresse_mail" character varying(254) NOT NULL,
    CONSTRAINT "pk_adherent" PRIMARY KEY ("id"),
    CONSTRAINT "uq_adherent_numero" UNIQUE ("numero"),
    CONSTRAINT "uq_adherent_adresse_mail" UNIQUE ("adresse_mail")
);
COMMENT ON TABLE "adherent" IS 'Personne inscrite à la bibliothèque';
COMMENT ON COLUMN "adherent"."id" IS 'Clé technique';
COMMENT ON COLUMN "adherent"."numero" IS 'Numéro de l''adhérent';
COMMENT ON COLUMN "adherent"."nom" IS 'Nom de l''adhérent';
COMMENT ON COLUMN "adherent"."adresse_mail" IS 'Adresse mail de l''adhérent';

CREATE TABLE "livre" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "isbn" character varying(13) NOT NULL,
    "titre" character varying(200) NOT NULL,
    "auteur" character varying(150) NOT NULL,
    CONSTRAINT "pk_livre" PRIMARY KEY ("id"),
    CONSTRAINT "uq_livre_isbn" UNIQUE ("isbn")
);
COMMENT ON TABLE "livre" IS 'Ouvrage au catalogue';
COMMENT ON COLUMN "livre"."id" IS 'Clé technique';
COMMENT ON COLUMN "livre"."isbn" IS 'Numéro international du livre';
COMMENT ON COLUMN "livre"."titre" IS 'Titre du livre';
COMMENT ON COLUMN "livre"."auteur" IS 'Auteur du livre';

CREATE TABLE "exemplaire" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "code_barres" character varying(20) NOT NULL,
    "etat" character varying(10) NOT NULL,
    "livre_id" bigint NOT NULL,
    CONSTRAINT "pk_exemplaire" PRIMARY KEY ("id"),
    CONSTRAINT "uq_exemplaire_code_barres" UNIQUE ("code_barres"),
    CONSTRAINT "ck_exemplaire_etat" CHECK ("etat" IN ('bon', 'abîmé', 'retiré'))
);
CREATE INDEX "ix_exemplaire_livre_id" ON "exemplaire" ("livre_id");
COMMENT ON TABLE "exemplaire" IS 'Copie d''un livre';
COMMENT ON COLUMN "exemplaire"."id" IS 'Clé technique';
COMMENT ON COLUMN "exemplaire"."code_barres" IS 'Code collé sur l''exemplaire';
COMMENT ON COLUMN "exemplaire"."etat" IS 'État de l''exemplaire';
COMMENT ON COLUMN "exemplaire"."livre_id" IS 'Association POSSEDER';

CREATE TABLE "emprunt" (
    "id" bigint NOT NULL GENERATED ALWAYS AS IDENTITY,
    "date_emprunt" date NOT NULL,
    "date_retour_prevue" date NOT NULL,
    "date_retour" date,
    "adherent_id" bigint NOT NULL,
    "exemplaire_id" bigint NOT NULL,
    CONSTRAINT "pk_emprunt" PRIMARY KEY ("id"),
    CONSTRAINT "ck_emprunt_date_retour_prevue_date_emprunt" CHECK ("date_retour_prevue" > "date_emprunt")
);
CREATE UNIQUE INDEX "uq_emprunt_exemplaire_id" ON "emprunt" ("exemplaire_id") WHERE "date_retour" IS NULL;
CREATE INDEX "ix_emprunt_adherent_id" ON "emprunt" ("adherent_id");
CREATE INDEX "ix_emprunt_exemplaire_id" ON "emprunt" ("exemplaire_id");
COMMENT ON TABLE "emprunt" IS 'Prêt d''un exemplaire à un adhérent';
COMMENT ON COLUMN "emprunt"."id" IS 'Clé technique';
COMMENT ON COLUMN "emprunt"."date_emprunt" IS 'Jour du prêt';
COMMENT ON COLUMN "emprunt"."date_retour_prevue" IS 'Dernier jour pour rendre l''exemplaire';
COMMENT ON COLUMN "emprunt"."date_retour" IS 'Jour où l''exemplaire est rendu, vide tant que le prêt est en cours';
COMMENT ON COLUMN "emprunt"."adherent_id" IS 'Association EMPRUNTER';
COMMENT ON COLUMN "emprunt"."exemplaire_id" IS 'Association CONCERNER';

ALTER TABLE "exemplaire" ADD CONSTRAINT "fk_exemplaire_livre_id" FOREIGN KEY ("livre_id")
    REFERENCES "livre" ("id") ON DELETE NO ACTION;

ALTER TABLE "emprunt" ADD CONSTRAINT "fk_emprunt_adherent_id" FOREIGN KEY ("adherent_id")
    REFERENCES "adherent" ("id") ON DELETE NO ACTION;

ALTER TABLE "emprunt" ADD CONSTRAINT "fk_emprunt_exemplaire_id" FOREIGN KEY ("exemplaire_id")
    REFERENCES "exemplaire" ("id") ON DELETE NO ACTION;

CREATE FUNCTION "tr_emprunt_maximum_adherent_id"() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS $sddm$
BEGIN
    IF NEW."adherent_id" IS NOT NULL AND NEW."date_retour" IS NULL
        AND (TG_OP = 'INSERT' OR (OLD."adherent_id" = NEW."adherent_id" AND OLD."date_retour" IS NULL) IS NOT TRUE) THEN
        PERFORM 1 FROM "adherent" WHERE "id" = NEW."adherent_id" FOR NO KEY UPDATE;
        IF (SELECT count(*) FROM "emprunt" AS x WHERE x."adherent_id" = NEW."adherent_id" AND x."date_retour" IS NULL) > 5 THEN
            RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = 'emprunt', CONSTRAINT = 'tr_emprunt_maximum_adherent_id',
                MESSAGE = 'emprunt : au plus 5 lignes par adherent_id (RG-005)';
        END IF;
    END IF;
    RETURN NULL;
END;
$sddm$;
CREATE TRIGGER "tr_emprunt_maximum_adherent_id" AFTER INSERT OR UPDATE ON "emprunt"
    FOR EACH ROW EXECUTE FUNCTION "tr_emprunt_maximum_adherent_id"();

COMMIT;
