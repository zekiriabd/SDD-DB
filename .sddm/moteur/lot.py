"""Enregistrer en une fois tout ce qu'un échange a changé, et montrer un format en court.

Un essai réel (29/12/2026) a dépensé l'essentiel de son budget en petites modifications de fichiers, faites une par une : chaque appel
relit toute la conversation. L'agent écrit donc `modele/lot.json`, et le moteur reporte tout, ou rien.

    {"questions": {"questions": [{"id": "Q-012", "statut": "repondue", "reponse": "…", "auteur": "…", "date": "…"}]},
     "dictionnaire": {"donnees": [{"id": "ATT-014", "obligatoire": true}, {"id": "ATT-015", "retirer": ["format"]}]}}

Identifiant connu : seuls les champs donnés changent, `retirer` enlève des champs. Identifiant nouveau : l'élément est ajouté. `supprimer`
retire l'élément, sauf une question. `sources` et les autres listes sont remplacées, pas complétées. Un fichier absent est
créé : un fichier que l'agent écrit lui-même lui revient en entier à chaque modification du moteur (302 000 caractères sur un essai).

Écrire court coûte moins : une source s'écrit "SRC-001: citation exacte", "RG-003" ou "Q-002", et ce qui vaut sa valeur ordinaire (DEFAUTS) ne s'écrit pas.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from moteur import controles, hypotheses, neutre, versions
from moteur.commun import SCHEMAS, ErreurProjet, charger

FICHIERS = ("questions", "dictionnaire", "regles", "ecrans", "mcd", "exemples", "decisions")
# Listes dont les éléments n'ont pas d'id : ce qui les distingue. Vide : la liste donnée remplace l'ancienne.
CLES = {"ignores": ("element", "source"), "non_traduites": ("phrase",), "preparation": ()}
# Un premier lot n'a pas à écrire les listes vides.
VIDES = {"dictionnaire": {"concepts": [], "donnees": [], "ignores": [], "dependances": []}, "mcd": {"entites": [], "associations": [], "contraintes": []},
         "exemples": {"preparation": [], "cas": []}}
# Champs qu'un élément nouveau n'a pas à écrire.
DEFAUTS = {"concepts": {"synonymes": []}, "donnees": {"defaut": None, "calculee": False, "figee": False, "donnee_personnelle": False},
           "regles": {"destination": None}, "questions": {"serie": "metier", "bloquante": False, "statut": "hypothese"},
           "associations": {"attributs": []}, "entites": {"attributs": []}}
SOURCE = re.compile(r"(SRC-\d{3,})(?:\s*\(([^)]+)\))?\s*(?::\s*(.+))?", re.S)
COURT = 12      # au-delà, le bilan compte au lieu de nommer


def enregistrer(projet: Path) -> dict:
    lot = charger(projet, "lot")
    if not isinstance(lot, dict) or not lot:
        raise ErreurProjet("écris d'abord modele/lot.json : {\"questions\": {\"questions\": [{\"id\": \"Q-012\", …}]}, …}")
    pb, neufs, bilan, relue = [], {}, {}, None
    if isinstance(lot.get("relecture"), list):      # un objet : le fichier de l'ancien parcours, traité plus bas
        suites = lot.pop("relecture")
        from moteur import relecture
        pb, relue = relecture.traiter(projet, suites, bool(lot))
    for nom, listes in lot.items():
        actuel = charger(projet, nom) if nom in FICHIERS else None
        if nom not in FICHIERS:
            pb.append(f"{nom} : fichier inconnu ; possibles : {', '.join(FICHIERS)}")
            continue
        if not isinstance(listes, dict):
            pb.append(f"{nom} : un objet est attendu, comme dans {nom}.json")
            continue
        listes = _sources_longues(_idem(listes))
        if nom == "exemples":
            _demandes_longues(listes)
        if nom == "ecrans":
            _ecrans_longs(projet, listes, actuel)
        neuf = json.loads(json.dumps(actuel or (neutre.par_defaut(projet) if nom == "decisions" else VIDES.get(nom, {}))))
        if nom == "decisions":
            pb += _decider(listes, neuf, bilan)
        else:
            for cle, elements in listes.items():
                pb += _reporter(nom, cle, elements, neuf, bilan)
        if nom == "questions" and not controles.schema(nom, neuf):
            hypotheses.raisons_a_jour((actuel or {"questions": []})["questions"], neuf["questions"])
        controles.retablir_accents(projet, neuf)
        try:
            _completer(nom, neuf)
        except (TypeError, AttributeError, KeyError, ValueError):       # une forme inattendue : le schéma, juste après, dit laquelle
            pb += [] if controles.schema(nom, neuf) else [f"{nom} : forme inattendue ; relis `projet.py format {nom}`"]
        if actuel is None:
            bilan.setdefault("crees", []).append(f"{nom}.json")
        pb += controles.schema(nom, neuf)
        neufs[nom] = neuf
    if not pb and "questions" in neufs:
        pb = hypotheses.non_montrees(projet, neufs["questions"]["questions"])
    if pb:
        raise ErreurProjet("rien n'est enregistré, corrige modele/lot.json : " + " ; ".join(pb[:12]))
    for nom, neuf in neufs.items():
        versions.deposer(projet / "modele" / f"{nom}.json", neuf)
    if relue is not None:
        relecture.deposer(projet, relue)
    (projet / "modele" / "lot.json").unlink()       # en dernier : coupé avant, le lot se rejoue sans dommage
    return {k: v if len(v) <= COURT else len(v) for k, v in bilan.items()}


def _completer(nom: str, neuf: dict) -> None:
    """Ce que l'agent n'a pas à écrire, et que le reste de son lot dit déjà."""
    if nom == "dictionnaire":
        _sources_des_dependances(neuf)
    elif nom == "mcd":
        places = {a for x in neuf["entites"] + neuf["associations"] for a in x.get("attributs", [])}
        for x in neuf["entites"]:       # l'identifiant fait partie des attributs : l'oublier là ne vaut pas un aller-retour
            if isinstance(i := x.get("identifiant"), dict):
                x["attributs"] = [a for a in i.get("attributs", []) if a not in places] + x.get("attributs", [])
        for x in neuf["associations"]:      # la preuve de l'association vaut pour ses nombres, sauf preuve propre à une patte
            if x.get("pattes") and all(p.get("verbe") for p in x["pattes"]):
                x.pop("phrases", None)      # le moteur les tire des verbes
            for p in x.get("pattes") or []:
                p.setdefault("sources", x.get("sources", []))


def _decider(champs: dict, neuf: dict, bilan: dict) -> list[str]:
    """Reporte des décisions, qui n'ont pas d'identifiant : un objet se complète clé par clé, une liste ou une valeur remplace l'ancienne."""
    retirer = champs.get("retirer", [])
    if not isinstance(retirer, list) or any(not isinstance(x, str) for x in retirer):
        return ["decisions : `retirer` est une liste de noms de champs"]
    for k in retirer:       # d'abord : retirer et donner le même champ le remplace en entier
        neuf.pop(k, None)
    for k, v in champs.items():
        if k != "retirer":
            neuf[k] = {**neuf[k], **v} if isinstance(v, dict) and isinstance(neuf.get(k), dict) else v
    bilan.setdefault("modifies", []).extend(dict.fromkeys([*(k for k in champs if k != "retirer"), *retirer]))
    return []


