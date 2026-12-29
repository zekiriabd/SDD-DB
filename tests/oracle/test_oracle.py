"""Oracle. Les tests qui utilisent `base` sont ignorés tant que l'image Docker est absente."""
import copy
import json
import re
import threading
from pathlib import Path

import pytest

from moteur import exemples, mld
from moteur.dialectes import oracle as o
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

EXEMPLE = Path(__file__).parents[1] / "exemple"


def lire_json(nom):
    return json.loads((EXEMPLE / f"{nom}.json").read_text(encoding="utf-8"))


@pytest.fixture
def mpd():
    return mld.construire(*map(lire_json, ("dictionnaire", "regles", "mcd", "decisions")))


def typ(base, longueur=None, precision=None, echelle=None):
    return {"base": base, "longueur": longueur, "precision": precision, "echelle": echelle}


def col(nom, type_, nullable=True, **k):
    return {"nom": nom, "origine": None, "type": type_, "nullable": nullable, "auto": False, "defaut": None,
            "commentaire": None, **k}


def table(nom, *colonnes, **k):
    cle = col("id", typ("entier"), False)
    return {"nom": nom, "origine": "ENT-001", "commentaire": "Aujourd'hui & demain ;", "colonnes": [cle, *colonnes],
            "cle_primaire": {"nom": f"pk_{nom}", "colonnes": ["id"]}, "uniques": [], "cles_etrangeres": [],
            "checks": [], "index": [], "transitions": [], "verrous": [], **k}


def schema(*tables):
    return {"type": "relationnel", "tables": list(tables), "avertissements": [], "hors_base": []}


def unique(*colonnes, nuls=True):
    return {"nom": "uq_" + "_".join(colonnes), "colonnes": list(colonnes), "ignore_nuls": nuls, "justifie_par": []}


def cascade():
    """La fille est verrouillée par le parent, qui n'a lui-même aucun verrou."""
    return schema(
        table("mere", col("etat", typ("texte", 10), False)),
        table("fille", col("mere_id", typ("entier"), False), col("note", typ("texte", 5000)),
              col("libre", typ("entier")),
              cles_etrangeres=[{"nom": "fk_f", "colonnes": ["mere_id"], "table": "mere", "colonnes_cibles": ["id"],
                                "suppression": "cascade", "origine": "REL-001"}],
              index=[{"nom": "ix_f", "colonnes": ["mere_id"]}],
              verrous=[{"nom": "tr_f", "condition": {"table": "mere", "liens": [["mere_id", "id"]], "colonne": "etat",
                                                     "valeurs": ["clos"]},
                        "colonnes_libres": ["libre"], "justifie_par": ["RG-009"]}]))


def nuls():
    return schema(table("n", col("a", typ("texte", 10)), col("b", typ("entier")), col("c", typ("entier")),
                        uniques=[unique("a", "b"), unique("c")], index=[{"nom": "ix_c", "colonnes": ["c"]}]))


def auto_reference():
    """L'interdiction de transition lit la table modifiée elle-même."""
    return schema(table(
        "doc", col("etat", typ("texte", 10), False), col("parent_id", typ("entier")),
        transitions=[{"nom": "tr_doc", "colonne": "etat", "initiales": ["ouvert"],
                      "transitions": [["ouvert", "clos"], ["ouvert", "annule"]],
                      "interdit_si": [{"vers": "annule", "table": "doc", "liens": [["id", "parent_id"]],
                                       "colonne": "etat", "valeurs": ["clos"]}], "justifie_par": ["RG-001"]}]))


# --- sans base ----------------------------------------------------------
@pytest.mark.parametrize("type_, voulu", [
    (typ("texte", 4000), "VARCHAR2(4000 CHAR)"), (typ("texte", 4001), "CLOB contrôlé"), (typ("entier"), "NUMBER(10,0)"),
    (typ("grand_entier"), "NUMBER(19,0)"), (typ("decimal", None, 12, 2), "NUMBER(12,2)"), (typ("date"), "DATE"),
    (typ("date_heure"), "TIMESTAMP(6)"), (typ("uuid"), "RAW(16)"), (typ("binaire"), "BLOB"),
    (typ("binaire", 64), "RAW(64)"), (typ("booleen"), "NUMBER(1,0) contrôlé"),
    (typ("heure"), "INTERVAL DAY(1) TO SECOND(0) contrôlé")])
def test_types(type_, voulu):
    assert o.type_catalogue(col("x", type_)) == voulu


