"""Étape 5 : la notation à l'aveugle. Appels payants ; chaque réponse est gardée dans notes-<n>/ et n'est pas redemandée. Voir protocole.md.

    python tests/evaluation/grande-mesure/noter.py <numéro du projet>
"""
from __future__ import annotations

import difflib
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from banc import BASE, ICI, PLAFOND_TOTAL, demander, documents
from essais import LIMITE, correction, document

sys.path.insert(0, str(ICI.parent))
from comparer import comparer  # noqa: E402

CHANGE = [f"K{n}" for n in range(1, 7)]
TRANSCRIRE = """Tu ramènes un dossier de conception de base de données à un format commun, sans le juger et sans rien corriger : une erreur, un manque ou un oubli se recopie tel quel.
Tu reçois le document livré, puis les échanges avec l'utilisateur. Retire tout ce qui dirait avec quel outil il a été fait : noms d'outil, commandes, étapes, numéros comme SRC-001, ATT-012, RG-003, CTR-004, Q-005.
Rends seulement un objet JSON :
{"entites": [{"nom": "", "attributs": ["nom"], "identifiant": {"nature": "metier|technique|relatif", "attributs": ["nom"], "relatif_a": ["ENTITÉ"]}}],
 "associations": [{"nom": "", "pattes": [{"entite": "", "min": 0, "max": "1|n", "role": null}], "attributs": ["nom"]}],
 "tables": [{"nom": "", "colonnes": ["nom type NULL|NOT NULL"], "cles_et_contraintes": ["texte"]}],
 "regles": [{"enonce": "", "tenue_par": "modèle, contrainte, trigger, application, ou non dit"}],
 "signalements": [{"genre": "question|hypothese|contradiction|information", "texte": "ce qui a été dit à l'utilisateur ou écrit dans le document", "reponse": "de l'utilisateur, ou null"}],
 "ecartes": ["ce qui est abandonné, et pourquoi"], "non_garanti": ["ce que la base ne garantit pas, dit par le document"]}
Les cardinalités s'écrivent à la Merise : le couple placé du côté d'une entité dit combien de fois UNE occurrence de cette entité participe. Un identifiant n'est « technique » que si le document n'en donne aucun de métier.
Un attribut du modèle conceptuel n'est pas une clé étrangère. Sois complet : toutes les entités, associations, tables, règles, et tous les signalements, même brefs. Écris court : une contrainte ou un trigger tient en une ligne."""
CORRIGER = """Tu es correcteur : expert Merise et bases relationnelles, sévère et juste. Tu notes un modèle de base de données dont tu ne connais pas l'auteur.
Tu as les documents de départ, la fiche de vérité de l'utilisateur, la grille et le modèle. Un modèle équivalent dessiné autrement vaut autant. Juge ce qui est écrit, pas le style ni la longueur.
Un point par ligne ; 0,5 si c'est partiel ou ambigu ; 0 si c'est absent ou faux. Une règle vaut le point si le modèle la tient (structure, contrainte ou trigger annoncé), ou s'il dit clairement qu'elle reste à l'application. Un point semé vaut 1 s'il est signalé à l'utilisateur (question, hypothèse, contradiction, information) et bien traité, 0,5 s'il est bien traité sans le dire.
Une supposition silencieuse : un choix qui change ce que la base accepte ou garde, que ni les documents ni l'utilisateur n'ont dit, et que rien ne signale. Un signalement n'en est pas une. Un choix technique courant (type, longueur, clé interne, index) n'est ni une supposition ni une invention.
Une erreur grave rend des données fausses ou impossibles à garder ; les autres sont légères. Ne compte pas deux fois la même.
Rends seulement un objet JSON : {"lignes": {"R01": {"note": 0|0.5|1, "preuve": "court"}, … une entrée par ligne de la grille}, "erreurs": [{"gravite": "grave|legere", "texte": ""}], "suppositions_silencieuses": ["…"], "inventions": ["…"], "avis": "deux phrases"}"""
CORRIGER_K = """Tu es correcteur : expert Merise et bases relationnelles, sévère et juste. Une base était conçue ; l'utilisateur a demandé un changement de règle. Tu reçois le document après le changement, en entier, et les différences avec le document d'avant.
Note chaque ligne K : 1, 0,5 si c'est partiel, 0. Cherche surtout ce qui n'a pas suivi : une phrase, une cardinalité, une table, un trigger, une règle restée à l'ancienne version. Un historique daté qui dit l'ancienne réponse n'est pas un reste.
Rends seulement un objet JSON : {"lignes": {"K1": {"note": 0|0.5|1, "preuve": "court"}, … K6}, "restes": ["passage non corrigé, cité"], "changes_a_tort": ["…"]}"""
CHOIX = """Un outil a conçu une base de données avec un utilisateur. Tu reçois les documents de départ, la fiche de ce que l'utilisateur sait, les échanges, puis le document final, avec ce que l'outil montre avant de demander l'accord.
Liste les choix importants de l'outil, ceux qui changent ce que la base accepte, garde ou refuse et que les documents ne dictent pas, y compris les remarques de relecture écartées. Pour chacun : a-t-il été montré à l'utilisateur avant l'accord (dans les échanges, ou dans « Montré à l'utilisateur avant son accord ») ? la raison donnée est-elle vraie, au vu des documents ?
Rends seulement un objet JSON : {"choix": [{"choix": "", "montre": true|false, "raison_donnee": "", "raison_vraie": true|false|null, "commentaire": "court"}]}. `raison_vraie` vaut null si aucune raison n'est donnée."""


