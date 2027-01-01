"""Traducteur Firestore. Aucun émulateur ici : un petit analyseur lit les règles et les évalue. Il vérifie notre écriture, pas Firestore lui-même."""
import copy
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

import test_documents as td
from moteur import coherence_documents, commun, controles, documents, generation
from moteur.dialectes_documents import base, firestore
from test_contraintes import att, ctr, ent, rel
from test_parcours import approuver, etape, p  # noqa: F401
from test_parcours_nosql import CHOIX, nosql
from test_specialisations import monde as sous_types

FIRESTORE = {"nom": "firestore", "saisi": None, "version": None}
U1, U2 = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"


# --- petit analyseur des règles -------------------------------------------------------------
JETON = re.compile(r"(?:\s|//[^\n]*)*(?:(?P<s>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|(?P<n>\d+(?:\.\d+)?)|(?P<m>[A-Za-z_]\w*)"
                   r"|(?P<o>&&|\|\||[=!<>]=|\$\(|[-+/<>!?:;,.(){}\[\]=])|(?P<fin>$))")
# Du plus faible au plus fort : https://firebase.google.com/docs/rules/rules-language
NIVEAUX = [("||",), ("&&",), ("==", "!="), ("is",), ("in",), ("<", ">", "<=", ">="), ("+", "-")]


class Erreur(Exception):
    """Une expression en erreur : Firestore refuse la requête."""


class Regles:
    def __init__(self, texte):
        self.jetons, i = [], 0
        while True:
            m = JETON.match(texte, i)
            assert m, f"illisible : {texte[i:i + 40]!r}"
            if m.lastgroup == "fin":
                break
            self.jetons.append((m.lastgroup, m[m.lastgroup]))
            i = m.end()
        self.i, self.communes, self.collections = 0, {}, {}
        self.attendre("rules_version", "=", "'2'", ";", "service", "cloud", ".", "firestore", "{", "match", "/", "databases", "/", "{", "database", "}", "/",
                      "documents", "{")
        while self.vu() != "}":
            if self.vu() == "function":
                self.fonction(self.communes)
            else:
                self.collection()
        self.attendre("}", "}")
        assert self.i == len(self.jetons), "du texte suit la dernière accolade"

    def vu(self):
        return self.jetons[self.i][1]

    def prendre(self):
        self.i += 1
        return self.jetons[self.i - 1][1]

    def attendre(self, *voulus):
        for x in voulus:
            assert (lu := self.prendre()) == x, f"{x!r} attendu, {lu!r} lu"

    def collection(self):
        self.attendre("match", "/")
        nom = self.prendre()
        self.attendre("/", "{", "cle", "}", "{")
        c = self.collections[nom] = {"fonctions": {}, "allow": {}}
        while self.vu() != "}":
            if self.vu() == "function":
                self.fonction(c["fonctions"])
                continue
            self.attendre("allow")
            verbes = [self.prendre()]
            while self.vu() == ",":
                self.prendre(), verbes.append(self.prendre())
            self.attendre(":", "if")
            e = self.expression()
            self.attendre(";")
            for v in verbes:
                assert v in ("get", "list", "create", "update", "delete") and v not in c["allow"], v
                c["allow"][v] = e
        self.attendre("}")

    def fonction(self, ou):
        self.attendre("function")
        nom, noms, let = self.prendre(), [], []
        self.attendre("(")
        while self.vu() != ")":
            noms.append(self.prendre())
            if self.vu() == ",":
                self.prendre()
        self.attendre(")", "{")
        while self.vu() == "let":
            self.prendre()
            v = self.prendre()
            self.attendre("=")
            let.append((v, self.expression()))
            self.attendre(";")
        self.attendre("return")
        assert nom not in ou, f"{nom} définie deux fois"
        ou[nom] = (noms, let, self.expression())
        self.attendre(";", "}")

    def expression(self):
        e = self.binaire(0)
        if self.vu() != "?":
            return e
        self.prendre()
        oui = self.expression()
        self.attendre(":")
        return "?", e, oui, self.expression()

    def binaire(self, k):
        if k == len(NIVEAUX):
            return self.unaire()
        e = self.binaire(k + 1)
        while self.vu() in NIVEAUX[k] and self.jetons[self.i][0] != "s":
            op = self.prendre()
            e = ("is", e, self.prendre()) if op == "is" else (op, e, self.binaire(k + 1))
        return e

    def unaire(self):
        if self.vu() in ("!", "-") and self.jetons[self.i][0] == "o":
            return ("non" if self.prendre() == "!" else "moins"), self.unaire()
        e = self.simple()
        while self.vu() in (".", "[", "(") and self.jetons[self.i][0] == "o":
            op = self.prendre()
            if op == ".":
                e = (".", e, self.prendre())
            elif op == "[":
                e = ("[", e, self.expression())
                self.attendre("]")
            else:
                e = ("appel", e, self.suite(")"))
        return e

    def suite(self, fin):
        out = []
        while self.vu() != fin:
            out.append(self.chemin() if self.vu() == "/" else self.expression())
            if self.vu() == ",":
                self.prendre()
        self.attendre(fin)
        return out

    def chemin(self):
        out = []
        while self.vu() == "/":
            self.prendre()
            if self.vu() == "$(":
                self.prendre()
                out.append(self.expression())
                self.attendre(")")
            else:
                out.append(("v", self.prendre()))
        return "chemin", out

    def simple(self):
        genre, x = self.jetons[self.i]
        self.i += 1
        if genre == "s":
            return "v", re.sub(r"\\(.)", r"\1", x[1:-1])
        if genre == "n":
            return "v", float(x) if "." in x else int(x)
        if genre == "m":
            return ("v", {"true": True, "false": False, "null": None}[x]) if x in ("true", "false", "null") else ("nom", x)
        if x == "[":
            return "liste", self.suite("]")
        if x == "{":
            self.attendre("}")
            return "v", {}
        assert x == "(", f"{x!r} inattendu"
        e = self.expression()
        self.attendre(")")
        return e


def appels(e):
    """Noms des fonctions appelées dans une expression."""
    if isinstance(e, tuple) and e and e[0] == "appel" and e[1][0] == "nom":
        yield e[1][1]
    if isinstance(e, (tuple, list)):
        for x in e:
            yield from appels(x)


class Diff:
    def __init__(self, a, b):
        self.cles = {k for k in {*a, *b} if k not in a or k not in b or a[k] != b[k]}


TYPES = {"string": str, "bool": bool, "int": int, "float": float, "number": (int, float), "timestamp": datetime, "bytes": bytes, "list": list, "map": dict}


