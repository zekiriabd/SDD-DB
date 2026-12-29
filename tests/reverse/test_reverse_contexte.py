"""Contexte de la base : faits, version, réemploi, écarts, packs par objet, choix du modèle. Porté de SDD_Pro."""
import copy
import json
from pathlib import Path

import pytest
from outils_reverse import FONCTION, PROC, TRIGGER, VUE, introspection, lecture, ligne, objet

from sdd_reverse import db_tier_router
from sdd_reverse.db_context import build_context, build_facts, context_version, diff_contexts, merge_architect_output, record_finding
from sdd_reverse.db_context_slice import build_pack, family_of, render_overview, render_table_card, write_context_tree
from sdd_reverse.db_tier_router import clamp, plan_tiers, tier_for
from sdd_reverse.db_wave_planner import plan_waves, resolve_calls, strongly_connected
from sdd_reverse.sql_body_analyzer import complexity_reasons, confidence_with_graph, proc_complexity
from sdd_reverse_scripts.build_proc_us import _AGENT_BY_FAMILY

VALIDER, RESERVER, TVA = "dbo.usp_Commande_Valider", "dbo.usp_Stock_Reserve", "dbo.fn_CalcTVA"
LECTURE = {"colonnes": ["Id"], "source": "dbo.T", "tri": None}
REMISE = {"name": "Remise", "type": "decimal(5,2)", "primaryKey": False, "nullable": True, "identity": False, "computed": False, "default": None}


@pytest.fixture
def lu():
    return lecture(
        objet(TVA, FONCTION, lignes=12, lit=["dbo.TauxTVA"], params=["@montant DECIMAL"]),
        objet(RESERVER, lignes=90, ecrit=["dbo.Stock"], verbes={"UPDATE": ["dbo.Stock"]}, lit=["dbo.Produit"], branches=4,
              erreurs=["RAISERROR"], transaction=True),
        # Le chef d'orchestre : court, sans branche, une seule écriture. Le juger trivial cacherait ce qu'il délègue.
        objet(VALIDER, lignes=38, ecrit=["dbo.Commande"], verbes={"INSERT": ["dbo.Commande"]}, appelle=[RESERVER, TVA, "ext.usp_Fantome"]),
        objet("dbo.v_LigneVente", VUE, lignes=8, lit=["dbo.Commande", "dbo.Produit"]),
        objet("dbo.trg_Commande_Audit", TRIGGER, ecrit=["dbo.Audit"], verbes={"INSERT": ["dbo.Audit"]}))


def entite(nom, *colonnes):
    return {"name": nom.split(".")[1], "table": nom.split(".")[1], "schema": "dbo", "qualifiedName": nom, "evidence": [f".sys/schema-snapshot/{nom}.sql:1"],
            "fields": [{**REMISE, "name": c, "type": t, "primaryKey": i == 0, "nullable": False} for i, (c, t) in enumerate(colonnes)]}


@pytest.fixture
def schema():
    return {"schemaVersion": 1, "completeness": "live", "databaseType": "sqlserver", "database": "Ventes",
            "entities": [entite("dbo.Commande", ("Id", "int"), ("Total", "decimal(18,2)")), entite("dbo.Stock", ("ProduitId", "int"), ("Qte", "int")),
                         entite("dbo.Produit", ("Id", "int"), ("Libelle", "nvarchar(200)")), entite("dbo.Audit", ("Id", "int")),
                         entite("dbo.TauxTVA", ("Code", "char(2)"), ("Taux", "decimal(5,4)"))],
            "relations": [{"name": "FK_Stock_Produit", "from": {"entity": "dbo.Stock", "field": "ProduitId"},
                           "to": {"entity": "dbo.Produit", "field": "Id"}, "type": "many-to-one", "evidence": "catalog"}],
            "indexes": [], "checks": [{"name": "CK_Stock_Qte", "table": "dbo.Stock", "definition": "([Qte]>=(0))", "evidence": "catalog"}],
            "views": [], "triggers": [], "catalogObjects": [], "summary": {}}


