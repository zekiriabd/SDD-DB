"""Contradictions, fidélité MCD -> schéma physique, et impact d'une modification. Sans IA."""
from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from moteur.commun import charger, contenus
from moteur.coherence_documents import fidelite as fidelite_documents  # noqa: F401  même rôle que `fidelite`, pour une base NoSQL
from moteur.dialectes.base import expression_reguliere

ID = re.compile(r"\b(?:ATT|ENT|REL|RG|CTR|CPT|LIE|ECR|LEC|SPE|Q)-\d{3,}\b")


# --- avant le modèle ---------------------------------------------------------
def contradictions_tranchees(questions: list[dict]) -> list[str]:
    """Une contradiction bloque toujours : ni hypothèse, ni « non applicable »."""
    return [f"{q['id']} : une contradiction est bloquante et se tranche par une réponse de l'utilisateur"
            for q in questions if q["sujet"] == "contradiction"
            and (not q["bloquante"] or q["statut"] not in ("ouverte", "repondue"))]


GRAVITES = {"bloquant": "bloquant", "a_preciser": "à préciser"}


def questions_de(remarque: dict) -> list[str]:
    """Questions posées à la suite d'une remarque : une seule, ou une liste."""
    q = (remarque.get("suite") or {}).get("question", [])
    return [q] if isinstance(q, str) else q


def relecture_traitee(projet: Path, phases: tuple[str, ...] = ("extraction", "reponses")) -> list[str]:
    """Chaque remarque du relecteur a une suite, et une contradiction devient toujours une question."""
    sujets = {q["id"]: q["sujet"] for q in charger(projet, "questions")["questions"]}
    pb = []
    remarques = (charger(projet, "relecture") or {"remarques": []})["remarques"]
    for r in sorted(remarques, key=lambda r: r.get("gravite") != "bloquant"):
        s, posees = r.get("suite"), questions_de(r)
        if r.get("phase", "extraction") not in phases:
            continue
        if not s:
            pb.append(f"{r['id']} : remarque du relecteur sans suite ({r['nature']}, {r['element']}"
                      + (f", {GRAVITES[r['gravite']]}" if r.get("gravite") else "") + ")")
        elif s["action"] == "question" and (inconnues := [q for q in posees if q not in sujets]):
            pb.append(f"{r['id']} : question inconnue {', '.join(inconnues)}")
        elif r["nature"] == "contradiction" and (s["action"] != "question" or "contradiction" not in [sujets[q] for q in posees]):
            pb.append(f"{r['id']} : une contradiction devient une question de sujet « contradiction »")
        elif s["action"] != "question" and not s.get("explication"):
            pb.append(f"{r['id']} : explique la correction ou le rejet")
    return pb


# --- dans le modèle ----------------------------------------------------------
def defaut_invalide(a: dict) -> str | None:
    """Ce qui empêche la valeur par défaut de convenir au type. Même règle pour toutes les bases."""
    d, t = a["defaut"], a["type"]
    if d is None or t is None:
        return None
    if isinstance(d, dict):
        voulu = {"maintenant": "date_heure", "aujourd_hui": "date"}[d["fonction"]]
        if t == voulu or (d["fonction"], t) == ("maintenant", "date_heure_fuseau"):
            return None
        autre = {"date": " ; utilise « aujourd_hui »", "date_heure": " ; utilise « maintenant »",
                 "date_heure_fuseau": " ; utilise « maintenant »"}.get(t, "")
        return f"« {d['fonction']} » ne convient qu'au type {voulu}, pas à {t}{autre}"
    s = str(d)

    def iso(classe, motif: str) -> bool:
        try:
            return re.fullmatch(motif, s, re.ASCII) is not None and classe.fromisoformat(s) is not None
        except ValueError:
            return False
    if t == "texte":
        n = a.get("longueur")
        return f"« {s} » dépasse {n} caractères" if n and len(s) > n else None
    if t in ("entier", "grand_entier", "decimal", "flottant"):
        # Une seule écriture, que les quatre bases lisent pareil : ni « 1_000 », ni « 1e3 », ni « 5.0 » pour un entier.
        forme = {"decimal": r"-?\d+(\.\d+)?", "flottant": r"-?\d+(\.\d+)?([eE][+-]?\d+)?"}.get(t, r"-?\d+")
        if not isinstance(d, bool) and not re.fullmatch(forme, s, re.ASCII):
            return f"« {s} » n'est pas un nombre {'entier ' if 'entier' in t else ''}écrit simplement, comme " + (
                "1000" if "entier" in t else "1000.5")
        try:
            n = Decimal("NaN") if isinstance(d, bool) else Decimal(s)
        except InvalidOperation:
            n = Decimal("NaN")
        if t in ("entier", "grand_entier"):
            bits = 32 if t == "entier" else 64
            return None if n.is_finite() and n == n.to_integral_value() and -2**(bits - 1) <= n < 2**(bits - 1) \
                else f"« {s} » n'est pas un nombre entier sur {bits} bits"
        if t == "flottant":
            return None if n.is_finite() and math.isfinite(float(n)) else f"« {s} » n'est pas un nombre sur 64 bits"
        if not n.is_finite():
            return f"« {s} » n'est pas un nombre"
        pr = a.get("precision") or 18
        ec = (a.get("echelle") or 0) if a.get("precision") else 2
        if n != round(n, ec):
            return f"{s} a plus de {ec} décimales"
        return f"{s} ne tient pas dans {pr} chiffres dont {ec} décimales" if abs(n) >= Decimal(10) ** (pr - ec) else None
    if t == "booleen":
        return None if s.lower() in ("true", "false", "vrai", "faux", "1", "0") else f"« {s} » : vrai ou faux attendu"
    if t == "date":
        return None if iso(date, r"\d{4}-\d\d-\d\d") else f"« {s} » : date AAAA-MM-JJ attendue, ou la fonction « aujourd_hui »"
    if t == "date_heure":
        return None if iso(datetime, r"\d{4}-\d\d-\d\d[T ]([01]\d|2[0-3]):\d\d:\d\d") else (
            f"« {s} » : AAAA-MM-JJTHH:MM:SS sans fuseau attendu, ou la fonction « maintenant »")
    if t == "date_heure_fuseau":
        return None if iso(datetime, r"\d{4}-\d\d-\d\d[T ]([01]\d|2[0-3]):\d\d:\d\d(Z|[+-]\d\d:\d\d)") else (
            f"« {s} » : AAAA-MM-JJTHH:MM:SS avec son fuseau (+02:00 ou Z) attendu, ou la fonction « maintenant »")
    if t == "heure":
        return None if iso(time, r"([01]\d|2[0-3]):\d\d(:\d\d)?") else f"« {s} » : heure HH:MM ou HH:MM:SS attendue"
    if t == "uuid":
        try:
            return None if str(uuid.UUID(s)) == s.lower() else f"« {s} » n'est pas un UUID"
        except ValueError:
            return f"« {s} » n'est pas un UUID"
    return f"une donnée de type {t} n'a pas de valeur par défaut"


