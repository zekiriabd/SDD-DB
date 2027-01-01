"""Validation dans le chat : présenter, puis valider, avec un repère. Sans IA.

`presenter` fige l'empreinte de ce qui est montré et rend une question et son repère. L'agent pose la question. Sur « Oui », il lance
`valider` avec ce repère : si quoi que ce soit a changé entre les deux, la validation est refusée. Sur Claude Code, le garde-fou
(hooks/proteger.py) lit la conversation, refuse `valider` sans un vrai « Oui » de l'utilisateur à cette question, et remet au moteur un jeton
qui sert une fois : sans lui, rien ne se valide. Les autres harness n'ont pas ce contrôle, et la version le note. Le même mécanisme sert à reconnaître d'anciennes validations (`adopter`) et à importer des réponses.
"""
from __future__ import annotations

import getpass
from datetime import datetime
from pathlib import Path

from moteur import authenticite, coherence, versions
from moteur.commun import ErreurProjet, a_approuver, charger, contenus, empreinte

QUOI = {"dictionnaire": "dictionnaire et règles", "mcd": "modèle", "mpd": "schéma physique"}
CHOIX = ["Oui", "Non, je corrige"]


def _garder(projet: Path, presentation: dict | None) -> None:
    s = {k: v for k, v in (charger(projet, "sceaux") or {}).items() if k != "presentation"}
    versions.deposer(projet / "modele" / "sceaux.json", {**s, **({"presentation": presentation} if presentation else {})})


def demander(projet: Path, action: str, sujet: str, question: str, *options: str) -> dict:
    """Fige `sujet`, l'empreinte de ce qui est montré, et rend la question à poser avec son repère."""
    repere = empreinte([action, sujet])[:8]
    _garder(projet, {"action": action, "sujet": sujet, "repere": repere})
    suite = " ".join(("python .sddm/moteur/projet.py", action, projet.name, repere, *options))
    return {"repere": repere, "question": f"{question} (repère {repere}) ?", "choix": CHOIX, "si_oui": suite,
            "si_non": "demande quoi corriger, corrige, montre ce qui a changé, puis présente de nouveau"}


def confirmer(projet: Path, action: str, sujet: str, repere: str) -> bool:
    """Le repère donné est celui de la dernière présentation, et ce qu'elle montrait n'a pas changé. Rend vrai si le garde-fou a vu le « Oui »."""
    vu = (charger(projet, "sceaux") or {}).get("presentation") or {}
    if vu.get("action") != action or vu.get("repere") != repere:
        raise ErreurProjet("ce repère n'est pas celui de la dernière présentation : présente de nouveau, puis repose la question")
    if vu["sujet"] != sujet:
        raise ErreurProjet("le modèle a changé depuis la présentation : rien n'est validé ; présente de nouveau, puis repose la question")
    vu_par_le_garde_fou = authenticite.prendre_accord(repere)
    if not vu_par_le_garde_fou and authenticite.garde_fou_attendu():
        raise ErreurProjet("le garde-fou n'a pas vu le « Oui » de l'utilisateur à cette question : pose-la, attends sa réponse, puis lance la commande rendue, telle quelle et seule")
    return vu_par_le_garde_fou


# --- le modèle ---------------------------------------------------------------------------------------
def _sujet(projet: Path) -> tuple[list[str], dict, str]:
    attente, contenu = a_approuver(projet), contenus(projet)
    return attente, contenu, empreinte({k: empreinte(contenu[k]) for k in attente})


def presenter(projet: Path) -> dict:
    attente, _, sujet = _sujet(projet)
    if not attente:
        raise ErreurProjet("rien n'attend de validation")
    change = coherence.impact(projet)
    r = demander(projet, "valider", sujet, "Validez-vous ce modèle")
    return {**r, "a_valider": [QUOI[k] for k in attente], **({"change_depuis": change} if change else {})}