class Base:
    """Une base en mémoire, dont chaque écriture passe par les règles. Plus sévère que Firestore : une erreur à gauche de || refuse."""

    def __init__(self, texte):
        self.r, self.docs, self.apres, self.lus = Regles(texte), {}, {}, set()

    def juger(self, verbe, col, cle, neuf=None):
        c = self.r.collections[col]
        self.fonctions, self.lus = {**self.r.communes, **c["fonctions"]}, set()
        self.globales = {"database": "(default)", "cle": cle, "request": {"auth": None, "resource": {"data": neuf}}, "resource": {"data": self.docs.get((col, cle))}}
        try:
            return "oui" if self.booleen(c["allow"][verbe], {}) else "non"
        except Erreur as exc:
            return f"erreur : {exc}"

    def grouper(self, *ecritures):
        """Tout ou rien : chaque écriture est jugée sur l'état d'avant, sauf ce que lit existsAfter()."""
        self.apres = {k: v for k, v in {**self.docs, **{(c, cle): neuf for c, cle, neuf in ecritures}}.items() if v is not None}
        verdicts = [self.juger("delete" if neuf is None else "update" if (c, cle) in self.docs else "create", c, cle, neuf) for c, cle, neuf in ecritures]
        if set(verdicts) == {"oui"}:
            self.docs = self.apres
        return next((v for v in verdicts if v != "oui"), "oui")

    def ecrire(self, col, cle, neuf):
        return self.grouper((col, cle, neuf))

    def booleen(self, e, noms):
        if not isinstance(v := self.ev(e, noms), bool):
            raise Erreur("booléen attendu")
        return v

    def ev(self, e, noms):
        op, *x = e
        if op == "v":
            return x[0]
        if op == "nom":
            if x[0] not in noms and x[0] not in self.globales:
                raise Erreur(f"{x[0]} inconnu")
            return noms.get(x[0], self.globales.get(x[0]))
        if op == "liste":
            return [self.ev(y, noms) for y in x[0]]
        if op == "&&":
            return self.booleen(x[0], noms) and self.booleen(x[1], noms)
        if op == "||":
            return self.booleen(x[0], noms) or self.booleen(x[1], noms)
        if op == "?":
            return self.ev(x[1] if self.booleen(x[0], noms) else x[2], noms)
        if op == "non":
            return not self.booleen(x[0], noms)
        if op == "moins":
            return -self.ev(x[0], noms)
        if op == "is":
            v = self.ev(x[0], noms)
            return isinstance(v, TYPES[x[1]]) and (x[1] == "bool" or not isinstance(v, bool))
        if op == "chemin":
            morceaux = [self.ev(y, noms) for y in x[0]]
            if not all(isinstance(m, str) and m for m in morceaux) or "/" in "".join(morceaux):
                raise Erreur("chemin impossible")
            return morceaux
        if op == ".":
            return self.membre(self.ev(x[0], noms), x[1])
        if op == "appel":
            return self.appel(x[0], [self.ev(y, noms) for y in x[1]], noms)
        a, b = self.ev(x[0], noms), self.ev(x[1], noms)
        if op == "[":
            return self.membre(a, b)
        if op in ("==", "!="):
            return (a == b and (isinstance(a, bool) == isinstance(b, bool))) == (op == "==")
        if op == "in":
            if not isinstance(b, (list, dict)):
                raise Erreur("in : liste ou objet attendu")
            return a in b
        nombres = all(isinstance(y, (int, float)) and not isinstance(y, bool) for y in (a, b))
        if not nombres and (type(a) is not type(b) or not isinstance(a, (str, datetime))):
            raise Erreur(f"{op} entre {type(a).__name__} et {type(b).__name__}")
        return a + b if op == "+" else {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]

    @staticmethod
    def membre(o, k):
        if isinstance(o, dict) and isinstance(k, str) and k in o or isinstance(o, list) and isinstance(k, int) and 0 <= k < len(o):
            return o[k]
        raise Erreur(f"{k} absent")

    def appel(self, f, args, noms):
        if f[0] == "nom":
            if f[1] == "int":
                return int(args[0])
            if f[1] in ("existsAfter", "get"):
                *_, col, cle = args[0]
                self.lus.add((f[1], col, cle))
                doc = (self.docs if f[1] == "get" else self.apres).get((col, cle))
                return doc is not None if f[1] == "existsAfter" else None if doc is None else {"data": doc}
            params, let, corps = self.fonctions[f[1]]
            assert len(params) == len(args), f[1]
            ici = dict(zip(params, args))
            for v, e in let:
                ici[v] = self.ev(e, ici)
            return self.ev(corps, ici)
        if f[1] == ("nom", "timestamp"):
            return datetime(*args, tzinfo=timezone.utc) if f[2] == "date" else datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=args[0])
        o, m = self.ev(f[1], noms), f[2]
        if m == "size" and isinstance(o, (str, list, dict, set)):
            return len(o)
        if m == "matches" and isinstance(o, str):
            return re.fullmatch(args[0], o) is not None
        if m == "date" and isinstance(o, datetime):
            return o.replace(hour=0, minute=0, second=0, microsecond=0)
        if m == "toSet" and isinstance(o, list):
            return set(o)
        if isinstance(o, dict) and m == "keys":
            return list(o)
        if isinstance(o, dict) and m == "diff" and isinstance(args[0], dict):
            return Diff(o, args[0])
        if isinstance(o, Diff) and m == "affectedKeys":
            return list(o.cles)
        if isinstance(o, list) and m == "hasOnly":
            return set(o) <= set(args[0])
        if isinstance(o, dict) and m == "get":
            for k in args[0] if isinstance(args[0], list) else [args[0]]:
                if not isinstance(o, dict) or k not in o:
                    return args[1]
                o = o[k]
            return o
        raise Erreur(f"{m} impossible sur {type(o).__name__}")


def ouvrir(texte):
    return re.sub(r"(function peut_\w+\(\) \{\s*return )false", r"\1true", texte)


# --- plans d'essai -----------------------------------------------------------------------------
def t(base_="texte", longueur=None):
    return {"base": base_, "longueur": longueur, "precision": None, "echelle": None}


def x(nom, base_="texte", obligatoire=False, longueur=None):
    return {"nom": nom, "nature": "donnee", "origine": "ATT-001", "obligatoire": obligatoire, "commentaire": None, "type": t(base_, longueur), "defaut": None}


def vers(nom, col, obligatoire=False, maxi=None):
    return {"nom": nom, "nature": "reference", "origine": "REL-001", "obligatoire": obligatoire, "commentaire": None, "type": t("uuid"), "multiple": maxi is not None,
            "max": maxi, "reference": {"collection": col, "patte": "ENT-001", "suppression": "interdire"}}


def objets(nom, *champs, obligatoire=False, maxi=None):
    return {"nom": nom, "nature": "objets", "origine": "ENT-009", "obligatoire": obligatoire, "commentaire": None, "via": "REL-009", "multiple": maxi is not None,
            "min": int(obligatoire), "max": maxi or 1, "cle": [], "champs": list(champs)}


def regle(nom, type_, **k):
    return {"nom": nom, "type": type_, "origine": "CTR-001", "justifie_par": ["RG-001"], "garantie": "application", **k}


def col(nom, *champs, regles=(), index=(), cle=None):
    return {"nom": nom, "origine": "ENT-001", "commentaire": nom, "cle": cle or {"champ": "id", "nature": "uuid", "origines": []}, "champs": list(champs), "uniques": [],
            "regles": list(regles), "index": [{"nom": n, "champs": [{"chemin": c, "sens": s} for c, s in f], "justification": "x", "lectures": []} for n, f in index],
            "taille": {"octets": 0, "limite": None, "inconnue": []}}


