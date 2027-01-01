"""Chemins, lecture et empreintes communs au moteur."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

VERSION = "2.0.0"
RACINE = Path(__file__).resolve().parents[2]
SCHEMAS = RACINE / ".sddm" / "schemas"
DOSSIERS = {"regles": "regle", "documents": "document",
            "ecrans-cibles": "ecran-cible", "ecrans-legacy": "ecran-legacy", "bases-legacy": "base-legacy"}


# Valeurs par défaut calculées par la base, telles qu'on les montre.
FONCTIONS = {"uuid": "uuid généré", "uuid_aleatoire": "uuid généré", "maintenant": "maintenant (UTC)",
             "aujourd_hui": "aujourd'hui"}
DOCUMENTS = ("document", "cle_valeur")      # familles NoSQL dont le moteur calcule le schéma


class ErreurProjet(Exception):
    """Erreur à montrer telle quelle à l'utilisateur."""


def console_utf8() -> None:
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")


def dossier_projet(nom: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", nom):
        raise ErreurProjet(f"nom de projet invalide : {nom!r} (minuscules, chiffres et tirets)")
    return RACINE / "projets" / nom


def charger(projet: Path, fichier: str) -> Any:
    """Contenu de modele/<fichier>.json, ou None s'il n'existe pas."""
    chemin = projet / "modele" / f"{fichier}.json"
    if not chemin.is_file():
        return None
    try:
        return json.loads(chemin.read_text(encoding="utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ErreurProjet(f"{fichier}.json illisible : {exc}") from exc


def methode(projet: Path) -> str:
    """Notation choisie au cadrage : merise ou uml. Elle ne change que l'affichage."""
    return (charger(projet, "cadrage") or {}).get("methode") or "merise"


def parcours(projet: Path) -> int:
    """2 : projet né avec le parcours unique. 1 : projet plus ancien, dont rien ne se redemande."""
    return (charger(projet, "cadrage") or {}).get("parcours", 1)


def famille(projet: Path) -> str | None:
    """Famille NoSQL choisie au cadrage ; None pour une base relationnelle, ou un projet NoSQL d'avant cette question."""
    c = charger(projet, "cadrage") or {}
    return c.get("famille") if c.get("type_base") == "nosql" else None


def sha_fichier(chemin: Path) -> str:
    return hashlib.sha256(chemin.read_bytes()).hexdigest()


def empreinte(valeur: Any) -> str:
    return hashlib.sha256(json.dumps(valeur, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def reponses(projet: Path, garder: Callable[[dict], Any], raison: bool = True) -> list[dict]:
    """Ce qu'une question engage : son texte, son statut, sa réponse, et la raison du choix.

    Approuvé avec le reste : une réponse changée, ajoutée ou retirée après coup demande une nouvelle validation.
    """
    questions = (charger(projet, "questions") or {}).get("questions", [])
    return [{k: q.get(k) for k in ("id", "question", "statut", "reponse", "justification", "bloquante",
                                 "sans_effet", *(("raison",) if raison else ()),
                                 # Seulement s'il est écrit : l'approbation d'un projet plus ancien reste valide.
                                 *(("sources",) if "sources" in q else ()))}
            for q in questions if garder(q)]


def contenus(projet: Path) -> dict[str, Any]:
    """Ce que l'utilisateur approuve, élément par élément."""
    out, fiche = _contenus(projet, raison=True), charger(projet, "approbations") or {}
    if any(k in fiche and fiche[k].get("sha256") != empreinte(v) for k, v in out.items()):
        # Approuvé avant que la raison des réponses soit couverte, et inchangé depuis : rien à redemander.
        out |= {k: v for k, v in _contenus(projet, raison=False).items() if (fiche.get(k) or {}).get("sha256") == empreinte(v)}
    return out


def _contenus(projet: Path, raison: bool) -> dict[str, Any]:
    """`raison` faux : la forme d'avant, sans la raison des réponses.

    Les réponses suivent ce qu'elles fondent : métier avec le dictionnaire, pièges de modélisation (`alerte`)
    avec le modèle, techniques avec le schéma physique.
    """
    out: dict[str, Any] = {}
    dico, regles = charger(projet, "dictionnaire"), charger(projet, "regles")
    if dico is not None and regles is not None:
        # La destination est renseignée avec le modèle : elle est approuvée avec lui.
        out["dictionnaire"] = [dico, [{k: v for k, v in r.items() if k not in ("destination", "explication")}
                                      for r in regles.get("regles", [])],
                               reponses(projet, lambda q: q["serie"] == "metier" and not q.get("alerte"), raison),
                               # Un document changé redemande une validation, même si rien n'a été réécrit.
                               [{k: s[k] for k in ("id", "chemin", "sha256")} for s in (charger(projet, "cadrage") or {"sources": []})["sources"]],
                               charger(projet, "ecrans")]
        mcd = charger(projet, "mcd")
        if mcd is not None:
            out["mcd"] = [mcd, regles, charger(projet, "exemples"),
                          reponses(projet, lambda q: q["serie"] == "metier" and q.get("alerte"), raison)]
    if parcours(projet) == 2:
        # Le script n'en fait pas partie : il traduit ce schéma, et le moteur vérifie qu'il lui est conforme.
        mpd = charger(projet, "mpd-documents" if famille(projet) in DOCUMENTS else "mpd-relationnel")
        if mpd is not None and "mcd" in out:
            out["mpd"] = ["neutre", mpd, None, reponses(projet, lambda q: q["serie"] == "technique", raison), {"decisions": charger(projet, "decisions")}]
        return out
    fichier = projet / "sortie" / "resultat.json"
    r = json.loads(fichier.read_text(encoding="utf-8")) if fichier.is_file() else {}
    # Un résultat plus ancien ne dit ni son type ni ses fichiers : le plan présent le dit, la génération effaçant toujours l'autre.
    documents = r.get("type") == "documents" or (projet / "modele" / "mpd-documents.json").is_file()
    mpd = charger(projet, "mpd-documents" if documents else "mpd-relationnel")
    if mpd is not None and r:
        # Le schéma physique est approuvé avec le script exact qui le crée ; un plan de documents, avec tous ses fichiers.
        script = projet / "sortie" / f"schema.{r['moteur']}.sql"
        dec = charger(projet, "decisions") or {}
        choix, index = {"choix_par_defaut": dec.get("choix_par_defaut")}, _index_justifies(dec)
        # Présent seulement s'il est écrit : l'approbation d'un projet plus ancien reste valide.
        if arguments := {k: dec["moteur"][k] for k in ("justification", "criteres", "ecartes") if dec.get("moteur", {}).get(k)}:
            choix["moteur"] = {"id": "choix du moteur", **arguments}
        if ecartes := dec.get("index_ecartes"):
            choix["index_ecartes"] = [{"id": f"index écarté pour {x['lecture']}", "justification": x["justification"]} for x in ecartes]
        if droits := dec.get("droits"):
            f = projet / "sortie" / f"droits.{r['moteur']}.sql"
            choix["droits"] = {"roles": [{"id": f"rôle {x['role']}", **x} for x in droits], "script": sha_fichier(f) if f.is_file() else None}
        livre = {f: sha_fichier(projet / "sortie" / f) for f in r.get("fichiers", []) if (projet / "sortie" / f).is_file()} if documents else (
            sha_fichier(script) if script.is_file() else None)
        out["mpd"] = [r["moteur"], mpd, livre,
                      reponses(projet, lambda q: q["serie"] == "technique", raison), choix]
        if index:
            avec = [*out["mpd"][:4], {**choix, "index": index}]
            # Approuvé avant que la justification des index soit couverte, et inchangé depuis : rien à redemander.
            ancien = (charger(projet, "approbations") or {}).get("mpd") or {}
            if ancien.get("sha256") != empreinte(out["mpd"]):
                out["mpd"] = avec
    return out


def _index_justifies(decisions: dict) -> list[dict]:
    """Un identifiant par index : un changement de justification se lit alors dans la liste des changements."""
    return [{"id": f"index {i['table']} ({', '.join(i['attributs'])})", "justification": i["justification"]}
            for i in decisions.get("index", []) if i.get("justification")]


def empreintes(projet: Path) -> dict[str, str]:
    return {k: empreinte(v) for k, v in contenus(projet).items()}


def a_approuver(projet: Path) -> list[str]:
    approuve = charger(projet, "approbations") or {}
    return [k for k, v in empreintes(projet).items()
            if (approuve.get(k) or {}).get("sha256") != v]
