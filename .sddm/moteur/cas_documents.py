"""Cas du modèle -> écritures de documents, sans rien de propre à une base. Sans IA.

    for cas in cas_documents.traduire(mpd, exemples, GARANTIES):
        ...

`mpd` et `exemples` : tels que `essayer` les reçoit. `GARANTIES` : la table du module, pour la clé « cle » (la base refuse-t-elle elle-même un second
document de même clé ? « base » pour MongoDB ; absente : « application »). Un `Cas` par cas de `exemples["cas"]`, dans le même ordre ; jamais d'exception
pour un cas intraduisible : il est rendu avec `prevu="non_joue"` et sa raison.

Ce que le module fait de `Cas.prevu`, qui a les mots des issues de `Essai` (`dialectes_documents/base.py`) :

- accepte : jouer `preparation` puis `operations` ; tout doit passer. Issue « accepte », sinon « echec ».
- refuse : tout passe, sauf la DERNIÈRE opération, refusée à cause d'une des règles de `vise`. Issue « refuse », sinon « echec ».
- application : tout doit passer, la base ne tient pas cette règle. Issue « application » ; si la base refuse, « echec » : GARANTIES est fausse.
- sans_objet, non_joue : ne rien jouer, rendre (prevu, raison) tel quel.

Exemple. Plan : `client` (clé UUID) ; `commande`, qui référence un client, recopie son nom et contient `lignes` (au moins une). Le cas insère une
commande CMD, puis sa ligne avec une quantité de 0, que la règle ck_commande_lignes_quantite interdit :

    Cas(id="CAS-007", phrase="Une ligne de quantité 0 est refusée", attendu="refuse", prevu="refuse", raison="",
        vise=(Vise("intervalle", "ck_commande_lignes_quantite", "commande", "lignes.quantite", "base"),),
        preparation=[Operation("inserer", "client", "0b5c…", document={"numero": "C-01", "nom": "Dubois"})],
        operations=[Operation("inserer", "commande", "77e1…", document={
            "numero": "CMD-1", "client_id": "0b5c…", "nom": "Dubois", "lignes": [{"numero": 1, "quantite": 0, "prix": "6.90"}]})])

La commande et sa ligne font une seule écriture : un élément imbriqué inséré juste après son contenant est écrit avec lui. Plus tard, il devient une
modification du contenant : Operation("modifier", "commande", "77e1…", document=<après>, poser={"lignes": [<toutes les lignes>]}).

Valeurs : du JSON. Une donnée vide est un champ absent, jamais null ; une liste vide aussi. Décimal : texte exact (« 6.90 ») ; date et heure : texte ISO 8601 ;
clé UUID : texte ; clé `natif` : 24 caractères hexadécimaux, à convertir (ObjectId) dans le document comme dans chaque référence. `convertir` donne à une
fonction le type de chaque valeur. Ce que l'application ferait est fait : valeurs par défaut (« maintenant » vaut toujours le 1er janvier 2026), calculs,
version, copies, suppressions en cascade ou qui vident le lien. Une valeur que le cas veut fausse (texte trop long, « abc » pour un entier) est laissée telle quelle.
"""
from __future__ import annotations

import copy
import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from moteur import calcul
from moteur.mld import simple
from moteur.valeurs import lire

TENUS = ("base", "client")
# Valeurs par défaut posées par l'application : fixes, pour que deux traductions soient identiques.
FONCTIONS = {"maintenant": "2026-01-01T00:00:00", "aujourd_hui": "2026-01-01"}


@dataclass
class Operation:
    """Une écriture d'un seul document. `cle` n'est pas répétée dans `document`."""
    genre: str                                  # inserer, modifier, supprimer
    collection: str
    cle: Any
    document: dict = field(default_factory=dict)        # le document entier une fois l'opération faite ; vide pour supprimer
    poser: dict = field(default_factory=dict)           # modifier : {champ de premier niveau: valeur entière}
    retirer: list[str] = field(default_factory=list)    # modifier : champs de premier niveau qui disparaissent


@dataclass(frozen=True)
class Vise:
    """Une règle que le cas enfreint. `genre` : une clé de GARANTIES, « cle » ou « precision ». `nom` : unicité ou règle du plan, vide pour les autres."""
    genre: str
    nom: str
    collection: str
    chemin: str
    garantie: str


@dataclass
class Cas:
    id: str
    phrase: str
    attendu: str                # accepte, refuse : ce que dit le modèle
    prevu: str                  # accepte, refuse, application, sans_objet, non_joue : ce que la base doit faire
    raison: str = ""            # toujours remplie pour application, sans_objet, non_joue
    vise: tuple[Vise, ...] = ()
    preparation: list[Operation] = field(default_factory=list)
    operations: list[Operation] = field(default_factory=list)


class Ecart(Exception):
    """Ce cas ne se joue pas : issue et raison."""

    def __init__(self, raison: str, prevu: str = "non_joue") -> None:
        super().__init__(raison)
        self.prevu = prevu


@dataclass(eq=False)
class Doc:
    collection: dict
    cle: Any
    data: dict
    ecrit: dict | None = None       # ce que la base en connaît
    vivant: bool = True


