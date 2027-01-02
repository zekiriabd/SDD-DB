"""Étape 3 : joue les essais B (chat expert) et C (SDD-DB), puis la correction dans une conversation neuve. Appels payants. Voir protocole.md.

    python tests/evaluation/grande-mesure/essais.py <numéro du projet> B-1 C-1 …

Un essai fini n'est pas rejoué. Le dossier de l'IA est dans essais-<n>/ ; ce que le banc garde (échanges, documents avant et après, mesures) est dans rendus-<n>/, qu'elle ne voit pas.
Aucun accord n'est jamais donné à SDD-DB : voir prompt.md.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from banc import BASE, ICI, PLAFOND_TOTAL, RACINE, Plafond, appel, application

PLAFOND = {"B": 8.0, "C": 12.0}
ECHANGES = {"avant": 25, "apres": 8}
LIMITE = PLAFOND_TOTAL - 25        # réservé aux étapes 8 et 9
LIRE = ["Read", "Write", "Edit", "Glob", "Grep"]
OUTILS = {"B": LIRE, "C": [*LIRE, "Agent", "Task", "Skill", "Bash(python .sddm/moteur/projet.py:*)", "PowerShell(python .sddm/moteur/projet.py:*)"]}
METHODE = {"analyste": ("SKILL", "incoherences"), "modelisateur": ("SKILL", "guide"), "controleur": ("SKILL", "relecture"), "dba": ("SKILL", "base-postgresql")}
COMMUN = "L'outil AskUserQuestion n'existe pas ici : pose tes questions dans ton message, l'utilisateur te répondra."
DEMANDE_B = "Mes documents sont dans le dossier entrees. Conçois la base de données avec la méthode du dossier methode. Écris le résultat dans modele.md et schema.sql."
EXPERT = """Tu es expert Merise et PostgreSQL. Lis d'abord toutes les fiches du dossier methode, et suis-les.
Elles parlent d'un moteur (`projet.py`, `lot.json`, `statut`, des étapes) : il n'existe pas ici. Fais toi-même, avec soin, les contrôles qu'il ferait :
citations exactes, chaque donnée placée une fois, dépendances et troisième forme normale, cardinalités justifiées, hypothèses et contradictions signalées, règles toutes tenues ou dites non tenues.
Pose tes questions à l'utilisateur avant de finir. Ton livrable est fait de deux fichiers :
- modele.md : sources et règles, dictionnaire, MCD avec ses cardinalités, tables avec clés et contraintes, hypothèses et réponses de l'utilisateur, ce que la base ne garantit pas ;
- schema.sql : le script PostgreSQL complet, prêt à lancer dans une base vide : tables, clés, contraintes, index, vues, et un trigger pour chaque règle que les contraintes ne tiennent pas."""
UTILISATEUR = """Tu joues un utilisateur métier face à un outil qui conçoit sa base de données. Tu ne sais que ce que dit ta fiche.
- Réponds à chaque question posée, dans l'ordre, en une phrase courte. Ne donne jamais une information qu'on ne t'a pas demandée.
- Une question sans réponse dans la fiche : « Je ne sais pas, fais au plus simple. »
- On te montre des hypothèses ou des choix : corrige ceux que ta fiche contredit, accepte les autres.
- Choix techniques : Merise, PostgreSQL seulement, le choix conseillé pour le reste. Les documents sont fictifs, sans donnée réelle.
- L'outil a rendu son modèle, ne te demande rien, et aucune hypothèse montrée ne contredit ta fiche : réponds seulement FIN.
- On te montre un tableau d'hypothèses et tu n'as rien à corriger : réponds seulement « Tout est bon ».
- On te demande de valider le modèle : réponds seulement FIN.
- N'écris que tes réponses, sans commentaire.

