"""Le modèle conceptuel d'une base existante, tiré de son catalogue. Sans IA.

Les tables deviennent des entités, les clés étrangères des associations, une table qui ne fait que relier en devient une aussi. Les cardinalités disent
ce que la base **impose** : une colonne vide permise donne 0, et le côté « plusieurs » commence toujours à 0, car une base ne sait pas exiger plus.
Ce que le catalogue laisse voir de suspect (pas de clé, lien sans contrainte) est dit à part : une question, jamais une correction.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moteur import dessin, notation  # noqa: E402

PAR_DESSIN = 30         # au-delà, un dessin ne se lit plus : la base est découpée en groupes de tables liées
COURT = 40
FICHE = "modele-existant.md"
BANALES = {"id", "code", "nom", "name", "numero", "type", "statut", "status", "date", "libelle", "label", "version"}


def construire(schema: dict) -> dict:
    """{mcd, dico, constats, noms} : `mcd` et `dico` au format des projets de conception, pour le même dessin."""
    entites, manque = schema.get("entities", []), _illisible(schema)
    court = Counter(e["name"].lower() for e in entites)
    nom = {e["qualifiedName"].lower(): e["name"] if court[e["name"].lower()] == 1 else e["qualifiedName"] for e in entites}
    tables = {e["qualifiedName"].lower(): e for e in entites}
    cles = {t: [f["name"].lower() for f in e["fields"] if f["primaryKey"]] for t, e in tables.items()}
    liens, hors = _liens(schema, tables)
    uniques = {t: {frozenset(cles[t])} if cles[t] else set() for t in tables}
    for i in schema.get("indexes", []):
        if i["unique"] and i["table"].lower() in uniques:
            uniques[i["table"].lower()].add(frozenset(c.lower() for c in i["columns"]))
    vises, sortants = {l["vers"] for l in liens}, {t: [l for l in liens if l["de"] == t] for t in tables}
    jonctions = {t for t in tables if t not in vises and _relie_seulement(cles[t], sortants[t])}

    att: list[dict] = []

    def donnees(t: str, sans: set[str]) -> dict[str, str]:
        """{colonne: ATT-nnn} des colonnes propres : une clé étrangère se lit dans l'association."""
        out = {}
        for f in tables[t]["fields"]:
            if f["name"].lower() not in sans:
                out[f["name"].lower()] = f"ATT-{len(att) + 1:03}"
                att.append({"id": out[f["name"].lower()], "nom": f["name"], "type": f["type"], "calculee": bool(f.get("computed"))})
        return out

    ents, ids = [], {}
    for t in tables:
        if t in jonctions:
            continue
        ids[t] = f"ENT-{len(ents) + 1:03}"
        etrangeres = {c for l in sortants[t] for c in l["colonnes"]}
        d = donnees(t, etrangeres)
        propres = [d[c] for c in cles[t] if c in d]
        herites = [c for c in cles[t] if c in etrangeres]
        ents.append({"id": ids[t], "nom": nom[t], "attributs": list(d.values()), "identifiant": {
            "nature": "metier" if propres and not herites else "relatif" if propres else "herite" if herites else "absent", "attributs": propres}})
    rels: list[dict] = []

    def relier(nom_: str, pattes: list[dict], attributs: list[str] = ()) -> None:
        rels.append({"id": f"REL-{len(rels) + 1:03}", "nom": nom_, "attributs": list(attributs), "pattes": pattes})

    for t in tables:
        if t in jonctions:
            d = donnees(t, {c for l in sortants[t] for c in l["colonnes"]})
            relier(nom[t], [{"entite": ids[l["vers"]], "min": 0, "max": "n", **_role(l, sortants[t])} for l in sortants[t]], d.values())
            continue
        vides = {f["name"].lower() for f in tables[t]["fields"] if f["nullable"]}
        for l in sortants[t]:
            seul = any(u <= set(l["colonnes"]) for u in uniques[t])
            reflexif = l["vers"] == t
            # Le catalogue ne dit pas le sens du lien : la colonne qui le porte est le nom le moins inventé.
            relier(", ".join(l["ecrites"]), [{"entite": ids[t], "min": 0 if vides & set(l["colonnes"]) else 1, "max": "1", **({"role": "porte le lien"} if reflexif else {})},
                                    {"entite": ids[l["vers"]], "min": 0, "max": "1" if seul else "n", **({"role": "désigné"} if reflexif else _role(l, sortants[t]))}])
    mcd = {"entites": ents, "associations": rels, "contraintes": []}
    return {"mcd": mcd, "dico": {"donnees": att}, "noms": nom, "jonctions": sorted(nom[t] for t in jonctions),
            "constats": _constats(schema, tables, cles, liens, hors, nom, manque), "manque": manque}


