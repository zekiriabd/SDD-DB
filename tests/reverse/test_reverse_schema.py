"""Structure lue dans le catalogue : tables, types, clés, contrôles, et une ligne de preuve pour chacun. Porté de SDD_Pro."""
import json

import pytest

from sdd_reverse import db_schema_live as dsl


def col(table, nom, rang, type_, *, longueur=None, precision=None, echelle=None, nul=1, auto=0, calcul=None):
    schema, court = table.split(".")
    return (schema, court, nom, rang, type_, longueur, precision, echelle, nul, None, auto, int(bool(calcul)), calcul)


LIGNES = {
    "columns": [col("dbo.Clients", "Id", 1, "int", auto=1, nul=0), col("dbo.Clients", "Name", 2, "nvarchar", longueur=100, nul=0),
                col("dbo.Clients", "Balance", 3, "decimal", precision=12, echelle=2), col("dbo.Orders", "Id", 1, "int", auto=1, nul=0),
                col("dbo.Orders", "ClientId", 2, "int", nul=0)],
    "primary_keys": [("dbo", "Clients", "PK_Clients", "Id", 1), ("dbo", "Orders", "PK_Orders", "Id", 1)],
    "foreign_keys": [("FK_Orders_Clients", "dbo", "Orders", "ClientId", "dbo", "Clients", "Id")],
    "indexes": [("dbo", "Orders", "IX_Orders_ClientId", "ClientId", 0, 0, 1), ("dbo", "Clients", "UQ_Clients_Name", "Name", 1, 0, 1)],
    "checks": [("dbo", "Clients", "CK_Clients_Balance", "([Balance]>=(0))")]}
TRAVAIL = {"kind": "job", "schema": "msdb", "name": "Nocturne", "detail": "enabled=1 | command=EXEC dbo.usp_Recalcul"}


def construire(objets=(), seul=False, **lignes):
    plus = {k: lignes.pop(k) for k in ("routines", "warnings") if k in lignes}
    return dsl.build_live_schema({**({} if seul else LIGNES), **lignes}, list(objets), project="Ventes", database="Ventes", db_type="sqlserver", **plus)


def table(s, nom):
    return next(e for e in s["entities"] if e["qualifiedName"] == nom)


def test_tables_colonnes_types_cles():
    s = construire()
    assert s["completeness"] == "live" and {e["qualifiedName"] for e in s["entities"]} == {"dbo.Clients", "dbo.Orders"}
    c = {f["name"]: f for f in table(s, "dbo.Clients")["fields"]}
    assert {k: v["type"] for k, v in c.items()} == {"Id": "int", "Name": "nvarchar(50)", "Balance": "decimal(12,2)"}      # 100 octets, 50 caractères
    assert c["Id"]["primaryKey"] and c["Id"]["identity"] and not c["Id"]["nullable"] and not c["Name"]["primaryKey"] and c["Balance"]["nullable"]
    assert s["summary"] | {"tables": 2, "columns": 5, "relations": 1, "checks": 1} == s["summary"]


def test_relations_index_controles():
    s = construire(foreign_keys=[("FK_C", "dbo", "Orders", "K1", "dbo", "Clients", "K1"), ("FK_C", "dbo", "Orders", "K2", "dbo", "Clients", "K2")],
                   indexes=[("dbo", "Orders", "IX_Multi", "A", 0, 0, 1), ("dbo", "Orders", "IX_Multi", "B", 0, 0, 2)])
    assert [(r["name"], r["from"], r["to"]) for r in s["relations"]] == [
        ("FK_C", {"entity": "dbo.Orders", "field": k}, {"entity": "dbo.Clients", "field": k}) for k in ("K1", "K2")]
    assert [(i["columns"], i["unique"]) for i in s["indexes"]] == [(["A", "B"], False)]
    assert [(c["table"], c["definition"]) for c in s["checks"]] == [("dbo.Clients", "([Balance]>=(0))")]


@pytest.mark.parametrize("brut, attendu", [("YES", True), (1, True), ("1", True), (True, True), ("NO", False), (0, False), (None, False)])
def test_oui_et_non_de_chaque_moteur(brut, attendu):
    assert construire(seul=True, columns=[col("s.T", "C", 1, "int", nul=brut)])["entities"][0]["fields"][0]["nullable"] is attendu


