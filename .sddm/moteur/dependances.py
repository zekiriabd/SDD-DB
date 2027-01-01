"""Dépendances déclarées dans le dictionnaire : « connaître X suffit-il à connaître Y ? ».

Le script calcule ce qui en découle (fermeture, clés candidates), puis demande si le modèle les respecte (3e forme
normale). Il ne voit que les dépendances déclarées : sans alerte, rien ne prouve qu'il n'en manque pas une.
"""
from __future__ import annotations

from collections.abc import Iterable

Dep = tuple[frozenset[str], frozenset[str]]     # (ce qu'on connaît, ce qu'on connaît alors)
LIGNE = "#"                                     # l'élément lui-même : sa clé technique, ou le lien d'une association


def fermeture(connus: Iterable[str], deps: list[Dep]) -> set[str]:
    """Tout ce que l'on connaît en partant de `connus`."""
    out, avant = set(connus), -1
    while len(out) != avant:
        avant = len(out)
        for g, d in deps:
            if g <= out:
                out |= d
    return out


def cles_candidates(atts: frozenset[str], deps: list[Dep]) -> list[frozenset[str]]:
    """Les plus petits groupes qui suffisent à tout connaître, des plus courts aux plus longs."""
    deps = [(g, d & atts) for g, d in deps if g <= atts]

    def reduire(groupe: frozenset[str]) -> frozenset[str]:
        for a in sorted(groupe):
            if fermeture(groupe - {a}, deps) >= atts:
                groupe = groupe - {a}
        return groupe
    cles = [reduire(atts)]
    for k in cles:      # la liste grandit pendant le parcours
        for g, d in deps:
            # Remplacer dans une clé ce qu'une dépendance donne par ce qu'elle demande : c'est encore suffisant.
            autre = g | (k - d)
            if not any(c <= autre for c in cles):
                cles.append(reduire(autre))
    return sorted(cles, key=lambda c: (len(c), sorted(c)))


def alertes(mcd: dict, dico: dict) -> dict[str, str]:
    """{code stable: question à poser}, comme `alertes.alertes`."""
    declarees = [(x["id"], frozenset(x["determinant"]), frozenset(x["determine"])) for x in dico.get("dependances") or []
                 if not any(i.startswith("CPT-") for i in x["determinant"])]
    if not declarees:
        return {}
    att = {a["id"]: a for a in dico["donnees"]}
    out: dict[str, str] = {}
    for x in mcd["entites"] + mcd["associations"]:
        out |= _dans(x, mcd, att, declarees)
    return out | _entre(mcd, att, declarees)


def _dans(x: dict, mcd: dict, att: dict[str, dict], declarees: list[tuple]) -> dict[str, str]:
    """Dépendances dont le départ et l'arrivée sont dans le même élément du modèle."""
    ici = frozenset(a for a in x["attributs"] if not att[a]["calculee"])
    ident = x.get("identifiant", {"nature": None, "attributs": []})
    uniques = [frozenset(ident["attributs"])] if ident["nature"] == "metier" else []
    uniques += [frozenset(c["attributs"]) for c in mcd["contraintes"] if c["type"] == "unique" and "si" not in c and set(c["attributs"]) <= ici]
    metier = [(g, d) for _, g, d in declarees]
    locales = [(i, g, d & ici - g) for i, g, d in declarees if g <= ici]
    # Chaque dépendance locale est complétée : le chemin peut passer par une donnée rangée ailleurs.
    deps = ([(frozenset({LIGNE}), ici)] + [(u, ici | {LIGNE}) for u in uniques]
            + [(g, frozenset(fermeture(g, metier)) & ici) for _, g, _ in locales])
    out: dict[str, str] = {}

    def noms(l: Iterable[str]) -> str:
        return " et ".join(att[a]["nom"] for a in sorted(l))
    for i, g, _ in locales:
        if g != ici and fermeture(g, deps) >= ici:
            deps.append((g, frozenset({LIGNE})))
            if not any(u <= g for u in uniques):
                trop = frozenset(ident["attributs"]) - g if ident["nature"] == "metier" and g < set(ident["attributs"]) else None
                out.setdefault(f"CLE:{x['id']}", f"D'après {i}, {noms(g)} suffit à retrouver un élément de {x['nom']}. " + (
                    f"{noms(trop)} est-il en trop dans l'identifiant ?" if trop else
                    "La base doit-elle refuser deux éléments avec la même valeur ?"))
    dans_une_cle = frozenset().union(*cles_candidates(ici | {LIGNE}, deps))
    vues: dict[str, frozenset[str]] = {}
    # Les dépendances écrites d'abord, puis celles qui en découlent.
    for i, g, d in locales + [(i, g, frozenset(fermeture(g, metier)) & ici - g) for i, g, _ in locales]:
        if LIGNE in fermeture(g, deps):
            continue
        for a in sorted(d - dans_une_cle - vues.keys()):
            # « code donne libellé » et « libellé donne code » : une seule question.
            if att[a]["figee"] or any(a in vues.get(b, ()) for b in g):
                continue
            vues[a] = g
            out[f"TRANSITIVE:{a}"] = (f"D'après {i}, {x['nom']}.{att[a]['nom']} dépend de {noms(g)}, et pas de tout ce qui "
                                      f"identifie {x['nom']}. Faut-il une entité à part pour {noms(g)} et {att[a]['nom']} ?")
    return out


