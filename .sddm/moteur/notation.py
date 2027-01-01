"""Le même modèle, affiché en Merise ou en UML. Affichage seul : rien n'est jamais réécrit dans le modèle.

Dans `mcd.json`, `min` et `max` d'une patte disent, quelle que soit la méthode : « pour UN élément de cette
entité, combien de liens ? ». Merise écrit ce nombre du côté de l'entité ; UML l'écrit à l'extrémité OPPOSÉE.
"""
from __future__ import annotations

METHODES = ("merise", "uml")
MOTS = {"merise": {"nom": "Merise", "modele": "MCD", "du": "du MCD", "identifiant": "identifiant"},
        "uml": {"nom": "UML", "modele": "Diagramme de classes", "du": "du diagramme de classes",
                "identifiant": "identifiant {id}"}}
MULTIPLICITE = {(0, "1"): "0..1", (1, "1"): "1", (0, "n"): "0..*", (1, "n"): "1..*"}
EN_MOTS = {(0, "1"): "0 ou 1", (1, "1"): "exactement 1", (0, "n"): "0 à plusieurs", (1, "n"): "1 à plusieurs"}


# (exclusif, total) : signe de Merise, contrainte UML, lecture.
HERITAGE = {(True, True): ("XT", "{disjoint, complete}", "exactement un"), (True, False): ("X", "{disjoint, incomplete}", "au plus un"),
            (False, True): ("T", "{overlapping, complete}", "au moins un"),
            (False, False): ("", "{overlapping, incomplete}", "aucun, un ou plusieurs")}

SANS_CLE = {"herite": "identifiant hérité", "absent": "aucun identifiant"}        # « absent » : base existante, table sans clé primaire


def _nombre(patte: dict) -> tuple[int, str]:
    return patte["min"], patte["max"]


def _role(patte: dict) -> str:
    return f" ({patte['role']})" if patte.get("role") else ""


def lecture(mcd: dict) -> list[str]:
    """Les cardinalités en toutes lettres : identiques dans les deux méthodes, elles servent à les relire.

    Avec le `verbe` de la patte, c'est une phrase du métier ; sans lui, un simple compte.
    """
    noms = {e["id"]: e["nom"] for e in mcd["entites"]}
    out = []
    for a in mcd["associations"]:
        for i, p in enumerate(a["pattes"]):
            autres = [noms[x["entite"]] + _role(x) for x in a["pattes"][:i] + a["pattes"][i + 1:]]
            ici, combien = noms[p["entite"]] + _role(p), EN_MOTS[_nombre(p)]
            if p.get("verbe"):
                en_face = autres[0] if len(autres) == 1 else f"combinaison{'s' if p['max'] == 'n' else ''} {' + '.join(autres)}"
                out.append(f"{a['nom']} : chaque {ici} {p['verbe'].strip()} {combien} {en_face}")
            else:
                en_face = autres[0] if len(autres) == 1 else f"lien {a['nom']}"
                out.append(f"{a['nom']} : pour 1 {ici}, {combien} {en_face}")
    for s in mcd.get("specialisations", []):
        enfants = [noms[i] for i in s["enfants"]]
        out.append(f"Sous-types de {noms[s['parent']]} : chaque {noms[s['parent']]} est {HERITAGE[s['exclusif'], s['total']][2]} de "
                   f"{', '.join(enfants)} ; chaque {', chaque '.join(enfants)} est aussi un élément de {noms[s['parent']]}")
    return out


# Signe de Merise, et lecture : les contraintes entre liens ne se voient pas dans les cardinalités.
EXCLUSIONS = {"au_plus_un": ("X", "jamais deux à la fois"), "au_moins_un": ("T", "au moins un"), "exactement_un": ("XT", "un et un seul")}


def exclusions(mcd: dict, dico: dict, methode: str) -> list[str]:
    """Les contraintes X, T et XT, à lire sous le dessin."""
    noms = {x["id"]: x["nom"] for x in mcd["associations"] + dico["donnees"]}
    return [f"Contrainte {EXCLUSIONS[c['mode']][0] + ' ' if methode == 'merise' else ''}entre "
            f"{', '.join(noms.get(e.partition('/')[0], e) for e in c['elements'])} : {EXCLUSIONS[c['mode']][1]}"
            for c in mcd["contraintes"] if c["type"] == "exclusion"]


