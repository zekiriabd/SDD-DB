"""Valeurs neutres : lesquelles respectent les contrôles d'une table, et comment en fabriquer. Déterministe."""
from __future__ import annotations

import datetime as dt
import operator
import re
from collections.abc import Callable, Iterable
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation
from typing import Any

from moteur import calcul
from moteur.dialectes.base import expression_reguliere, jetons

NOMBRES = ("entier", "grand_entier", "decimal", "flottant")
INSTANTS = {"date": dt.date, "date_heure": dt.datetime, "heure": dt.time, "date_heure_fuseau": dt.datetime}
# Contrôles qui regardent aussi les colonnes vides : ils se jugent une fois la ligne complète.
ENTIERS = ("condition", "presence")
VRAI, FAUX = ("true", "vrai", "oui", "1"), ("false", "faux", "non", "0")
OPERATEURS = {"<": operator.lt, "<=": operator.le, "=": operator.eq, "<>": operator.ne, ">=": operator.ge, ">": operator.gt}
COMBIEN = 12            # valeurs différentes proposées par colonne
ESSAIS_MAX = 20000      # au-delà, la recherche s'arrête et le dit


def lire(v: Any, base: str) -> Any:
    """Valeur comparable : 5 et 5.0 sont égaux, « vrai » et true aussi."""
    if v is None:
        return None
    if base in NOMBRES:
        try:
            return Decimal(str(v))
        except InvalidOperation:
            raise ValueError(f"{v} n'est pas un nombre") from None
    if base == "booleen":
        s = str(v).lower()
        return True if s in VRAI else False if s in FAUX else s
    if base in INSTANTS:
        return INSTANTS[base].fromisoformat(str(v))
    return str(v)


def concerne(c: dict | None, ligne: dict[str, Any], bases: dict[str, str]) -> bool:
    """La ligne remplit-elle la condition ? Sans condition, toujours."""
    if c is None:
        return True
    v = ligne.get(c["colonne"])
    if "vide" in c:
        return (v is None) == c["vide"]
    base = bases[c["colonne"]]
    return v is not None and lire(v, base) in [lire(x, base) for x in c["valeurs"]]


def _motif(modele: str) -> re.Pattern:
    return re.compile(expression_reguliere(modele), re.S)


def respecte(e: dict, ligne: dict[str, Any], bases: dict[str, str]) -> bool:
    """Un contrôle passe si une valeur manque, comme dans les quatre bases ; sauf ceux qui comptent les valeurs présentes."""
    if e["type"] == "condition":
        return not concerne(e["si"], ligne, bases) or (all(ligne.get(c) is not None for c in e["obligatoires"])
                                                       and all(ligne.get(c) is None for c in e["vides"]))
    if e["type"] == "presence":
        n = sum(ligne.get(c) is not None for c in e["colonnes"])
        return {"au_plus_un": n <= 1, "au_moins_un": n >= 1, "exactement_un": n == 1}[e["mode"]]
    def val(col: str) -> Any:
        return lire(ligne.get(col), bases[col])
    if e["type"] == "comparaison":
        g, d = val(e["gauche"]), val(e["droite"])
        return g is None or d is None or OPERATEURS[e["operateur"]](g, d)
    v = val(e["colonne"])
    if v is None:
        return True
    if e["type"] == "valeurs":
        return v in [lire(x, bases[e["colonne"]]) for x in e["valeurs"]]
    if e["type"] == "format":
        return any(_motif(m).fullmatch(v) for m in e["modeles"])
    bas, haut = (None if e[k] is None else lire(e[k], bases[e["colonne"]]) for k in ("min", "max"))
    return (bas is None or (v > bas if e["min_exclu"] else v >= bas)) and (
        haut is None or (v < haut if e["max_exclu"] else v <= haut))


def colonnes_de(e: dict) -> list[str]:
    if e["type"] == "condition":
        return list(dict.fromkeys([e["si"]["colonne"], *e["obligatoires"], *e["vides"]]))
    return {"comparaison": lambda: [e["gauche"], e["droite"]], "presence": lambda: e["colonnes"]}.get(
        e["type"], lambda: [e["colonne"]])()


def visees(t: dict, e: dict) -> list[str]:
    """Colonnes à remplir pour juger un contrôle : une valeur calculée se remplace par ses données."""
    calculs = {c["nom"]: calcul.donnees(c["calcul"]) for c in t["colonnes"] if c.get("calcul")}
    return list(dict.fromkeys(x for c in colonnes_de(e) for x in calculs.get(c, [c])))


def d_ensemble(t: dict, e: dict) -> bool:
    """Le contrôle se juge sur la ligne complète, et non colonne par colonne."""
    return e["type"] in ENTIERS or visees(t, e) != colonnes_de(e)


