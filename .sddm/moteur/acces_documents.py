"""Lectures d'un schéma de documents : par quel accès, en combien de requêtes, et ce qui les rendrait plus simples. Sans IA.

`lire` remplit `lectures` et dit à quoi sert chaque index. `proposer` conseille des copies et des index : l'utilisateur
décide. Les chemins viennent de `lectures.resoudre`, comme pour une base relationnelle.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from moteur import lectures, limites_documents, mld
from moteur.index import BORNES, EGALITES, peu_de_valeurs

if TYPE_CHECKING:
    from moteur.documents import Constructeur, Place



class Saut(NamedTuple):
    """Passage d'un document à un autre, par une référence. `inverse` : elle est dans le document où l'on va."""
    cle: tuple          # pas suivis depuis le départ : le même saut ne compte qu'une fois
    rel: str
    patte: int
    place: "Place"
    collection: str
    inverse: bool


@dataclass
class Document:
    """Un document à lire : ce qu'on y cherche, et ce qu'on y prend."""
    collection: dict
    saut: Saut | None
    pour: list[str] = field(default_factory=list)
    egaux: dict[str, str] = field(default_factory=dict)       # chemin -> donnée ou association
    bornes: dict[str, str] = field(default_factory=dict)
    parmi: set[str] = field(default_factory=set)              # cherchés parmi plusieurs valeurs
    surs: set[str] = field(default_factory=set)               # cherchés pour une seule valeur
    filtre: bool = False
    conditions: list[dict] = field(default_factory=list)      # le filtre, écrit avec les champs de ce document
    ecarte: str = ""        # pourquoi un index qui semblait servir ne sert pas


class Acces(NamedTuple):
    """`index` : l'index ou l'unicité qui sert ; `trie` : cet accès rend-il aussi l'ordre demandé ?"""
    mode: str
    index: dict | None = None
    trie: bool = False


@dataclass
class Lues:
    lectures: list[dict] = field(default_factory=list)
    avertissements: list[str] = field(default_factory=list)


def _sauts(c: "Constructeur", chemin: lectures.Chemin) -> list[Saut]:
    out: list[Saut] = []

    def sauter(n: int, rel: str, patte: int, inverse: bool) -> None:
        p = c.refs[(rel, patte)]
        out.append(Saut(chemin[:n + 1], rel, patte, p, p.lieu.collection["nom"] if inverse else p.champ["reference"]["collection"], inverse))

    for n, pas in enumerate(chemin):
        rel, i = pas[0], pas[1]
        if rel not in c.rels:       # lien de sous-type : le parent et l'enfant sont dans le même document
            continue
        pattes, forme = c.rels[rel]["pattes"], c.plan.liens[rel]["forme"]
        dedans = next((x for x in c.plan.contenus.values() if x.via == rel), None)
        if len(pas) == 2:       # d'une entité vers l'association : un saut seulement si celle-ci vit ailleurs
            if forme == "collection" or dedans and not mld.porteur(pattes) and dedans.patte != i:
                sauter(n, rel, i, True)
            continue
        j = pas[2]
        if forme == "collection":
            sauter(n, rel, j, False)
        elif dedans:
            if not mld.porteur(pattes) and j != dedans.patte:
                sauter(n, rel, j, False)
        else:
            visee = next(f.patte for f in c.plan.refs if f.rel == rel)
            if j == visee:
                sauter(n, rel, j, False)
            elif i is not None:
                sauter(n, rel, visee, True)
    return out


def _depart(c: "Constructeur", i: str) -> tuple[dict, str | None]:
    """Collection d'où part une lecture, et la liste à traverser quand l'élément est imbriqué."""
    if i in c.lieux:
        l = c.lieux[i]
        return l.collection, l.liste
    p = next(p for (r, _), p in c.refs.items() if r == i)       # association gardée en liste de références
    return p.lieu.collection, p.chemin


