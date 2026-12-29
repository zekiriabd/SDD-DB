"""Ce qui est propre à PostgreSQL : triggers sur plusieurs lignes, NULL, cascade, concurrence, client psql."""
import json
import subprocess
import threading
from pathlib import Path

import pytest

from moteur import mld
from moteur.dialectes import postgresql as pg
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

EXEMPLE = Path(__file__).parents[1] / "exemple"
REFUS_LIGNE, REFUS_STATUT = "contenir : ligne verrouillée", "pret : statut ne peut pas"


@pytest.fixture(scope="module")
def mpd():
    lire = lambda n: json.loads((EXEMPLE / f"{n}.json").read_text(encoding="utf-8"))  # noqa: E731
    return mld.construire(lire("dictionnaire"), lire("regles"), lire("mcd"), lire("decisions"))


@pytest.fixture
def vide():
    contexte = pg.base_jetable()
    try:
        b = contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    try:
        yield b
    finally:
        contexte.__exit__(None, None, None)


# Trois prêts d'une ligne chacun : P1 et P2 en brouillon, P3 validé.
DONNEES = """
INSERT INTO adherent (numero, nom) VALUES ('A1', 'L''Été');
INSERT INTO livre (isbn, titre, prix) VALUES ('I1', 'Un', 1), ('I2', 'Deux', 2);
INSERT INTO pret (reference, date_pret, adherent_id) SELECT 'P' || n, '2026-01-15', a.id FROM adherent a, generate_series(1, 3) n;
INSERT INTO contenir SELECT p.id, l.id, 1 FROM pret p, livre l WHERE l.isbn = 'I1';
UPDATE pret SET statut = 'validé' WHERE reference = 'P3';
"""


@pytest.fixture
def base(vide, mpd):
    assert vide.executer(pg.generer(mpd)) == []
    assert vide.executer(DONNEES) == []
    return vide


def refuse(base, message, *sql):
    r = base.jouer(list(sql))
    assert r is not None, "devait être refusé"
    assert r[0] == len(sql) - 1 and message in r[1], r


# --- une instruction, plusieurs lignes : une seule ligne fautive suffit --------
@pytest.mark.parametrize("sql", [
    "INSERT INTO pret (reference, date_pret, statut, adherent_id) SELECT x, '2026-01-01', s, a.id "
    "FROM adherent a, (VALUES ('X1', 'brouillon'), ('X2', 'validé')) v(x, s)",
    "UPDATE pret SET statut = CASE reference WHEN 'P1' THEN 'validé' ELSE 'rendu' END WHERE reference IN ('P1', 'P2')",
])
def test_transition_plusieurs_lignes(base, sql):
    refuse(base, REFUS_STATUT, sql)


def test_transition_plusieurs_lignes_valides(base):
    assert base.jouer(["UPDATE pret SET statut = 'annulé'"]) is None


def test_passage_interdit_plusieurs_lignes(base):
    refuse(base, "recu.statut l'interdit",
           "INSERT INTO recu (statut, montant, pret_id) SELECT 'validé', 1, id FROM pret WHERE reference = 'P2'",
           "UPDATE pret SET statut = 'annulé' WHERE reference IN ('P1', 'P2')")


@pytest.mark.parametrize("sql", ["UPDATE pret SET remise = 5", "DELETE FROM pret"])
def test_verrou_direct_plusieurs_lignes(base, sql):
    refuse(base, "pret : ligne verrouillée", "DELETE FROM contenir WHERE pret_id IN (SELECT id FROM pret WHERE statut = 'brouillon')", sql)


@pytest.mark.parametrize("sql", [
    "INSERT INTO contenir SELECT p.id, l.id, 1 FROM pret p, livre l WHERE l.isbn = 'I2'",
    "UPDATE contenir SET quantite = 2",
    "DELETE FROM contenir",
])
def test_verrou_lie_plusieurs_lignes(base, sql):
    refuse(base, REFUS_LIGNE, sql)
    assert base.jouer(["UPDATE pret SET reference = reference", "DELETE FROM contenir c USING pret p WHERE p.id = c.pret_id AND p.statut = 'brouillon'"]) is None


@pytest.mark.parametrize("de, vers", [("P1", "P3"), ("P3", "P1")], ids=["vers", "depuis"])
def test_ligne_deplacee(base, de, vers):
    # Vers un autre livre : la clé primaire ne doit pas refuser à la place du trigger.
    refuse(base, REFUS_LIGNE,
           f"UPDATE contenir SET pret_id = (SELECT id FROM pret WHERE reference = '{vers}'), "
           f"livre_id = (SELECT id FROM livre WHERE isbn = 'I2') "
           f"WHERE pret_id = (SELECT id FROM pret WHERE reference = '{de}')")


# --- NULL et valeurs identiques -----------------------------------------------
RECU = "INSERT INTO recu (statut, numero, montant, pret_id) SELECT 'validé', {}, 1, id FROM pret WHERE reference = 'P1'"


