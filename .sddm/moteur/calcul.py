"""Calcul d'une donnée, sous une forme neutre : sommes, différences et produits de données de la même ligne.

`{"operation": "produit", "termes": ["ATT-003", "ATT-004"]}` ; un terme est une donnée, un nombre positif ou une autre
opération. Pas de division : son arrondi dépend de la base. Un pourcentage s'écrit par un produit avec 0.01.
Dans le schéma neutre, une donnée devient `{"colonne", "base"}`. Déterministe, sans SQL écrit à la main.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Any

SIGNES = {"somme": "+", "difference": "-", "produit": "*"}
EXACTS = {"entier": 10, "grand_entier": 19, "decimal": 18}      # chiffres, si rien d'autre n'est dit
CHIFFRES_MAX, DECIMALES_MAX = 38, 30        # SQL Server, puis MySQL : au-delà, un arrondi dépendrait de la base


def _operation(x: Any) -> bool:
    return isinstance(x, dict) and "termes" in x


def _nombre(x: Any) -> bool:
    return isinstance(x, (int, float))


def donnees(e: dict) -> list:
    """Données lues par le calcul, une fois chacune : ATT-nnn, ou nom de colonne dans le schéma neutre."""
    out = []
    for t in e["termes"]:
        out += donnees(t) if _operation(t) else [] if _nombre(t) else [t["colonne"] if isinstance(t, dict) else t]
    return list(dict.fromkeys(out))


def remplacer(e: dict, par: Callable[[str], Any]) -> dict:
    return {"operation": e["operation"], "termes": [
        remplacer(t, par) if _operation(t) else t if _nombre(t) else par(t) for t in e["termes"]]}


def ecrire(e: dict, feuille: Callable[[Any], str], signes: dict[str, str] = SIGNES) -> str:
    """Chaque opération entre parenthèses ; les nombres sans exposant."""
    termes = [ecrire(t, feuille, signes) if _operation(t) else f"{Decimal(str(t)):f}" if _nombre(t) else feuille(t) for t in e["termes"]]
    signe = signes[e["operation"]]
    return "(" + f" {signe} ".join(termes) + ")"


def lisible(e: dict) -> str:
    return ecrire(e, lambda x: x["colonne"] if isinstance(x, dict) else x, {**SIGNES, "difference": "−", "produit": "×"})[1:-1]


def evaluer(e: dict, valeur: Callable[[str], Decimal | None]) -> Decimal | None:
    """Vide dès qu'une donnée manque, comme dans les quatre bases."""
    with localcontext(Context(prec=100)):
        out = None
        for t in e["termes"]:
            v = evaluer(t, valeur) if _operation(t) else Decimal(str(t)) if _nombre(t) else valeur(t["colonne"])
            if v is None:
                return None
            out = v if out is None else {"somme": out + v, "difference": out - v, "produit": out * v}[e["operation"]]
        return out


def arrondi(v: Decimal | None, type_: dict) -> int | Decimal | None:
    if v is None or type_["base"] != "decimal":
        return v if v is None else int(v)
    with localcontext(Context(prec=100)):
        return v.quantize(Decimal(1).scaleb(-int(type_["echelle"] or 0)), rounding=ROUND_HALF_UP)


def taille(e: dict, de: Callable[[str], tuple[int, int]]) -> tuple[int, int]:
    """(chiffres, décimales) qu'il faut pour un résultat exact ; ValueError si une base arrondirait en route."""
    p = s = None
    for t in e["termes"]:
        if _operation(t):
            q, r = taille(t, de)
        elif _nombre(t):
            entiers, _, decimales = f"{Decimal(str(t)):f}".partition(".")
            q, r = (len(entiers) + len(decimales), len(decimales)) if decimales else (max(10, len(entiers)), 0)
        else:
            q, r = de(t)
        if p is None:
            p, s = q, r
        elif e["operation"] == "produit":
            p, s = p + q + 1, s + r
        else:
            p, s = max(p - s, q - r) + max(s, r) + 1, max(s, r)
        if p > CHIFFRES_MAX or s > DECIMALES_MAX:
            raise ValueError(f"le calcul demande jusqu'à {p} chiffres dont {s} décimales, une base n'en garde que {CHIFFRES_MAX} dont "
                             f"{DECIMALES_MAX} ; réduis la précision de ses données")
    return p, s


