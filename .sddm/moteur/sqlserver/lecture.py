"""Lecture de la structure réelle d'une base jetable, depuis le catalogue sys.*.

Le résultat est sérialisable en JSON et identique pour deux bases de même
structure :
- les listes sont triées, sauf les colonnes de table et de clé, dont l'ordre
  fait partie de la structure ;
- un nom de contrainte généré par SQL Server (PK__Client__3213E83F...) change à
  chaque création : il est rendu par None.

Les expressions (défaut, CHECK, filtre, calcul) sont celles du catalogue, donc
réécrites par SQL Server : `Age >= 18` est rendu `([Age]>=(18))`.
"""

from __future__ import annotations

import json
from typing import Any

from moteur.sqlserver.connexion import connecter

_TABLES = """
SELECT t.object_id, s.name AS [schema], t.name AS nom
FROM sys.tables t
JOIN sys.schemas s ON s.schema_id = t.schema_id
WHERE t.is_ms_shipped = 0
"""

# `base` donne le type système d'un type alias ; il est absent pour un type CLR.
_COLONNES = """
SELECT c.object_id, c.name AS nom, COALESCE(base.name, ty.name) AS type_base,
       CASE WHEN ty.is_user_defined = 1 THEN SCHEMA_NAME(ty.schema_id) + '.' + ty.name END AS alias,
       c.max_length, c.precision, c.scale, c.is_nullable,
       NULLIF(c.collation_name, CONVERT(sysname, DATABASEPROPERTYEX(DB_NAME(), 'Collation'))) AS classement,
       dc.name AS defaut_nom, dc.is_system_named AS defaut_auto, dc.definition AS defaut,
       CAST(ic.seed_value AS decimal(38, 0)) AS depart,
       CAST(ic.increment_value AS decimal(38, 0)) AS increment,
       cc.definition AS calcul, cc.is_persisted
FROM sys.columns c
JOIN sys.types ty ON ty.user_type_id = c.user_type_id
LEFT JOIN sys.types base ON base.user_type_id = c.system_type_id
LEFT JOIN sys.default_constraints dc
       ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
LEFT JOIN sys.identity_columns ic
       ON ic.object_id = c.object_id AND ic.column_id = c.column_id
LEFT JOIN sys.computed_columns cc
       ON cc.object_id = c.object_id AND cc.column_id = c.column_id
ORDER BY c.object_id, c.column_id
"""

# Une ligne par colonne d'index ; les clés PK et UNIQUE passent aussi par ici.
_INDEX = """
SELECT i.object_id, i.index_id, i.name AS nom, i.type_desc, i.is_unique,
       i.is_primary_key, i.is_unique_constraint, i.is_disabled, i.filter_definition,
       kc.is_system_named AS nom_auto, c.name AS colonne,
       ic.key_ordinal, ic.is_descending_key, ic.is_included_column
FROM sys.indexes i
JOIN sys.index_columns ic ON ic.object_id = i.object_id AND ic.index_id = i.index_id
JOIN sys.columns c ON c.object_id = ic.object_id AND c.column_id = ic.column_id
LEFT JOIN sys.key_constraints kc
       ON kc.parent_object_id = i.object_id AND kc.unique_index_id = i.index_id
WHERE i.is_hypothetical = 0
ORDER BY i.object_id, i.index_id, ic.key_ordinal, ic.index_column_id
"""

_CLES_ETRANGERES = """
SELECT fk.parent_object_id AS object_id, fk.object_id AS fk_id, fk.name AS nom,
       fk.is_system_named AS nom_auto, fk.is_disabled,
       fk.delete_referential_action_desc AS on_delete,
       fk.update_referential_action_desc AS on_update,
       pc.name AS colonne, rs.name AS schema_cible, rt.name AS table_cible,
       rc.name AS colonne_cible
FROM sys.foreign_keys fk
JOIN sys.foreign_key_columns fkc ON fkc.constraint_object_id = fk.object_id
JOIN sys.columns pc
     ON pc.object_id = fkc.parent_object_id AND pc.column_id = fkc.parent_column_id
JOIN sys.tables rt ON rt.object_id = fkc.referenced_object_id
JOIN sys.schemas rs ON rs.schema_id = rt.schema_id
JOIN sys.columns rc
     ON rc.object_id = fkc.referenced_object_id AND rc.column_id = fkc.referenced_column_id
ORDER BY fk.object_id, fkc.constraint_column_id
"""

_CHECKS = """
SELECT parent_object_id AS object_id, name AS nom, is_system_named AS nom_auto,
       definition, is_disabled
FROM sys.check_constraints
"""

_TRIGGERS = """
SELECT tr.parent_id AS object_id, tr.object_id AS trigger_id, tr.name AS nom,
       tr.is_disabled, tr.is_instead_of_trigger, te.type_desc AS evenement
FROM sys.triggers tr
JOIN sys.trigger_events te ON te.object_id = tr.object_id
WHERE tr.parent_class = 1
"""