def _borne(v: Any, type_: str | None) -> Any:
    """Valeur qui se compare aux autres bornes d'une donnée du même type ; None si elle ne se lit pas."""
    try:
        if type_ in ("date", "date_heure", "date_heure_fuseau", "heure"):
            return (time if type_ == "heure" else datetime).fromisoformat(v)
        return None if isinstance(v, bool) or v is None else float(v)
    except (TypeError, ValueError):
        return None


def _presences(contraintes: list[dict], att: dict, rels: dict, nom) -> list[str]:
    """Ce qui doit être rempli ou vide : jamais les deux à la fois, ni vide pour un élément obligatoire."""
    pb = []

    def toujours(i: str) -> bool:
        if i in att:
            return att[i]["obligatoire"] is True
        p = rels[i]["pattes"] if i in rels else []
        un = sorted((x["min"] for x in p if x["max"] == "1"), reverse=True)
        return len(p) == 2 and bool(un) and un[0] == 1       # la clé étrangère va du côté obligatoire

    def cas(c: dict) -> set:
        """États où la condition joue, pour la donnée dont elle dépend."""
        return set(map(str, c["si"]["valeurs"])) if "valeurs" in c["si"] else {c["si"]["vide"]}
    conditions = [c for c in contraintes if c["type"] == "condition"]
    for c in conditions:
        pb += [f"{c['id']} : {nom(i)} est obligatoire, il ne peut pas être vide" for i in c.get("vides", []) if toujours(i)]
        pb += [f"{c['id']} : {nom(i)} dépend de lui-même" for i in c.get("obligatoires", []) + c.get("vides", [])
               if i == c["si"]["attribut"]]
        for x in conditions:
            if x["si"]["attribut"] == c["si"]["attribut"] and cas(x) & cas(c):
                pb += [f"{c['id']} et {x['id']} : {nom(i)} doit être à la fois rempli et vide"
                       for i in c.get("obligatoires", []) if i in x.get("vides", [])]
    for c in contraintes:
        if c["type"] == "exclusion":
            for i in filter(toujours, c["elements"]):
                pb.append(f"{c['id']} : {nom(i)} est obligatoire, " + (
                    "la contrainte est toujours vraie" if c["mode"] == "au_moins_un" else "les autres ne pourraient jamais être remplis"))
    return pb