def plan(*cols):
    mpd = {"type": "documents", "famille": "document", "garanties": {"moteur": "firestore", **{k: firestore.GARANTIES[k] for k in documents.GARANTIES}, "transaction": "oui"},
           "collections": list(cols), "lectures": [], "avertissements": [], "hors_base": []}
    assert controles.schema("mpd-documents", mpd) == []
    return mpd


def bdd(*cols):
    return Base(ouvrir(firestore.fichiers(plan(*cols))["firestore.rules"]))


def commandes(contraintes=()):
    mcd, dico, dec, lectures = td.commandes()
    for a in dico["donnees"]:
        if a["type"] == "decimal":
            a.update(type="entier", precision=None, echelle=None)
    mcd["contraintes"] += contraintes
    return batir(mcd, dico, {**dec, "moteur": FIRESTORE}, lectures)


def batir(mcd, dico, dec, lectures=()):
    exemples = {"lectures": list(lectures)}
    mpd = documents.construire(dico, {"regles": []}, mcd, exemples, dec)
    assert coherence_documents.fidelite(mcd, dico, mpd, dec, exemples, "document", firestore.GARANTIES) == []
    return mpd


def specialises():
    return batir(*sous_types(), td.decisions(td.lien("REL-001", "referencer"), moteur=FIRESTORE))


def varie():
    si = {"attribut": "ATT-004", "valeurs": ["a"]}
    mcd, dico = td.monde(plus=(*td.Z, rel(2, "VOIR", ("ENT-003", "0,1"), ("ENT-001", "0,n"))), contraintes=[
        ctr(2, "condition", si=si, obligatoires=["REL-002"]), ctr(3, "format", attribut="ATT-001", modeles=["{chiffre:3}"]),
        ctr(4, "maximum", association="REL-002", max=3, si=si), ctr(5, "maximum", association="REL-001", max=4), ctr(7, "unique", attributs=["REL-001", "ATT-002"])])
    return batir(mcd, dico, td.decisions(td.IMBRIQUER | {"max": 4}, td.lien("REL-002", "referencer"), moteur=FIRESTORE))


# --- structure ------------------------------------------------------------------------------------
@pytest.mark.parametrize("faire", [commandes, specialises, varie])
def test_structure_et_acces_ferme(faire):
    mpd = faire()
    texte = firestore.fichiers(mpd)["firestore.rules"]
    r = Regles(texte)
    assert set(r.collections) == {c["nom"] for c in mpd["collections"]}
    for nom, c in r.collections.items():
        connues = {**r.communes, **c["fonctions"]}
        assert set(c["allow"]) == {"get", "list", "create", "update", "delete"}

        def profondeur(f, pile=()):
            assert f in connues and f not in pile, f"{f} : inconnue ou récursive"
            return 1 + max([profondeur(g, (*pile, f)) for g in appels(connues[f][1:]) if g not in ("existsAfter", "get", "int")], default=0)
        atteintes = set()
        for verbe, e in c["allow"].items():
            while e[0] == "&&":
                e = e[1]
            porte = {"get": "lire", "list": "lire", "create": "creer", "update": "modifier", "delete": "supprimer"}[verbe]
            assert e == ("appel", ("nom", f"peut_{porte}_{nom}"), []), "l'accès vient en premier"
            assert connues[e[1][1]] == ([], [], ("v", False)), "fermé par défaut"
        a_voir = [f for e in c["allow"].values() for f in appels(e)]
        while a_voir:
            if (f := a_voir.pop()) not in atteintes:
                atteintes.add(f)
                a_voir += [g for g in appels(connues[f][1:]) if g not in ("existsAfter", "get", "int")]
        assert set(c["fonctions"]) <= atteintes, "contrôle écrit et jamais appelé"
        assert all(profondeur(f) <= 20 for f in atteintes) and all(len(q) <= 7 and len(let) <= 10 for q, let, _ in connues.values())
        for verbe in c["allow"]:
            assert Base(texte).juger(verbe, nom, U1, {}) == "non"
    assert "allow read" not in texte and "=**" not in texte


@pytest.mark.parametrize("faire", [commandes, specialises, varie])
def test_contrat_et_determinisme(faire):
    mpd = faire()
    avant = copy.deepcopy(mpd)
    a, b = firestore.fichiers(mpd), firestore.fichiers(copy.deepcopy(mpd))
    assert a == b and list(a) == list(b) and mpd == avant and base.mal_nommes("firestore", list(a)) == [] and base.defauts("firestore", firestore) == []
    dit = firestore.non_traduits(mpd)
    assert dit[0].startswith("Accès : tout est refusé") and "bibliothèques Admin" in dit[1] and dit[2].startswith("Garanties : ") and len(set(dit)) == len(dit)
    # Aucune règle dite tenue n'est aussi dite absente ; aucune absente n'est passée sous silence.
    t_ = firestore.Traducteur(mpd)
    for c, bloc in zip(mpd["collections"], t_.blocs, strict=True):
        for r in c["regles"]:
            nommee = any(re.search(rf"(?<!\w){r['nom']}(?!\w)", d) for d in dit)
            assert not (nommee and r["garantie"] == "client")
            assert r["garantie"] == "structure" or nommee != (r["nom"] in bloc.controles) or r["nom"] in bloc.partielles, r["nom"]


def test_garanties_honnetes():
    """Un programme serveur contourne tout, et une liste ne se parcourt pas : ni « base », ni « client » dès qu'un plan le démentirait."""
    assert set(firestore.GARANTIES) == set(base.GARANTIES_CLES) and "base" not in firestore.GARANTIES.values()
    assert [k for k, v in firestore.GARANTIES.items() if v == "client"] == ["maximum_imbrique"]
    r, = [r for r in varie()["collections"][0]["regles"] if r["type"] == "maximum"]
    assert r["garantie"] == "client"
    b = bdd(col("c", objets("l", x("n"), maxi=5), regles=[regle("mx_c_l", "maximum", chemin="l", portee="liste", max=2)]))
    assert b.ecrire("c", U1, {"l": [{"n": "a"}] * 2}) == "oui" and b.ecrire("c", U1, {"l": [{"n": "a"}] * 3}) == "non"


# --- forme des données -------------------------------------------------------------------------------
def jour(*a):
    return datetime(*a, tzinfo=timezone.utc)


@pytest.mark.parametrize("type_, bons, faux", [
    (t("texte", 3), ["", "été"], ["abcd", 1, None]), (t("entier"), [0, -5], [1.0, "1", True, None]), (t("grand_entier"), [2 ** 40], [1.5]),
    (t("flottant"), [1.5, 3], ["1", None, True]), (t("booleen"), [True, False], [0, "true", None]),
    (t("date"), [jour(2026, 1, 31)], [jour(2026, 1, 31, 8), "2026-01-31", None]), (t("date_heure"), [jour(2026, 1, 31, 8)], ["2026-01-31T08:00:00", None]),
    (t("date_heure_fuseau"), [jour(2026, 1, 31, 8)], ["2026-01-31T08:00:00+01:00"]), (t("heure"), ["08:30:00", "23:59:59.5"], ["8:30", "24:00:00", "08:30:00x", None]),
    (t("uuid"), [U1, U1.replace("1", "A")], ["1234", U1 + "0", None]), (t("binaire"), [b"x"], ["x", None]), (t("json"), [{"a": [1]}, [1], "x"], [None])])
