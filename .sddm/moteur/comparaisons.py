"""Comparer une colonne à une valeur dans un SELECT, avec le même résultat sur toutes les bases.

Égalité et différence de textes :
- sans classement décidé, ou `sensible` : au caractère près, casse, accents et espaces de fin compris ;
- `insensible_casse`, `insensible_casse_accents` : selon ce classement, espaces de fin toujours compris.
SQL Server ignore les espaces de fin, et sa base confond souvent « a » et « A » : la condition le corrige. Sa première
partie reste une simple égalité, pour qu'un index serve encore.
Bornes (« < », « >= »…) d'un texte : par code de caractère. Avec un classement insensible, l'ordre est celui de la base.
MySQL tient pour égales deux écritures Unicode du même caractère (« é » en un ou deux codes) : lui seul le fait.
"""
from __future__ import annotations

from types import ModuleType
from typing import Any

from moteur.dialectes.base import insensible

NLS = {"insensible_casse": "BINARY_CI", "insensible_casse_accents": "BINARY_AI"}


def condition(d: ModuleType, sql: str, colonne: dict, operateur: str, valeurs: list) -> str:
    """Condition sur `sql`, l'expression qui lit la colonne."""
    if operateur in ("vide", "non_vide"):
        return f"{sql} IS {'NOT ' if operateur == 'non_vide' else ''}NULL"
    if operateur in ("=", "parmi"):
        return _egal(d, sql, colonne, valeurs)
    if operateur == "<>":       # une valeur absente est différente : sans cela, elle disparaîtrait sans bruit
        if colonne["type"]["base"] == "texte" and d.NOM == "sqlserver":
            return f"(NOT {_egal(d, sql, colonne, valeurs)} OR {sql} IS NULL)"
        gauche, (droite,) = _cotes(d, sql, colonne, valeurs)
        return f"({gauche} <> {droite} OR {sql} IS NULL)"
    gauche, (droite,) = _cotes(d, sql, colonne, valeurs)
    if colonne["type"]["base"] == "texte" and not insensible(colonne):
        if d.NOM == "mysql":
            gauche, droite = (f"CAST({x} AS BINARY)" for x in (gauche, droite))
        elif d.NOM in ("postgresql", "sqlserver"):
            gauche += ' COLLATE "C"' if d.NOM == "postgresql" else f" {d.EXACT}"
    return f"{gauche} {operateur} {droite}"


def _cotes(d: ModuleType, sql: str, colonne: dict, valeurs: list) -> tuple[str, list[str]]:
    droite = [d.litteral(v, colonne["type"]["base"]) for v in valeurs]
    if d.NOM == "oracle" and insensible(colonne):       # Oracle compare octet par octet, quel que soit le classement voulu
        genre = NLS[colonne["type"]["classement"]]
        sql, *droite = (f"NLSSORT({x}, 'NLS_SORT={genre}')" for x in (sql, *droite))
    return sql, droite


def _parmi(gauche: str, droite: list[str]) -> str:
    return f"{gauche} = {droite[0]}" if len(droite) == 1 else f"{gauche} IN ({', '.join(droite)})"


def _egal(d: ModuleType, sql: str, colonne: dict, valeurs: list) -> str:
    if colonne["type"]["base"] != "texte" or d.NOM != "sqlserver":
        return _parmi(*_cotes(d, sql, colonne, valeurs))
    groupes: dict[int, list] = {}       # nombre d'espaces de fin -> valeurs
    for v in map(str, valeurs):
        groupes.setdefault(len(v) - len(v.rstrip(" ")), []).append(v)
    ou = []
    for n, liste in groupes.items():
        _, droite = _cotes(d, sql, colonne, liste)
        et = [_parmi(sql, droite)] + ([] if insensible(colonne) else [_parmi(f"{sql} {d.EXACT}", droite)])
        ou.append(" AND ".join([*et, f"DATALENGTH({sql}) = DATALENGTH(RTRIM({sql}))" + (f" + {2 * n}" if n else "")]))
    return f"({ou[0]})" if len(ou) == 1 else "(" + " OR ".join(f"({x})" for x in ou) + ")"


# --- ordre ---------------------------------------------------------------------
def ordre_sur(a: Any, b: Any, base: str) -> bool:
    """Ces deux valeurs différentes se rangent-elles dans le même ordre sur toutes les bases ?

    Deux textes : oui si leur premier caractère différent est une lettre sans accent ou un chiffre des deux côtés, et
    si l'ordre reste le même sans tenir compte des majuscules. Un uuid se range différemment sur chaque base.
    """
    if a is None or b is None:
        return True             # les absents sont mis à la fin par la requête
    if base == "uuid":
        return False
    if base != "texte":
        return True
    paire = next(((x, y) for x, y in zip(a, b) if x != y), None)
    if paire is None:
        return _simple((a[len(b):] or b[len(a):])[0])
    x, y = paire
    if any(p.isascii() and p.isdigit() and q.isalpha() for p, q in ((x, y), (y, x))):
        return True             # un chiffre se range partout avant une lettre
    return _simple(x) and _simple(y) and x.lower() != y.lower() and (x < y) == (x.lower() < y.lower())


def _simple(c: str) -> bool:
    return c.isascii() and c.isalnum()