@pytest.mark.parametrize("valeur, base, voulu", [
    (None, "texte", "NULL"), ("", "texte", "NULL"), ("L'Été & co", "texte", "'L''Été & co'"),
    (True, "booleen", "1"), ("faux", "booleen", "0"), (20.01, "decimal", "20.01"), (1e-7, "decimal", "0.0000001"),
    (5.0, "entier", "5"), ("2026-01-15", "date", "DATE '2026-01-15'"),
    ("2026-01-15T10:20:30", "date_heure", "TIMESTAMP '2026-01-15 10:20:30'"),
    ("08:30", "heure", "INTERVAL '0 08:30:00' DAY TO SECOND"),
    ("0b0e5c1e-5b0c-4f0e-8a55-0123456789ab", "uuid", "HEXTORAW('0B0E5C1E5B0C4F0E8A550123456789AB')"),
    ("00ff", "binaire", "HEXTORAW('00FF')")])
def test_litteraux(valeur, base, voulu):
    assert o.litteral(valeur, base) == voulu


@pytest.mark.parametrize("valeur, base", [
    (1.5, "entier"), ("peut-être", "booleen"), ("2026-02-30", "date"), ("2026-01-01T00:00:00+02:00", "date_heure"),
    ("NaN", "decimal"), ("25:00", "heure"), ("1; DROP TABLE x", "entier"), ("x", "uuid")])
def test_litteral_refuse(valeur, base):
    with pytest.raises(ValueError):
        o.litteral(valeur, base)


def test_texte_sur_plusieurs_lignes_ne_coupe_pas_l_instruction():
    lit = o.litteral("a;\n/\n\nb", "texte")
    assert "CHR(10)" in lit
    assert o.decouper(f"INSERT INTO t VALUES ({lit});") == [f"INSERT INTO t VALUES ({lit})"]


def test_texte_long_en_clob():
    lit = o.litteral("é" * 2500, "texte")
    assert lit.count("TO_CLOB(") == 3 and max(map(len, lit.splitlines())) < 2400


def test_noms():
    assert o.nom_physique("PublicId") == "PUBLICID" and o.citer("order") == '"ORDER"'


def test_decouper():
    script = ("SET DEFINE OFF\n-- titre\n/* bloc ;\n fin */\nCREATE TABLE a (\n\n x NUMBER);\n"
              "CREATE OR REPLACE\nTRIGGER t BEFORE INSERT ON a\nBEGIN\n  NULL;\nEND;\n/\nSHOW ERRORS\n"
              "SET TRANSACTION READ ONLY;\nBEGIN NULL; END;\n/\nSELECT 1\nFROM dual\n/\n")
    r = o.decouper(script)
    assert [x.split("\n")[0] for x in r] == ["CREATE TABLE a (", "CREATE OR REPLACE", "SET TRANSACTION READ ONLY",
                                             "BEGIN NULL; END;", "SELECT 1"]
    assert r[0].endswith("x NUMBER)") and r[1].endswith("END;")


def test_decouper_slash_rejoue_et_fin_manquante():
    assert o.decouper("DELETE FROM a;\n/\n") == ["DELETE FROM a"] * 2
    with pytest.raises(ValueError, match="sans fin"):
        o.decouper("DELETE FROM a")


def test_script_de_l_exemple(mpd):
    s = o.generer(mpd)
    for x in ("SET DEFINE OFF", '"ORDER" VARCHAR2(30 CHAR)', "GENERATED ALWAYS AS IDENTITY", "DEFAULT SYS_GUID()",
              'CHECK ("VISIBLE" IN (0, 1))', "ON DELETE CASCADE", "COMPOUND TRIGGER", "EXCEPTION_INIT(e_mutation, -4091)",
              "(RG-001)"):
        assert x in s
    for x in ("NO ACTION", "BOOLEAN", "IF NOT EXISTS"):
        assert x not in s
    instructions = o.decouper(s)
    assert sum("TRIGGER" in x.split("\n")[0] for x in instructions) == sum(len(o.noms_triggers(t)) for t in mpd["tables"])
    assert all(x.endswith("END;") for x in instructions if x.startswith("CREATE OR REPLACE TRIGGER"))
    assert not any(x.endswith(";") for x in instructions if "TRIGGER" not in x)