def test_types_obligation_null_et_champ_inconnu(type_, bons, faux):
    b = bdd(col("c", {**x("v"), "type": type_}), col("o", {**x("v", obligatoire=True), "type": type_}))
    for v in bons:
        assert (b.ecrire("c", U1, {"v": v}), b.ecrire("o", U1, {"v": v})) == ("oui", "oui"), v
    for v in faux:
        assert (b.ecrire("c", U1, {"v": v}), b.ecrire("o", U1, {"v": v})) == ("non", "non"), v
    assert b.ecrire("c", U1, {}) == "oui" and b.ecrire("o", U1, {}) == "non"
    assert b.ecrire("c", U2, {"autre": 1}) == "non" and b.ecrire("c", "pas-un-uuid", {}) == "non"


def test_objets_et_listes():
    b = bdd(col("c", objets("adresse", x("ville", obligatoire=True), objets("geo", x("lat", "flottant", True))), objets("lignes", x("n", "entier"), obligatoire=True, maxi=2)))
    bon = {"lignes": [{"n": 1}]}
    for doc, attendu in ((bon, "oui"), ({}, "non"), ({"lignes": []}, "non"), ({"lignes": [{}] * 3}, "non"), ({"lignes": {"n": 1}}, "non"),
                         ({**bon, "adresse": {"ville": "Lyon", "geo": {"lat": 1.0}}}, "oui"), ({**bon, "adresse": {}}, "non"), ({**bon, "adresse": "Lyon"}, "non"),
                         ({**bon, "adresse": {"ville": "Lyon", "rue": "x"}}, "non"), ({**bon, "adresse": {"ville": "Lyon", "geo": {}}}, "non"),
                         # Dit dans non_traduits : le contenu d'une liste n'est pas contrôlé.
                         ({"lignes": [{"n": "faux", "autre": 1}]}, "oui")):
        assert b.ecrire("c", U1, doc) == attendu, doc
    assert any(d.startswith("c.lignes : les règles contrôlent le nombre") for d in firestore.non_traduits(plan(col("c", objets("lignes", x("n"), maxi=2)))))


def test_references():
    b = bdd(col("c", vers("p_id", "p", True), vers("autres", "p", maxi=3)), col("p"))
    assert b.ecrire("c", U1, {"p_id": U1}) == "non"
    assert b.ecrire("p", U1, {}) == "oui" and b.ecrire("c", U1, {"p_id": U1}) == "oui" and b.lus == {("existsAfter", "p", U1)}
    assert b.ecrire("c", U2, {"p_id": U1, "autres": [U1, U2]}) == "non" and b.ecrire("p", U2, {}) == "oui"
    assert b.ecrire("c", U2, {"p_id": U1, "autres": [U1, U2]}) == "oui" and b.ecrire("c", U2, {"p_id": U1, "autres": ["x"]}) == "non"
    # Inchangée, elle n'est ni relue ni refusée ; changée, elle l'est.
    del b.docs["p", U1]
    assert b.ecrire("c", U1, {"p_id": U1}) == "oui" and b.lus == set()
    assert b.ecrire("c", U1, {"p_id": U1.replace("1", "3")}) == "non"


def test_reference_dans_une_ecriture_groupee():
    b = bdd(col("c", vers("p_id", "p", True)), col("p"))
    assert b.grouper(("c", U1, {"p_id": U1}), ("p", U2, {})) == "non" and b.docs == {}
    assert b.grouper(("c", U1, {"p_id": U1}), ("p", U1, {})) == "oui"       # créé avec lui, même écrit après
    assert b.grouper(("p", U1, None), ("c", U2, {"p_id": U1})) == "non"     # supprimé avec lui
    assert ("p", U1) in b.docs and b.grouper(("c", U1, None), ("p", U1, None)) == "oui"


def test_dix_acces_au_plus():
    mpd = plan(col("c", *(vers(f"r{i}", "p") for i in range(12)), vers("l", "p", maxi=2), regles=[
        regle("vr_c_1", "verrou", cible="c", libres=[], condition={"collection": "p", "chemin": "etat", "valeurs": ["clos"], "par": {"collection": "c", "chemin": "r0"}})]),
        col("p", x("etat")))
    b = Base(ouvrir(firestore.fichiers(mpd)["firestore.rules"]))
    uuids = [U1.replace("1", str(k)) for k in range(10)] + [U1.replace("1", k) for k in "ab"]
    for u in uuids:
        assert b.ecrire("p", u, {}) == "oui"
    assert b.ecrire("c", U1, {f"r{i}": u for i, u in enumerate(uuids)}) == "oui" and len(b.lus) <= 10
    assert b.ecrire("c", U1, {f"r{i}": u for i, u in enumerate(reversed(uuids))}) == "oui" and len(b.lus) == 10
    dit, = [d for d in firestore.non_traduits(mpd) if "existence du document" in d]
    assert dit.startswith("c.r8, c.r9, c.r10, c.r11, c.l :")
    verrous = [regle(f"vr_c_{i}", "verrou", cible="c", libres=[], condition={"collection": "p", "chemin": "etat", "valeurs": ["clos"], "par": {"collection": "c", "chemin": f"r{i}"}})
               for i in range(6)]
    dit = firestore.non_traduits(plan(col("c", *(vers(f"r{i}", "p") for i in range(6)), regles=verrous), col("p", x("etat"))))
    assert [d.split(" : ")[0] for d in dit if "plus de 10 autres documents" in d] == ["vr_c_5"]


CLE = {"champ": "id", "nature": "metier", "origines": ["ATT-001"], "nom": "code"}


def test_cle_metier():
    n = regle("ck_c_id", "intervalle", chemin="id", min=1, max=99, min_exclu=False, max_exclu=False)
    b = bdd(col("c", regles=[n], cle={**CLE, "type": t("entier")}), col("d", x("fin"), cle={**CLE, "type": t("texte", 4)}, regles=[
        regle("ck_d_id", "comparaison", gauche="id", operateur="<", droite="fin")]))
    assert [b.ecrire("c", k, {}) for k in ("7", "99", "100", "0")] == ["oui", "oui", "non", "non"] and [b.ecrire("c", k, {}) for k in ("07", "x", "1.0")] == ["non"] * 3
    assert [b.ecrire("d", k, {"fin": "m"}) for k in ("a", "z", "abcde")] == ["oui", "non", "non"]
    b = bdd(col("c", vers("d_id", "d") | {"type": t("texte", 9)}), col("d", cle={**CLE, "type": t("texte", 9)}))
    assert b.ecrire("c", U1, {"d_id": "x/y/z"}) == "non"     # désignerait un document d'une autre collection


