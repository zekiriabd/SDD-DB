"""Repère les secrets écrits en dur dans les corps SQL lus. Repris de SDD_Pro (scan_snapshot_secrets.py).

Ne rend que la ligne et le motif, jamais la valeur. Ne modifie rien.
"""
from __future__ import annotations

import re
from pathlib import Path

from sdd_reverse.sql_body_analyzer import JETONS_RE

# Une valeur, pas une variable (@x, :x, {x}) : `WHERE Password = @password` compare, il ne révèle rien.
_SANS_GUILLEMETS = re.compile(r"\b(?:Password|Pwd)\s*=\s*((?![@:{$+?<*]|\.\.\.)[^;'\"\s]{3,})", re.IGNORECASE)
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("password-literal", re.compile(r"\b(?:password|passwd|pwd|secret)\b[\]\"`]?\s*[=:]\s*N?'([^']{3,})'", re.IGNORECASE)),
    ("connection-string-userid", re.compile(r"User\s+ID\s*=\s*\w+\s*;", re.IGNORECASE)),
    ("api-key-literal", re.compile(r"\b(?:api[_-]?key|auth[_-]?token|access[_-]?key)\b\s*[=:]\s*N?'([A-Za-z0-9+/]{20,})'", re.IGNORECASE)),
    ("smtp-credential", re.compile(r"\b(?:smtp[._-]?(?:user|pass|password)|mail[._-]?password)\b\s*[=:]\s*N?'([^']{3,})'", re.IGNORECASE)),
    ("private-key-header", re.compile(r"-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----", re.IGNORECASE)),
]


def _reperes(texte: str, sql: bool) -> list[tuple[int, str, str]]:
    """(position, motif, valeur). Sans guillemets, `Password=x` n'est un secret que dans une chaîne ou un commentaire SQL :
    ailleurs, x est une colonne. Hors SQL, on exige un chiffre et une lettre."""
    out = [(m.start(), nom, m[1] if rx.groups else "") for nom, rx in _PATTERNS for m in rx.finditer(texte)]
    zones = [(m.start(), m[0]) for m in JETONS_RE.finditer(texte) if m["commentaire"] or m["chaine"] or m[0][0] == '"'] if sql else [(0, texte)]
    for debut, zone in zones:
        out += [(debut + m.start(), "conn-string-password", m[1]) for m in _SANS_GUILLEMETS.finditer(zone)
                if sql or re.search(r"\d", m[1]) and re.search(r"[A-Za-z]", m[1])]
    return out


def secrets_de(texte: str) -> set[str]:
    """Les valeurs elles-mêmes, en mémoire seulement : pour vérifier qu'une user story n'en recopie aucune."""
    return {v for _, _, v in _reperes(texte, True) if v}


def scan_file(path: Path) -> list[dict]:
    """Un relevé par ligne qui porte un secret."""
    try:
        texte = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lignes: dict[int, str] = {}
    for position, nom, _ in _reperes(texte, path.suffix == ".sql"):
        lignes.setdefault(texte.count("\n", 0, position) + 1, nom)
    return [{"file": str(path), "line": n, "pattern": nom} for n, nom in sorted(lignes.items())]