def valider(projet: Path, repere: str) -> dict:
    attente, contenu, sujet = _sujet(projet)
    if not attente:
        raise ErreurProjet("rien n'attend de validation")
    vu = confirmer(projet, "valider", sujet, repere)
    quand = datetime.now().isoformat(timespec="seconds")
    valides = {k: {"sha256": empreinte(contenu[k]), "contenu": contenu[k], "auteur": getpass.getuser(), "date": quand} for k in attente}
    # L'archive d'abord : après une coupure entre les deux, rien n'est approuvé et la validation se refait.
    numero = archiver(projet, valides, vu)
    fiche = (charger(projet, "approbations") or {}) | {k: {**x, "version": numero} for k, x in valides.items()}
    versions.deposer(projet / "modele" / "approbations.json", _citer(projet, fiche))
    _garder(projet, None)
    return {"version": numero, "valide": [QUOI[k] for k in attente], "auteur": getpass.getuser(), "date": quand,
            **({} if vu else {"a_savoir": "cet outil ne permet pas de vérifier le « Oui » dans la conversation : la version le note"})}


# --- l'historique -------------------------------------------------------------------------------------
def archiver(projet: Path, valides: dict[str, dict], vu: bool = False) -> int:
    """Ajoute une version à l'historique, sans jamais en réécrire une. Rend son numéro."""
    (projet / "versions").mkdir(exist_ok=True)
    connues = versions.toutes(projet)
    if connues and not (projet / "versions" / "0001.json").exists():
        for n, v in enumerate(connues):       # validations d'avant l'historique
            connues[n] = _deposer(projet, v, connues[:n])
    x = next(iter(valides.values()))
    fichiers = {n: c for n in versions.ARCHIVES if (c := charger(projet, n)) is not None}
    n = len(connues) + 1
    _deposer(projet, {"version": n, "date": x["date"], "auteur": x["auteur"], "accord": "vu dans la conversation" if vu else "non vérifié", "fichiers": fichiers,
                      "elements": {k: {c: v[c] for c in ("sha256", "contenu")} for k, v in valides.items()}}, connues)
    return n


def _deposer(projet: Path, v: dict, precedentes: list[dict]) -> dict:
    f = projet / "versions" / f"{v['version']:04}.json"
    if f.exists():
        raise ErreurProjet(f"versions/{f.name} existe déjà : relance la commande")
    v = versions.sceller(v, precedentes)
    if not v.get("reprise"):     # reprise d'avant l'historique : la signer ferait croire à une validation d'aujourd'hui
        v = authenticite.signer(v)
    # Le registre d'abord : après une coupure, il cite une version jamais écrite, ce qui n'approuve rien.
    authenticite.inscrire(projet, {v["sceau"]})
    versions.deposer(f, v)
    return {k: x for k, x in v.items() if k not in ("sceau", "signature")}


def _citer(projet: Path, fiche: dict) -> dict:
    """Les approbations d'avant l'historique citent désormais la version qui les garde : elles restent valables après une validation partielle."""
    connues = versions.toutes(projet)
    out = {}
    for k, x in fiche.items():
        n = next((v["version"] for v in reversed(connues) if v["elements"].get(k, {}).get("sha256") == x.get("sha256")), None)
        out[k] = x if "version" in x or n is None else {**x, "version": n}
    return out


# --- anciennes validations ------------------------------------------------------------------------------
def adopter(projet: Path, repere: str | None = None) -> dict:
    """L'utilisateur reconnaît des validations que rien ne prouve. Seul le registre change, jamais le projet."""
    faux, _, postes = authenticite.examiner(projet)
    if not faux:
        return {"adoptees": 0, "message": "toutes les validations de ce projet sont déjà reconnues"}
    vues = versions.toutes(projet)
    sujet = empreinte([faux, vues])
    if repere is None:
        return {**demander(projet, "adopter", sujet, f"Reconnaissez-vous ces {len(vues)} validations comme les vôtres, ou celles d'une personne de confiance"),
                "raisons": faux, "historique": [f"version {v['version']} : {', '.join(v['elements'])}, le {v['date']}, par {v['auteur']}" for v in vues],
                "a_savoir": "rien ne change dans le projet ; seul ce poste les reconnaît désormais"}
    confirmer(projet, "adopter", sujet, repere)
    authenticite.inscrire(projet, postes=postes)
    _garder(projet, None)
    return {"adoptees": len(vues), "message": "aucun fichier du modèle n'a changé"}