@pytest.fixture
def ctx(lu, schema):
    return build_context(lu, schema, project="Ventes")


# --- ordre d'analyse -----------------------------------------------------------------------------
def test_appeles_avant_appelants_et_inconnu_signale(lu):
    plan = plan_waves(lu["procedures"])
    m = plan["metrics"]
    assert max(m[TVA]["wave"], m[RESERVER]["wave"]) < m[VALIDER]["wave"] and m[TVA]["fanIn"] == 1
    # Un objet inconnu ne devient jamais un nœud : il décalerait le plan autour d'un objet qui n'existe pas.
    assert plan["unresolvedCallees"][VALIDER] == ["ext.usp_Fantome"] and "ext.usp_Fantome" not in m


def test_nom_sans_schema():
    un, deux, appelant = objet("dbo.usp_Do"), objet("ventes.usp_Do"), objet("dbo.usp_Appelant", appelle=["usp_Do"])
    assert resolve_calls([un, deux, appelant])[1] == {"dbo.usp_Appelant": ["usp_Do"]}
    assert resolve_calls([un, appelant]) == ([("dbo.usp_Appelant", "dbo.usp_Do")], {})


def test_recursion():
    plan = plan_waves([objet("dbo.a", appelle=["dbo.b"]), objet("dbo.b", appelle=["dbo.a"]), objet("dbo.seul", appelle=["dbo.seul"])])
    m = plan["metrics"]
    assert [c["recursive"] for c in plan["components"] if len(c["members"]) == 2] == [True]
    assert m["dbo.a"]["wave"] == m["dbo.b"]["wave"] and m["dbo.seul"]["recursive"] is True


def test_longue_chaine_sans_depasser_la_pile():
    assert plan_waves([objet(f"dbo.p{i}", appelle=[f"dbo.p{i - 1}"] if i else []) for i in range(400)])["metrics"]["dbo.p399"]["wave"] == 399


def test_chaque_noeud_dans_une_seule_composante(lu):
    noms = [o["fqName"] for o in lu["procedures"]]
    assert sorted(m for c in strongly_connected(noms, {n: [] for n in noms}) for m in c) == sorted(noms)


# --- faits ---------------------------------------------------------------------------------------
def test_matrice_crud(lu, schema):
    crud = build_facts(lu, schema)["crud"]
    assert (crud[VALIDER]["dbo.Commande"], crud[RESERVER]["dbo.Stock"], crud[RESERVER]["dbo.Produit"]) == ("C", "U", "R")
    fusion, vieux = (build_facts(lecture(objet("dbo.x", ecrit=["dbo.T"], verbes=v)))["crud"]["dbo.x"]["dbo.T"] for v in ({"MERGE": ["dbo.T"]}, {}))
    assert set(fusion) == set("CUD") and vieux == "W"      # verbe inconnu : dit « écrit », ne devine pas


def test_usage_des_tables_et_controles(lu, schema):
    faits = build_facts(lu, schema)
    assert faits["tableMetrics"]["dbo.Commande"] == {"readers": 1, "writers": 1, "objects": 2}
    assert next(t for t in faits["tables"] if t["qualifiedName"] == "dbo.Stock")["checks"][0]["definition"] == "([Qte]>=(0))"


def test_serveur_absent_du_contexte(lu, schema):
    lu["server"] = "prod-sql-01"
    assert "prod-sql-01" not in json.dumps(build_facts(lu, schema))


# --- version, réemploi, écarts -------------------------------------------------------------------
def test_version_stable_puis_changee_par_une_colonne(lu, schema):
    a, b = (context_version(build_facts(lu, schema)) for _ in range(2))
    schema["entities"][0]["fields"].append(REMISE)
    assert a == b and a.startswith("sha256:") and context_version(build_facts(lu, schema)) != a


