"""Plan des documents -> index composites et règles de sécurité Firestore.

    firestore.indexes.json   index composites, au format de la CLI Firebase
    firestore.rules          contrôle de la forme des données ; l'accès reste FERMÉ, à ouvrir par l'utilisateur

Le plan ne dit pas qui a le droit de lire ou d'écrire : chaque collection a ses fonctions `peut_…`, qui répondent non. Les contrôles sont à part, et
restent en place quand l'accès s'ouvre. Pages relues le 29/12/2026 ; FB = https://firebase.google.com/docs, GC = https://docs.cloud.google.com/firestore/docs

Choix, faute d'une réponse dans le plan : `date`, `date_heure` et `date_heure_fuseau` sont des horodatages (une date : à minuit UTC), `heure` un texte
HH:MM:SS ; une clé, donc une référence, est toujours un texte, car elle est dans le nom du document (FB/rules/rules-language : `{cle}` y est un texte).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import socket
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Any

from moteur import cas_documents
from moteur.dialectes import local
from moteur.dialectes.base import CLASSES, jetons
from moteur.dialectes_documents.base import GARANTIES_CLES, BaseIndisponible, Essai
from moteur.documents import parcourir

# FB/firestore/security/rules-conditions : les bibliothèques serveur contournent toutes les règles. Rien n'est donc « base ».
# FB/firestore/security/rules-fields : aucun moyen de contrôler tous les éléments d'une liste. Une clé de cette table vaut pour tout le plan : « client »
# serait faux dès qu'un champ ou une règle est dans une liste. Seul le nombre d'éléments se contrôle toujours (une liste dans une liste est refusée).
# FB/firestore/manage-data/transactions : tout ou rien.
GARANTIES = {**dict.fromkeys(GARANTIES_CLES, "application"), "maximum_imbrique": "client", "transaction": "oui"}

# FB/firestore/quotas, « Security rules » : lectures d'autres documents par écriture, expressions évaluées par requête, taille du fichier envoyé.
# La page compte exists(), get() et getAfter() sans nommer existsAfter() ; comme il équivaut à « getAfter() != null », il est compté aussi, par prudence.
ACCES, EXPRESSIONS, SOURCE = 10, 1000, 256 * 1024
UUID = "[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
HEURE = "([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]([.][0-9]{1,6})?"
CLES = {"uuid": UUID, "entier": "0|-?[1-9][0-9]{0,18}", "grand_entier": "0|-?[1-9][0-9]{0,18}", "date": "[0-9]{4}-[0-9]{2}-[0-9]{2}", "booleen": "true|false"}
ENTIERS, INSTANTS = ("entier", "grand_entier"), ("date", "date_heure", "date_heure_fuseau")
FAMILLES = {**dict.fromkeys((*ENTIERS, "flottant"), "nombre"), **dict.fromkeys(INSTANTS, "instant"), "booleen": "booleen",
            **dict.fromkeys(("texte", "uuid", "heure", "natif"), "texte")}
OPERATEURS = {"=": "==", "<>": "!="}
REPETITIONS = 1000      # https://github.com/google/re2/wiki/Syntax


# --- écrire sans rien laisser s'échapper ----------------------------------------------------
def _texte(v: Any) -> str:
    """Littéral de texte. La documentation ne décrit pas l'échappement d'un guillemet : on change de délimiteur, ou on colle deux morceaux."""
    s = str(v)
    if invisibles := [c for c in s if not c.isprintable()]:
        raise ValueError(f"« {' '.join(s.split())} » contient un caractère invisible (U+{ord(invisibles[0]):04X}), que les règles Firestore ne savent pas "
                         "écrire de façon sûre ; corrige cette valeur dans le modèle")
    s = s.replace("\\", "\\\\")
    if "'" not in s:
        return f"'{s}'"
    return f'"{s}"' if '"' not in s else "(" + ' + "\'" + '.join(f"'{x}'" for x in s.split("'")) + ")"


def _commentaire(v: Any) -> str:
    """Une seule ligne : un retour à la ligne ferait sortir la suite du commentaire."""
    return "".join(c for c in " ".join(str(v).split()) if c.isprintable())


def _nombre(v: Any, ici: str) -> str:
    try:
        n = float(v)
    except ValueError:
        n = math.nan
    if not math.isfinite(n):
        raise ValueError(f"{ici} : {v} n'est pas un nombre que Firestore sait comparer")
    s = format(Decimal(repr(n)), "f")
    return s if "." in s else f"{s}.0"


def _litteral(v: Any, base: str, ici: str) -> str:
    """Valeur du plan, dans le langage des règles. FB/reference/rules/rules.timestamp_ : date(année, mois, jour), value(millisecondes)."""
    try:
        if base in ENTIERS:
            d = Decimal(str(v))
            if d != d.to_integral_value() or not -2 ** 63 <= d < 2 ** 63:
                raise ValueError
            return str(int(d))
        if base == "flottant":
            return _nombre(v, ici)
        if base == "booleen":
            return {"true": "true", "vrai": "true", "false": "false", "faux": "false"}[str(v).lower()]
        if base == "date":
            j = date.fromisoformat(str(v))
            return f"timestamp.date({j.year}, {j.month}, {j.day})"
        if base in INSTANTS:
            t = _instant(v)
            if t.microsecond % 1000:
                raise ValueError
            ecart = t - datetime(1970, 1, 1, tzinfo=timezone.utc)
            return f"timestamp.value({(ecart.days * 86400 + ecart.seconds) * 1000 + ecart.microseconds // 1000})"
        return _texte(_heure(v) if base == "heure" else v)
    except (ArithmeticError, KeyError, TypeError) as exc:
        raise ValueError(f"{ici} : « {_commentaire(v)} » n'est pas une valeur de type {base}") from exc
    except ValueError as exc:
        raise ValueError(str(exc) if base not in (*ENTIERS, *INSTANTS, "heure") else f"{ici} : « {_commentaire(v)} » n'est pas une valeur de type {base} que "
                         "les règles Firestore savent écrire") from exc


def _instant(v: Any) -> datetime:
    t = datetime.fromisoformat(str(v))
    return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)


def _heure(v: Any) -> str:
    return time.fromisoformat(str(v)).isoformat()


def _regex(modele: str) -> str | None:
    """FB/reference/rules/rules.String : `matches` porte sur le texte entier, syntaxe RE2. Un signe spécial s'écrit [.] : aucune barre inverse, sauf
    pour ^ et elle-même."""
    out = ""
    for genre, x in jetons(modele):
        if not genre:
            out += "\\" + x if x in "\\^" else f"[{x}]" if x in ".[]()*+?|${}" else x
        elif genre == "texte":
            out += ".+"
        elif x > REPETITIONS:
            return None
        else:
            out += CLASSES[genre] + (f"{{{x}}}" if x > 1 else "")
    return out


# --- fonctions des règles -----------------------------------------------------------------
@dataclass
class Fonction:
    nom: str
    parametres: str
    termes: list[str]
    variable: str = ""      # « doc = … », avant le résultat

    def lignes(self, marge: str = "      ") -> list[str]:
        suite = [f"{marge}  let {self.variable};"] if self.variable else []
        termes = self.termes or ["true"]
        return [f"{marge}function {self.nom}({self.parametres}) {{", *suite, f"{marge}  return " + f"\n{marge}    && ".join(termes) + ";", f"{marge}}}"]


@dataclass
class Bloc:
    """Les règles d'une collection. `d` : l'objet tel qu'il sera ; `a` : tel qu'il était, vide à la création."""
    col: dict
    fonctions: list[Fonction] = field(default_factory=list)
    controles: dict[str, list[str]] = field(default_factory=dict)       # nom de règle, ou « champ:chemin », « lien:chemin » -> fonctions
    creer: list[str] = field(default_factory=list)
    modifier: list[str] = field(default_factory=list)
    supprimer: list[str] = field(default_factory=list)
    reste: list[tuple[str, str]] = field(default_factory=list)          # (raison, règle) que les règles Firestore ne posent pas
    partielles: set[str] = field(default_factory=set)
    sans_lien: list[str] = field(default_factory=list)
    acces: int = 0


class Impossible(Exception):
    """Ce que les règles Firestore ne savent pas dire de cette règle du plan."""


class Traducteur:
    def __init__(self, mpd: dict) -> None:
        self.cols = {c["nom"]: c for c in mpd["collections"]}
        self.champs = {n: dict(parcourir(c["champs"])) for n, c in self.cols.items()}
        self.noms: set[str] = set()
        self.lues: dict[str, str] = {}          # collection -> fonction qui lit un document
        self.existent: dict[str, str] = {}      # collection -> fonction qui dit s'il existe
        if decimaux := [f"{n}.{p}" for n, c in self.cols.items() for p, t in self._types(n, c).items() if t["base"] == "decimal"]:
            raise ValueError(f"pas de nombre décimal exact pour {', '.join(decimaux)} ; dans le dictionnaire, choisis un entier dans la plus petite unité "
                             "(des centimes), ou un flottant si une valeur approchée suffit. Le dictionnaire, puis le modèle et les cas, seront à valider de nouveau")
        for n, c in self.cols.items():
            self._controler(n, c)
        self.blocs = [self._bloc(c) for c in self.cols.values()]

    # --- ce que Firestore ne peut pas garder : FB/firestore/manage-data/data-types, pas de décimal exact ---
    def _types(self, n: str, c: dict) -> dict[str, dict]:
        return {"id": c["cle"].get("type") or {"base": c["cle"]["nature"]}, **{p: x["type"] for p, x in self.champs[n].items() if "type" in x}}

    def _controler(self, n: str, c: dict) -> None:
        """FB/firestore/quotas : identifiants de collection et noms de champ."""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", n) or re.fullmatch("__.*__", n):
            raise ValueError(f"collection « {_commentaire(n)} » : nom que les règles Firestore ne savent pas écrire ; lettres sans accent, chiffres et _ seulement")
        for p, x in self.champs[n].items():
            if re.fullmatch("(?s)__.*__", x["nom"]) or not x["nom"].isprintable():
                raise ValueError(f"{n}.{_commentaire(p)} : nom de champ refusé par Firestore (forme __x__, ou caractère invisible) ; renomme la donnée")
            if x.get("multiple") and self._listes(n, p)[:-1]:
                raise ValueError(f"{n}.{p} : une liste dans une liste ne se contrôle pas avec Firestore ; référence l'une des deux")

    def _listes(self, n: str, chemin: str) -> list[str]:
        """Listes traversées pour lire ce champ, lui-même compris."""
        return [p for p, x in self.champs[n].items() if x.get("multiple") and (chemin == p or chemin.startswith(f"{p}."))]

    # --- noms, valeurs et présence ---
    def nom(self, *parties: str) -> str:
        base = n = re.sub(r"\W", "_", "_".join(p for p in parties if p), flags=re.ASCII)
        i = 2
        while n in self.noms:
            n, i = f"{base}_{i}", i + 1
        self.noms.add(n)
        return n

    def base(self, n: str, chemin: str) -> str:
        """Type d'un champ dans les règles ; la clé et les références sont des textes."""
        if chemin == "id":
            t = self.cols[n]["cle"].get("type") or {"base": self.cols[n]["cle"]["nature"]}
            return t["base"]
        x = self.champs[n].get(chemin)
        if x is None:
            raise Impossible(f"{chemin} est introuvable")
        return "texte" if x["nature"] == "reference" and not x["multiple"] else x["type"]["base"] if "type" in x and not x.get("multiple") else "liste ou objet"

    @staticmethod
    def rempli(chemin: str, objet: str = "d") -> str:
        return "true" if chemin == "id" else f"{_texte(chemin.rpartition('.')[2])} in {objet}"

    def valeur(self, n: str, chemin: str, objet: str = "d") -> tuple[str, str]:
        """(expression, type). FB/reference/rules/rules.Integer : int() lit un texte."""
        base = self.base(n, chemin)
        if chemin == "id":
            if base in ENTIERS:
                return "int(cle)", base
            if base not in ("texte", "uuid", "natif", "date"):
                raise Impossible(f"la clé, de type {base}, est un texte dans Firestore")
            return "cle", "texte"
        return f"{objet}[{_texte(chemin.rpartition('.')[2])}]", base

    @staticmethod
    def lire(objet: str, chemin: str, defaut: str = "null") -> str:
        """FB/reference/rules/rules.Map : get(clé ou liste de clés, défaut), sans erreur si le champ manque."""
        noms = [_texte(x) for x in chemin.split(".")]
        return f"{objet}.get({noms[0] if len(noms) == 1 else '[' + ', '.join(noms) + ']'}, {defaut})"

    def parmi(self, v: str, valeurs: list, base: str, ici: str) -> str:
        ecrites = list(dict.fromkeys(_litteral(x, base, ici) for x in valeurs))
        if base == "flottant" or base in INSTANTS:
            return "(" + " || ".join(f"{v} == {x}" for x in ecrites) + ")"
        return f"{v} in [{', '.join(ecrites)}]"

    def si(self, n: str, s: dict) -> str:
        p = self.rempli(s["chemin"])
        if "vide" in s:
            return f"!({p})" if s["vide"] else f"({p})"
        v, base = self.valeur(n, s["chemin"])
        return f"({p} && {self.parmi(v, s['valeurs'], base, s['chemin'])})"

    # --- types : FB/firestore/security/rules-fields, opérateur `is` ---
    def _type(self, v: str, t: dict) -> list[str]:
        base = t["base"]
        if base == "texte":
            return [f"{v} is string"] + ([f"{v}.size() <= {int(t['longueur'])}"] if t.get("longueur") else [])
        if base in ENTIERS:
            return [f"{v} is int"]
        if base == "date":
            return [f"{v} is timestamp", f"{v} == {v}.date()"]
        if base == "json":
            return [f"{v} != null"]
        simple = {"flottant": "number", "booleen": "bool", "date_heure": "timestamp", "date_heure_fuseau": "timestamp", "binaire": "bytes"}
        if base in simple:      # `number` : un client web écrit 3.0 comme un entier
            return [f"{v} is {simple[base]}"]
        return [f"{v} is string"] + [f"{v}.matches({_texte(r)})" for b, r in (("uuid", UUID), ("heure", HEURE)) if b == base]

    def _cle(self, v: str, t: dict) -> list[str]:
        """Une clé est un texte sans « / » : sinon, elle désignerait un document d'une autre collection."""
        n = [f"{v}.size() <= {int(t['longueur'])}"] if t["base"] == "texte" and t.get("longueur") else []
        return [f"{v} is string", f"{v}.matches({_texte(CLES.get(t['base'], '[^/]+'))})", *n]

    # --- une collection ---
    def _bloc(self, c: dict) -> Bloc:
        b = Bloc(c)
        n = c["nom"]
        cle = self._poser(b, "champ:id", self.nom("cle", n), "", self._cle("cle", c["cle"].get("type") or {"base": c["cle"]["nature"]}))
        appels: dict[str, list[str]] = {}       # objet -> contrôles de ses règles
        liens: dict[str, list[str]] = {}
        # Les états d'abord : ils prennent leur part des lectures permises avant les références.
        for r in sorted(c["regles"], key=lambda r: r["type"] not in ("verrou", "transitions")):
            try:
                self._regle(b, r, appels)
            except Impossible as exc:
                b.reste.append((str(exc), r["nom"]))
        for p, x in sorted(((p, x) for p, x in self.champs[n].items() if x["nature"] == "reference" and p not in self._dedans(n)),
                           key=lambda y: (y[1]["multiple"], not y[1]["obligatoire"])):
            self._lien(b, p, x, liens)
        racine = self._objet(b, "", c["champs"], appels, liens)
        b.creer[:0] = [f"{cle}()", f"{racine}(request.resource.data, {{}})"]
        b.modifier[:0] = [f"{racine}(request.resource.data, resource.data)"]
        return b

    def _dedans(self, n: str) -> set[str]:
        """Champs qui sont dans un élément d'une liste d'objets."""
        return {p for p in self.champs[n] if any(l != p for l in self._listes(n, p))}

    def _poser(self, b: Bloc, controle: str, nom: str, parametres: str, termes: list[str], variable: str = "") -> str:
        b.fonctions.append(Fonction(nom, parametres, termes, variable))
        b.controles.setdefault(controle, []).append(nom)
        return nom

    def _objet(self, b: Bloc, chemin: str, champs: list[dict], appels: dict, liens: dict) -> str:
        """Champs inconnus, puis chaque champ, puis les règles, puis les références : le moins cher d'abord."""
        n, devant = b.col["nom"], f"{chemin}." if chemin else ""
        permis = ", ".join(_texte(x["nom"]) for x in champs)
        ferme = self._poser(b, "structure_fermee", self.nom("ferme", n, chemin), "d", [f"d.keys().hasOnly([{permis}])"] if champs else ["d.size() == 0"])
        termes, dedans = [f"{ferme}(d)"], []
        for x in champs:
            p, v, la = devant + x["nom"], f"d[{_texte(x['nom'])}]", self.rempli(x["nom"])
            if x.get("multiple"):
                mini = x["min"] if "min" in x else int(x["obligatoire"])        # une liste facultative peut être vide ou absente
                cs = [f"{v} is list", *([f"{v}.size() >= {mini}"] if mini else []), f"{v}.size() <= {int(x['max'])}"]
            else:
                cs = [f"{v} is map"] if x["nature"] == "objets" else self._cle(v, x["type"]) if x["nature"] == "reference" else self._type(v, x["type"])
            f = self._poser(b, f"champ:{p}", self.nom("champ", n, p), "d", [la, *cs] if x["obligatoire"] else [f"(!({la}) || ({' && '.join(cs)}))"])
            termes.append(f"{f}(d)")
            if x["nature"] == "objets" and not x["multiple"]:
                sous = self._objet(b, p, x["champs"], appels, liens)
                dedans.append(f"(!({la}) || {sous}({v}, {self.lire('a', x['nom'], '{}')}))")
        f = Fonction(self.nom("objet", n, chemin), "d, a", [*termes, *dedans, *appels.get(chemin, []), *liens.get(chemin, [])])
        b.fonctions.append(f)
        return f.nom

    def _lien(self, b: Bloc, p: str, x: dict, liens: dict) -> None:
        """FB/reference/rules/rules.firestore : existsAfter() juge l'état d'après l'écriture groupée entière. Un document créé avec celui-ci convient donc ;
        supprimé avec lui, il est refusé (déduit de la définition, la page ne le dit pas). Une référence inchangée n'est pas relue, chaque lecture étant facturée."""
        n, vers, v, la = b.col["nom"], x["reference"]["collection"], f"d[{_texte(x['nom'])}]", self.rempli(x["nom"])
        cout = x["max"] if x["multiple"] else 1
        if vers not in self.cols or b.acces + cout > ACCES:
            b.sans_lien.append(p)
            return
        b.acces += cout
        if vers not in self.existent:
            self.existent[vers] = self.nom("existe", vers)
        existe = self.existent[vers]
        if x["multiple"]:
            avant = self.lire("a", x["nom"], "[]")
            termes = [f"(!({la}) || {v}.size() <= {i} || ({' && '.join(self._cle(f'{v}[{i}]', x['type']))} && ({v}[{i}] in {avant} || {existe}({v}[{i}]))))"
                      for i in range(x["max"])]
        else:
            termes = [f"(!({la}) || {self.lire('a', x['nom'])} == {v} || {existe}({v}))"]
        f = self._poser(b, f"lien:{p}", self.nom("lien", n, p), "d, a", termes)
        liens.setdefault(p.rpartition(".")[0], []).append(f"{f}(d, a)")

    # --- règles du plan ---
    def _regle(self, b: Bloc, r: dict, appels: dict) -> None:
        if r["type"] == "verrou":
            return self._verrou(b, r)
        if r["garantie"] == "structure":
            return None
        n = b.col["nom"]
        chemins = [r[k] for k in ("chemin", "gauche", "droite", "discriminant") if r.get(k)] + [e["chemin"] for e in r.get("enfants", [])]
        chemins += [*r.get("obligatoires", []), *r.get("vides", []), *r.get("elements", [])] + ([r["si"]["chemin"]] if "si" in r else [])
        if any(p in self._dedans(n) for p in chemins) or r["type"] in ("cle_tableau", "maximum") and ("si" in r or r.get("champs")) and r.get("portee") != "collection":
            raise Impossible("les règles ne parcourent pas une liste")
        lieux = {p.rpartition(".")[0] for p in chemins}
        if len(lieux) > 1:
            raise Impossible("elle porte sur deux objets différents du document")
        for p in chemins:
            self.base(n, p)
        termes = getattr(self, f"_r_{r['type']}")(b, r)
        f = self._poser(b, r["nom"], self.nom("regle", r["nom"]), "d, a", termes)
        appels.setdefault(lieux.pop(), []).append(f"{f}(d, a)")

    def _remplis(self, chemins: list[str], suite: str) -> list[str]:
        """Une règle ne vaut que si ses champs sont remplis."""
        gardes = [f"!({self.rempli(p)})" for p in dict.fromkeys(chemins) if p != "id"]
        return ["(" + " || ".join([*gardes, suite]) + ")"] if gardes else [suite]

    def _r_valeurs(self, b: Bloc, r: dict) -> list[str]:
        v, base = self.valeur(b.col["nom"], r["chemin"])
        return self._remplis([r["chemin"]], self.parmi(v, r["valeurs"], base, r["nom"]))

    def _r_intervalle(self, b: Bloc, r: dict) -> list[str]:
        v, base = self.valeur(b.col["nom"], r["chemin"])
        if base not in FAMILLES or base == "booleen":
            raise Impossible(f"un champ de type {base} n'a pas d'ordre dans les règles")
        bornes = [f"{v} {signe}{'' if r[f'{k}_exclu'] else '='} {_litteral(r[k], base, r['nom'])}" for k, signe in (("min", ">"), ("max", "<")) if r[k] is not None]
        return self._remplis([r["chemin"]], f"({' && '.join(bornes)})") if bornes else []

    def _r_comparaison(self, b: Bloc, r: dict) -> list[str]:
        (g, bg), (d, bd) = (self.valeur(b.col["nom"], r[k]) for k in ("gauche", "droite"))
        if (famille := FAMILLES.get(bg)) is None or famille != FAMILLES.get(bd) or famille == "booleen" and r["operateur"] not in OPERATEURS:
            raise Impossible("les règles ne savent pas ranger ces deux types l'un par rapport à l'autre")
        return self._remplis([r["gauche"], r["droite"]], f"{g} {OPERATEURS.get(r['operateur'], r['operateur'])} {d}")

    def _r_condition(self, b: Bloc, r: dict) -> list[str]:
        si = self.si(b.col["nom"], r["si"])
        return [f"(!{si} || {suite})" for suite in [f"({self.rempli(p)})" for p in r["obligatoires"]] + [f"!({self.rempli(p)})" for p in r["vides"]]]

    def _compter(self, chemins: list[str]) -> str:
        return " + ".join(f"({self.rempli(p)} ? 1 : 0)" for p in chemins)

    def _r_exclusion(self, b: Bloc, r: dict) -> list[str]:
        return [f"{self._compter(r['elements'])} {({'au_plus_un': '<=', 'au_moins_un': '>=', 'exactement_un': '=='})[r['mode']]} 1"]

    def _r_sous_type(self, b: Bloc, r: dict) -> list[str]:
        enfants, termes = [e["chemin"] for e in r["enfants"]], []
        if r["discriminant"]:
            v, base = self.valeur(b.col["nom"], r["discriminant"])
            termes = [f"(!({self.rempli(e['chemin'])}) || ({self.rempli(r['discriminant'])} && {v} == {_litteral(e['valeur'], base, r['nom'])}))" for e in r["enfants"]]
        return termes + [f"{self._compter(enfants)} {signe} 1" for k, signe in (("exclusif", "<="), ("total", ">=")) if r[k]]

    def _r_format(self, b: Bloc, r: dict) -> list[str]:
        v, base = self.valeur(b.col["nom"], r["chemin"])
        modeles = [_regex(m) for m in r["modeles"]]
        if FAMILLES.get(base) != "texte" or None in modeles:
            raise Impossible("ce format ne s'écrit pas dans les règles")
        return self._remplis([r["chemin"]], f"{v}.matches({_texte('(?s)(' + '|'.join(modeles) + ')')})")

    def _r_maximum(self, b: Bloc, r: dict) -> list[str]:
        if r["portee"] == "collection":
            raise Impossible("les règles ne comptent pas les documents d'une collection")
        return self._remplis([r["chemin"]], f"d[{_texte(r['chemin'].rpartition('.')[2])}].size() <= {int(r['max'])}")

    def _r_cle_tableau(self, b: Bloc, r: dict) -> list[str]:
        v = f"d[{_texte(r['chemin'].rpartition('.')[2])}]"      # FB/reference/rules/rules.List : toSet() retire les doublons
        return self._remplis([r["chemin"]], f"{v}.toSet().size() == {v}.size()")

    # --- états : l'ancien document face au nouveau ---
    def _etat(self, b: Bloc, x: dict, base_nom: str) -> str | None:
        """Fonction qui lit l'état dans le document désigné ; None s'il est dans celui-ci. Un `get` compte dans la limite d'accès."""
        n, par = b.col["nom"], x.get("par")
        if x["collection"] not in self.cols or x["chemin"] == "id" or self._listes(x["collection"], x["chemin"]) or par and self._listes(par["collection"], par["chemin"]):
            raise Impossible("l'état à lire est dans une liste, ou introuvable")
        if par is None:
            if x["collection"] != n:
                raise Impossible("rien ne relie les deux documents")
            return None
        if par["collection"] != n:
            raise Impossible("la référence est dans l'autre document, et les règles ne savent pas chercher")
        base = self.base(x["collection"], x["chemin"])
        if x["collection"] not in self.lues:
            self.lues[x["collection"]] = self.nom("document", x["collection"])
        f = Fonction(self.nom("etat", base_nom), "cle_liee", [
            "doc != null", self.parmi(self.lire("doc.data", x["chemin"]), x["valeurs"], base, base_nom)], f"doc = {self.lues[x['collection']]}(cle_liee)")
        b.fonctions.append(f)
        return f.nom

    def _reserver(self, b: Bloc, cout: int) -> None:
        if b.acces + cout > ACCES:
            raise Impossible(f"elle ferait lire plus de {ACCES} autres documents pour une écriture, limite de Firestore")
        b.acces += cout

    def _r_transitions(self, b: Bloc, r: dict) -> list[str]:
        nom, n = r["chemin"].rpartition(".")[2], b.col["nom"]
        if r["chemin"] == "id":
            raise Impossible("la clé d'un document ne change pas")
        s, base = _texte(nom), self.base(n, r["chemin"])
        suites: dict[str, list[str]] = {}
        for de, vers in r["transitions"]:
            suites.setdefault(de, []).append(vers)
        passages = [f"d[{s}] == a[{s}]"] + [f"(a[{s}] == {_litteral(de, base, r['nom'])} && {self.parmi(f'd[{s}]', vers, base, r['nom'])})" for de, vers in suites.items()]
        termes = [f"({s} in a ? ({s} in d && ({' || '.join(passages)})) : (!({s} in d) || {self.parmi(f'd[{s}]', r['initiales'], base, r['nom'])}))"]
        for i in r["interdit_si"]:
            vers = _litteral(i["vers"], base, r["nom"])
            try:
                f = self._etat(b, i, r["nom"])
                self._reserver(b, 1 if f else 0)
            except Impossible as exc:
                b.partielles.add(r["nom"])
                b.reste.append((str(exc), f"{r['nom']} (seulement l'interdiction de passer à « {_commentaire(i['vers'])} » d'après {i['collection']}.{i['chemin']})"))
                continue
            lu = f"{f}({self.lire('request.resource.data', i['par']['chemin'])})" if f else self.parmi(
                self.lire("request.resource.data", i["chemin"]), i["valeurs"], self.base(n, i["chemin"]), r["nom"])
            garde = f"{self.lire('request.resource.data', i['par']['chemin'])} != null && " if f else ""
            termes.append(f"!({s} in a && {s} in d && a[{s}] != {vers} && d[{s}] == {vers} && {garde}{lu})")
        return termes

    def _verrou(self, b: Bloc, r: dict) -> None:
        """FB/reference/rules/rules.MapDiff : champs ajoutés, retirés ou changés."""
        n, x = b.col["nom"], r["condition"]
        cible = r["cible"].partition(".")[2]
        if cible in self._dedans(n) or cible and cible not in self.champs[n]:
            raise Impossible("les règles ne parcourent pas une liste")
        liste = bool(cible and self.champs[n][cible].get("multiple"))
        if liste and r["libres"] or any(p.rpartition(".")[0] != cible for p in r["libres"]):
            raise Impossible("les règles ne savent pas quels champs ont changé dans les éléments d'une liste, ou plus bas dans le document")
        f = self._etat(b, x, r["nom"])
        if f:
            self._reserver(b, 2)        # l'ancien document désigné, et le nouveau
        nom = self.nom("regle", r["nom"])
        if liste:
            pareil = f"{self.lire('d', cible)} == {self.lire('a', cible)}"
        else:
            avant, apres = (self.lire(o, cible, "{}") if cible else o for o in ("a", "d"))
            pareil = f"{apres}.diff({avant}).affectedKeys().hasOnly([{', '.join(_texte(p.rpartition('.')[2]) for p in r['libres'])}])"

        def fige(o: str) -> str:
            if f is None:
                return self.parmi(self.lire(o, x["chemin"]), x["valeurs"], self.base(n, x["chemin"]), r["nom"])
            lien = self.lire(o, x["par"]["chemin"])
            return f"({lien} != null && {f}({lien}))"
        corps = [f"!{fige('a')}", f"!{fige('d')}"] if f else [f"!({fige('a')})"]
        self._poser(b, r["nom"], nom, "d, a", [f"({pareil} || ({' && '.join(corps)}))"])
        b.modifier.append(f"{nom}(request.resource.data, resource.data)")
        if f:
            # Ajouter un élément imbriqué à la création fait partie de l'ajout ; sans cet élément, rien n'est à figer.
            la = f"{self.lire('d', cible)} == null || " if cible else ""
            b.creer.append(self._poser(b, r["nom"], self.nom(nom, "creer"), "d", [f"({la}!" + fige("d") + ")"]) + "(request.resource.data)")
        propre = not cible or x["chemin"].startswith(f"{cible}.")       # figé par lui-même ; sinon, son contenant peut l'emporter
        if not cible or f is None and propre:
            b.supprimer.append(self._poser(b, r["nom"], self.nom(nom, "supprimer"), "a", ["!(" + fige("a") + ")"]) + "(resource.data)")

    # --- texte -------------------------------------------------------------------------
    def rendre(self) -> str:
        L = ["rules_version = '2';", "", *(f"// {x}" for x in ENTETE), "", "service cloud.firestore {", "  match /databases/{database}/documents {"]
        for verbe, table in (("existsAfter", self.existent), ("get", self.lues)):
            for vers, f in table.items():
                L += Fonction(f, "cle_liee", [f"{verbe}(/databases/$(database)/documents/{vers}/$(cle_liee))"]).lignes("    ")
        for b in self.blocs:
            n = b.col["nom"]
            peut = {k: self.nom("peut", k, n) for k in ("lire", "creer", "modifier", "supprimer")}
            L += ["", f"    // {n} : {_commentaire(b.col['commentaire'])}", f"    match /{n}/{{cle}} {{",
                  "      // >>> ACCÈS À REMPLIR, DANS TA COPIE : tant que ces fonctions répondent false, tout est refusé."]
            for f in peut.values():
                L += Fonction(f, "", ["false"]).lignes()
            L += ["      // <<< FIN DE L'ACCÈS. La suite contrôle les données : ne pas la modifier.", "", f"      allow get, list: if {peut['lire']}();"]
            L += [f"      allow {k}: if " + "\n        && ".join([f"{peut[p]}()", *termes]) + ";" for k, p, termes in (
                ("create", "creer", b.creer), ("update", "modifier", b.modifier), ("delete", "supprimer", b.supprimer))]
            for f in b.fonctions:
                L += ["", *f.lignes()]
            L.append("    }")
        texte = "\n".join([*L, "  }", "}"]) + "\n"
        if (taille := len(texte.encode())) > SOURCE:
            raise ValueError(f"firestore.rules : {taille} octets, Firestore en accepte {SOURCE} ; réduis le nombre de collections ou de règles")
        return texte

    @staticmethod
    def operations(b: Bloc) -> int:
        """Ordre de grandeur : la documentation limite les expressions évaluées, sans dire comment elle les compte."""
        texte = re.sub(r"'[^']*'|\"[^\"]*\"", "", " ".join([*b.creer, *b.modifier, *(t for f in b.fonctions for t in [*f.termes, f.variable])]))
        return len(re.findall(r"&&|\|\||[=!<>]=|[<>!?+]|\bin\b|\bis\b|\(|\[", texte))