def contradictions(mcd: dict, dico: dict, exemples: dict | None = None) -> list[str]:
    """Éléments du modèle qui ne peuvent pas être vrais ensemble."""
    att = {a["id"]: a for a in dico["donnees"]}
    rels = {r["id"]: r for r in mcd["associations"]}
    listes: dict[str, list[tuple[str, set]]] = {a["id"]: [("dictionnaire", set(a["valeurs"]))]
                                                for a in dico["donnees"] if a.get("valeurs")}
    bornes: dict[str, list[dict]] = {}
    for c in mcd["contraintes"]:
        if c["type"] == "valeurs":
            listes.setdefault(c["attribut"], []).append((c["id"], set(c["valeurs"])))
        elif c["type"] == "intervalle":
            bornes.setdefault(c["attribut"], []).append(c)
    pb = []

    def nom(a: str) -> str:
        return f"{a} ({att[a]['nom']})" if a in att else a

    def permis(a: str, valeurs: Any, ou: str) -> None:
        for origine, liste in listes.get(a, []):
            if trop := sorted(set(map(str, valeurs)) - set(map(str, liste))):
                pb.append(f"{ou} : {nom(a)} ne peut pas valoir {', '.join(trop)} selon {origine}")

    # Seul un défaut du bon type se compare ensuite aux listes, aux limites et aux états de départ.
    defauts = {}
    for a in dico["donnees"]:
        if x := defaut_invalide(a):
            pb.append(f"{nom(a['id'])} : valeur par défaut impossible, {x}")
        elif a["defaut"] is not None and not isinstance(a["defaut"], dict):
            defauts[a["id"]] = a["defaut"]
    for a, l in listes.items():
        for (o1, v1), (o2, v2) in zip(l, l[1:]):
            if set(map(str, v1)) != set(map(str, v2)):
                pb.append(f"{nom(a)} : listes de valeurs différentes dans {o1} et {o2}")
    for a, l in bornes.items():
        type_ = att[a]["type"] if a in att else None
        bas = max(((v, c.get("min_exclu", False), c["id"], c["min"]) for c in l if (v := _borne(c["min"], type_)) is not None), default=None)
        haut = min(((v, not c.get("max_exclu", False), c["id"], c["max"]) for c in l if (v := _borne(c["max"], type_)) is not None), default=None)
        if bas and haut and (bas[0] > haut[0] or bas[0] == haut[0] and (bas[1] or not haut[1])):
            pb.append(f"{nom(a)} : aucune valeur possible entre {bas[2]} (minimum {bas[3]}) et {haut[2]} (maximum {haut[3]})")
        d = defauts.get(a)
        v = _borne(d, type_)
        if v is not None and (bas and (v < bas[0] or v == bas[0] and bas[1]) or haut and (v > haut[0] or v == haut[0] and not haut[1])):
            pb.append(f"{nom(a)} : la valeur par défaut {d} est refusée par les limites")
    for a in listes:
        if a in defauts:
            permis(a, [defauts[a]], "valeur par défaut")
    for c in mcd["contraintes"]:
        if c["type"] == "transitions":
            a = c["attribut"]
            etats = set(c["initiales"]) | {x for t in c["transitions"] for x in t}
            permis(a, etats, c["id"])
            for _, liste in listes.get(a, []):
                if jamais := sorted(set(map(str, liste)) - set(c["initiales"]) - {t[1] for t in c["transitions"]}):
                    pb.append(f"{c['id']} : {nom(a)} ne peut jamais atteindre {', '.join(jamais)}")
            d = defauts.get(a)
            if d is not None and d not in c["initiales"]:
                pb.append(f"{c['id']} : la valeur par défaut « {d} » de {nom(a)} n'est pas un état de départ")
            for x in c.get("interdit_si", []):
                permis(x["attribut"], x["valeurs"], c["id"])
                if x["vers"] not in etats:
                    pb.append(f"{c['id']} : interdit le passage à « {x['vers']} », qui n'existe pas")
        elif c["type"] == "verrou":
            permis(c["attribut"], c["valeurs"], c["id"])
        if "valeurs" in c.get("si", {}):
            permis(c["si"]["attribut"], c["si"]["valeurs"], c["id"])
        if c["type"] == "format":
            a = c["attribut"]
            formes = [re.compile(expression_reguliere(m), re.S) for m in c["modeles"]]
            for x in [x for o, l in listes.get(a, []) for x in sorted(map(str, l))] + ([defauts[a]] if a in defauts else []):
                if not any(f.fullmatch(str(x)) for f in formes):
                    pb.append(f"{c['id']} : « {x} » de {nom(a)} n'a pas la forme {' ou '.join(c['modeles'])}")
    pb += _presences(mcd["contraintes"], att, rels, nom)
    for s in mcd.get("specialisations", []):
        if d := s.get("discriminant"):
            permis(d["attribut"], d["valeurs"].values(), s["id"])
            if s["total"] and d["attribut"] in att and att[d["attribut"]]["obligatoire"] is False:
                pb.append(f"{s['id']} : {nom(d['attribut'])} dit le sous-type, toujours présent, mais n'est pas obligatoire")
    for e in mcd["entites"]:
        pb += [f"{e['id']} : {nom(a)} identifie {e['nom']} mais n'est pas obligatoire"
               for a in e["identifiant"]["attributs"] if a in att and att[a]["obligatoire"] is False]
    vus: dict[str, dict] = {}
    for c in (exemples or {"cas": []})["cas"]:
        autre = vus.setdefault(json.dumps(c["etapes"], sort_keys=True), c)
        if autre["attendu"] != c["attendu"]:
            pb.append(f"{autre['id']} et {c['id']} : même scénario, une fois accepté et une fois refusé")
    return pb


