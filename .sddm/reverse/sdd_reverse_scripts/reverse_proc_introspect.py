"""Inventaire d'une base lue : objets regroupés en modules, numérotés, et vagues d'analyse.
Repris de SDD_Pro (reverse_proc_introspect.py).

Un objet SQL donne une User Story. Un module regroupe les objets d'un même sujet : il ne sert qu'à numéroter les fichiers.
"""

from __future__ import annotations

import os
import re
import time

from sdd_reverse.conn_string import ConnStringError
from sdd_reverse.db_tier_router import tier_for
from sdd_reverse.proc_module_clusterer import cluster_with_report
from sdd_reverse.sql_body_analyzer import complexity_reasons, confidence_with_graph

def _us_name(p: dict) -> str:
    """Le nom SQL de l'objet, rendu lisible. Aucun verbe français n'en est tiré : `usp_Client_Delete` ne supprime peut-être rien."""
    return re.sub(r"[\W_]+", "-", p.get("name") or p["fqName"].split(".")[-1]).strip("-") or "Objet"


def _unique_us_name(candidate: str, taken: set[str]) -> str:
    """Un nom par user story du module : `a_b` et `a-b`, ou le même nom dans deux schémas, se départagent par un numéro."""
    pris, i = {x.lower() for x in taken}, 2
    if candidate.lower() not in pris:
        return candidate
    while f"{candidate}-{i}".lower() in pris:
        i += 1
    return f"{candidate}-{i}"


def _lang_cap(language_id: str) -> str:
    """Plafond de confiance : les quatre langages SQL pris en charge se lisent directement."""
    return "high" if language_id in ("tsql", "plpgsql", "plsql", "mysql") else "medium"


def _deja_places(prior: dict | None) -> dict[str, dict]:
    """`{fqName: {module, usIndex, usName}}` de tout objet déjà numéroté, même disparu : il reprendra son numéro s'il revient."""
    out = dict((prior or {}).get("_places") or {})
    for u in (prior or {}).get("units", []):
        for i, p in enumerate(u.get("procedures", [])):
            out[p["fqName"]] = {"module": u["suggestedName"], "usIndex": p.get("usIndex", i + 1), "usName": p.get("usName", "")}
    return out


