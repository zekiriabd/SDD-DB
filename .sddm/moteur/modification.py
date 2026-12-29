"""Une modification demandée est d'abord déclarée, puis comparée à ce qui a vraiment changé. Sans IA.

L'agent écrit `modele/modification.json` avant de modifier. Deux comparaisons :
- avec la version dont part la déclaration : ce qui est déclaré a-t-il été fait, même déjà validé depuis ?
- avec la dernière validation de chaque élément : ce qui reste à valider était-il déclaré ?
Une déclaration ne vaut que jusqu'à la validation de l'élément qu'elle touche : le modèle se valide après le dictionnaire.
Le schéma physique se déduit du modèle et des décisions : ce sont elles qui se comparent, et le schéma doit en découler.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from moteur import coherence, versions
from moteur.commun import ErreurProjet, charger, contenus

PERMIS = {"ajouter": {"ajouté"}, "modifier": {"modifié"}, "renommer": {"modifié"}, "supprimer": {"supprimé"}}
QUOI = {"dictionnaire": "dictionnaire, règles, écrans, sources et réponses métier", "mcd": "modèle, règles, cas concrets et choix de modélisation",
        "mpd": "réponses techniques et décisions"}


def _bases(projet: Path, n: int) -> dict[str, Any]:
    """Contenu validé de chaque élément à la version n ; `decisions`, archivées avec le schéma physique, à part."""
    out: dict[str, Any] = {}
    for v in versions.toutes(projet)[:n]:
        for k, x in v["elements"].items():
            out[k] = x.get("contenu")
        if "mpd" in v["elements"]:
            out["decisions"] = (v.get("fichiers") or {}).get("decisions")
    return out


def reels(projet: Path, bases: dict[str, Any]) -> dict[str, dict]:
    """{identifiant ou partie: {nature, nom, champs, elements}} depuis ces contenus."""
    out: dict[str, dict] = {}

    def noter(i: str, c: dict, element: str) -> None:
        vu = out.setdefault(i, {**c, "elements": set()})     # une règle est dans le dictionnaire et dans le modèle
        vu["champs"] = {**vu["champs"], **c["champs"]}
        vu["elements"].add(element)
    for element, neuf in contenus(projet).items():
        if element not in bases:
            continue
        neuf, ancien = json.loads(json.dumps(neuf)), bases[element]
        if ancien is None:
            raise ErreurProjet(f"{element} : contenu non archivé lors de la validation, comparaison impossible")
        for i, c in coherence.changements(ancien, neuf).items():
            if element != "mpd" or i.startswith("Q-"):
                noter(i, c, element)
        if element != "mpd":
            a, b = coherence.parties(ancien), coherence.parties(neuf)
            for k in (k for k in a.keys() | b.keys() if a.get(k) != b.get(k)):
                noter(k, {"nature": "modifié", "nom": "", "champs": {}}, element)
    a, b = bases.get("decisions"), charger(projet, "decisions")
    if a is not None and b is not None:
        for k in (k for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)):
            noter(k, {"nature": "modifié", "nom": "(décision)", "champs": {}, "detail": coherence.ecart(a.get(k), b.get(k))}, "mpd")
    return out


def _controler(projet: Path) -> dict | None:
    """None : tout ce qui était déclaré est fait et validé, il n'y a plus rien à en dire."""
    from moteur import controles, generation, migration
    m = charger(projet, "modification")
    if m is None:
        raise ErreurProjet("aucune modification déclarée : écris modele/modification.json avant de modifier")
    if pb := controles.schema("modification", m):
        raise ErreurProjet(f"modification.json : {pb[0]}")
    toutes = versions.lister(projet)
    depart, derniere = m["version"], len(toutes)
    if depart > derniere:
        raise ErreurProjet(f"modification.json part de la version {depart}, mais la dernière validée est la version {derniere}")
    # Élément validé depuis la déclaration : ce qu'elle autorisait pour lui est consommé.
    consommes = {k: v["version"] for v in toutes[depart:] for k in v["elements"]}
    bases = _bases(projet, derniere)
    faits, restants, declares = reels(projet, _bases(projet, depart)), reels(projet, bases), {}
    for x in (c for d in m["demandes"] for c in d["changements"]):
        for i in x["vises"]:
            declares.setdefault(i, []).append(x)
    oublis = [f"{i} : « {x['type']} » déclaré, rien n'a changé" for i, l in sorted(declares.items()) for x in l if i not in faits]
    if depart < derniere and not oublis and not any(c["elements"] - consommes.keys() for c in restants.values()):
        return None
    trop = []
    for i, c in sorted(restants.items()):
        ici, dits = f"{i} {c['nom'][:60]}".strip(), declares.get(i, [])
        permis = [x for x in dits if c["nature"] in PERMIS[x["type"]]]
        champs = c.get("detail") or ", ".join(c["champs"])
        if not dits:
            trop.append(f"{ici} {c['nature']}" + (f" ({champs})" if champs else "") + " sans avoir été déclaré")
        elif not c["elements"] - consommes.keys():
            trop.append(f"{ici} {c['nature']}" + (f" ({champs})" if champs else "") + " après la validation de la version "
                        f"{max(consommes[e] for e in c['elements'])}, qui a clos cette déclaration : déclare la nouvelle demande")
        elif not permis:
            trop.append(f"{ici} {c['nature']}, alors que « {' ou '.join(dict.fromkeys(x['type'] for x in dits))} » était déclaré")
        elif not any(x["type"] == "modifier" and "champs" not in x for x in permis):
            libres = {f for x in permis for f in (["nom"] if x["type"] == "renommer" else x.get("champs", []))}
            trop += [f"{ici} : champ {f} modifié, non déclaré" for f in c["champs"] if f not in libres]
    if "mpd" in contenus(projet) and generation.resultat(projet) is not None and (pb := migration.retouche(projet)):
        trop.append(pb)
    # Un élément jamais validé n'a pas de point de comparaison.
    hors = [f"{QUOI[k]} (jamais validé)" for k in contenus(projet) if k not in bases and k != "mpd"]
    hors += ["réponses techniques et décisions (jamais validées)"] if bases.get("decisions") is None else []
    hors += ["données de démonstration"] if charger(projet, "donnees") is not None else []
    return {"conforme": not trop and not oublis, "demandes": [d["demande"] for d in m["demandes"]],
            "declares": [f"{c['type']} {', '.join(c['vises'])} : {c['raison']}" for d in m["demandes"] for c in d["changements"]],
            "debordements": trop, "non_faits": oublis,
            "compares": [QUOI[k] for k in QUOI if k in bases and (k != "mpd" or bases.get("decisions") is not None)],
            "non_compares": [*hors, "cadrage, hors liste des sources"]}


def verifier(projet: Path) -> dict:
    r = _controler(projet)
    if r is None:
        raise ErreurProjet("la modification déclarée est terminée et validée : déclare la nouvelle demande seule, à partir de la dernière version")
    return r


def pour_statut(projet: Path) -> dict:
    """Le contrôle, s'il y a une modification en cours. Une déclaration terminée et validée ne compte plus."""
    if charger(projet, "modification") is None:
        return {}
    try:
        r = _controler(projet)
        return {} if r is None else {"modification": r}
    except ErreurProjet as exc:
        return {"modification": {"conforme": False, "erreur": str(exc)}}