# --- du modèle au schéma physique --------------------------------------------
def fidelite(mcd: dict, dico: dict, mpd: dict, decisions: dict | None = None) -> list[str]:
    """Relit le schéma physique face au modèle validé, sans réutiliser le code qui l'a construit.

    Avec `decisions`, vérifie aussi que le schéma applique chaque décision, et rien d'autre.
    """
    pb: list[str] = []
    tables = {t["origine"]: t for t in mpd["tables"]}
    if len(tables) != len(mpd["tables"]):
        pb.append("deux tables viennent du même élément")
    colonnes: dict[str, list[tuple[dict, dict]]] = {}
    for t in mpd["tables"]:
        for c in t["colonnes"]:
            if c["origine"] is None and c["nom"] not in t["cle_primaire"]["colonnes"] and c["type"]["base"] != "uuid":
                pb.append(f"{t['nom']}.{c['nom']} : colonne que rien ne justifie")
            colonnes.setdefault(c["origine"] or "", []).append((t, c))
    donnees = {a["id"]: a for a in dico["donnees"]}
    place = {}
    for e in mcd["entites"] + mcd["associations"]:
        if e["id"] in {x["id"] for x in mcd["entites"]} and e["id"] not in tables:
            pb.append(f"{e['id']} {e['nom']} : aucune table")
        for a in e["attributs"]:
            trouve = colonnes.get(a, [])
            if len(trouve) != 1 or trouve[0][0]["origine"] != e["id"]:
                pb.append(f"{a} ({donnees[a]['nom']}) : attendu une seule fois, dans la table de {e['nom']}")
                continue
            t, c = place[a] = trouve[0]
            d = donnees[a]
            if c["nullable"] == d["obligatoire"]:
                pb.append(f"{t['nom']}.{c['nom']} : {'obligatoire' if d['obligatoire'] else 'facultatif'} dans le modèle, l'inverse dans la base")
            if c["type"]["base"] != d["type"] or any(d.get(k) and d[k] != c["type"][k] for k in ("longueur", "precision", "echelle")):
                pb.append(f"{t['nom']}.{c['nom']} : type différent du dictionnaire")
            if (c.get("calcul") or None) != _calcul(d.get("calcul"), colonnes, donnees, e["id"]):
                pb.append(f"{t['nom']}.{c['nom']} : calcul différent du dictionnaire")
            decide = d["defaut"]
            if c["defaut"] != ({"valeur": decide} if isinstance(decide, (str, int, float)) else decide):
                pb.append(f"{t['nom']}.{c['nom']} : valeur par défaut différente du dictionnaire")

    if decisions is not None:
        voulu = decisions.get("classement")
        pb += [f"{t['nom']}.{c['nom']} : classement {c['type'].get('classement')}, {voulu} décidé"
               for t in mpd["tables"] for c in t["colonnes"]
               if c["type"]["base"] == "texte" and c["type"].get("classement") != voulu]

    if decisions is not None:
        pb += _techniques(mpd, decisions)
        pb += [f"{t['nom']} : schéma {t.get('schema')}, {decisions.get('schema')} décidé"
               for t in mpd["tables"] if t.get("schema") != decisions.get("schema")]
        pb += [f"{t['nom']}.{c['nom']} : numéro automatique contraire à la décision sur la reprise de l'existant"
               for t in mpd["tables"] for c in t["colonnes"]
               if c.get("numero_fourni", False) != (c["auto"] and decisions.get("reprise_existant", False))]

    def uniques(t: dict) -> list[set]:
        return [set(u["colonnes"]) for u in t["uniques"] if not u.get("condition")] + [set(t["cle_primaire"]["colonnes"])]

    liens: dict[str, tuple[dict, list[str]]] = {}
    for r in mcd["associations"]:
        fks = [(t, f) for t in mpd["tables"] for f in t["cles_etrangeres"] if f["origine"] == r["id"]]
        p = r["pattes"]
        if any(x["entite"] not in tables for x in p):
            continue
        if decisions is not None:
            pb += _suppressions(r, fks, tables, decisions)
        if len(p) == 2 and any(x["max"] == "1" for x in p):
            if len(fks) != 1:
                pb.append(f"{r['id']} {r['nom']} : une seule clé étrangère attendue, {len(fks)} trouvée(s)")
                continue
            t, f = fks[0]
            nuls = {c["nullable"] for c in t["colonnes"] if c["nom"] in f["colonnes"]}
            seule = set(f["colonnes"]) in uniques(t)
            liens[r["id"]] = (t, f["colonnes"])
            # La table qui porte la clé est celle dont UN élément a au plus UN élément en face.
            if not any(ici["max"] == "1" and tables[ici["entite"]] is t and tables[face["entite"]]["nom"] == f["table"]
                       and nuls == {ici["min"] == 0} and seule == (face["max"] == "1")
                       and not (face["max"] == "1" and face["min"] > ici["min"])
                       for ici, face in (p, p[::-1])):
                pb.append(f"{r['id']} {r['nom']} : la clé étrangère {t['nom']}.{', '.join(f['colonnes'])} ne respecte pas les cardinalités")
            continue
        t = tables.get(r["id"])
        if t is None or any(x is not t for x, _ in fks) or Counter(f["table"] for _, f in fks) != Counter(tables[x["entite"]]["nom"] for x in p):
            pb.append(f"{r['id']} {r['nom']} : table d'association absente ou mal reliée")
            continue
        if any(c["nullable"] for c in t["colonnes"] if c["origine"] == r["id"]):
            pb.append(f"{r['id']} {r['nom']} : un lien peut être vide")
        # Un lien est unique à lui seul si, et seulement si, son élément participe au plus une fois.
        # Si aucun ne l'est, la ligne est identifiée par tous ses liens ensemble, ni plus ni moins.
        # Par patte, et non par table : deux pattes peuvent viser la même entité.
        au_plus_un = {x.get("role") or x["entite"] for x in p if x["max"] == "1"}
        seuls = {f.get("patte") for _, f in fks if set(f["colonnes"]) in uniques(t)}
        tous = {c for _, f in fks for c in f["colonnes"]}
        permis = [set(f["colonnes"]) for _, f in fks if f.get("patte") in au_plus_un]
        # Une unicité demandée par une contrainte du modèle a sa propre vérification.
        en_trop = [u["colonnes"] for u in t["uniques"] + [t["cle_primaire"]]
                   if au_plus_un and not u.get("justifie_par") and set(u["colonnes"]) <= tous and set(u["colonnes"]) not in permis]
        if seuls != au_plus_un or en_trop or (not au_plus_un and set(t["cle_primaire"]["colonnes"]) != tous) \
                or any(u < tous for u in uniques(t) if not au_plus_un):
            pb.append(f"{r['id']} {r['nom']} : la clé primaire et les unicités ne respectent pas les cardinalités")
    for e in mcd["entites"]:
        i = e["identifiant"]
        if e["id"] in tables and i["attributs"] and all(a in place for a in i["attributs"]):
            t = tables[e["id"]]
            cols = {place[a][1]["nom"] for a in i["attributs"]}
            parents = {tables[x]["nom"] for x in i.get("relatif_a") or [] if x in tables}
            cols |= {c for f in t["cles_etrangeres"] if f["table"] in parents for c in f["colonnes"]}
            if cols not in uniques(t):
                pb.append(f"{e['id']} {e['nom']} : l'identifiant n'est pas unique dans la base")
    pb += _specialisations(mcd, mpd, place)
    admis: dict[int, list] = {}      # élément du schéma -> justifications des contraintes qu'il porte
    for c in mcd["contraintes"]:
        trouves = _portee(c, place, liens, tables)
        if not trouves:
            pb.append(f"{c['id']} ({c['type']}) : contrainte absente ou différente dans la base")
        for x in trouves:
            admis.setdefault(id(x), []).append(c["justifie_par"])
    pb += _en_trop(mcd, donnees, mpd, admis)
    if decisions is not None:
        connues = {r["id"] for r in mcd["associations"]}
        pb += [f"suppressions : décision sans effet, {x['association']} n'existe pas"
               for x in decisions["suppressions"] if x["association"] not in connues]
    return pb