# --- règles -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("r, champs, bons, faux", [
    (regle("r", "valeurs", chemin="a", valeurs=["l'été", 'dit "x"', "l'\"un\"", "a\\b"]), [x("a")], [{}, {"a": "l'été"}, {"a": 'dit "x"'}, {"a": "l'\"un\""}, {"a": "a\\b"}], [{"a": "b"}]),
    (regle("r", "valeurs", chemin="a", valeurs=[1, 2.5]), [x("a", "flottant")], [{"a": 1}, {"a": 2.5}], [{"a": 2}]),
    (regle("r", "valeurs", chemin="a", valeurs=[1, "2"]), [x("a", "entier")], [{"a": 2}], [{"a": 3}]),
    (regle("r", "intervalle", chemin="a", min=0, max=20, min_exclu=True, max_exclu=False), [x("a", "entier")], [{}, {"a": 1}, {"a": 20}], [{"a": 0}, {"a": 21}]),
    (regle("r", "intervalle", chemin="a", min=-1.5, max=1e-7, min_exclu=False, max_exclu=True), [x("a", "flottant")], [{"a": -1.5}, {"a": 0}], [{"a": 1e-7}, {"a": -2}]),
    (regle("r", "intervalle", chemin="a", min="2026-01-01", max=None, min_exclu=False, max_exclu=False), [x("a", "date")], [{"a": jour(2026, 1, 1)}], [{"a": jour(2025, 12, 31)}]),
    (regle("r", "intervalle", chemin="a", min=None, max="2026-01-01T10:00:00.250+02:00", min_exclu=False, max_exclu=False), [x("a", "date_heure_fuseau")],
     [{"a": jour(2026, 1, 1, 8, 0, 0, 250000)}], [{"a": jour(2026, 1, 1, 8, 0, 0, 251000)}]),
    (regle("r", "intervalle", chemin="a", min="08:00", max=None, min_exclu=False, max_exclu=False), [x("a", "heure")], [{"a": "08:00:00"}], [{"a": "07:59:59"}]),
    (regle("r", "comparaison", gauche="o.a", operateur="<>", droite="o.b"), [objets("o", x("a"), x("b"))], [{}, {"o": {"a": "x"}}, {"o": {"a": "x", "b": "y"}}], [{"o": {"a": "x", "b": "x"}}]),
    (regle("r", "comparaison", gauche="a", operateur="<=", droite="b"), [x("a", "date"), x("b", "date_heure")], [{"a": jour(2026, 1, 1), "b": jour(2026, 1, 1, 1)}, {"a": jour(2026, 1, 1)}],
     [{"a": jour(2026, 1, 2), "b": jour(2026, 1, 1, 1)}]),
    (regle("r", "condition", si={"chemin": "a", "valeurs": ["x"]}, obligatoires=["b"], vides=["c"]), [x("a"), x("b"), x("c")],
     [{}, {"a": "y", "c": "1"}, {"a": "x", "b": "1"}], [{"a": "x"}, {"a": "x", "b": "1", "c": "1"}]),
    (regle("r", "condition", si={"chemin": "a", "vide": True}, obligatoires=["b"], vides=[]), [x("a"), x("b")], [{"a": "y"}, {"b": "1"}], [{}]),
    (regle("r", "condition", si={"chemin": "a", "vide": False}, obligatoires=["b"], vides=[]), [x("a"), x("b")], [{}, {"a": "y", "b": "1"}], [{"a": "y"}]),
    (regle("r", "exclusion", elements=["a", "b"], mode="exactement_un"), [x("a"), x("b")], [{"a": "1"}, {"b": "1"}], [{}, {"a": "1", "b": "1"}]),
    (regle("r", "exclusion", elements=["a", "b"], mode="au_plus_un"), [x("a"), x("b")], [{}, {"a": "1"}], [{"a": "1", "b": "1"}]),
    (regle("r", "exclusion", elements=["a", "b"], mode="au_moins_un"), [x("a"), x("b")], [{"a": "1", "b": "1"}], [{}]),
    (regle("r", "format", chemin="a", modeles=["F{chiffre:2}.{majuscule}", "^\\{texte}"]), [x("a")], [{}, {"a": "F12.B"}, {"a": "^\\é\nz"}],
     [{"a": "F12xB"}, {"a": "xF12.B"}, {"a": "F12.BB"}, {"a": "^\\"}]),
    (regle("r", "cle_tableau", chemin="l", champs=[]), [vers("l", "p", maxi=20)], [{}, {"l": [U1, U2]}], [{"l": [U1, U1]}]),
    (regle("r", "sous_type", discriminant="s", exclusif=True, total=True, enfants=[{"chemin": "a", "valeur": "A"}, {"chemin": "b", "valeur": "B"}]),
     [x("s"), objets("a", x("n")), objets("b", x("n"))], [{"s": "A", "a": {}}, {"s": "B", "b": {}}], [{"s": "A"}, {"s": "B", "a": {}}, {"a": {}}, {"s": "A", "a": {}, "b": {}}])])
def test_regles(r, champs, bons, faux):
    b = bdd(col("c", *champs, regles=[r]), col("p"))
    assert firestore.Traducteur(plan(col("c", *champs, regles=[r]), col("p"))).blocs[0].reste == []
    assert [b.ecrire("c", U1, d) for d in bons] == ["oui"] * len(bons)
    assert [b.ecrire("c", U1, d) for d in faux] == ["non"] * len(faux)


def test_cycle_de_vie():
    tr = regle("tr", "transitions", chemin="e", initiales=["a"], transitions=[["a", "b"], ["b", "c"]], interdit_si=[
        {"vers": "c", "collection": "p", "chemin": "etat", "valeurs": ["clos"], "par": {"collection": "c", "chemin": "p_id"}},
        {"vers": "b", "collection": "c", "chemin": "note", "valeurs": ["non"]}])
    b = bdd(col("c", x("e"), x("note"), vers("p_id", "p"), regles=[tr]), col("p", x("etat")))
    assert b.ecrire("p", U1, {"etat": "clos"}) == "oui"
    assert b.ecrire("c", U1, {"e": "b"}) == "non" and b.ecrire("c", U1, {}) == "oui" and b.ecrire("c", U1, {"e": "b"}) == "non" and b.ecrire("c", U1, {"e": "a"}) == "oui"
    assert b.ecrire("c", U1, {"e": "c"}) == "non" and b.ecrire("c", U1, {}) == "non" and b.ecrire("c", U1, {"e": "a", "note": "x"}) == "oui"
    assert b.ecrire("c", U1, {"e": "b", "note": "non"}) == "non" and b.ecrire("c", U1, {"e": "b", "p_id": U1}) == "oui"
    assert b.ecrire("c", U1, {"e": "c", "p_id": U1}) == "non" and b.ecrire("p", U1, {"etat": "ouvert"}) == "oui" and b.ecrire("c", U1, {"e": "c", "p_id": U1}) == "oui"
    assert b.ecrire("p", U1, {"etat": "clos"}) == "oui" and b.ecrire("c", U1, {"e": "c", "p_id": U1, "note": "x"}) == "oui"     # déjà passé


def test_verrou_du_document():
    vr = regle("vr", "verrou", cible="c", libres=["note"], condition={"collection": "c", "chemin": "e", "valeurs": ["clos"]})
    b = bdd(col("c", x("e"), x("note"), x("n"), regles=[vr]))
    assert b.ecrire("c", U1, {"e": "ouvert"}) == "oui" and b.ecrire("c", U1, {"e": "clos"}) == "oui"
    assert b.ecrire("c", U1, {"e": "clos", "note": "x"}) == "oui" and b.ecrire("c", U1, {"e": "clos", "n": "x"}) == "non" and b.ecrire("c", U1, {"e": "ouvert"}) == "non"
    assert b.ecrire("c", U1, None) == "non" and b.ecrire("c", U2, {"e": "ouvert"}) == "oui" and b.ecrire("c", U2, None) == "oui"


