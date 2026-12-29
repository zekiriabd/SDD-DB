"""Index : pourquoi chacun existe, à quelles lectures il sert, et ce qui manque. Rien n'est jamais ajouté ici.

Un index demandé porte sur des colonnes simples. Les autres formes ne sont pas proposées :
- unique : c'est une règle du métier. Elle s'écrit dans le modèle (contrainte `unique`), avec sa preuve et son cas refusé ;
- partiel : SQL Server et PostgreSQL seulement ; MySQL n'en a pas, Oracle demande un index sur une expression, que
  la lecture devrait répéter mot pour mot ;
- à colonnes incluses : SQL Server et PostgreSQL seulement.
"""
from __future__ import annotations

import re

from moteur import dialectes, lectures, lectures_sql
from moteur.dialectes.base import index_utiles

EGALITES, BORNES = ("=", "parmi"), ("<", "<=", ">", ">=")
# (octets par caractère, octets d'une clé d'index). Pour MySQL et Oracle, un seul texte peut remplir la clé.
CLES = {"sqlserver": (2, 1700), "postgresql": (4, 2700), "mysql": (4, 3072), "oracle": (4, 6000)}


def _colonnes(mpd: dict) -> dict[str, tuple[dict, str]]:
    return {c["origine"]: (t, c["nom"]) for t in mpd["tables"] for c in t["colonnes"] if (c["origine"] or "").startswith("ATT-")}


def peu_de_valeurs(att: str, dico: dict, mcd: dict) -> bool:
    """Oui ou non, liste fermée, statut : trop peu de valeurs différentes pour qu'un index sur elle seule aide."""
    a = next(x for x in dico["donnees"] if x["id"] == att)
    return a["type"] == "booleen" or bool(a.get("valeurs")) or any(
        c["type"] in ("valeurs", "transitions") and c["attribut"] == att for c in mcd["contraintes"])


def _acces(t: dict, moteur: str) -> list[list[str]]:
    """Colonnes de tout ce qui sert à chercher dans une table : clé, unicités, index."""
    # Oracle : une unicité à plusieurs colonnes qui admet des vides porte sur des expressions, inutiles à une recherche.
    uniques = [u["colonnes"] for u in t["uniques"] if not u.get("condition") and not (moteur == "oracle" and u["ignore_nuls"] and len(u["colonnes"]) > 1)]
    return [t["cle_primaire"]["colonnes"], *uniques, *(i["colonnes"] for i in t["index"])]


def _colonne(t: dict, nom: str) -> dict:
    return next(c for c in t["colonnes"] if c["nom"] == nom)


def _servi(t: dict, c: str, operateur: str) -> bool:
    """Une borne sur un texte compare les codes des caractères : l'index, rangé selon la langue, n'y aide pas."""
    return operateur in EGALITES or (operateur in BORNES and _colonne(t, c)["type"]["base"] != "texte")


def _cherchees(l: dict, cols: dict[str, tuple[dict, str]]) -> list[tuple[dict, str, str, str]]:
    """(table, colonne, opérateur, donnée) des filtres qu'un index peut servir."""
    return [(*cols[f["donnee"]], f["operateur"], f["donnee"]) for f in l.get("filtre", []) if _servi(*cols[f["donnee"]], f["operateur"])]


def _par_lien(l: dict, mpd: dict, mcd: dict, cols: dict[str, tuple[dict, str]]) -> set[tuple[str, str]]:
    """{(table, colonne)} des clés étrangères que suit un filtre : un index qui commence par ce lien sert la lecture."""
    q, out = lectures_sql.structure(mpd, mcd, l), set()
    for f, c in lectures.resoudre(q.g, l)["filtre"]:
        if not _servi(*cols[f["donnee"]], f["operateur"]):
            continue
        for table, parent, paires in q.jonctions(c):
            out |= {(t["nom"], col) for t, col in [(table, paires[0][0]), (parent, paires[0][1])]
                    if any(col == k["colonnes"][0] for k in t["cles_etrangeres"])}
    return out