def test_interpretation_gardee_si_rien_ne_change_jetee_sinon(lu, schema, ctx):
    premier = merge_architect_output(ctx, {"glossary": [{"term": "Commande", "meaning": "…"}]})
    second = build_context(lu, schema, project="Ventes", prior=premier)
    assert second["reuse"]["reused"] is True and second["hypotheses"]["glossary"][0]["term"] == "Commande"
    lu["procedures"][0]["lineCount"] = 999
    apres = build_context(lu, schema, project="Ventes", prior=premier)
    assert (apres["reuse"]["reused"], apres["reuse"]["staleHypotheses"], apres["hypotheses"]["glossary"]) == (False, True, [])


def test_architecte_ne_touche_pas_aux_faits(ctx):
    x = merge_architect_output(ctx, {"glossary": [], "facts": {"tables": []}, "executionPlan": {}})
    assert x["facts"] == ctx["facts"] and x["executionPlan"] == ctx["executionPlan"]


def test_ecarts_entre_deux_lectures(lu, schema, ctx):
    d = diff_contexts(ctx, build_context(lu, schema, project="Ventes"))
    assert d["identical"] is True and d["reAnalysisRequired"] == []
    schema["entities"][0]["fields"].append(REMISE)
    lu["procedures"][1]["callsProcs"] = [TVA]
    d = diff_contexts(ctx, build_context(lu, schema, project="Ventes"))
    assert d["identical"] is False and d["tables"]["changed"][0]["columnsAdded"] == ["Remise"] and RESERVER in d["reAnalysisRequired"]


def remise(seuil):
    return introspection([ligne("dbo.usp_Remise", PROC, f"CREATE PROCEDURE dbo.usp_Remise AS\nBEGIN\n    IF @Montant > {seuil}\n"
                                "        UPDATE dbo.Commande SET Remise = 10;\nEND\n")])


def test_changer_un_seuil_change_la_version():
    """Même forme, mêmes lignes, une constante différente : la règle a changé, le contexte doit le voir."""
    a, b = remise(1000), remise(5000)
    for k in ("lineCount", "branches", "params", "tablesRead", "tablesWritten", "writeKinds", "callsProcs"):
        assert a["procedures"][0][k] == b["procedures"][0][k], k      # sinon le test passerait pour une autre raison
    vieux, neuf = build_context(a), build_context(b)
    assert vieux["contextVersion"] != neuf["contextVersion"] and vieux["facts"]["objects"][0]["bodyHash"].startswith("sha256:")
    d = diff_contexts(vieux, neuf)
    assert "body" in {c["object"]: c["changed"] for c in d["objects"]["changed"]}["dbo.usp_Remise"] and d["reAnalysisRequired"] == ["dbo.usp_Remise"]
    assert build_context(remise(1000), prior=vieux)["reuse"]["reused"] is True


# --- pack d'un objet -----------------------------------------------------------------------------
def test_pack_porte_les_appeles_et_dit_l_inconnu(ctx):
    texte, r = build_pack(ctx, VALIDER)
    assert r["trimmed"] == [] and all(x in texte for x in (RESERVER, TVA, "ext.usp_Fantome", "non résolu"))
    assert build_pack(ctx, "dbo.absent")[1]["found"] is False


def test_pack_prefere_le_resume_deja_ecrit(ctx):
    ctx = record_finding(ctx, RESERVER, {"summary": "Réserve le stock ou rejette la commande.", "businessRules": ["Rejet si quantité insuffisante"]})
    texte = build_pack(ctx, VALIDER)[0]
    assert "Réserve le stock ou rejette la commande." in texte and "Rejet si quantité insuffisante" in texte


def test_hypotheses_marquees_dans_le_pack(ctx):
    ctx = merge_architect_output(ctx, {"objectRoles": [{"object": VALIDER, "role": "orchestrateur", "rationale": "délègue"}],
                                       "openQuestions": [{"about": VALIDER, "question": "ext.usp_Fantome sert-il encore ?"}]})
    texte = build_pack(ctx, VALIDER)[0]
    assert "kind: hypothesis" in texte and "orchestrateur" in texte and "sert-il encore" in texte


