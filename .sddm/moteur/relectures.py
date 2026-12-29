"""Les trois relectures isolées, et la preuve de ce que chacune a vu.

Le relecteur écrit ses remarques dans `relecture-ajout.json`. `projet.py sceller` les numérote, les ajoute à
`relecture.json`, puis note dans `sceaux.json` les remarques et ce qui a été relu : une remarque retirée, une source
ou une réponse changée après coup se voient donc. Un relecteur d'avant écrivait `relecture.json` lui-même : c'est accepté.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from moteur import liens
from moteur.commun import ErreurProjet, charger, empreinte

DICTIONNAIRE = ("concepts", "donnees", "dependances", "liens")
PHASES = ("extraction", "reponses", "modele")
# Sans effet sur ce que la relecture du modèle vérifie : renommer ou reformuler ne la relance pas.
LIBELLES = {"nom", "definition", "phrases", "verbe"}
AJOUT = "relecture-ajout"
# Ce que couvre un sceau, par phase. Plus ancien, il ne couvrait pas tout : il reste valable tel quel, le prochain couvrira le reste.
FORMES = {"extraction": 1, "reponses": 2, "modele": 3}


def _structure(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _structure(x) for k, x in v.items() if k not in LIBELLES}
    return [_structure(x) for x in v] if isinstance(v, list) else v


def _reponses(projet: Path, champs: tuple[str, ...]) -> dict[str, str]:
    return {q["id"]: empreinte([q.get(k) for k in champs]) for q in charger(projet, "questions")["questions"]
            if q["serie"] == "metier" and not q.get("alerte") and q["statut"] in ("repondue", "hypothese", "non_applicable")}


def vu(projet: Path, phase: str) -> dict[str, str]:
    """Empreinte de chaque élément que couvre une relecture."""
    if phase == "extraction":
        return {s["chemin"]: s["sha256"] for s in charger(projet, "cadrage")["sources"]}
    if phase == "reponses":
        dico = charger(projet, "dictionnaire") or {}
        # La destination d'une règle s'écrit avec le modèle : elle se relit avec lui.
        regles = [{k: v for k, v in r.items() if k not in ("destination", "explication")} for r in (charger(projet, "regles") or {}).get("regles", [])]
        return _reponses(projet, ("question", "statut", "reponse", "justification", "raison", "sans_effet")) | {
            x["id"]: empreinte(x) for x in regles + [x for k in DICTIONNAIRE for x in dico.get(k, [])]}
    return _modele(projet) | {r["id"]: empreinte([r["destination"], r.get("explication")]) for r in (charger(projet, "regles") or {}).get("regles", [])}


def _modele(projet: Path) -> dict[str, str]:
    listes = [*(charger(projet, "mcd") or {}).values(), (charger(projet, "exemples") or {}).get("cas", [])]
    return {x["id"]: empreinte(_structure(x)) for liste in listes if isinstance(liste, list)
            for x in liste if isinstance(x, dict) and "id" in x}


def _sceaux(projet: Path) -> dict:
    return charger(projet, "sceaux") or {"remarques": [], "vu": {}}


def _relecture(projet: Path) -> dict:
    return charger(projet, "relecture") or {"remarques": []}


def _remarques(relecture: dict) -> list[dict]:
    """Les remarques sans leur suite : la suite appartient à l'agent principal, le reste au relecteur."""
    return [{k: v for k, v in r.items() if k != "suite"} for r in relecture["remarques"]]


def alterees(projet: Path, relecture: dict | None = None) -> list[str]:
    actuelles = {r["id"]: r for r in _remarques(relecture or _relecture(projet))}
    return [f"{r['id']} : remarque du relecteur retirée ou modifiée, remets-la telle quelle : {json.dumps(r, ensure_ascii=False)}"
            for r in _sceaux(projet)["remarques"] if actuelles.get(r["id"]) != r]


def _neuves(projet: Path, relecture: dict) -> list[dict]:
    connues = {r["id"] for r in _sceaux(projet)["remarques"]}
    return [r for r in _remarques(relecture) if r["id"] not in connues]


def non_scellees(projet: Path) -> list[dict]:
    return _neuves(projet, _relecture(projet))


def _comptes(relecture: dict, phase: str) -> list[dict]:
    return [c for c in relecture.get("comptes_rendus", []) if c["phase"] == phase]


def _a_sceller(projet: Path, phase: str, relecture: dict) -> bool:
    """Un compte rendu de cette phase attend son sceau."""
    return len(_comptes(relecture, phase)) > _sceaux(projet).get("comptes", {}).get(phase, 0)