@dataclass(eq=False)
class Noeud:
    """Ce qu'un alias désigne : un document, un élément imbriqué, ou une référence dans une liste (`valeur`)."""
    origine: str
    doc: Doc | None                 # None : élément imbriqué dont le contenant n'est pas encore connu
    data: dict
    champs: list[dict]
    parent: "Noeud | None" = None
    champ: dict | None = None       # champ du parent qui le porte
    valeur: Any = None


def _parcourir(champs: list[dict], data: dict):
    """(champs, valeurs) de l'objet et de chaque élément qu'il contient."""
    yield champs, data
    for x in champs:
        if x["nature"] == "objets" and x["nom"] in data:
            for e in data[x["nom"]] if x["multiple"] else [data[x["nom"]]]:
                yield from _parcourir(x["champs"], e)


def _lire(data: Any, chemin: str) -> list:
    """Valeurs à ce chemin, listes traversées."""
    ici = [data]
    for nom in chemin.split("."):
        ici = [x for d in ici if isinstance(d, dict) and nom in d for x in (d[nom] if isinstance(d[nom], list) else [d[nom]])]
    return ici


def _normal(v: Any, t: dict) -> Any:
    """Forme JSON annoncée en tête de module ; une valeur qui n'est pas du type reste telle quelle."""
    base = t["base"]
    try:
        if base in ("entier", "grand_entier", "flottant", "decimal") and not isinstance(v, bool):
            d = Decimal(str(v))
            if base == "flottant":
                return float(d)
            if base == "decimal":
                e = int(t["echelle"] or 0)
                return f"{d.quantize(Decimal(1).scaleb(-e)) if -d.as_tuple().exponent < e else d:f}"
            return int(d) if d == d.to_integral_value() else v
        if base in ("date_heure", "date_heure_fuseau"):
            return datetime.fromisoformat(str(v)).isoformat()
        if base == "booleen" and isinstance(v, str):
            return {"vrai": True, "true": True, "faux": False, "false": False}.get(v.lower(), v)
    except (InvalidOperation, ValueError, OverflowError, TypeError):
        return v
    return v if base in ("booleen", "json", "entier", "grand_entier", "flottant", "decimal") else str(v)


def _du_type(v: Any, t: dict) -> bool:
    base = t["base"]
    if base in ("entier", "grand_entier"):
        return isinstance(v, int) and not isinstance(v, bool) and -(2 ** (31 if base == "entier" else 63)) <= v < 2 ** (31 if base == "entier" else 63)
    if base in ("flottant", "booleen"):
        return isinstance(v, bool if base == "booleen" else float)
    try:
        lire(v, base)
        return base not in ("uuid",) or bool(uuid.UUID(v))
    except (ValueError, TypeError, AttributeError):
        return False


def _deborde(d: Decimal, t: dict) -> bool:
    """Trop de chiffres avant ou après la virgule."""
    e = int(t["echelle"] or 0)
    return -d.normalize().as_tuple().exponent > e or abs(d) >= Decimal(10) ** (int(t["precision"]) - e)