def _en_trop(mcd: dict, donnees: dict, mpd: dict, admis: dict[int, list]) -> list[str]:
    """Chaque règle de la base vient d'un élément du modèle, et cite la justification de celui-ci."""
    pb, etats, types = [], {}, {}
    for c in mcd["contraintes"]:
        if c["type"] == "transitions":
            etats.setdefault(c["attribut"], []).append(({*c["initiales"], *(x for t in c["transitions"] for x in t)}, c["justifie_par"]))
    for s in mcd.get("specialisations", []):
        types |= {s["id"]: [s["id"]], f"{s['id']}/type": [s["id"]]}
    for t in mpd["tables"]:
        origines = {c["nom"]: c["origine"] for c in t["colonnes"]}

        def permis(cle: str, x: dict) -> list:
            out = list(admis.get(id(x), []))
            if cle == "checks" and x["expression"]["type"] == "valeurs":
                o, vues = origines[x["expression"]["colonne"]], x["expression"]["valeurs"]
                out += [[o]] if o in donnees and donnees[o].get("valeurs") == vues else []
                out += [j for e, j in etats.get(o, []) if e == set(vues)] + ([types[o]] if o in types else [])
            elif cle == "uniques" and not x.get("condition"):       # identifiant, cardinalité ou type : contrôlés plus haut
                out += [[], [t["origine"]], *([o.partition("/")[0]] for o in origines.values() if o)]
                out += [[s["id"]] for s in mcd.get("specialisations", []) if s["parent"] == t["origine"]]
            return out
        for cle in ("checks", "maximums", "uniques", "transitions", "verrous"):
            for x in t.get(cle, []):
                p = permis(cle, x)
                if not p:
                    pb.append(f"{t['nom']} : {x['nom']}, règle que le modèle ne prévoit pas")
                elif x["justifie_par"] not in p:
                    pb.append(f"{t['nom']} : {x['nom']} cite {', '.join(x['justifie_par']) or 'aucune règle'}, le modèle dit "
                              f"{' ou '.join(dict.fromkeys(', '.join(j) or 'aucune règle' for j in p))}")
    return pb


def _calcul(e: Any, colonnes: dict, donnees: dict, table: str) -> Any:
    """Le calcul du dictionnaire, tel qu'il doit être dans la base ; une donnée hors de la table n'y correspond à rien."""
    if isinstance(e, dict):
        return {"operation": e["operation"], "termes": [_calcul(x, colonnes, donnees, table) for x in e["termes"]]}
    if isinstance(e, str):
        ici = [c["nom"] for t, c in colonnes.get(e, []) if t["origine"] == table]
        return {"colonne": ici[0], "base": donnees[e]["type"]} if len(ici) == 1 else None
    return e


