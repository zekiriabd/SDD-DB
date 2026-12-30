"""Historique des validations : lister, comparer, restaurer.

Une validation = un fichier `versions/0001.json`, écrit par `validation.py` et jamais réécrit. Il garde ce qui a été
approuvé (`elements`) et les fichiers du modèle à cet instant (`fichiers`), pour pouvoir y revenir.
Chaque version cite le sceau de la précédente, et chaque approbation le numéro de sa version : une version changée ou une
fin d'historique effacée se voit. Les archives et approbations d'avant ces deux repères restent lisibles ; `authenticite` demande
à l'utilisateur de les reconnaître.
Sans archive, les validations d'avant l'historique sont relues dans `approbations.json`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from moteur import coherence
from moteur.commun import ErreurProjet, a_approuver, charger, contenus, empreinte

# Rendus par une restauration. Le cadrage et les relectures décrivent le présent : ils restent.
RESTAURES = ("dictionnaire", "regles", "ecrans", "mcd", "exemples", "decisions", "donnees")
ARCHIVES = (*RESTAURES, "questions", "cadrage")


def _reprises(projet: Path) -> list[dict]:
    """Validations d'avant l'historique : seule la dernière de chaque élément est connue."""
    lots: dict[tuple, dict] = {}
    for element, x in (charger(projet, "approbations") or {}).items():
        lots.setdefault((x.get("date"), x.get("auteur")), {})[element] = x
    return [{"date": d, "auteur": a, "reprise": True, "elements": {
                k: {c: x[c] for c in ("sha256", "contenu") if c in x} for k, x in e.items()}}
            for (d, a), e in sorted(lots.items(), key=lambda x: x[0][0] or "")]


SAUVEGARDE = "remets versions/{0} depuis une sauvegarde du projet"


def toutes(projet: Path) -> list[dict]:
    """Versions complètes, de la première à la dernière. Une archive modifiée, coupée ou incomplète est refusée."""
    fichiers = sorted(f for f in (projet / "versions").glob("*.json") if re.fullmatch(r"\d{4,}", f.stem))
    fiche = charger(projet, "approbations") or {}
    citees = {k: x["version"] for k, x in fiche.items() if "version" in x}
    if not fichiers and not citees:
        return [{"version": n, **v} for n, v in enumerate(_reprises(projet), 1)]
    out, avant = [], None
    derniere = max([*(int(f.stem) for f in fichiers), *citees.values()])
    presents = {int(f.stem): f for f in fichiers}
    for n in range(1, derniere + 1):
        nom = f"{n:04}.json"
        if n not in presents:
            raise ErreurProjet(f"version {n} absente de l'historique, qui en compte {derniere} : {SAUVEGARDE.format(nom)}. Sans sauvegarde, vide "
                               "toi-même versions/, supprime modele/approbations.json, et valide de nouveau depuis le début")
        try:
            v = json.loads(presents[n].read_text(encoding="utf-8"))
            sceau = v.pop("sceau")
            v.pop("signature", None)      # vue par `authenticite`
        except (UnicodeDecodeError, ValueError, KeyError, AttributeError, TypeError) as exc:
            remede = f"cette validation n'a pas abouti, supprime toi-même versions/{nom} puis valide de nouveau" \
                if n == derniere and n not in citees.values() else SAUVEGARDE.format(nom)
            raise ErreurProjet(f"version {n} illisible : {remede} ({exc})") from exc
        if sceau != empreinte(v) or v["version"] != n:
            raise ErreurProjet(f"version {n} modifiée après la validation : {SAUVEGARDE.format(nom)}")
        if "precedent" in v and v["precedent"] != avant:
            raise ErreurProjet(f"version {n} ne suit pas la version {n - 1} de l'historique, changée depuis : remets versions/ depuis une sauvegarde du projet")
        avant = sceau
        out.append(v)
    for k, n in citees.items():
        if out[n - 1]["elements"].get(k, {}).get("sha256") != fiche[k]["sha256"]:
            raise ErreurProjet(f"l'approbation de {k} ne correspond pas à la version {n} : {SAUVEGARDE.format(f'{n:04}.json')}, "
                               "ou modele/approbations.json")
    return out


def sceller(v: dict, precedentes: list[dict]) -> dict:
    """La version telle qu'elle s'archive : chaînée à la précédente, puis scellée."""
    v = json.loads(json.dumps(v))
    v["precedent"] = empreinte(precedentes[-1]) if precedentes else None
    return {**v, "sceau": empreinte(v)}


def lister(projet: Path) -> list[dict]:
    return [{**{k: v[k] for k in ("version", "date", "auteur")}, "elements": list(v["elements"]),
             **({"reprise": True} if v.get("reprise") else {})} for v in toutes(projet)]


def lire(projet: Path, n: int) -> dict:
    v = next((v for v in toutes(projet) if v["version"] == n), None)
    if v is None:
        raise ErreurProjet(f"version inconnue : {n} ; liste : python .sddm/moteur/projet.py versions {projet.name}")
    return v


def etat(projet: Path, n: int) -> dict[str, dict]:
    """Ce qui était approuvé à la version n : la dernière validation de chaque élément."""
    lire(projet, n)
    out: dict[str, dict] = {}
    for v in toutes(projet)[:n]:
        out |= v["elements"]
    return out


def comparer(projet: Path, a: int, b: int | None = None) -> dict[str, list[str]]:
    """Différences de la version a vers la version b, ou vers l'état actuel. Vide : rien n'a changé."""
    avant = etat(projet, a)
    apres = etat(projet, b) if b is not None else {k: {"sha256": empreinte(v), "contenu": v} for k, v in contenus(projet).items()}
    out: dict[str, list[str]] = {}
    for k in sorted(avant.keys() | apres.keys()):
        x, y = avant.get(k), apres.get(k)
        if x and y and x["sha256"] == y["sha256"]:
            continue
        if x is None or y is None:
            out[k] = [f"première validation après la version {a}" if x is None else
                      f"validé à la version {a}, absent de " + (f"la version {b}" if b is not None else "l'état actuel")]
        elif "contenu" not in x or "contenu" not in y:
            out[k] = ["différent, mais contenu non archivé : validation d'avant l'historique"]
        elif (z := coherence.aligner(x["contenu"], y["contenu"]))[0] != z[1]:
            out[k] = coherence.differences(x["contenu"], y["contenu"], y["contenu"]) or ["le contenu a changé"]
    return out


def deposer(f: Path, contenu: Any) -> None:
    """Écrit le fichier entier, ou pas du tout : une coupure ne laisse jamais un fichier tronqué."""
    essai = f.with_name(f".{f.name}.tmp")
    try:
        with open(essai, "w", encoding="utf-8", newline="\n") as x:
            x.write(json.dumps(contenu, ensure_ascii=False, indent=2) + "\n")
            x.flush()
            os.fsync(x.fileno())
        for reste in range(9, -1, -1):
            try:
                os.replace(essai, f)
                break
            except PermissionError:     # Windows : un antivirus ou un indexeur tient le fichier un instant
                if not reste:
                    raise
                time.sleep(0.05)
    finally:
        essai.unlink(missing_ok=True)


def _reponse(q: dict) -> str:
    return f"« {q['reponse']} »" if q.get("reponse") else f"sans réponse, {q.get('statut')}"


def restaurer(projet: Path, n: int) -> dict:
    """Remet les fichiers du modèle comme à la version n. N'approuve rien : la suite se revalide."""
    anciens = lire(projet, n).get("fichiers")
    if anciens is None:
        raise ErreurProjet(f"version {n} : validée avant l'historique, elle se compare mais ne se restaure pas")
    modele = projet / "modele"
    garde = projet / "versions" / f"avant-restauration-{datetime.now():%Y%m%d-%H%M%S-%f}"
    shutil.copytree(modele, garde)
    for nom in RESTAURES:
        if nom in anciens:
            deposer(modele / f"{nom}.json", anciens[nom])
        else:
            (modele / f"{nom}.json").unlink(missing_ok=True)
    avert = []
    if "questions" in anciens:
        connues = {q["id"]: q for q in anciens["questions"]["questions"]}
        actuelles = (charger(projet, "questions") or {"questions": []})["questions"]
        neuves = [q for q in actuelles if q["id"] not in connues]
        changees = [f"{q['id']} ({_reponse(q)} -> {_reponse(connues[q['id']])})" for q in actuelles
                    if q["id"] in connues and _reponse(q) != _reponse(connues[q["id"]])]
        deposer(modele / "questions.json", {**anciens["questions"], "questions": anciens["questions"]["questions"] + neuves})
        if neuves:
            avert.append(f"questions posées depuis, gardées, à vérifier face au modèle restauré : {', '.join(q['id'] for q in neuves)}")
        if changees:
            avert.append("réponses données depuis, revenues à leur ancienne valeur : l'utilisateur dit si c'est bien ce qu'il veut : " + " ; ".join(changees))
    if anciens.get("cadrage", {}).get("sources") != (charger(projet, "cadrage") or {}).get("sources"):
        avert.append("les documents ont changé depuis cette version : ce qui les cite est à vérifier")
    avant, ici = anciens.get("cadrage") or {}, charger(projet, "cadrage") or {}
    if avant and any(avant.get(k) != ici.get(k) for k in ("type_base", "famille")):
        avert.append("le type de base ou sa famille a changé depuis cette version, et le cadrage actuel est gardé : les décisions techniques sont à revoir")
    return {"restauree": n, "sauvegarde": garde.relative_to(projet.parents[1]).as_posix(), "avertissements": avert,
            "a_revalider": a_approuver(projet)}