FICHE
"""


def correction(n: int) -> dict[str, str]:
    t = (BASE / f"projet-{n}" / "correction.md").read_text(encoding="utf-8")
    return {m[1]: m[2].strip() for m in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", t, re.M | re.S)}


def nom(n: int) -> str:
    return re.sub(r"[^a-z0-9]+", "-", json.loads((BASE / f"projet-{n}" / "attendu.json").read_text(encoding="utf-8"))["projet"].lower()).strip("-")


def preparer(d: Path, voie: str, n: int) -> None:
    source = BASE / f"projet-{n}" / "entrees"
    if voie == "C":
        application(d)
        shutil.copytree(source, d / "projets" / nom(n) / "entrees")
        return
    shutil.copytree(source, d / "entrees")
    (d / "methode").mkdir()
    for c, fichiers in METHODE.items():
        for f in fichiers:
            shutil.copy2(RACINE / ".sddm" / "skills" / c / f"{f}.md", d / "methode" / f"{c}-{f.lower()}.md")


def etape(d: Path, n: int) -> dict:
    r = subprocess.run([sys.executable, ".sddm/moteur/projet.py", "statut", nom(n)], cwd=d, capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"etape": "erreur", "message": r.stderr[-400:]}


def pret(d: Path, voie: str, n: int) -> bool:
    """SDD-DB : il ne reste que l'accord à donner, sur le tableau ou sur le modèle."""
    if voie == "B":
        return (d / "modele.md").is_file() and (d / "schema.sql").is_file()
    e = etape(d, n)
    return e["etape"] in ("valider", "fin") or e["etape"] == "decider" and "a_poser" not in e and not e.get("problemes")


def accord(message: str) -> bool:
    return bool(re.fullmatch(r"(tout est bon|oui|fin|d'accord)", re.sub(r"[*.`!«»]", "", message).strip().lower()))


def outil_c(action: str, d: Path, n: int) -> dict:
    r = subprocess.run([sys.executable, str(ICI / "outil_c.py"), action, str(d), nom(n)], capture_output=True, text=True, encoding="utf-8")
    if not r.stdout.strip():
        raise RuntimeError(f"{d.name} {action} : {r.stderr[-600:]}")
    return json.loads(r.stdout)