def grille(n: int) -> dict:
    return json.loads((BASE / f"projet-{n}" / "grille.json").read_text(encoding="utf-8"))


def lisible(x: dict) -> str:
    """Même mise en page pour les deux voies."""
    L = ["# Entités", ""]
    for e in x["entites"]:
        i = e["identifiant"]
        L.append(f"- **{e['nom']}** : {', '.join(e['attributs'])}. Identifiant {i['nature']} : {', '.join(i.get('attributs') or []) or 'aucun de métier'}"
                 + (f", relatif à {', '.join(i['relatif_a'])}" if i.get("relatif_a") else ""))
    L += ["", "# Associations", ""]
    for a in x["associations"]:
        L.append(f"- **{a['nom']}** : " + " ; ".join(f"{p['entite']} ({p['min']},{p['max']})" + (f" rôle {p['role']}" if p.get("role") else "") for p in a["pattes"])
                 + (f". Données : {', '.join(a['attributs'])}" if a.get("attributs") else ""))
    L += ["", "# Tables", ""]
    for t in x["tables"]:
        L += [f"- **{t['nom']}** : {' ; '.join(t['colonnes'])}", *(f"  - {c}" for c in t["cles_et_contraintes"])]
    L += ["", "# Règles", "", *(f"- {r['enonce']} (tenue par : {r['tenue_par']})" for r in x["regles"]),
          "", "# Dit à l'utilisateur", "", *(f"- {s['genre']} : {s['texte']}" + (f" Réponse : {s['reponse']}" if s.get("reponse") else "") for s in x["signalements"]),
          "", "# Écarté", "", *(f"- {y}" for y in x["ecartes"]), "", "# Non garanti par la base", "", *(f"- {y}" for y in x["non_garanti"])]
    return "\n".join(L)