def completer(t: dict, ligne: dict[str, Any]) -> dict[str, Any]:
    """La ligne avec ses valeurs calculées, telles que la base les donne."""
    bases = {c["nom"]: c["type"]["base"] for c in t["colonnes"]}
    return {**ligne, **{c["nom"]: calcul.arrondi(calcul.evaluer(c["calcul"], lambda x: lire(ligne.get(x), bases[x])), c["type"])
                        for c in t["colonnes"] if c.get("calcul")}}


def _suivant(modele: str, k: int) -> str:
    """Le k-ième texte qui suit un modèle : le rang se lit dans ses derniers chiffres ou ses dernières lettres."""
    alphabets = {"chiffre": "0123456789", "majuscule": "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "minuscule": "abcdefghijklmnopqrstuvwxyz"}
    out = []
    for genre, x in reversed(jetons(modele)):
        if not genre:
            out.append(x)
            continue
        if genre == "texte":
            out.append(f"a{k}")
            continue
        lettres = alphabets.get(genre, alphabets["majuscule"])
        for _ in range(x):
            out.append(lettres[k % len(lettres)])
            k //= len(lettres)
    return "".join(reversed(out))


def longueur_minimale(modele: str) -> int:
    return sum(1 if genre in ("", "texte") else x for genre, x in jetons(modele))


def _nombres(type_: dict, bornes: Iterable) -> list:
    entier = type_["base"] in ("entier", "grand_entier")
    ech = 0 if entier else 4 if type_["base"] == "flottant" else int(type_["echelle"] or 0)
    pas = Decimal(1).scaleb(-ech)
    limite = Decimal(2 ** 31 - 1) if entier else Decimal(10) ** (int(type_["precision"] or 18) - ech) - pas
    out = [Decimal(k) for k in range(1, COMBIEN + 1)]
    for b in [*sorted({Decimal(str(b)) for b in bornes if not isinstance(b, str)}), Decimal(0)]:
        depart = {b.quantize(pas, rounding=r) for r in (ROUND_FLOOR, ROUND_CEILING)} if abs(b) <= limite else set()
        out += [x + k * p * signe for signe in (1, -1) for p in dict.fromkeys((Decimal(1), pas))
                for x in sorted(depart) for k in range(COMBIEN)]
    vus = dict.fromkeys(x for x in out if abs(x) <= limite)
    return [int(x) if x == x.to_integral_value() else float(x) if len(x.as_tuple().digits) < 16 else str(x) for x in vus]


def _instants(base: str, bornes: Iterable) -> list[str]:
    """Des jours ou des heures autour de 2026, puis autour de chaque borne."""
    pas = dt.timedelta(**{"date": {"days": 1}, "heure": {"minutes": 1}}.get(base, {"hours": 1}))

    def ecrit(x: dt.datetime) -> str:
        return (x.date() if base == "date" else x.time() if base == "heure" else x).isoformat()
    fuseau = dt.timezone.utc if base == "date_heure_fuseau" else None
    out = [ecrit(dt.datetime(2026, 1, 1, 0 if base == "date" else 8, tzinfo=fuseau) + k * pas) for k in range(1, COMBIEN + 1)]
    for b in bornes:
        try:
            v = INSTANTS[base].fromisoformat(b)
        except (TypeError, ValueError):
            continue        # borne d'une colonne d'un autre type
        depart = dt.datetime.combine(dt.date(2026, 1, 1), v) if base == "heure" else dt.datetime(v.year, v.month, v.day) if base == "date" else v
        for k in (n * signe for n in range(COMBIEN) for signe in (1, -1)):
            try:
                out.append(ecrit(depart + k * pas))
            except OverflowError:
                pass        # avant l'an 1 ou après l'an 9999
    return list(dict.fromkeys(out))


def candidats(c: dict, controles: list[dict], bornes: Iterable = ()) -> list:
    """Valeurs du bon type qui passent les contrôles portant sur cette seule colonne."""
    t, base = c["type"], c["type"]["base"]
    n = int(t["longueur"] or 0)
    listes, formats = ([e for e in controles if e["type"] == g] for g in ("valeurs", "format"))
    if listes:
        out = [x for x in listes[0]["valeurs"] if base != "texte" or not n or len(str(x)) <= n]
    elif base in NOMBRES:
        out = _nombres(t, bornes)
    elif formats:
        out = [x for k in range(1, COMBIEN + 1) for m in formats[0]["modeles"] if len(x := _suivant(m, k)) <= (n or len(x))]
    elif base in INSTANTS:
        out = _instants(base, bornes)
    elif base == "texte":
        out = [chr(64 + k) if n == 1 else f"A{k:X}" if n == 2 else f"A{k:02}" for k in range(1, COMBIEN + 1)]
    else:
        fabrique: dict[str, Callable[[int], Any]] = {
            "json": lambda k: f'{{"n": {k}}}',
            "uuid": lambda k: f"00000000-0000-4000-8000-{k:012}", "binaire": lambda k: f"{k:02}",
            "booleen": lambda k: k % 2 == 1}
        out = [fabrique[base](k) for k in range(1, (2 if base == "booleen" else COMBIEN) + 1)]
    return [v for v in out if all(respecte(e, {c["nom"]: v}, {c["nom"]: base}) for e in controles)]


def remplir(t: dict, colonnes: list[str], fixes: dict[str, Any], rang: int, valide: Callable[[dict, str], bool],
            eviter: Callable[[str], set[str]] = lambda col: set(), pleines: Iterable[str] = ()) -> dict[str, Any] | None:
    """Donne une valeur à chaque colonne, en respectant tous les contrôles de la table ; None si c'est impossible.

    `valide(ligne, colonne)` ajoute une condition, appelée après chaque valeur posée. `rang` décale les valeurs
    pour que deux lignes se distinguent. `eviter` : valeurs à ne prendre qu'en dernier recours. `pleines` : colonnes
    à remplir, même facultatives.
    """
    cols = {c["nom"]: c for c in t["colonnes"]}
    bases = {n: c["type"]["base"] for n, c in cols.items()}
    exprs = [k["expression"] for k in t["checks"]]
    bornes = [e[k] for e in exprs if e["type"] == "intervalle" for k in ("min", "max") if e[k] is not None]
    entiers = [e for e in exprs if d_ensemble(t, e)]
    exprs = [e for e in exprs if not d_ensemble(t, e)]
    choix = {}
    for col in colonnes:
        seuls = [e for e in exprs if colonnes_de(e) == [col]]
        for r in t["transitions"]:      # à l'insertion, seul un état de départ passe
            if r["colonne"] == col:
                seuls.append({"type": "valeurs", "colonne": col, "valeurs": r["initiales"]})
        liste = candidats(cols[col], seuls, bornes)
        k = rang % len(liste) if liste else 0
        choix[col] = sorted(liste[k:] + liste[:k], key=lambda v: str(v) in eviter(col))
        if cols[col]["nullable"] and col not in pleines:       # le vide aussi, en dernier
            choix[col].append(None)
    conditions = [e for e in entiers if e["type"] == "condition" and not cols[e["si"]["colonne"]].get("calcul")]

    def imposee(col: str, ligne: dict) -> set[bool]:
        """Ce que les conditions déjà certaines imposent à une colonne : {True} vide, {False} remplie. Les autres valeurs seraient
        refusées plus tard, après avoir essayé pour rien toutes celles des colonnes suivantes."""
        out = set()
        for e in conditions:
            si = e["si"]["colonne"]
            if si == col or col not in e["vides"] and col not in e["obligatoires"]:
                continue
            attendue = si not in ligne and choix.get(si)        # pas encore posée : certaine si toutes ses valeurs la remplissent
            if all(concerne(e["si"], {si: v}, bases) for v in attendue) if attendue else concerne(e["si"], ligne, bases):
                out |= {True} if col in e["vides"] else set()
                out |= {False} if col in e["obligatoires"] else set()
        return out

    for col, possibles in [*((c, [v]) for c, v in fixes.items()), *choix.items()]:      # contradiction visible sans rien essayer
        if (vide := imposee(col, fixes)) and not any(vide == {v is None} for v in possibles):
            return None

    # La colonne qui décide d'une condition d'abord : les autres s'en déduisent.
    decident = {e["si"]["colonne"] for e in conditions}
    ordre = sorted(colonnes, key=lambda c: c not in decident)
    essais = 0
    rang_de = {c: i for i, c in enumerate(ordre)}
    # Un contrôle qui regarde la ligne complète se juge quand sa dernière colonne est posée ; -1 : dès le départ.
    juges: dict[int, list[dict]] = {}
    for e in entiers:
        juges.setdefault(max((rang_de.get(c, -1) for c in visees(t, e)), default=-1), []).append(e)

    def suite(i: int, ligne: dict) -> dict | None:
        nonlocal essais
        if i == len(ordre):
            return ligne
        vide = imposee(ordre[i], ligne)
        for v in choix[ordre[i]]:
            if vide and vide != {v is None}:
                continue
            essais += 1
            if essais > ESSAIS_MAX:
                return None
            neuve = {**ligne, ordre[i]: v}
            if all(respecte(e, neuve, bases) for e in exprs if ordre[i] in colonnes_de(e)) \
                    and all(respecte(e, completer(t, neuve), bases) for e in juges.get(i, [])) \
                    and valide(neuve, ordre[i]):
                if (fini := suite(i + 1, neuve)) is not None:
                    return fini
        return None
    trouvee = suite(0, dict(fixes)) if all(respecte(e, completer(t, fixes), bases) for e in juges.get(-1, [])) else None
    return None if trouvee is None else {**{c: trouvee[c] for c in fixes}, **{c: trouvee[c] for c in colonnes}}
