"""Un contrôle SQL dit-il la même chose que le schéma ? On l'évalue sur des valeurs choisies, au lieu de comparer des mots. Sans IA, sans base.

`NOT (a IN ('x')) OR b IS NOT NULL` et `a <> 'x' OR b IS NOT NULL` sont la même règle ; `>= 0` et `<= 0` n'en sont pas une. Ce que ce petit lecteur
ne comprend pas lève `Illisible` : l'appelant revient alors à une comparaison plus faible.
"""
from __future__ import annotations

import itertools
import operator
import re
from typing import Any, Callable

NOMBRES = ("entier", "grand_entier", "decimal", "flottant")
DATES = ("date", "date_heure", "date_heure_fuseau", "heure")
OPS = {"=": operator.eq, "<>": operator.ne, "!=": operator.ne, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
JETON = re.compile(r"""\s*(?:(?P<texte>[NE]?'(?:[^']|'')*')|(?P<nombre>\d+(?:\.\d+)?)|(?P<nom>"[^"]+"|`[^`]+`|\[[^\]]+\]|[^\W\d][\w$]*)|(?P<op><>|!=|<=|>=|::|[-<>=+*(),.]))""", re.I)
MINUIT = re.compile(r"(?<=\d{4}-\d\d-\d\d)[ T]00:00(:00(\.0+)?)?(Z|[+-]00(:?00)?)?$")
Ligne = dict[str, Any]


class Illisible(ValueError):
    pass


# --- lecture ------------------------------------------------------------------------------------------
class _Lecteur:
    def __init__(self, sql: str) -> None:
        sql = re.sub(r"=\s*ANY\s*\(\s*\(?\s*ARRAY\s*\[(.*?)\]\s*\)?\s*(?:::\s*[\w ]+(?:\[\])?)?\s*\)", r" IN (\1)", sql, flags=re.I | re.S)
        self.j: list[tuple[str, str]] = []
        i, sql = 0, sql.rstrip()
        while i < len(sql):
            if (m := JETON.match(sql, i)) is None:
                raise Illisible(sql[i:i + 20])
            self.j.append((m.lastgroup or "", m[m.lastgroup or 0]))
            i = m.end()
        self.i = 0

    def vaut(self, *mots: str) -> bool:
        """Les prochains jetons sont-ils ces mots ? Si oui, on avance."""
        suite = [v.upper() for _, v in self.j[self.i:self.i + len(mots)]]
        if suite != list(mots):
            return False
        self.i += len(mots)
        return True

    def exige(self, mot: str) -> None:
        if not self.vaut(mot):
            raise Illisible(f"{mot} attendu")

    def tout(self) -> Callable[[Ligne], Any]:
        f = self.ou()
        if self.i < len(self.j):
            raise Illisible(self.j[self.i][1])
        return f

    def ou(self):
        l = [self.et()]
        while self.vaut("OR"):
            l.append(self.et())
        return l[0] if len(l) == 1 else lambda x: _ou([_vrai(f(x)) for f in l])

    def et(self):
        l = [self.non()]
        while self.vaut("AND"):
            l.append(self.non())
        return l[0] if len(l) == 1 else lambda x: _non(_ou([_non(_vrai(f(x))) for f in l]))

    def non(self):
        if self.vaut("NOT"):
            f = self.non()
            return lambda x: _non(_vrai(f(x)))
        return self.predicat()

    def predicat(self):
        g = self.somme()
        while True:
            if self.vaut("IS"):
                envers = self.vaut("NOT")
                if self.vaut("NULL"):
                    g = (lambda f, e: lambda x: (f(x) is None) != e)(g, envers)
                elif self.vaut("TRUE") or self.vaut("FALSE"):
                    voulu = self.j[self.i - 1][1].upper() == "TRUE"
                    g = (lambda f, e, v: lambda x: (_vrai(f(x)) is v) != e)(g, envers, voulu)
                else:
                    raise Illisible("IS")
                continue
            envers = self.vaut("NOT")
            if self.vaut("IN"):
                self.exige("(")
                l = self.liste()
                r = (lambda f, l: lambda x: _ou([_compare("=", f(x), h(x)) for h in l]))(g, l)
            elif self.vaut("BETWEEN"):
                a = self.somme()
                self.exige("AND")
                b = self.somme()
                r = (lambda f, a, b: lambda x: _non(_ou([_compare("<", f(x), a(x)), _compare(">", f(x), b(x))])))(g, a, b)
            elif envers:
                raise Illisible("NOT")
            elif self.i < len(self.j) and self.j[self.i][1] in OPS:
                op = self.j[self.i][1]
                self.i += 1
                r = (lambda f, op, d: lambda x: _compare(op, f(x), d(x)))(g, op, self.somme())
            else:
                return g
            g = (lambda f: lambda x: _non(f(x)))(r) if envers else r

    def somme(self):
        g = self.atome()
        while self.i < len(self.j) and self.j[self.i][1] in ("+", "-"):
            signe = 1 if self.j[self.i][1] == "+" else -1
            self.i += 1
            g = (lambda a, b, s: lambda x: None if (u := a(x)) is None or (v := b(x)) is None else _nombre(u) + s * _nombre(v))(g, self.atome(), signe)
        return g

    def liste(self) -> list:
        l = [self.ou()]
        while self.vaut(","):
            l.append(self.ou())
        self.exige(")")
        return l

    def atome(self):
        if self.i >= len(self.j):
            raise Illisible("fin")
        genre, v = self.j[self.i]
        self.i += 1
        if genre == "texte":
            g = _constante(MINUIT.sub("", v[v.index("'") + 1:-1].replace("''", "'")))
        elif genre == "nombre":
            g = _constante(float(v))
        elif v == "(":
            g = self.ou()
            self.exige(")")
        elif v == "-":
            f = self.atome()
            g = lambda x: None if (u := f(x)) is None else -_nombre(u)
        elif genre == "nom":
            g = self.nomme(v)
        else:
            raise Illisible(v)
        while True:
            if self.vaut("::"):
                self.type_()
            elif self.vaut("COLLATE"):
                self.i += 1
            else:
                return g

    def type_(self) -> None:
        """Une conversion ne change rien aux valeurs d'essai."""
        self.i += 1
        while self.i < len(self.j) and self.j[self.i][1].upper() in ("VARYING", "PRECISION", "WITH", "WITHOUT", "TIME", "ZONE"):
            self.i += 1
        if self.vaut("("):
            while not self.vaut(")"):
                self.i += 1
                if self.i >= len(self.j):
                    raise Illisible("type")

    def nomme(self, v: str):
        mot = v.upper()
        if mot in ("TRUE", "FALSE", "NULL"):
            return _constante({"TRUE": True, "FALSE": False, "NULL": None}[mot])
        if mot in ("DATE", "TIME", "TIMESTAMP", "DATETIME") and self.i < len(self.j) and self.j[self.i][0] == "texte":
            return self.atome()
        if mot == "CASE":
            return self.cas()
        if mot == "CAST" and self.vaut("("):
            f = self.ou()
            self.exige("AS")
            self.type_()
            self.exige(")")
            return f
        if self.vaut("("):
            return _fonction(mot, self.liste())
        while self.vaut("."):
            v = self.j[self.i][1] if self.i < len(self.j) else ""
            self.i += 1
        nom = v.strip('"`[]').lower()

        def lire(x: Ligne):
            if nom not in x:
                raise Illisible(nom)
            return x[nom]
        return lire

    def cas(self):
        sujet = None if self.j[self.i:self.i + 1] and self.j[self.i][1].upper() == "WHEN" else self.ou()
        branches, sinon = [], _constante(None)
        while self.vaut("WHEN"):
            si = self.ou()
            self.exige("THEN")
            branches.append((si, self.ou()))
        if self.vaut("ELSE"):
            sinon = self.ou()
        self.exige("END")

        def choisir(x: Ligne):
            for si, alors in branches:
                if (_compare("=", sujet(x), si(x)) if sujet else _vrai(si(x))) is True:
                    return alors(x)
            return sinon(x)
        return choisir


def _constante(v):
    return lambda x: v


def _fonction(nom: str, l: list):
    if nom == "NUM_NONNULLS":
        return lambda x: sum(f(x) is not None for f in l)
    if nom == "NUM_NULLS":
        return lambda x: sum(f(x) is None for f in l)
    if nom in ("COALESCE", "NVL", "IFNULL") or nom == "ISNULL" and len(l) == 2:
        return lambda x: next((v for f in l if (v := f(x)) is not None), None)
    if nom in ("IIF", "IF") and len(l) == 3:
        return lambda x: l[1](x) if _vrai(l[0](x)) is True else l[2](x)
    if nom == "TO_DATE" or nom in ("DATE", "TIMESTAMP") and len(l) == 1:
        return l[0]
    raise Illisible(nom)


def _vrai(v) -> bool | None:
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    raise Illisible("une condition est attendue")


def _non(v: bool | None) -> bool | None:
    return None if v is None else not v


def _ou(l: list[bool | None]) -> bool | None:
    return True if True in l else None if None in l else False


def _nombre(v) -> float:
    if isinstance(v, str):
        raise Illisible("un nombre est attendu")
    return v


def _compare(op: str, a, b) -> bool | None:
    if a is None or b is None:
        return None
    if isinstance(a, str) != isinstance(b, str):
        raise Illisible("types différents")
    return OPS[op](a, b)


# --- comparaison -----------------------------------------------------------------------------------------
def _valeur(v, base: str):
    """Une valeur du schéma, dans le type des valeurs d'essai."""
    if base in NOMBRES and not isinstance(v, bool):
        try:
            return float(v)
        except (TypeError, ValueError) as exc:
            raise Illisible(str(v)) from exc
    return MINUIT.sub("", v) if isinstance(v, str) else v


def _applique(si: dict, x: Ligne, base: str) -> bool:
    v = x[si["colonne"].lower()]
    return v is not None and v in [_valeur(y, base) for y in si["valeurs"]] if "valeurs" in si else (v is None) == si["vide"]


def _permis(e: dict, x: Ligne, bases: dict) -> bool:
    """Ce que le schéma accepte. Comme en SQL, un contrôle laisse passer ce qui est vide."""
    genre = e["type"]
    if genre == "condition":
        return not _applique(e["si"], x, bases[e["si"]["colonne"].lower()]) or all(x[c.lower()] is not None for c in e["obligatoires"]) and all(
            x[c.lower()] is None for c in e["vides"])
    if genre == "presence":
        n = sum(x[c.lower()] is not None for c in e["colonnes"])
        return {"au_plus_un": n <= 1, "au_moins_un": n >= 1, "exactement_un": n == 1}[e["mode"]]
    if genre == "comparaison":
        return _compare(e["operateur"], x[e["gauche"].lower()], x[e["droite"].lower()]) is not False
    c = e["colonne"].lower()
    v, base = x[c], bases[c]
    if v is None:
        return True
    if genre == "valeurs":
        return v in [_valeur(y, base) for y in e["valeurs"]]
    if genre == "intervalle":
        return (e["min"] is None or OPS[">" if e["min_exclu"] else ">="](v, _valeur(e["min"], base))) and (
            e["max"] is None or OPS["<" if e["max_exclu"] else "<="](v, _valeur(e["max"], base)))
    raise Illisible(genre)


def _essais(colonnes: list[str], presence: list[str], cols: dict, dites: list) -> list[Ligne]:
    """Les valeurs qui départagent : celles que citent le schéma et le script, juste à côté, ailleurs, et vide."""
    par = []
    for c in colonnes:
        base, l = cols[c]["type"]["base"], []
        if base == "booleen":
            l = [True, False]
        elif base in NOMBRES:
            pas = (1, 0.01) if base in ("decimal", "flottant") else (1,)
            for v in [0.0, 1.0, *(_valeur(v, base) for v in dites if not isinstance(v, (str, bool)))]:
                l += [v, *(v + s * p for p in pas for s in (1, -1))]
        elif base in DATES:
            l = ["0001-01-01", "2020-01-01", "2020-06-01", "9999-12-31", *(_valeur(v, base) for v in dites if isinstance(v, str))]
        else:
            l = ["autre valeur", "encore une", *(v for v in dites if isinstance(v, str))]
        l = list(dict.fromkeys(l))[:1 if c in presence else None]
        par.append([*l, None] if cols[c]["nullable"] else l)
    n = 1
    for l in par:
        n *= len(l)
    if n > 60000:
        raise Illisible("trop de cas")
    return [dict(zip(colonnes, x)) for x in itertools.product(*par)]


def _dites(sql: str) -> list:
    textes = [m[1].replace("''", "'") for m in re.finditer(r"'((?:[^']|'')*)'", sql)]
    return [*textes, *(float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", re.sub(r"'(?:[^']|'')*'", "''", sql)))]


def _dire(x: Ligne) -> str:
    return ", ".join(f"{c} {'vide' if v is None else f'= {v:g}' if isinstance(v, float) else f'= {v}'}" for c, v in x.items())


def ecart(e: dict, sql: str, cols: dict) -> str | None:
    """Un cas que le script et le schéma jugent différemment, ou None. `cols` : nom en minuscules -> colonne du schéma."""
    presence = [c.lower() for c in (e["colonnes"] if e["type"] == "presence" else [*e["obligatoires"], *e["vides"]] if e["type"] == "condition" else [])]
    siennes = [e[k].lower() for k in ("colonne", "gauche", "droite") if k in e] + ([e["si"]["colonne"].lower()] if "si" in e else [])
    if e["type"] not in ("valeurs", "intervalle", "comparaison", "condition", "presence"):
        raise Illisible(e["type"])
    presence = [c for c in presence if c not in siennes]
    dites = [*_dites(sql), *(e.get("valeurs") or []), *(v for k in ("min", "max") if (v := e.get(k)) is not None), *(e.get("si", {}).get("valeurs") or [])]
    f, bases = _Lecteur(sql).tout(), {c: x["type"]["base"] for c, x in cols.items()}
    for x in _essais(list(dict.fromkeys(siennes + presence)), presence, cols, dites):
        accepte = _vrai(f(x)) is not False
        if accepte != _permis(e, x, bases):
            return f"il {'accepte' if accepte else 'refuse'} {_dire(x)}, le schéma {'non' if accepte else 'l’accepte'}"
    return None


def meme_filtre(si: dict | None, sql: str, indexees: list[str], cols: dict) -> bool:
    """Un index unique partiel couvre-t-il exactement les lignes voulues ? Les lignes dont la clé est vide ne comptent pas."""
    f, c = _Lecteur(sql).tout(), [si["colonne"].lower()] if si else []
    nu = re.sub(r"'(?:[^']|'')*'", " ", sql).lower()
    c += [x for x in cols if x not in c and x not in indexees and re.search(rf"(?<!\w){re.escape(x)}(?!\w)", nu)]      # une colonne que le schéma ne nomme pas
    noms = list(dict.fromkeys([*c, *indexees]))
    for x in _essais(noms, [y for y in indexees if y not in c], cols, [*_dites(sql), *((si or {}).get("valeurs") or [])]):
        if all(x[y] is not None for y in indexees) and (_vrai(f(x)) is True) != (si is None or _applique(si, x, cols[si["colonne"].lower()]["type"]["base"])):
            return False
    return True
