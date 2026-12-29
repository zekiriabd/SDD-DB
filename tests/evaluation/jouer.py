"""Joue des essais avec une vraie IA et un utilisateur simulé, sans rien valider. Consomme des appels d'IA, payants.

    python tests/evaluation/jouer.py garage C:/evaluation/garage-2026-01-15 --essais 3 --budget 8

Prépare les essais (evaluer.py preparer), puis les joue en parallèle, chacun dans deux sessions séparées de Claude Code : l'outil évalué,
et l'utilisateur, seul à connaître la fiche. S'arrête avant la première validation : `approuver.py` reste réservé à une personne. Pour
aller jusqu'au modèle, l'utilisateur simulé choisit donc le mode rapide, qui n'a qu'une validation, après le modèle.
Quand l'outil propose une session neuve (`/clear`), l'essai l'ouvre, comme un utilisateur qui suit le conseil : sans payer de réponse simulée.
Un essai interrompu se reprend, dépense comprise, avec --reprendre et le même dossier.
Écrit `mesures.json` et `echanges.md` dans chaque essai. Ensuite : evaluer.py mesurer <projet> <dossier>.
"""
from __future__ import annotations

import argparse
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
sys.path.insert(0, str(ICI))

from evaluer import REFERENCES, Refus, preparer  # noqa: E402

OUTILS = ["Read", "Write", "Edit", "Glob", "Grep", "Agent", "Task", "Skill", "Bash(python .sddm/moteur/projet.py:*)", "PowerShell(python .sddm/moteur/projet.py:*)"]
UTILISATEUR = """Tu joues un utilisateur métier face à un outil qui conçoit sa base de données. Tu ne sais que ce que dit ta fiche.
- Réponds à chaque question posée, dans l'ordre, en une phrase courte. Ne donne jamais une information en avance.
- Une question sans réponse dans la fiche : « Je ne sais pas, je prends le choix conseillé. »
- Si l'outil demande le mode : mode rapide, une seule validation. Cette consigne passe avant la fiche.
- S'il demande d'accepter des hypothèses, corrige celles que ta fiche contredit et accepte les autres.
- N'écris que tes réponses, sans commentaire.

FICHE
"""


def claude(args: list[str], message: str, dossier: Path, delai: int) -> dict:
    # Sans les réglages personnels : ils peuvent ouvrir d'autres dossiers, où un essai écrirait par erreur.
    r = subprocess.run([shutil.which("claude") or "claude", "-p", "--output-format", "json", "--setting-sources", "project,local", *args], input=message, cwd=dossier, capture_output=True,
                       text=True, encoding="utf-8", timeout=delai)
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Claude Code n'a pas répondu : {(r.stderr or r.stdout)[-400:]}") from exc
    return next(x for x in reversed(d) if x.get("type") == "result") if isinstance(d, list) else d


def etape(dossier: Path, nom: str) -> dict:
    r = subprocess.run([sys.executable, ".sddm/moteur/projet.py", "statut", nom], cwd=dossier, capture_output=True, text=True, encoding="utf-8")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"etape": "erreur", "type": "erreur", "message": r.stderr[-400:]}


def compter(dossier: Path, nom: str) -> dict:
    f = dossier / "projets" / nom / "modele" / "questions.json"
    q = json.loads(f.read_text(encoding="utf-8"))["questions"] if f.is_file() else []
    out: dict = {"total": len(q)}
    for x in q:
        out[x["statut"]] = out.get(x["statut"], 0) + 1
    return out


def pauses(dossier: Path, nom: str) -> int:
    """Pauses rendues par le moteur depuis le début du projet."""
    f = dossier / "projets" / nom / "modele" / "sceaux.json"
    return json.loads(f.read_text(encoding="utf-8")).get("pauses", {}).get("nombre", 0) if f.is_file() else 0


def session_neuve(texte: str, rendues: int, vues: int) -> bool:
    """Le moteur a rendu une pause pendant cet échange, et l'outil l'a transmise. Les mots seuls ne suffisent pas."""
    return rendues > vues and bool(re.search(r"/clear\b|/new\b|session neuve|nouvelle session", texte, re.I))