def _reporter(nom: str, cle: str, elements: Any, neuf: dict, bilan: dict) -> list[str]:
    """Reporte une liste du lot dans `neuf` ; rend les problèmes."""
    ici, champs_cle = f"{nom}.{cle}", CLES.get(cle, ("id",))
    if not isinstance(elements, list) or not isinstance(neuf.setdefault(cle, []), list) or any(
            not isinstance(e, dict) or any(not isinstance(e.get(k), str) for k in champs_cle) for e in elements):
        return [f"{ici} : une liste d'éléments avec leur {' et leur '.join(champs_cle) or 'contenu'} est attendue"]
    if not champs_cle:
        neuf[cle] = elements
        bilan.setdefault("modifies", []).append(cle)
        return []

    def cle_de(e: dict) -> tuple:
        return tuple(e.get(k) for k in champs_cle)
    if len({cle_de(e) for e in elements}) != len(elements):
        return [f"{ici} : le même {' et le même '.join(champs_cle)} est donné deux fois"]
    pb, connus = [], {cle_de(e): e for e in neuf[cle] if isinstance(e, dict)}
    for e in elements:
        k, retirer = cle_de(e), e.get("retirer", [])
        if not isinstance(retirer, list) or any(not isinstance(x, str) for x in retirer):
            pb.append(f"{ici} {k[0]} : `retirer` est une liste de noms de champs")
        elif "supprimer" in e:
            if nom == "questions" or e["supprimer"] is not True or k not in connus:
                pb.append(f"{ici} {k[0]} : `supprimer` vaut true, sur un élément existant ; une question ne se supprime pas")
                continue
            neuf[cle].remove(connus.pop(k))
            bilan.setdefault("supprimes", []).append(k[0])
        else:
            if k not in connus:
                neuf[cle].append(connus.setdefault(k, json.loads(json.dumps(DEFAUTS.get(cle, {})))))
                if cle == "regles":
                    connus[k]["compris"] = e.get("enonce")
                bilan.setdefault("ajoutes", []).append(k[0])
            else:
                bilan.setdefault("modifies", []).append(k[0])
            neuves = {x: v for x, v in e.items() if x != "retirer"}
            if cle == "regles" and "enonce" in neuves and "compris" not in neuves and connus[k].get("compris") == connus[k].get("enonce"):
                neuves["compris"] = neuves["enonce"]
            _citer(neuves, connus[k])
            connus[k].update(neuves)
            for x in retirer:
                connus[k].pop(x, None)
    return pb