def _tient(t: dict, colonnes: list[str], moteur: str) -> bool:
    """La clé d'index tient-elle toujours dans la limite de la base ? Sur une base inconnue, la plus petite limite."""
    par_caractere, limite = CLES.get(moteur, (4, 1700))
    types = [_colonne(t, c)["type"] for c in colonnes]
    return sum((x["longueur"] or limite) * (par_caractere if x["base"] == "texte" else 1) if x["base"] in ("texte", "binaire") else 16
               for x in types) <= limite


def _questions_citees(lecture: str, questions: list[dict]) -> list[dict]:
    """Réponses qui parlent d'index et de cette lecture. On les cite sans dire ce qu'elles décident : « non » peut répondre à tout."""
    return [q for q in questions if q["serie"] == "technique" and q["statut"] == "repondue" and re.search(r"\bindex\b", q["question"], re.I)
            and re.search(rf"\b{re.escape(lecture)}\b", " ".join(str(q.get(k) or "") for k in ("question", "raison", "justification")))]


def avertissements(mpd: dict, mcd: dict, dico: dict, decisions: dict, demandees: list[dict], moteur: str,
                   questions: list[dict] = ()) -> list[str]:
    cols, out = _colonnes(mpd), []
    for d in decisions["index"]:
        if len(d["attributs"]) == 1 and d["attributs"][0] in cols and peu_de_valeurs(d["attributs"][0], dico, mcd):
            t, c = cols[d["attributs"][0]]
            out.append(f"index demandé sur {t['nom']} ({c}) : cette colonne a très peu de valeurs différentes, il servira rarement seul")
    ecartes = {x["lecture"]: x["justification"] for x in decisions.get("index_ecartes", [])}
    for l in demandees:
        manque = _sans_index(l, cols, dico, mcd, mpd, moteur)
        if manque is None:
            if l["id"] in ecartes:
                out.append(f"{l['id']} ({l['phrase']}) : index écarté, décision sans effet : cette lecture n'a pas besoin d'un index de plus")
            continue
        ici = f"{l['id']} ({l['phrase']}) : lecture filtrée sans index utile ; "
        if l["id"] in ecartes:
            out.append(f"{ici}index écarté, raison : {ecartes[l['id']]}")
        else:
            out.append(ici + manque + "".join(f" ; à lire avec {q['id']} « {q['reponse']} »" for q in _questions_citees(l["id"], questions)))
    return out


def _sans_index(l: dict, cols: dict, dico: dict, mcd: dict, mpd: dict, moteur: str) -> str | None:
    """Ce qu'on peut faire pour une lecture filtrée qu'aucun index ne sert. None : rien à signaler."""
    if not l.get("filtre"):
        return None
    cherchees = _cherchees(l, cols)
    if not cherchees:
        return "« différent de », « vide », « rempli » et la comparaison de deux données en profitent rarement"
    if any(x[0] == c for t, c, _, _ in cherchees for x in _acces(t, moteur)):
        return None
    return _conseil(l, cherchees, cols, dico, mcd, mpd, moteur)


def _conseil(l: dict, cherchees: list[tuple[dict, str, str, str]], cols: dict, dico: dict, mcd: dict, mpd: dict,
             moteur: str) -> str:
    """Colonnes à proposer à l'utilisateur, table par table : égalités, puis une borne ou le tri.

    Le tri n'en profite que si ses données sont sur les lignes filtrées, celles de l'élément de départ.
    """
    pistes, trop_longs = [], []
    r = lectures.resoudre(lectures_sql.structure(mpd, mcd, l).g, l)
    directs = {f["donnee"] for f, c in r["filtre"] if not c}
    for t in {t["nom"]: t for t, *_ in cherchees}.values():
        ici = [x for x in cherchees if x[0] is t]
        choix = [(c, a) for _, c, op, a in ici if op in EGALITES]
        suite = [(c, a) for _, c, op, a in ici if op in BORNES] or [
            (cols[x["donnee"]][1], x["donnee"]) for x, c in r["tri"][:1] if not c and cols[x["donnee"]][0] is t
            and any(a in directs for *_, a in ici)]
        choix = list(dict.fromkeys(choix + suite[:1]))
        if not _tient(t, [c for c, _ in choix], moteur):
            choix = choix if len(choix) == 1 else [x for x in choix if _tient(t, [x[0]], moteur)][:1]
            if not choix or not _tient(t, [c for c, _ in choix], moteur):
                trop_longs.append(f"{t['nom']} ({', '.join(c for _, c, _, _ in ici)})")
                continue
        if not all(peu_de_valeurs(a, dico, mcd) for _, a in choix):
            pistes.append(f"{t['nom']} ({', '.join(c for c, _ in choix)})")
    if pistes:
        return f"à proposer si la table est grande et la lecture fréquente : {' ou '.join(pistes)}"
    if trop_longs:
        return f"trop long pour un index sur cette base : {' et '.join(trop_longs)} ; filtre plutôt sur une donnée plus courte"
    return "les colonnes filtrées ont très peu de valeurs différentes, un index sur elles seules aiderait peu"