def cycle(tmp_path, corps_b="SELECT 1; -- corps de B"):
    dossier = tmp_path / ".sys" / "proc-snapshot"
    dossier.mkdir(parents=True)
    (dossier / "dbo.a.sql").write_text("SELECT 0; -- corps de A", encoding="utf-8")
    (dossier / "dbo.b.sql").write_text(corps_b, encoding="utf-8")
    return build_context(lecture(objet("dbo.a", appelle=["dbo.b"]), objet("dbo.b", appelle=["dbo.a"])))


def test_cycle_le_pack_porte_le_corps_des_autres(tmp_path):
    ctx = cycle(tmp_path)
    texte, r = build_pack(ctx, "dbo.a", project_root=tmp_path)
    assert "Cycle à analyser d'un bloc" in texte and "Corps de `dbo.b`" in texte and "-- corps de B" in texte
    assert "-- corps de A" not in texte and r["cycleBodies"] == 1
    texte, r = build_pack(ctx, "dbo.a")      # sans dossier : les noms seuls
    assert "dbo.b" in texte and "Corps de `dbo.b`" not in texte and r["cycleBodies"] == 0


def test_cycle_les_corps_reduits_en_premier_et_c_est_dit(tmp_path):
    ctx = cycle(tmp_path, "SELECT 'x';\n" * 800)
    plein = build_pack(ctx, "dbo.a", project_root=tmp_path, budget=10 ** 9)[0]
    texte, r = build_pack(ctx, "dbo.a", project_root=tmp_path, budget=int(len(plein) * 0.6))
    assert r["trimmed"][0].startswith("cycle:") and "Pack tronqué" in texte
    assert "Corps tronqué" in texte or "Corps des co-membres retirés" in texte


def test_appeles_sacrifies_avant_les_tables(ctx):
    """Sans une colonne, un critère devient faux ; sans le résumé d'un appelé, il reste son nom et ses effets."""
    plein = build_pack(ctx, VALIDER, budget=10 ** 9)[0]
    texte, r = build_pack(ctx, VALIDER, budget=int(len(plein) * 0.8))
    assert "callees" in r["trimmed"] and "Structure des tables touchées" in texte and "Pack tronqué" in texte


@pytest.fixture
def large():
    """Une grosse procédure et trois tables larges : de quoi faire mordre le budget."""
    tables = ["dbo.Commande", "dbo.Client", "dbo.Ligne"]
    schema = {"completeness": "live",
              "entities": [{"qualifiedName": t, "name": t[4:], "fields": [
                  {"name": f"Colonne_{i}", "type": "nvarchar(200)", "primaryKey": i == 0, "nullable": i % 2 == 0,
                   "default": None if i % 3 else "(getdate())"} for i in range(14)]} for t in tables],
              "relations": [{"name": f"FK_Ligne_{i}", "from": {"entity": "dbo.Ligne", "field": "CommandeId"},
                             "to": {"entity": "dbo.Commande", "field": "Id"}} for i in range(3)],
              "indexes": [{"table": t, "name": f"IX_{t}_{i}", "columns": [f"Colonne_{i}"], "unique": i == 0, "primary": False}
                          for t in tables for i in range(4)],
              "checks": [{"table": t, "name": f"CK_{t}", "definition": "([Statut] IN (1,2,3))"} for t in tables]}
    return build_context(lecture(objet("dbo.gros", lignes=300, lit=tables, ecrit=["dbo.Commande"], verbes={"UPDATE": ["dbo.Commande"]},
                                       appelle=["dbo.a", "dbo.b"]), objet("dbo.a"), objet("dbo.b"), objet("dbo.appelant", appelle=["dbo.gros"])), schema)