def _idem(listes: dict) -> dict:
    """`"sources": "idem"` reprend celles de l'élément précédent : dix données tirées de la même phrase ne la recopient pas dix fois."""
    for elements in listes.values():
        avant = None
        for e in elements if isinstance(elements, list) else []:
            if isinstance(e, dict):
                if e.get("sources") in ("idem", ["idem"]) and avant is not None:
                    e["sources"] = avant
                avant = e.get("sources", avant)
    return listes


ECRANS = """ecrans.json, une entrée par écran, dans ce même lot = {
  ecrans: [{
    id: ECR-000
    source: SRC-000
    champs: {"libellé exact d'un champ ou d'une colonne": "ATT-000" | "Q-000" | "raison de l'ignorer"}
    actions?: {"libellé exact d'un bouton": "creer CPT-000" | "lire CPT-000" | "modifier CPT-000" | "supprimer CPT-000" | "ATT-000 = valeur" | "aucune"}
  }]
}"""


def _ecrans_longs(projet: Path, listes: dict, actuel: dict | None) -> None:
    """La forme courte d'un écran, un libellé et sa destination, devient la forme complète. Elle complète l'écran déjà écrit ; null retire un libellé."""
    sources = {s["id"]: s for s in charger(projet, "cadrage")["sources"]}
    avant = {e["id"]: e for e in (actuel or {"ecrans": []})["ecrans"]}
    for e in listes.get("ecrans") or []:
        if not isinstance(e, dict) or not (isinstance(e.get("champs"), dict) or isinstance(e.get("actions"), dict)):
            continue
        deja = avant.get(e.get("id"), {})
        s = sources.get(e.get("source") or deja.get("source"), {})
        ancien = s.get("nature") == "ecran-legacy"
        for cle, faire in (("champs", lambda k, v: _champ(k, v, ancien)), ("actions", _action)):
            if isinstance(e.get(cle), dict):
                tous = {x["libelle"]: x for x in deja.get(cle, [])} | {k: v if v is None else faire(k, str(v).strip()) for k, v in e[cle].items()}
                e[cle] = [x for x in tous.values() if x]
        if not deja:
            titre = Path(s.get("chemin", "écran")).stem
            for k, v in {"titre": titre, "role": titre, "acteurs": []}.items():
                e.setdefault(k, v)
        if not (e.get("actions") or deja.get("actions")):
            e["actions"] = [{"type": "aucune", "libelle": "aucune"}]


def _champ(libelle: str, vers: str, ancien: bool) -> dict:
    genre = "donnee" if re.fullmatch(r"ATT-\d{3,}", vers) else "question" if re.fullmatch(r"Q-\d{3,}", vers) else "ignore"
    return {"libelle": libelle, "controle": "affichage" if genre == "ignore" else "saisie", "obligatoire": None, "lecture_seule": False,
            **({"reprise": "abandonner" if genre == "ignore" else "garder"} if ancien else {}),
            "destination": {"type": genre, "raison" if genre == "ignore" else "ref": vers or "sans objet"}}