def build_inventory(introspection: dict, *, project: str, prior: dict | None = None) -> dict:
    """Cluster procedures into modules and (re)allocate (n, Name) per module.

    When `prior` is given, an object keeps its module, number and name, whatever
    the clustering now says: `usp_Client_Get` ajoutée après coup ne déplace pas
    `usp_ClientAdresse_Get`. Only new objects get fresh allocations.
    """
    procs = introspection.get("procedures", [])
    routines = [
        {"name": p["fqName"], "schema": p.get("schema"),
         "signals": {"tablesWritten": p.get("tablesWritten", []),
                     "tablesRead": p.get("tablesRead", []),
                     "calls": p.get("callsProcs", [])},
         "_proc": p}
        for p in procs
    ]
    # Clustering strategy (audit 2026-08-25). Default is AUTO: try the naming
    # heuristic, measure whether it actually groups anything, and fall back to
    # dependency cohesion when the database has no parseable convention. Two
    # escape hatches remain for a Tech Lead who knows better than the heuristic:
    #   SDD_REVERSE_CLUSTER_COHESION=1 → always cohesion
    #   SDD_REVERSE_CLUSTER_NAMING=1   → always naming (disables the fallback)
    def _flag(name: str) -> bool:
        return os.environ.get(name, "").lower() in ("1", "true", "yes", "on")

    if _flag("SDD_REVERSE_CLUSTER_COHESION"):
        strategy: bool | None = True
    elif _flag("SDD_REVERSE_CLUSTER_NAMING"):
        strategy = False
    else:
        strategy = None                      # AUTO
    regroupes, cluster_report = cluster_with_report(routines, use_cohesion=strategy)
    places, modules = _deja_places(prior), {}
    for module, members in regroupes.items():
        for x in members:
            modules.setdefault(places.get(x["name"], {}).get("module", module), []).append(x)

    # Dependency-aware execution plan (audit 2026-08-26). Computed ONCE for the
    # whole database, then projected onto each procedure record: the wave it
    # belongs to, who calls it, what it calls that could not be resolved. This
    # is what lets the orchestrator dispatch callees before their callers, and
    # what lets the complexity rubric see composition.
    from sdd_reverse.db_wave_planner import plan_waves
    plan = plan_waves(procs)
    plan_metrics = plan.get("metrics", {})
    called_by: dict[str, list[str]] = {}
    for edge in plan.get("edges", []):
        called_by.setdefault(str(edge["to"]), []).append(str(edge["from"]))

    prior_names: dict[str, str] = (prior or {}).get("_allocatedNames", {})       # name -> uid
    prior_alloc: dict[str, int] = (prior or {}).get("_featAllocations", {})      # uid -> n
    prior_uid_nums = [int(u.split("-")[1]) for u in prior_alloc if u.startswith("U-")]
    next_uid = (max(prior_uid_nums) if prior_uid_nums else 0) + 1
    # Un numéro déjà donné ne se réutilise jamais, même si son module a disparu de la base.
    next_n = max([int((prior or {}).get("_lastModuleNumber", 0)), *prior_alloc.values()], default=0) + 1

    units = []
    feat_allocations: dict[str, int] = dict(prior_alloc)
    allocated_names: dict[str, str] = dict(prior_names)
    order = {"low": 0, "medium": 1, "high": 2}

    for module, members in sorted(modules.items()):
        # Reuse prior allocation for a module that already exists (stability).
        if module in prior_names:
            uid = prior_names[module]
            name = module
            n = prior_alloc.get(uid, next_n)
        else:
            name = module
            uid = f"U-{next_uid}"
            next_uid += 1
            n = next_n
            next_n += 1
        feat_allocations[uid] = n
        allocated_names[name] = uid

        ici = [x for x in places.values() if x["module"] == name]
        next_m = max((x["usIndex"] for x in ici), default=0) + 1

        unit_procs = []
        evidence_files = []
        min_conf = "high"
        taken_names: set[str] = {x["usName"] for x in ici}
        for r in members:
            p = r["_proc"]
            pm = plan_metrics.get(p["fqName"], {})
            # An unresolved callee or a recursive cycle means the body is not a
            # complete account of its own behaviour — the User Story cannot be
            # `high`, and the REVERSE-GATE must see that.
            conf = confidence_with_graph(p.get("confidenceEstimate", "high"), pm)
            if order.get(conf, 0) < order.get(min_conf, 2):
                min_conf = conf
            evidence_files.append(p.get("snapshotFile", ""))
            place = places.get(p["fqName"])
            if place is None:
                place = {"module": name, "usIndex": next_m, "usName": _unique_us_name(_us_name(p), taken_names)}
                places[p["fqName"]] = place
                taken_names.add(place["usName"])
                next_m += 1
            record = {
                "spId": p["id"],
                "fqName": p["fqName"],
                "routineType": p.get("routineType", ""),
                "usIndex": place["usIndex"],
                "usName": place["usName"],
                "evidence": p.get("evidence", ""),
                "confidence": conf,
                "encrypted": p.get("encrypted", False),
                "dynamicSql": p.get("dynamicSql", False),
                "branches": p.get("branches", 0),
                "cursors": p.get("cursors", 0),
                "filtre": p.get("filtre", False),
                "ddl": p.get("ddl", False),
                "projection": p.get("projection"),
                # M2 — the complexity rubric now weighs volume and contract
                # width, so they must travel with the unit record.
                "lineCount": p.get("lineCount", 0),
                "params": p.get("params", []),
                "tablesWritten": p.get("tablesWritten", []),
                "tablesRead": p.get("tablesRead", []),
                "writeKinds": p.get("writeKinds", {}),
                "raises": p.get("raises", []),
                "hasTransaction": p.get("hasTransaction", False),
                # Graph facts — the call was always extracted, never carried.
                "callsProcs": p.get("callsProcs", []),
                "calledBy": sorted(called_by.get(p["fqName"], [])),
                "wave": pm.get("wave", 0),
                "fanIn": pm.get("fanIn", 0),
                "fanOut": pm.get("fanOut", 0),
                "sccId": pm.get("sccId"),
                "recursive": bool(pm.get("recursive")),
                "unresolvedCallees": list(pm.get("unresolvedCallees") or []),
            }
            # Carry the routing decision AND its justification into the
            # inventory, so build_proc_us, the US banner and the audit trail all
            # agree on why an LLM was (or was not) spent on this object.
            reasons = complexity_reasons(record)
            record["complexity"] = "simple" if p.get("encrypted") else (
                "complex" if reasons else "simple")
            record["complexityReasons"] = reasons
            # Which model tier this object is worth (audit 2026-08-26). A TIER,
            # never a model name: the mapping tier -> model belongs to the active
            # provider (.sdd/providers/*.yaml `tier_map`), so the same rubric
            # routes correctly on Anthropic, Google or OpenAI.
            tier, tier_reasons = tier_for(record)
            record["modelTier"] = tier
            record["modelTierReasons"] = tier_reasons
            unit_procs.append(record)

        units.append({
            "id": uid,
            "label": f"Module {module} ({len(members)} procédure(s))",
            "suggestedName": name,
            "language": introspection.get("languageId", "tsql"),
            "kind": "db-module",
            "source": "db-reverse",
            "confidenceEstimate": min_conf,
            "evidenceFiles": [e for e in evidence_files if e],
            "procedures": unit_procs,
        })

    return {
        "schemaVersion": 1,
        "project": project,
        "source": "db-reverse",
        "databaseType": introspection.get("databaseType"),
        "primaryLanguage": introspection.get("languageId", "tsql"),
        "scanDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "languagesDetected": [
            {"id": introspection.get("languageId", "tsql"), "confidence": "high"}
        ],
        "units": units,
        "_featAllocations": feat_allocations,
        "_allocatedNames": allocated_names,
        "_lastModuleNumber": next_n - 1,
        "_places": places,
        "legacyMtimeMax": int(time.time()),
        "_introspectionSummary": introspection.get("summary", {}),
        # How the modules were decided — naming vs dependency cohesion,
        # with the measured fragmentation that drove the choice.
        "_clusteringReport": cluster_report,
        # Dispatch order for the LLM rung: callees strictly before callers.
        "_executionPlan": {
            "waves": plan.get("waves", []),
            "components": plan.get("components", []),
            "unresolvedCallees": plan.get("unresolvedCallees", {}),
            "stats": plan.get("stats", {}),
        },
    }