def jouer(nom: str, dossier: Path, fiche: str, budget: float, tours: int, modele: str | None) -> dict:
    debut, cout, simule, journal, session = time.monotonic(), 0.0, 0.0, [], None
    message, fin = f"/modeliser {nom} (mode rapide, une seule validation : moins de 10 entités)", "nombre maximum d'échanges atteint"
    etat, depart, texte, sessions, vues, neuve = dossier / "etat.json", 1, None, 1, 0, False
    if etat.is_file():          # la dernière réponse de l'outil attend celle de l'utilisateur
        x = json.loads(etat.read_text(encoding="utf-8"))
        session, cout, simule, journal, depart, texte, debut = x["session"], x["cout"], x["simule"], x["journal"], x["n"], x["texte"], debut - x["secondes"]
        sessions, vues, neuve = x.get("sessions", 1), x.get("pauses", 0), x.get("neuve", False)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ailleurs:         # l'utilisateur simulé ne voit pas le dossier de l'outil
        for n in range(depart, tours + 1):
            if texte is not None and neuve:
                session, message, sessions = None, f"/modeliser {nom}", sessions + 1
                journal.append(f"## {n}. Session neuve\n\n{message}\n")
            elif texte is not None:
                Path(ailleurs).mkdir(parents=True, exist_ok=True)       # un nettoyage de Windows l'a déjà emporté en cours de route
                s = claude(["--model", "sonnet", "--tools", "", "--no-session-persistence", "--system-prompt", UTILISATEUR + fiche],
                           f"L'outil te dit :\n\n{texte}", Path(ailleurs), 600)
                simule += s.get("total_cost_usd") or 0
                message = s.get("result") or "Continue."
                journal.append(f"## {n}. Utilisateur simulé\n\n{message}\n")
                (dossier / "echanges.md").write_text("\n".join(journal), encoding="utf-8")
            reste = budget - cout
            if reste <= 0.05:
                fin = "budget atteint"
                break
            a = ["--permission-mode", "acceptEdits", "--max-budget-usd", f"{reste:.2f}", "--allowedTools", *OUTILS]
            try:
                r = claude([*(["--resume", session] if session else []), *(["--model", modele] if modele else []), *a], message, dossier, 3600)
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                fin = f"arrêt : {exc}"
                break
            session, texte = r["session_id"], r.get("result") or ""
            cout += r.get("total_cost_usd") or 0
            journal.append(f"## {n}. Outil\n\n{texte}\n")
            rendues = pauses(dossier, nom)
            neuve, vues = session_neuve(texte, rendues, vues), rendues
            e = etape(dossier, nom)
            if r.get("is_error") or r.get("subtype", "success") != "success":
                fin = f"arrêt : {r.get('subtype')}"
                break
            if e["type"] in ("utilisateur", "fin"):
                fin = e["etape"]
                break
            etat.write_text(json.dumps({"session": session, "cout": cout, "simule": simule, "journal": journal, "n": n + 1, "texte": texte, "sessions": sessions, "pauses": vues, "neuve": neuve,
                                        "secondes": time.monotonic() - debut}, ensure_ascii=False), encoding="utf-8")
    m = {"projet": nom, "fin": fin, "etape": etape(dossier, nom)["etape"], "echanges": n, "sessions": sessions, "pauses": pauses(dossier, nom), "secondes": round(time.monotonic() - debut),
         "cout_usd": round(cout, 2), "cout_utilisateur_simule_usd": round(simule, 2), "questions": compter(dossier, nom)}
    (dossier / "echanges.md").write_text("\n".join(journal), encoding="utf-8")
    (dossier / "mesures.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return m


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("projet")
    p.add_argument("dossier", type=Path)
    p.add_argument("--essais", type=int, default=3)
    p.add_argument("--budget", type=float, default=8, help="maximum par essai, en USD")
    p.add_argument("--echanges", type=int, default=40)
    p.add_argument("--modele")
    p.add_argument("--en-parallele", type=int, default=3)
    p.add_argument("--reprendre", action="store_true", help="continuer des essais interrompus")
    a = p.parse_args(argv)
    try:
        dossiers = [f.parent for f in sorted(a.dossier.glob("essai-*/etat.json"))] if a.reprendre else preparer(a.projet, a.dossier, a.essais)
    except Refus as exc:
        print(f"Refusé : {exc}", file=sys.stderr)
        return 1
    # Le mode complet demande une validation humaine avant le modèle : l'essai s'arrêterait trop tôt.
    fiche = re.sub(r"[Mm]ode complet", "Mode rapide, une seule validation", (REFERENCES / a.projet / "fiche.md").read_text(encoding="utf-8"))
    with ThreadPoolExecutor(a.en_parallele) as ex:
        for m in ex.map(lambda d: jouer(a.projet, d, fiche, a.budget, a.echanges, a.modele), dossiers):
            print(json.dumps(m, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