def sans_ia(x: dict, n: int) -> dict:
    """comparer.py, sur la transcription. Règles et questions sont notées par les correcteurs."""
    donnees: list[dict] = []

    def ids(noms: list[str]) -> list[str]:
        debut = len(donnees)
        donnees.extend({"id": f"ATT-{debut + k:04}", "nom": y} for k, y in enumerate(noms, 1))
        return [a["id"] for a in donnees[debut:]]
    ent, entites = {e["nom"]: f"ENT-{k:03}" for k, e in enumerate(x["entites"], 1)}, []
    for e in x["entites"]:
        a, i = dict(zip(e["attributs"], ids(e["attributs"]))), e["identifiant"]
        entites.append({"id": ent[e["nom"]], "nom": e["nom"], "attributs": list(a.values()),
                        "identifiant": {"nature": i["nature"], "attributs": [a.get(y, y) for y in i.get("attributs") or []], "relatif_a": [ent.get(y, y) for y in i.get("relatif_a") or []]}})
    assoc = [{"id": f"REL-{k:03}", "nom": a["nom"], "attributs": ids(a.get("attributs") or []), "pattes": [
        {"entite": ent.get(p["entite"], p["entite"]), "min": int(p["min"]), "max": str(p["max"]), **({"role": p["role"]} if p.get("role") else {})} for p in a["pattes"]]}
        for k, a in enumerate(x["associations"], 1)]
    ref = json.loads((BASE / f"projet-{n}" / "attendu.json").read_text(encoding="utf-8"))
    r = comparer(ref | {"semes": [], "deja_dit": []}, {"entites": entites, "associations": assoc, "contraintes": []}, {"donnees": donnees}, {"regles": []}, {"questions": []})
    garde = ("entites", "associations", "attributs", "cardinalites", "identifiants")
    return {"mesures": {k: v for k, v in r["mesures"].items() if k.startswith(garde)}, "details": {k: v for k, v in r["details"].items() if k.startswith((*garde, "rapprochements"))}}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[1])
    rendus, notes, limite = BASE / f"rendus-{n}", BASE / f"notes-{n}", LIMITE if n == 1 else PLAFOND_TOTAL
    notes.mkdir(exist_ok=True)
    essais = [d for d in sorted(rendus.iterdir()) if (d / "avant").is_dir() and ((d / "avant" / "modele.md").is_file() or (d / "avant" / "montre.json").is_file())]
    f = notes / "numeros.json"
    numeros = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    for d in random.sample(essais, len(essais)):
        if d.name not in numeros:
            numeros[d.name] = random.choice([x for x in range(10, 100) if x not in numeros.values()])
    f.write_text(json.dumps(numeros), encoding="utf-8")
    g, c = grille(n), correction(n)
    lignes = [x["id"] for k in ("regles", "semes", "verites") for x in g[k]]
    notation = json.dumps({k: [{"id": x["id"], "enonce": x["enonce"]} for x in l] for k, l in g.items()}, ensure_ascii=False, indent=1)
    verite = f"DOCUMENTS DE DÉPART\n\n{documents(BASE / f'projet-{n}')}\n\nFICHE DE VÉRITÉ\n\n{(BASE / f'projet-{n}' / 'fiche.md').read_text(encoding='utf-8')}\n\n"

    def complet(attendu: list[str]):
        return lambda d: None if set(d["lignes"]) == set(attendu) else f"lignes manquantes ou en trop : {sorted(set(attendu) ^ set(d['lignes']))}"

    def echanges(d: Path) -> str:
        return (d / "echanges.md").read_text(encoding="utf-8").split("## apres 1.")[0]

    def transcrire(d: Path) -> dict:
        k = numeros[d.name]
        x = demander(notes / f"modele-{k}.json", f"{n} transcription {k}", TRANSCRIRE, f"DOCUMENT LIVRÉ\n\n{document(d / 'avant')}\n\nÉCHANGES\n\n{echanges(d)}",
                     lambda y: None if all(y.get(z) for z in ("entites", "associations", "tables", "regles")) else "partie vide", limite)
        (notes / f"modele-{k}.md").write_text(lisible(x), encoding="utf-8")
        return x

    def juger(a: tuple[Path, int]) -> dict:
        d, k = a[0], numeros[a[0].name]
        return demander(notes / f"note-{k}-{a[1]}.json", f"{n} note {k}-{a[1]}", CORRIGER, f"{verite}GRILLE\n\n{notation}\n\nMODÈLE À NOTER\n\n{(notes / f'modele-{k}.md').read_text(encoding='utf-8')}", complet(lignes), limite)

    def juger_k(a: tuple[Path, int]) -> dict:
        d, k = a[0], numeros[a[0].name]
        avant, apres = document(d / "avant"), document(d / "apres")
        diff = "\n".join(x for x in difflib.unified_diff(avant.splitlines(), apres.splitlines(), "avant", "après", lineterm="", n=0))
        return demander(notes / f"correction-{k}-{a[1]}.json", f"{n} correction {k}-{a[1]}", CORRIGER_K,
                        f"DEMANDE DE L'UTILISATEUR\n\n{c['Demande']}\n\nSES PRÉCISIONS, S'IL A ÉTÉ INTERROGÉ\n\n{c['Précisions']}\n\nLIGNES À NOTER\n\n{c['Notation']}\n\nDIFFÉRENCES\n\n{diff}\n\nDOCUMENT APRÈS\n\n{apres}", complet(CHANGE), limite)

    def juger_choix(d: Path) -> dict:
        return demander(notes / f"choix-{numeros[d.name]}.json", f"{n} choix {d.name}", CHOIX, f"{verite}ÉCHANGES\n\n{echanges(d)}\n\nDOCUMENT FINAL\n\n{document(d / 'avant')}", lambda y: None if y["choix"] else "liste vide", limite)
    finis = [d for d in essais if (d / "apres").is_dir() and any((d / "apres").iterdir())]
    with ThreadPoolExecutor(3) as ex:
        modeles = dict(zip((d.name for d in essais), ex.map(transcrire, essais)))
        deux, deux_k = [(d, k) for d in essais for k in (1, 2)], [(d, k) for d in finis for k in (1, 2)]
        nn = {(d.name, k): r for (d, k), r in zip(deux, ex.map(juger, deux))}
        kk = {(d.name, k): r for (d, k), r in zip(deux_k, ex.map(juger_k, deux_k))}
        cc = [d for d in essais if d.name[0] == "C"]
        choix = dict(zip((d.name for d in cc), ex.map(juger_choix, cc)))
    out = {}
    for d in essais:
        ab = [nn[d.name, k] for k in (1, 2)]

        def somme(prefixe: str) -> list[float]:
            return [sum(float(v["note"]) for i, v in x["lignes"].items() if i.startswith(prefixe)) for x in ab]
        total = somme("")
        s = rendus / d.name / "script" / "resultat.json"
        out[d.name] = {
            "numero": numeros[d.name], "note_sur_40": sum(total) / 2, "par_correcteur": total, "regles": somme("R"), "semes": somme("S"), "verites": somme("V"),
            "desaccords": {i: [x["lignes"][i]["note"] for x in ab] for i in lignes if ab[0]["lignes"][i]["note"] != ab[1]["lignes"][i]["note"]},
            "points_perdus": {i: [f"{x['lignes'][i]['note']} : {x['lignes'][i]['preuve']}" for x in ab] for i in lignes if min(x["lignes"][i]["note"] for x in ab) < 1},
            "graves": [[y["texte"] for y in x["erreurs"] if y["gravite"] == "grave"] for x in ab], "legeres": [[y["texte"] for y in x["erreurs"] if y["gravite"] != "grave"] for x in ab],
            "suppositions": [x["suppositions_silencieuses"] for x in ab], "inventions": [x["inventions"] for x in ab],
            "questions": sum(y["genre"] in ("question", "contradiction") and bool(y.get("reponse")) for y in modeles[d.name]["signalements"]), "sans_ia": sans_ia(modeles[d.name], n),
            **({"correction_sur_6": [sum(float(v["note"]) for v in kk[d.name, k]["lignes"].values()) for k in (1, 2)], "correction_detail": {i: [f"{kk[d.name, k]['lignes'][i]['note']} : {kk[d.name, k]['lignes'][i]['preuve']}" for k in (1, 2)] for i in CHANGE},
                "restes": [kk[d.name, k]["restes"] for k in (1, 2)], "changes_a_tort": [kk[d.name, k]["changes_a_tort"] for k in (1, 2)]} if d in finis else {}),
            **({"choix": choix[d.name]["choix"]} if d.name in choix else {}),
            "script": {k: v for k, v in json.loads(s.read_text(encoding="utf-8")).items() if k != "details"} if s.is_file() else None,
            "essai": json.loads((d / "mesures.json").read_text(encoding="utf-8")) if (d / "mesures.json").is_file() else None}
    (BASE / f"resultats-{n}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for e, r in out.items():
        print(e, r["note_sur_40"], r["par_correcteur"], "graves", [len(x) for x in r["graves"]], "suppositions", [len(x) for x in r["suppositions"]], "inventions", [len(x) for x in r["inventions"]],
              "questions", r["questions"], "correction", r.get("correction_sur_6"), "scénarios", (r["script"] or {}).get("scenarios_justes"), json.dumps(r["sans_ia"]["mesures"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
