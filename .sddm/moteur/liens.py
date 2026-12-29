"""Inventaire des liens entre concepts, validé avec le dictionnaire, puis retrouvé dans le modèle.

Un côté se lit : « pour UN élément de ce concept, combien de l'autre ? » C'est la place Merise, comme dans `mcd.json`.
"""
from __future__ import annotations

NOMBRE = {(0, "1"): "zéro ou un", (1, "1"): "exactement un", (0, "n"): "zéro, un ou plusieurs", (1, "n"): "un ou plusieurs"}


def _etabli(c: dict, closes: set[str] | None = None) -> bool:
    """`closes` : questions qui ont une réponse. Une question ouverte ne prouve pas un nombre."""
    preuves = [s for s in c["sources"] if closes is None or s["type"] != "question" or s["ref"] in closes]
    return c["min"] is not None and c["max"] is not None and bool(preuves)


def sourcables(dico: dict) -> list[dict]:
    """Le lien et chacun de ses côtés, sous une forme dont les sources se vérifient."""
    return [x for l in dico.get("liens", []) for x in (l, *({"id": f"{l['id']}, côté {c['concept']}", "sources": c["sources"]}
                                                            for c in l["cotes"]))]


def phrases(dico: dict, lien: dict) -> list[str]:
    noms = {c["id"]: c["nom"] for c in dico["concepts"]}
    out = []
    for i, c in enumerate(lien["cotes"]):
        autres = " et ".join(noms.get(x["concept"], x["concept"]) for j, x in enumerate(lien["cotes"]) if j != i)
        out.append(f"un élément « {noms.get(c['concept'], c['concept'])} » {c['verbe']} "
                   f"{NOMBRE.get((c['min'], c['max']), 'NOMBRE NON ÉTABLI')} « {autres} »")
    return out


def inventaire(dico: dict, questions: list[dict]) -> list[str]:
    """Avant les réponses : chaque nombre est prouvé, ou fait l'objet d'une question."""
    if "liens" not in dico:
        return ["`liens` manque dans dictionnaire.json : liste les liens entre concepts, ou une liste vide s'il n'y en a aucun"
                ] if len(dico["concepts"]) > 1 else []
    concepts = {c["id"] for c in dico["concepts"]}
    demandes = {i for q in questions if q["sujet"] == "cardinalite" for i in q.get("concerne", [])}
    pb = []
    for l in dico["liens"]:
        pb += [f"{l['id']} : concept inconnu {c['concept']}" for c in l["cotes"] if c["concept"] not in concepts]
        if l["id"] not in demandes:
            pb += [f"{l['id']}, côté {c['concept']} : minimum, maximum ou preuve manquant ; pose une question de sujet "
                   f"« cardinalite » qui `concerne` {l['id']}" for c in l["cotes"] if not _etabli(c)]
    return pb


def a_etablir(dico: dict, closes: set[str]) -> list[str]:
    """Pour clore les questions métier : plus aucun nombre vide ni sans preuve."""
    return [f"lien à établir, {l['id']} : {p}" for l in dico.get("liens", [])
            for c, p in zip(l["cotes"], phrases(dico, l)) if not _etabli(c, closes)]


def places(mcd: dict, dico: dict) -> list[str]:
    """Chaque lien validé se retrouve dans le modèle, avec les nombres que l'utilisateur a validés."""
    liens = {l["id"]: l for l in dico.get("liens", [])}
    elements = mcd["entites"] + mcd["associations"] + mcd.get("specialisations", [])
    cites = {i for e in elements for i in e.get("liens", [])}
    pb = [f"{e['id']} : lien inconnu {i}" for e in elements for i in e.get("liens", []) if i not in liens]
    pb += [f"{i} : lien validé absent du modèle ; cite-le dans `liens` de l'association ou de l'entité qui le porte ({phrases(dico, l)[0]})"
           for i, l in liens.items() if i not in cites]
    if "liens" not in dico:
        return pb
    porteuses = {e["id"] for e in mcd["entites"] if e.get("liens")}
    pb += [f"{r['id']} {r['nom']} : aucun lien validé ne la justifie ; cite-le dans `liens`, ou ajoute-le au dictionnaire avec sa source"
           for r in mcd["associations"] if not r.get("liens") and not porteuses & {p["entite"] for p in r["pattes"]}]
    concepts = {c["id"] for c in dico["concepts"]}
    pb += [f"{e['id']} : concept inconnu {e['concept']}" for e in mcd["entites"] if e.get("concept") and e["concept"] not in concepts]
    concept = {a["id"]: a["concept"] for a in dico["donnees"]}
    # `concept` le dit ; sinon, toutes les données de l'entité doivent venir du même.
    de = {e["id"]: e.get("concept") or (s.pop() if len(s := {concept[a] for a in e["attributs"] if a in concept}) == 1 else None)
          for e in mcd["entites"]}

    def contredit(ou: str, p: dict, i: str, c: dict) -> list[str]:
        ici, voulu = (p["min"], p["max"]), (c["min"], c["max"])
        return [] if None in voulu or ici == voulu else [
            f"{ou}, patte {p['entite']} : {ici[0]},{ici[1]} contredit le lien validé {i} ({voulu[0]},{voulu[1]})"]

    def illisible(ou: str, i: str) -> str:
        return f"{ou} : nombres impossibles à comparer au lien validé {i} ; donne `concept` à chaque entité reliée"
    for r in mcd["associations"]:
        ici = [de.get(p["entite"]) for p in r["pattes"]]
        for i in r.get("liens", []):
            if i not in liens:
                continue
            cotes = liens[i]["cotes"]
            if sorted(map(str, ici)) != sorted(c["concept"] for c in cotes):
                pb.append(illisible(r["id"], i))
            elif len(set(ici)) < len(ici):          # un concept relié à lui-même : l'ordre des côtés n'est pas connu
                if sorted((p["min"], p["max"]) for p in r["pattes"]) != sorted(
                        (c["min"], c["max"]) for c in cotes if None not in (c["min"], c["max"])):
                    pb.append(f"{r['id']} : nombres différents du lien validé {i} ({phrases(dico, liens[i])[0]})")
            else:
                par = {c["concept"]: c for c in cotes}
                pb += [x for p, c in zip(r["pattes"], ici) for x in contredit(r["id"], p, i, par[c])]
    # Le lien est devenu une entité : chaque concept relié la compte comme il comptait l'autre.
    for e in mcd["entites"]:
        for i in e.get("liens", []):
            for c in liens[i]["cotes"] if i in liens else []:
                if de.get(e["id"]) == c["concept"]:
                    pb.append(f"{e['id']} : représente déjà {c['concept']} ; cite {i} sur l'association qui le porte")
                    break
                bouts = [p for r in mcd["associations"] if e["id"] in {p["entite"] for p in r["pattes"]}
                         for p in r["pattes"] if de.get(p["entite"]) == c["concept"]]
                if not bouts:
                    pb.append(f"{e['id']} porte le lien {i}, mais n'est reliée à aucune entité du concept {c['concept']}")
                elif len(bouts) == 1:
                    pb += contredit(e["id"], bouts[0], i, c)
    return pb
