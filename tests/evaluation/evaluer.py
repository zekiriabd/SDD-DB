"""Évaluation des skills sur des projets de référence. Hors du parcours utilisateur ; ne lance aucune IA.

    python tests/evaluation/evaluer.py lister
    python tests/evaluation/evaluer.py preparer <projet> <dossier neuf> [--essais 3]
    python tests/evaluation/evaluer.py mesurer <projet> <dossier préparé> [--json]

Mode d'emploi : tests/evaluation/README.md
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parents[1]
sys.path.insert(0, str(ICI))

from comparer import comparer, resumer  # noqa: E402

REFERENCES = ICI / "projets"
# Ce que l'agent évalué reçoit : l'application, jamais les tests, ni la référence, ni la fiche.
APPLICATION = (".sddm", ".claude", ".gemini", ".agents", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "bootstrap.py")
PRODUITS = ("mcd", "dictionnaire", "regles", "questions")


class Refus(Exception):
    """Message à montrer tel quel."""


def references() -> list[str]:
    return sorted(d.name for d in REFERENCES.iterdir() if (d / "attendu.json").is_file())


def reference(nom: str) -> dict:
    if nom not in references():
        raise Refus(f"projet de référence inconnu : {nom} ; choix : {', '.join(references())}")
    return json.loads((REFERENCES / nom / "attendu.json").read_text(encoding="utf-8"))


def preparer(nom: str, dossier: Path, essais: int = 3) -> list[Path]:
    reference(nom)
    dossier = dossier.resolve()
    if dossier == RACINE or RACINE in dossier.parents:
        raise Refus("choisis un dossier hors de l'application : l'agent évalué y lirait les réponses")
    if dossier.exists() and any(dossier.iterdir()):
        raise Refus(f"{dossier} n'est pas vide")
    if essais < 1:
        raise Refus("au moins un essai")
    out = []
    for n in range(1, essais + 1):
        d = dossier / f"essai-{n}"
        d.mkdir(parents=True)
        for x in APPLICATION:
            if (RACINE / x).is_dir():
                shutil.copytree(RACINE / x, d / x, ignore=shutil.ignore_patterns("__pycache__"))
            elif (RACINE / x).is_file():
                shutil.copy2(RACINE / x, d / x)
        projet = d / "projets" / nom
        shutil.copytree(REFERENCES / nom / "entrees", projet / "entrees")
        for x in ("modele", "sortie"):
            (projet / x).mkdir()
        out.append(d)
    return out


def mesurer(nom: str, dossier: Path) -> dict:
    ref, essais, absents = reference(nom), {}, {}
    trouves = sorted(dossier.glob("essai-*"), key=lambda d: (len(d.name), d.name)) if dossier.is_dir() else []
    if not trouves:
        raise Refus(f"aucun essai dans {dossier}")
    for d in trouves:
        modele = d / "projets" / nom / "modele"
        if manque := [f"{x}.json" for x in PRODUITS if not (modele / f"{x}.json").is_file()]:
            absents[d.name] = f"essai inachevé, non mesuré : {', '.join(manque)} absent"
            continue
        essais[d.name] = comparer(ref, *(json.loads((modele / f"{x}.json").read_text(encoding="utf-8-sig")) for x in PRODUITS))
    return {"projet": nom, "essais": essais, "non_mesures": absents, "resume": resumer(list(essais.values())) if essais else {}}


def afficher(r: dict) -> str:
    def f(v) -> str:
        return "sans objet" if v is None else f"{v:g}"
    L = [f"# {r['projet']} : {len(r['essais'])} essai(s) mesuré(s)", ""]
    if r["resume"]:
        L += ["| Mesure | Moyenne | Plus bas | Plus haut |", "|---|---|---|---|"]
        L += [f"| {k.replace('_', ' ')} | {f(v['moyenne'])} | {f(v['min'])} | {f(v['max'])} |" for k, v in r["resume"].items()]
    for nom, e in r["essais"].items():
        L += ["", f"## {nom}", *(f"- **{k.replace('_', ' ')}** : {' ; '.join(v)}" for k, v in e["details"].items())]
    L += ["", *(f"- {k} : {v}" for k, v in r["non_mesures"].items())] if r["non_mesures"] else []
    if len(r["essais"]) < 3:
        L += ["", "Moins de trois essais mesurés : ne conclus rien de ces chiffres, les résultats varient d'une exécution à l'autre."]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("lister", "preparer", "mesurer"))
    p.add_argument("projet", nargs="?")
    p.add_argument("dossier", nargs="?", type=Path)
    p.add_argument("--essais", type=int, default=3)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    try:
        if a.action == "lister":
            print("\n".join(references()))
            return 0
        if not a.projet or a.dossier is None:
            raise Refus("précise le projet de référence et le dossier")
        if a.action == "preparer":
            for d in preparer(a.projet, a.dossier, a.essais):
                print(f"prêt : {d}  ->  /modeliser {a.projet}")
            print(f"Fiche de l'utilisateur simulé, à ne jamais donner à l'agent évalué : {REFERENCES / a.projet / 'fiche.md'}")
        else:
            r = mesurer(a.projet, a.dossier)
            print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else afficher(r))
            return 0 if r["essais"] else 1
    except Refus as exc:
        print(f"Refusé : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
