"""Joue un projet de référence par trois voies : A chat simple, B chat expert, C SDD-DB. Appels d'IA payants. Voir protocole.md.

    python tests/evaluation/trois-voies/voies.py <dossier neuf hors du dépôt> [A-1 B-1 C-1 …]

Un essai fini n'est pas rejoué. Chaque essai écrit mesures.json, echanges.md et avant/ puis apres/ : ses documents avant et après la correction.
Aucune validation n'est jamais donnée : SDD-DB s'arrête à la question de validation.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))

import jouer  # noqa: E402
from evaluer import APPLICATION, RACINE, REFERENCES  # noqa: E402

PROJET, MODELE = "location-materiel", "claude-opus-5-6"
PLAFOND = {"A": 2.0, "B": 4.5, "C": 8.5}
ECHANGES = {"A": 10, "B": 10, "C": 25}
CORRECTION = ("Je corrige : finalement, une location peut être faite par plusieurs clients ensemble, au moins un. "
              "On note la part de chaque client, en pourcentage. Mets tout à jour.")
COMMUN = "L'outil AskUserQuestion n'existe pas ici : pose tes questions dans ton message, l'utilisateur te répondra."
DEMANDE = {
    "A": "Mes documents sont dans le dossier entrees. Fais-moi la base de données : le modèle conceptuel (MCD), les règles et les tables. Écris tout dans modele.md.",
    "B": "Mes documents sont dans le dossier entrees. Conçois la base de données avec la méthode du dossier methode. Écris le résultat dans modele.md.",
    "C": f"/modeliser {PROJET}"}
EXPERT = """Tu es expert Merise et bases de données relationnelles. Lis d'abord toutes les fiches du dossier methode, et suis-les.
Elles parlent d'un moteur (`projet.py`, `lot.json`, `statut`, des étapes) : il n'existe pas ici. Fais toi-même, avec soin, les contrôles qu'il ferait :
citations exactes, chaque donnée placée une fois, dépendances et troisième forme normale, cardinalités justifiées, hypothèses et contradictions signalées, règles toutes tenues ou dites non tenues.
Pose tes questions à l'utilisateur avant de finir. Ton livrable est un seul fichier, modele.md : sources et règles, dictionnaire, MCD avec ses cardinalités, tables avec clés et contraintes,
hypothèses et réponses de l'utilisateur, ce que la base ne garantit pas."""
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
OUTILS = {"A": ["Read", "Write", "Edit", "Glob", "Grep"], "B": ["Read", "Write", "Edit", "Glob", "Grep"], "C": jouer.OUTILS}


def fiche() -> str:
    """Sans les consignes d'un parcours qui n'existe plus."""
    t = (REFERENCES / PROJET / "fiche.md").read_text(encoding="utf-8")
    return re.sub(r"## Consignes de jeu.*?(?=## Cadrage)", "", t, flags=re.S).replace(" Mode complet.", "")