def _illisible(schema: dict) -> set[str]:
    """Parties du catalogue que la base a refusées : leur absence ne prouve rien."""
    return {n for n in ("primary_keys", "foreign_keys", "indexes", "checks") for a in schema.get("parseWarnings", []) if repr(n) in a}


def _liens(schema: dict, tables: dict) -> tuple[list[dict], list[str]]:
    """Une clé étrangère de plusieurs colonnes arrive en plusieurs lignes : elle ne fait qu'un lien."""
    par_cle: dict[tuple, dict] = {}
    hors = []
    for r in schema.get("relations", []):
        de, vers = r["from"]["entity"].lower(), r["to"]["entity"].lower()
        if de not in tables or vers not in tables:
            hors.append(f"{r['from']['entity']}.{r['from']['field']} → {r['to']['entity']}")
            continue
        l = par_cle.setdefault((de, r["name"].lower(), vers), {"nom": r["name"], "de": de, "vers": vers, "colonnes": [], "ecrites": []})
        if r["from"]["field"].lower() not in l["colonnes"]:
            l["colonnes"].append(r["from"]["field"].lower())
            l["ecrites"].append(r["from"]["field"])
    return list(par_cle.values()), hors


def _relie_seulement(cle: list[str], sortants: list[dict]) -> bool:
    """Table de jonction : sa clé est faite de ses clés étrangères, et de rien d'autre."""
    if len(sortants) < 2:
        return False
    colonnes = [c for l in sortants for c in l["colonnes"]]
    return len(set(colonnes)) == len(colonnes) and set(colonnes) == set(cle)


def _role(l: dict, freres: list[dict]) -> dict:
    """Deux liens vers la même table : la colonne les distingue."""
    return {"role": ", ".join(l["ecrites"])} if sum(x["vers"] == l["vers"] for x in freres) > 1 else {}