def _taille_de(a: dict) -> tuple[int, int]:
    if a["type"] != "decimal":
        return EXACTS[a["type"]], 0
    return (int(a["precision"]), int(a.get("echelle") or 0)) if a.get("precision") else (18, 2)


def _sans_donnee(e: dict) -> bool:
    return not donnees(e) or any(_sans_donnee(t) for t in e["termes"] if _operation(t))


def defauts(a: dict, dico: dict[str, dict]) -> list[str]:
    """Ce qui empêche la base de calculer cette donnée. `dico` : données du dictionnaire, par identifiant."""
    if not (e := a.get("calcul")):
        return []
    ici, pb = f"{a['id']} ({a['nom']})", []
    if not a["calculee"]:
        pb.append(f"{ici} : `calcul` est rempli, mais la donnée n'est pas calculée")
    if a["figee"]:
        pb.append(f"{ici} : une donnée figée ne se recalcule pas, retire `calcul` ; l'application écrit sa valeur au moment voulu")
    if a["defaut"] is not None:
        pb.append(f"{ici} : une donnée calculée par la base n'a pas de valeur par défaut")
    if a["type"] not in (None, *EXACTS):
        pb.append(f"{ici} : `calcul` donne un entier ou un décimal, pas un type {a['type']}")
    if _sans_donnee(e):
        pb.append(f"{ici} : une opération du calcul ne lit aucune donnée, écris son résultat")
    exacts = a["type"] in EXACTS
    for i in donnees(e):
        x = dico.get(i)
        if x is None:
            pb.append(f"{ici} : le calcul lit une donnée inconnue {i}")
        elif i == a["id"] or x["calculee"]:
            pb.append(f"{ici} : le calcul lit {i} ({x['nom']}), elle-même calculée ; repars des données saisies")
        elif x["type"] not in (None, *EXACTS):
            pb.append(f"{ici} : le calcul lit {i} ({x['nom']}), de type {x['type']} ; il faut un entier ou un décimal")
        elif a["obligatoire"] and x["obligatoire"] is False:
            pb.append(f"{ici} : obligatoire, mais son calcul lit {i} ({x['nom']}), facultative ; le résultat est alors vide")
        exacts = exacts and x is not None and x["type"] in EXACTS
    if exacts and not pb:
        try:
            _, s = taille(e, lambda i: _taille_de(dico[i]))
        except ValueError as exc:
            return [f"{ici} : {exc}"]
        if a["type"] != "decimal" and s:
            pb.append(f"{ici} : le calcul donne {s} décimales, mais la donnée est un entier ; choisis un décimal")
    return pb


def decimales(a: dict, dico: dict[str, dict]) -> int:
    return taille(a["calcul"], lambda i: _taille_de(dico[i]))[1]


# --- dans la base ----------------------------------------------------------------
def sql(c: dict, citer: Callable[[str], str], nombre: Callable[[int], str]) -> str:
    """Les entiers sont calculés en décimaux : un produit intermédiaire ne déborde pas. `nombre(p)` : type décimal à p chiffres."""
    return ecrire(c["calcul"], lambda x: citer(x["colonne"]) if x["base"] == "decimal" else f"CAST({citer(x['colonne'])} AS {nombre(EXACTS[x['base']])})")


CONVERSION = re.compile(r"(?:::)?\[?\b(?:decimal|numeric|number)\b\]?\s*\(\s*\d+\s*,\s*\d+\s*\)|::numeric", re.I)


def relire(definition: str, colonnes: list[str]) -> str:
    """Ce que calcule la base, sans sa mise en forme : colonnes, nombres et signes, dans l'ordre."""
    noms, out = {c.lower() for c in colonnes}, []
    for x in re.findall(r"\d+\.\d+(?!\w)|\w+|[-+*/%]", CONVERSION.sub(" ", definition)):
        if x.lower() in noms:
            out.append(x.lower())
        elif x in "-+*/%":
            out.append(x)
        elif re.fullmatch(r"\d+(\.\d+)?", x):
            out.append(f"{Decimal(x).normalize():f}")
    return f" CALCULÉ {' '.join(out)}"


def attendu(c: dict, nom_physique: Callable[[str], str]) -> str:
    """La même lecture, faite sur le schéma neutre."""
    if not c.get("calcul"):
        return ""
    return relire(ecrire(c["calcul"], lambda x: nom_physique(x["colonne"])), [nom_physique(x) for x in donnees(c["calcul"])])