def _fusion(projet: Path, phase: str, ajout: dict) -> dict | None:
    """relecture.json complété par l'ajout, sans rien réécrire de ce qui existe. None : l'ajout est déjà scellé, il ne reste qu'à le retirer.

    Une coupure a pu laisser l'ajout alors que relecture.json est écrit : rien n'y entre deux fois.
    """
    avant = _relecture(projet)
    nues = [{k: v for k, v in r.items() if k != "id"} for r in _remarques(avant)]
    recues, compte = [{"phase": phase, **r} for r in ajout["remarques"]], {"phase": phase, "relus": ajout["relus"]}
    en_cours = [{k: v for k, v in r.items() if k != "id"} for r in _neuves(projet, avant)]
    deja, attend = _comptes(avant, phase)[-1:] == [compte], _a_sceller(projet, phase, avant)
    if deja and not attend and faite(projet, phase) and not changes(projet, phase) and all(r in nues for r in recues):
        return None
    if deja and attend:
        return avant
    debut = 1 + max((int(r["id"][4:]) for r in avant["remarques"]), default=0)
    return {**avant, "remarques": avant["remarques"] + [{"id": f"REM-{n:03}", **r} for n, r in enumerate((r for r in recues if r not in en_cours), debut)],
            "comptes_rendus": avant.get("comptes_rendus", []) + [compte]}


def _complete(projet: Path, phase: str, ajout: dict) -> dict | None:
    """L'ajout fusionné, en mémoire, une fois tout contrôlé. Lève ce qui empêche de l'enregistrer."""
    from moteur import controles
    if pb := controles.schema(AJOUT, ajout):
        raise ErreurProjet(f"{pb[0]} ; le relecteur corrige son fichier")
    if pb := alterees(projet):
        raise ErreurProjet(pb[0])
    relecture = _fusion(projet, phase, ajout)
    if relecture is not None and (pb := compte_rendu(projet, phase, relecture)):
        raise ErreurProjet(pb)
    return relecture


def en_attente(projet: Path) -> tuple[str | None, str | None] | None:
    """(phase, ce qui empêche de l'enregistrer) d'un ajout du relecteur pas encore enregistré ; None s'il n'y en a pas."""
    ajout = charger(projet, AJOUT)
    if ajout is None:
        return None
    phase = ajout.get("phase") if isinstance(ajout, dict) else None
    try:
        _complete(projet, phase, ajout)
    except ErreurProjet as exc:
        return phase if phase in PHASES else None, str(exc)
    return phase, None


def compte_rendu(projet: Path, phase: str, relecture: dict) -> str | None:
    """Ce qui manque au compte rendu du relecteur : un sceau sans relecture ne prouverait rien."""
    if not _a_sceller(projet, phase, relecture):
        return (f"aucun nouveau compte rendu pour la phase « {phase} » : lance l'agent relecteur, qui écrit ses remarques et ce qu'il a lu "
                f"dans {AJOUT}.json")
    ids = {s["chemin"]: s["id"] for s in charger(projet, "cadrage")["sources"]}
    # Une source ou un élément retiré ne se relit plus.
    a_lire = {ids.get(x, x) for x in changes(projet, phase) if x in _actuel(projet, phase)}
    if manque := sorted(a_lire - set(_comptes(relecture, phase)[-1]["relus"])):
        return f"le compte rendu du relecteur ne cite pas {', '.join(manque)} : relance-le, il doit tout relire"
    return None


def faite(projet: Path, phase: str) -> bool:
    return phase in _sceaux(projet)["vu"]


def changes(projet: Path, phase: str) -> list[str]:
    """Éléments ajoutés, modifiés ou retirés depuis la relecture. Une réponse retirée n'est plus à relire."""
    avant, apres = _sceaux(projet)["vu"].get(phase, {}), _actuel(projet, phase)
    ids = {i for i in avant if phase != "reponses" or not i.startswith("Q-")} | apres.keys()
    return sorted(i for i in ids if avant.get(i) != apres.get(i))


def _actuel(projet: Path, phase: str) -> dict[str, str]:
    """`vu`, sous la forme du dernier sceau (voir `FORMES`)."""
    if not faite(projet, phase) or _sceaux(projet).get("formes", {}).get(phase, 1) >= FORMES[phase]:
        return vu(projet, phase)
    return _modele(projet) if phase == "modele" else _reponses(projet, ("question", "statut", "reponse", "justification"))


def a_relire(projet: Path, phase: str) -> list[str]:
    """Pour le statut : ce qu'un nouveau passage du relecteur doit lire."""
    if not faite(projet, phase):
        return [f"première relecture : tout, soit {len(vu(projet, phase))} éléments"]
    ici, ids = _actuel(projet, phase), changes(projet, phase)
    retires = [i for i in ids if i not in ici]
    return [f"à relire : {', '.join(i for i in ids if i in ici) or 'aucun élément'}"
            + (f" ; retirés depuis, à vérifier : {', '.join(retires)}" if retires else "")]


def _presents(projet: Path) -> set[str]:
    listes = [(charger(projet, nom) or {}).get(cle, []) for nom, cles in (
        ("dictionnaire", DICTIONNAIRE), ("regles", ("regles",)), ("ecrans", ("ecrans",)), ("cadrage", ("sources",))) for cle in cles]
    return {x["id"] for liste in listes for x in liste}