def justifications(mpd: dict, mcd: dict, decisions: dict, demandees: list[dict], moteur: str) -> list[dict]:
    """[{"index": "table (colonnes)", "pourquoi", "note", "lectures": [LEC]}] : index du schéma, puis demandes déjà couvertes."""
    cols, out = _colonnes(mpd), []
    liees = {l["id"]: _par_lien(l, mpd, mcd, cols) for l in demandees}
    d = dialectes.charger(moteur) if moteur in dialectes.RELATIONNELS else None
    for t in mpd["tables"]:
        def noms(attributs: list[str], t=t) -> tuple[str, ...]:
            return tuple(c["nom"] for a in attributs for c in t["colonnes"] if c["origine"] == a)

        def servies(k: tuple[str, ...], t=t) -> list[str]:
            return [l["id"] for l in demandees if (t["nom"], k[0]) in liees[l["id"]]
                    or any(x is t and c == k[0] for x, c, _, _ in _cherchees(l, cols))]
        voulus: dict[tuple[str, ...], list[str]] = {}
        for i in decisions["index"]:
            if i["table"] == t["origine"]:
                voulus.setdefault(noms(i["attributs"]), []).append(i["justification"])
        liens = {tuple(f["colonnes"]): f["table"] for f in t["cles_etrangeres"]}
        crees = [i["colonnes"] for i in (index_utiles(d, t) if d else t["index"])]
        for i in t["index"]:
            k = tuple(i["colonnes"])
            pourquoi = voulus.get(k, []) + ([f"clé étrangère vers {liens[k]}, pour les recherches et les suppressions"] if k in liens else [])
            if k in liens and k not in voulus:
                pourquoi[0] = f"ajouté par le moteur : {pourquoi[0]}"
            out.append({"index": f"{t['nom']} ({', '.join(k)})", "pourquoi": " ; ".join(pourquoi) or "non précisée",
                        "note": None if list(k) in crees else "non créé : une unicité couvre déjà cette recherche", "lectures": servies(k)})
        deja = [i["colonnes"] for i in t["index"]]
        out += [{"index": f"{t['nom']} ({', '.join(k)})", "pourquoi": " ; ".join(j), "lectures": servies(k),
                 "note": "non créé : un index ou une clé existante couvre déjà cette recherche"}
                for k, j in voulus.items() if list(k) not in deja]
    return out


def section(mpd: dict, mcd: dict, decisions: dict, demandees: list[dict], moteur: str) -> list[str]:
    """Partie du rapport."""
    lignes = justifications(mpd, mcd, decisions, demandees, moteur)
    L = ["", "## Index", ""]
    if not lignes:
        return [*L, "Aucun index en plus des clés et des unicités."]
    L += ["| Index | Justification | Lectures servies |", "|---|---|---|"]
    for x in lignes:
        cases = (x["index"], x["pourquoi"] + (f" ({x['note']})" if x["note"] else ""), ", ".join(x["lectures"]) or "aucune")
        L.append("| " + " | ".join(" ".join(c.replace("|", "\\|").split()) for c in cases) + " |")
    return L
