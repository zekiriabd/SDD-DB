"""Installe SDD-DB : vérifie les prérequis et génère les fichiers de chaque harness.

    python bootstrap.py                    # Claude Code, Codex et Gemini CLI
    python bootstrap.py --harness claude   # un seul

`.sddm/` est la seule source. Tout le reste est régénéré : ne pas l'éditer.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent
SOURCE = RACINE / ".sddm"
HARNESS = ("claude", "codex", "gemini")
MARQUE = "GÉNÉRÉ depuis .sddm/ par bootstrap.py : ne pas éditer"
PAQUETS = {"jsonschema": "jsonschema", "lxml": "lxml", "docx": "python-docx", "pyodbc": "pyodbc",
           "openpyxl": "openpyxl", "pdfplumber": "pdfplumber"}
# Une consigne trop longue coûte à chaque tour et se suit mal : la génération refuse un dépassement. En octets.
LIMITES = {"entrypoint.md": 5120, "skills/*/SKILL.md": 4096, "commands/*.md": 4096, "skills/dba/base-*.md": 2560, "skills/*/*.md": 12288}


def decouper(texte: str) -> tuple[dict[str, str], str]:
    m = re.match(r"---\n(.*?)\n---\n(.*)", texte, re.S)
    if not m:
        raise SystemExit("en-tête manquant dans une source")
    return dict(l.split(": ", 1) for l in m[1].splitlines()), m[2]


def entete(champs: dict[str, str]) -> str:
    # json.dumps donne une chaîne YAML valide, quels que soient les deux-points.
    return "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in champs.items()) + "---\n"


def lire(motif: str) -> dict[str, tuple[dict[str, str], str]]:
    out = {}
    for f in sorted(SOURCE.glob(motif)):
        out[f.parent.name if f.name == "SKILL.md" else f.stem] = decouper(f.read_text(encoding="utf-8"))
    return out


def controler_tailles() -> None:
    trop, vus = [], set()
    for motif, limite in LIMITES.items():
        for f in sorted(set(SOURCE.glob(motif)) - vus):
            vus.add(f)
            if (taille := len(f.read_bytes().replace(b"\r\n", b"\n"))) > limite:
                trop.append(f"{f.relative_to(RACINE).as_posix()} : {taille} octets, {limite} au plus")
    if trop:
        raise SystemExit("Consignes trop longues, rien n'est généré :\n- " + "\n- ".join(trop))


def commande_hook(variable: str) -> str:
    return (f"python -c \"import os,runpy; runpy.run_path(os.path.join(os.environ.get('{variable}') or '.',"
            "'.sddm','hooks','proteger.py'),run_name='__main__')\"")


def fichiers(harness: str) -> dict[str, str]:
    """{chemin relatif: contenu} pour un harness."""
    entree = f"<!-- {MARQUE} -->\n" + (SOURCE / "entrypoint.md").read_text(encoding="utf-8")
    skills, commandes = lire("skills/*/SKILL.md"), lire("commands/*.md")
    if harness != "gemini":      # là, une skill est déjà une commande : `/modifier` est la casquette elle-même
        commandes = {n: x for n, x in commandes.items() if n not in skills}
    note = f"<!-- {MARQUE} -->\n"
    particularites = ("\n## Particularités de ce harness\n\n- Support **expérimental** : aucun projet complet n'y a encore tourné.\n"
                      "- Le « Oui » de l'utilisateur n'est pas vérifié ici : pose la question, attends sa réponse, et ne lance jamais "
                      "l'enregistrement d'un accord sans elle.\n"
                      "- La relecture séparée (étape de type `agent`) se fait dans la même conversation : dis-le à l'utilisateur.\n")
    out: dict[str, str] = {}
    if harness == "claude":
        out["CLAUDE.md"] = entree
        for n, (h, c) in commandes.items():
            out[f".claude/commands/{n}.md"] = entete(h) + note + c
        for n, (h, c) in skills.items():
            out[f".claude/skills/{n}/SKILL.md"] = entete(h) + note + c
        hook = {"type": "command", "command": commande_hook("CLAUDE_PROJECT_DIR"), "timeout": 30}
        out[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": [f"{o}(python .sddm/{s}:*)" for s in ("moteur/projet.py", "reverse/reverse_base.py")
                                      for o in ("Bash", "PowerShell")],
                            "deny": ["Read(./connexions.local.env)", "Read(~/.sddm/**)"]},
            "hooks": {"PreToolUse": [{"matcher": "Read|Grep|Edit|Write|MultiEdit|NotebookEdit|Bash|PowerShell", "hooks": [hook]}]},
        }, ensure_ascii=False, indent=2) + "\n"
    elif harness == "codex":
        out["AGENTS.md"] = entree + particularites + (
            "- Pas de blocage avant écriture : le dossier `.sddm/` et les fichiers du moteur reposent sur ton respect des consignes. Les mots de passe aussi : n'ouvre jamais `connexions.local.env` ni `~/.sddm/`, et ne cherche pas dans tout le projet tant que ce premier fichier existe.\n"
            "- `/modeliser` et `/statut` sont des skills : `$modeliser`, `$statut`.\n")
        for n, (h, c) in skills.items():
            out[f".agents/skills/{n}/SKILL.md"] = entete({"name": n, "description": h["description"]}) + note + c
        for n, (h, c) in commandes.items():
            corps = c.replace("$ARGUMENTS", "<nom du projet donné par l'utilisateur>")
            out[f".agents/skills/{n}/SKILL.md"] = entete(
                {"name": n, "description": f"{h['description']}. À utiliser quand l'utilisateur tape /{n} ou ${n}."}) + note + corps
    else:
        out["GEMINI.md"] = entree + particularites
        for n, (h, c) in skills.items():
            out[f".gemini/skills/{n}/SKILL.md"] = entete({"name": n, "description": h["description"]}) + note + c
        for n, (h, c) in commandes.items():
            corps = c.replace("$ARGUMENTS", "{{args}}")
            out[f".gemini/commands/{n}.toml"] = (f"# {MARQUE}\ndescription = {json.dumps(h['description'], ensure_ascii=False)}\n"
                                                 f"prompt = '''\n{corps}'''\n")
        hook = {"name": "sddm-proteger", "type": "command", "command": commande_hook("GEMINI_PROJECT_DIR"), "timeout": 30000}
        out[".gemini/settings.json"] = json.dumps({
            "context": {"fileName": ["GEMINI.md"]},
            "hooks": {"BeforeTool": [{"matcher": "write_file|replace|edit|run_shell_command|read_file|read_many_files|search_file_content|grep_search", "hooks": [hook]}]},
        }, ensure_ascii=False, indent=2) + "\n"
    # Fichiers joints à une skill (guides), copiés à côté d'elle.
    dossier = {"claude": ".claude", "codex": ".agents", "gemini": ".gemini"}[harness]
    for f in sorted(SOURCE.glob("skills/*/*.md")):
        if f.name != "SKILL.md":
            out[f"{dossier}/skills/{f.parent.name}/{f.name}"] = note + f.read_text(encoding="utf-8")
    return out


def installer(choix: list[str]) -> list[str]:
    """Écrit les fichiers et retire ceux d'une génération précédente devenus inutiles."""
    controler_tailles()
    registre = SOURCE / ".genere.json"
    ancien = json.loads(registre.read_text(encoding="utf-8")) if registre.is_file() else {}
    ecrits = []
    for h in choix:
        nouveaux = fichiers(h)
        for rel in set(ancien.get(h, [])) - set(nouveaux):
            (RACINE / rel).unlink(missing_ok=True)
            vide = (RACINE / rel).parent
            if vide.is_dir() and not any(vide.iterdir()):
                vide.rmdir()
        for rel, contenu in nouveaux.items():
            cible = RACINE / rel
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8", newline="\n")
        ancien[h] = sorted(nouveaux)
        ecrits += ancien[h]
    registre.write_text(json.dumps(ancien, indent=2) + "\n", encoding="utf-8")
    return ecrits


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--harness", choices=("tous", *HARNESS), default="tous")
    a = p.parse_args()
    if sys.version_info < (3, 10):
        raise SystemExit("Python 3.10 ou plus est nécessaire.")
    ecrits = installer(list(HARNESS) if a.harness == "tous" else [a.harness])
    print(f"{len(ecrits)} fichiers générés.")
    manquants = [v for k, v in PAQUETS.items() if importlib.util.find_spec(k) is None]
    if manquants:
        print(f"Paquets manquants : python -m pip install {' '.join(manquants)}")
        return 1
    print("Prêt. Ouvrez votre harness dans ce dossier, puis tapez /demarrer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
