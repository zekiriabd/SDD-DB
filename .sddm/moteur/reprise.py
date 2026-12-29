"""Couper le parcours en sessions courtes : dire quand, et rendre à la session neuve ce qu'elle doit savoir.

Mesure du 29/12/2026 : 95 appels, qui ont relu 135 000 jetons de conversation en moyenne. Tout ce qui compte est dans les fichiers du projet.
Les pauses déjà dites sont notées dans sceaux.json : un aller-retour avec le relecteur ne les répète pas.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from moteur import hypotheses, relectures
from moteur.commun import ErreurProjet, charger
from moteur.versions import deposer

REPONSES = 15           # réponses métier entre deux pauses
MODELE = ("ecrire-phrases", "proposer-mcd")
LONG = 28_000           # au-delà, un harness coupe la sortie d'une commande
NIVEAUX = 4             # du résumé complet au plus serré


# --- quand s'arrêter -------------------------------------------------------------------------------
def pause(projet: Path, etape: str) -> str | None:
    """Pourquoi c'est le bon moment pour une session neuve, ou rien. La pause rendue est notée : elle ne se redit pas."""
    s = charger(projet, "sceaux")
    if not s:
        return None
    dites = s.get("pauses", {})
    metier = [q for q in (charger(projet, "questions") or {}).get("questions", []) if q.get("serie") == "metier"]
    closes = sum(q.get("statut") == "repondue" for q in metier)
    if etape == "questionner-metier" and relectures.faite(projet, "extraction") and "questions" not in dites:
        nom, raison = "questions", "les documents sont lus et relus, les questions commencent"
    elif etape == "questionner-metier" and closes - dites.get("reponses", 0) >= REPONSES:
        nom, raison = "reponses", f"{closes} réponses sont enregistrées"
    elif etape in MODELE and charger(projet, "mcd") is None and "modele" not in dites:
        nom, raison = "modele", "l'analyse est finie, le modèle commence"
    else:
        return None
    deposer(projet / "modele" / "sceaux.json", {**s, "pauses": {**dites, nom: True, "reponses": closes, "nombre": dites.get("nombre", 0) + 1}})
    return (f"{raison}. Vérifie que tout ce que l'utilisateur t'a dit est enregistré, puis arrête-toi : ne pose pas de question et ne lance pas l'étape "
            f"suivante. Propose une session neuve, qui coûte moins cher : /clear (/new dans Codex), puis /modeliser {projet.name}. "
            "Il peut aussi répondre « continue »")


# --- ce qu'il faut savoir ----------------------------------------------------------------------------
def _brut(x: Any) -> Any:
    """Le même élément sans ses champs vides, ses sources réduites à leurs références : le lot remet les citations."""
    if isinstance(x, list):
        return [_brut(y) for y in x]
    if not isinstance(x, dict):
        return x
    return {k: list(dict.fromkeys(s["ref"] for s in v)) if k == "sources" else _brut(v) for k, v in x.items() if v not in (None, [], {}, "")}


def _ligne(x: dict, *tus: str) -> str:
    reste = {k: v for k, v in _brut(x).items() if k not in ("id", "nom", "phrases", *tus)}
    return f"{x['id']} {x.get('nom') or ''}".rstrip() + " " + json.dumps(reste, ensure_ascii=False, separators=(",", ":"))


def _coupe(texte: str, n: int) -> str:
    return texte if len(texte) <= n else texte[:n].rstrip() + "…"


def _close(q: dict, niveau: int) -> str:
    dit = q.get("reponse") or q.get("justification") or ""
    return f"{q['id']} [{q['sujet']}]{'' if q['statut'] == 'repondue' else ' (' + q['statut'] + ')'} {_coupe(q['question'], 160 if niveau == 0 else 60)} → {dit}"


def _attend(q: dict) -> str:
    """Une question sans réponse de l'utilisateur : le choix de l'outil ne doit pas passer pour la sienne."""
    propose = q.get("reponse") or q.get("recommandation")
    return (f"{q['id']} [{q['sujet']}] ({q['statut']}{', bloquante' if q.get('bloquante') else ''}) {q['question']}"
            + (f" — SANS RÉPONSE de l'utilisateur ; proposé par l'outil : {propose}" if propose else " — SANS RÉPONSE de l'utilisateur"))