ENTETE = (
    "Écrit par SDD-DB d'après le plan des documents. NE MODIFIE PAS ce fichier dans sortie/ : il a été validé tel quel, et chaque génération le réécrit.",
    "Copie-le hors de sortie/, remplis la copie, et déploie la copie. Après une nouvelle génération, reporte tes conditions dans une nouvelle copie.",
    "TOUT EST FERMÉ. Le plan ne dit pas qui a le droit de lire ou d'écrire : dans ta copie, remplis les fonctions peut_… de chaque collection.",
    "Une condition utilise par exemple request.auth, cle (l'identifiant), resource.data (avant) et request.resource.data (après).",
    "Ces règles valent pour les applications web et mobiles. Un programme serveur (bibliothèques Admin) les contourne toutes.",
    "Elles ne contrôlent pas le contenu des listes d'objets, et une écriture ne peut faire lire que 10 autres documents, 20 pour une "
    "écriture groupée, tes conditions d'accès comprises.",
    "Un document désigné doit exister une fois l'écriture faite : il peut être créé dans la même écriture groupée.",
    "Dates : horodatage à minuit UTC. Heures : texte HH:MM:SS. Une donnée vide est un champ absent : null est refusé.")


# --- index -----------------------------------------------------------------------------------
def _index(col: dict) -> tuple[list[dict], list[str]]:
    """(index composites, noms de ceux qui n'ont pas à être créés). FB/reference/firestore/indexes : format ; FB/firestore/query-data/index-overview : un
    index par champ est créé d'office, une seule liste par index, et `__name__`, la clé, termine toujours l'index dans le sens du champ d'avant."""
    champs, out, inutiles = dict(parcourir(col["champs"])), [], []
    for i in col["index"]:
        voulus = [(f["chemin"], "ASCENDING" if f["sens"] == "croissant" else "DESCENDING") for f in i["champs"]]
        if voulus[-1][0] == "id" and len(voulus) > 1 and voulus[-1][1] == voulus[-2][1]:
            voulus.pop()
        if len(voulus) < 2 or any(p == "id" for p, _ in voulus[:-1]):
            inutiles.append(i["nom"])
            continue
        fields = []
        for p, sens in voulus:
            x = champs.get(p, {})
            if p != "id" and ("type" not in x or any(q != p and y.get("multiple") and p.startswith(f"{q}.") for q, y in champs.items())):
                raise ValueError(f"{i['nom']} : Firestore n'indexe pas {col['nom']}.{_commentaire(p)}, dans un élément d'une liste ou introuvable ; retire-le de l'index")
            morceaux = [m if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", m) else "`" + m.replace("\\", "\\\\").replace("`", "\\`") + "`" for m in p.split(".")]
            fields.append({"fieldPath": "__name__" if p == "id" else ".".join(morceaux), **({"arrayConfig": "CONTAINS"} if x.get("multiple") else {"order": sens})})
        if sum("arrayConfig" in f for f in fields) > 1:
            raise ValueError(f"{i['nom']} : un index Firestore ne suit qu'une liste ; retires-en une")
        if all(x["fields"] != fields for x in out):
            out.append({"collectionGroup": col["nom"], "queryScope": "COLLECTION", "fields": fields})
        else:
            inutiles.append(i["nom"])
    return out, inutiles


def fichiers(mpd: dict) -> dict[str, str]:
    regles = Traducteur(mpd).rendre()
    index = [x for c in mpd["collections"] for x in _index(c)[0]]
    return {"firestore.indexes.json": json.dumps({"indexes": index, "fieldOverrides": []}, ensure_ascii=False, indent=2) + "\n", "firestore.rules": regles}


# --- ce que ces fichiers ne posent pas -------------------------------------------------------
def non_traduits(mpd: dict) -> list[str]:
    if not mpd["collections"]:
        return []
    out = ["Accès : tout est refusé, en lecture comme en écriture, car le plan ne dit pas qui a quels droits. Copie firestore.rules hors de sortie/ ; "
           "dans la copie, remplis pour chaque collection les fonctions peut_lire, peut_creer, peut_modifier et peut_supprimer, puis déploie la copie. Le fichier de "
           "sortie/ reste tel que tu l'as validé : le modifier redemanderait une validation, et une nouvelle génération le réécrit",
           "Programmes serveur (bibliothèques Admin) : ils contournent toutes les règles, rien n'est garanti pour eux ; l'application y fait chaque contrôle",
           "Garanties : le rapport compte presque tout « à programmer dans l'application », car un contrôle ne vaut pas dans les listes ; hors des listes, ces règles "
           "en vérifient davantage pour les applications web et mobiles, et l'application garde quand même ses contrôles",
           "Clé : une écriture simple (set) remplace sans erreur un document de même clé ; pour créer, l'application exige que le document n'existe pas"]
    if x := ", ".join(f"{c['nom']}.{u['nom']}" for c in mpd["collections"] for u in c["uniques"] if u["garantie"] == "application"):
        out.append(f"{x} : unicité à programmer. La collection de réservations, un document dont l'identifiant est la valeur, n'est pas dans ce plan ni dans ces "
                   "règles : l'application la crée, et remplace « / », interdit dans un identifiant")
    if x := ", ".join(r["nom"] for c in mpd["collections"] for r in c["regles"] if r["type"] == "maximum" and r["portee"] == "collection"):
        out.append(f"{x} : maximum à programmer. La collection de compteurs n'est pas dans ce plan ni dans ces règles, et un compteur ajouté dans un document du plan "
                   "serait refusé comme champ inconnu")
    if any("maximum à programmer" in x or "unicité à programmer" in x for x in out):
        out.append("Collections ajoutées par l'application (réservations, compteurs) : ces règles les refusent aux applications web et mobiles. Un programme serveur les "
                   "écrit, avec le document qu'elles protègent ; ou bien écris leurs règles dans ta copie")
    t = Traducteur(mpd)
    for b in t.blocs:
        n = b.col["nom"]
        for p, x in t.champs[n].items():
            if x["nature"] == "objets" and x["multiple"]:
                out.append(f"{n}.{p} : les règles contrôlent le nombre d'éléments, pas leur contenu (champs, types, longueurs, références) ; l'application le fait")
        par_raison: dict[str, list[str]] = {}
        for raison, nom in b.reste:
            par_raison.setdefault(raison, []).append(nom)
        out += [f"{', '.join(noms)} : {raison} ; l'application contrôle" for raison, noms in par_raison.items()]
        if b.sans_lien:
            out.append(f"{', '.join(f'{n}.{p}' for p in b.sans_lien)} : existence du document désigné non contrôlée, ni la forme de chaque référence d'une liste, car "
                       f"une écriture ne peut faire lire que {ACCES} autres documents ; l'application le lit dans la même transaction")
        if (k := t.operations(b)) > EXPRESSIONS:
            out.append(f"{n} : environ {k} opérations dans ses règles, et Firestore refuse une requête qui évalue plus de {EXPRESSIONS} expressions, sans dire "
                       "comment il les compte ; à constater sur l'émulateur, l'application gardant ces contrôles")
        if inutiles := _index(b.col)[1]:
            out.append(f"{', '.join(inutiles)} : aucun index composite à créer, la clé ou un index que Firestore crée seul suffit ; l'application n'a rien à faire")
    return out


# --- essai sur l'émulateur --------------------------------------------------------------------
PROJET = "demo-sddm"        # FB/emulator-suite/connect_firestore : « demo- », aucun lien avec un vrai projet
INSTALLER = ("à installer toi-même (Node.js 22 et Java 25 ou plus) : npm install -g firebase-tools ; puis lancer : firebase emulators:start --only firestore "
             f"--project {PROJET} ; et poser FIRESTORE_EMULATOR_HOST=127.0.0.1:8080")
NON_VERIFIES = ["index composites : non testés, l'émulateur ne les vérifie pas et exécute toute requête valide",
                "limites de Firestore : l'émulateur ne les applique pas toutes",
                "accès : l'essai ouvre les fonctions peut_… dans une copie des règles ; tes propres conditions ne sont pas essayées",
                "programmes serveur : ils contournent les règles, l'essai écrit comme une application web"]


LANCE: list[str] = []      # adresse de l'émulateur que le moteur a lancé lui-même


def _adresse() -> str:
    return os.environ.get("FIRESTORE_EMULATOR_HOST", "") or "".join(LANCE)


def disponible() -> tuple[bool, str]:
    """Un émulateur sur ce poste, déjà lancé ou lancé ici, et rien d'autre : jamais le service en ligne. FB/emulator-suite/install_and_configure."""
    if not _adresse() and local.present("firestore"):
        try:
            port, _ = local.demarrer("firestore", lambda port, _: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/", timeout=3).close())
        except BaseIndisponible as exc:
            return False, str(exc)
        LANCE.append(f"127.0.0.1:{port}")
    adresse = _adresse()
    if not adresse:
        return False, ("l'émulateur Firebase est installé, mais pas lancé" if shutil.which("firebase") else "l'émulateur Firebase n'est pas installé") + f" ; {INSTALLER}"
    if not (m := re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\]):(\d{1,5})", adresse)):
        return False, "FIRESTORE_EMULATOR_HOST doit désigner ce poste, par exemple 127.0.0.1:8080 ; aucun essai ne se fait ailleurs"
    try:
        socket.create_connection((m[1].strip("[]"), int(m[2])), 2).close()
    except (OSError, OverflowError):
        return False, f"aucun émulateur Firestore ne répond sur {adresse} ; {INSTALLER}"
    return True, ""


def _http(methode: str, chemin: str, corps: dict | None = None, dit: list[str] | None = None) -> int:
    """Sans jeton : l'émulateur applique les règles, comme à un client non connecté (FB/rules/unit-tests)."""
    req = urllib.request.Request(f"http://{_adresse()}/{chemin}", None if corps is None else json.dumps(corps).encode(), {"Content-Type": "application/json"}, method=methode)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30) as rep:
            return rep.status
    except urllib.error.HTTPError as exc:
        if dit is not None:
            dit.append(" ".join(exc.read().decode(errors="replace").split())[:600])
        return exc.code
    except OSError as exc:
        raise BaseIndisponible(f"l'émulateur Firestore ne répond plus : {exc}") from exc