def graphe(mcd: dict, dico: dict, methode: str) -> dict:
    """Ce qu'il faut dessiner : {"noeuds": [{id, nom, forme, lignes}], "traits": [{de, vers, bout_de, bout_vers, nom}]}.

    `bout_de` s'écrit contre `de`, `bout_vers` contre `vers`. `fleche` : pointe creuse d'héritage contre `de`. Une ligne est [texte, identifiant ?].
    """
    att = {d["id"]: d for d in dico["donnees"]}
    est_uml = methode == "uml"

    def ligne(a: str, cle: bool) -> list:
        d = att[a]
        calculee = d.get("calculee")        # UML l'écrit avec une barre, Merise n'a pas de signe
        texte = ("/ " if est_uml and calculee else "") + d["nom"] + (f" : {d['type']}" if est_uml and d["type"] else "")
        texte += " (calculée)" if calculee and not est_uml else ""
        return [texte + (" {id}" if est_uml and cle else ""), cle]

    noeuds, traits = [], []
    for e in mcd["entites"]:
        cles = e["identifiant"]["attributs"]
        # UML n'impose pas d'identifiant, une base si : il est toujours montré, même technique.
        lignes = [] if cles else [[SANS_CLE.get(e["identifiant"]["nature"], "identifiant technique") + (" {id}" if est_uml else ""), True]]
        noeuds.append({"id": e["id"], "nom": e["nom"], "forme": "classe" if est_uml else "entite",
                       "lignes": lignes + [ligne(a, a in cles) for a in e["attributs"]]})
    for a in mcd["associations"]:
        p = a["pattes"]
        if est_uml and len(p) == 2 and not a["attributs"]:
            # Le côté « 1 » d'abord, pour lire le diagramme de gauche à droite.
            x, y = p if p[0]["max"] == "n" or p[1]["max"] == "1" else p[::-1]
            # L'extrémité d'une classe porte le nombre compté depuis l'AUTRE classe.
            traits.append({"de": x["entite"], "vers": y["entite"], "nom": a["nom"],
                           "bout_de": MULTIPLICITE[_nombre(y)] + _role(x), "bout_vers": MULTIPLICITE[_nombre(x)] + _role(y)})
            continue
        noeuds.append({"id": a["id"], "nom": a["nom"], "forme": "classe-association" if est_uml else "association",
                       "lignes": [ligne(x, False) for x in a["attributs"]]})
        for q in p:
            if est_uml:
                # Lien porteur de données, ou à trois classes : chaque lien concerne exactement un élément
                # de chaque classe, et la patte dit combien de liens cet élément peut avoir.
                t = {"de": q["entite"], "vers": a["id"], "bout_de": "1" + _role(q), "bout_vers": MULTIPLICITE[_nombre(q)]}
            else:
                t = {"de": q["entite"], "vers": a["id"], "bout_de": f"{q['min']},{q['max']}{_role(q)}", "bout_vers": ""}
                if len(p) == 2 and q["max"] == "1" and any(o is not q and o["max"] == "n" for o in p):
                    # L'entité côté 1 se place à droite de l'association.
                    t = {"de": a["id"], "vers": q["entite"], "bout_de": "", "bout_vers": t["bout_de"]}
            traits.append({**t, "nom": ""})
    for s in mcd.get("specialisations", []):
        signe, mots, _ = HERITAGE[s["exclusif"], s["total"]]
        if est_uml:         # flèche creuse vers la classe mère
            traits += [{"de": s["parent"], "vers": i, "bout_de": "", "bout_vers": "", "nom": "" if n else mots, "fleche": True}
                       for n, i in enumerate(s["enfants"])]
        else:               # triangle qui porte le signe
            noeuds.append({"id": s["id"], "nom": signe, "forme": "heritage", "lignes": []})
            traits += [{"de": a, "vers": b, "bout_de": "", "bout_vers": "", "nom": ""}
                       for a, b in [(s["parent"], s["id"]), *((s["id"], i) for i in s["enfants"])]]
    return {"noeuds": noeuds, "traits": traits}