def _action(libelle: str, fait: str) -> dict:
    if m := re.fullmatch(r"(creer|lire|modifier|supprimer)\s+(CPT-\d{3,})", fait):
        return {"type": m[1], "concept": m[2], "libelle": libelle}
    if m := re.fullmatch(r"(ATT-\d{3,})\s*=\s*(.+)", fait):
        return {"type": "transition", "donnee": m[1], "vers": m[2].strip(), "libelle": libelle}
    return {"type": "aucune", "libelle": libelle}


def _sources_longues(x: Any, cle: str | None = None) -> Any:
    """"SRC-001 (page 2): citation" devient l'objet que le format attend."""
    if isinstance(x, dict):
        return {k: _sources_longues(v, k) for k, v in x.items()}
    if not isinstance(x, list):
        return x
    if cle != "sources":
        return [_sources_longues(y) for y in x]
    out = []
    for s in x:
        if isinstance(s, str) and (m := SOURCE.fullmatch(s.strip())):
            s = {"type": "source", "ref": m[1], **({"citation": m[3].strip()} if m[3] else {}), **({"lieu": m[2]} if m[2] else {})}
        elif isinstance(s, str) and (m := re.fullmatch(r"(RG|Q)-\d{3,}", s.strip())):
            s = {"type": "regle" if m[1] == "RG" else "question", "ref": s.strip()}
        out.append(s)
    return out


def _demandes_longues(listes: dict) -> None:
    """Une lecture ou une écriture n'a qu'une source : « SRC-001: passage exact » se range en deux champs."""
    for e in [*(listes.get("lectures") or []), *(listes.get("ecritures") or [])]:
        if isinstance(e, dict) and isinstance(e.get("source"), str) and (m := SOURCE.fullmatch(e["source"].strip())) and m[3]:
            e["source"], e["citation"] = m[1], m[3].strip()


def _sources_des_dependances(d: dict) -> None:
    """Une dépendance sans source se lit au même endroit que la donnée qu'elle détermine."""
    donnees = {a.get("id"): a for a in d.get("donnees", []) if isinstance(a, dict)}
    for x in d.get("dependances") or []:
        if isinstance(x, dict) and not x.get("sources") and isinstance(x.get("determine"), list) and x["determine"]:
            x["sources"] = (donnees.get(x["determine"][0]) or {}).get("sources", [])


def _citer(neuf: dict, ancien: dict) -> None:
    """Une source de document donnée par sa seule référence reprend ses citations d'avant : l'agent n'a pas à relire le fichier pour les recopier."""
    for cle, l in neuf.items():
        if not isinstance(l, list) or not all(isinstance(x, dict) for x in l):
            continue
        avant = [x for x in ancien.get(cle) or [] if isinstance(x, dict)]
        if cle == "sources":
            out = []
            for s in l:
                gardees = [x for x in avant if x.get("ref") == s.get("ref")] if s.get("type") == "source" and "citation" not in s else []
                out += [x for x in gardees or [s] if x not in out]
            neuf[cle] = out
        else:       # les côtés d'un lien, les pattes d'une association
            for i, x in enumerate(l):
                qui = {k: x[k] for k in ("concept", "entite", "role") if k in x}
                pareils = [y for y in avant if qui and all(y.get(k) == v for k, v in qui.items())]
                _citer(x, avant[i] if len(pareils) > 1 and i < len(avant) and avant[i] in pareils else pareils[0] if pareils else {})


