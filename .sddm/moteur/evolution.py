"""D'un schéma neutre validé au suivant : la liste des changements, et ce qu'ils coûtent. Sans IA.

L'agent en tire le script d'évolution de chaque base. Les alertes se montrent toutes à l'utilisateur, qui dit oui ou non :
PERTE (données effacées), REMPLIR (valeur à fournir pour les lignes existantes), CONTROLE (des lignes existantes peuvent enfreindre la règle),
GARANTIE (la base protège moins qu'avant). Un élément se reconnaît à son origine : un renommage n'est ni un ajout ni une perte.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from moteur import bases, neutre, remise, securite, traduction, validation, versions
from moteur.commun import ErreurProjet, a_approuver, charger, empreinte

GENRES = {"uniques": "unicité", "cles_etrangeres": "clé étrangère", "checks": "contrôle", "index": "index", "transitions": "cycle de vie", "verrous": "verrou",
          "maximums": "maximum"}
PLUS_LARGE = {("entier", "grand_entier"), ("date", "date_heure")}


def _avant(projet: Path, n: int | None) -> tuple[int, dict]:
    """Le dernier schéma neutre validé avant l'actuel, ou celui de la version n."""
    actuel = empreinte(neutre.schema(projet))
    for v in reversed(versions.toutes(projet)):
        x = v["elements"].get("mpd", {}).get("contenu")
        if x and x[1].get("type") == "relationnel" and (v["version"] == n if n else empreinte(x[1]) != actuel):
            return v["version"], x[1]
    raise ErreurProjet(f"aucun schéma validé à la version {n}" if n else "aucun schéma validé avant l'actuel : le script complet suffit")