def _clustering_summary(report: dict) -> str:
    """One-clause French summary of HOW the modules were decided.

    Audit 2026-08-25: the strategy, the fragmentation that drove it and the
    sub-object folds were written to `_clusteringReport` in the inventory JSON
    and nowhere else. A Tech Lead reading the chat had no way to know that his
    FEATs came from the dependency graph rather than from the object names —
    the single most consequential decision of the whole DB reverse, since it
    determines the FEAT découpage. `rules/output-protocol.md §6` allows exactly
    this: a business-level result clause on the existing 1-line update.
    """
    strategy = (report or {}).get("strategy", "")
    frag = (report or {}).get("fragmentation")
    merges = len((report or {}).get("subObjectMerges") or {})
    fold = f", {merges} sous-objet(s) rattaché(s)" if merges else ""
    if strategy == "cohesion":
        detail = (f" (fragmentation {frag:.2f})"
                  if isinstance(frag, (int, float)) else "")
        return f"regroupement par cohésion — nommage inexploitable{detail}"
    if (report or {}).get("degraded"):
        detail = (f" {frag:.2f}" if isinstance(frag, (int, float)) else "")
        return (f"regroupement par nommage — dégradé, fragmentation{detail} "
                f"et la cohésion ne fait pas mieux{fold}")
    return f"regroupement par nommage{fold}"


#: Secret embarqué dans une chaîne de connexion passée en argv.
_ARGV_SECRET_RE = re.compile(
    r"(?:^|[;\s])(?:password|pwd)\s*=\s*[^;\s]"      # ADO.NET / ODBC / libpq
    r"|[?&]password=[^&\s]"                           # JDBC / URI query
    r"|://[^/@\s:]+:[^@\s]+@"                         # URI user:pass@
    r"|^[^/@\s:]+/[^@\s]+@",                          # Oracle user/pass@
    re.IGNORECASE,
)

REFUS_SECRET = ("la chaîne de connexion contient un mot de passe : l'utilisateur l'écrit lui-même dans ~/.sddm/connexions.env, "
                "jamais en argument")


def refuser_secret(chaine: str) -> str:
    """Un mot de passe en argument finit dans l'historique du terminal et dans la conversation avec l'IA."""
    if _ARGV_SECRET_RE.search(chaine):
        raise ConnStringError(REFUS_SECRET)
    return chaine