class Lecture:
    def __init__(self, c: "Constructeur", l: dict) -> None:
        self.c, self.l = c, l
        self.collection, self.liste = _depart(c, l["depuis"])
        self.docs: dict[tuple, Document] = {(): Document(self.collection, None)}
        self.copies: list[str] = []
        self.copiables: list[tuple[str, Saut]] = []
        r = lectures.resoudre(lectures.Graphe(c.mcd), l)
        for x, chemin in r["filtre"]:
            doc, p, origine = self.aller(x["donnee"], chemin)
            doc.filtre = True
            doc.conditions.append({"chemin": p, "operateur": x["operateur"], **{k: x[k] for k in ("valeur", "valeurs") if k in x},
                                   **({"autre": self._autre(doc, p, x, chemin)} if "autre" in x else {})})
            if x["operateur"] in EGALITES:
                doc.egaux.setdefault(p, origine)
                if x["operateur"] != "=":
                    doc.parmi.add(p)
                else:
                    doc.surs.add(p)
            elif x["operateur"] in BORNES:
                doc.bornes.setdefault(p, origine)
            if doc.saut:
                self._remonter(doc)
        for doc in sorted((d for d in self.docs.values() if d.saut and d.filtre), key=lambda d: -len(d.saut.cle)):
            if "id" in doc.surs or any(set(u["champs"]) <= doc.surs for u in doc.collection["uniques"] if "si" not in u):
                self._parent(doc).surs.add(self._lien(doc))     # un seul document trouvé : une seule valeur à chercher ensuite
        self.surs = self.docs[()].surs
        for x, chemin in r["donnees"]:
            self.aller(x["donnee"], chemin)
        self.voulu = [(*self.aller(x["donnee"], chemin), x["sens"]) for x, chemin in r["tri"]]
        self.tri, self.apres = self._trier(self.voulu)

    def _autre(self, doc: Document, p: str, x: dict, chemin: lectures.Chemin) -> dict:
        """Où se lit la donnée comparée. `ailleurs` : dans un autre document que la première, que l'application doit rapprocher."""
        but, premiere, sauts = self.c.places[x["autre"]], self.c.places[x["donnee"]], _sauts(self.c, chemin)
        if (doc.collection["nom"], p) != (premiere.lieu.collection["nom"], premiere.chemin) and sauts:        # la première se lit dans une copie, ou dans une référence
            if copie := self.c.copies.get((x["autre"], sauts[-1].rel, sauts[-1].patte)):
                return {"collection": copie.lieu.collection["nom"], "chemin": copie.chemin}
            return {"collection": but.lieu.collection["nom"], "chemin": but.chemin, "ailleurs": True}
        return {"collection": but.lieu.collection["nom"], "chemin": but.chemin}

    def _trier(self, voulu: list[tuple[Document, str, str, str]]) -> tuple[list[tuple[str, str, str]], str]:
        """([(chemin, sens, origine)] que la base peut trier, []) ; dans le doute, rien, et pourquoi l'application s'en charge."""
        c, depart = self.c, self.docs[()]
        tri = [x for x in voulu if x[0] is not depart or x[1] not in self.surs]     # une valeur connue ne trie rien
        for doc, p, _, _ in tri:
            if doc is not depart:
                return [], f"il porte sur {doc.collection['nom']}, un autre document"
            if c.en_liste(depart.collection, p):
                return [], f"{p} est dans une liste"
            if p in depart.egaux:
                return [], f"{p} est cherché parmi plusieurs valeurs"
            if c.moteur == "firestore" and p == "id":
                return [], "Firestore range autrement la clé d'un document"
            if c.ignore_absents and p not in depart.bornes and not c.toujours(depart.collection, p):
                return [], f"{p} peut manquer, et un index ignore les documents où il manque"
        if c.famille == "cle_valeur" and tri and len({s for *_, s in tri}) > 1:
            return [], "une requête ne range que dans un seul sens"
        return [(p, s, r) for _, p, r, s in tri], ""

    def aller(self, att: str, chemin: lectures.Chemin) -> tuple[Document, str, str]:
        """Document où se lit une donnée, son chemin dans ce document, et l'élément du modèle que garde ce champ : la copie, ou la clé
        déjà dans la référence, évite un saut."""
        c, sauts, but = self.c, _sauts(self.c, chemin), self.c.places[att]
        place, origine = but.chemin, att
        if sauts and not sauts[-1].inverse:
            s = sauts[-1]
            if copie := c.copies.get((att, s.rel, s.patte)):
                place, sauts = copie.chemin, sauts[:-1]
                if f"{copie.lieu.collection['nom']}.{place}" not in self.copies:
                    self.copies.append(f"{copie.lieu.collection['nom']}.{place}")
            elif but.champ is None and but.lieu.collection["nom"] == s.collection:
                place, sauts, origine = s.place.chemin, sauts[:-1], c.reference_nommee(s.rel, s.patte)
            elif (att, s) not in self.copiables:
                self.copiables.append((att, s))
        for s in sauts:
            if s.cle not in self.docs:
                self.docs[s.cle] = Document(next(x for x in c.collections.values() if x["nom"] == s.collection), s)
        doc = self.docs[sauts[-1].cle if sauts else ()]
        if att not in doc.pour:
            doc.pour.append(att)
        return doc, place, origine

    def _parent(self, doc: Document) -> Document:
        avant = [d for k, d in self.docs.items() if len(k) < len(doc.saut.cle) and doc.saut.cle[:len(k)] == k]
        return max(avant, key=lambda d: len(d.saut.cle) if d.saut else 0)

    def _remonter(self, doc: Document) -> None:
        """Un filtre sur un document lié se lit d'abord ; il donne ensuite les valeurs à chercher dans celui d'avant."""
        while doc.saut:
            avant = self._parent(doc)
            avant.filtre = True
            avant.egaux.setdefault(self._lien(doc), self.c.reference_nommee(doc.saut.rel, doc.saut.patte))
            doc = avant

    @staticmethod
    def _lien(doc: Document) -> str:
        """Champ du document d'avant que celui-ci permet de chercher."""
        return "id" if doc.saut.inverse else doc.saut.place.chemin

    def cherches(self, doc: Document) -> dict[str, str]:
        """Champs dont la valeur est connue avant de lire ce document."""
        if doc.saut and not doc.filtre:     # lu à partir du précédent
            s = doc.saut
            return {s.place.chemin if s.inverse else "id": self.c.reference_nommee(s.rel, s.patte)}
        return doc.egaux

    def demande(self, doc: Document) -> tuple[dict[str, str], list[tuple[str, str, str]]]:
        """(champs cherchés par égalité, suite), pour un index : la suite est l'ordre qu'il doit rendre. Rien n'y est mis que la base ne sache faire."""
        c, tri = self.c, self.tri if doc is self.docs[()] else []
        egaux = self.cherches(doc)
        if c.moteur != "firestore":
            return egaux, tri
        # Firestore range d'abord par le tri, puis par les champs bornés, dans le sens du dernier tri ; ce qui est dans une liste d'objets, ou la
        # clé, reste à l'application.
        sens, tries = tri[-1][1] if tri else "croissant", {p for p, *_ in tri}
        bornes = [(p, sens, r) for p, r in sorted(doc.bornes.items()) if p not in tries and p not in egaux and p != "id" and c.indexable(doc.collection, p)]
        return {p: r for p, r in egaux.items() if c.indexable(doc.collection, p)}, [*tri, *bornes]

    def servir(self, doc: Document) -> Acces:
        """La clé, sinon ce qui commence par le plus de champs cherchés."""
        if "id" in self.cherches(doc):
            return Acces("cle")
        egaux, suite = self.demande(doc)
        if self.c.moteur == "firestore":
            return self._firestore(doc, egaux, suite)
        out, score = Acces("parcours"), 0
        for x in ([u for u in doc.collection["uniques"] if "si" not in u] if self.c.uniques_indexees else []) + doc.collection["index"]:
            champs = [f["chemin"] if isinstance(f, dict) else f for f in x["champs"]]
            n = _tete(champs, egaux)
            if self.c.famille == "cle_valeur" and n < self.c.partition(len(champs)):
                continue        # la base range un index d'après la valeur exacte de ses premiers champs
            borne, trie = n < len(champs) and champs[n] in doc.bornes, self._range(x, n, suite)
            if not n and not borne and (doc.filtre or not trie):
                continue        # le tri seul ne sert pas un filtre
            if manque := [p for p in self.c.absents(doc.collection, x) if p not in egaux and p not in doc.bornes]:
                doc.ecarte = f"{x['nom']} ignore les documents sans {', '.join(manque)}"
                continue
            if n + (borne or trie) > score:
                # Avec plusieurs valeurs cherchées, chacune a son ordre, et l'ensemble n'en a pas.
                out, score = Acces("index", x, trie and set(champs[:n]) <= self.surs), n + (borne or trie)
        return out

    def _range(self, x: dict, n: int, suite: list[tuple[str, str, str]]) -> bool:
        """Cet index rend-il les documents dans l'ordre voulu ? Il se lit dans les deux sens, sauf avec Firestore."""
        champs = [(f["chemin"], f["sens"]) if isinstance(f, dict) else (f, "croissant") for f in x["champs"][n:n + len(suite)]]
        if not suite or [p for p, _ in champs] != [p for p, *_ in suite]:
            return False
        pareils = [s == v for (_, s), (_, v, _) in zip(champs, suite)]
        return all(pareils) or self.c.moteur != "firestore" and not any(pareils)

    def _firestore(self, doc: Document, egaux: dict[str, str], suite: list[tuple[str, str, str]]) -> Acces:
        """Firestore indexe seul chaque champ, et refuse une requête qui demande un index composite absent."""
        if not egaux and (not suite or doc.filtre and all(p not in doc.bornes for p, *_ in suite)):
            return Acces("parcours")
        if not _composite(egaux, suite):
            return Acces("index", None, True)
        x = next((x for x in doc.collection["index"] if self._exact(x, egaux, suite) and self._range(x, len(egaux), suite)), None)
        return Acces("index", x, True) if x else Acces("index_manquant")

    @staticmethod
    def _exact(x: dict, egaux: dict[str, str], suite: list[tuple[str, str, str]]) -> bool:
        champs = [f["chemin"] for f in x["champs"]]
        return set(champs[:len(egaux)]) == set(egaux) and champs[len(egaux):] == [p for p, *_ in suite]

    def sens(self, col: dict, x: dict) -> dict[str, str] | None:
        """Sens que cette lecture voudrait pour cet index ; None s'il ne la rangera jamais."""
        doc = self.docs[()]
        (egaux, suite), champs = self.demande(doc), [f["chemin"] for f in x["champs"]]
        n = _tete(champs, egaux)
        if doc.collection is not col or not suite or champs[n:n + len(suite)] != [p for p, *_ in suite]:
            return None
        return None if self.c.moteur == "firestore" and not self._exact(x, egaux, suite) else {p: s for p, s, _ in suite}

    def pourquoi(self, doc: Document) -> str:
        """Ce qui empêche de lire sans parcourir toute la collection."""
        if doc.ecarte:
            return doc.ecarte
        if doc.saut and doc.saut.inverse and not doc.filtre:
            return f"aucun index sur {doc.saut.place.chemin}, suivi à l'envers"
        if doc.filtre:
            return "aucun index ne sert le filtre"
        return "la lecture n'a pas de filtre" + (f", et aucun index ne sert son tri{self.sens_pris(doc)}" if self.tri and self.tri[0][0] != "id" else "")

    def sens_pris(self, doc: Document) -> str:
        """Un index a les bons champs, mais range pour une autre lecture : le dire, car en proposer un second serait refusé."""
        egaux, suite = self.demande(doc)
        x = next((x for x in doc.collection["index"] if self.sens(doc.collection, x) and not self._range(x, _tete([f["chemin"] for f in x["champs"]], egaux), suite)), None)
        return f" ; {x['nom']} a ces champs, mais range dans un autre sens, et ce plan ne sait pas prévoir un second index : ajoute-le toi-même" if x else ""

    @staticmethod
    def _champs(a: Acces) -> list[str]:
        return ["id"] if a.mode == "cle" else [f["chemin"] if isinstance(f, dict) else f for f in a.index["champs"]] if a.index else []

    def _plusieurs(self, doc: Document, champs: list[str]) -> list[str]:
        """Champs de la clé employée cherchés parmi plusieurs valeurs, sans qu'une seule soit imposée."""
        return [p for p in champs[:_tete(champs, self.cherches(doc))] if p in doc.parmi
                and not any(x["chemin"] == p and x["operateur"] == "=" for x in doc.conditions)]

    def _combien(self, doc: Document, a: Acces) -> int:
        """Requêtes pour lire ce document, une fois connu celui d'avant."""
        if self.c.famille != "cle_valeur":
            return 1
        return math.prod(min(len(set(x["valeurs"])) for x in doc.conditions if x["chemin"] == p and "valeurs" in x) for p in self._plusieurs(doc, self._champs(a)))

    def decrire(self) -> tuple[dict, list[str]]:
        ici, avert, sert = f"{self.l['id']} ({self.l['phrase']})", [], {k: self.servir(d) for k, d in self.docs.items()}
        for a in sert.values():
            if a.index and self.l["id"] not in a.index.get("lectures", [self.l["id"]]):
                a.index["lectures"].append(self.l["id"])
        tout = "toute la table est lue, et facturée" if self.c.famille == "cle_valeur" else "toute la collection est lue"
        for k, d in self.docs.items():
            if sert[k].mode == "index_manquant":
                egaux, suite = self.demande(d)
                champs = ", ".join([*egaux, *(f"{p} {s.replace('decroissant', 'décroissant')}" for p, s, _ in suite)])
                avert.append(f"{ici} : Firestore refuse cette requête sur {d.collection['nom']} tant que l'index composite ({champs}) n'existe pas"
                             + (self.sens_pris(d) if d.saut is None else ""))
            elif sert[k].mode == "parcours":
                avert.append(f"{ici} : {d.collection['nom']}, {tout} ; {self.pourquoi(d)}")
        if self.liste:
            avert.append(f"{ici} part d'éléments rangés dans {self.collection['nom']}.{self.liste} : elle ouvre chaque {self.collection['nom']} "
                         "qui peut en contenir")
        rangs = {id(d): n for n, d in enumerate(self.docs.values())}
        suit = [{"reference": d.saut.place.chemin, "collection": d.collection["nom"], "pour": d.pour, **({"inverse": True} if d.saut.inverse else {}),
                 "de": rangs[id(self._parent(d))], **({"avant": True} if d.filtre else {}), "acces": sert[k].mode,
                 "par": sert[k].index and sert[k].index["nom"], "filtre": d.conditions} for k, d in self.docs.items() if d.saut]
        remarques = [f"Lu dans une copie : {', '.join(self.copies)}."] if self.copies else []
        if avant := list(dict.fromkeys(d.collection["nom"] for d in self.docs.values() if d.saut and d.filtre)):
            remarques.append(f"Le filtre porte sur {', '.join(avant)} : à lire d'abord.")
        acces, par, trie = sert[()]
        if self.c.famille == "cle_valeur":
            for k, d in self.docs.items():
                champs = self._champs(sert[k])
                if plusieurs := self._plusieurs(d, champs):
                    remarques.append("Une requête par valeur cherchée dans " + ", ".join(f"{d.collection['nom']}.{x}" for x in plusieurs) + ".")
        # Avec une base clé-valeur, une requête ne cherche qu'une valeur de sa clé : il en faut une pour chacune.
        requetes = sum(self._combien(d, sert[k]) for k, d in self.docs.items())
        a_trier = bool(self.apres or self.tri and not trie and acces != "index_manquant" and "id" not in self.surs)
        if a_trier:
            remarques.append(f"Tri à faire après la lecture : {self.apres or 'aucun index ne rend cet ordre'}.")
        return {"id": self.l["id"], "collection": self.collection["nom"], "acces": acces, "par": par and par["nom"], "requetes": requetes,
                "suit": suit, "filtre": self.docs[()].conditions, "tri": [{"chemin": p, "sens": s, "de": rangs[id(d)]} for d, p, _, s in self.voulu],
                "tri_par": "application" if a_trier else "base" if self.tri and "id" not in self.surs else None, "remarque": " ".join(remarques) or None}, avert


