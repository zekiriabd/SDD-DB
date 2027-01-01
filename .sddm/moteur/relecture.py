"""La relecture par un agent neuf : l'IA juge le sens, le moteur prépare ce qu'il faut lire et vérifie ce qu'elle rend.

Une cardinalité fausse, une règle oubliée ou une preuve hors sujet demandent un jugement : aucun contrôle de forme ne les voit, et l'agent qui a écrit
le modèle relit ce qu'il voulait écrire. Le relecteur, lui, n'a rien vu. Le moteur lui donne le modèle en phrases et les passages que rien ne reprend,
écarte une remarque dont la citation n'existe pas, et ne laisse aucune remarque sans suite : corrigée, posée à l'utilisateur, ou écartée avec sa raison.
"""
from __future__ import annotations

import json
from pathlib import Path

from moteur import controles, notation, sens, versions
from moteur.commun import ErreurProjet, charger, parcours

FICHIER = "relecture-modele"
ANCIEN = "relecture-modele.md"
CHAMPS = ("element", "defaut", "source", "citation", "proposition")
SUITES = ("corrigee", "question", "ecartee")
MAX = 12


def rendue(projet: Path) -> bool:
    return (projet / "modele" / f"{FICHIER}.json").is_file()


def due(projet: Path) -> bool:
    """Une fois, avant la première validation. Une petite modification d'un modèle déjà validé ne la relance pas, sauf exigence forte."""
    exigence = charger(projet, "cadrage").get("exigence")
    if (projet / "modele" / ANCIEN).is_file() or exigence == "rapide" or parcours(projet) != 2 and exigence != "forte":
        return False
    return not rendue(projet) and (exigence == "forte" or not any((projet / "versions").glob("[0-9]*.json")))


def a_fournir(projet: Path) -> dict:
    """Ce que le relecteur ouvre après les documents."""
    regles = charger(projet, "regles")["regles"]
    return {"modele_en_phrases": notation.lecture(charger(projet, "mcd")), "regles": [f"{r['id']} {r['enonce']}" for r in regles],
            "passages_que_rien_ne_reprend": sens.sans_reprise(projet),
            "ecrire": f"projets/{projet.name}/modele/{FICHIER}.json"}


def defauts(projet: Path) -> list[str]:
    """Ce qui empêche de lire le fichier du relecteur."""
    try:
        x = charger(projet, FICHIER)
    except (ErreurProjet, json.JSONDecodeError) as exc:
        return [f"{FICHIER}.json illisible : {exc}"]
    l = x.get("remarques") if isinstance(x, dict) else None
    if not isinstance(l, list) or any(not isinstance(r, dict) for r in l):
        return [f"{FICHIER}.json : {{\"remarques\": [{{{', '.join(CHAMPS)}}}]}} est attendu, ou une liste vide"]
    return [f"remarque {n} : il manque {', '.join(m)}" for n, r in enumerate(l, 1) if (m := [c for c in CHAMPS if not isinstance(r.get(c), str) or not r[c].strip()])]


def remarques(projet: Path) -> tuple[list[dict], list[dict]]:
    """(retenues, rejetées). Une remarque s'appuie sur un passage réel : sinon le relecteur aussi aurait inventé."""
    if not rendue(projet) or defauts(projet):
        return [], []
    x = charger(projet, FICHIER)
    sources, textes, bonnes, fausses = {s["id"]: s["chemin"] for s in charger(projet, "cadrage")["sources"]}, {}, [], []
    for n, r in enumerate(x["remarques"][:MAX], 1):
        r, ref = {**r, "id": f"R-{n}"}, r["source"].split(":")[0].split(" ")[0]
        if ref in sources and ref not in textes:
            textes[ref] = controles.texte_source(projet, sources[ref])
        t = textes.get(ref)
        sur = ref in sources and (t is None or t.partiel or controles.sans_accents(r["citation"].strip(" «».")) in controles.sans_accents(t))
        (bonnes if sur else fausses).append(r)
    return bonnes, fausses


def a_traiter(projet: Path) -> list[dict]:
    return [{k: r[k] for k in ("id", *CHAMPS)} for r in remarques(projet)[0] if not r.get("suite")]


def traiter(projet: Path, suites: object, autres: bool) -> tuple[list[str], dict | None]:
    """Reporte ce que l'agent a fait de chaque remarque : (problèmes, fichier à écrire). `autres` : le même lot change-t-il le modèle ?"""
    connues = {r["id"]: r for r in remarques(projet)[0]}
    if not isinstance(suites, list) or any(not isinstance(s, dict) or s.get("id") not in connues for s in suites):
        return [f"relecture : une liste de {{id, suite, raison}} est attendue ; remarques connues : {', '.join(connues) or 'aucune'}"], None
    pb, neuf = [], charger(projet, FICHIER)
    for s in suites:
        if s.get("suite") not in SUITES:
            pb.append(f"{s['id']} : `suite` vaut {', '.join(SUITES)}")
        elif s["suite"] == "ecartee" and not s.get("raison"):
            pb.append(f"{s['id']} : écartée sans `raison` ; l'utilisateur la lira")
        elif s["suite"] != "ecartee" and not autres:
            pb.append(f"{s['id']} : {s['suite']}, mais ce lot ne change rien au modèle ; mets la correction, ou la question, dans le même lot")
        else:
            neuf["remarques"][int(s["id"][2:]) - 1] |= {k: s[k] for k in ("suite", "raison") if s.get(k)}
    return pb, neuf


def deposer(projet: Path, neuf: dict) -> None:
    versions.deposer(projet / "modele" / f"{FICHIER}.json", neuf)


def ecartees(projet: Path) -> list[str]:
    """À dire avant l'accord : l'agent a pu écarter à tort une remarque juste."""
    return [f"remarque du relecteur écartée : {r['element']}, {r['defaut']} (raison : {r.get('raison')})" for r in remarques(projet)[0] if r.get("suite") == "ecartee"]