def test_unicites_avec_nuls():
    s = o.generer(nuls())
    assert 'CREATE UNIQUE INDEX "UQ_A_B"' in s and 'CONSTRAINT "UQ_A_B"' not in s
    assert 'CASE WHEN "A" IS NOT NULL AND "B" IS NOT NULL THEN "A" END' in s
    # Même liste de colonnes : l'index existant sert à la contrainte (ORA-01408 sinon).
    assert s.index('CREATE INDEX "IX_C"') < s.index('ADD CONSTRAINT "UQ_C" UNIQUE ("C") USING INDEX "IX_C"')


def test_check_ignore_la_chaine_vide():
    t = table("t", col("a", typ("texte", 5)), checks=[
        {"nom": "ck", "expression": {"type": "valeurs", "colonne": "a", "valeurs": ["", "x"]}, "justifie_par": []}])
    assert """CHECK ("A" IN ('x'))""" in o.generer(schema(t))


def test_verrou_compare_les_clob_et_epargne_les_colonnes_libres():
    s = o.generer(cascade())
    assert 'DBMS_LOB.COMPARE(:OLD."NOTE", :NEW."NOTE")' in s and ':NEW."LIBRE"' not in s


@pytest.mark.parametrize("t, message", [
    (table("t", col("a", typ("texte", 5000)), uniques=[unique("a")]), "CLOB"),
    (table("t", col("rowid", typ("entier"))), "interdit"),
    (table("t", col("a", typ("entier")), uniques=[unique("a")], index=[{"nom": "UQ_A", "colonnes": ["id", "a"]}]),
     "index en double")])
def test_schema_impossible_refuse(t, message):
    with pytest.raises(ValueError, match=message):
        o.generer(schema(t))


def test_entree_non_modifiee(mpd):
    avant = copy.deepcopy(mpd)
    o.generer(mpd)
    assert mpd == avant


# --- avec base ----------------------------------------------------------
@pytest.fixture
def base():
    contexte = o.base_jetable()
    try:
        b = contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    try:
        yield b
    finally:
        contexte.__exit__(None, None, None)


def installer(base, m):
    assert base.executer(o.generer(m)) == []
    assert ecarts(attendu(o, m), base.lire()) == []


def test_base_exemple(base, mpd):
    installer(base, mpd)
    assert exemples.jouer(base, exemples.instructions(o, mpd, lire_json("exemples"))) == []


def test_base_trigger_invalide_signale(base):
    erreurs = base.executer("CREATE TABLE a (x NUMBER);\nCREATE TRIGGER t BEFORE INSERT ON a\nBEGIN\n  inconnu;\nEND;\n/\n")
    assert any("TRIGGER T" in e for e in erreurs)


def test_base_nuls(base):
    installer(base, nuls())
    ins = "INSERT INTO N (ID, A, B, C) VALUES ({}, {}, {}, {})".format
    assert base.jouer([ins(1, "'x'", "NULL", "NULL"), ins(2, "'x'", "NULL", "NULL"), ins(3, "'x'", 1, 1)]) is None
    assert base.jouer([ins(1, "'x'", 1, "NULL"), ins(2, "'x'", 1, "NULL")])[0] == 1
    assert base.jouer([ins(1, "NULL", "NULL", 1), ins(2, "NULL", "NULL", 1)])[0] == 1


def test_base_cascade_et_lignes_multiples(base):
    installer(base, cascade())
    prep = ["INSERT INTO MERE VALUES (1, 'ouvert')", "INSERT INTO MERE VALUES (2, 'ouvert')",
            "INSERT INTO FILLE SELECT 10 + ID, ID, 'n', 0 FROM MERE", "UPDATE MERE SET ETAT = 'clos' WHERE ID = 2"]
    assert base.jouer(prep + ["DELETE FROM MERE"]) is None
    assert base.jouer(prep + ["UPDATE FILLE SET LIBRE = 1, NOTE = 'n'"]) is None
    for sql in ("UPDATE FILLE SET NOTE = NULL", "DELETE FROM FILLE", "UPDATE FILLE SET MERE_ID = 2 WHERE ID = 11",
                "INSERT INTO FILLE SELECT 20 + ID, ID, 'n', 0 FROM MERE"):
        i, message = base.jouer(prep + [sql])
        assert i == len(prep) and "ORA-20002" in message


def test_base_transition_qui_lit_sa_propre_table(base):
    installer(base, auto_reference())
    prep = ["INSERT INTO DOC VALUES (1, 'ouvert', NULL)", "INSERT INTO DOC VALUES (2, 'ouvert', 1)"]
    assert base.jouer(prep + ["UPDATE DOC SET ETAT = 'annule'"]) is None
    i, message = base.jouer(prep + ["UPDATE DOC SET ETAT = 'clos' WHERE ID = 2", "UPDATE DOC SET ETAT = 'annule' WHERE ID = 1"])
    assert i == 3 and "ORA-20001" in message