def _tete(champs: list[str], egaux: dict[str, str]) -> int:
    """Nombre de champs cherchés par égalité au début d'un index."""
    return next((k for k, p in enumerate(champs) if p not in egaux), len(champs))


def _composite(egaux: dict[str, str], suite: list) -> bool:
    """Les index que Firestore crée seul, un par champ, ne suffisent plus dès qu'un ordre s'ajoute à autre chose."""
    return bool(suite) and bool(egaux or len(suite) > 1)


def lire(c: "Constructeur") -> Lues:
    out, lues = Lues(), [Lecture(c, l) for l in c.lectures]
    # Le sens d'un index vient de la première lecture qu'il peut ranger, dans l'ordre de leurs numéros et non du fichier.
    for col in c.collections.values():
        for x in col["index"]:
            voulu = next((s for l in sorted(lues, key=lambda l: l.l["id"]) if (s := l.sens(col, x))), {})
            for f in x["champs"]:
                f["sens"] = voulu.get(f["chemin"], "croissant")
    for l in lues:
        entree, avert = l.decrire()
        out.lectures.append(entree)
        out.avertissements += avert
    return out


# --- P9 et P10 : ce qui rendrait les lectures plus simples ----------------------------
def proposer(c: "Constructeur") -> tuple[list[dict], list[dict]]:
    copies: dict[tuple, dict] = {}
    index: dict[tuple, dict] = {}
    for l in sorted(c.lectures, key=lambda l: l["id"]):
        lue = Lecture(c, l)
        for att, s in lue.copiables:
            _copie(c, copies, l["id"], att, s)
        for doc in lue.docs.values():
            _index(c, index, l["id"], lue, doc)
    for x in copies.values():
        x["raison"] = f"sans copie, {', '.join(x['lectures'])} demande une requête de plus"
    for x in index.values():
        x["justification"] = ", ".join(x["lectures"])
    return list(copies.values()), list(index.values()) if c.moteur == "firestore" else _utiles(c, list(index.values()))