def ayant_existe(projet: Path) -> set[str]:
    """Identifiants que le moteur a vus au moins une fois : sceaux et validations. Le texte d'une remarque ne prouve rien."""
    s = _sceaux(projet)
    out = {*s.get("connus", []), *s["vu"].get("reponses", {})}
    for f in [projet / "modele" / "approbations.json", *(projet / "versions").glob("*.json")]:
        if f.is_file():
            out |= set(re.findall(r'"id":\s*"([A-Z]{2,3}-\d{3,})"', f.read_text(encoding="utf-8")))
    return out


def sources_changees(projet: Path) -> list[str]:
    """Une ligne par source changée depuis la relecture, avec les éléments qui la citent."""
    refs = {s["chemin"]: s["id"] for s in charger(projet, "cadrage")["sources"]}
    elements = [e for nom, cles in (("dictionnaire", ("concepts", "donnees")), ("regles", ("regles",)), ("mcd", ("entites", "associations")))
                if (c := charger(projet, nom)) is not None for cle in cles for e in c.get(cle, [])]
    d = charger(projet, "dictionnaire")
    elements += d.get("dependances", []) + liens.sourcables(d)
    elements += [{"id": r.get("id", "?"), "sources": x.get("sources", [])} for r in (charger(projet, "mcd") or {}).get("associations", [])
                 for x in r.get("pattes", [])]
    pb = []
    for chemin in changes(projet, "extraction"):
        ref = refs.get(chemin)
        if ref is None:
            pb.append(f"{chemin} : source retirée, ce qu'elle seule justifiait est à revoir")
            continue
        citent = list(dict.fromkeys(e["id"] for e in elements if f'"ref": "{ref}"' in json.dumps(e.get("sources", []))))
        citent += [e["id"] for e in (charger(projet, "ecrans") or {"ecrans": []})["ecrans"] if e["source"] == ref]
        pb.append(f"{ref} {chemin} : ajoutée ou modifiée ; éléments qui la citent : {', '.join(citent) or 'aucun'}")
    return pb


def _sceau(projet: Path, phase: str, relecture: dict | None) -> tuple[dict, int]:
    """(sceaux.json à écrire, nombre de remarques nouvelles)."""
    from moteur import controles
    if relecture is None or (pb := controles.schema("relecture", relecture)):
        raise ErreurProjet("relecture.json absent ou invalide" + (f" : {pb[0]}" if relecture is not None else ""))
    if pb := alterees(projet, relecture):
        raise ErreurProjet(pb[0])
    s, neuves = _sceaux(projet), _neuves(projet, relecture)
    if faux := [r["id"] for r in neuves if r.get("phase", "extraction") != phase]:
        raise ErreurProjet(f"remarques d'une autre phase que « {phase} » : {', '.join(faux)} ; mets « {phase} » dans leur champ "
                           "`phase`, sans rien changer d'autre")
    return {**s, "remarques": _remarques(relecture), "vu": {**s["vu"], phase: vu(projet, phase)},
            "formes": {**s.get("formes", {}), phase: FORMES[phase]}, "connus": sorted({*s.get("connus", []), *_presents(projet)}),
            "comptes": {**s.get("comptes", {}), phase: len(_comptes(relecture, phase))}}, len(neuves)


def sceller(projet: Path, phase: str) -> dict:
    from moteur import phrases
    from moteur.versions import deposer
    if phase == "phrases":
        return phrases.sceller(projet)
    s, n = _sceau(projet, phase, charger(projet, "relecture"))
    deposer(projet / "modele" / "sceaux.json", s)
    return {"phase": phase, "remarques_nouvelles": n}


def enregistrer(projet: Path, phase: str) -> dict:
    """L'action « sceller » : contrôle tout avant d'écrire, et ne retire l'ajout du relecteur qu'en dernier. Elle peut se relancer."""
    from moteur.versions import deposer
    ajout = charger(projet, AJOUT)
    try:
        if phase == "phrases" or ajout is None:
            if phase != "phrases" and (r := charger(projet, "relecture")) is not None and (pb := compte_rendu(projet, phase, r)):
                raise ErreurProjet(pb)
            return sceller(projet, phase)
        relecture, n = _complete(projet, phase, ajout), 0
        if relecture is not None:
            s, n = _sceau(projet, phase, relecture)
            deposer(projet / "modele" / "relecture.json", relecture)
            deposer(projet / "modele" / "sceaux.json", s)
        (projet / "modele" / f"{AJOUT}.json").unlink()
    except OSError as exc:
        raise ErreurProjet(f"enregistrement incomplet, un fichier de modele/ est sans doute ouvert dans un autre programme ({exc}) : "
                           "ferme-le, puis relance la même commande ; rien ne sera enregistré deux fois") from exc
    return {"phase": phase, "remarques_nouvelles": n}
