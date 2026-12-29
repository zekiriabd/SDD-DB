"""Phrases de cas écrites par l'agent `testeur`, qui ne voit pas le modèle, puis traduites dans `exemples.json`.

Une phrase impossible à traduire révèle un oubli du modèle. Étape demandée en mode complet, avant le modèle ; en mode
rapide, elle n'est jamais demandée, mais des phrases écrites quand même sont contrôlées de la même façon.
"""
from __future__ import annotations

import json
from pathlib import Path

from moteur.commun import ErreurProjet, charger


def _scellees(projet: Path) -> list[dict]:
    return (charger(projet, "sceaux") or {}).get("phrases", [])


def _defauts(projet: Path, x: dict) -> list[str]:
    from moteur import controles
    if pb := controles.schema("phrases", x):
        return pb
    regles = {r["id"] for r in charger(projet, "regles")["regles"]}
    connus = regles | {q["id"] for q in charger(projet, "questions")["questions"]}
    ids = [p["id"] for p in x["phrases"]]
    pb = [f"identifiant en double {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    pb += [f"{p['id']} : justification inconnue {j}" for p in x["phrases"] for j in p["justifie_par"] if j not in connus]
    pb += [f"`sans_phrase` : réponse inconnue {s['question']}" for s in x["sans_phrase"] if "question" in s and s["question"] not in connus]
    vues = {j for p in x["phrases"] for j in p["justifie_par"]} | {s["regle"] for s in x["sans_phrase"] if "regle" in s}
    return pb + [f"{r} : aucune phrase, et aucune raison dans `sans_phrase`" for r in sorted(regles - vues)]


def alterees(projet: Path) -> list[str]:
    actuelles = {p["id"]: p for p in (charger(projet, "phrases") or {"phrases": []})["phrases"]}
    return [f"{p['id']} : phrase du testeur retirée ou modifiée, remets-la telle quelle : {json.dumps(p, ensure_ascii=False)}"
            for p in _scellees(projet) if actuelles.get(p["id"]) != p]


def a_ecrire(projet: Path) -> list[str]:
    """Ce que le testeur doit encore faire ; vide si l'étape est faite, ou n'est pas demandée."""
    x = charger(projet, "phrases")
    if x is None:
        demandee = charger(projet, "cadrage")["mode"] == "complet" and charger(projet, "mcd") is None
        return ["phrases.json à écrire"] if demandee else []
    if pb := _defauts(projet, x):
        return pb
    if "phrases" not in (charger(projet, "sceaux") or {}):
        return ["phrases à enregistrer par « sceller »"]
    connues = {p["id"] for p in _scellees(projet)}
    neuves = [p["id"] for p in x["phrases"] if p["id"] not in connues]
    return [f"phrases à enregistrer par « sceller » : {', '.join(neuves)}"] if neuves else []


def sceller(projet: Path) -> dict:
    x = charger(projet, "phrases")
    if x is None:
        raise ErreurProjet("phrases.json absent : lance d'abord l'agent testeur")
    if pb := _defauts(projet, x) or alterees(projet):
        raise ErreurProjet(f"phrases.json à corriger par le testeur : {' ; '.join(pb[:5])}")
    s = charger(projet, "sceaux") or {"remarques": [], "vu": {}}
    neuves = len(x["phrases"]) - len(s.get("phrases", []))
    (projet / "modele" / "sceaux.json").write_text(json.dumps({**s, "phrases": x["phrases"]}, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8", newline="\n")
    return {"phase": "phrases", "phrases_nouvelles": neuves}


def _a_l_application(projet: Path) -> list[str]:
    """Phrases dont toutes les règles sont laissées à l'application : elles ne se jouent pas dans la base.

    Une phrase n'en est plus dès que la base en tient une partie : une contrainte cite l'une de ses règles ou réponses, ou
    l'une de ses réponses fonde une entité, une association, une patte, des sous-types ou un cas. Si elle cite une réponse,
    chaque règle doit aussi avoir son explication.
    """
    regles, m = {r["id"]: r for r in charger(projet, "regles")["regles"]}, charger(projet, "mcd") or {}
    tenues = {j for c in m.get("contraintes", []) for j in c["justifie_par"]}
    places = [x for k in ("entites", "associations", "specialisations") for x in m.get(k, [])]
    places += [x for r in m.get("associations", []) for x in r["pattes"]]
    fondees = {s["ref"] for x in places for s in x.get("sources") or []}
    fondees |= {j for c in (charger(projet, "exemples") or {}).get("cas", []) for j in c["justifie_par"]}
    out = []
    for p in (charger(projet, "phrases") or {"phrases": []})["phrases"]:
        siennes, reponses = ([j for j in p["justifie_par"] if j.startswith(x)] for x in ("RG-", "Q-"))
        if siennes and all(regles.get(j, {}).get("destination") == ["application"] and (not reponses or regles[j].get("explication"))
                           for j in siennes) and not tenues & {*siennes, *reponses} and not fondees & set(reponses):
            out.append(p["id"])
    return out


def laissees(projet: Path) -> list[str]:
    """Phrases sans aucun essai, à montrer : elles ne sont plus réclamées, mais ne disparaissent pas."""
    x = charger(projet, "exemples") or {}
    faites = {i for c in x.get("cas", []) for i in c.get("traduit", [])} | {n["phrase"] for n in x.get("non_traduites", [])}
    textes = {p["id"]: p["phrase"] for p in (charger(projet, "phrases") or {"phrases": []})["phrases"]}
    return [f"{i} laissée à l'application, sans essai dans la base : {textes[i]}" for i in _a_l_application(projet) if i not in faites]


def sans_cas(projet: Path) -> list[str]:
    """Chaque phrase a son cas, ou une question à l'utilisateur qui dit pourquoi elle n'en a pas."""
    x, exemples = charger(projet, "phrases"), charger(projet, "exemples")
    if x is None or exemples is None:
        return []
    phrases = {p["id"]: p for p in x["phrases"]}
    questions = {q["id"] for q in charger(projet, "questions")["questions"]}
    pb, traduites, dispensees = [], set(), _a_l_application(projet)
    for c in exemples["cas"]:
        for i in c.get("traduit", []):
            if (p := phrases.get(i)) is None:
                pb.append(f"{c['id']} : traduit une phrase inconnue {i}")
                continue
            traduites.add(i)
            if p["attendu"] != c["attendu"]:
                pb.append(f"{c['id']} : attend « {c['attendu']} », mais {i} attend « {p['attendu']} » : {p['phrase']}")
            if not set(p["justifie_par"]) & set(c["justifie_par"]):
                pb.append(f"{c['id']} : ne cite aucune justification de {i} ({', '.join(p['justifie_par'])})")
    for n in exemples.get("non_traduites", []):
        if n["phrase"] not in phrases:
            pb.append(f"`non_traduites` : phrase inconnue {n['phrase']}")
        elif n["question"] not in questions:
            pb.append(f"{n['phrase']} : question inconnue {n['question']}")
        else:
            traduites.add(n["phrase"])
    for i, p in phrases.items():
        if i not in traduites and i not in dispensees:
            pb.append(f"{i} : phrase du testeur sans cas dans exemples.json ({p['attendu']}) : « {p['phrase']} » ; traduis-la, ou, si le modèle "
                      "ne sait pas l'exprimer, pose la question à l'utilisateur et note-la dans `non_traduites`")
    return pb