@pytest.mark.parametrize("avant, apres", [("NULL", "'N1'"), ("'N1'", "NULL")])
def test_null_est_une_modification(base, avant, apres):
    refuse(base, "recu : ligne verrouillée", RECU.format(avant), f"UPDATE recu SET numero = {apres}")


@pytest.mark.parametrize("valeur", ["NULL", "'N1'"])
def test_reecriture_a_l_identique(base, valeur):
    assert base.jouer([RECU.format(valeur), f"UPDATE recu SET numero = {valeur}, montant = 1.00, valide_le = NULL",
                       "UPDATE contenir SET quantite = quantite"]) is None


def test_statut_null_refuse_si_colonne_facultative(vide, mpd):
    m = json.loads(json.dumps(mpd))
    c = next(c for t in m["tables"] if t["nom"] == "pret" for c in t["colonnes"] if c["nom"] == "statut")
    c["nullable"] = True
    assert vide.executer(pg.generer(m)) == [] and vide.executer(DONNEES) == []
    refuse(vide, REFUS_STATUT, "UPDATE pret SET statut = NULL WHERE reference = 'P1'")
    refuse(vide, REFUS_STATUT, "INSERT INTO pret (reference, date_pret, statut, adherent_id) SELECT 'X', '2026-01-01', NULL, id FROM adherent")


# --- cascade ------------------------------------------------------------------
def test_cascade_plusieurs_parents(base):
    controle = "DO $$ BEGIN IF (SELECT count(*) FROM contenir) <> 1 THEN RAISE 'cascade incomplète'; END IF; END $$"
    assert base.jouer(["DELETE FROM pret WHERE statut = 'brouillon'", controle]) is None


def test_cascade_depuis_un_parent_supprimable_malgre_le_verrou_des_lignes(vide, mpd):
    """Sans verrou propre, le prêt validé se supprime : celui de ses lignes ne doit pas l'empêcher."""
    m = json.loads(json.dumps(mpd))
    next(t for t in m["tables"] if t["nom"] == "pret")["verrous"] = []
    assert vide.executer(pg.generer(m)) == [] and vide.executer(DONNEES) == []
    refuse(vide, REFUS_LIGNE, "DELETE FROM contenir")
    assert vide.jouer(["DELETE FROM pret"]) is None


# --- concurrence --------------------------------------------------------------
def test_ligne_ajoutee_pendant_la_validation(base):
    """Sans verrou sur le prêt, la ligne entrerait dans un prêt en cours de validation."""
    import psycopg2
    a, b = psycopg2.connect(**base.acces), psycopg2.connect(**base.acces)
    resultat = []

    def ajouter():
        try:
            b.cursor().execute("INSERT INTO contenir SELECT p.id, l.id, 1 FROM pret p, livre l "
                               "WHERE p.reference = 'P1' AND l.isbn = 'I2'")
            resultat.append("accepté")
        except psycopg2.Error as exc:
            resultat.append(str(exc))
    try:
        a.cursor().execute("UPDATE pret SET statut = 'validé' WHERE reference = 'P1'")
        fil = threading.Thread(target=ajouter)
        fil.start()
        fil.join(0.5)
        assert fil.is_alive(), f"l'ajout devait attendre : {resultat}"
        a.commit()
        fil.join(10)
        assert REFUS_LIGNE in resultat[0]
    finally:
        a.close()
        b.close()


# --- autres -------------------------------------------------------------------
def test_upsert_juge_sur_ce_qu_il_fait(base):
    """La ligne proposée est interdite à l'insertion, mais seule la modification a lieu."""
    assert base.jouer(["INSERT INTO pret (reference, date_pret, statut, adherent_id) SELECT 'P1', '2026-01-15', 'validé', id "
                       "FROM adherent ON CONFLICT (reference) DO UPDATE SET statut = excluded.statut"]) is None


def test_triggers_independants_du_schema_courant(base):
    refuse(base, REFUS_LIGNE, "SET LOCAL search_path = pg_catalog", "UPDATE public.contenir SET quantite = 2")


def test_uuid_v7_ordonne(base):
    controle = ("DO $$ DECLARE a uuid := sddm_uuid_v7(); b uuid; BEGIN PERFORM pg_sleep(0.005); b := sddm_uuid_v7(); "
                "IF a >= b OR a::text !~ '^.{14}7.{4}[89ab]' "
                "OR abs(extract(epoch FROM uuid_extract_timestamp(a) - clock_timestamp())) > 5 "
                "THEN RAISE 'uuid incorrect : % %', a, b; END IF; END $$")
    assert base.jouer([controle]) is None