def lire_structure(base: str) -> dict[str, Any]:
    """Rend `{"tables": [...]}`. Toute erreur de lecture est levée : une
    structure partielle fausserait la comparaison."""
    connexion = connecter(base)
    try:
        lignes = {nom: _lignes(connexion, sql) for nom, sql in (
            ("tables", _TABLES), ("colonnes", _COLONNES), ("index", _INDEX),
            ("fk", _CLES_ETRANGERES), ("checks", _CHECKS), ("triggers", _TRIGGERS))}
    finally:
        connexion.close()

    tables = {
        t["object_id"]: {
            "schema": t["schema"], "nom": t["nom"], "colonnes": [],
            "cle_primaire": None, "cles_etrangeres": [], "uniques": [],
            "index": [], "checks": [], "triggers": [],
        }
        for t in lignes["tables"]
    }
    # Le catalogue contient aussi les colonnes et index des vues et objets système.
    for nom in ("colonnes", "index", "fk", "checks", "triggers"):
        lignes[nom] = [x for x in lignes[nom] if x["object_id"] in tables]

    for c in lignes["colonnes"]:
        tables[c["object_id"]]["colonnes"].append(_colonne(c))
    _ajouter_index(tables, lignes["index"])
    _ajouter_cles_etrangeres(tables, lignes["fk"])
    for k in lignes["checks"]:
        tables[k["object_id"]]["checks"].append({
            "nom": _nom(k), "definition": k["definition"], "active": not k["is_disabled"]})
    _ajouter_triggers(tables, lignes["triggers"])

    for table in tables.values():
        for section in ("cles_etrangeres", "uniques", "index", "checks", "triggers"):
            table[section].sort(key=_cle_de_tri)
    return {"tables": sorted(tables.values(), key=lambda t: (t["schema"], t["nom"]))}


def _lignes(connexion, sql: str) -> list[dict[str, Any]]:
    curseur = connexion.cursor().execute(sql)
    noms = [d[0] for d in curseur.description]
    return [dict(zip(noms, ligne)) for ligne in curseur.fetchall()]


def _nom(ligne: dict[str, Any]) -> str | None:
    return None if ligne["nom_auto"] else ligne["nom"]


def _cle_de_tri(element: dict[str, Any]) -> tuple[str, str]:
    # Le contenu départage les contraintes sans nom.
    return element["nom"] or "", json.dumps(element, sort_keys=True)


def _type(c: dict[str, Any]) -> str:
    base, longueur = c["type_base"], c["max_length"]
    if base in ("decimal", "numeric"):
        return f"{base}({c['precision']},{c['scale']})"
    if base in ("datetime2", "datetimeoffset", "time"):
        return f"{base}({c['scale']})"
    if base in ("char", "varchar", "binary", "varbinary", "nchar", "nvarchar"):
        if longueur == -1:
            return f"{base}(max)"
        # max_length est en octets : 2 par caractère Unicode.
        return f"{base}({longueur // 2 if base.startswith('n') else longueur})"
    return base


def _colonne(c: dict[str, Any]) -> dict[str, Any]:
    return {
        "nom": c["nom"],
        "type": _type(c),
        "type_alias": c["alias"],
        "null": c["is_nullable"],
        "defaut": None if c["defaut"] is None else {
            "nom": None if c["defaut_auto"] else c["defaut_nom"],
            "definition": c["defaut"]},
        "identity": None if c["depart"] is None else {
            "depart": int(c["depart"]), "increment": int(c["increment"])},
        "calculee": None if c["calcul"] is None else {
            "definition": c["calcul"], "persistee": c["is_persisted"]},
        **({"classement": c["classement"]} if c["classement"] else {}),    # absent : celui de la base
    }


def _ajouter_index(tables: dict[int, dict], lignes: list[dict[str, Any]]) -> None:
    index: dict[tuple[int, int], dict[str, Any]] = {}
    for x in lignes:
        cle = (x["object_id"], x["index_id"])
        if cle not in index:
            table = tables[x["object_id"]]
            element = index[cle] = {
                "nom": _nom(x), "type": x["type_desc"], "colonnes": []}
            if x["is_primary_key"]:
                table["cle_primaire"] = element
            elif x["is_unique_constraint"]:
                table["uniques"].append(element)
            else:
                element.update(unique=x["is_unique"], filtre=x["filter_definition"],
                               incluses=[], actif=not x["is_disabled"])
                table["index"].append(element)
        if x["is_included_column"]:
            index[cle]["incluses"].append(x["colonne"])
        elif x["key_ordinal"]:    # 0 : colonne de partitionnement ajoutée par le moteur
            index[cle]["colonnes"].append({
                "nom": x["colonne"], "sens": "DESC" if x["is_descending_key"] else "ASC"})
    for element in index.values():
        element.get("incluses", []).sort()    # ordre sans effet dans SQL Server


def _ajouter_cles_etrangeres(tables: dict[int, dict], lignes: list[dict[str, Any]]) -> None:
    cles: dict[int, dict[str, Any]] = {}
    for f in lignes:
        if f["fk_id"] not in cles:
            cles[f["fk_id"]] = {
                "nom": _nom(f), "colonnes": [],
                "schema_cible": f["schema_cible"], "table_cible": f["table_cible"],
                "colonnes_cibles": [],
                "on_delete": f["on_delete"].replace("_", " "),
                "on_update": f["on_update"].replace("_", " "),
                "active": not f["is_disabled"],
            }
            tables[f["object_id"]]["cles_etrangeres"].append(cles[f["fk_id"]])
        cles[f["fk_id"]]["colonnes"].append(f["colonne"])
        cles[f["fk_id"]]["colonnes_cibles"].append(f["colonne_cible"])


def _ajouter_triggers(tables: dict[int, dict], lignes: list[dict[str, Any]]) -> None:
    triggers: dict[int, dict[str, Any]] = {}
    for t in lignes:
        if t["trigger_id"] not in triggers:
            triggers[t["trigger_id"]] = {
                "nom": t["nom"], "evenements": [],
                "instead_of": t["is_instead_of_trigger"], "actif": not t["is_disabled"]}
            tables[t["object_id"]]["triggers"].append(triggers[t["trigger_id"]])
        triggers[t["trigger_id"]]["evenements"].append(t["evenement"])
    for trigger in triggers.values():
        trigger["evenements"].sort()
