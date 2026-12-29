"""Catalogues fabriqués pour les tests du reverse : aucune base, aucun pilote, aucun réseau."""
from sdd_reverse import db_introspect as dbi
from sdd_reverse.dialects import ROUTINE_COLUMNS, get_dialect

PROC, FONCTION, VUE, TRIGGER = "SQL_STORED_PROCEDURE", "SQL_SCALAR_FUNCTION", "VIEW", "SQL_TRIGGER"


def ligne(nom: str, type_: str, corps: str | None, chiffre: bool = False) -> tuple:
    """Une ligne de catalogue, dans l'ordre que rendent les requêtes des dialectes."""
    schema, _, court = nom.rpartition(".")
    x = {"schema": schema or "dbo", "name": court, "routine_type": type_, "definition": corps, "modified": None, "is_encrypted": int(chiffre)}
    return tuple(x[c] for c in ROUTINE_COLUMNS)


def introspection(lignes: list[tuple], moteur: str = "sqlserver", **plus) -> dict:
    return dbi.build_introspection(lignes, get_dialect(moteur), server="h", database="Ventes", **plus)


def objet(nom: str, type_: str = PROC, **k) -> dict:
    """Un objet déjà lu, tel que db-introspection.json le garde."""
    schema, court = nom.split(".", 1)
    n = k.get("lignes", 20)
    return {"fqName": nom, "schema": schema, "name": court, "routineType": type_, "encrypted": False, "lineCount": n,
            "params": k.get("params", []), "tablesRead": k.get("lit", []), "tablesWritten": k.get("ecrit", []), "writeKinds": k.get("verbes", {}),
            "callsProcs": k.get("appelle", []), "branches": k.get("branches", 0), "cursors": 0, "raises": k.get("erreurs", []),
            "hasTransaction": k.get("transaction", False), "hasTryCatch": False, "dynamicSql": False,
            "projection": k.get("projection"), "snapshotFile": f".sys/proc-snapshot/{nom}.sql", "evidence": f".sys/proc-snapshot/{nom}.sql:1-{n}", "confidenceEstimate": "high"}


def lecture(*objets: dict) -> dict:
    return {"schemaVersion": 1, "databaseType": "sqlserver", "languageId": "tsql", "database": "Ventes", "procedures": list(objets)}