class Traduction:
    """Un cas : les documents tels que l'application les tient, et les écritures qui y mènent."""

    def __init__(self, mpd: dict) -> None:
        self.mpd, self.docs, self.alias, self.ops = mpd, [], {}, []
        self.auteurs: list[Doc] = []        # document de chaque opération de la phase en cours
        self.types_dits: list[tuple[Noeud, str, str]] = []
        self.places: dict[str, tuple[dict, dict | None, list[dict]]] = {}      # origine -> (collection, champ qui la porte, champs)
        self.listes: dict[str, tuple[dict, dict]] = {}                          # association gardée en liste de références
        for c in mpd["collections"]:
            self.places[c["origine"]] = (c, None, c["champs"])
            self._placer(c, c["champs"])

    def _placer(self, c: dict, champs: list[dict]) -> None:
        for x in champs:
            if x["nature"] == "objets":
                self.places[x["origine"]] = (c, x, x["champs"])
                self._placer(c, x["champs"])
            elif x["nature"] == "reference" and x["multiple"]:
                self.listes[x["origine"]] = (c, x)

    # --- étapes -----------------------------------------------------------------
    def etape(self, e: dict, refusee: bool = False) -> None:
        """`refusee` : la base doit la refuser, l'application n'écrit donc rien à sa suite."""
        if "inserer" in e:
            self.inserer(e["inserer"], e["alias"], e["valeurs"])
        else:
            nom = e.get("modifier") or e["supprimer"]
            if (n := self.alias.get(nom)) is None:
                raise Ecart(f"alias inconnu : {nom}")
            if n.doc is not None and not n.doc.vivant:
                raise Ecart(f"{nom} est déjà supprimé, l'étape ne toucherait rien")
            if "supprimer" in e:
                self.supprimer(n, refusee)
            else:
                self.modifier(n, e["valeurs"])
        if not refusee:
            for d in self.docs:
                if d.vivant and d.ecrit is not None:
                    self.completer(d)
                    if d.data != d.ecrit:
                        self.ecrire(d)

    def inserer(self, i: str, nom: str, valeurs: dict) -> None:
        if i in self.listes and i not in self.places:
            return self._lier(i, nom, valeurs)
        if i not in self.places:
            raise Ecart(f"{i} n'a pas de place dans le plan")
        c, champ, champs = self.places[i]
        n = Noeud(i, None, {}, champs, champ=champ)
        if champ is None:
            n.doc = Doc(c, None, n.data)
        n.parent = self.remplir(n, valeurs, True)
        if champ is None:
            n.doc.cle = n.doc.cle if c["cle"]["nature"] == "metier" else self._cle(c, nom)
            if n.doc.cle is None:
                raise Ecart(f"{c['nom']} : un document a toujours une clé, l'écrire sans elle est impossible", "sans_objet")
            self.docs.append(n.doc)
        elif n.parent is not None:
            self._attacher(n)
        self.alias[nom] = n
        if n.doc is not None:
            self.completer(n.doc), self.ecrire(n.doc, dedans=champ is not None)

    def _cle(self, c: dict, nom: str) -> str:
        graine = f"{c['nom']}/{nom}/{len(self.docs)}"
        if c["cle"]["nature"] == "natif":
            return hashlib.sha256(graine.encode()).hexdigest()[:24]
        return str(uuid.uuid5(uuid.NAMESPACE_URL, graine))

    def _attacher(self, n: Noeud) -> None:
        p, x = n.parent, n.champ
        n.doc = p.doc
        if not x["multiple"]:
            if x["nom"] in p.data:
                raise Ecart(f"{p.doc.collection['nom']}.{x['nom']} : la forme du document n'a qu'une place, un second élément ne peut pas s'écrire",
                            "sans_objet")
            p.data[x["nom"]] = n.data
        else:
            p.data.setdefault(x["nom"], []).append(n.data)

    def _lier(self, rel: str, nom: str, valeurs: dict) -> None:
        """Association sans élément à elle : une référence de plus dans la liste du contenant."""
        c, x = self.listes[rel]
        visee, contenant = None, None
        for k, v in valeurs.items():
            if (n := self.alias.get(v)) is None:
                raise Ecart(f"{rel} : alias inconnu : {v}" if v is not None else f"{rel} : un lien sans {k} n'est pas un lien, la liste ne peut pas "
                            "garder de vide", "non_joue" if v is not None else "sans_objet")
            vers = k == x["reference"]["patte"] or simple(k) == simple(x["reference"]["patte"]) or not self._porte(n, x)
            if vers and visee is None:
                visee = n
            elif contenant is None:
                contenant = n
        if visee is None or contenant is None:
            raise Ecart(f"{rel} : les deux côtés du lien ne se retrouvent pas dans le plan")
        p = self._porte(contenant, x)
        if p is None:
            raise Ecart(f"{rel} : le contenant attendu est dans {c['nom']}")
        if not p.doc.vivant:
            raise Ecart(f"{rel} : le document qui garde la liste est supprimé")
        cle = self._designer(visee, x, rel)
        p.data.setdefault(x["nom"], []).append(cle)
        self.alias[nom] = Noeud(rel, p.doc, {}, [], p, x, cle)
        self.completer(p.doc), self.ecrire(p.doc, dedans=True)

    @staticmethod
    def _porte(n: Noeud, x: dict) -> Noeud | None:
        """L'élément désigné, ou l'un de ses contenants, qui a ce champ."""
        while n is not None and not any(y is x for y in n.champs):
            n = n.parent
        return n

    def _designer(self, n: Noeud, x: dict, ref: str) -> Any:
        """Clé du document désigné. Un sous-type a celle de son parent."""
        p = n
        while p.parent is not None and p.champ["nature"] == "objets" and p.champ["via"].startswith("SPE"):
            p = p.parent
        if p.doc is None or p.parent is not None or p.doc.collection["nom"] != x["reference"]["collection"]:
            raise Ecart(f"{ref} attend un document de {x['reference']['collection']}, l'alias désigne autre chose")
        return p.doc.cle

    def remplir(self, n: Noeud, valeurs: dict, neuf: bool) -> Noeud | None:
        """Écrit les valeurs dans l'élément ; rend le contenant qu'elles désignent."""
        parent, dites = None, set()
        cle = n.doc.collection["cle"] if n.doc and n.parent is None and n.champ is None else {"origines": []}
        for k, v in valeurs.items():
            if k.startswith("ATT-"):
                if k in cle["origines"]:
                    v = None if v is None else _normal(v, cle["type"])
                    if not neuf and v != n.doc.cle:
                        raise Ecart(f"{n.doc.collection['nom']} : {k} est la clé du document, elle ne se modifie pas ; il faudrait le recréer")
                    n.doc.cle = v
                    continue
                x = next((x for x in n.champs if x["origine"] == k and x["nature"] == "donnee"), None)
                if x is None:
                    raise Ecart(f"{k} n'est pas une donnée de {n.origine} dans le plan")
                if x.get("calcul"):
                    raise Ecart(f"{k} est calculée par l'application, le cas ne donne pas sa valeur")
                dites.add(x["nom"])
                self._mettre(n.data, x["nom"], None if v is None else _normal(v, x["type"]))
                continue
            vise = self.alias.get(v) if isinstance(v, str) else None
            if k.startswith("SPE-") and not (n.champ and n.champ.get("via") == k):
                if v is not None:
                    self.types_dits.append((n, k, v))       # la présence du sous-objet dit le sous-type
                continue
            x = self._reference(n, k, vise)
            if x is not None:
                if v is not None and vise is None:
                    raise Ecart(f"{k} : alias inconnu : {v}")
                self._mettre(n.data, x["nom"], None if v is None else self._designer(vise, x, k))
                continue
            dedans = next((x for x in n.champs if x["nature"] == "objets" and x["via"] == k), None)
            if dedans and vise is not None and vise.doc is None and vise.champ is dedans:     # l'élément visé attendait ce contenant
                if n.doc is None:
                    raise Ecart(f"{k} : deux éléments imbriqués attendent leur contenant")
                vise.parent = n
                self._attacher(vise)
                continue
            if n.champ is not None and n.champ["nature"] == "objets":
                if v is None:
                    continue        # sans contenant : dit plus loin
                p = vise and self._porte(vise, n.champ)
                if p is None or p.doc is None:
                    raise Ecart(f"{k} : le contenant de {n.origine} ne se retrouve pas" if vise else f"{k} : alias inconnu : {v}")
                if not p.doc.vivant:
                    raise Ecart(f"{k} : le document qui le contiendrait est supprimé ; un élément imbriqué ne vit que dans le sien", "sans_objet")
                if not neuf and p is not n.parent:
                    raise Ecart(f"{k} : passer un élément imbriqué d'un document à un autre demande deux écritures, le cas n'en dit qu'une")
                parent = p
                continue
            raise Ecart(f"{k} : lien introuvable ou ambigu dans {n.origine}")
        if neuf:
            for x in n.champs:
                if x["nature"] in ("donnee", "technique") and x.get("defaut") and x["nom"] not in dites:
                    d = x["defaut"]
                    n.data[x["nom"]] = _normal(d["valeur"] if "valeur" in d else FONCTIONS.get(d["fonction"]) or str(uuid.uuid5(
                        uuid.NAMESPACE_URL, f"{n.origine}/{x['nom']}/{len(self.docs)}/{len(self.alias)}")), x["type"])
                    if x["type"]["base"] == "date_heure_fuseau" and "fonction" in d:
                        n.data[x["nom"]] += "+00:00"
            if n.champ is not None and parent is None and any(k == n.champ.get("via") or not k.startswith(("ATT-", "SPE-")) for k, v in valeurs.items() if v is None):
                raise Ecart(f"{n.origine} vit dans son contenant : sans lui, il ne peut pas s'écrire", "sans_objet")
        return parent if neuf else n.parent

    @staticmethod
    def _mettre(data: dict, nom: str, v: Any) -> None:
        """Vide : champ absent, jamais null."""
        if v is None:
            data.pop(nom, None)
        else:
            data[nom] = v

    def _reference(self, n: Noeud, k: str, vise: Noeud | None) -> dict | None:
        """Champ de référence que cette clé désigne : association, rôle, ou entité visée."""
        siennes = [x for x in n.champs if x["nature"] == "reference" and not x["multiple"]]
        if k.startswith("REL-"):
            trouves = [x for x in siennes if x["origine"] == k]
        else:
            trouves = [x for x in siennes if x["reference"]["patte"] == k] or [
                x for x in siennes if not k.startswith("ENT-") and simple(x["reference"]["patte"]) == simple(k)] or [
                x for x in siennes if k in self.places and self.places[k][1] is None and self.places[k][0]["nom"] == x["reference"]["collection"]
                and x["origine"] == n.origine and not (vise and n.champ and self._porte(vise, n.champ))]
        if len(trouves) > 1:
            raise Ecart(f"{k} : lien ambigu dans {n.origine}")
        return trouves[0] if trouves else None

    def modifier(self, n: Noeud, valeurs: dict) -> None:
        if n.champ is not None and n.champ["nature"] == "reference":
            raise Ecart(f"{n.origine} est une liste de références : un lien s'ajoute ou se retire, il ne se modifie pas")
        if n.doc is None:
            raise Ecart(f"{n.origine} : son contenant n'est pas connu")
        self.remplir(n, valeurs, False)
        for x in n.doc.collection["champs"]:
            if x["origine"] == "decision:version" and isinstance(n.doc.data.get(x["nom"]), int):
                n.doc.data[x["nom"]] += 1
        self.completer(n.doc), self.ecrire(n.doc, haut=self._haut(n, valeurs))

    @staticmethod
    def _haut(n: Noeud, valeurs: dict) -> list[str]:
        """Champs de premier niveau que l'étape réécrit, même à l'identique."""
        if n.parent is None:
            return [x["nom"] for x in n.champs if x["origine"] in valeurs]
        while n.parent.parent is not None:
            n = n.parent
        return [n.champ["nom"]]

    def supprimer(self, n: Noeud, refusee: bool) -> None:
        if n.doc is None:
            raise Ecart(f"{n.origine} : son contenant n'est pas connu")
        if n.parent is not None:
            nom, haut = n.champ["nom"], self._haut(n, {})
            if n.champ["multiple"]:
                liste = n.parent.data.get(nom, [])
                k = next((k for k, x in enumerate(liste) if (x == n.valeur if n.champ["nature"] == "reference" else x is n.data)), None)
                if k is None:
                    raise Ecart(f"{n.origine} est déjà retiré, l'étape ne toucherait rien")
                del liste[k]
                if not liste:
                    del n.parent.data[nom]
            elif n.parent.data.pop(nom, None) is None:
                raise Ecart(f"{n.origine} est déjà retiré, l'étape ne toucherait rien")
            self.completer(n.doc), self.ecrire(n.doc, haut=haut)
            return
        if not refusee:
            self._suivre(n.doc)
        self._oter(n.doc)

    def _oter(self, d: Doc) -> None:
        d.vivant = False
        self.ops.append(Operation("supprimer", d.collection["nom"], d.cle)), self.auteurs.append(d)

    def _suivre(self, d: Doc) -> None:
        """Ce que l'application fait avant de supprimer : cascade, ou lien vidé. « interdire » : rien, le cas dit si le modèle l'accepte."""
        d.vivant = False        # jamais deux fois
        for autre in [x for x in self.docs if x.vivant]:
            emporte = False
            for champs, data in list(_parcourir(autre.collection["champs"], autre.data)):
                for x in (x for x in champs if x["nature"] == "reference" and x["reference"]["collection"] == d.collection["nom"] and x["nom"] in data):
                    action, v = x["reference"]["suppression"], data[x["nom"]]
                    if action == "interdire" or not (d.cle in v if x["multiple"] else d.cle == v):
                        continue
                    if x["multiple"]:
                        self._mettre(data, x["nom"], [y for y in v if y != d.cle] or None)
                    elif action == "annuler":
                        del data[x["nom"]]
                    elif data is autre.data:
                        emporte = True
                    else:
                        self._retirer_element(autre, data)
            if emporte:
                self._suivre(autre), self._oter(autre)
            elif autre.data != autre.ecrit:
                self.completer(autre), self.ecrire(autre)

    @staticmethod
    def _retirer_element(d: Doc, element: dict) -> None:
        for champs, data in list(_parcourir(d.collection["champs"], d.data)):
            for x in (x for x in champs if x["nature"] == "objets" and x["nom"] in data):
                v = data[x["nom"]]
                if v is element:
                    del data[x["nom"]]
                elif x["multiple"] and any(y is element for y in v):
                    v[:] = [y for y in v if y is not element]
                    if not v:
                        del data[x["nom"]]

    # --- ce que l'application calcule, puis l'écriture ------------------------------
    def completer(self, d: Doc) -> None:
        """Copies d'après l'original, puis calculs."""
        for champs, data in _parcourir(d.collection["champs"], d.data):
            for x in (x for x in champs if x["nature"] == "copie"):
                o = x["copie"]
                source = next((y for y in reversed(self.docs) if y.vivant and y.collection["nom"] == o["collection"] and y.cle == data.get(o["par"])), None)
                if source is None and data.get(o["par"]) is not None:
                    continue        # original supprimé : la copie garde sa dernière valeur
                valeurs = [] if source is None else [source.cle] if o["champ"] == "id" else _lire(source.data, o["champ"])
                self._mettre(data, x["nom"], valeurs[0] if valeurs else None)
            types = {x["nom"]: x["type"] for x in champs if "type" in x}
            for x in (x for x in champs if x.get("calcul")):
                def terme(chemin: str, data: dict = data) -> Decimal | None:
                    v = data.get(chemin.rpartition(".")[2])
                    try:
                        return None if v is None else Decimal(str(v))
                    except InvalidOperation:
                        return None
                v = calcul.arrondi(calcul.evaluer(x["calcul"], terme), types[x["nom"]])
                self._mettre(data, x["nom"], None if v is None else _normal(v, x["type"]))

    def ecrire(self, d: Doc, dedans: bool = False, haut: list[str] = ()) -> None:
        neuf, avant = copy.deepcopy(d.data), d.ecrit
        d.ecrit = neuf
        if avant is None:
            self.ops.append(Operation("inserer", d.collection["nom"], d.cle, copy.deepcopy(neuf))), self.auteurs.append(d)
        elif dedans and self.ops and self.auteurs[-1] is d and self.ops[-1].genre == "inserer":
            self.ops[-1].document = copy.deepcopy(neuf)     # un élément inséré juste après son contenant est écrit avec lui
        else:
            poser = {k: v for k, v in neuf.items() if k not in avant or avant[k] != v or type(avant[k]) is not type(v)}
            poser |= {k: neuf[k] for k in haut if k in neuf} if not poser else {}
            self.ops.append(Operation("modifier", d.collection["nom"], d.cle, copy.deepcopy(neuf), copy.deepcopy(poser), [k for k in avant if k not in neuf]))
            self.auteurs.append(d)