def test_fiches_de_tables_reduites_par_paliers(large):
    plein = len(build_pack(large, "dbo.gros", budget=10 ** 9)[0])
    texte, r = build_pack(large, "dbo.gros", budget=int(plein * 0.85))
    assert r["tableDetail"] in ("no-index", "keys-only") and "## Index" not in texte
    assert all(x in texte for x in ("Colonne_0", "## Relations", "Contraintes CHECK"))
    texte, r = build_pack(large, "dbo.gros", budget=int(plein * 0.55))
    parties = [t.split(":-", 1)[1] for t in r["trimmed"] if t.startswith("tables:-")]
    assert parties and parties[0] != "dbo.Commande" and "n'a PAS été lue" in texte      # une par une, la table écrite en dernier


def test_arbre_un_fichier_par_objet(ctx, tmp_path):
    r = write_context_tree(tmp_path, ctx)
    racine = tmp_path / ".sys" / "db-context"
    for f in ("_overview.md", "tables/dbo.Commande.md", f"functions/{TVA}.md", "views/dbo.v_LigneVente.md",
              "triggers/dbo.trg_Commande_Audit.md", f"packs/{VALIDER}.md"):
        assert (racine / f).is_file(), f
    assert r["written"]["tables"] == 5 and "Défaut" in render_table_card(ctx, "dbo.Commande")
    apercu = render_overview(ctx)
    assert "n'a pas encore tourné" in apercu and "Appels non résolus" in apercu


def test_pack_ecrit_pour_tout_objet_confie_a_un_agent(tmp_path):
    """Quatre paramètres, ou trois appelants : un agent est lancé, il lui faut son pack. Un objet trivial n'en a pas."""
    ctx = build_context(lecture(objet("dbo.large", ecrit=["dbo.T"], params=["@a", "@b", "@c", "@d"]), objet("dbo.trivial", projection=LECTURE), objet("dbo.partage"),
                                *(objet(f"dbo.x{i}", appelle=["dbo.partage"]) for i in range(3))))
    write_context_tree(tmp_path, ctx)
    packs = {f.stem for f in (tmp_path / ".sys/db-context/packs").glob("*.md")}
    assert {"dbo.large", "dbo.partage"} <= packs and "dbo.trivial" not in packs


# --- trivial ou à analyser, et par qui -----------------------------------------------------------
CHEF = {"fqName": "dbo.chef", "lineCount": 38, "tablesWritten": ["dbo.Commande"], "params": ["@id INT"], "callsProcs": [RESERVER, TVA]}
FEUILLE = {"fqName": "dbo.feuille", "lineCount": 12, "params": ["@montant DECIMAL"], "fanIn": 1, "projection": LECTURE}
GARDE = {"fqName": "dbo.garde", "lineCount": 30, "branches": 2, "raises": ["RAISERROR"], "params": ["@id INT"]}
REGLE = {"fqName": "dbo.regle", "lineCount": 90, "branches": 6, "raises": ["THROW"], "tablesWritten": ["dbo.Stock"], "hasTransaction": True}


def test_deleguer_n_est_pas_trivial():
    assert proc_complexity(CHEF) == "complex" and "calls=2" in complexity_reasons(CHEF)
    assert proc_complexity(FEUILLE) == "simple" and complexity_reasons(FEUILLE) == []
    assert proc_complexity({**FEUILLE, "fanIn": 7}) == "complex"
    assert complexity_reasons({**FEUILLE, "projection": None}) == ["pas-une-simple-lecture"], "un verdict incertain va à l'IA"


@pytest.mark.parametrize("base, mesures, attendu", [
    ("high", {**CHEF, "unresolvedCallees": ["ext.x"]}, "medium"), ("high", {**FEUILLE, "recursive": True}, "medium"),
    ("low", {"unresolvedCallees": ["x"]}, "low"), ("high", None, "high"), ("high", FEUILLE, "high")])