def _entre(mcd: dict, att: dict[str, dict], declarees: list[tuple]) -> dict[str, str]:
    """Dépendances entre deux éléments du modèle : justes si les liens « au plus un » mènent du départ à l'arrivée."""
    ents = {e["id"]: e for e in mcd["entites"]}
    lieu = {a: x for x in mcd["entites"] + mcd["associations"] for a in x["attributs"] if not att[a]["calculee"]}

    def atteints(depart: set[str]) -> set[str]:
        vus, avant = set(depart), -1
        while len(vus) != avant:
            avant = len(vus)
            for r in mcd["associations"]:
                if any(p["entite"] in vus and p["max"] == "1" for p in r["pattes"]):
                    vus |= {r["id"], *(p["entite"] for p in r["pattes"])}
        return vus
    out: dict[str, str] = {}
    for i, g, d in declarees:
        if not g <= lieu.keys():
            continue
        porteurs = {lieu[a]["id"] for a in g}
        if not porteurs <= ents.keys():
            continue
        vus = atteints(porteurs)
        for a in sorted(d & lieu.keys() - g):
            x = lieu[a]
            if x["id"] in vus or att[a]["figee"]:
                continue
            if x["id"] in ents:
                # Un départ réparti sur plusieurs entités peut aboutir à une entité qui les relie : rien à en dire.
                if len(porteurs) > 1:
                    continue
            elif {p["entite"] for p in x["pattes"]} <= vus:
                continue
            chez = " et ".join(ents[e]["nom"] for e in sorted(porteurs))
            connu = " et ".join(att[b]["nom"] for b in sorted(g))
            out[f"TRANSITIVE:{a}"] = f"D'après {i}, connaître {connu} ({chez}) suffit à connaître {x['nom']}.{att[a]['nom']}. " + (
                f"Manque-t-il un lien « au plus un » de {chez} vers {x['nom']} ?" if a in x.get("identifiant", {}).get("attributs", [])
                else f"Faut-il ranger {att[a]['nom']} dans {chez} ?" if len(porteurs) == 1
                else f"Faut-il une association entre {chez} seulement, pour porter {att[a]['nom']} ?")
    return out


# --- nouveaux projets : les dépendances se relèvent avant de former les entités ---------------------------
def manques(dico: dict) -> list[str]:
    """Le déterminant est une donnée (ATT), ou l'élément lui-même (CPT) quand rien de métier ne l'identifie."""
    if sum(not a["calculee"] for a in dico["donnees"]) > 1 and not dico.get("dependances"):
        return ["aucune dépendance déclarée : écris dans `dependances` ce qui détermine chaque donnée, avant de former les entités"]
    return []