def resume(projet: Path, page: int = 1) -> str:
    """Le projet en court, pour une session qui n'a rien vu : de plus en plus serré jusqu'à tenir dans une sortie de commande, puis en pages."""
    try:
        for niveau in range(NIVEAUX):
            if len(texte := _resume(projet, niveau)) <= LONG:
                return texte
    except (KeyError, TypeError, AttributeError) as exc:
        raise ErreurProjet(f"un fichier du modèle est mal écrit, corrige-le d'abord : python .sddm/moteur/projet.py statut {projet.name}") from exc
    pages = [""]
    for ligne in texte.split("\n"):
        ligne = _coupe(ligne, LONG)
        if len(pages[-1]) + len(ligne) >= LONG:
            pages.append("")
        pages[-1] += ligne + "\n"
    if not 1 <= page <= len(pages):
        raise ErreurProjet(f"page {page} inconnue : le résumé en a {len(pages)}")
    suite = f"\nSUITE À LIRE : python .sddm/moteur/projet.py reprise {projet.name} {page + 1}" if page < len(pages) else ""
    return f"{pages[page - 1]}\n(page {page} sur {len(pages)}){suite}"


def _resume(projet: Path, niveau: int) -> str:
    f = {n: charger(projet, n) or {} for n in ("cadrage", "dictionnaire", "regles", "questions", "relecture", "ecrans", "mcd", "exemples", "decisions")}
    c, d, m = f["cadrage"], f["dictionnaire"], f["mcd"]
    questions = f["questions"].get("questions", [])
    ouvertes = [q for q in questions if q["statut"] in ("ouverte", "differee") or hypotheses.proposee(q)]
    # Ce que l'étape exige d'abord : si le résumé est coupé, il l'est dans les réponses, déjà reportées dans le reste.
    blocs = [("Cadrage", [f"{k} : {c[k]}" for k in ("objectif", "hors_perimetre", "methode", "type_base", "famille", "mode") if c.get(k)]
              + [f"{s['id']} {s['chemin']} ({s['nature']})" for s in c.get("sources", [])]),
             ("Remarques du relecteur sans suite", [_ligne(r) for r in f["relecture"].get("remarques", []) if not r.get("suite")]),
             ("Questions à poser, ou hypothèses à montrer", [_attend(q) for q in ouvertes]),
             ("Concepts", [_ligne(x) for x in d.get("concepts", [])]),
             ("Données", [_ligne(a, *(("definition", "exemple") if niveau else ())) for a in d.get("donnees", [])]),
             ("Liens", [_ligne(x) for x in d.get("liens", [])]),
             ("Dépendances", [_ligne(x) for x in d.get("dependances", [])]),
             ("Règles", [_ligne(x, *(("compris",) if niveau > 1 else ())) for x in f["regles"].get("regles", [])]),
             *((titre, [_ligne(x, *(("definition",) if niveau else ())) for x in m.get(k, [])]) for titre, k in (
                 ("Modèle : entités", "entites"), ("Modèle : associations", "associations"), ("Modèle : sous-types", "specialisations"),
                 ("Modèle : contraintes", "contraintes"))),
             ("Lectures", [_ligne(x, *(("donnees", "filtre", "tri") if niveau > 1 else ())) for x in f["exemples"].get("lectures", [])]),
             ("Décisions techniques", [json.dumps(_brut(f["decisions"]), ensure_ascii=False, separators=(",", ":"))] if f["decisions"] else []),
             ("Écrans", [_ligne(x, *(("champs", "actions", "acteurs", "role") if niveau else ())) for x in f["ecrans"].get("ecrans", [])]),
             ("Réponses", [_close(q, niveau) for q in questions if q not in ouvertes and (niveau < 3 or not m)])]
    texte = "\n\n".join(f"## {titre}\n" + "\n".join(lignes) for titre, lignes in blocs if lignes)
    cas = len(f["exemples"].get("cas", []))
    return (f"# {projet.name}, en court\n\n{texte}\n\n" + (f"{cas} cas concrets sont écrits dans exemples.json. " if cas else "")
            + f"Pour le détail d'un élément, cherche son identifiant dans projets/{projet.name}/modele/. Une source se recopie par sa seule référence, "
            '{"type": "source", "ref": "SRC-001"} : le lot remet la citation.')
