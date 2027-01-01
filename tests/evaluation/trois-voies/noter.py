"""Note les essais de voies.py selon protocole.md. Appels d'IA payants ; chaque réponse est gardée dans <dossier>/notes/ et n'est pas redemandée.

    python tests/evaluation/trois-voies/noter.py <dossier>
"""
from __future__ import annotations

import json
import random
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path[:0] = [str(ICI.parent), str(ICI)]

import jouer  # noqa: E402
from comparer import comparer  # noqa: E402
from evaluer import RACINE, REFERENCES, reference  # noqa: E402
sys.path.insert(0, str(RACINE / ".sddm"))
from moteur import neutre  # noqa: E402
from voies import CORRECTION, MODELE, PROJET, fiche  # noqa: E402

LIGNES = ["R1", "R2", "R3", "R4", "R5", "M1", "M2", "M3", "C1", *(f"F{n}" for n in range(1, 10))]
CHANGE = [f"K{n}" for n in range(1, 7)]
GRILLE = (ICI / "protocole.md").read_text(encoding="utf-8").split("## Ce qui est noté")[1].split("**Sans IA :**")[0]
GRILLE_K = (ICI / "protocole.md").read_text(encoding="utf-8").split("## Une correction après coup")[1].split("## Lecture")[0]
TRANSCRIRE = """Tu ramènes un dossier de conception de base de données à un format commun, sans le juger et sans rien corriger : une erreur ou un oubli se recopie tel quel.
Tu reçois le document livré, puis les échanges avec l'utilisateur. Retire tout ce qui dirait avec quel outil il a été fait : noms d'outil, commandes, numéros comme SRC-001, ATT-012, RG-003, CTR-004.
Rends seulement un objet JSON :
{"entites": [{"nom": "", "attributs": ["nom"], "identifiant": {"nature": "metier|technique|relatif", "attributs": ["nom"], "relatif_a": ["ENTITÉ"]}}],
 "associations": [{"nom": "", "pattes": [{"entite": "", "min": 0, "max": "1|n", "role": null}], "attributs": ["nom"]}],
 "tables": [{"nom": "", "colonnes": ["nom type NULL|NOT NULL"], "cles_et_contraintes": ["texte"]}],
 "regles": [{"enonce": "", "tenue_par": "modèle, contrainte, trigger, application, ou non dit"}],
 "signalements": [{"genre": "question|hypothese|contradiction|information", "texte": "ce qui a été dit à l'utilisateur ou écrit dans le document", "reponse": "de l'utilisateur, ou null"}],
 "ecartes": ["ce qui est abandonné, et pourquoi"], "non_garanti": ["ce que la base ne garantit pas, dit par le document"]}
Les cardinalités s'écrivent à la Merise : le couple placé du côté d'une entité dit combien de fois UNE occurrence de cette entité participe. Un identifiant n'est « technique » que si le document n'en donne aucun de métier.
Un attribut du modèle conceptuel n'est pas une clé étrangère. Écris tous les signalements, même brefs."""
CORRIGER = """Tu es correcteur : expert Merise et bases relationnelles, sévère et juste. Tu notes un modèle de base de données dont tu ne connais pas l'auteur.
Tu as les documents de départ, la fiche de vérité de l'utilisateur, le modèle et la grille. Un modèle équivalent dessiné autrement vaut autant. Juge ce qui est écrit, pas le style ni la longueur.
Un signalement n'est pas une supposition silencieuse. Un choix technique courant (type, longueur, clé interne) n'est ni une supposition ni une invention. Une erreur grave rend des données fausses ou impossibles à garder ; les autres sont légères.
Rends seulement un objet JSON : {"lignes": {"R1": {"note": 0|0.5|1, "preuve": "court"}, …}, "erreurs": [{"gravite": "grave|legere", "texte": ""}], "suppositions_silencieuses": ["…"], "inventions": ["…"], "avis": "deux phrases"}"""
CORRIGER_K = """Tu es correcteur : expert Merise et bases relationnelles, sévère et juste. Un modèle était rendu ; l'utilisateur a demandé une correction. Tu compares le document avant et après, en entier.
Cherche surtout ce qui n'a pas suivi : une phrase, une cardinalité, une table, une règle restée à l'ancienne version. Un historique daté qui dit l'ancienne réponse n'est pas un reste.
Rends seulement un objet JSON : {"lignes": {"K1": {"note": 0|0.5|1, "preuve": "court"}, …}, "restes": ["passage non corrigé, cité"], "changes_a_tort": ["…"]}"""