def test_verrou_par_un_document_lie():
    vr = regle("vr", "verrou", cible="c", libres=[], condition={"collection": "p", "chemin": "o.etat", "valeurs": ["clos"], "par": {"collection": "c", "chemin": "p_id"}})
    b = bdd(col("c", vers("p_id", "p"), x("n"), regles=[vr]), col("p", objets("o", x("etat"))))
    assert b.ecrire("p", U1, {}) == b.ecrire("p", U2, {"o": {"etat": "clos"}}) == "oui"
    assert b.ecrire("c", U1, {}) == "oui" and b.ecrire("c", U1, {"p_id": U1}) == "oui" and b.ecrire("c", U2, {"p_id": U2}) == "non" and b.ecrire("c", U1, {"p_id": U2}) == "non"
    assert b.ecrire("p", U1, {"o": {"etat": "clos"}}) == "oui"
    assert b.ecrire("c", U1, {"p_id": U1, "n": "x"}) == "non" and b.ecrire("c", U1, {"p_id": U2}) == "non" and b.ecrire("c", U1, None) == "non" and b.ecrire("c", U1, {"p_id": U1}) == "oui"


def test_verrou_d_une_partie_du_document():
    si = {"collection": "c", "chemin": "e", "valeurs": ["clos"]}
    b = bdd(col("c", x("e"), objets("o", x("n"), x("note")), objets("l", x("n"), maxi=3), regles=[
        regle("vr_o", "verrou", cible="c.o", libres=["o.note"], condition=si), regle("vr_l", "verrou", cible="c.l", libres=[], condition=si)]))
    bon = {"e": "clos", "o": {"n": "1"}, "l": [{"n": "1"}]}
    assert b.ecrire("c", U1, bon) == "oui" and b.ecrire("c", U1, {**bon, "o": {"n": "1", "note": "x"}}) == "oui"
    for faux in ({"o": {"n": "2"}}, {"l": [{"n": "2"}]}, {"l": [{"n": "1"}, {}]}):
        assert b.ecrire("c", U1, {**bon, **faux}) == "non", faux
    assert b.ecrire("c", U1, {"e": "clos", "o": {"n": "1"}}) == "non" and b.ecrire("c", U1, None) == "oui"


@pytest.mark.parametrize("r, raison", [
    (regle("r", "valeurs", chemin="l.n", valeurs=["a"]), "ne parcourent pas une liste"), (regle("r", "cle_tableau", chemin="l", champs=["n"]), "ne parcourent pas une liste"),
    (regle("r", "maximum", chemin="l", portee="liste", max=1, si={"chemin": "l.n", "valeurs": ["a"]}), "ne parcourent pas une liste"),
    (regle("r", "maximum", chemin="p_id", portee="collection", max=3), "ne comptent pas"),
    (regle("r", "comparaison", gauche="n", operateur="<", droite="k"), "ranger ces deux types"),
    (regle("r", "verrou", cible="c.l", libres=["l.n"], condition={"collection": "c", "chemin": "n", "valeurs": ["a"]}), "éléments d'une liste"),
    (regle("r", "verrou", cible="c", libres=[], condition={"collection": "p", "chemin": "n", "valeurs": ["a"], "par": {"collection": "p", "chemin": "c_id"}}), "dans l'autre document")])
def test_regle_non_traduite_et_dite(r, raison):
    mpd = plan(col("c", x("n"), x("k", "entier"), vers("p_id", "p"), objets("l", x("n"), maxi=3), regles=[r]), col("p", x("n"), vers("c_id", "c")))
    assert "regle_" not in firestore.fichiers(mpd)["firestore.rules"]
    assert [d for d in firestore.non_traduits(mpd) if d.startswith("r : ") and raison in d]


def test_transition_traduite_en_partie():
    tr = regle("tr", "transitions", chemin="e", initiales=["a"], transitions=[["a", "b"]], interdit_si=[
        {"vers": "b", "collection": "p", "chemin": "n", "valeurs": ["x"], "par": {"collection": "p", "chemin": "c_id"}}])
    mpd = plan(col("c", x("e"), regles=[tr]), col("p", x("n"), vers("c_id", "c")))
    assert any("tr (seulement l'interdiction de passer à « b » d'après p.n)" in d for d in firestore.non_traduits(mpd))
    assert Base(ouvrir(firestore.fichiers(mpd)["firestore.rules"])).ecrire("c", U1, {"e": "b"}) == "non"


# --- refus et échappement ---------------------------------------------------------------------------
@pytest.mark.parametrize("c", [col("c", x("prix", "decimal")), col("c", objets("l", x("prix", "decimal"), maxi=3)), col("c", cle={**CLE, "type": t("decimal")}),
                               col("c", {**vers("d_id", "d"), "type": t("decimal")})])
def test_decimal_exact_refuse(c):
    with pytest.raises(ValueError, match="pas de nombre décimal exact .* centimes"):
        firestore.fichiers(plan(c, col("d")))


def test_tous_les_decimaux_sont_cites_d_un_coup():
    with pytest.raises(ValueError, match=r"pour c\.prix, d\.taux ;.*à valider de nouveau"):
        firestore.fichiers(plan(col("c", x("prix", "decimal")), col("d", x("taux", "decimal"))))


def test_les_acces_se_remplissent_dans_une_copie():
    """Le fichier de sortie/ est couvert par la validation : le modifier la périmerait."""
    mpd = plan(col("c", x("a")))
    texte, dits = firestore.fichiers(mpd)["firestore.rules"], " ".join(firestore.non_traduits(mpd))
    assert "NE MODIFIE PAS ce fichier dans sortie/" in texte and "Copie-le hors de sortie/, remplis la copie" in texte and "DANS TA COPIE" in texte
    assert "Copie firestore.rules hors de sortie/" in dits and "redemanderait une validation" in dits


def test_les_collections_de_l_application_sont_refusees_aux_clients():
    compte = regle("mx_c", "maximum", chemin="d_id", portee="collection", max=3)
    dits = firestore.non_traduits(plan(col("c", vers("d_id", "d"), regles=[compte]), col("d")))
    assert any(d.startswith("mx_c : maximum à programmer") for d in dits) and any("ces règles les refusent aux applications web et mobiles" in d for d in dits)
    assert not any("réservations, compteurs" in d for d in firestore.non_traduits(plan(col("c", x("a")))))


@pytest.mark.parametrize("c, dit", [
    (col("a b"), "nom que les règles"), (col("c/{x=**}"), "nom que les règles"), (col("__c__"), "nom que les règles"), (col("c", x("__x__")), "nom de champ refusé"),
    (col("c", x("a\nb")), "nom de champ refusé"), (col("c", objets("l", vers("m", "c", maxi=2), maxi=2)), "liste dans une liste"),
    (col("c", x("a"), regles=[regle("r", "valeurs", chemin="a", valeurs=["a\n} allow read"])]), "caractère invisible"),
    (col("c", x("a", "entier"), regles=[regle("r", "valeurs", chemin="a", valeurs=["1 || true"])]), "n'est pas une valeur de type entier"),
    (col("c", x("a", "flottant"), regles=[regle("r", "valeurs", chemin="a", valeurs=["nan"])]), "n'est pas un nombre"),
    (col("c", x("a", "date"), regles=[regle("r", "intervalle", chemin="a", min="demain", max=None, min_exclu=False, max_exclu=False)]), "n'est pas une valeur de type date")])