def orphelines(dico: dict, mcd: dict | None = None) -> list[str]:
    """Données que rien ne détermine et qui ne déterminent rien : leur place n'a pas été pensée. Un identifiant seul n'a rien à déterminer."""
    vues = {a for x in dico.get("dependances") or [] for a in x["determinant"] + x["determine"]} | {a for e in (mcd or {"entites": []})["entites"] for a in e["identifiant"]["attributs"]}
    return [f"{a['id']} ({a['nom']}) : aucune dépendance ne dit ce qui la détermine ; écris-la, puis vérifie sa place dans le modèle" for a in dico["donnees"]
            if not a["calculee"] and a["id"] not in vues]


def places(mcd: dict, dico: dict) -> dict[str, str]:
    """Une donnée déterminée par un élément se range dans cet élément ; déterminée par deux, dans ce qui les relie."""
    att, noms = {a["id"]: a for a in dico["donnees"]}, {c["id"]: c["nom"] for c in dico.get("concepts", [])}
    ou = {a: x for x in mcd["entites"] + mcd["associations"] for a in x["attributs"]}
    concept = {e["id"]: e.get("concept") for e in mcd["entites"]}
    connus, out = set(concept.values()), {}

    def tient(x: dict, voulus: set[str]) -> bool:
        if "pattes" in x:
            return voulus <= {concept.get(p["entite"]) for p in x["pattes"]}
        if len(voulus) == 1:
            return voulus == {concept[x["id"]]}
        lies = {concept.get(q["entite"]) for r in mcd["associations"] for p in r["pattes"] if p["entite"] == x["id"] and p["max"] == "1" for q in r["pattes"]}
        return voulus <= lies | {concept[x["id"]]}
    for d in dico.get("dependances") or []:
        voulus = set(d["determinant"])
        if not voulus <= connus:        # un départ fait de données suit les contrôles du dessus
            continue
        for a in d["determine"]:
            if a in ou and not tient(ou[a], voulus):
                out[f"PLACE:{a}"] = (f"{att[a]['nom']} dépend de {' et '.join(noms[i] for i in sorted(voulus))} ({d['id']}), mais le modèle la range dans "
                                     f"{ou[a]['nom']}. Où doit-elle aller ?")
    return out


def matrice(dico: dict) -> str:
    """Matrice des dépendances en Markdown : une ligne par donnée, une colonne par déterminant, puis les clés candidates."""
    noms = {x["id"]: x["nom"] for x in dico["donnees"] + dico["concepts"]}
    deps = [(tuple(x["determinant"]), frozenset(x["determine"])) for x in dico.get("dependances") or []]
    groupes = list(dict.fromkeys(g for g, _ in deps))
    L = ["# Matrice des dépendances", "", "« D » : fait partie du déterminant. « 1 » : connaître le déterminant suffit à connaître la donnée.", "",
         "| Donnée | " + " | ".join(" + ".join(noms[i] for i in g) for g in groupes) + " |", "|---|" + "---|" * len(groupes)]
    L += [f"| {a['nom']} | " + " | ".join("D" if a["id"] in g else "1" if any(h == g and a["id"] in d for h, d in deps) else "" for g in groupes) + " |"
          for a in dico["donnees"] if not a["calculee"]]
    L += ["", "## Clés candidates", ""]
    toutes = [(frozenset(g), d) for g, d in deps]
    for c in dico["concepts"]:
        ici = frozenset(a["id"] for a in dico["donnees"] if a["concept"] == c["id"] and not a["calculee"])
        if not ici:
            continue
        cles = [k for k in cles_candidates(ici, toutes) if k != ici or len(ici) == 1][:4]
        if fermeture([c["id"]], toutes) >= ici:
            cles.append(frozenset([c["id"]]))
        L.append(f"- **{c['nom']}** : " + (" ; ou ".join("clé technique" if k == {c["id"]} else " + ".join(noms[i] for i in sorted(k)) for k in cles)
                                           or "aucune plus petite que toutes ses données"))
    if oubliees := orphelines(dico):
        L += ["", "## À vérifier", "", *(f"- {x}" for x in oubliees)]
    return "\n".join(L) + "\n"