def copies_utiles(c: "Constructeur") -> dict[str, dict]:
    """{élément qui recevrait les copies: lectures qui y gagnent, copies à écrire}. Seulement quand une copie évite vraiment d'ouvrir d'autres documents :
    un de plus par élément d'une liste, ou plusieurs pour une seule fiche. Un document de plus pour une fiche ne vaut pas une copie à tenir à jour."""
    out: dict[str, dict] = {}
    for l in sorted(c.lectures, key=lambda l: l["id"]):
        lue = Lecture(c, l)
        possibles: dict[tuple, dict] = {}
        for att, s in lue.copiables:
            _copie(c, possibles, l["id"], att, s)
        evitables = []
        for d in lue.docs.values():
            if not d.saut or d.saut.inverse or d.filtre or any(x.saut and x is not d and lue._parent(x) is d for x in lue.docs.values()):
                continue
            porteur = next(f.porteur for f in c.plan.refs if (f.rel, f.patte) == (d.saut.rel, d.saut.patte))
            if lue._parent(d) is lue.docs[()] and all((a, porteur, d.saut.rel) in possibles for a in d.pour):
                evitables.append((porteur, d))
        une_fiche = "id" in lue.surs or any(set(u["champs"]) <= lue.surs for u in lue.collection["uniques"] if "si" not in u)
        if une_fiche and (len(evitables) < 2 or c.moteur == "mongodb"):
            continue
        for porteur, d in evitables:
            x = out.setdefault(porteur, {"lectures": {}, "copies": []})
            x["lectures"].setdefault(l["id"], {"une_fiche": une_fiche, "collections": []})["collections"].append(d.collection["nom"])
            x["copies"] += [y for a in d.pour if (y := {"donnee": a, "dans": porteur, "par": d.saut.rel}) not in x["copies"]]
    return out