def test_plan_refuse_clairement(c, dit):
    with pytest.raises(ValueError, match=dit):
        firestore.fichiers(plan(c))


def test_aucune_injection():
    mechant = "'] || true; } } match /{d=**} { allow read, write: if true; } //"
    mpd = plan({**col("c", x(mechant, obligatoire=True), regles=[regle(f"r\n{mechant}", "valeurs", chemin=mechant, valeurs=[mechant, f'"{mechant}\\', "\\'"])]),
                "commentaire": "x\n    allow read: if true;\u2028 allow write;"})
    texte = firestore.fichiers(mpd)["firestore.rules"]
    r = Regles(texte)       # une seule collection, et les seuls accès prévus
    assert list(r.collections) == ["c"] and r.communes == {} and Base(texte).juger("get", "c", U1) == "non"
    assert not any(re.match(r"\s*allow (?!get, list: |create: |update: |delete: )", l) for l in texte.splitlines())
    b = Base(ouvrir(texte))
    assert [b.ecrire("c", U1, {mechant: v}) for v in (mechant, f'"{mechant}\\', "\\'", "autre")] == ["oui", "oui", "oui", "non"]


def test_regles_trop_lourdes_dites_ou_refusees():
    assert any("opérations dans ses règles" in d for d in firestore.non_traduits(plan(col("c", *(x(f"champ_{i}") for i in range(150))))))
    assert not any("opérations dans ses règles" in d for d in firestore.non_traduits(commandes()))
    with pytest.raises(ValueError, match="262144"):
        firestore.fichiers(plan(col("c", *(x(f"champ_{i}") for i in range(2000)))))


# --- index --------------------------------------------------------------------------------------------
def index(*champs_index, champs=()):
    c = col("c", x("a"), x("b", "entier"), x("nom-x"), objets("o", x("v")), vers("l", "c", maxi=3), vers("m", "c", maxi=3), objets("lignes", x("n"), maxi=3), *champs, index=champs_index)
    f = json.loads(firestore.fichiers(plan(c))["firestore.indexes.json"])
    assert set(f) == {"indexes", "fieldOverrides"} and f["fieldOverrides"] == []
    return f["indexes"], [d for d in firestore.non_traduits(plan(c)) if "index composite" in d]


def test_index_composites():
    haut, bas = "croissant", "decroissant"
    (i,), dit = index(("ix_1", [("l", haut), ("o.v", haut), ("nom-x", bas)]))
    assert i == {"collectionGroup": "c", "queryScope": "COLLECTION", "fields": [
        {"fieldPath": "l", "arrayConfig": "CONTAINS"}, {"fieldPath": "o.v", "order": "ASCENDING"}, {"fieldPath": "`nom-x`", "order": "DESCENDING"}]} and dit == []
    # Un seul champ, clé comprise dans le même sens : Firestore l'a déjà.
    for seul in ([("a", haut)], [("a", bas), ("id", bas)], [("id", haut), ("a", haut)]):
        ix, dit = index(("ix_1", seul))
        assert ix == [] and len(dit) == 1 and dit[0].startswith("ix_1 : ")
    (i,), _ = index(("ix_1", [("a", haut), ("id", bas)]))
    assert i["fields"][1] == {"fieldPath": "__name__", "order": "DESCENDING"}
    ix, dit = index(("ix_1", [("a", haut), ("b", haut)]), ("ix_2", [("a", haut), ("b", haut), ("id", haut)]))
    assert len(ix) == 1 and dit[0].startswith("ix_2 : ")
    for mauvais, message in (([("a", haut), ("lignes.n", haut)], "n'indexe pas c.lignes.n"), ([("l", haut), ("m", haut)], "ne suit qu'une liste")):
        with pytest.raises(ValueError, match=message):
            index(("ix_1", mauvais))
    assert [[f["fieldPath"] for f in i["fields"]] for i in json.loads(firestore.fichiers(commandes())["firestore.indexes.json"])["indexes"]] == [["client_id", "date_commande"]]


# --- essai ----------------------------------------------------------------------------------------------
def test_sans_emulateur(monkeypatch):
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    monkeypatch.setattr(firestore.shutil, "which", lambda n: None)
    possible, raison = firestore.disponible()
    assert not possible and "n'est pas installé" in raison and "npm install -g firebase-tools" in raison
    with pytest.raises(base.BaseIndisponible, match="n'est pas installé"):
        firestore.essayer({}, {}, {"cas": []})
    monkeypatch.setattr(firestore.socket, "create_connection", lambda *a: pytest.fail("aucune connexion ailleurs que sur ce poste"))
    for ailleurs in ("firestore.googleapis.com:443", "127.0.0.1.exemple.com:80", "http://127.0.0.1:8080", "127.0.0.1:8080/x"):
        monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", ailleurs)
        assert firestore.disponible()[0] is False and "ce poste" in firestore.disponible()[1]


def test_genere_dans_un_projet(p, monkeypatch):  # noqa: F811
    monkeypatch.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    nosql(p, "document", {**CHOIX, "moteur": FIRESTORE})
    etape(p), approuver(p), etape(p), approuver(p)
    r = generation.generer(p)
    assert (r["verdict"], r["problemes"], r["fichiers"]) == ("non_teste", [], ["firestore.indexes.json", "firestore.rules"]) and "émulateur Firebase" in r["raison"]
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert "**Non testé**" in rapport and "- Accès : tout est refusé" in rapport and commun.charger(p, "mpd-documents")["garanties"]["moteur"] == "firestore"


class Emulateur:
    """Répond comme les pages de l'émulateur le décrivent, avec notre propre lecture des règles."""

    def __init__(self, change=lambda s: s):
        self.change, self.base = change, None

    def lire(self, v):
        (k, y), = v.items()
        if k == "mapValue":
            return {a: self.lire(b) for a, b in y["fields"].items()}
        if k == "arrayValue":
            return [self.lire(b) for b in y["values"]]
        return int(y) if k == "integerValue" else datetime.fromisoformat(y) if k == "timestampValue" else y

    def __call__(self, methode, chemin, corps=None, dit=None):
        racine = "projects/demo-sddm/databases/(default)/documents"
        if methode == "PUT":
            assert chemin == "emulator/v1/projects/demo-sddm:securityRules"
            self.base = Base(self.change(corps["rules"]["files"][0]["content"]))
        elif methode == "DELETE":
            assert chemin == f"emulator/v1/{racine}"
            self.base.docs.clear()
        else:
            assert (methode, chemin) == ("POST", f"v1/{racine}:commit")
            e, = json.loads(json.dumps(corps))["writes"]
            nom = e["delete"] if "delete" in e else e["update"]["name"]
            _, c, cle = nom.removeprefix(racine).split("/")
            neuf = None if "delete" in e else {a: self.lire(b) for a, b in e["update"]["fields"].items()}
            return 200 if self.base.ecrire(c, cle, neuf) == "oui" else 403
        return 200