@pytest.mark.parametrize("champ, attendu", [
    ({"data_type": "nvarchar", "max_length": -1}, "nvarchar(max)"), ({"data_type": "varchar", "max_length": -1}, "varchar(max)"),
    ({"data_type": "varbinary", "max_length": -1}, "varbinary(max)"), ({"data_type": "nvarchar", "max_length": 100}, "nvarchar(50)"),
    ({"data_type": "int", "max_length": 4}, "int"), ({"data_type": "decimal", "max_length": 9, "precision": 18, "scale": 2}, "decimal(18,2)")])
def test_type_ecrit_comme_dans_la_base(champ, attendu):
    assert dsl._render_type(champ) == attendu


def test_colonne_calculee_et_homonymes():
    f = construire(seul=True, columns=[col("dbo.T", "Total", 1, "decimal", precision=10, echelle=2, calcul="([Qty]*[Price])")])["entities"][0]["fields"][0]
    assert f["computed"] and f["computedDefinition"] == "([Qty]*[Price])"
    s = construire(seul=True, columns=[col("dbo.Orders", "Id", 1, "int"), col("ventes.Orders", "Id", 1, "int")])
    assert len(s["entities"]) == 2 and any("REVERSE_DB_HOMONYM" in w for w in s["parseWarnings"])


def test_catalogue_partiel_ou_vide_c_est_dit():
    s = construire(seul=True, columns=[col("dbo.T", "Id", 1, "int")], warnings=["'checks' : accès refusé"])
    assert len(s["entities"]) == 1 and s["checks"] == [] and all(any(x in w for w in s["parseWarnings"]) for x in ("accès refusé", "primary_keys"))
    s = construire(seul=True)
    assert s["entities"] == [] and "rights" in s["missingPartsHint"][0]


def test_vues_triggers_et_objets_sans_corps():
    s = construire([TRAVAIL, {**TRAVAIL, "name": "Purge"}, {"kind": "sequence", "schema": "dbo", "name": "SeqOrder", "detail": "start=1"}],
                   routines=[{"fqName": "dbo.v", "routineType": "VIEW", "evidence": "a.sql:1-9"}, {"fqName": "dbo.t", "routineType": "SQL_TRIGGER", "evidence": "b.sql:1"},
                             {"fqName": "dbo.p", "routineType": "SQL_STORED_PROCEDURE", "evidence": "c.sql:1"}])
    assert [v["name"] for v in s["views"]] == ["dbo.v"] and [t["name"] for t in s["triggers"]] == ["dbo.t"]
    assert s["summary"]["catalogObjectsByKind"] == {"job": 2, "sequence": 1}


def test_chaque_preuve_vise_sa_ligne(tmp_path):
    s = dsl.write_live_schema(tmp_path, construire([TRAVAIL]))
    c = table(s, "dbo.Clients")
    assert c["snapshotFile"] == ".sys/schema-snapshot/dbo.Clients.sql"
    texte = (tmp_path / c["snapshotFile"]).read_text(encoding="utf-8")
    assert c["evidence"] == [f"{c['snapshotFile']}:1-{len(texte.splitlines())}"]
    assert all(x in texte for x in ("PRIMARY KEY", "IDENTITY", "UNIQUE UQ_Clients_Name", "CK_Clients_Balance", "Never executed"))
    for x, mots in [*((f, [f["name"]]) for f in c["fields"]), (s["catalogObjects"][0], ["Nocturne", "usp_Recalcul"])]:
        f, n = x["evidence"].rsplit(":", 1)
        assert all(m in (tmp_path / f).read_text(encoding="utf-8").splitlines()[int(n) - 1] for m in mots), x["name"]
    ecrit = json.loads((tmp_path / ".sys/db-schema.json").read_text(encoding="utf-8"))
    assert ecrit["completeness"] == "live" and ecrit["summary"]["tables"] == 2 and {"parseWarnings", "missingPartsHint", "databaseType"} <= set(ecrit)