def _type(s: Any, defs: dict, marge: str) -> str:
    if not isinstance(s, dict):
        return "tout" if s else "jamais"
    if "$ref" in s:
        return s["$ref"].split("/")[-1]
    if "const" in s:
        return json.dumps(s["const"], ensure_ascii=False)
    if "enum" in s:
        return " | ".join(json.dumps(x, ensure_ascii=False) for x in s["enum"])
    for k in ("oneOf", "anyOf"):
        if k in s and "properties" not in s:
            return " | ".join(dict.fromkeys(_type(x, defs, marge) for x in s[k]))
    if "properties" in s:
        requis, dedans = set(s.get("required", [])), marge + "  "
        lignes = []
        for k, v in s["properties"].items():
            note = v.get("description") if isinstance(v, dict) else None
            if k == "sources":
                lignes.append(f"{dedans}sources{'' if k in requis else '?'}: [source]")
                continue
            lignes.append(f"{dedans}{k}{'' if k in requis else '?'}: {_type(v, defs, dedans)}" + (f"   // {note}" if note else ""))
        return "{\n" + "\n".join(lignes) + f"\n{marge}}}"
    types = s.get("type")
    if "items" in s:
        out = f"[{_type(s['items'], defs, marge)}]" + (f" ({s['minItems']} au moins)" if s.get("minItems") else "")
        return out + (" | null" if isinstance(types, list) and "null" in types else "")
    out = " | ".join(types) if isinstance(types, list) else types or "tout"
    return out + (f" /{s['pattern']}/" if "pattern" in s else "")


# Champs que le format court tait : anciens, rares, ou remplis par le moteur. Le schéma complet les garde.
TUS = {"decisions": {"conseils"}, "mcd": {"phrases", "liens", "isolement_justifie"}, "dictionnaire": {"liens"},
       "questions": {"serie", "recommandation", "auteur", "date", "justification", "destinataire", "attend_de", "concerne", "concernait", "enjeu", "origine", "depend_de"}}
TOUT = ["dictionnaire", "regles", "mcd", "questions"]


def format_court(noms: list[str]) -> str:
    """Le format d'un fichier du modèle, tiré de son schéma : « ? » veut dire facultatif. Le schéma complet reste la référence."""
    entier = noms[:1] == ["tout"]
    noms = [*TOUT, *(n for n in noms[1:] if n not in TOUT)] if entier else noms
    possibles = ["tout"] + sorted(f.name.removesuffix(".schema.json") for f in SCHEMAS.glob("*.schema.json"))
    if not noms or any(n not in possibles for n in noms):
        raise ErreurProjet(f"précise le format : {', '.join(possibles)}")
    ordinaires = "Facultatif, à ne pas écrire quand il vaut : " + " ; ".join(f"{k} {json.dumps(v, ensure_ascii=False)}" for k, v in DEFAUTS.items() if k != "regles") + '. Une règle : `compris` vaut `enonce`.'
    return "\n\n".join(['source = "SRC-001: citation exacte" | "SRC-001 (page 2): citation" | "RG-003" | "Q-002" ; `"sources": "idem"` reprend celles de l\'élément juste avant dans la liste', ordinaires, *map(_format, noms), *([ECRANS] if entier else [])])


def _format(nom: str) -> str:
    # « string /^ENT-[0-9]{3,}$/ » se lit « ENT-000 » : même sens, trois fois plus court.
    texte = re.sub(r"string /\^\(?([A-Z]{1,3}(?:\|[A-Z]{1,3})*)\)?-\[0-9\]\{3,\}\$/", lambda m: " | ".join(f"{x}-000" for x in m[1].split("|")), _long(nom))
    commun = "\n    id: CTR-000\n    justifie_par: [RG-000 | Q-000] (1 au moins)"
    return texte if commun not in texte else texte.replace(commun, "\n    id: CTR-000, justifie_par: [RG-000 | Q-000]   // dans chaque type", 1).replace(commun, "")


def _long(nom: str) -> str:
    s = json.loads((SCHEMAS / f"{nom}.schema.json").read_text(encoding="utf-8"), object_hook=lambda o: {k: v for k, v in o.items() if k not in TUS.get(nom, ())})
    for cle, l in s["properties"].items():      # ce qui a une valeur ordinaire est facultatif à l'écriture
        if "required" in (l.get("items") or {}):
            l["items"]["required"] = [k for k in l["items"]["required"] if (cle == "regles" or k not in DEFAUTS.get(cle, ())) and (cle, k) not in (("regles", "compris"), ("dependances", "sources"))]
    defs = s.get("$defs", {})
    out = [f"{nom}.json = {_type(s, defs, '')}"] + [f"{k} = {_type(v, defs, '')}" for k, v in defs.items()]
    if any(k in json.dumps(s) for k in ('"if"', '"dependentRequired"')):
        out.append(f"Des règles entre champs existent en plus : l'enregistrement les vérifie, le détail est dans .sddm/schemas/{nom}.schema.json.")
    return "\n".join(out)