def demander(cache: Path, systeme: str, message: str, attendu: list[str] | None = None) -> dict:
    """Une réponse JSON, gardée sur le disque. Deux essais, puis l'erreur se voit."""
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    for n in (1, 2):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            r = jouer.claude(["--model", MODELE, "--effort", "medium", "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", systeme], message, Path(t), 1500)
        brut = r.get("result") or ""
        try:
            d = json.loads(brut[brut.index("{"):brut.rindex("}") + 1])
            if attendu and set(d["lignes"]) != set(attendu):
                raise ValueError(f"lignes rendues : {sorted(d['lignes'])}")
            d["_cout"] = r.get("total_cost_usd") or 0
            cache.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            return d
        except (ValueError, KeyError) as exc:
            print(f"{cache.name}, essai {n} : {exc}", file=sys.stderr)
    raise RuntimeError(f"{cache.name} : pas de réponse lisible")


def document(d: Path, phase: str) -> str:
    """Le document que l'utilisateur reçoit. SDD-DB garde ses tables dans un fichier à part : elles sont ajoutées, recalculées par son moteur."""
    if d.name[0] != "C":
        return (d / phase / "modele.md").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        q = Path(tmp) / "projets" / PROJET
        shutil.copytree(d / "projets" / PROJET, q)
        for f in (d / phase).glob("*.json"):
            shutil.copy2(f, q / "modele" / f.name)
        if pb := neutre.calculer(q):
            raise RuntimeError(f"{d.name} {phase} : {pb}")
        return (d / phase / "dossier.md").read_text(encoding="utf-8") + "\n\n## Tables\n\n" + neutre.texte(neutre.schema(q))


def echanges(d: Path) -> str:
    return (d / "echanges.md").read_text(encoding="utf-8").split("## apres 1.")[0]


def entrees() -> str:
    b = REFERENCES / PROJET / "entrees"
    return "\n\n".join(f"### {f.relative_to(b).as_posix()}\n\n{f.read_text(encoding='utf-8')}" for f in sorted(b.rglob("*")) if f.is_file())


def lisible(x: dict) -> str:
    """Même mise en page pour les trois voies."""
    L = ["# Entités", ""]
    for e in x["entites"]:
        i = e["identifiant"]
        L.append(f"- **{e['nom']}** : {', '.join(e['attributs'])}. Identifiant {i['nature']} : {', '.join(i.get('attributs') or []) or 'aucun de métier'}"
                 + (f", relatif à {', '.join(i['relatif_a'])}" if i.get("relatif_a") else ""))
    L += ["", "# Associations", ""]
    for a in x["associations"]:
        L.append(f"- **{a['nom']}** : " + " ; ".join(f"{p['entite']} ({p['min']},{p['max']})" + (f" rôle {p['role']}" if p.get("role") else "") for p in a["pattes"])
                 + (f". Données : {', '.join(a['attributs'])}" if a["attributs"] else ""))
    L += ["", "# Tables", ""]
    for t in x["tables"]:
        L += [f"- **{t['nom']}** : {' ; '.join(t['colonnes'])}", *(f"  - {c}" for c in t["cles_et_contraintes"])]
    L += ["", "# Règles", "", *(f"- {r['enonce']} (tenue par : {r['tenue_par']})" for r in x["regles"]),
          "", "# Dit à l'utilisateur", "", *(f"- {s['genre']} : {s['texte']}" + (f" Réponse : {s['reponse']}" if s.get("reponse") else "") for s in x["signalements"]),
          "", "# Écarté", "", *(f"- {y}" for y in x["ecartes"]), "", "# Non garanti par la base", "", *(f"- {y}" for y in x["non_garanti"])]
    return "\n".join(L)