def test_noms_et_textes_difficiles(vide):
    """Tous les types et défauts, références croisées, guillemets, % et $ dans les noms et les règles."""
    def col(nom, base="texte", nullable=True, defaut=None, **t):
        return {"nom": nom, "origine": None, "nullable": nullable, "auto": False, "defaut": defaut, "commentaire": "l'été $sddm$ ; -- /*",
                "type": {"base": base, "longueur": 20 if base == "texte" else None, "precision": None, "echelle": None, **t}}

    def table(nom, autre, *cols):
        return {"nom": nom, "origine": "ENT-001", "commentaire": "d'accord", "index": [], "uniques": [], "checks": [],
                "transitions": [], "verrous": [], "cle_primaire": {"nom": f"pk {nom}", "colonnes": ["id"]},
                "colonnes": [col("id", "entier", False), col("autre", "entier"), *cols],
                "cles_etrangeres": [{"nom": f"fk {nom}", "colonnes": ["autre"], "table": autre, "colonnes_cibles": ["id"],
                                     "suppression": "interdire", "origine": "REL-001"}]}
    a = table("Select", 'b"é%', col("Order", nullable=False, defaut={"valeur": "l'a"}),
              *[col(b, b, defaut={"valeur": v}) for b, v in [
                  ("grand_entier", -5), ("decimal", 1.5), ("booleen", False), ("date", "2026-01-01"),
                  ("date_heure", "2026-01-01T10:00:00+02:00"), ("heure", "08:30"), ("binaire", "é")]],
              col("uuid", "uuid", defaut={"fonction": "uuid"}))
    a["transitions"] = [{"nom": "tr %s", "colonne": "Order", "initiales": ["l'a"], "transitions": [["l'a", "b%"]],
                         "interdit_si": [], "justifie_par": ["RG-'%$sddm$"]}]
    a["verrous"] = [{"nom": "tr libre", "condition": {"table": "Select", "liens": [], "colonne": "Order", "valeurs": ["b%"]},
                     "colonnes_libres": [c["nom"] for c in a["colonnes"]], "justifie_par": []}]
    m = {"type": "relationnel", "tables": [a, table('b"é%', "Select")], "avertissements": [], "hors_base": []}
    assert vide.executer(pg.generer(m)) == []
    assert ecarts(attendu(pg, m), vide.lire()) == []
    ajout = 'INSERT INTO "Select" (id) VALUES (1)'
    assert vide.jouer([ajout, """DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM "Select" WHERE date_heure = '2026-01-01 08:00'
        AND convert_from(binaire, 'UTF8') = 'é' AND NOT booleen AND uuid IS NOT NULL) THEN RAISE 'défauts'; END IF; END $$"""]) is None
    refuse(vide, "RG-'%$sddm$", ajout, """UPDATE "Select" SET "Order" = 'autre'""")
    refuse(vide, "ligne verrouillée", ajout, """UPDATE "Select" SET "Order" = 'b%'""", 'DELETE FROM "Select"')


def test_defaut_de_date_fige_refuse(mpd):
    m = json.loads(json.dumps(mpd))
    c = next(c for t in m["tables"] for c in t["colonnes"] if c["type"]["base"] == "date")
    c["defaut"] = {"valeur": "now"}
    with pytest.raises(ValueError, match="ISO"):
        pg.generer(m)


def test_executer_rend_toutes_les_erreurs_et_annule(vide):
    erreurs = vide.executer("SELECT 1/0; BEGIN; CREATE TABLE a (id int); CREATE TABLE b (id rien); CREATE TABLE c (id nul); COMMIT;")
    assert len(erreurs) == 3 and "rien" in erreurs[1] and "nul" in erreurs[2]
    assert vide.lire() == {}
    assert vide.executer("SELECT 1/0; BEGIN; CREATE TABLE a (id int); COMMIT;") and list(vide.lire()) == ["a"]
    assert vide.executer("BEGIN; CREATE TABLE z (id int);") and list(vide.lire()) == ["a"]


def test_jouer_annule_toujours(base):
    avant = "DO $$ BEGIN IF (SELECT count(*) FROM livre) <> 2 THEN RAISE 'non annulé'; END IF; END $$"
    ajout = "INSERT INTO livre (isbn, titre, prix) VALUES ('I9', 'x', 1)"
    assert base.jouer([ajout]) is None
    assert base.jouer([ajout, "INSERT INTO inconnue VALUES (1)"])[0] == 1
    assert base.jouer([ajout, "/* a */ COMMIT"])[0] == 1
    assert base.jouer([ajout, "SELECT 1; COMMIT"])[0] == 1
    assert base.jouer([avant]) is None


def test_decouper():
    parties = ["SELECT 'a;''b', E'c\\';d', \"e;f\"", "/* ; /* ; */ ; */ SELECT $x$ ; $$ ; $x$", "SELECT (1;2)", "-- ;\nSELECT 2"]
    assert pg.decouper(";; ".join(parties) + "; -- fin ;") == [p + ";" for p in parties]


def test_lire_voit_un_trigger_desactive(base, mpd):
    assert base.executer('ALTER TABLE pret DISABLE TRIGGER tr_pret_statut') == []
    assert len(ecarts(attendu(pg, mpd), base.lire())) == 1


def test_client_psql(vide, mpd):
    r = subprocess.run(["docker", "exec", "-i", "sddm-postgresql", "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-U", "postgres",
                        "-d", vide.acces["dbname"]], input=pg.generer(mpd).encode(), capture_output=True, timeout=60)
    assert r.returncode == 0 and r.stderr == b"", r.stderr.decode()
    assert ecarts(attendu(pg, mpd), vide.lire()) == []
