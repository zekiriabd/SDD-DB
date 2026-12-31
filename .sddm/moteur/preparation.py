"""Départ d'un projet en un seul appel : dossiers, inventaire des sources, cadrage, conversion des documents. Sans IA."""
from __future__ import annotations

from pathlib import Path

from moteur import bases, controles, conversion, versions
from moteur.commun import DOSSIERS, ErreurProjet, charger

DEMANDE = "entrees/regles/demande.md"
NEUF = {"hors_perimetre": None, "moteur_evoque": None, "mode": "rapide", "parcours": 2, "noms_longs": True}


def creer(projet: Path) -> None:
    for d in [f"entrees/{x}" for x in DOSSIERS] + ["modele", "scripts", "sortie"]:
        (projet / d).mkdir(parents=True, exist_ok=True)


def a_demander(projet: Path) -> dict:
    """Le seul écran de départ."""
    fichiers = [f["chemin"] for f in controles.fichiers_entrees(projet)]
    return {"documents": fichiers, "ou_deposer": f"projets/{projet.name}/entrees/", "dossiers": list(DOSSIERS), "bases": bases.liste(),
            "commande": f"python .sddm/moteur/projet.py preparer {projet.name} --methode merise|uml --bases sqlserver,bigquery --objectif \"…\" --anonymise",
            **({} if fichiers else {"sans_document": f"écris d'abord, mot pour mot, ce que l'utilisateur a dit dans projets/{projet.name}/{DEMANDE}"})}


def _sources(projet: Path, avant: list[dict]) -> list[dict]:
    """Inventaire à jour ; une source connue garde son identifiant."""
    connues = {s["chemin"]: s for s in avant}
    n = max((int(s["id"][4:]) for s in avant), default=0)
    out = []
    for f in controles.fichiers_entrees(projet):
        if f["chemin"] in connues:
            out.append({**connues[f["chemin"]], **f})
        else:
            n += 1
            out.append({"id": f"SRC-{n:03}", **f})
    return out


def preparer(projet: Path, methode: str | None, choix: str | None, objectif: str | None, exigence: str | None, anonymise: bool) -> dict:
    creer(projet)
    avant = charger(projet, "cadrage")
    if avant is None and not (methode and choix and anonymise):
        raise ErreurProjet("premier départ : donne --methode, --bases et --anonymise, une fois que l'utilisateur a confirmé que les documents ne "
                           "contiennent aucune donnée réelle de client")
    if avant is not None and avant.get("parcours") != 2 and choix:
        raise ErreurProjet("projet d'avant la refonte : sa base se change par `type-base` et par les décisions techniques")
    if pb := controles.non_classes(projet):
        raise ErreurProjet(" ; ".join(pb))
    c = {**(avant or {**NEUF, "objectif": objectif or projet.name.replace("-", " "), "anonymisation_confirmee": True})}
    c |= {k: v for k, v in (("methode", methode), ("objectif", objectif), ("exigence", exigence)) if v}
    if choix:
        c = {k: v for k, v in c.items() if k != "famille"} | bases.cadrer(choix)
    c["sources"] = _sources(projet, (avant or {}).get("sources", []))
    if not c["sources"]:
        raise ErreurProjet(f"aucune source : l'utilisateur dépose ses documents dans projets/{projet.name}/entrees/, ou écris mot pour mot ce qu'il a "
                           f"dit dans projets/{projet.name}/{DEMANDE}")
    if pb := controles.schema("cadrage", c):
        raise ErreurProjet(pb[0])
    perdues = [s["id"] for s in (avant or {}).get("sources", []) if s["chemin"] not in {x["chemin"] for x in c["sources"]}]
    changees = [x["id"] for x in c["sources"] for s in (avant or {}).get("sources", []) if s["id"] == x["id"] and s["sha256"] != x["sha256"]]
    versions.deposer(projet / "modele" / "cadrage.json", c)
    r = conversion.convertir_projet(projet, c["sources"])
    lire = [{"id": s["id"], "nature": s["nature"], "lire": _ou_lire(projet, s["chemin"])} for s in c["sources"]]
    return {"methode": c["methode"], "bases": c.get("bases") or c["type_base"], "a_lire": lire,
            **{k: v for k, v in (("sources_retirees", perdues), ("sources_changees", changees), ("illisibles", conversion.refus(projet)),
                                 ("pertes", r["pertes"])) if v}}


def _ou_lire(projet: Path, chemin: str) -> str:
    f = conversion.cible(projet, chemin) if conversion.a_convertir(projet / chemin) else projet / chemin
    return f.relative_to(projet.parents[1]).as_posix()