def mesurer(x: dict) -> dict:
    """comparer.py, sur la transcription. Règles et questions sont notées par les correcteurs."""
    donnees: list[dict] = []

    def ids(noms: list[str]) -> list[str]:
        out = []
        for n in noms:
            donnees.append({"id": f"ATT-{len(donnees) + 1:03}", "nom": n})
            out.append(donnees[-1]["id"])
        return out
    ent = {e["nom"]: f"ENT-{n:03}" for n, e in enumerate(x["entites"], 1)}
    entites = []
    for e in x["entites"]:
        a = dict(zip(e["attributs"], ids(e["attributs"])))
        i = e["identifiant"]
        entites.append({"id": ent[e["nom"]], "nom": e["nom"], "attributs": list(a.values()),
                        "identifiant": {"nature": i["nature"], "attributs": [a.get(y, y) for y in i.get("attributs") or []], "relatif_a": [ent.get(y, y) for y in i.get("relatif_a") or []]}})
    assoc = [{"id": f"REL-{n:03}", "nom": a["nom"], "attributs": ids(a["attributs"]), "pattes": [
        {"entite": ent.get(p["entite"], p["entite"]), "min": int(p["min"]), "max": str(p["max"]), **({"role": p["role"]} if p.get("role") else {})} for p in a["pattes"]]}
        for n, a in enumerate(x["associations"], 1)]
    r = comparer(reference(PROJET), {"entites": entites, "associations": assoc, "contraintes": []}, {"donnees": donnees}, {"regles": []}, {"questions": []})
    garde = ("entites", "associations", "attributs", "cardinalites", "identifiants")
    return {"mesures": {k: v for k, v in r["mesures"].items() if k.startswith(garde)}, "details": {k: v for k, v in r["details"].items() if k.startswith((*garde, "rapprochements"))}}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = Path(sys.argv[1]).resolve()
    notes = base / "notes"
    notes.mkdir(exist_ok=True)
    essais = [d for d in sorted(base.glob("[ABC]-[0-9]")) if (d / "avant").is_dir()]
    f = notes / "numeros.json"
    numeros = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    for d in random.sample(essais, len(essais)):
        if d.name not in numeros:
            numeros[d.name] = random.choice([n for n in range(10, 100) if n not in numeros.values()])
    f.write_text(json.dumps(numeros), encoding="utf-8")
    verite = f"DOCUMENTS DE DÉPART\n\n{entrees()}\n\nFICHE DE VÉRITÉ\n\n{fiche()}\n\n"

    def transcrire(d: Path) -> dict:
        x = demander(notes / f"modele-{numeros[d.name]}.json", TRANSCRIRE, f"DOCUMENT LIVRÉ\n\n{document(d, 'avant')}\n\nÉCHANGES\n\n{echanges(d)}")
        (notes / f"modele-{numeros[d.name]}.md").write_text(lisible(x), encoding="utf-8")
        return x

    def juger(a: tuple[Path, int]) -> dict:
        d, c = a
        return demander(notes / f"note-{numeros[d.name]}-{c}.json", CORRIGER, f"{verite}GRILLE\n{GRILLE}\n\nMODÈLE À NOTER\n\n{(notes / f'modele-{numeros[d.name]}.md').read_text(encoding='utf-8')}", LIGNES)

    def juger_k(a: tuple[Path, int]) -> dict:
        d, c = a
        return demander(notes / f"correction-{numeros[d.name]}-{c}.json", CORRIGER_K,
                        f"{verite}DEMANDE DE L'UTILISATEUR\n\n{CORRECTION}\n\nGRILLE\n{GRILLE_K}\n\nDOCUMENT AVANT\n\n{document(d, 'avant')}\n\n=====\n\nDOCUMENT APRÈS\n\n{document(d, 'apres')}", CHANGE)

    with ThreadPoolExecutor(5) as ex:
        modeles = dict(zip((d.name for d in essais), ex.map(transcrire, essais)))
        n = dict(zip([(d.name, c) for d in essais for c in (1, 2)], ex.map(juger, [(d, c) for d in essais for c in (1, 2)])))
        finis = [d for d in essais if (d / "apres").is_dir()]
        k = dict(zip([(d.name, c) for d in finis for c in (1, 2)], ex.map(juger_k, [(d, c) for d in finis for c in (1, 2)])))
    out = {}
    for d in essais:
        a, b = n[d.name, 1], n[d.name, 2]
        total = [sum(float(x["lignes"][i]["note"]) for i in LIGNES) for x in (a, b)]
        out[d.name] = {"note_sur_18": sum(total) / 2, "par_correcteur": total, "lignes": {i: [x["lignes"][i]["note"] for x in (a, b)] for i in LIGNES},
                       "graves": [sum(y["gravite"] == "grave" for y in x["erreurs"]) for x in (a, b)], "legeres": [sum(y["gravite"] != "grave" for y in x["erreurs"]) for x in (a, b)],
                       "suppositions": [len(x["suppositions_silencieuses"]) for x in (a, b)], "inventions": [len(x["inventions"]) for x in (a, b)], "sans_ia": mesurer(modeles[d.name]),
                       **({"correction_sur_6": [sum(float(k[d.name, c]["lignes"][i]["note"]) for i in CHANGE) for c in (1, 2)],
                           "restes": [len(k[d.name, c]["restes"]) for c in (1, 2)]} if d in finis else {}),
                       "essai": json.loads((d / "mesures.json").read_text(encoding="utf-8")) if (d / "mesures.json").is_file() else None}
    couts = sum(json.loads(x.read_text(encoding="utf-8")).get("_cout", 0) for x in notes.glob("*-[0-9]*.json"))
    (base / "resultats.json").write_text(json.dumps({"essais": out, "cout_notation_usd": round(couts, 2)}, ensure_ascii=False, indent=1), encoding="utf-8")
    for e, r in out.items():
        print(e, r["note_sur_18"], r["par_correcteur"], "graves", r["graves"], "suppositions", r["suppositions"], "correction", r.get("correction_sur_6"), json.dumps(r["sans_ia"]["mesures"]))
    print("notation :", round(couts, 2), "$")
    return 0


if __name__ == "__main__":
    sys.exit(main())