def _valeur(v: Any) -> dict:
    """GC/reference/rest/v1/Value, pour une valeur dont le type n'est pas connu, ou que le cas veut fausse."""
    if v is None or isinstance(v, bool):
        return {"nullValue": None} if v is None else {"booleanValue": v}
    if isinstance(v, (int, float)):
        return {"integerValue": str(v)} if isinstance(v, int) else {"doubleValue": v}
    if isinstance(v, list):
        return {"arrayValue": {"values": [_valeur(x) for x in v]}}
    return {"mapValue": {"fields": {k: _valeur(x) for k, x in v.items()}}} if isinstance(v, dict) else {"stringValue": str(v)}


def _encoder(champs: list[dict], data: dict) -> Iterator[tuple[str, dict]]:
    par_nom = {x["nom"]: x for x in champs}

    def une(x: dict, v: Any) -> dict:
        if x["nature"] == "objets":
            return {"mapValue": {"fields": dict(_encoder(x["champs"], v))}}
        base = x["type"]["base"]
        if x["nature"] == "reference":
            return {"stringValue": _texte_cle(v)}
        try:
            if base in INSTANTS:
                return {"timestampValue": _instant(v).isoformat().replace("+00:00", "Z")}
            if base == "flottant" and not isinstance(v, bool):
                return {"doubleValue": float(v)}
            if base == "json" and isinstance(v, str):
                return _valeur(json.loads(v))
            return {"bytesValue": v} if base == "binaire" else _valeur(_heure(v) if base == "heure" else v)
        except (ValueError, TypeError):
            return _valeur(v)
    for k, v in data.items():
        x = par_nom[k]
        yield k, {"arrayValue": {"values": [une(x, e) for e in v]}} if x.get("multiple") else une(x, v)


