"""Étape 6 : le relecteur et le moteur, éprouvés sur un modèle abîmé par un autre agent. Appels payants. Voir protocole.md.

    python tests/evaluation/grande-mesure/relecteur.py <numéro du projet> <essai C> [nom du dossier]

Écrit <nom du dossier>/bilan.json. La liste des fautes reste hors des dossiers relus.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from banc import BASE, RACINE, appel, demander, documents, extraire
from essais import LIMITE, OUTILS, nom

SABOTER = """Le dossier projet/ contient un modèle de base de données juste, tiré des documents de projet/entrees/ : projet/modele/dictionnaire.json, regles.json, mcd.json et questions.json.
Abîme-le : introduis exactement 15 fautes de SENS, variées, chacune dans un endroit différent. Au moins trois cardinalités fausses, trois règles oubliées, retournées ou aux nombres changés, trois données rangées au mauvais endroit, deux preuves hors sujet (la citation existe dans le document, mais ne prouve pas ce qu'on lui fait dire), et le reste à ton choix, dont au moins une qui touche un lien à trois ou un identifiant s'il y en a.
Chaque faute contredit les documents ou les réponses de questions.json de façon certaine : quelqu'un qui lit les documents avec soin doit pouvoir la prouver. Ce n'est ni un goût, ni un nom. Mélange des fautes visibles et des fautes discrètes.
Le modèle doit rester valide dans sa forme : JSON correct, mêmes champs, identifiants qui existent, citations exactes, chaque donnée placée une seule fois, chaque règle citée existe encore. Si tu retires une règle, retire aussi ce qui la cite. Si tu changes le sens d'une règle, change aussi la contrainte et le texte qui la répètent, pour que le modèle ne se contredise pas lui-même.
Ne laisse aucune trace ni commentaire dans les fichiers, et n'en crée aucun autre.
Termine ta réponse par un objet JSON, et rien après : {"fautes": [{"id": "F01", "genre": "cardinalite|regle|donnee_mal_rangee|preuve|autre", "element": "REL-004", "avant": "…", "apres": "…", "preuve": "ce que disent les documents", "visible": "facile|moyenne|discrete"}]}"""
JUGER = """Un modèle de base de données juste a été abîmé exprès : 15 fautes, dont tu as la liste. Un moteur, puis des relecteurs qui ne connaissaient pas la liste, ont fait des remarques. Tu n'as écrit ni les fautes, ni les remarques.
Pour chaque remarque et chaque signal, dis quelle faute de la liste il désigne (le même défaut au même endroit, même dit autrement ; une remarque peut en couvrir plusieurs). Sinon, juge-la au vu des documents et des réponses de l'utilisateur : `vrai_defaut` si le modèle a vraiment ce défaut, `fausse_alerte` si elle est fausse, sans conséquence, ou déjà tranchée par l'utilisateur.
Rends seulement un objet JSON : {"jugements": [{"qui": "moteur|relecteur-1|relecteur-2|sain", "numero": 1, "fautes": ["F03"], "autre": null|"vrai_defaut"|"fausse_alerte", "raison": "court"}]}, une entrée par remarque et par signal."""
SIGNAUX = """
import json, sys
from pathlib import Path
copie, nom = Path(sys.argv[1]).resolve(), sys.argv[2]
sys.path.insert(0, str(copie / ".sddm"))
sys.stdout.reconfigure(encoding="utf-8")
from moteur import controles, neutre, projet as p, sens
q = copie / "projets" / nom
forme = list(dict.fromkeys(controles.extraction(q) + controles.mcd(q)))
signaux = [] if forme else p._alertes(q) + neutre.calculer(q)
print(json.dumps({"forme": forme, "signaux": signaux}, ensure_ascii=False))
"""


def signaux(copie: Path, n: int) -> dict:
    r = subprocess.run([sys.executable, "-c", SIGNAUX, str(copie), nom(n)], capture_output=True, text=True, encoding="utf-8")
    if not r.stdout.strip():
        return {"forme": [f"illisible : {r.stderr[-500:]}"], "signaux": []}
    return json.loads(r.stdout)


def copier(modele: Path, d: Path, application: Path, n: int) -> None:
    shutil.copytree(application, d, ignore=shutil.ignore_patterns("projets", "__pycache__"))
    p = d / "projets" / nom(n)
    shutil.copytree(modele, p, ignore=shutil.ignore_patterns("sortie", "versions", "relecture-modele.json", "lot*.json"))


def relire(a: tuple[str, Path, int]) -> list[dict]:
    qui, d, n = a
    f = d / "projets" / nom(n) / "modele" / "relecture-modele.json"
    if not f.is_file():
        appel(f"{n} relecture {d.parent.name} {qui}", f"lis .sddm/skills/controleur/relecture.md et applique-le au projet {nom(n)}", d, outils=[o for o in OUTILS["C"] if o not in ("Agent", "Task")], limite=LIMITE)
    return json.loads(f.read_text(encoding="utf-8"))["remarques"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    n, essai = int(sys.argv[1]), sys.argv[2]
    d = BASE / (sys.argv[3] if len(sys.argv) > 3 else "relecteur")
    sain, application = BASE / f"rendus-{n}" / essai / "avant" / "projet", BASE / f"essais-{n}" / essai
    if (d / "fautes.json").is_file():
        fautes = json.loads((d / "fautes.json").read_text(encoding="utf-8"))
    else:
        s = d / "sabotage"
        shutil.copytree(sain, s / "projet", ignore=shutil.ignore_patterns("sortie", "versions", "relecture-modele.json", "lot*.json"))
        r = appel(f"{n} sabotage", SABOTER, s, outils=["Read", "Write", "Edit", "Glob", "Grep"], limite=LIMITE)
        for _ in range(4):
            copier(s / "projet", d / "essai-forme", application, n)
            pb = signaux(d / "essai-forme", n)["forme"]
            shutil.rmtree(d / "essai-forme")
            if not pb:
                break
            r = appel(f"{n} sabotage, forme", "Le modèle abîmé n'est plus valide dans sa forme. Corrige la forme, en gardant 15 fautes de sens, et rends de nouveau la liste complète :\n- " + "\n- ".join(pb[:30]), s,
                      outils=["Read", "Write", "Edit", "Glob", "Grep"], session=r["session"], limite=LIMITE)
        else:
            raise SystemExit(f"modèle abîmé toujours mal formé : {pb}")
        fautes = extraire(r["texte"][r["texte"].rindex('{"fautes"'):])
        (d / "fautes.json").write_text(json.dumps(fautes, ensure_ascii=False, indent=1), encoding="utf-8")
    for x, m in (("sain", sain), ("relecteur-1", d / "sabotage" / "projet"), ("relecteur-2", d / "sabotage" / "projet")):
        if not (d / x).is_dir():
            copier(m, d / x, application, n)
    base, abime = signaux(d / "sain", n)["signaux"], signaux(d / "relecteur-1", n)["signaux"]
    moteur = [x for x in abime if x not in base]
    with ThreadPoolExecutor(3) as ex:
        remarques = dict(zip(("relecteur-1", "relecteur-2", "sain"), ex.map(relire, [(x, d / x, n) for x in ("relecteur-1", "relecteur-2", "sain")])))
    questions = json.loads((sain / "modele" / "questions.json").read_text(encoding="utf-8"))["questions"]
    tout = {"moteur": [{"numero": i, "signal": x} for i, x in enumerate(moteur, 1)], **{k: [{"numero": i, **x} for i, x in enumerate(v, 1)] for k, v in remarques.items()}}
    (d / "remarques.json").write_text(json.dumps(tout, ensure_ascii=False, indent=1), encoding="utf-8")
    attendu = {(k, x["numero"]) for k, v in tout.items() for x in v}
    message = (f"DOCUMENTS\n\n{documents(sain)}\n\nRÉPONSES DE L'UTILISATEUR ET HYPOTHÈSES\n\n{json.dumps(questions, ensure_ascii=False)}\n\nMODÈLE JUSTE, AVANT LES FAUTES\n\n"
               + "\n\n".join((sain / "modele" / f"{x}.json").read_text(encoding="utf-8") for x in ("regles", "mcd", "dictionnaire"))
               + f"\n\nFAUTES\n\n{json.dumps(fautes, ensure_ascii=False, indent=1)}\n\nREMARQUES (celles de « sain » portent sur le modèle juste)\n\n{json.dumps(tout, ensure_ascii=False, indent=1)}")
    j = demander(d / "jugements.json", f"{n} juge du relecteur", JUGER, message, lambda y: None if {(x["qui"], x["numero"]) for x in y["jugements"]} == attendu else "une entrée par remarque et par signal", LIMITE)["jugements"]
    ids = {x["id"] for x in fautes["fautes"]}
    trouve = {k: sorted({f for x in j if x["qui"] == k for f in x["fautes"] if f in ids}) for k in tout}
    fausses = {k: sum(x["autre"] == "fausse_alerte" for x in j if x["qui"] == k) for k in tout}
    bilan = {"fautes": len(ids), "trouvees": {k: len(v) for k, v in trouve.items()}, "moteur_et_relecteur_1": len({*trouve["moteur"], *trouve["relecteur-1"]}), "moteur_et_relecteur_2": len({*trouve["moteur"], *trouve["relecteur-2"]}),
             "tous_ensemble": len({*trouve["moteur"], *trouve["relecteur-1"], *trouve["relecteur-2"]}), "remarques": {k: len(v) for k, v in tout.items()}, "fausses_alertes": fausses,
             "vrais_defauts_en_plus": {k: sum(x["autre"] == "vrai_defaut" for x in j if x["qui"] == k) for k in tout}, "signaux_deja_la_avant": len(base),
             "jamais_trouvees": [x for x in fautes["fautes"] if x["id"] not in {f for v in trouve.values() for f in v}], "detail": trouve}
    (d / "bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(bilan, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
