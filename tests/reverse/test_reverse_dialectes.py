"""Garde de lecture seule et requêtes de catalogue des quatre moteurs. Porté de SDD_Pro."""
import pytest
from outils_reverse import FONCTION, PROC, TRIGGER, VUE, introspection, ligne

from sdd_reverse.dialects import UnsupportedDialect, get_dialect, supported_db_types
from sdd_reverse.dialects.base import PARAM_ROW, SCHEMA_QUERY_CONTRACTS, Dialect
from sdd_reverse.readonly_guard import ReadOnlyViolation, assert_readonly, assert_session_pragma, is_readonly

MOTEURS = ["sqlserver", "postgresql", "oracle", "mysql"]


# --- garde ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("sql", ["SELECT name FROM sys.procedures", "SELECT 1 -- DROP TABLE T\nFROM sys.objects",
                                 "SELECT m.definition FROM sys.sql_modules m JOIN sys.objects o ON o.object_id = m.object_id"])
def test_garde_accepte_une_lecture(sql):
    assert is_readonly(sql) and assert_readonly(sql) is None


@pytest.mark.parametrize("sql", [
    "DROP TABLE Users", "DELETE FROM Orders", "TRUNCATE TABLE Logs", "UPDATE Users SET x = 1", "INSERT INTO T VALUES (1)", "ALTER PROCEDURE x AS SELECT 1",
    "EXEC dbo.usp_Tout_Effacer", "SELECT * INTO #tmp FROM sys.objects", "SELECT 1; DROP TABLE T", "CREATE PROCEDURE foo AS SELECT 1",
    "SELECT '--' ; DROP TABLE T", "SELECT '/*'; DELETE FROM T; SELECT '*/'", "SELECT [a--b] FROM T; DROP TABLE T", "SELECT 1 /*!50000 ; DROP TABLE T */"])
def test_garde_refuse_le_reste(sql):
    assert not is_readonly(sql)
    with pytest.raises(ReadOnlyViolation):
        assert_readonly(sql)
    with pytest.raises(ReadOnlyViolation):
        assert_session_pragma(sql)


# --- registre et requêtes ------------------------------------------------------------------------
@pytest.mark.parametrize("nom, id_, langage", [
    ("SqlServer", "sqlserver", "tsql"), ("mssql", "sqlserver", "tsql"), ("PostgreSQL", "postgresql", "plpgsql"), ("postgres", "postgresql", "plpgsql"),
    ("Oracle", "oracle", "plsql"), ("plsql", "oracle", "plsql"), ("MySQL", "mysql", "mysql"), ("mariadb", "mysql", "mysql")])
def test_moteurs_et_autres_noms(nom, id_, langage):
    assert get_dialect(nom).id == id_ in supported_db_types() and get_dialect(nom).language_id == langage


@pytest.mark.parametrize("nom", ["db2", "cassandra", "", None])
def test_moteur_inconnu(nom):
    with pytest.raises(UnsupportedDialect):
        get_dialect(nom)


@pytest.mark.parametrize("moteur", MOTEURS)
def test_toutes_les_requetes_sont_des_lectures(moteur):
    d = get_dialect(moteur)
    sql = {"liste": d.list_routines_sql, "un objet": d.single_routine_sql, "dépendances": d.dependency_query, **dict(d.schema_queries), **dict(d.catalog_object_queries)}
    if d.params_query:
        sql["paramètres"] = d.params_query
    assert not [k for k, v in sql.items() if not is_readonly(v)]
    assert {k for k, _ in d.schema_queries} == set(SCHEMA_QUERY_CONTRACTS) and "job" in dict(d.catalog_object_queries)
    assert all(x in d.list_routines_sql for x in (("'V'", "'TR'") if moteur == "sqlserver" else ("VIEW", "TRIGGER")))


def test_requetes_propres_a_un_moteur():
    s = dict(get_dialect("sqlserver").catalog_object_queries)
    assert "msdb.dbo.sysjobs" in s["job"] and "sysjobsteps" in s["job_step"]
    # Seul MySQL rend un corps sans en-tête : ses paramètres ne se lisent que dans le catalogue.
    assert [m for m in MOTEURS if get_dialect(m).params_query] == ["mysql"]
    for sql in (get_dialect("postgresql").list_routines_sql, get_dialect("postgresql").single_routine_sql):
        assert "pg_matviews" in sql and "pg_depend" in sql and "deptype = 'e'" in sql      # vues matérialisées oui, extensions non


@pytest.mark.parametrize("requete", [("colonnes_mal_nommees", "SELECT 1"), ("columns", "DROP TABLE Clients")])
def test_dialecte_mal_declare_refuse(requete):
    with pytest.raises(ValueError):
        Dialect(id="x", label="x", language_id="tsql", default_port=1, driver_hint="", list_routines_sql="SELECT 1", single_routine_sql="SELECT 1",
                schema_queries=(requete,))


# --- des lignes de catalogue aux objets ----------------------------------------------------------
@pytest.mark.parametrize("moteur", MOTEURS)
def test_les_quatre_familles_pour_chaque_moteur(moteur):
    x = introspection([ligne("app.usp_Do", PROC, "SELECT 1"), ligne("app.fnCalc", FONCTION, "RETURN 1"), ligne("app.vList", VUE, "SELECT * FROM app.T"),
                       ligne("app.trgAudit", TRIGGER, "INSERT INTO app.Audit SELECT 1")], moteur)
    assert x["databaseType"] == moteur and x["summary"]["proceduresCount"] == 4
    assert [p["routineType"] for p in x["procedures"]] == [PROC, FONCTION, VUE, TRIGGER]


def test_vue_lit_et_trigger_ecrit():
    v, t, c = introspection([
        ligne("dbo.vActifs", VUE, "CREATE VIEW dbo.vActifs AS SELECT c.Id FROM dbo.Clients c JOIN dbo.Orders o ON o.ClientId = c.Id"),
        ligne("dbo.trgSuivi", TRIGGER, "CREATE TRIGGER dbo.trgSuivi ON dbo.Orders AFTER INSERT AS BEGIN INSERT INTO dbo.Suivi(Id) SELECT Id FROM inserted END"),
        ligne("dbo.vSecrete", VUE, None)])["procedures"]
    assert set(v["tablesRead"]) == {"dbo.Clients", "dbo.Orders"} and v["tablesWritten"] == [] and t["tablesWritten"] == ["dbo.Suivi"]
    assert c["encrypted"] is True and c["confidenceEstimate"] == "low"      # sans définition : illisible, jamais deviné


def test_parametres_du_catalogue_mysql():
    corps = [ligne("app.usp_Save", PROC, "BEGIN INSERT INTO app.T(a) VALUES (p_a); END")]
    def params(routine):
        x = [{"schema": "app", "routine": routine, "name": "p_out", "type": "varchar(50)", "mode": "OUT", "ordinal": 2, "routine_type": "PROCEDURE"},
             {"schema": "app", "routine": routine, "name": "p_a", "type": "int", "mode": "IN", "ordinal": 1, "routine_type": "PROCEDURE"}]
        return introspection(corps, "mysql", param_rows=[tuple(p[c] for c in PARAM_ROW) for p in x])["procedures"][0]["params"]
    assert introspection(corps, "mysql")["procedures"][0]["params"] == params("usp_Autre") == []
    assert params("usp_Save") == [{"name": "p_a", "type": "int", "output": False}, {"name": "p_out", "type": "varchar(50)", "output": True}]