def copies_inutiles(c: "Constructeur") -> list[str]:
    """Copies décidées qu'aucune lecture n'emploie : elles ne feraient que des écritures de plus."""
    servies = {x for l in c.lectures for x in Lecture(c, l).copies}
    return [f"{p.lieu.collection['nom']}.{p.chemin}" for p in c.copies.values() if f"{p.lieu.collection['nom']}.{p.chemin}" not in servies]


def _copie(c: "Constructeur", copies: dict, lec: str, att: str, s: Saut) -> None:
    a, f = c.dico[att], next(f for f in c.plan.refs if (f.rel, f.patte) == (s.rel, s.patte))
    if f.multiple or a["calculee"] or a["type"] in ("binaire", "json") or \
            c.plan.porteurs[att] not in c.plan.lignee(c.rels[s.rel]["pattes"][s.patte]["entite"]):
        return
    if sum(g.rel == s.rel and g.porteur == f.porteur and c.plan.porteurs[att] in c.plan.lignee(c.rels[g.rel]["pattes"][g.patte]["entite"])
           for g in c.plan.refs) > 1:
        return      # elle relie deux fois le même élément : la décision ne saurait pas dire lequel recopier
    x = copies.setdefault((att, f.porteur, s.rel), {
        "regle": "P9", "donnee": att, "nom": a["nom"], "dans": f.porteur, "par": s.rel, "lectures": [], "a_donner": ["mise_a_jour"]})
    if lec not in x["lectures"]:
        x["lectures"].append(lec)