# --- ce que le catalogue laisse voir ------------------------------------------------------------------------
def _constats(schema: dict, tables: dict, cles: dict, liens: list[dict], hors: list[str], nom: dict, manque: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    lie = {x for l in liens for x in (l["de"], l["vers"])}
    if "primary_keys" not in manque:
        out["Tables sans clé primaire"] = [nom[t] for t in tables if not cles[t]]
    if "foreign_keys" not in manque:
        out["Liens probables, sans clé étrangère"] = _probables(tables, cles, liens, nom)
        out["Tables sans aucun lien"] = [nom[t] for t in tables if t not in lie]
    if "indexes" not in manque:
        debuts = {t: [[c for c in cles[t]]] if cles[t] else [] for t in tables}
        for i in schema.get("indexes", []):
            if i["table"].lower() in debuts:
                debuts[i["table"].lower()].append([c.lower() for c in i["columns"]])
        out["Clés étrangères sans index"] = [f"{nom[l['de']]} ({', '.join(l['ecrites'])})" for l in liens
                                             if not any(set(d[:len(l["colonnes"])]) == set(l["colonnes"]) for d in debuts[l["de"]])]
    out["Liens vers une table non lue"] = hors
    return {k: v for k, v in out.items() if v}


def _probables(tables: dict, cles: dict, liens: list[dict], nom: dict) -> list[str]:
    """Une colonne porte le nom d'une autre table, ou de sa clé, avec le même type, et aucune contrainte ne les relie."""
    deja = {(l["de"], c) for l in liens for c in l["colonnes"]}
    type_de = {(t, f["name"].lower()): re.sub(r"\(.*", "", f["type"].lower()) for t, e in tables.items() for f in e["fields"]}
    cibles: dict[str, set[str]] = {}
    for t, cle in cles.items():
        if len(cle) != 1 or (t, cle[0]) in deja:       # une clé empruntée à une autre table : c'est l'autre qui est visée
            continue
        for n in _noms(tables[t]["name"]):
            for forme in {f"{n}{_plat(cle[0])}", f"{_plat(cle[0])}{n}", f"{n}id", f"id{n}", *([_plat(cle[0])] if cle[0] not in BANALES else [])}:
                cibles.setdefault(forme, set()).add(t)
    out = []
    for t, e in tables.items():
        for f in e["fields"]:
            c = f["name"].lower()
            vers = cibles.get(_plat(c), set()) - {t}
            if (t, c) in deja or cles[t] == [c] or len(vers) != 1:
                continue
            v = next(iter(vers))
            if type_de[t, c] == type_de[v, cles[v][0]]:
                out.append(f"{nom[t]}.{f['name']} → {nom[v]}")
    return out


def _plat(x: str) -> str:
    return re.sub(r"[\W_]", "", x).lower()


def _noms(table: str) -> set[str]:
    """Clients, T_CLIENT : le nom tel quel, sans préfixe de table, et au singulier."""
    n = {_plat(table), _plat(re.sub(r"^(t|tb|tbl)_", "", table, flags=re.I))}
    return n | {re.sub(r"(s|x)$", "", x) for x in n if len(x) > 3}


# --- rendu ----------------------------------------------------------------------------------------------------
def groupes(mcd: dict, taille: int = PAR_DESSIN) -> list[list[str]]:
    """Entités à dessiner ensemble : les plus reliées d'abord, puis leurs voisines."""
    voisins: dict[str, set[str]] = {e["id"]: set() for e in mcd["entites"]}
    for r in mcd["associations"]:
        ici = {p["entite"] for p in r["pattes"]}
        for i in ici:
            voisins[i] |= ici - {i}
    if len(voisins) <= taille:
        return [list(voisins)] if voisins else []
    out, restent = [], dict.fromkeys(sorted((i for i in voisins if voisins[i]), key=lambda i: (-len(voisins[i]), i)))
    while restent:
        file, pris = [next(iter(restent))], []
        while file and len(pris) < taille:
            i = file.pop(0)
            if i in restent:
                del restent[i]
                pris.append(i)
                file += sorted((v for v in voisins[i] if v in restent), key=lambda v: (-len(voisins[v]), v))
        out.append(pris)
    # Les petits groupes se dessinent ensemble ; une table sans lien reste dans la liste, pas dans un dessin.
    fusion: list[list[str]] = []
    for g in sorted(out, key=len, reverse=True):
        if fusion and len(fusion[-1]) + len(g) <= taille:
            fusion[-1] += g
        else:
            fusion.append(g)
    return fusion


def _partie(mcd: dict, ids: list[str]) -> dict:
    dedans = set(ids)
    return {**mcd, "entites": [e for e in mcd["entites"] if e["id"] in dedans], "associations": [r for r in mcd["associations"] if all(p["entite"] in dedans for p in r["pattes"])]}


def _cellule(x: str) -> str:
    return re.sub(r"\s+", " ", str(x)).replace("|", "\\|").replace("<", "&lt;")


def fiche(base: str, m: dict, dessins: list[tuple[str, dict]], schema: dict) -> str:
    mcd, att, traces = m["mcd"], {a["id"]: a for a in m["dico"]["donnees"]}, {r["id"] for _, p in dessins for r in p["associations"]}
    n, j = len(mcd["associations"]), m["jonctions"]
    L = [f"# Modèle de la base existante : {_cellule(base)}", "", "Tiré du catalogue de la base, sans IA. Il dit ce que la base **impose**, pas ce que le métier veut : un nombre minimum de 0 "
         "du côté « plusieurs » veut dire que la base ne vérifie rien. Le nom d'un lien est celui de sa colonne.", "",
         f"{len(mcd['entites'])} entité{'s' * (len(mcd['entites']) > 1)}, {n} association{'s' * (n > 1)}."
         + (f" Tables de jonction, devenues des associations ({len(j)}) : {', '.join(map(_cellule, j[:COURT]))}{', …' * (len(j) > COURT)}." if j else ""), ""]
    if m["manque"]:
        L += [f"**Lecture incomplète** : la base n'a pas laissé lire {', '.join(sorted(m['manque']))}. Le modèle est donc incomplet.", ""]
    for f, p in dessins:
        L += [f"![{', '.join(_cellule(e['nom']) for e in p['entites'][:6])}…]({f})", ""]
    if m["constats"]:
        L += ["## À regarder", "", "Des questions, pas des erreurs : chaque point peut être voulu.", ""]
        for titre, l in m["constats"].items():
            L += [f"- **{titre}** ({len(l)}) : {', '.join(map(_cellule, l[:COURT]))}" + (f", et {len(l) - COURT} autres" if len(l) > COURT else "")]
        L += [""]
    def donnees(ids: list[str]) -> str:
        return ", ".join(f"{att[a]['nom']} ({att[a]['type']})" for a in ids)
    L += ["## Entités", "", "| Entité | Identifiant | Données |", "|---|---|---|"]
    for e in mcd["entites"]:
        i = e["identifiant"]
        dit = ", ".join(att[a]["nom"] for a in i["attributs"])
        dit = f"{dit or 'sans donnée propre'}, avec l'entité liée" if i["nature"] in ("relatif", "herite") else dit or "aucun"
        L.append(f"| {_cellule(e['nom'])} | {_cellule(dit)} | {_cellule(donnees(e['attributs']))} |")
    L += ["", "## Associations", ""] + [f"- {_cellule(x)}" for x in notation.lecture(mcd)]
    if coupees := [r["nom"] for r in mcd["associations"] if r["id"] not in traces]:
        L += ["", f"Liens entre deux dessins, visibles seulement dans cette liste : {', '.join(map(_cellule, coupees[:COURT]))}" + (f", et {len(coupees) - COURT} autres" if len(coupees) > COURT else "") + "."]
    controles = schema.get("checks", [])
    if controles:
        L += ["", "## Règles écrites en contrôle (CHECK)", "", "| Table | Règle |", "|---|---|"] + [f"| {_cellule(c['table'])} | `{_cellule(c['definition']).replace('`', chr(39))}` |" for c in controles]
    return "\n".join(L) + "\n"


def ecrire(dossier: Path, base: str, schema: dict, methode: str = "merise") -> dict | None:
    """Écrit modele-existant.md et ses dessins. None : aucune table lue."""
    m = construire(schema)
    if not m["mcd"]["entites"]:
        return None
    parties = [_partie(m["mcd"], g) for g in groupes(m["mcd"])]
    dessins = [(f"modele-existant{f'-{n}' if len(parties) > 1 else ''}.svg", p) for n, p in enumerate(parties, 1)]
    for f in dossier.glob("modele-existant*.svg"):      # les dessins d'une lecture plus ancienne
        if f.name not in {x for x, _ in dessins}:
            f.unlink()
    for f, p in dessins:
        (dossier / f).write_text(dessin.conceptuel(base, p, m["dico"], methode), encoding="utf-8", newline="\n")
    (dossier / FICHE).write_text(fiche(base, m, dessins, schema), encoding="utf-8", newline="\n")
    return {"fiche": FICHE, "dessins": [f for f, _ in dessins], "entites": len(m["mcd"]["entites"]), "associations": len(m["mcd"]["associations"]),
            "a_regarder": {k: len(v) for k, v in m["constats"].items()}}


def rendre(p: Path, schema: dict | None, avertir: list[str]) -> dict | None:
    """Après une lecture. Un dessin raté ne la fait pas perdre : elle peut avoir duré longtemps."""
    if not schema:
        return None
    try:
        r = ecrire(p, p.name, schema)
    except OSError:
        raise
    except Exception as exc:  # noqa: BLE001
        avertir.append(f"modèle conceptuel non dessiné, {type(exc).__name__} : {str(exc)[:200]}. La lecture, elle, est complète")
        return None
    return r and {**r, "fiche": lien(p)}


def lien(p: Path) -> str | None:
    return f"projets/{p.name}/{FICHE}" if (p / FICHE).is_file() else None