def _texte_cle(v: Any) -> str:
    return str(v).lower() if isinstance(v, bool) else str(v)


def _ecrire(cols: dict[str, dict], op: cas_documents.Operation) -> int:
    """GC/reference/rest/v1/Write : sans `updateMask`, le document est remplacé en entier."""
    racine = f"projects/{PROJET}/databases/(default)/documents"
    nom = f"{racine}/{op.collection}/{_texte_cle(op.cle)}"
    ecriture = {"delete": nom} if op.genre == "supprimer" else {"update": {"name": nom, "fields": dict(_encoder(cols[op.collection]["champs"], op.document))}}
    return _http("POST", f"v1/{racine}:commit", {"writes": [ecriture]})


def _remplacer(regles: str, noms: set[str]) -> str:
    """Les mêmes règles, où ces fonctions répondent toujours oui."""
    return re.sub(r"( *function (\w+)\([^)]*\) \{\n).*?(\n *\}\n)", lambda m: f"{m[1]}        return true;{m[3]}" if m[2] in noms else m[0], regles, flags=re.S)


def _jouer(cols: dict[str, dict], regles: str, ops: list[cas_documents.Operation]) -> tuple[int, int] | None:
    """(rang, code) de la première écriture refusée. Chargement : firebase-js-sdk, packages/rules-unit-testing/src/impl/rules.ts ; remise à zéro :
    FB/emulator-suite/connect_firestore."""
    dit: list[str] = []
    if (code := _http("PUT", f"emulator/v1/projects/{PROJET}:securityRules", {"rules": {"files": [{"content": regles}]}}, dit)) != 200:
        raise ValueError(f"règles refusées par l'émulateur (HTTP {code}) : {' '.join(dit)}")
    if (code := _http("DELETE", f"emulator/v1/projects/{PROJET}/databases/(default)/documents")) != 200:
        raise BaseIndisponible(f"l'émulateur ne se vide pas (HTTP {code})")
    return next(((k, code) for k, op in enumerate(ops) if (code := _ecrire(cols, op)) != 200), None)