def test_base_types_et_texte_brut(base):
    m = schema(table("t", col("h", typ("heure")), col("b", typ("booleen")), col("u", typ("uuid")),
                     col("x", typ("texte", 9000)), col("d", typ("date_heure")), col("i", typ("binaire")),
                     col("s", typ("texte", 50), defaut={"valeur": "a & b;\n/\nc'"})))
    installer(base, m)
    vals = [("h", "23:59:59", "heure"), ("b", True, "booleen"), ("u", "0b0e5c1e-5b0c-4f0e-8a55-0123456789ab", "uuid"),
            ("x", "é" * 6000, "texte"), ("d", "2026-01-15T10:20:30.5", "date_heure"), ("i", "00ff", "binaire")]
    sql = (f"INSERT INTO T (ID, {', '.join(n.upper() for n, *_ in vals)}) "
           f"VALUES (1, {', '.join(o.litteral(v, b) for _, v, b in vals)})")
    assert base.jouer([sql]) is None
    assert base.jouer(["INSERT INTO T (ID, B) VALUES (1, 2)"])[0] == 0
    assert base.jouer(["INSERT INTO T (ID, H) VALUES (1, INTERVAL '1' DAY)"])[0] == 0


# --- accès simultanés ---------------------------------------------------
def _corps(script, trigger):
    return next(x for x in o.decouper(script) if x.startswith(f'CREATE OR REPLACE TRIGGER "{trigger}"'))


@pytest.mark.parametrize("m, trigger, table_lue", [(cascade, "TR_F", "MERE"), (auto_reference, "TR_DOC", "DOC")])
def test_lignes_liees_verrouillees_avant_d_etre_lues(m, trigger, table_lue):
    """Toutes les lignes liées, quel que soit leur état : c'est lui qu'une autre transaction est peut-être en train de changer."""
    corps = _corps(o.generer(m()), trigger)
    (curseur,) = re.findall(r"FOR r IN \((SELECT 1 AS n FROM .*?) FOR UPDATE\) LOOP", corps, re.S)
    assert f'FROM "{table_lue}" x' in curseur and "ETAT" not in curseur
    assert corps.index("FOR UPDATE") < corps.index("SELECT COUNT(*)")
    assert corps.count("LOOP") == 2 * corps.count("END LOOP"), "chaque boucle est fermée"


def test_trigger_sans_ligne_liee_ne_verrouille_rien():
    m = auto_reference()
    m["tables"][0]["transitions"][0]["interdit_si"] = []
    assert "FOR UPDATE" not in o.generer(m)


def test_rapport_dit_ce_qui_n_est_pas_prouve():
    def avert(nom):
        dec = {**lire_json("decisions"), "moteur": {"nom": nom, "saisi": None, "version": None}}
        return [a for a in mld.construire(*map(lire_json, ("dictionnaire", "regles", "mcd")), dec)["avertissements"] if "simultané" in a]
    assert len(avert("oracle")) == 1 and "pas prouvé" in avert("oracle")[0]
    assert avert("postgresql") == avert("mysql") == avert("sqlserver") == []


def test_base_ligne_modifiee_pendant_la_cloture_du_parent(base):
    """Sans verrou de lecture, la fille changerait alors que sa mère est en cours de clôture."""
    installer(base, cascade())
    with base.cx.cursor() as cur:
        cur.execute("INSERT INTO MERE VALUES (1, 'ouvert')")
        cur.execute("INSERT INTO FILLE VALUES (10, 1, 'n', 0)")
    base.cx.commit()
    autre, resultat = base.ouvrir(), []

    def modifier():
        try:
            autre.cursor().execute("UPDATE FILLE SET NOTE = 'x'")
            resultat.append("accepté")
        except base.erreur as exc:
            resultat.append(str(exc))
    try:
        base.cx.cursor().execute("UPDATE MERE SET ETAT = 'clos'")
        fil = threading.Thread(target=modifier)
        fil.start()
        fil.join(1)
        assert fil.is_alive(), f"la modification devait attendre : {resultat}"
        base.cx.commit()
        fil.join(10)
        assert "ORA-20002" in resultat[0]
    finally:
        autre.close()