def test_confiance_abaissee_par_le_graphe_jamais_relevee(base, mesures, attendu):
    assert confidence_with_graph(base, mesures) == attendu


@pytest.mark.parametrize("x, niveau", [
    (FEUILLE, "none"), (GARDE, "fast"), (REGLE, "balanced"), (CHEF, "deep"), ({**FEUILLE, "dynamicSql": True}, "deep"),
    ({"fqName": "dbo.c", "encrypted": True}, "none"),
    # Trop de paramètres pour le texte sans IA : le plus petit niveau, jamais aucun.
    ({"fqName": "dbo.p4", "lineCount": 12, "tablesWritten": ["R"], "params": ["@a", "@b", "@c", "@d"]}, "fast"),
    ({"fqName": "dbo.p7", "lineCount": 8, "tablesWritten": ["R"], "params": [f"@p{i}" for i in range(7)]}, "fast"),
    # Un trigger ou une fonction cachent une règle, même courts ; une vue, seulement si elle filtre.
    ({**FEUILLE, "routineType": TRIGGER}, "balanced"), ({**FEUILLE, "routineType": FONCTION}, "fast"),
    ({**FEUILLE, "routineType": VUE, "filtre": True}, "fast"), ({**FEUILLE, "routineType": VUE}, "none"),
    ({"fqName": "dbo.p5", "lineCount": 30, "branches": 2, "raises": ["THROW"], "params": list("abcde")}, "fast")])
def test_niveau_du_modele(x, niveau):
    obtenu, raisons = tier_for(x)
    assert obtenu == niveau and (raisons or niveau == "none")


def test_niveau_jamais_un_nom_de_modele():
    texte = Path(db_tier_router.__file__).read_text(encoding="utf-8").split('"""', 2)[2].lower()
    code = "\n".join(l for l in texte.splitlines() if not l.strip().startswith("#"))
    assert not [m for m in ("claude-", "gpt-", "gemini-", "opus", "sonnet", "haiku") if m in code]


def test_bornes_et_bilan_des_niveaux():
    assert [clamp("deep", "none", "balanced"), clamp("none", "balanced", "deep"), clamp("fast"), clamp("inconnu")] == ["balanced", "balanced", "fast", "deep"]
    plan = plan_tiers([FEUILLE, GARDE, REGLE, CHEF])
    assert plan["counts"] == {"none": 1, "fast": 1, "balanced": 1, "deep": 1} and plan["stats"]["freeShare"] == plan["stats"]["deepShare"] == 0.25
    g = plan_tiers([CHEF], ceiling="balanced")["grades"]["dbo.chef"]
    assert (g["routedTier"], g["tier"], g["clamped"]) == ("deep", "balanced", True)


@pytest.mark.parametrize("type_, famille, agent", [
    (PROC, "procedures", "reverse-sql-analyst"), (FONCTION, "functions", "reverse-sql-function-analyst"),
    ("SQL_INLINE_TABLE_VALUED_FUNCTION", "functions", "reverse-sql-function-analyst"), (VUE, "views", "reverse-sql-view-analyst"),
    (TRIGGER, "triggers", "reverse-sql-trigger-analyst"), ("PACKAGE", "packages", "reverse-sql-analyst"),
    ("PACKAGE BODY", "packages", "reverse-sql-analyst"), ("TYPE_INCONNU", "procedures", "reverse-sql-analyst")])
def test_specialiste_de_chaque_famille(type_, famille, agent):
    assert family_of(type_) == famille and _AGENT_BY_FAMILY[famille] == agent
    assert (Path(db_tier_router.__file__).parents[2] / "agents" / f"{agent}.md").is_file()


def test_contexte_d_entree_jamais_modifie(ctx):
    avant = copy.deepcopy(ctx)
    merge_architect_output(ctx, {"glossary": [{"term": "x", "meaning": "y"}]})
    record_finding(ctx, TVA, {"summary": "x"})
    assert ctx == avant
