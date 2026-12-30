"""D'un schéma neutre validé au suivant : la liste des changements, et ce qu'ils coûtent. Sans IA.

L'agent en tire le script d'évolution de chaque base. Les alertes se montrent toutes à l'utilisateur, qui dit oui ou non :
PERTE (données effacées), REMPLIR (valeur à fournir pour les lignes existantes), CONTROLE (des lignes existantes peuvent enfreindre la règle),
GARANTIE (la base protège moins qu'avant). Un élément se reconnaît à son origine : un renommage n'est ni un ajout ni une perte.
"""
from __future__ import annotations

import re
from pathlib import Path

from moteur import bases, neutre, validation, versions
from moteur.commun import ErreurProjet, a_approuver, charger, empreinte

GENRES = {"uniques": "unicité", "cles_etrangeres": "clé étrangère", "checks": "contrôle", "index": "index", "transitions": "cycle de vie", "verrous": "verrou",
          "maximums": "maximum"}
PLUS_LARGE = {("entier", "grand_entier"), ("entier", "decimal"), ("date", "date_heure")}


def _avant(projet: Path, n: int | None) -> tuple[int, dict]:
    """Le dernier schéma neutre validé avant l'actuel, ou celui de la version n."""
    actuel = empreinte(neutre.schema(projet))
    for v in reversed(versions.toutes(projet)):
        x = v["elements"].get("mpd", {}).get("contenu")
        if x and x[1].get("type") == "relationnel" and (v["version"] == n if n else empreinte(x[1]) != actuel):
            return v["version"], x[1]
    raise ErreurProjet(f"aucun schéma validé à la version {n}" if n else "aucun schéma validé avant l'actuel : le script complet suffit")


def _cle(t: dict, c: dict) -> str:
    return c["origine"] or f"{t['origine']}/{c['nom']}"


def _sans_nom(o: dict) -> str:
    return empreinte({k: v for k, v in o.items() if k not in ("nom", "justifie_par")})


def comparer(a: dict, b: dict) -> tuple[list[str], list[str]]:
    """(changements, alertes) du schéma a vers le schéma b."""
    faits, alertes = [], []
    ta, tb = ({t["origine"]: t for t in m["tables"]} for m in (a, b))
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
        ca, cb = ({_cle(y, c): c for c in y["colonnes"]} for y in (x, t))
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
                rien = (y["type"]["base"], c["type"]["base"]) in PLUS_LARGE or y["type"]["base"] == c["type"]["base"] and all(
                    (c["type"].get(z) or 10**9) >= (y["type"].get(z) or 0) for z in ("longueur", "precision", "echelle"))
                if not rien:
                    alertes.append(f"PERTE : {ici} change de type, des valeurs peuvent ne plus tenir")
            if y["nullable"] != c["nullable"]:
                faits.append(f"{ici} : devient {'facultative' if c['nullable'] else 'obligatoire'}")
                alertes.append(f"GARANTIE : {ici} n'est plus obligatoire" if c["nullable"] else f"REMPLIR : {ici} devient obligatoire, les lignes vides sont à compléter")
            if y["defaut"] != c["defaut"]:
                faits.append(f"{ici} : la valeur par défaut change")
        for cle, genre in GENRES.items():
            avant, apres = ({_sans_nom(z): z for z in y.get(cle, [])} for y in (x, t))
            for k in avant.keys() - apres.keys():
                faits.append(f"{t['nom']} : retirer {genre} {avant[k]['nom']}")
                if cle != "index":
                    alertes.append(f"GARANTIE : {t['nom']} perd {genre} {avant[k]['nom']}, sauf si elle est remplacée ci-dessous")
            for k in apres.keys() - avant.keys():
                faits.append(f"{t['nom']} : ajouter {genre} {apres[k]['nom']}")
                if cle in ("uniques", "cles_etrangeres", "checks"):
                    alertes.append(f"CONTROLE : {t['nom']}, des lignes présentes peuvent enfreindre {genre} {apres[k]['nom']}")
        if x["cle_primaire"]["colonnes"] != t["cle_primaire"]["colonnes"]:
            faits.append(f"{t['nom']} : la clé primaire change")
            alertes.append(f"CONTROLE : {t['nom']}, la nouvelle clé primaire doit être unique et remplie")
    va, vb = ({v["nom"]: v for v in m.get("vues", [])} for m in (a, b))
    faits += [f"retirer la vue {n}" for n in va.keys() - vb.keys()] + [f"créer ou remplacer la vue {n}" for n, v in vb.items() if va.get(n) != v]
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
    out = []
    for b in filter(bases.est_sql, charger(projet, "cadrage")["bases"]):
        f = projet / "scripts" / f"{bases.fichier(b)}.evolution.sql"
        if not f.is_file():
            raise ErreurProjet(f"écris d'abord projets/{projet.name}/scripts/{f.name}")
        texte = f.read_text(encoding="utf-8-sig")
        oublis = [x for x in faits if not re.search(rf"(?<!\w){re.escape(_cible(x))}(?!\w)", texte, re.I)]
        if oublis:
            return {"conforme": False, "ecarts": [f"{f.name} ne parle pas de : {x}" for x in oublis]}
        (projet / "sortie" / f.name).write_bytes(f.read_bytes())
        out.append(f"projets/{projet.name}/sortie/{f.name}")
    return {"conforme": True, "annonce": "Chaque changement est dans le script. Non exécuté : essayez-le sur une copie de la base.", "fichiers": out}


def _cible(fait: str) -> str:
    """Le dernier nom technique de la phrase : c'est lui que le script doit citer."""
    if m := re.search(r"règle (RG-\d+)", fait):
        return m[1]
    if m := re.match(r"\w+\.(\w+) :", fait):
        return m[1]
    if fait.endswith("la clé primaire change"):
        return fait.split(" ")[0]
    return re.findall(r"\w+", fait)[-1]
