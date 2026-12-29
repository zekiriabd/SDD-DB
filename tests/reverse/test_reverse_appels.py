"""Graphe des appels : du corps SQL à l'ordre d'analyse, avec le catalogue du moteur. Porté de SDD_Pro."""
import pytest
from outils_reverse import PROC, VUE, introspection, ligne, objet

from sdd_reverse.db_introspect import attach_catalog_calls, body_hash
from sdd_reverse.db_wave_planner import plan_waves, resolve_calls
from sdd_reverse.sql_dependency_graph import build_dependency_graph, cohesion_modules, impact_of, merge_catalog_dependencies, to_mermaid

CATALOGUE = ("from_schema", "from_name", "to_schema", "to_name", "dep_type")


def lus(*paires, moteur="sqlserver"):
    """Des objets tirés de vrais corps : rien n'est posé à la main dans la liste des appels."""
    return introspection([ligne(n, PROC, c) for n, c in paires], moteur)["procedures"]


PAIRES = [
    ("mysql", "app.spOrder", "CREATE PROCEDURE spOrder() BEGIN CALL spStock(1,2); END", "app.spStock", "CREATE PROCEDURE spStock(a INT) BEGIN SELECT 1; END"),
    ("postgresql", "public.fn_order", "CREATE FUNCTION fn_order() RETURNS void AS $$ BEGIN PERFORM fn_stock(1); END $$;",
     "public.fn_stock", "CREATE FUNCTION fn_stock(a int) RETURNS void AS $$ BEGIN NULL; END $$;"),
    ("oracle", "app.p_order", "CREATE OR REPLACE PROCEDURE p_order(x NUMBER) IS BEGIN p_stock(x); END;",
     "app.p_stock", "CREATE OR REPLACE PROCEDURE p_stock(x NUMBER) IS BEGIN NULL; END;"),
    ("sqlserver", "dbo.usp_Order", "CREATE PROCEDURE dbo.usp_Order AS BEGIN SELECT dbo.fnTva(Montant) FROM dbo.Orders; END",
     "dbo.fnTva", "CREATE FUNCTION dbo.fnTva(@a money) RETURNS money AS BEGIN RETURN @a * 0.2 END")]


@pytest.mark.parametrize("moteur, appelant, corps, appele, corps_appele", PAIRES, ids=[p[0] for p in PAIRES])
def test_du_corps_a_l_ordre(moteur, appelant, corps, appele, corps_appele):
    objets = lus((appelant, corps), (appele, corps_appele), moteur=moteur)
    m = plan_waves(objets)["metrics"]
    assert m[appele]["wave"] < m[appelant]["wave"] and resolve_calls(objets)[1] == {}


def test_entete_create_n_est_pas_une_recursion():
    assert plan_waves(lus(("dbo.a", "CREATE PROCEDURE dbo.a(@x int) AS BEGIN SELECT 1; END")))["metrics"]["dbo.a"]["recursive"] is False


def test_catalogue_ordonne_un_appel_invisible_dans_le_texte():
    a, b = lus(("app.p_order", "CREATE OR REPLACE PROCEDURE p_order IS BEGIN EXECUTE IMMEDIATE 'begin app.p_stock(1); end;'; END;"),
               ("app.p_stock", "CREATE OR REPLACE PROCEDURE p_stock IS BEGIN NULL; END;"), moteur="oracle")
    assert a["callsProcs"] == a["callsInferred"] == [] and plan_waves([a, b])["metrics"]["app.p_order"]["wave"] == 0
    a["catalogCalls"] = ["app.p_stock"]
    m = plan_waves([a, b])["metrics"]
    assert m["app.p_stock"]["wave"] < m["app.p_order"]["wave"]


def test_catalogue_tranche_un_nom_ambigu_sinon_personne():
    objets = [{"fqName": "dbo.usp_Do"}, {"fqName": "ventes.usp_Do"}, {"fqName": "dbo.usp_A", "callsProcs": ["usp_Do"]}]
    assert resolve_calls(objets) == ([], {"dbo.usp_A": ["usp_Do"]})
    objets[2]["catalogCalls"] = ["ventes.usp_Do"]
    assert resolve_calls(objets) == ([("dbo.usp_A", "ventes.usp_Do")], {})


def test_table_prise_pour_un_appel_sans_consequence():
    """« INSERT INTO dbo.T (A) » ressemble à un appel : il est essayé, puis oublié s'il ne nomme aucun objet."""
    objets = lus(("dbo.w", "CREATE PROCEDURE dbo.w AS BEGIN INSERT INTO dbo.T (A, B) VALUES (1, 2); END"))
    assert "dbo.T" in objets[0]["callsInferred"] and resolve_calls(objets) == ([], {})


