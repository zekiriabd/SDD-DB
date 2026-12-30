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
         "exemples": {"preparation": [], "cas": []}, "decisions": neutre.DECISIONS}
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
    pb, neufs, bilan = [], {}, {}
    for nom, listes in lot.items():
        actuel = charger(projet, nom) if nom in FICHIERS else None
        if nom not in FICHIERS:
            pb.append(f"{nom} : fichier inconnu ; possibles : {', '.join(FICHIERS)}")
            continue
        if not isinstance(listes, dict):
            pb.append(f"{nom} : un objet est attendu, comme dans {nom}.json")
            continue
        listes = _sources_longues(listes)
        neuf = json.loads(json.dumps(actuel or VIDES.get(nom, {})))
        if nom == "decisions":
            pb += _decider(listes, neuf, bilan)
        else:
            for cle, elements in listes.items():
                pb += _reporter(nom, cle, elements, neuf, bilan)
        if nom == "dictionnaire":
            _sources_des_dependances(neuf)
        elif nom == "mcd":
            for x in neuf["associations"]:      # la preuve de l'association vaut pour ses nombres, sauf preuve propre à une patte
                for p in x.get("pattes") or []:
                    p.setdefault("sources", x.get("sources", []))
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
    (projet / "modele" / "lot.json").unlink()       # en dernier : coupé avant, le lot se rejoue sans dommage
    return {k: v if len(v) <= COURT else len(v) for k, v in bilan.items()}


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
            _citer(neuves, connus[k])
            connus[k].update(neuves)
            for x in retirer:
                connus[k].pop(x, None)
    return pb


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


def format_court(noms: list[str]) -> str:
    """Le format d'un fichier du modèle, tiré de son schéma : « ? » veut dire facultatif. Le schéma complet reste la référence."""
    possibles = sorted(f.name.removesuffix(".schema.json") for f in SCHEMAS.glob("*.schema.json"))
    if not noms or any(n not in possibles for n in noms):
        raise ErreurProjet(f"précise le format : {', '.join(possibles)}")
    ordinaires = "Ne s'écrit pas quand il vaut : " + " ; ".join(f"{k} {json.dumps(v, ensure_ascii=False)}" for k, v in DEFAUTS.items()) + '. Une règle : `compris` vaut `enonce`.'
    return "\n\n".join(['source = "SRC-001: citation exacte" | "SRC-001 (page 2): citation" | "RG-003" | "Q-002"', ordinaires, *map(_format, noms)])


def _format(nom: str) -> str:
    s = json.loads((SCHEMAS / f"{nom}.schema.json").read_text(encoding="utf-8"))
    defs = s.get("$defs", {})
    out = [f"{nom}.json = {_type(s, defs, '')}"] + [f"{k} = {_type(v, defs, '')}" for k, v in defs.items()]
    if any(k in json.dumps(s) for k in ('"if"', '"dependentRequired"')):
        out.append(f"Des règles entre champs existent en plus : « controler » les vérifie, le détail est dans .sddm/schemas/{nom}.schema.json.")
    return "\n".join(out)