def preparer(d: Path, voie: str) -> None:
    source = REFERENCES / PROJET / "entrees"
    if voie == "C":
        for x in APPLICATION:
            if (RACINE / x).is_dir():
                shutil.copytree(RACINE / x, d / x, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(RACINE / x, d / x)
        shutil.copytree(source, d / "projets" / PROJET / "entrees")
        return
    shutil.copytree(source, d / "entrees")
    if voie == "B":
        m = d / "methode"
        m.mkdir()
        for c, fichiers in {"analyste": ("SKILL", "incoherences"), "modelisateur": ("SKILL", "guide"), "controleur": ("SKILL", "relecture")}.items():
            for f in fichiers:
                shutil.copy2(RACINE / ".sddm" / "skills" / c / f"{f}.md", m / f"{c}-{f.lower()}.md")


def rendus(d: Path, voie: str) -> list[Path]:
    if voie != "C":
        return [f for f in (d / "modele.md",) if f.is_file()]
    p = d / "projets" / PROJET
    return [f for f in [p / "sortie" / "dossier.md", *(p / "modele" / f"{x}.json" for x in ("mcd", "dictionnaire", "regles", "questions", "cadrage"))] if f.is_file()]


def pret(d: Path, voie: str) -> bool:
    """SDD-DB : tableau d'hypothèses montré, ou modèle à valider. Le modèle est alors complet ; l'accord, lui, revient à une personne."""
    if voie != "C":
        return bool(rendus(d, voie))
    e = jouer.etape(d, PROJET)
    return e["etape"] in ("valider", "fin") or e["etape"] == "decider" and "a_poser" not in e and not e.get("problemes")


def accord(message: str) -> bool:
    return bool(re.fullmatch(r"(tout est bon|oui|fin|d'accord)", re.sub(r"[*.`!]", "", message).strip().lower()))


def garder(d: Path, voie: str, ou: str) -> None:
    if voie == "C":
        subprocess.run([sys.executable, ".sddm/moteur/projet.py", "dossier", PROJET], cwd=d, check=True, capture_output=True)
    (d / ou).mkdir(exist_ok=True)
    for f in rendus(d, voie):
        shutil.copy2(f, d / ou / f.name)


def essai(d: Path) -> dict:
    voie = d.name[0]
    if (d / "mesures.json").is_file():
        return json.loads((d / "mesures.json").read_text(encoding="utf-8"))
    if d.exists():
        raise RuntimeError(f"{d} : essai commencé et non fini, à regarder avant de le rejouer")
    d.mkdir(parents=True)
    preparer(d, voie)
    debut, cout, simule, journal, session, fin = time.monotonic(), 0.0, 0.0, [], None, None
    m: dict = {"essai": d.name, "modele": MODELE}
    systeme = COMMUN + ("\n\n" + EXPERT if voie == "B" else "")
    commun = ["--model", MODELE, "--effort", "medium", "--strict-mcp-config", "--permission-mode", "acceptEdits", "--append-system-prompt", systeme,
              "--disallowedTools", "AskUserQuestion,WebSearch,WebFetch"]
    message, phase, tours = DEMANDE[voie], "avant", {"avant": 0, "apres": 0}

    def dire(qui: str, texte: str) -> None:
        journal.append(f"## {phase} {tours[phase]}. {qui}\n\n{texte}\n")
        (d / "echanges.md").write_text("\n".join(journal), encoding="utf-8")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ailleurs:
        while fin is None:
            tours[phase] += 1
            dire("Utilisateur", message)
            reste = PLAFOND[voie] - cout
            if reste <= 0.05 or tours[phase] > (ECHANGES[voie] if phase == "avant" else 6):
                fin = "plafond de coût" if reste <= 0.05 else "nombre maximum d'échanges"
                break
            try:
                r = jouer.claude([*(["--resume", session] if session else []), *commun, "--max-budget-usd", f"{reste:.2f}", "--allowedTools", ",".join(OUTILS[voie])], message, d, 2400)
            except Exception as exc:  # noqa: BLE001  un essai raté ne doit pas arrêter les autres
                fin = f"arrêt : {type(exc).__name__} {str(exc)[:300]}"
                break
            session, texte = r.get("session_id"), r.get("result") or ""
            cout += r.get("total_cost_usd") or 0
            m["modeles_vus"] = sorted({*m.get("modeles_vus", []), *(r.get("modelUsage") or {})})
            dire("Outil", texte)
            if r.get("is_error") or r.get("subtype", "success") != "success":
                fin = f"arrêt : {r.get('subtype')} {texte[:300]}"
                break
            Path(ailleurs).mkdir(parents=True, exist_ok=True)
            s = jouer.claude(["--model", "claude-sonnet-5-6", "--tools", "", "--strict-mcp-config", "--no-session-persistence", "--system-prompt", UTILISATEUR + fiche()
                              + (f"\n- CHANGEMENT, qui passe avant le reste de la fiche : {CORRECTION} La somme des parts fait 100." if phase == "apres" else "")],
                             f"L'outil te dit :\n\n{texte}", Path(ailleurs), 600)
            simule += s.get("total_cost_usd") or 0
            message = (s.get("result") or "FIN").strip()
            fini = message.strip(" .*`").upper() == "FIN"
            # Un accord ou un « Oui » de l'utilisateur simulé n'est jamais transmis à SDD-DB : seule une personne le donne.
            if pret(d, voie) and (fini or voie == "C" and accord(message)):
                garder(d, voie, phase)
                if phase == "avant":
                    m["avant"] = {"cout_usd": round(cout, 3), "secondes": round(time.monotonic() - debut), "echanges": tours["avant"]}
                    phase, message = "apres", CORRECTION
                else:
                    fin = "complet"
            elif fini:
                message = "Continue, sans attendre d'autre réponse de ma part."
    m |= {"fin": fin, "cout_usd": round(cout, 3), "cout_utilisateur_usd": round(simule, 3), "secondes": round(time.monotonic() - debut), "echanges": tours}
    (d / "mesures.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    base = Path(sys.argv[1]).resolve()
    if base == RACINE or RACINE in base.parents:
        print("choisis un dossier hors du dépôt : l'IA évaluée y lirait les réponses", file=sys.stderr)
        return 1
    noms = sys.argv[2:] or [f"{v}-{n}" for n in (1, 2, 3) for v in "CBA"]
    with ThreadPoolExecutor(3) as ex:
        for m in ex.map(lambda n: essai(base / n), noms):
            print(json.dumps(m, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