@pytest.mark.parametrize("cible, type_, appels", [("usp_B", "SQL_STORED_PROCEDURE", ["dbo.usp_B"]), ("Orders", "USER_TABLE", None)])
def test_dependances_du_catalogue_reportees_sur_les_objets(cible, type_, appels):
    procs = lus(("dbo.usp_A", "CREATE PROCEDURE dbo.usp_A AS BEGIN SELECT 1; END"), ("dbo.usp_B", "CREATE PROCEDURE dbo.usp_B AS BEGIN SELECT 1; END"))
    m = {"procedures": procs, "dependencyGraph": build_dependency_graph(procs)}
    merge_catalog_dependencies(m["dependencyGraph"], [("dbo", "usp_A", "dbo", cible, type_)], CATALOGUE)
    attach_catalog_calls(m)
    assert procs[0].get("catalogCalls") == appels and "catalogCalls" not in procs[1]


def test_appel_connu_des_deux_sources():
    procs = lus(("dbo.usp_A", "CREATE PROCEDURE dbo.usp_A AS BEGIN EXEC dbo.usp_B; SELECT dbo.usp_B(1); END"),
                ("dbo.usp_B", "CREATE PROCEDURE dbo.usp_B AS BEGIN SELECT 1; END"))
    m = {"procedures": procs, "dependencyGraph": build_dependency_graph(procs)}
    assert sum(e["rel"] == "calls" and e["to"] == "dbo.usp_B" for e in m["dependencyGraph"]["edges"]) == 1
    merge_catalog_dependencies(m["dependencyGraph"], [("dbo", "usp_A", "dbo", "usp_B", PROC)], CATALOGUE)
    assert {e["source"] for e in m["dependencyGraph"]["edges"] if e["to"] == "dbo.usp_B"} == {"body+catalog"}
    assert attach_catalog_calls(m)["procedures"][0]["catalogCalls"] == ["dbo.usp_B"]


# --- graphe de dépendances -----------------------------------------------------------------------
@pytest.fixture
def commandes():
    return [objet("dbo.usp_Order_Create", ecrit=["dbo.Orders"], lit=["dbo.Customers"], appelle=["dbo.usp_Audit"]),
            objet("dbo.usp_Order_List", lit=["dbo.Orders"]), objet("dbo.vActiveOrders", VUE, lit=["dbo.Orders"]),
            objet("dbo.usp_Audit", ecrit=["dbo.AuditLog"]), objet("dbo.usp_Invoice_Pay", ecrit=["dbo.Invoices"], lit=["dbo.Invoices"])]


def test_noeuds_liens_et_impact(commandes):
    g = build_dependency_graph(commandes)
    liens = {(e["from"], e["rel"], e["to"]) for e in g["edges"]}
    assert {("dbo.usp_Order_Create", "writes", "dbo.Orders"), ("dbo.usp_Order_List", "reads", "dbo.Orders"),
            ("dbo.usp_Order_Create", "calls", "dbo.usp_Audit")} <= liens
    assert {"dbo.Orders", "dbo.usp_Order_Create"} <= {n["id"] for n in g["nodes"]} and g["stats"]["objectCount"] == 5 and g["stats"]["tableCount"] >= 4
    assert set(impact_of(g, "dbo.Orders")["dependents"]) == {"dbo.usp_Order_Create", "dbo.usp_Order_List", "dbo.vActiveOrders"}
    assert to_mermaid(g).startswith("graph LR") and "writes" in to_mermaid(g)


def test_regroupement_par_tables_partagees(commandes):
    m = cohesion_modules(commandes)
    assert m["dbo.usp_Order_Create"] == m["dbo.usp_Order_List"] == m["dbo.vActiveOrders"] == m["dbo.usp_Audit"] != m["dbo.usp_Invoice_Pay"]
    assert m["dbo.usp_Invoice_Pay"] == "Invoice"


def test_nom_ambigu_jamais_attribue_au_hasard():
    objets = [{"fqName": "dbo.usp_Do", "tablesRead": ["dbo.A"]}, {"fqName": "ventes.usp_Do", "tablesRead": ["ventes.B"]},
              {"fqName": "dbo.usp_A", "callsProcs": ["usp_Do"], "tablesRead": ["dbo.C"]}]
    g = build_dependency_graph(objets)
    cibles = [e["to"] for e in g["edges"] if e["rel"] == "calls"]
    assert len(cibles) == 1 and {n["id"]: n["type"] for n in g["nodes"]}[cibles[0]] == "external"
    m = cohesion_modules(objets)
    assert m["dbo.usp_Do"] != m["ventes.usp_Do"]
    g = build_dependency_graph([objets[0], objets[2]])
    assert any((e["from"], e["to"]) == ("dbo.usp_A", "dbo.usp_Do") for e in g["edges"])


def test_empreinte_du_corps():
    a, b = ("CREATE PROCEDURE p AS BEGIN IF @x > %d SELECT 1; END" % n for n in (5, 7))
    assert body_hash(a) != body_hash(b) and body_hash("") == "" and body_hash("SELECT 1") == body_hash("SELECT 1\n")
