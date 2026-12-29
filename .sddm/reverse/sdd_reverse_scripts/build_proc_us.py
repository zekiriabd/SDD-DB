"""User Story d'un objet SQL trivial, écrite sans IA. Repris de SDD_Pro (build_proc_us.py).

Un objet SQL donne une User Story. Dépenser une IA sur un SELECT de trois lignes n'apporte rien : l'objet jugé
trivial (une lecture simple, sans filtre ni calcul) est décrit ici, et marqué `extraction: templated`. Les autres vont au spécialiste de leur famille.
"""

from __future__ import annotations


# Which specialist owns each family of SQL object. The angle differs by
# family — an operation, a reusable calculation, a projection, an invariant —
# so the agent differs too. Exception assumée : les packages Oracle sont
# possédés par le proc-analyst (1 package = 1 US, un package est un faisceau
# d'opérations — même angle qu'une procédure, pas une cinquième spécialité).
_AGENT_BY_FAMILY = {
    "procedures": "reverse-sql-analyst",
    "functions": "reverse-sql-function-analyst",
    "views": "reverse-sql-view-analyst",
    "triggers": "reverse-sql-trigger-analyst",
    "packages": "reverse-sql-analyst",
}


def build_us(proc: dict, *, module: str, n: int, lang: str, params: list) -> str:
    """Deux cas seulement : un corps illisible, ou une lecture simple prouvée par `projection`. Rien n'est tiré du nom de l'objet."""
    fq, m, ev, conf = proc["fqName"], proc["usIndex"], proc.get("evidence", "unknown:1"), proc.get("confidence", "high")
    kind = "vue" if "VIEW" in str(proc.get("routineType") or "").upper() else "objet"
    if proc.get("encrypted"):
        titre = f"Objet illisible {fq}"
        note = "**Corps indisponible, chiffré ou droit manquant : à compléter par une personne qui le connaît.**"
        story = f"En tant que **équipe qui reprend la base**, je veux **savoir ce que fait `{fq}`**, afin de **compléter cette user story**."
        ac = (f"- AC-1: Given `{fq}`, dont le corps est illisible, when on le lit, then son comportement reste inconnu et rien n'est inventé. "
              f"<!-- evidence: {ev} --> <!-- confidence: low -->")
        lit = "inconnu"
        ecrit = "inconnu"
    else:
        x = proc["projection"]
        source, tri = x["source"], f", triées par {x['tri']}" if x["tri"] else ""
        colonnes = "toutes les colonnes" if x["colonnes"] == ["*"] else ", ".join(x["colonnes"])
        titre = f"Lire {source} par {fq}"
        note = "Le corps lit des colonnes d'une seule source, sans filtre, sans calcul et sans écriture : ce texte dit cela, et rien de plus."
        story = f"En tant que **utilisateur de `{fq}`**, je veux **lire {source}**, afin de **disposer de ses lignes telles qu'elles sont enregistrées**."
        ac = (f"- AC-1: Given des lignes dans {source}, when `{fq}` est utilisé, then toutes ces lignes sont rendues{tri}, avec : {colonnes}. "
              f"<!-- evidence: {ev} --> <!-- confidence: {conf} -->")
        lit = source
        ecrit = "aucune"
    pdesc = ", ".join(f"{x.get('name', '?')} {x.get('type', '')}".strip() + (" OUTPUT" if x.get("output") else "") for x in params) or "aucun"
    return f"""---
ID: {n}-{m}-{proc['usName']}
Module: {n}-{module}
generated-by: sdd-db-reverse
source-proc: {fq}
source-object-type: {proc.get('routineType') or 'SQL_STORED_PROCEDURE'}
language-detected: {lang}
Confidence: {conf}
extraction: templated
Status: Draft
---

# US-{m}: {titre}

> ⚠️ User Story écrite **sans IA** depuis {'la vue' if kind == 'vue' else "l'objet"} `{fq}` ({lang}, lecture seule). Comportement OBSERVÉ.
> {note}

## Story

{story}

## Acceptance Criteria

{ac}

## Data Effects (plomberie démotée)

- Lit : {lit}
- Écrit : {ecrit}
- Paramètres : {pdesc}
- Lignes de corps : {proc.get('lineCount', 0)}

## Dependencies

- Appelle : {', '.join(proc.get('callsProcs') or []) or ('inconnu' if proc.get('encrypted') else 'aucun')}
- Appelé par : {', '.join(proc.get('calledBy') or []) or 'aucun'}

## Hypothèses métier

- aucune <!-- kind: hypothesis -->
"""