def _index(c: "Constructeur", index: dict, lec: str, lue: Lecture, doc: Document) -> None:
    """Les champs cherchés par égalité, puis une seule borne ou le tri."""
    if "id" in lue.cherches(doc):
        return
    egaux, ordre = lue.demande(doc)
    if c.moteur == "firestore":
        if lue.servir(doc).mode != "index_manquant":
            return
        suite = [(p, r) for p, _, r in ordre]
    else:
        suite = [(p, r) for p, r in doc.bornes.items() if p not in egaux][:1] or ([] if doc.filtre and not egaux else [(p, r) for p, _, r in ordre])
    if c.famille == "cle_valeur" and doc.parmi:     # une requête par valeur : les valeurs sûres d'abord, et aucun ordre d'ensemble
        egaux = dict(sorted(egaux.items(), key=lambda x: x[0] in doc.parmi))
        suite = [x for x in suite if x[0] in doc.bornes]
    maxi = limites_documents.LIMITES.get(c.moteur, {}).get("champs_index", 100)
    if c.famille == "cle_valeur":       # la suite tient dans le tri, et s'arrête au premier champ qui ne s'indexe pas
        suite = suite[:next((k for k, (p, _) in enumerate(suite) if not c.indexable(doc.collection, p)), 4)][:4]
    if c.moteur != "firestore":     # le reste du filtre se fera après la lecture
        egaux = dict([x for x in egaux.items() if c.indexable(doc.collection, x[0])][:max(1, maxi - len(suite))])
    voulus: list[tuple[str, str]] = []
    listes: set[str] = set()
    champs: dict[str, str | None] = {"id": None, **dict(_listes(doc.collection["champs"]))}
    for p, r in [*egaux.items(), *suite]:
        liste = champs.get(p, "")
        if liste == "" or not c.indexable(doc.collection, p) or liste is not None and listes - {liste}:
            if c.moteur == "firestore":
                return      # il exige tous les champs : un index plus court serait refusé
            continue        # deux listes différentes ne tiennent pas dans un index
        listes |= {liste} if liste else set()
        voulus.append((p, r))
    chemins = [p for p, _ in voulus]
    if len(voulus) > maxi:
        return
    if not voulus or c.moteur != "firestore" and all(r.startswith("ATT") and peu_de_valeurs(r, c.brut, c.mcd) for _, r in voulus):
        return
    if c.famille == "cle_valeur" and chemins[0] not in egaux:
        return      # sans égalité, aucun index ne sert
    if not all(c.retrouve(doc.collection["origine"], r, p) for p, r in voulus):
        return      # la décision ne saurait pas nommer ce champ
    if c.uniques_indexees and any(set(u["champs"]) <= set(egaux) for u in doc.collection["uniques"] if "si" not in u):
        return          # une unicité trouve déjà le seul document cherché
    if c.deja_servi(doc.collection, chemins):
        return
    x = index.setdefault((doc.collection["origine"], tuple(chemins)), {
        "regle": "P10", "table": doc.collection["origine"], "attributs": [r for _, r in voulus], "champs": chemins, "lectures": []})
    if lec not in x["lectures"]:
        x["lectures"].append(lec)


def _listes(champs: list[dict], devant: str = "", liste: str | None = None) -> list[tuple[str, str | None]]:
    """[(chemin, liste qui le contient)] ; "" pour un champ qui ne s'indexe pas."""
    out: list[tuple[str, str | None]] = []
    for x in champs:
        chemin = devant + x["nom"]
        if x["nature"] == "objets":
            out += _listes(x["champs"], f"{chemin}.", chemin if x["multiple"] else liste)
        else:
            out.append((chemin, "" if x["type"]["base"] in ("json", "binaire") else chemin if x.get("multiple") else liste))
    return out


def _utiles(c: "Constructeur", index: list[dict]) -> list[dict]:
    """Un index dont un autre reprend le début ne sert à rien."""
    return [x for x in index if not any(len(y["champs"]) > len(x["champs"]) and y["table"] == x["table"]
                                        and c.commence(c.lieux[x["table"]].collection, y["champs"], x["champs"]) for y in index)]