def _specialisations(mcd: dict, mpd: dict, place: dict) -> list[str]:
    """Un sous-type a la clé de son parent ; exclusif, il a aussi son type, contrôlé des deux côtés."""
    pb, tables, voulues = [], {t["origine"]: t for t in mpd["tables"]}, set()

    def colonne(t: dict, nom: str) -> dict:
        return next(c for c in t["colonnes"] if c["nom"] == nom)

    def liste(t: dict, nom: str) -> list | None:
        return next((k["expression"]["valeurs"] for k in t["checks"] if k["expression"]["type"] == "valeurs"
                     and k["expression"]["colonne"] == nom), None)
    for s in mcd.get("specialisations", []):
        parent, types = tables.get(s["parent"]), []
        for i in s["enfants"]:
            t = tables.get(i)
            if t is None or parent is None:
                continue        # table absente, déjà signalée
            voulues.add((t["nom"], s["id"]))
            cle, haut = t["cle_primaire"]["colonnes"], parent["cle_primaire"]["colonnes"]
            f = next((f for f in t["cles_etrangeres"] if f["origine"] == s["id"]), None)
            if f is None or f["table"] != parent["nom"] or len(cle) != 1 or f["colonnes"][:1] != cle or f["colonnes_cibles"][:1] != haut \
                    or colonne(t, cle[0])["auto"] or f["suppression"] != "cascade":
                pb.append(f"{s['id']} : {t['nom']} n'a pas la clé de {parent['nom']}")
                continue
            if len(f["colonnes"]) != (2 if s["exclusif"] else 1):
                pb.append(f"{s['id']} : {t['nom']} {'ne contrôle pas' if s['exclusif'] else 'contrôle à tort'} l'exclusivité")
            elif s["exclusif"]:
                ici, la = colonne(t, f["colonnes"][1]), colonne(parent, f["colonnes_cibles"][1])
                valeurs = liste(t, ici["nom"]) or []
                types += valeurs
                d = s.get("discriminant")
                juste = len(valeurs) == 1 and not ici["nullable"] and ici["defaut"] == {"valeur": valeurs[0]} \
                    and any(u["colonnes"] == f["colonnes_cibles"] and not u["ignore_nuls"] and not u.get("condition") for u in parent["uniques"])
                juste = juste and (d["attribut"] in place and place[d["attribut"]][1] is la and valeurs == [d["valeurs"].get(i)] if d else
                                   la["origine"] == s["id"] and la["nullable"] != s["total"] and valeurs[0] in (liste(parent, la["nom"]) or []))
                if not juste:
                    pb.append(f"{s['id']} : le type de {t['nom']} ne suit pas celui de {parent['nom']}")
        if len(set(types)) != len(types):
            pb.append(f"{s['id']} : deux sous-types exclusifs portent le même type")
    return pb + [f"{t['nom']} : lien de sous-type que le modèle ne prévoit pas" for t in mpd["tables"] for f in t["cles_etrangeres"]
                 if f["origine"].startswith("SPE-") and (t["nom"], f["origine"]) not in voulues]


# (type, vide permis, défaut) de chaque colonne attendue ; la seconde n'existe que si l'auteur est demandé.
TRACE = ("date_heure", True, None), ("texte", True, None)
ATTENDUES = {"creation": (("date_heure", False, {"fonction": "maintenant"}), TRACE[1]), "modification": TRACE,
             "suppression_logique": TRACE, "version": (("entier", False, {"valeur": 1}),), "societe": (TRACE[1],)}


def _techniques(mpd: dict, decisions: dict) -> list[str]:
    """Chaque table porte les colonnes techniques décidées pour elle, ni plus ni moins."""
    pb, choix = [], decisions.get("colonnes_techniques") or {}
    for t in mpd["tables"]:
        reelles: dict[str, list] = {}
        for c in t["colonnes"]:
            if (c["origine"] or "").startswith("decision:"):
                reelles.setdefault(c["origine"].removeprefix("decision:"), []).append((c["type"]["base"], c["nullable"], c["defaut"]))
        voulues = {k: list(ATTENDUES[k][:2 if v.get("auteur") else 1]) for k, v in choix.items()
                   if v["tables"] == "toutes" or t["origine"] in v["tables"]}
        pb += [f"{t['nom']} : colonnes techniques « {k} » différentes de la décision"
               for k in sorted(reelles.keys() | voulues.keys()) if reelles.get(k) != voulues.get(k)]
    return pb


def _suppressions(r: dict, fks: list[tuple[dict, dict]], tables: dict, decisions: dict) -> list[str]:
    """Chaque clé étrangère applique la décision prise pour le côté qu'elle vise ; sans décision, elle interdit."""
    pb, choix = [], [x for x in decisions["suppressions"] if x["association"] == r["id"]]
    suivies = set()
    for t, f in fks:
        ici = f"{t['nom']}.{', '.join(f['colonnes'])}"
        cote = [x for x in r["pattes"] if f.get("patte") is not None and f["patte"] in (x.get("role"), x["entite"])]
        if len(cote) != 1 or tables[cote[0]["entite"]]["nom"] != f["table"]:
            pb.append(f"{r['id']} {r['nom']} : la clé étrangère {ici} ne désigne pas un côté de l'association")
            continue
        pour = [n for n, x in enumerate(choix) if x.get("patte") is None or x["patte"] in (cote[0].get("role"), cote[0]["entite"])]
        suivies |= set(pour)
        voulu = {choix[n]["action"] for n in pour} or {"interdire"}
        if voulu != {f["suppression"]}:
            pb.append(f"{r['id']} {r['nom']} : la suppression côté {f['table']} ne suit pas la décision "
                      f"({' et '.join(sorted(voulu))} attendu, {f['suppression']} dans {ici})")
    pb += [f"{r['id']} {r['nom']} : décision de suppression sans effet ({choix[n].get('patte')})"
           for n in range(len(choix)) if n not in suivies]
    return pb