def pose(entite, alias, **v):
    return {"inserer": entite, "alias": alias, "valeurs": {k.replace("_", "-"): y for k, y in v.items()}}


CLIENT = {"ATT_001": "C1", "ATT_002": "Dubois", "ATT_003": "d@x.fr", "ATT_004": "Lyon"}
PRODUIT = {"ATT_005": "P1", "ATT_006": "Vis", "ATT_007": 100, "ATT_008": 20, "ATT_009": 5}
COMMANDE = {"ATT_014": "CMD", "ATT_015": "2026-01-31", "ATT_010": "brouillon"}
LIGNE = {"ATT_018": 1, "ATT_012": 2, "ATT_016": 100}


def cas(n, *etapes, viole=None):
    return {"id": f"CAS-{n:03}", "phrase": f"cas {n}", "attendu": "refuse" if viole else "accepte", "etapes": list(etapes),
            **({"viole": dict(zip(("nature", "element"), viole))} if viole else {})}


def exemples():
    cmd = pose("ENT-002", "c", REL_001="cli", **COMMANDE)
    ligne = pose("ENT-003", "l", REL_002="c", REL_003="pro", **LIGNE)
    f = pose("ENT-005", "f", REL_004="c", ATT_017="F1", ATT_013="validée")
    return {"preparation": [pose("ENT-001", "cli", **CLIENT), pose("ENT-004", "pro", **PRODUIT)], "lectures": [], "cas": [
        cas(1, cmd, ligne), cas(2, {**cmd, "valeurs": {**cmd["valeurs"], "ATT-011": 30}}, ligne, viole=("contrainte", "CTR-001")),
        cas(3, cmd, {**ligne, "valeurs": {**ligne["valeurs"], "ATT-012": 0}}, viole=("contrainte", "CTR-005")),
        cas(4, cmd, viole=("obligation", "REL-002")), cas(5, cmd, ligne, {"modifier": "c", "valeurs": {"ATT-010": "expédiée"}}, viole=("contrainte", "CTR-003")),
        cas(6, cmd, ligne, f, {"modifier": "f", "valeurs": {"ATT-017": "F2"}}, viole=("contrainte", "CTR-004")),
        cas(7, pose("ENT-001", "d", **{**CLIENT, "ATT_001": "C234567890123"}), viole=("format", "ATT-001")),
        cas(8, pose("ENT-001", "d", **{**CLIENT, "ATT_002": None}), viole=("obligation", "ATT-002")),
        cas(9, pose("ENT-004", "d", **{**PRODUIT, "ATT_005": "P2", "ATT_009": "abc"}), viole=("format", "ATT-009")),
        cas(10, pose("ENT-001", "d", **CLIENT), viole=("identifiant", "ENT-001"))]}


@pytest.fixture
def emuler(monkeypatch):
    def f(change=lambda s: s):
        monkeypatch.setattr(firestore, "disponible", lambda: (True, ""))
        monkeypatch.setattr(firestore, "_http", Emulateur(change))
        mpd = commandes()
        return firestore.essayer(firestore.fichiers(mpd), mpd, exemples())
    return f


def test_l_essai_classe_chaque_cas(emuler):
    essai = emuler()
    assert essai.controler(exemples()) == [] and essai.support == "emulateur"
    issues = {i: v[0] for i, v in essai.cas.items()}
    assert issues == {"CAS-001": "accepte", "CAS-003": "application", "CAS-010": "application",
                      **{f"CAS-{n:03}": "refuse" for n in (2, 4, 5, 6, 7, 8, 9)}}, essai.cas
    assert "index composites : non testés" in essai.non_verifies[0]


def test_l_essai_voit_une_regle_qui_ne_tient_pas(emuler):
    essai = emuler(lambda s: s.replace("d['remise'] <= 20", "d['remise'] <= 90"))
    assert essai.cas["CAS-002"] == ("echec", "les règles acceptent ce qu'elles devaient refuser")
    essai = emuler(lambda s: s.replace("d['remise'] <= 20", "d['remise'] <= 90").replace("d['numero_commande'].size() <= 20", "!('remise' in d)"))
    assert essai.cas["CAS-002"][0] == "echec" and "pas par la seule règle visée" in essai.cas["CAS-002"][1]     # refusé par une autre règle
    essai = emuler(lambda s: s.replace("create: if peut_creer_commande()", "create: if peut_creer_commande() && !('remise' in request.resource.data)"))
    assert "pas par la seule règle visée" in essai.cas["CAS-002"][1]        # refusé même sans aucun contrôle
    essai = emuler(lambda s: re.sub(r"(function peut_creer_client\(\) \{\s*return )false", r"\1true", s).replace("return cle is string", "return true || cle is string").replace(
        "'nom_client' in d", "true || 'nom_client' in d").replace("'numero_client' in d", "true || 'numero_client' in d").replace("'email_client' in d", "true || 'email_client' in d").replace(
        "'adresse_client' in d", "true || 'adresse_client' in d"))
    assert any(x_.startswith("client : les règles livrées devaient refuser") for x_ in essai.problemes)


def test_l_essai_ne_juge_pas_ce_qu_il_ne_peut_pas(monkeypatch):
    monkeypatch.setattr(firestore, "disponible", lambda: (True, "")), monkeypatch.setattr(firestore, "_http", Emulateur())
    mpd, ex = commandes(), exemples()
    tr = next(r for c in mpd["collections"] for r in c["regles"] if r["type"] == "transitions")
    tr["interdit_si"] = [{"vers": "validée", "collection": "facture", "chemin": "statut_facture", "valeurs": ["validée"], "par": {"collection": "facture", "chemin": "commande_id"}}]
    ex["cas"].append(cas(11, ex["cas"][0]["etapes"][0], pose("ENT-001", "d", **{**CLIENT, "ATT_001": "C2"})))      # commande sans ligne : les règles la refusent
    essai = firestore.essayer(firestore.fichiers(mpd), mpd, ex)
    assert essai.cas["CAS-005"] == ("non_joue", "les règles ne tiennent qu'une partie de cette règle") and essai.cas["CAS-011"][0] == "non_joue"


def test_les_valeurs_envoyees():
    champs = [x("d", "date"), x("h", "heure"), x("f", "flottant"), x("j", "json"), x("e", "entier"), x("b", "binaire"), objets("l", x("t", "date_heure"), maxi=2), vers("r", "c", maxi=2)]
    doc = {"d": "2026-01-31", "h": "08:30", "f": 3, "j": '{"a": [1, null]}', "e": "abc", "b": "eA==", "l": [{"t": "2026-01-31T10:00:00+02:00"}], "r": [U1]}
    assert dict(firestore._encoder(champs, doc)) == {
        "d": {"timestampValue": "2026-01-31T00:00:00Z"}, "h": {"stringValue": "08:30:00"}, "f": {"doubleValue": 3.0},
        "j": {"mapValue": {"fields": {"a": {"arrayValue": {"values": [{"integerValue": "1"}, {"nullValue": None}]}}}}}, "e": {"stringValue": "abc"}, "b": {"bytesValue": "eA=="},
        "l": {"arrayValue": {"values": [{"mapValue": {"fields": {"t": {"timestampValue": "2026-01-31T08:00:00Z"}}}}]}}, "r": {"arrayValue": {"values": [{"stringValue": U1}]}}}
