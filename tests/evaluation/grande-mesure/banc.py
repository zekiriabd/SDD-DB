"""Socle de la grande mesure : un appel d'IA, son coût relevé dans couts.json, son journal gardé. Voir prompt.md et protocole.md."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))

from evaluer import APPLICATION, RACINE  # noqa: E402

BASE = Path(os.environ.get("GRANDE_MESURE", "C:/evaluation/grande-mesure"))
MODELE, EFFORT = "claude-opus-5-6", "medium"
PLAFOND_TOTAL = 80.0
COUTS = BASE / "couts.json"
_verrou = threading.Lock()


class Plafond(RuntimeError):
    """Le plafond total est atteint : plus aucun appel."""


def depenses() -> list[dict]:
    return json.loads(COUTS.read_text(encoding="utf-8"))["appels"] if COUTS.is_file() else []


def total() -> float:
    return sum(x["usd"] for x in depenses())


def _noter(poste: str, usd: float, secondes: float, fin: str) -> None:
    with _verrou:
        l = depenses() + [{"poste": poste, "usd": round(usd, 4), "secondes": round(secondes), "fin": fin, "quand": time.strftime("%Y-%m-%d %H:%M:%S")}]
        COUTS.write_text(json.dumps({"total_usd": round(sum(x["usd"] for x in l), 2), "appels": l}, ensure_ascii=False, indent=1), encoding="utf-8")


def appel(poste: str, message: str, dossier: Path, *, systeme: str | None = None, ajout: str | None = None, outils: list[str] = (), session: str | None = None,
          budget: float | None = None, delai: int = 3000, effort: str = EFFORT, limite: float = PLAFOND_TOTAL) -> dict:
    """{texte, session, usd, secondes, fin, outils_vus}. Le journal complet va dans journaux/, hors du dossier de l'IA appelée."""
    if total() >= limite:
        raise Plafond(f"{total():.2f} $ dépensés, limite {limite} $ : {poste} n'est pas lancé")
    a = [shutil.which("claude") or "claude", "-p", "--output-format", "stream-json", "--verbose", "--setting-sources", "project,local", "--strict-mcp-config", "--model", MODELE,
         "--effort", effort, "--permission-mode", "acceptEdits", "--disallowedTools", "AskUserQuestion,WebSearch,WebFetch"]
    a += ["--tools", ""] if not outils else ["--allowedTools", ",".join(outils)]
    a += ["--system-prompt", systeme] if systeme else []
    a += ["--append-system-prompt", ajout] if ajout else []
    a += ["--resume", session] if session else []
    a += ["--max-budget-usd", f"{budget:.2f}"] if budget else []
    # Sans les variables de la session qui lance le banc : chaque essai est une conversation à part.
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and k != "AI_AGENT"} | {"PYTHONIOENCODING": "utf-8"}
    debut, sortie, erreur = time.monotonic(), "", ""
    try:
        r = subprocess.run(a, input=message, cwd=dossier, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=delai, env=env)
        sortie, erreur = r.stdout, r.stderr
    except subprocess.TimeoutExpired as exc:
        sortie, erreur = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout or "", "délai dépassé"
    secondes = time.monotonic() - debut
    j = BASE / "journaux"
    j.mkdir(parents=True, exist_ok=True)
    (j / f"{poste.replace('/', '-').replace(' ', '-')}-{time.strftime('%H%M%S')}-{threading.get_ident() % 1000}.jsonl").write_text(sortie, encoding="utf-8")
    lignes = []
    for l in sortie.splitlines():
        try:
            lignes.append(json.loads(l))
        except json.JSONDecodeError:
            continue
    resultats = [x for x in lignes if x.get("type") == "result"]
    if not resultats:
        _noter(poste, 0, secondes, f"sans résultat, coût inconnu : {erreur[-200:]}")
        raise RuntimeError(f"{poste} : pas de résultat. {erreur[-400:]}")
    fin = resultats[-1]
    vus = [b["name"] for x in lignes if x.get("type") == "assistant" for b in x["message"].get("content", []) if b.get("type") == "tool_use"]
    usd = fin.get("total_cost_usd") or 0
    etat = "erreur : " + str(fin.get("subtype")) if fin.get("is_error") or fin.get("subtype") != "success" else "ok"
    _noter(poste, usd, secondes, etat)
    return {"texte": fin.get("result") or "", "session": fin.get("session_id"), "usd": usd, "secondes": secondes, "fin": etat, "outils_vus": vus,
            "modeles": sorted(fin.get("modelUsage") or {})}


def extraire(texte: str) -> dict:
    return json.loads(texte[texte.index("{"):texte.rindex("}") + 1])


def demander(cache: Path, poste: str, systeme: str, message: str, verifier=None, limite: float = PLAFOND_TOTAL, effort: str = EFFORT) -> dict:
    """Une réponse JSON sans outil, gardée sur le disque. Deux essais, puis l'erreur se voit."""
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    cache.parent.mkdir(parents=True, exist_ok=True)
    vide = BASE / "vide"
    vide.mkdir(exist_ok=True)
    pb = ""
    for _ in (1, 2):
        r = appel(poste, message + pb, vide, systeme=systeme, limite=limite, effort=effort)
        try:
            d = extraire(r["texte"])
            if verifier and (x := verifier(d)):
                raise ValueError(x)
            cache.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            return d
        except (ValueError, KeyError, TypeError) as exc:
            pb = f"\n\nTa réponse précédente a été refusée : {exc}. Rends seulement l'objet JSON demandé, complet."
            print(f"{poste} : {exc}", file=sys.stderr, flush=True)
    raise RuntimeError(f"{poste} : pas de réponse lisible")


def application(d: Path) -> None:
    """Copie l'application, sans les tests ni les réponses."""
    for x in APPLICATION:
        if (RACINE / x).is_dir():
            shutil.copytree(RACINE / x, d / x, ignore=shutil.ignore_patterns("__pycache__", "settings.local.json"))
        else:
            shutil.copy2(RACINE / x, d / x)


def documents(projet: Path) -> str:
    b = projet / "entrees"
    return "\n\n".join(f"### {f.relative_to(b).as_posix()}\n\n{f.read_text(encoding='utf-8')}" for f in sorted(b.rglob("*")) if f.is_file())