def _portee(c: dict, place: dict, liens: dict, tables: dict) -> list[dict]:
    """Éléments du schéma qui portent cette contrainte ; aucun, si elle est absente ou différente."""
    def col(a: str) -> tuple[dict | None, str | None]:
        return (place[a][0], place[a][1]["nom"]) if a in place else (None, None)

    def lieu(ref: str) -> tuple[dict | None, list[str]]:
        """Table et colonnes d'une donnée, d'un lien ou d'une patte."""
        if ref in place:
            return place[ref][0], [place[ref][1]["nom"]]
        rel, _, patte = ref.partition("/")
        origines = {t["nom"]: i for i, t in tables.items()}
        trouves = [(t, f["colonnes"]) for t in tables.values() for f in t["cles_etrangeres"]
                   if f["origine"] == rel and (not patte or patte in (f.get("patte"), origines[f["table"]]))]
        return trouves[0] if len(trouves) == 1 else (None, [])

    def ensemble(refs: list[str]) -> list[str]:
        return [k for r in refs for k in lieu(r)[1]]

    si = {"colonne": col(c["si"]["attribut"])[1], **{k: v for k, v in c["si"].items() if k != "attribut"}} if "si" in c else None
    if c["type"] in ("condition", "exclusion"):
        refs = c["elements"] if c["type"] == "exclusion" else [c["si"]["attribut"]]
        t = lieu(refs[0])[0]
        voulu = {"type": "presence", "colonnes": ensemble(refs), "mode": c["mode"]} if c["type"] == "exclusion" else {
            "type": "condition", "si": si, "obligatoires": ensemble(c.get("obligatoires", [])), "vides": ensemble(c.get("vides", []))}
        return [x for x in t["checks"] if x["expression"] == voulu] if t else []
    if c["type"] == "maximum":
        t, cols = lieu(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
        return [x for x in (t or {}).get("maximums", []) if [x["colonne"]] == cols and x["max"] == c["max"] and x.get("condition") == si
                and any(f["colonnes"] == cols and f["table"] == x["table"] and f["colonnes_cibles"] == [x["cible"]] for f in t["cles_etrangeres"])]
    if c["type"] in ("valeurs", "intervalle", "format"):
        t, k = col(c["attribut"])
        return [x for x in (t["checks"] if t else []) if x["expression"]["type"] == c["type"] and x["expression"]["colonne"] == k
                and all(x["expression"][n] == c.get(n, False) for n in
                        {"valeurs": ("valeurs",), "format": ("modeles",)}.get(c["type"], ("min", "max", "min_exclu", "max_exclu")))]
    if c["type"] == "comparaison":
        (t, g), (_, d) = col(c["gauche"]), col(c["droite"])
        return [x for x in (t["checks"] if t else []) if x["expression"] == {"type": "comparaison", "gauche": g, "operateur": c["operateur"],
                                                                             "droite": d}]
    if c["type"] == "unique":
        ou = lieu(c["attributs"][0])[0]
        cols = set(ensemble(c["attributs"]))
        return [u for u in (ou["uniques"] if ou and all(lieu(a)[0] is ou for a in c["attributs"]) else [])
                if set(u["colonnes"]) == cols and u.get("condition") == si]
    t, k = col(c["attribut"])
    if c["type"] == "transitions":
        return [x for x in (t["transitions"] if t else []) if x["colonne"] == k and x["initiales"] == c["initiales"]
                and x["transitions"] == c["transitions"]
                and [(y["vers"], y["valeurs"]) for y in x["interdit_si"]] == [(y["vers"], y["valeurs"]) for y in c.get("interdit_si", [])]]
    cible = tables.get(c["cible"]) or (liens[c["cible"]][0] if c["cible"] in liens else None)
    return [v for v in (cible["verrous"] if t and cible else []) if v["condition"]["table"] == t["nom"]
            and v["condition"]["colonne"] == k and v["condition"]["valeurs"] == c["valeurs"]]


# --- impact d'une modification ------------------------------------------------
def _par_id(valeur: Any, chemin: str = "") -> dict[str, Any]:
    """Éléments identifiés d'un contenu : par identifiant, ou par nom de table et de colonne."""
    out: dict[str, Any] = {}
    if isinstance(valeur, dict):
        if "colonnes" in valeur and "cle_primaire" in valeur:
            t = valeur["nom"]
            out[f"table {t}"] = {k: v for k, v in valeur.items() if k != "colonnes"}
            out |= {f"colonne {t}.{c['nom']}": c for c in valeur["colonnes"]}
            return out
        if "champs" in valeur and isinstance(valeur.get("cle"), dict):      # collection d'un plan de documents
            return {f"collection {valeur['nom']}": {k: v for k, v in valeur.items() if k != "champs"}} | _champs(valeur["champs"], valeur["nom"])
        if isinstance(valeur.get("id"), str):
            return {valeur["id"]: valeur}
        for v in valeur.values():
            out |= _par_id(v)
    elif isinstance(valeur, list):
        for v in valeur:
            out |= _par_id(v)
    return out


def _champs(champs: list[dict], devant: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for c in champs:
        out[f"champ {devant}.{c['nom']}"] = {k: v for k, v in c.items() if k != "champs"}
        out |= _champs(c.get("champs", []), f"{devant}.{c['nom']}")
    return out


def _nom(x: Any) -> str:
    return str(x.get("nom") or x.get("enonce") or x.get("phrase") or x.get("question") or "") if isinstance(x, dict) else ""


def aligner(ancien: Any, neuf: Any) -> tuple[Any, Any]:
    """Les deux contenus, comparables : la raison des réponses n'était pas archivée avant, elle ne compte que si les deux l'ont."""
    x, y = (json.loads(json.dumps(v)) for v in (ancien, neuf))

    def sans(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: sans(e) for k, e in v.items() if k != "raison" or not str(v.get("id")).startswith("Q-")}
        return [sans(e) for e in v] if isinstance(v, list) else v
    vieux = any(i.startswith("Q-") and "raison" not in q for v in (x, y) for i, q in _par_id(v).items())
    return (sans(x), sans(y)) if vieux else (x, y)


def changements(ancien: Any, neuf: Any) -> dict[str, dict]:
    """Éléments identifiés qui diffèrent : {identifiant: {nature, nom, champs: {champ: (avant, après)}}}."""
    a, b = map(_par_id, aligner(ancien, neuf))
    out = {}
    for i in sorted(a.keys() | b.keys()):
        if a.get(i) != b.get(i):
            champs = {k: (a[i].get(k), b[i].get(k)) for k in sorted(a[i].keys() | b[i].keys()) if a[i].get(k) != b[i].get(k)} \
                if i in a and i in b else {}
            out[i] = {"nature": "ajouté" if i not in a else "supprimé" if i not in b else "modifié",
                      "nom": _nom(b.get(i) or a.get(i)), "champs": champs}
    return out


def parties(v: Any, cle: str = "contenu") -> dict[str, list]:
    """Ce qui n'a pas d'identifiant, par nom de champ, comme `preparation` : `changements` ne le voit pas."""
    out: dict[str, list] = {}
    if isinstance(v, dict):
        if isinstance(v.get("id"), str) or "colonnes" in v and "cle_primaire" in v:
            return {}
        for k, x in v.items():
            for n, y in parties(x, k).items():
                out.setdefault(n, []).extend(y)
    elif isinstance(v, list):
        # Une liste sans aucun élément identifié se compare en bloc.
        if v and not any(_par_id(x) for x in v):
            return {cle: [v]}
        for x in v:
            for n, y in parties(x, cle).items():
                out.setdefault(n, []).extend(y)
    elif v is not None:
        out[cle] = [v]
    return out


def differences(ancien: Any, neuf: Any, autour: Any) -> list[str]:
    """Une phrase par élément changé, avec ce que cela touche parmi les éléments de `autour`."""
    tous, lignes = _par_id(autour), []
    for i, c in changements(ancien, neuf).items():
        quoi = c["nature"] + (" : " + ", ".join(f"{k} ({ecart(x, y)})" for k, (x, y) in c["champs"].items())
                              if c["champs"] else "")
        touche = sorted(k for k, v in tous.items() if k != i and ID.fullmatch(i)
                        and i in ID.findall(json.dumps(v, ensure_ascii=False)))
        lignes.append(f"{i} {c['nom'][:80]} {quoi}" + (f" ; touche {', '.join(touche)}" if touche else ""))
    a, b = (parties(json.loads(json.dumps(x))) for x in (ancien, neuf))
    for k in (k for k in sorted(a.keys() | b.keys()) if k != "contenu" and a.get(k) != b.get(k)):
        x, y = (z[0] if len(z) == 1 else z for z in (a.get(k, [[]]), b.get(k, [[]])))
        lignes.append(f"{k} modifié : {ecart(x, y)}")
    return lignes


def ecart(x: Any, y: Any) -> str:
    """Ce qui change de x à y. Une liste d'objets se détaille objet par objet, sans rien couper."""
    if isinstance(x, dict) and isinstance(y, dict):
        return ", ".join(f"{k} ({ecart(x.get(k), y.get(k))})" for k in sorted(x.keys() | y.keys()) if x.get(k) != y.get(k))
    if isinstance(x, list) and isinstance(y, list):
        if any(isinstance(v, dict) for v in x + y):
            a, b = _nommes(x), _nommes(y)
            out = [f"{k} : {ecart(a[k], b[k])}" for k in a if k in b and a[k] != b[k]]
            out += [f"retiré {_court(v)}" for k, v in a.items() if k not in b] + [f"ajouté {_court(v)}" for k, v in b.items() if k not in a]
            return " ; ".join(out) or "ordre changé"
        if max(len(json.dumps(v, ensure_ascii=False)) for v in (x, y)) > 60:
            out = [f"{mot} {', '.join(map(_court, l))}" for mot, l in (("retiré", [v for v in x if v not in y]), ("ajouté", [v for v in y if v not in x])) if l]
            return " ; ".join(out) or "ordre changé"
    return f"{_court(x)} -> {_court(y)}"


def _nommes(l: list) -> dict[str, Any]:
    """Les objets d'une liste, par ce qui les désigne ; à défaut, par leur rang."""
    out: dict[str, Any] = {}
    for n, v in enumerate(l, 1):
        nom = " ".join(str(v[k]) for k in ("id", "entite", "role", "association", "patte", "ref", "table", "alias", "nom") if k in v) if isinstance(v, dict) else ""
        out[nom if nom and nom not in out else f"{nom} n° {n}".strip()] = v
    return out


def impact(projet: Path) -> dict[str, list[str]]:
    """Pour chaque élément déjà validé puis modifié : ce qui a changé, et ce que cela touche."""
    fiche, actuels, out = charger(projet, "approbations") or {}, contenus(projet), {}
    for element, neuf in actuels.items():
        ancien = (fiche.get(element) or {}).get("contenu")
        if ancien is not None and (x := aligner(ancien, neuf))[0] != x[1]:
            out[element] = differences(ancien, neuf, list(actuels.values())) or ["le contenu a changé"]
            if element == "mpd" and ancien[2] == {} and neuf[2]:        # plan validé avant que le moteur sache écrire les fichiers de cette base
                out[element].insert(0, "les fichiers de la base existent désormais, et ce qu'elle garantit elle-même est établi : c'est ce qui est à relire")
    return out


def _court(v: Any) -> str:
    """Un texte long se coupe ; un objet ou une liste, jamais."""
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 200 or not isinstance(v, str) else s[:197] + "..."
