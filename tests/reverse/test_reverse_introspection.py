"""Du catalogue à l'instantané : un fichier par objet, homonymes, lecture limitée, fusion. Porté de SDD_Pro, et complété."""
import json

import pytest
from outils_reverse import FONCTION, PROC, introspection, ligne

from sdd_reverse import db_introspect as dbi
from sdd_reverse.conn_string import DbConfig
from sdd_reverse.object_filter import ObjectFilter

INSERER = "CREATE PROCEDURE dbo.usp_Contact_Insert @Nom nvarchar(100), @Id int OUTPUT AS\nBEGIN\n  INSERT INTO Contacts (Nom) VALUES (@Nom);\n  EXEC dbo.usp_Tracer;\nEND\n"
DYNAMIQUE = "CREATE PROCEDURE dbo.usp_Etat @f nvarchar(max) AS\nEXEC sp_executesql @f;\n"
TTC = [ligne("public.fn_ttc", FONCTION, f"CREATE FUNCTION fn_ttc({a}) RETURNS numeric AS $$ SELECT 1 $$") for a in ("ht numeric, taux numeric", "ht numeric")]


def noms(lignes):
    return [r[1] for r in dbi.distinct_names(lignes)]


def test_un_fichier_par_objet_et_corps_chiffre_signale(tmp_path):
    m = introspection([ligne("dbo.usp_Contact_Insert", PROC, INSERER), ligne("dbo.usp_Etat", PROC, DYNAMIQUE), ligne("dbo.usp_Secret", PROC, None, chiffre=True)])
    assert m["summary"] == {"proceduresCount": 3, "encryptedCount": 1} and m["callGraph"][0] == {"from": "dbo.usp_Contact_Insert", "to": "dbo.usp_Tracer"}
    ecrit = dbi.write_snapshot(tmp_path, m)
    a, b, c = ecrit["procedures"]
    assert a["evidence"] == ".sys/proc-snapshot/dbo.usp_Contact_Insert.sql:1-5" and (tmp_path / a["snapshotFile"]).read_text(encoding="utf-8") == INSERER
    assert [x["confidenceEstimate"] for x in (a, b, c)] == ["high", "medium", "low"] and c["encrypted"] and c["bodyHash"] == ""
    assert "[REVERSE_PROC_ENCRYPTED]" in (tmp_path / c["snapshotFile"]).read_text(encoding="utf-8")
    assert "_body" not in json.dumps(ecrit) and not (tmp_path / ".sys/db-introspection.json").exists(), "le pilote l'écrit, en dernier"


@pytest.mark.parametrize("nom", ["dbo.../../../evasion", "dbo.a/b:c", "dbo.CON"])
def test_nom_sql_ne_sort_jamais_du_dossier(tmp_path, nom):
    schema, court = nom.split(".", 1)
    p = tmp_path / "projet"
    dbi.write_snapshot(p, introspection([(schema, court, PROC, "SELECT 1", None, 0)]))
    assert [x.name for x in tmp_path.iterdir()] == ["projet"] and len(list((p / ".sys/proc-snapshot").iterdir())) == 1


def test_homonymes_nommes_dans_un_ordre_stable(tmp_path):
    assert noms(TTC) == ["fn_ttc__2", "fn_ttc"] and noms(TTC[::-1]) == ["fn_ttc", "fn_ttc__2"]          # l'ordre du catalogue n'y change rien
    m = dbi.write_snapshot(tmp_path, introspection(TTC, "postgresql"))
    assert len({x["snapshotFile"] for x in m["procedures"]}) == len(list((tmp_path / ".sys/proc-snapshot").iterdir())) == 2


def test_homonymes_casse_et_suffixe_deja_pris():
    r = noms([ligne("dbo.Lire", PROC, "a"), ligne("dbo.LIRE", PROC, "b"), ligne("dbo.lire__2", PROC, "c")])
    assert len({x.lower() for x in r}) == 3 and "lire__2" in r


def test_lecture_limitee_garde_le_nom_de_la_lecture_entiere(monkeypatch, tmp_path):
    """Limitée à un objet, la surcharge garde son suffixe : sans cela elle remplacerait l'autre."""
    class Session:
        rollback = close = lambda self: None
    monkeypatch.setattr(dbi, "connect", lambda *_: Session())
    monkeypatch.setattr(dbi, "fetch_rows", lambda *_a, **_k: list(TTC))
    for f in ("fetch_dependency_rows", "fetch_param_rows"):
        monkeypatch.setattr(dbi, f, lambda *_: [])
    m = dbi.introspect(DbConfig(db_type="postgresql", host="h", name="b"), tmp_path, with_schema=False, obj_filter=ObjectFilter(limit=1))
    assert [x["fqName"] for x in m["procedures"]] == ["public.fn_ttc__2"] and m["objectFilter"]["dropped"] == 1


def test_fusion_complete_et_droit_retrouve(tmp_path):
    a = dbi.write_snapshot(tmp_path, introspection([ligne("dbo.b", PROC, None), ligne("dbo.c", PROC, "SELECT 1")]))
    assert a["encryptedProcedures"] == ["dbo.b"]
    m = dbi.merge_introspection(a, dbi.write_snapshot(tmp_path, introspection([ligne("dbo.b", PROC, "SELECT 2"), ligne("dbo.a", PROC, "EXEC dbo.b")])))
    assert [(x["id"], x["fqName"]) for x in m["procedures"]] == [("SP-1", "dbo.a"), ("SP-2", "dbo.b"), ("SP-3", "dbo.c")]
    assert m["encryptedProcedures"] == [] and m["summary"] == {"proceduresCount": 3, "encryptedCount": 0} and {"from": "dbo.a", "to": "dbo.b"} in m["callGraph"]