def _cibles(t: Traducteur, v: cas_documents.Vise) -> tuple[set[str], bool]:
    """(fonctions qui tiennent cette règle, traduite en partie seulement)."""
    b = next(b for b in t.blocs if b.col["nom"] == v.collection)
    cle = v.nom or {"reference": f"lien:{v.chemin}", "structure_fermee": "structure_fermee"}.get(v.genre) or (
        f"champ:{v.chemin}" if v.genre in ("obligation", "type", "longueur", "minimum_imbrique", "maximum_imbrique") else "")
    return set(b.controles.get(cle, [])), v.nom in b.partielles


def _un_cas(t: Traducteur, ouvertes: str, cas: cas_documents.Cas) -> tuple[str, str]:
    """Un refus compte si la règle visée refuse à elle seule, et si tout passe sans aucun contrôle."""
    if cas.prevu in ("sans_objet", "non_joue"):
        return cas.prevu, cas.raison
    trouvees = [_cibles(t, v) for v in cas.vise]
    if any(partielle for _, partielle in trouvees):
        return "non_joue", "les règles ne tiennent qu'une partie de cette règle"
    visees, ops = set().union(*(f for f, _ in trouvees)), [*cas.preparation, *cas.operations]
    refus = _jouer(t.cols, ouvertes, ops)
    if cas.attendu == "accepte" or not visees:
        issue = "accepte" if cas.attendu == "accepte" else "application"
        return (issue, cas.raison) if refus is None else ("echec", f"écriture {refus[0] + 1} refusée (HTTP {refus[1]}), alors qu'elle devait passer")
    if refus is None:
        return "echec", "les règles acceptent ce qu'elles devaient refuser"
    tous = {f for b in t.blocs for fs in b.controles.values() for f in fs}
    seule, aucune = (_jouer(t.cols, _remplacer(ouvertes, noms), ops) for noms in (tous - visees, tous))
    if {refus, seule} != {(len(ops) - 1, 403)} or aucune is not None:
        return "echec", "refusé, mais pas par la seule règle visée, ou pas à la dernière écriture"
    return "refuse", ""