def _liens(t: dict, origines: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    """Colonne d'un lien -> (association, entité visée, patte) : une table d'association a plusieurs colonnes de même origine."""
    return {f["colonnes"][0]: (f["origine"], origines.get(f["table"], f["table"]), f.get("patte") or "") for f in t["cles_etrangeres"] if len(f["colonnes"]) == 1}


def _colonnes(t: dict, ici: dict, autre: dict) -> dict[tuple, dict]:
    """Les colonnes par ce qui les identifie. Un rôle renommé reste la même colonne ; un lien qui vise une autre entité en est une nouvelle."""
    out, rang, connues = {}, {}, set(autre.values())
    for c in t["colonnes"]:
        k = (c["origine"] or f"{t['origine']}/{c['nom']}",)
        if c["nom"] in ici:
            k = ici[c["nom"]]
            if k not in connues or not k[2]:        # patte sans équivalent en face : on la reconnaît à sa place parmi celles qui restent
                rang[k[:2]] = rang.get(k[:2], 0) + 1
                k = (*k[:2], rang[k[:2]])
        out[k] = c
    return out


def _tient(a: dict, b: dict) -> bool:
    """Toute valeur du type a entre-t-elle dans le type b ?"""
    entiers = [x["precision"] - (x["echelle"] or 0) if x.get("precision") else None for x in (a, b)]
    if (a["base"], b["base"]) == ("entier", "decimal"):
        return entiers[1] is None or entiers[1] >= 10
    if a["base"] != b["base"]:
        return (a["base"], b["base"]) in PLUS_LARGE
    return all((y if y is not None else 10**9) >= (x if x is not None else 10**9) for x, y in (
        (a.get("longueur"), b.get("longueur")), (a.get("echelle"), b.get("echelle")), tuple(entiers)))


def _sans_nom(o: dict) -> str:
    return empreinte({k: v for k, v in o.items() if k not in ("nom", "justifie_par")})


def _renomme(o: dict, cle: str, ici: str, tables: dict[str, str], cols: dict[str, dict[str, str]]) -> dict:
    """L'élément d'avant, écrit avec les noms d'aujourd'hui : une table ou une colonne renommée ne retire ni n'ajoute aucune garantie."""
    o = json.loads(json.dumps(o))

    def c(table: str, nom: str) -> str:
        return cols.get(table, {}).get(nom, nom)

    def tous(x: dict, table: str, *cles: str) -> None:
        for k in cles:
            if isinstance(x.get(k), list):
                x[k] = [c(table, y) for y in x[k]]
            elif isinstance(x.get(k), str):
                x[k] = c(table, x[k])
    tous(o, ici, "colonnes", "colonne", "colonnes_libres")
    tous(o.get("condition") or {}, o.get("condition", {}).get("table", ici), "colonne")       # d'une unicité, d'un maximum ; d'un verrou, sur sa table
    e = o.get("expression") or {}
    tous(e, ici, "colonne", "gauche", "droite", "colonnes", "obligatoires", "vides")
    tous(e.get("si") or {}, ici, "colonne")
    if "table" in o:        # clé étrangère, maximum : ce qui est visé est dans l'autre table
        tous(o, o["table"], "colonnes_cibles", "cible")
        o["table"] = tables.get(o["table"], o["table"])
    for x in [*o.get("interdit_si", []), *([o["condition"]] if "liens" in (o.get("condition") or {}) else [])]:
        if "vers" in x:
            tous(x, x["table"], "colonne")
        x["liens"] = [[c(ici, g), c(x["table"], d)] for g, d in x["liens"]]
        x["table"] = tables.get(x["table"], x["table"])
    return o


def comparer(a: dict, b: dict) -> tuple[list[str], list[str]]:
    """(changements, alertes) du schéma a vers le schéma b."""
    faits, alertes = [], []
    ta, tb = ({t["origine"]: t for t in m["tables"]} for m in (a, b))
    na, nb = ({t["nom"]: t["origine"] for t in m["tables"]} for m in (a, b))
    tables = {t["nom"]: tb[o]["nom"] for o, t in ta.items() if o in tb}
    cols = {}       # table d'avant -> {colonne d'avant: colonne d'aujourd'hui}
    for o, x in ta.items():
        if o in tb:
            la, lb = _liens(x, na), _liens(tb[o], nb)
            apres = _colonnes(tb[o], lb, la)
            cols[x["nom"]] = {c["nom"]: apres[k]["nom"] for k, c in _colonnes(x, la, lb).items() if k in apres}
    for o, t in ta.items():
        if o not in tb:
            faits.append(f"supprimer la table {t['nom']}")
            alertes.append(f"PERTE : toutes les lignes de {t['nom']}")
    for o, t in tb.items():
        if o not in ta:
            faits.append(f"créer la table {t['nom']}")
            continue
        x = ta[o]
        if x["nom"] != t["nom"]:
            faits.append(f"renommer la table {x['nom']} en {t['nom']}")
        la, lb = _liens(x, na), _liens(t, nb)
        ca, cb = _colonnes(x, la, lb), _colonnes(t, lb, la)
        for k, c in ca.items():
            if k not in cb:
                faits.append(f"{t['nom']} : supprimer la colonne {c['nom']}")
                alertes.append(f"PERTE : les valeurs de {t['nom']}.{c['nom']}")
        for k, c in cb.items():
            ici = f"{t['nom']}.{c['nom']}"
            if k not in ca:
                faits.append(f"{t['nom']} : ajouter la colonne {c['nom']}")
                if not c["nullable"] and not c["defaut"] and not c["auto"] and not c.get("calcul"):
                    alertes.append(f"REMPLIR : {ici} est obligatoire, sans valeur pour les lignes déjà présentes")
                continue
            y = ca[k]
            if y["nom"] != c["nom"]:
                faits.append(f"{t['nom']} : renommer {y['nom']} en {c['nom']}")
            if y["type"] != c["type"]:
                faits.append(f"{ici} : passer de {neutre._type(y['type'])} à {neutre._type(c['type'])}")
                if not _tient(y["type"], c["type"]):
                    alertes.append(f"PERTE : {ici} change de type, des valeurs peuvent ne plus tenir")
            if y["nullable"] != c["nullable"]:
                faits.append(f"{ici} : devient {'facultative' if c['nullable'] else 'obligatoire'}")
                alertes.append(f"GARANTIE : {ici} n'est plus obligatoire" if c["nullable"] else f"REMPLIR : {ici} devient obligatoire, les lignes vides sont à compléter")
            if y.get("calcul") != c.get("calcul"):
                faits.append(f"{ici} : {'la formule change' if y.get('calcul') and c.get('calcul') else 'est maintenant calculée' if c.get('calcul') else 'ne se calcule plus'}")
                if c.get("calcul"):
                    alertes.append(f"PERTE : les valeurs de {ici} sont remplacées par le nouveau calcul")
            if y["defaut"] != c["defaut"]:
                faits.append(f"{ici} : la valeur par défaut change")
        for cle, genre in GENRES.items():
            avant = {_sans_nom(_renomme(z, cle, x["nom"], tables, cols)): z for z in x.get(cle, [])}
            apres = {_sans_nom(z): z for z in t.get(cle, [])}
            faits += [f"{t['nom']} : renommer {genre} {z['nom']} en {apres[k]['nom']}" for k, z in avant.items() if k in apres and apres[k]["nom"] != z["nom"]]
            for k in (z for z in avant if z not in apres):       # jamais un ensemble : son ordre change à chaque lancement, et l'accord avec lui
                faits.append(f"{t['nom']} : retirer {genre} {avant[k]['nom']}")
                if cle != "index":
                    alertes.append(f"GARANTIE : {t['nom']} perd {genre} {avant[k]['nom']}, sauf si elle est remplacée ci-dessous")
            for k in (z for z in apres if z not in avant):
                faits.append(f"{t['nom']} : ajouter {genre} {apres[k]['nom']}")
                if cle in ("uniques", "cles_etrangeres", "checks"):
                    alertes.append(f"CONTROLE : {t['nom']}, des lignes présentes peuvent enfreindre {genre} {apres[k]['nom']}")
        if x["cle_primaire"]["nom"] != t["cle_primaire"]["nom"]:
            faits.append(f"{t['nom']} : renommer la clé primaire {x['cle_primaire']['nom']} en {t['cle_primaire']['nom']}")
        if [cols[x["nom"]].get(c, c) for c in x["cle_primaire"]["colonnes"]] != t["cle_primaire"]["colonnes"]:
            faits.append(f"{t['nom']} : la clé primaire change")
            alertes.append(f"CONTROLE : {t['nom']}, la nouvelle clé primaire doit être unique et remplie")
    va, vb = ({v["nom"]: v for v in m.get("vues", [])} for m in (a, b))
    faits += [f"retirer la vue {n}" for n in va if n not in vb] + [f"créer ou remplacer la vue {n}" for n, v in vb.items() if va.get(n) != v]
    ra, rb = ({r["id"]: r for r in m.get("regles", [])} for m in (a, b))
    alertes += [f"GARANTIE : la règle {i} n'est plus tenue par la base" for i in sorted(ra.keys() - rb.keys())]
    faits += [f"tenir la règle {i} : {r['enonce']}" for i, r in rb.items() if ra.get(i) != r]
    return faits, alertes


def preparer(projet: Path, n: int | None = None) -> dict:
    if a_approuver(projet):
        raise ErreurProjet("le nouveau modèle se valide avant d'écrire un script d'évolution")
    if neutre.schema(projet)["type"] != "relationnel":
        raise ErreurProjet("un plan de documents n'a pas de script d'évolution : l'application migre ses documents")
    depart, ancien = _avant(projet, n)
    faits, alertes = comparer(ancien, neutre.schema(projet))
    if not faits:
        return {"depuis": depart, "changements": [], "message": "aucun changement dans la base"}
    r = {"depuis": depart, "changements": faits, "alertes": alertes,
         "a_ecrire": [f"projets/{projet.name}/scripts/{bases.fichier(b)}.evolution.sql" for b in charger(projet, "cadrage")["bases"] if bases.est_sql(b)]}
    if alertes:
        r["accord"] = validation.demander(projet, "livrer-evolution", empreinte([depart, faits, alertes]), "Acceptez-vous ces conséquences sur les données existantes", *([str(n)] if n else []))
    return r


def livrer(projet: Path, repere: str | None, n: int | None = None) -> dict:
    """Copie les scripts d'évolution dans sortie/, une fois les alertes acceptées et chaque nom modifié retrouvé dans le texte."""
    depart, ancien = _avant(projet, n)
    faits, alertes = comparer(ancien, neutre.schema(projet))
    if alertes:
        validation.confirmer(projet, "livrer-evolution", empreinte([depart, faits, alertes]), repere or "")
    out, essais, perdus = [], {}, _perdus(faits)
    for b in filter(bases.est_sql, charger(projet, "cadrage")["bases"]):
        f = projet / "scripts" / f"{bases.fichier(b)}.evolution.sql"
        if not f.is_file():
            raise ErreurProjet(f"écris d'abord projets/{projet.name}/scripts/{f.name}")
        texte = f.read_text(encoding="utf-8-sig")
        moteur = "\n".join((traduction.ecrire(neutre.schema(projet), b) or {}).values())
        if pb := securite.controler(texte, b, "evolution", moteur, perdus):
            return {"conforme": False, "securite": [f"{f.name}, {x}" for x in pb], "a_faire": "retire du script ce qui est refusé"}
        oublis = [x for x in faits if not re.search(rf"(?<!\w){re.escape(_cible(x))}(?!\w)", texte, re.I)]
        if oublis:
            return {"conforme": False, "ecarts": [f"{f.name} ne parle pas de : {x}" for x in oublis]}
        essais[bases.nom(b)] = e = (traduction.essayer_evolution(ancien, neutre.schema(projet), b, texte, perdus) if remise.essai_voulu(projet)
                                    else {"verdict": "non_essaye", "raison": "l'utilisateur lance lui-même ses scripts"})
        if e["verdict"] == "echec":
            return {"conforme": False, "ecarts": [f"{f.name}, joué sur une base d'essai vide : {x}" for x in e["problemes"]]}
        (projet / "sortie" / f.name).write_bytes(f.read_bytes())
        out.append(f"projets/{projet.name}/sortie/{f.name}")
    joue = essais and all(e["verdict"] == "essaye" for e in essais.values())
    return {"conforme": True, "fichiers": out, "essais": essais,
            "annonce": f"Chaque changement est dans le script, aucun ordre dangereux trouvé. {'Joué sur une base d’essai vide, il mène bien au nouveau schéma' if joue else 'Non exécuté'} : "
                       "essayez-le sur une copie de la vraie base, avec ses données."}


def _perdus(faits: list[str]) -> set[str]:
    """Les tables et colonnes que ces changements suppriment : rien d'autre ne peut l'être."""
    return {m[1].lower() for x in faits if (m := re.search(r"supprimer la (?:table|colonne) (\S+)$", x))}


def _cible(fait: str) -> str:
    """Le dernier nom technique de la phrase : c'est lui que le script doit citer."""
    if m := re.search(r"règle (RG-\d+)", fait):
        return m[1]
    if m := re.match(r"\w+\.(\w+) :", fait):
        return m[1]
    if fait.endswith("la clé primaire change"):
        return fait.split(" ")[0]
    return re.findall(r"\w+", fait)[-1]