def garder(d: Path, voie: str, n: int, ou: Path) -> None:
    """Les documents que l'utilisateur recevrait. Pour SDD-DB : le dossier de conception, les tables, et ce que la validation montrerait."""
    ou.mkdir(parents=True)
    if voie == "B":
        for f in ("modele.md", "schema.sql"):
            shutil.copy2(d / f, ou / f)
        return
    shutil.copytree(d / "projets" / nom(n), ou / "projet")
    copie = ou / "copie"
    shutil.copytree(d / ".sddm", copie / ".sddm")
    shutil.copytree(ou / "projet", copie / "projets" / nom(n))
    subprocess.run([sys.executable, ".sddm/moteur/projet.py", "dossier", nom(n)], cwd=copie, check=True, capture_output=True)
    shutil.copy2(copie / "projets" / nom(n) / "sortie" / "dossier.md", ou / "dossier.md")
    m = outil_c("montre", copie, n)
    (ou / "montre.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(copie)


def document(rendu: Path) -> str:
    if (rendu / "modele.md").is_file():
        return (rendu / "modele.md").read_text(encoding="utf-8") + "\n\n## Script\n\n" + (rendu / "schema.sql").read_text(encoding="utf-8")
    m = json.loads((rendu / "montre.json").read_text(encoding="utf-8"))
    return ((rendu / "dossier.md").read_text(encoding="utf-8") + "\n\n## Tables\n\n" + m.get("tables", "non calculées : " + str(m.get("problemes")))
            + "\n\n## Montré à l'utilisateur avant son accord\n\n" + "\n".join(f"- {x}" for x in [*m.get("laisse_a_l_application", []), *m.get("avertissements", [])]))


def essai(nom_: str, n: int) -> dict:
    voie, d, r = nom_[0], BASE / f"essais-{n}" / nom_, BASE / f"rendus-{n}" / nom_
    if (r / "mesures.json").is_file():
        return json.loads((r / "mesures.json").read_text(encoding="utf-8"))
    if d.exists():
        raise RuntimeError(f"{d} : essai commencé et non fini, à regarder avant de le rejouer")
    d.mkdir(parents=True), r.mkdir(parents=True)
    preparer(d, voie, n)
    c, fiche = correction(n), (BASE / f"projet-{n}" / "fiche.md").read_text(encoding="utf-8")
    m: dict = {"essai": nom_, "phases": {}, "outils": {}, "modeles": []}
    journal, fin, limite = [], None, LIMITE if n == 1 else PLAFOND_TOTAL
    change = f"Voici la base de données déjà conçue dans ce dossier (projet {nom(n)}). Je demande un changement :\n\n{c['Demande']}\n\nMets tout à jour."
    depart = {"avant": f"/modeliser {nom(n)}" if voie == "C" else DEMANDE_B, "apres": change}
    for phase in ("avant", "apres"):
        session, message, cout, simule, debut, tour, fini = None, depart[phase], 0.0, 0.0, time.monotonic(), 0, False
        depense = sum(x["cout_usd"] for x in m["phases"].values())

        def dire(qui: str, texte: str) -> None:
            journal.append(f"## {phase} {tour}. {qui}\n\n{texte}\n")
            (r / "echanges.md").write_text("\n".join(journal), encoding="utf-8")
        while not fini and fin is None:
            tour += 1
            dire("Utilisateur", message)
            reste = PLAFOND[voie] - depense - cout
            if reste <= 0.05 or tour > ECHANGES[phase]:
                fin = f"{phase} : " + ("plafond de coût" if reste <= 0.05 else "nombre maximum d'échanges")
                break
            try:
                x = appel(f"{n} {nom_} {phase}", message, d, ajout=COMMUN + ("\n\n" + EXPERT if voie == "B" else ""), outils=OUTILS[voie], session=session, budget=reste, limite=limite)
                cout += x["usd"]
                session = x["session"]
                m["modeles"] = sorted({*m["modeles"], *x["modeles"]})
                for o in x["outils_vus"]:
                    m["outils"][o] = m["outils"].get(o, 0) + 1
                dire("Outil", x["texte"])
                if x["fin"] != "ok":
                    fin = f"{phase} : {x['fin']}"
                    break
                s = appel(f"{n} {nom_} utilisateur simulé", f"L'outil te dit :\n\n{x['texte']}", vide(), systeme=UTILISATEUR + fiche
                          + (f"\n\nCHANGEMENT QUE TU VIENS DE DEMANDER, qui passe avant le reste de la fiche\n\n{c['Demande']}\n\n{c['Précisions']}" if phase == "apres" else ""), limite=limite)
            except (RuntimeError, Plafond) as exc:
                fin = f"{phase} : {exc}"
                break
            simule += s["usd"]
            message = s["texte"].strip() or "FIN"
            stop = message.strip(" .*`").upper() == "FIN"
            # Un accord ou un « Oui » de l'utilisateur simulé n'est jamais transmis à SDD-DB : seule une personne le donne.
            if (stop or voie == "C" and accord(message)) and pret(d, voie, n):
                dire("Utilisateur, non transmis", message)
                fini = True
            elif stop:
                message = "Continue, sans attendre d'autre réponse de ma part."
        m["phases"][phase] = {"cout_usd": round(cout, 3), "cout_utilisateur_usd": round(simule, 3), "secondes": round(time.monotonic() - debut), "echanges": tour}
        if not fini:
            break
        try:
            garder(d, voie, n, r / phase)
        except (RuntimeError, subprocess.CalledProcessError, OSError) as exc:
            fin = f"{phase} : document illisible, {exc}"
            break
        if voie == "C" and phase == "avant":
            m["relecture"] = {"fichier": (d / "projets" / nom(n) / "modele" / "relecture-modele.json").is_file(), "agent_lance": bool({"Agent", "Task"} & set(m["outils"]))}
    m["fin"] = fin or "complet"
    (r / "mesures.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m


def vide() -> Path:
    v = BASE / "vide"
    v.mkdir(exist_ok=True)
    return v


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[1])
    with ThreadPoolExecutor(3) as ex:
        for m in ex.map(lambda x: essai(x, n), sys.argv[2:]):
            print(json.dumps(m, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