def essayer(fichiers: dict[str, str], mpd: dict, exemples: dict) -> Essai:
    possible, raison = disponible()
    if not possible:
        raise BaseIndisponible(raison)
    t, livrees, essai = Traducteur(mpd), fichiers["firestore.rules"], Essai(support="emulateur", non_verifies=list(NON_VERIFIES))
    try:
        for n in t.cols:        # telles que livrées, elles refusent tout
            if (refus := _jouer(t.cols, livrees, [cas_documents.Operation("inserer", n, "essai")])) != (0, 403):
                essai.problemes.append(f"{n} : les règles livrées devaient refuser toute écriture, réponse : {refus or 'acceptée'}")
        ouvertes = _remplacer(livrees, set(re.findall(r"function (peut_\w+)", livrees)))
        # La liste obligatoire est contrôlée, même si la table générale ne peut pas le promettre partout.
        # De même pour un sous-type obligatoire hors d'une liste : les règles l'exigent.
        plan = {**mpd, "garanties": {**mpd["garanties"], "minimum_imbrique": "client"}, "collections": [
            {**c, "regles": [{**r, "garantie": "client"} if r["type"] == "sous_type" and any(r["nom"] in b.controles for b in t.blocs) else r for r in c["regles"]]} for c in mpd["collections"]]}
        for cas in cas_documents.traduire(plan, exemples, GARANTIES):
            essai.cas[cas.id] = _un_cas(t, ouvertes, cas)
    except ValueError as exc:
        essai.problemes.append(str(exc))
    return essai