class Verdict:
    """Ce que la base doit faire d'un cas, d'après les garanties du plan."""

    def __init__(self, mpd: dict, garanties: dict[str, str]) -> None:
        self.mpd, self.garanties = mpd, garanties
        self.par_nom = {c["nom"]: c for c in mpd["collections"]}

    def champ(self, *natures: str, **k: str):
        """[(collection, chemin, champ)]"""
        def voir(c: dict, champs: list[dict], devant: str):
            for x in champs:
                if x["nature"] in natures and all(x.get(a) == v for a, v in k.items()):
                    yield c, devant + x["nom"], x
                if x["nature"] == "objets":
                    yield from voir(c, x["champs"], f"{devant}{x['nom']}.")
        return [y for c in self.mpd["collections"] for y in voir(c, c["champs"], "")]

    def general(self, genre: str, c: dict, chemin: str) -> Vise:
        return Vise(genre, "", c["nom"], chemin, self.mpd["garanties"].get(genre) or "application")

    def nommes(self, uniques: Callable[[dict], bool], regles: Callable[[dict], bool]) -> list[tuple[dict, dict, Vise]]:
        out = []
        for c in self.mpd["collections"]:
            for x in [u for u in c["uniques"] if uniques(u)] + [r for r in c["regles"] if regles(r)]:
                chemin = x.get("chemin") or x.get("cible") or x.get("gauche") or ", ".join(x.get("champs", []))
                out.append((c, x, Vise(x.get("type", "unique"), x["nom"], c["nom"], chemin, x["garantie"] or "application")))
        return out

    def viser(self, viole: dict, op: Operation, etape: dict) -> list[Vise]:
        return getattr(self, f"_{viole['nature']}")(viole["element"], viole.get("patte"), op, etape)

    def _cle(self, element: str, op: Operation) -> list[Vise]:
        c = self.par_nom[op.collection]
        return [Vise("cle", "", c["nom"], "id", self.garanties.get("cle", "application"))] if c["origine"] == element and c["cle"]["origines"] else []

    def _trier(self, trouves: list[tuple[dict, dict, Vise]], op: Operation) -> list[Vise]:
        """Un même élément du modèle donne parfois deux règles : celle que l'écriture enfreint vraiment."""
        if len(trouves) < 2:
            return [v for *_, v in trouves]
        document = {**op.document, "id": op.cle}

        def enfreint(x: dict) -> bool:
            if x.get("type") == "valeurs":
                return any(str(v) not in map(str, x["valeurs"]) for v in _lire(document, x["chemin"]))
            if x.get("type") == "cle_tableau":
                return self._doublon(document, x)
            return False
        locales = [v for c, x, v in trouves if c["nom"] == op.collection and enfreint(x)]
        return locales or [v for _, x, v in trouves if x.get("type") not in ("valeurs", "cle_tableau")] or [v for *_, v in trouves]

    @staticmethod
    def _doublon(document: dict, r: dict) -> bool:
        vus = []
        for e in _lire(document, r["chemin"]):
            v = [e] if not r["champs"] else [_lire(e, p)[0] if _lire(e, p) else None for p in r["champs"]]
            if v in vus and None not in v:
                return True
            vus.append(v)
        return False

    @staticmethod
    def sans_sous_type(document: dict, r: dict) -> bool:
        parent = r["enfants"][0]["chemin"].rpartition(".")[0]
        return any(all(e.get(x["chemin"].rpartition(".")[2]) is None for x in r["enfants"]) for e in (_lire(document, parent) if parent else [document]))

    @staticmethod
    def sous_types_enfreints(document: dict, r: dict) -> bool:
        """Le document écrit enfreint-il cette règle de sous-types ? Un sous-type n'y existe que par son sous-objet."""
        parent, d = r["enfants"][0]["chemin"].rpartition(".")[0], r["discriminant"]
        for e in _lire(document, parent) if parent else [document]:
            presents = [x for x in r["enfants"] if e.get(x["chemin"].rpartition(".")[2]) is not None]
            dit = e.get(d.rpartition(".")[2]) if d else None
            if r["exclusif"] and len(presents) > 1 or r["total"] and not presents or d and any(str(dit) != str(x["valeur"]) for x in presents):
                return True
        return False

    def _contrainte(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        out = self._trier(self.nommes(lambda u: i in u.get("contraintes", ()), lambda r: r["origine"] == i), op)
        if not out:
            raise Ecart(f"{i} : le plan n'a pas de règle qui en vienne ; si le plan est ancien, génère-le de nouveau")
        return out

    def _identifiant(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        # Une contrainte peut avoir la même unicité : `justifie_par` garde alors les deux.
        out = self._cle(i, op) or self._trier(self.nommes(lambda u: i in u["justifie_par"], lambda r: r["origine"] == i and r["type"] == "cle_tableau"), op)
        if not out:
            raise Ecart(f"{i} : aucun identifiant de cet élément dans le plan")
        return out

    def _maximum(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        if out := self._trier(self.nommes(lambda u: i in u["justifie_par"], lambda r: r["origine"] == i), op):
            return out
        if any(not x["multiple"] for *_, x in self.champ("reference", origine=i)):
            raise Ecart(f"{i} : le champ de référence n'a qu'une place, un second lien ne peut pas s'écrire", "sans_objet")
        raise Ecart(f"{i} : aucune règle du plan ne porte ce maximum")

    def _obligation(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        if i.startswith("ATT-"):
            return [self.general("obligation", c, p) for c, p, x in self.champ("donnee", origine=i)]
        siennes = [(c, p, x) for c, p, x in self.champ("reference", origine=i) if patte in (None, x["reference"]["patte"]) or x["multiple"]]
        seules = [(c, p) for c, p, x in siennes if not x["multiple"] and x["obligatoire"]]
        if seules:
            return [self.general("obligation", c, p) for c, p in seules]
        listes = [(c, p) for c, p, x in siennes + self.champ("objets", via=i) if x["obligatoire"]]
        if listes:
            return [self.general("minimum_imbrique", c, p) for c, p in listes]
        raise Ecart(f"{i} : la base ne sait pas exiger au moins un lien, l'application le contrôle", "application")

    def _lien(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        siennes = [(c, p) for c, p, x in self.champ("reference", origine=i) if patte in (None, x["reference"]["patte"]) or x["multiple"]]
        if not siennes:
            raise Ecart(f"{i} : l'élément lié vit dans son contenant, ce lien ne peut ni manquer ni se casser", "sans_objet")
        return [self.general("suppression" if "supprimer" in etape else "reference", c, p) for c, p in siennes]

    def _format(self, i: str, patte: str | None, op: Operation, etape: dict) -> list[Vise]:
        """Le type ou la longueur ; une valeur hors de sa liste est aussi refusée par la règle de liste."""
        out, document = [], {**op.document, "id": op.cle}
        chemins = {(c["nom"], p) for c, p, _ in self.champ("donnee", origine=i)} | {(c["nom"], "id") for c in self.mpd["collections"] if i in c["cle"]["origines"]}
        listes = [v for c, x, v in self.nommes(lambda u: False, lambda r: r["type"] == "valeurs") if (c["nom"], x["chemin"]) in chemins
                  and c["nom"] == op.collection and any(str(y) not in map(str, x["valeurs"]) for y in _lire(document, x["chemin"]))]
        types = [(c, p, x["type"]) for c, p, x in self.champ("donnee", origine=i)] + [
            (c, "id", c["cle"]["type"]) for c in self.mpd["collections"] if i in c["cle"]["origines"]]
        if not types:
            raise Ecart(f"{i} n'est pas un champ du plan")
        for c, p, t in types:
            for v in _lire(document, p) if c["nom"] == op.collection else []:
                if not _du_type(v, t):
                    out.append(self.general("type", c, p))
                elif t["base"] == "texte" and t["longueur"] and len(v) > t["longueur"]:
                    out.append(self.general("longueur", c, p))
                elif t["base"] == "decimal" and t["precision"] and _deborde(Decimal(v), t):
                    # Aucune des trois bases ne compte les chiffres d'un décimal (conception, 6.2).
                    out.append(Vise("precision", "", c["nom"], p, "application"))
        out = list(dict.fromkeys(out))
        if not listes + out:
            raise Ecart(f"{i} : la valeur du cas a le bon format d'après le plan, rien ne la refuserait")
        return listes + out

    def incomplets(self, ops: list[Operation]) -> str | None:
        """Un document écrit sans sa liste ou son sous-type obligatoire, que la base refuserait avant l'étape testée."""
        for op in (op for op in ops if op.genre != "supprimer"):
            for r in self.par_nom[op.collection]["regles"]:
                if r["type"] == "sous_type" and r["total"] and r["garantie"] in TENUS and self.sans_sous_type(op.document, r):
                    return (f"la base refuse ce que le cas suppose : {op.collection} {op.cle} écrit sans aucun de ses sous-types ({r['nom']}) ; "
                            "ajoute-le juste après l'élément")
            if self.mpd["garanties"]["minimum_imbrique"] not in TENUS:
                continue
            for champs, data in _parcourir(self.par_nom[op.collection]["champs"], op.document):
                for x in champs:
                    if x["obligatoire"] and (x["nature"] == "objets" or x.get("multiple")) and x["nom"] not in data:
                        return (f"la base refuse ce que le cas suppose : {op.collection} {op.cle} écrit sans {x['nom']} ; ajoute cet élément juste "
                                "après son contenant")
        return None


def _un(mpd: dict, exemples: dict, cas: dict, verdict: Verdict) -> Cas:
    out = Cas(cas["id"], cas["phrase"], cas["attendu"], "accepte")
    refuse, t = cas["attendu"] == "refuse", Traduction(mpd)
    try:
        for e in exemples["preparation"]:
            t.etape(e)
        out.preparation, t.ops, t.auteurs = t.ops, [], []
        for k, e in enumerate(cas["etapes"]):
            t.etape(e, refuse and k == len(cas["etapes"]) - 1)
        out.operations = t.ops
        for n, spe, enfant in t.types_dits:
            if n.doc.vivant and not any(x["nature"] == "objets" and x["origine"] == enfant and x["nom"] in n.data for x in n.champs) and not refuse:
                raise Ecart(f"{spe} : le cas annonce le sous-type {enfant}, sans jamais l'insérer ; le document ne peut pas le dire")
        if seuls := [a for a, n in t.alias.items() if n.doc is None]:
            raise Ecart(f"{', '.join(seuls)} : élément imbriqué sans contenant, il ne peut pas s'écrire", "sans_objet" if refuse else "non_joue")
        if refuse:
            if "viole" not in cas:
                raise Ecart("`viole` absent : rien ne dit quelle règle doit refuser, ni donc si la base la tient")
            if not t.ops:
                raise Ecart("la dernière étape n'écrit rien")
            vises = verdict.viser(cas["viole"], t.ops[-1], cas["etapes"][-1])
            regles = [r for r in verdict.par_nom[t.ops[-1].collection]["regles"] if r["type"] == "sous_type" and r["nom"] in {v.nom for v in vises}]
            if regles and all(v.genre == "sous_type" for v in vises) and not any(verdict.sous_types_enfreints(t.ops[-1].document, r) for r in regles):
                raise Ecart(f"{cas['viole']['element']} : dans un document, seul le sous-objet dit le sous-type ; cette écriture n'enfreint rien", "sans_objet")
            tenus = [v for v in vises if v.garantie in TENUS]
            if not vises:
                raise Ecart(f"{cas['viole']['element']} : aucun champ du plan ne correspond")
            out.vise = tuple(tenus or vises)
            if not tenus:
                if all(v.garantie == "structure" for v in vises):
                    raise Ecart("la forme du document exclut ce cas", "sans_objet")
                quoi = ", ".join(dict.fromkeys(v.nom or f"{v.genre} de {v.collection}.{v.chemin}" for v in vises))
                raise Ecart(f"{quoi} : la base ne tient pas cette règle, l'application la contrôle", "application")
            out.prevu = "refuse"
    except Ecart as exc:
        out.prevu, out.raison = exc.prevu, str(exc)
        if refuse and exc.prevu == "non_joue" and not str(exc).startswith("`viole`"):
            out.vise = ()
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
        out.prevu, out.raison = "non_joue", f"traduction interrompue : {type(exc).__name__} {exc}"
    if out.prevu in ("accepte", "refuse", "application"):
        # L'écriture refusée peut manquer d'une liste : c'est peut-être justement ce qu'elle enfreint.
        sauf = out.prevu == "refuse" and all(v.genre in ("minimum_imbrique", "sous_type") for v in out.vise)
        if dit := verdict.incomplets([*out.preparation, *(out.operations[:-1] if sauf else out.operations)]):
            out.prevu, out.raison = "non_joue", dit
    # Changer le sous-type annoncé ne change rien au document : MongoDB refuse une modification vide.
    out.preparation, out.operations = ([op for op in ops if op.genre != "modifier" or op.poser or op.retirer] for ops in (out.preparation, out.operations))
    if out.prevu in ("accepte", "application") and not out.operations:
        out.prevu, out.raison = "sans_objet", "ces étapes ne changent rien dans les documents"
    if out.prevu in ("sans_objet", "non_joue"):
        out.preparation, out.operations = [], []
    return out


def traduire(mpd: dict, exemples: dict, garanties: dict[str, str] | None = None) -> list[Cas]:
    """Un `Cas` par cas de `exemples["cas"]`. Déterministe ; ne modifie rien."""
    verdict = Verdict(mpd, garanties or {})
    return [_un(mpd, exemples, cas, verdict) for cas in exemples["cas"]]


def convertir(mpd: dict, collection: str, document: dict, f: Callable[[dict, Any], Any]) -> dict:
    """Le document, chaque valeur simple remplacée par `f(type, valeur)`, `type` étant celui du plan. Marche aussi sur `Operation.poser`.

    Si `f` lève ValueError, TypeError ou ArithmeticError, la valeur reste telle quelle : la base la jugera. La clé se convertit avec `type_cle`."""
    def une(t: dict, v: Any) -> Any:
        try:
            return f(t, v)
        except (ValueError, TypeError, ArithmeticError):
            return v

    def objet(champs: list[dict], data: dict) -> dict:
        out, par_nom = {}, {x["nom"]: x for x in champs}
        for k, v in data.items():
            x = par_nom[k]
            de = (lambda e, x=x: objet(x["champs"], e)) if x["nature"] == "objets" else (lambda e, x=x: une(x["type"], e))
            out[k] = [de(e) for e in v] if x.get("multiple") else de(v)
        return out
    return objet(next(c for c in mpd["collections"] if c["nom"] == collection)["champs"], document)


def type_cle(mpd: dict, collection: str) -> dict:
    """Type de la clé : {"base": "uuid" | "natif" | type de la donnée, …}."""
    c = next(c for c in mpd["collections"] if c["nom"] == collection)["cle"]
    return c.get("type") or {"base": c["nature"], "longueur": None, "precision": None, "echelle": None}
