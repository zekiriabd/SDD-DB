"""Fidélité du plan des documents : relit le schéma neutre face au modèle validé et aux décisions. Sans IA.

Écrit à part du code qui construit le schéma, et sans rien en reprendre : une erreur de l'un ne se cache pas dans l'autre.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, NamedTuple

TENUS = ("base", "structure")
CLES_VALEUR = ("dynamodb",)
DOCUMENTS = ("mongodb", "firestore")
# Poids d'une valeur pleine, relevé dans la documentation de chaque base, et surcoûts : par texte, par champ, par boîte (document, objet ou
# liste) et par élément de liste. Recopié ici exprès : la relecture ne reprend rien du code qu'elle vérifie.
VALEURS = {
    "mongodb": {"entier": 8, "grand_entier": 8, "flottant": 8, "decimal": 16, "booleen": 1, "date": 8, "date_heure": 8, "date_heure_fuseau": 37,
                "heure": 20, "uuid": 41, "natif": 12},
    "firestore": {"entier": 8, "grand_entier": 8, "flottant": 8, "booleen": 1, "date": 8, "date_heure": 8, "date_heure_fuseau": 33, "heure": 16,
                  "uuid": 37, "natif": 21},
    "dynamodb": {"entier": 8, "grand_entier": 12, "flottant": 11, "decimal": 21, "booleen": 1, "date": 10, "date_heure": 26, "date_heure_fuseau": 32,
                 "heure": 15, "uuid": 36}}
SURCOUTS = {"mongodb": (5, 2, 5, 2), "firestore": (1, 1, 32, 0), "dynamodb": (0, 1, 3, 1)}
TAILLES_MAX = {"mongodb": 16_777_216, "firestore": 1_048_576, "dynamodb": 409_600}
# Limites relevées dans la documentation, recopiées exprès : champs d'un index, index d'une collection (clé et unicités comprises pour MongoDB).
BORNES = {"mongodb": {"champs": 32, "index": 64}, "firestore": {"champs": 100, "composites": 1000, "entrees": 40_000},
          "dynamodb": {"champs": 8, "index": 20, "tri": 4, "nom": 3, "octets_partition": 2048, "octets_tri": 1024}}
GENERALES = {"obligation": "obligatoires", "type": "types", "longueur": "longueurs", "structure_fermee": "champ inconnu",
             "minimum_imbrique": "minimum", "maximum_imbrique": "maximum"}
# Champs techniques de chaque décision : (nom sans séparateur, type, longueur, obligatoire, valeur par défaut, seulement si l'auteur est voulu).
TECHNIQUES = {
    "creation": [("creele", "date_heure", None, True, {"fonction": "maintenant"}, False), ("creepar", "texte", 100, False, None, True)],
    "modification": [("modifiele", "date_heure", None, False, None, False), ("modifiepar", "texte", 100, False, None, True)],
    "suppression_logique": [("supprimele", "date_heure", None, False, None, False), ("supprimepar", "texte", 100, False, None, True)],
    "version": [("version", "entier", None, True, {"valeur": 1}, False)],
    "societe": [("societe", "texte", 50, False, None, False)]}
ACTIONS = {"interdire": ("refuser",), "cascade": ("supprimer aussi", "retirer"), "annuler": ("vider", "retirer")}


class Element(NamedTuple):
    """Une entité ou une association trouvée dans le schéma. `boite` : le champ qui la porte, ou None à la racine."""
    collection: dict
    chemin: str
    boite: dict | None
    dans: str | None        # élément qui la contient
    champs: list[dict]
    liste: str | None


class Champ(NamedTuple):
    collection: dict
    chemin: str
    champ: dict
    element: str


class Relecture:
    def __init__(self, mcd: dict, dico: dict, mpd: dict, decisions: dict, exemples: dict, famille: str | None = None,
                 garanties: dict | None = None, regles: dict | None = None) -> None:
        self.famille, self.table, self.regles = famille, garanties, (regles or {}).get("regles", [])
        self.base = (decisions.get("moteur") or {}).get("nom") or "autre"
        self.vus: set[int] = set()              # unicités et règles que le modèle demande
        self.preuves: dict[int, set[str]] = {}  # unicité -> ce qui la demande
        self.mcd, self.mpd, self.dec, self.exemples = mcd, mpd, decisions, exemples
        self.dico = {a["id"]: a for a in dico["donnees"]}
        self.rels = {r["id"]: r for r in mcd["associations"]}
        self.noms = {x["id"]: x["nom"] for x in mcd["entites"] + mcd["associations"]}
        self.elements: dict[str, list[Element]] = {}
        self.natures: dict[str, list[Champ]] = {k: [] for k in ("donnee", "reference", "copie", "technique")}
        for c in mpd["collections"]:
            self._visiter(Element(c, "", None, None, c["champs"], None), c["origine"])
        documents = decisions.get("documents") or {}
        self.liens = documents.get("liens", [])
        self.copies = documents.get("copies", [])
        self.formes = {l["association"]: l for l in self.liens}
        self.parents = {i: s["parent"] for s in mcd.get("specialisations", []) for i in s["enfants"]}
        self.pb: list[str] = []

    def _visiter(self, e: Element, origine: str) -> None:
        self.elements.setdefault(origine, []).append(e)
        for x in e.champs:
            chemin = f"{e.chemin}.{x['nom']}" if e.chemin else x["nom"]
            if x["nature"] == "objets":
                self._visiter(Element(e.collection, chemin, x, origine, x["champs"], chemin if x["multiple"] else e.liste), x["origine"])
            else:
                self.natures[x["nature"]].append(Champ(e.collection, chemin, x, origine))

    def dire(self, element: str, message: str) -> None:
        self.pb.append(f"{element} {self.noms[element]} : {message}" if element in self.noms else f"{element} : {message}")

    # --- 1 et 3 : places et formes ---------------------------------------------------
    def _cotes(self, r: dict) -> tuple[int | None, int | None]:
        """(patte qui n'a qu'un élément en face, patte en face), ou (None, None) pour plusieurs à plusieurs."""
        p = r["pattes"]
        seuls = [i for i, x in enumerate(p) if x["max"] == "1"] if len(p) == 2 else []
        if not seuls:
            return None, None
        ici = max(seuls, key=lambda i: (p[i]["min"], -i))       # deux côtés à 1 : l'obligatoire, sinon le premier
        return ici, 1 - ici

    @staticmethod
    def _est(patte: dict, nom: str) -> bool:
        return nom in (patte.get("role"), patte["entite"])

    def attendus(self) -> None:
        """Place de chaque élément et références attendues, d'après le modèle et les décisions."""
        self.places: dict[str, tuple[str | None, str | None, int, int | None, bool]] = {   # (contenant, via, min, max, liste)
            e["id"]: (None, None, 0, None, False) for e in self.mcd["entites"]}
        for s in self.mcd.get("specialisations", []):
            for i in s["enfants"]:
                self.places[i] = (s["parent"], s["id"], 0, 1, False)
        self.refs: list[tuple[str, int, str, bool, bool, int | None]] = []      # (association, patte, porteur, liste, obligatoire, max)
        for r in self.mcd["associations"]:
            l, p, (ici, face) = self.formes.get(r["id"]), r["pattes"], self._cotes(r)
            if l is None:
                self.dire(r["id"], "aucune forme décidée")
                continue
            n = next((i for i, x in enumerate(p) if "dans" in l and self._est(x, l["dans"])), None)
            if l["forme"] == "collection":
                self.places[r["id"]] = (None, None, 0, None, False)
                self.refs += [(r["id"], i, r["id"], False, True, None) for i in range(len(p))]
            elif l["forme"] == "imbriquer" and n is not None:
                liste = p[n]["max"] == "n"
                self.places[p[1 - n]["entite"] if ici is not None else r["id"]] = (p[n]["entite"], r["id"], p[n]["min"], l.get("max") if liste else 1, liste)
                if ici is None:
                    self.refs.append((r["id"], 1 - n, r["id"], False, True, None))
            elif ici is not None:
                self.refs.append((r["id"], face, p[ici]["entite"], False, p[ici]["min"] == 1, None))
            elif n is not None:
                self.refs.append((r["id"], 1 - n, p[n]["entite"], True, p[n]["min"] == 1, l.get("max")))

    def verifier_places(self) -> None:
        for i, (contenant, via, mini, maxi, liste) in self.places.items():
            trouves = self.elements.get(i, [])
            if len(trouves) != 1:
                self.dire(i, f"une place attendue, {len(trouves)} trouvée(s)")
                continue
            e = trouves[0]
            if e.dans != contenant or (e.boite or {}).get("via") != via:
                self.dire(i, f"attendu {'dans ' + self.noms[contenant] if contenant else 'dans sa propre collection'}, trouvé ailleurs")
            elif e.boite and (e.boite["min"], e.boite["max"], e.boite["multiple"], e.boite["obligatoire"]) != (mini, maxi, liste, mini == 1):
                self.dire(i, f"de {mini} à {maxi} éléments attendus, de {e.boite['min']} à {e.boite['max']} dans le schéma")
        for i in self.elements.keys() - self.places.keys():
            self.dire(i, "a une place, alors que le modèle et les décisions ne lui en donnent pas")

    def racine(self, entite: str) -> str:
        while entite in self.parents:
            entite = self.parents[entite]
        return entite

    def type_cle(self, collection: dict) -> dict:
        c = collection["cle"]
        if c["nature"] == "metier" and c["origines"]:
            return self.type_de(self.dico[c["origines"][0]])
        if c["nature"] == "composee":
            return {"base": "texte", "longueur": self._longueur_composee(collection["origine"]), "precision": None, "echelle": None}
        return {"base": c["nature"], "longueur": None, "precision": None, "echelle": None}

    def _longueur_composee(self, origine: str) -> int | None:
        """Recalculée ici depuis le modèle : la clé de chaque parent, chaque donnée, et un signe entre deux."""
        ecrits = {"date": 10, "entier": 11, "grand_entier": 20, "uuid": 36}
        ident, total = next(e["identifiant"] for e in self.mcd["entites"] if e["id"] == origine), -1
        parents = [self.type_cle(c) for i in ident["relatif_a"] for c in self.mpd["collections"] if c["origine"] == i]
        for t in parents + [self.type_de(self.dico[a]) for a in ident["attributs"]]:
            n = t["longueur"] if t["base"] == "texte" else ecrits.get(t["base"])
            if n is None:
                return None
            total += int(n) + 1
        return total

    @staticmethod
    def type_de(a: dict) -> dict:
        return {"base": a["type"], **{k: a.get(k) for k in ("longueur", "precision", "echelle")}}

    def verifier_references(self) -> None:
        reste = list(self.natures["reference"])
        self.porteuses: dict[tuple[str, int], Champ] = {}
        for rel, n, porteur, liste, obligatoire, maxi in self.refs:
            patte = self.rels[rel]["pattes"][n]
            f = next((x for x in reste if x.champ["origine"] == rel and x.element == porteur
                      and x.champ["reference"]["patte"] == (patte.get("role") or patte["entite"])), None)
            if f is None:
                self.dire(rel, f"référence vers {self.noms[patte['entite']]} attendue dans {self.noms[porteur]}")
                continue
            reste.remove(f)
            self.porteuses[(rel, n)] = f
            ici, x = f"{f.collection['nom']}.{f.chemin}", f.champ
            cible = (self.elements.get(self.racine(patte["entite"])) or [None])[0]
            if (x["multiple"], x["obligatoire"], x["max"]) != (liste, obligatoire, maxi):
                self.dire(rel, f"{ici} : liste, obligation ou maximum différents du modèle et de la décision")
            if cible is None or cible.collection["nom"] != x["reference"]["collection"] or x["type"] != self.type_cle(cible.collection):
                self.dire(rel, f"{ici} : ne désigne pas la clé de {self.noms[patte['entite']]}")
            voulue = next((s["action"] for s in self.dec["suppressions"] if s["association"] == rel
                           and (s.get("patte") is None or self._est(patte, s["patte"]))), "interdire")
            if x["reference"]["suppression"] != voulue:
                self.dire(rel, f"{ici} : suppression « {x['reference']['suppression']} », « {voulue} » décidé")
        for f in reste:
            self.dire(f.champ["origine"], f"{f.collection['nom']}.{f.chemin} : référence que rien ne justifie")

    # --- 2 et 4 : données et copies ---------------------------------------------------
    def verifier_donnees(self) -> None:
        self.chemins: dict[str, tuple[Element, str]] = {}
        porteurs = {a: x["id"] for x in self.mcd["entites"] + self.mcd["associations"] for a in x["attributs"]}
        trouvees: dict[str, list[Champ]] = {}
        for f in self.natures["donnee"]:
            trouvees.setdefault(f.champ["origine"], []).append(f)
        for a, porteur in porteurs.items():
            d, e, siennes = self.dico[a], (self.elements.get(porteur) or [None])[0], trouvees.pop(a, [])
            if e and e.boite is None and a in e.collection["cle"]["origines"] and not siennes:
                self.chemins[a] = (e, e.collection["cle"]["champ"])
                continue
            if len(siennes) != 1 or siennes[0].element != porteur:
                self.dire(a, f"({d['nom']}) attendue une seule fois, dans {self.noms[porteur]}")
                continue
            f, x = siennes[0], siennes[0].champ
            self.chemins[a] = (e, f.chemin)
            defaut = {"valeur": d["defaut"]} if isinstance(d["defaut"], (str, int, float)) else d["defaut"]
            for mot, trouve, voulu in (("type", x["type"], self.type_de(d)), ("caractère obligatoire", x["obligatoire"], d["obligatoire"]),
                                       ("valeur par défaut", x["defaut"], defaut)):
                if trouve != voulu:
                    self.dire(a, f"{f.collection['nom']}.{f.chemin} : {mot} : écart avec le dictionnaire")
        for a in trouvees:
            self.dire(a, "donnée que le modèle ne place nulle part")
        for a, (_, chemin) in self.chemins.items():
            x = next((f.champ for f in self.natures["donnee"] if f.champ["origine"] == a), {})
            if x.get("calcul") != self._calcul(self.dico[a].get("calcul")):
                self.dire(a, f"{chemin} : calcul différent du dictionnaire")

    def _calcul(self, e: Any) -> Any:
        if isinstance(e, dict):
            return {"operation": e["operation"], "termes": [self._calcul(t) for t in e["termes"]]}
        if isinstance(e, str):
            return {"colonne": self.chemins[e][1] if e in self.chemins else None, "base": self.dico[e]["type"]}
        return e

    def verifier_copies(self) -> None:
        reste = list(self.natures["copie"])
        for c in self.copies:
            par = [f for (rel, _), f in self.porteuses.items() if rel == c["par"] and f.element == c["dans"]]
            f = next((x for x in reste if x.champ["origine"] == c["donnee"] and x.element == c["dans"]
                      and x.champ["copie"]["par"] in [y.champ["nom"] for y in par]), None)
            if f is None or c["donnee"] not in self.chemins:
                self.dire(c["donnee"], f"copie décidée dans {self.noms.get(c['dans'], c['dans'])}, absente du schéma")
                continue
            reste.remove(f)
            lien, a, (e, chemin) = next(y for y in par if y.champ["nom"] == f.champ["copie"]["par"]), self.dico[c["donnee"]], self.chemins[c["donnee"]]
            voulue = {"collection": e.collection["nom"], "champ": chemin, "par": lien.champ["nom"], "mise_a_jour": c["mise_a_jour"]}
            if f.champ["copie"] != voulue or f.champ["type"] != self.type_de(a) or f.champ["obligatoire"] != (a["obligatoire"] and lien.champ["obligatoire"]):
                self.dire(c["donnee"], f"{f.collection['nom']}.{f.chemin} : copie différente de l'original ou de la décision")
        for f in reste:
            self.dire(f.champ["origine"], f"{f.collection['nom']}.{f.chemin} : recopiée sans décision")

    # --- 5 : clés et identifiants -------------------------------------------------------
    def _voir(self, trouves: list[dict], par: Any = ()) -> bool:
        """Retient la règle qui répond à la demande : ce que rien ne demande se verra à la fin."""
        for x in trouves[:1]:
            self.vus.add(id(x))
            self.preuves.setdefault(id(x), set()).update(par)
        return bool(trouves)

    def _unique(self, e: Element, chemins: set[str], si: dict | None = None, par: Any = ()) -> bool:
        return not si and chemins == {"id"} or self._voir([u for u in e.collection["uniques"] if set(u["champs"]) == chemins and u.get("si") == si], par)

    def _tableau(self, e: Element, liste: str, noms: set[str], si: dict | None = None) -> bool:
        return self._voir([r for r in e.collection["regles"] if r["type"] == "cle_tableau" and r["chemin"] == liste and set(r["champs"]) == noms
                           and r.get("si") in (None, si)])      # sans condition, elle tient aussi celle qui en a une

    def tenue(self, e: Element, chemins: set[str], dedans: bool, si: dict | None = None, par: Any = ()) -> bool:
        """Une unicité est tenue dans toute la collection et dans chaque liste ; ou chez chaque contenant, si elle comprend le lien vers lui.

        Ce qu'un contenant peut avoir se lit dans le modèle et les décisions, pas dans le schéma relu.
        """
        if not dedans:
            return self._unique(e, chemins, si, par) and (e.liste is None or chemins == {"id"} or self._tableau(
                e, e.liste, {c[len(e.liste) + 1:] for c in chemins}, si))
        references = next((m for r, _, _, liste, _, m in self.refs if liste and e.boite is None and (r, e.chemin) in {
            (f.champ["origine"], f.chemin) for f in self.natures["reference"]}), None)
        plusieurs = references is not None or self.places[e.boite["origine"]][4]
        if plusieurs and not chemins:
            return bool(si) and self._voir([r for r in e.collection["regles"] if r["type"] == "maximum" and (
                r["chemin"], r["portee"], r["max"], r.get("si")) == (e.chemin, "liste", 1, si)])
        return self._tableau(e, e.chemin, set() if references is not None else {c.rpartition(".")[2] for c in chemins}, si)

    def verifier_cles(self) -> None:
        cles = self.dec["cle_primaire"]
        for c in self.mpd["collections"]:
            voulue = cles["exceptions"].get(c["origine"], cles["strategie"])
            ident = next((e["identifiant"] for e in self.mcd["entites"] if e["id"] == c["origine"]), {"attributs": []})
            if c["cle"]["nature"] != voulue or c["cle"]["origines"] != (ident["attributs"] if voulue == "metier" else []):
                self.dire(c["origine"], f"clé « {c['cle']['nature']} », « {voulue} » décidée")
            elif voulue == "composee":
                ident = next(e["identifiant"] for e in self.mcd["entites"] if e["id"] == c["origine"])
                siennes = {self.chemins[a][1] for a in ident["attributs"]} | {f.chemin for (rel, n), f in self.porteuses.items() if f.element == c["origine"]
                                                                            and self.rels[rel]["pattes"][n]["entite"] in ident["relatif_a"]}
                if set(c["cle"].get("parties", [])) != siennes or not any(set(u["champs"]) == siennes and "si" not in u for u in c["uniques"]):
                    self.dire(c["origine"], "la clé composée ne réunit pas l'identifiant")
            elif {k: v for k, v in c["cle"].items() if k in ("nom", "type")} != (
                    {"nom": self.dico[ident["attributs"][0]]["nom"], "type": self.type_de(self.dico[ident["attributs"][0]])} if voulue == "metier" else {}):
                self.dire(c["origine"], "nom ou type de la clé : écart avec le dictionnaire")
        for e in self.mcd["entites"]:
            i, ici = e["identifiant"], (self.elements.get(e["id"]) or [None])[0]
            if ici is None or not i["attributs"] and not i.get("relatif_a") or any(a not in self.chemins for a in i["attributs"]):
                continue
            chemins, dedans = {self.chemins[a][1] for a in i["attributs"]}, False
            for parent in i.get("relatif_a") or []:
                if ici.dans == parent and (ici.boite or {}).get("via", "").startswith("REL"):
                    dedans = True
                    continue
                chemins |= {f.chemin for (rel, n), f in self.porteuses.items() if f.element == e["id"] and self.rels[rel]["pattes"][n]["entite"] == parent}
            if ici.boite and ici.boite["multiple"] and set(ici.boite["cle"]) != {x.rpartition(".")[2] for x in chemins}:
                self.dire(e["id"], "`cle` ne nomme pas les champs de l'identifiant")
            if not self.tenue(ici, chemins, dedans, par=[e["id"]]):
                self.dire(e["id"], "l'identifiant n'est pas tenu : ni clé, ni unicité, ni clé de liste")
        for r in self.mcd["associations"]:
            siennes = {n: f for (rel, n), f in self.porteuses.items() if rel == r["id"]}
            ici, face = self._cotes(r)
            if not siennes:
                continue
            if ici is not None:
                f, = siennes.values()
                if (r["pattes"][face]["max"] == "1") and not self.tenue(self.elements[f.element][0], {f.chemin}, False, par=[r["id"]]):
                    self.dire(r["id"], f"{f.collection['nom']}.{f.chemin} devrait être unique")
            elif r["id"] not in self.elements:
                f, = siennes.values()
                if not self._tableau(self.elements[f.element][0], f.chemin, set()):
                    self.dire(r["id"], f"{f.collection['nom']}.{f.chemin} peut contenir deux fois la même référence")
            else:
                e = self.elements[r["id"]][0]
                if e.boite and e.boite["multiple"] and set(e.boite["cle"]) != {f.champ["nom"] for f in siennes.values()}:
                    self.dire(r["id"], "`cle` ne nomme pas la référence qui distingue ses éléments")
                seules = [f for n, f in siennes.items() if r["pattes"][n]["max"] == "1" and e.boite is None]
                if not all(self.tenue(e, {f.chemin for f in g}, e.boite is not None, par=[r["id"]]) for g in [[f] for f in seules] or [list(siennes.values())]):
                    self.dire(r["id"], "le même lien pourrait être écrit deux fois")

    # --- 6 : contraintes ------------------------------------------------------------------
    def lire(self, ref: str) -> tuple[Element, str | None]:
        """(élément, chemin) d'une donnée ou d'un lien ; chemin None quand la forme du document tient ce lien."""
        if ref in self.chemins:
            return self.chemins[ref]
        rel, _, patte = ref.partition("/")
        r, (ici, face) = self.rels[rel], self._cotes(self.rels[rel])
        n = face if ici is not None else next(i for i, x in enumerate(r["pattes"]) if self._est(x, patte))
        if (rel, n) in self.porteuses:
            f = self.porteuses[(rel, n)]
            return self.elements[f.element][0], f.chemin
        if ici is not None:     # l'élément imbriqué par ce lien
            return next(e for l in self.elements.values() for e in l if e.boite and e.boite["via"] == rel), None
        if rel in self.elements:
            return self.elements[rel][0], None
        f = next(f for (x, _), f in self.porteuses.items() if x == rel)
        return self.elements[f.element][0]._replace(chemin=f.chemin), None

    def _si(self, c: dict) -> dict | None:
        return {"chemin": self.lire(c["si"]["attribut"])[1], **{k: v for k, v in c["si"].items() if k != "attribut"}} if "si" in c else None

    def _contient(self, a: Element, b: Element) -> bool:
        while b is not a and b.dans:
            b = self.elements[b.dans][0]
        return b is a

    def _par(self, x: dict, source: Element, cible: Element) -> bool:
        """Deux documents différents sont reliés par une référence qui existe ; un seul document n'a rien à suivre."""
        autre = cible.collection
        ids = {id(e): i for i, l in self.elements.items() for e in l}
        # Un élément imbriqué peut aussi désigner, par son propre lien, un autre document de la collection qui le contient.
        directes = [f for (rel, n), f in self.porteuses.items() if f.element == ids[id(cible)] and self.rels[rel]["pattes"][n]["entite"] == ids[id(source)]]
        if self._contient(source, cible) or self._contient(cible, source):
            return "par" not in x or x["par"] in [{"collection": f.collection["nom"], "chemin": f.chemin} for f in directes]
        return any(x.get("par") == {"collection": f.collection["nom"], "chemin": f.chemin}
                   and {f.collection["nom"], f.champ["reference"]["collection"]} == {x["collection"], autre["nom"]} for f in self.natures["reference"])

    def tient(self, c: dict) -> bool:
        t = c["type"]
        regles = [(k, r) for k in self.mpd["collections"] for r in k["regles"] if r["origine"] == c["id"] and r["type"] == t]
        if t == "unique":
            vus = [self.lire(x) for x in c["attributs"]]
            return self.tenue(vus[0][0], {p for _, p in vus if p}, any(p is None for _, p in vus), self._si(c), [*c["justifie_par"], c["id"]])
        if len(regles) != 1:
            return False
        col, r = regles[0]
        self._voir([r])
        if t == "maximum":
            e, chemin = self.lire(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
            voulu = ("collection", chemin) if chemin else ("liste", e.chemin)
            return col is e.collection and (r["portee"], r["chemin"], r["max"], r.get("si")) == (*voulu, c["max"], self._si(c))
        if t == "comparaison":
            (e, g), (_, d) = self.lire(c["gauche"]), self.lire(c["droite"])
            return col is e.collection and (r["gauche"], r["operateur"], r["droite"]) == (g, c["operateur"], d)
        if t in ("condition", "exclusion"):
            cles = ("obligatoires", "vides") if t == "condition" else ("elements",)
            refs = [x for k in cles for x in c.get(k, [])]
            return all(self.lire(x)[0].collection is col for x in refs) and r.get("si") == self._si(c) and r.get("mode") == c.get("mode") and all(
                r[k] == [self.lire(x)[1] for x in c.get(k, [])] for k in cles)
        e, chemin = self.lire(c["attribut"])
        if t == "verrou":
            return self._verrou(c, col, r, e, chemin)
        if col is not e.collection or r["chemin"] != chemin:
            return False
        if t == "transitions":
            interdits = c.get("interdit_si", [])
            return (r["initiales"], r["transitions"], len(r["interdit_si"])) == (c["initiales"], c["transitions"], len(interdits)) and all(
                (x["vers"], x["valeurs"], x["chemin"]) == (i["vers"], i["valeurs"], self.lire(i["attribut"])[1])
                and x["collection"] == self.lire(i["attribut"])[0].collection["nom"] and self._par(x, self.lire(i["attribut"])[0], e) for x, i in zip(r["interdit_si"], interdits))
        return all(r.get(k) == c.get(k, d) for k, d in {
            "valeurs": (("valeurs", None),), "format": (("modeles", None),),
            "intervalle": (("min", None), ("max", None), ("min_exclu", False), ("max_exclu", False))}[t])

    def _verrou(self, c: dict, col: dict, r: dict, e: Element, chemin: str | None) -> bool:
        cible, x = (self.elements.get(c["cible"]) or [None])[0], r["condition"]
        sauf, lie = {self.lire(a)[1] for a in c.get("sauf", [])}, None
        if cible is None:       # association gardée en liste de références
            f = next((f for (rel, _), f in self.porteuses.items() if rel == c["cible"]), None)
            nom, libres, siens = f and f"{f.collection['nom']}.{f.chemin}", set(), []
            ici = f.collection if f else col
            # L'état qui fige est chez celui qui garde la liste, ou chez l'élément désigné.
            lie = bool(f) and self.elements[f.element][0] is not e
            if lie and x.get("par") != {"collection": f.collection["nom"], "chemin": f.chemin}:
                return False
        else:
            ici, siens = cible.collection, cible.champs
            nom = ici["nom"] + (f".{cible.chemin}" if cible.chemin else "")
            # Le verrou fige les données de l'élément, sauf celles que le modèle excepte ; ce que le document contient d'autre reste libre.
            suivi = ("decision:modification", "decision:version") if sauf else ()
            libres = {f"{cible.chemin}.{y['nom']}" if cible.chemin else y["nom"] for y in siens
                      if y["nature"] in ("copie", "objets") or y.get("multiple") or y.get("calcul") or y["origine"] in suivi}
        return col is ici and r["cible"] == nom and (x["collection"], x["chemin"], x["valeurs"]) == (e.collection["nom"], chemin, c["valeurs"]) \
            and set(r["libres"]) == sauf | libres and (("par" in x) == lie if lie is not None else self._par(x, e, cible))

    def _liste(self, e: Element, chemin: str, valeurs: Any) -> bool:
        return self._voir([r for r in e.collection["regles"] if r["type"] == "valeurs" and r["chemin"] == chemin and set(r["valeurs"]) == set(valeurs)])

    def verifier_contraintes(self) -> None:
        for c in self.mcd["contraintes"]:
            try:
                tenue = self.tient(c)
            except (KeyError, StopIteration):       # l'élément visé manque, il est déjà signalé
                tenue = False
            if not tenue:
                self.dire(c["id"], f"({c['type']}) contrainte absente ou différente dans le schéma")
        listees = {c["attribut"] for c in self.mcd["contraintes"] if c["type"] == "valeurs"}
        for a in (a for a in self.dico.values() if a.get("valeurs") and a["id"] in self.chemins):
            e, chemin = self.chemins[a["id"]]
            if a["id"] not in listees and not self._liste(e, chemin, a["valeurs"]):
                self.dire(a["id"], "la liste de valeurs du dictionnaire manque")
            listees.add(a["id"])
        for c in (c for c in self.mcd["contraintes"] if c["type"] == "transitions" and c["attribut"] in self.chemins and c["attribut"] not in listees):
            if not self._liste(*self.chemins[c["attribut"]], {*c["initiales"], *(x for t in c["transitions"] for x in t)}):
                self.dire(c["id"], "la liste des états permis manque")
        for s in self.mcd.get("specialisations", []):
            if any(i not in self.elements for i in [s["parent"], *s["enfants"]]):
                continue
            col, d = self.elements[s["parent"]][0].collection, s.get("discriminant")
            enfants = [{"chemin": self.elements[i][0].chemin, "valeur": d["valeurs"][i] if d else None} for i in s["enfants"]]
            self._voir([r for r in col["regles"] if r["origine"] == s["id"]])
            siennes = [(r["exclusif"], r["total"], r["discriminant"], r["enfants"]) for r in col["regles"] if r["origine"] == s["id"]]
            utile = d or s["total"] or s["exclusif"] and len(enfants) > 1
            if siennes != ([(s["exclusif"], s["total"], self.chemins[d["attribut"]][1] if d else None, enfants)] if utile else []):
                self.dire(s["id"], "règle des sous-types absente ou différente")

    # --- 7 à 10 : rien de caché, rien en trop -------------------------------------------------
    def verifier_silences(self) -> None:
        connus = {*self.noms, *self.dico, *(c["id"] for c in self.mcd["contraintes"]), *(s["id"] for s in self.mcd.get("specialisations", []))}
        types = {c["id"]: {c["type"], *{"transitions": ["valeurs"], "unique": ["cle_tableau", "maximum"]}.get(c["type"], [])} for c in self.mcd["contraintes"]}
        types |= {i: {"cle_tableau"} for i in self.noms} | {i: {"valeurs"} | types.get(i, set()) for i in self.dico} | {s["id"]: {"sous_type"} for s in self.mcd.get("specialisations", [])}
        preuves = {c["id"]: c["justifie_par"] for c in self.mcd["contraintes"]}

        for c in self.mpd["collections"]:
            for u in c["uniques"]:
                if u["ignore_absents"] != any(self._peut_manquer(c, x) for x in u["champs"]):
                    self.pb.append(f"{u['nom']} : ne dit pas correctement si la valeur peut manquer")
            for r in c["regles"]:
                if r["type"] not in types.get(r["origine"], ()) or preuves.get(r["origine"], [r["origine"]]) != r["justifie_par"]:
                    self.pb.append(f"{r['nom']} : règle « {r['type']} » que {r['origine']} ne demande pas, ou justifiée autrement")
            for x in c["uniques"] + c["regles"]:
                origines = [x["origine"]] if "origine" in x else x["justifie_par"]
                if not set(origines) <= connus | {j for k in self.mcd["contraintes"] for j in k["justifie_par"]}:
                    self.pb.append(f"{x['nom']} : ne vient d'aucun élément du modèle")
                if id(x) not in self.vus:
                    self.pb.append(f"{x['nom']} : ni le modèle ni les décisions ne la demandent")
                elif "contraintes" in x and set(x["contraintes"]) != {p for p in self.preuves[id(x)] if p.startswith("CTR-")}:
                    self.pb.append(f"{x['nom']} : ne nomme pas les contraintes qui la demandent")
                elif "origine" not in x and set(x["justifie_par"]) != {p for p in self.preuves[id(x)] if not p.startswith("CTR-")}:
                    self.pb.append(f"{x['nom']} : justifiée autrement que par le modèle")
                if x["garantie"] != (voulue := self._niveau_voulu(c, x)):
                    self.pb.append(f"{x['nom']} : garantie « {x['garantie']} », « {voulue} » attendue")
                if x["garantie"] not in TENUS and not any(h.startswith(f"{x['nom']} (") for h in self.mpd["hors_base"]):
                    self.pb.append(f"{x['nom']} : non garantie par la base, et passée sous silence dans `hors_base`")
        for f in self.natures["copie"] + [x for x in self.natures["reference"] if self.mpd["garanties"]["reference"] not in TENUS]:
            if not any(f"{f.collection['nom']}.{f.chemin}" in h for h in self.mpd["hors_base"]):
                self.pb.append(f"{f.collection['nom']}.{f.chemin} : à tenir par l'application, et passé sous silence dans `hors_base`")

    def niveau(self, cle: str) -> str | None:
        return None if self.table is None else self.table.get(cle, "application")

    def _niveau_voulu(self, c: dict, x: dict) -> str | None:
        """Sans traducteur, rien n'est établi, sauf ce que la forme du document rend impossible."""
        if "type" not in x:
            return self.niveau(self._sorte_unique(c, x))
        if x["type"] == "cle_tableau":
            boite = next((e for l in self.elements.values() for e in l if e.collection is c and e.boite and e.chemin == x["chemin"]), None)
            return "structure" if boite and not self.places.get(boite.boite["origine"], (0, 0, 0, 0, True))[4] else self.niveau("cle_tableau")
        return self.niveau("maximum_imbrique" if x["type"] == "maximum" and x["portee"] == "liste" and "si" not in x else x["type"])

    def _sorte_unique(self, c: dict, u: dict) -> str:
        """Une unicité dans une liste, ou sous la condition d'un champ vide, ne se traduit pas comme une autre."""
        siens = [f for k in self.natures.values() for f in k if f.collection is c and f.chemin in u["champs"]]
        en_liste = [(f, self.elements[f.element][0]) for f in siens if self.elements[f.element][0].liste or f.champ.get("multiple")]
        if not en_liste:
            return "unique" if "si" not in u else "unique_si_vide" if u["si"].get("vide") else "unique_si"
        if "si" in u:
            return "unique_si_liste"

        def absent(f: Champ, e: Element) -> bool:
            if f.champ.get("multiple"):
                return False
            if not f.champ["obligatoire"]:
                return True
            while e.boite and e.chemin != e.liste:      # objets facultatifs entre la liste et le champ
                if not e.boite["obligatoire"]:
                    return True
                e = self.elements[e.dans][0]
            return False
        return "unique_absents_liste" if any(absent(*x) for x in en_liste) else "unique"

    def _toujours(self, element: str) -> bool:
        """Chaque document de la collection contient-il au moins un de ces éléments ?"""
        e = self.elements[element][0]
        return e.boite is None or e.boite["min"] == 1 and self._toujours(e.dans)

    def verifier_lectures(self) -> None:
        voulues, trouvees = [l["id"] for l in self.exemples.get("lectures", [])], [l["id"] for l in self.mpd["lectures"]]
        self.pb += [f"{i} : lecture sans entrée dans le schéma, ou en trop" for i in sorted((Counter(voulues) - Counter(trouvees)) + (Counter(trouvees) - Counter(voulues)))]
        par_nom = {c["nom"]: c for c in self.mpd["collections"]}
        for l in (l for l in self.mpd["lectures"] if l["id"] in voulues):
            depart = next(x["depuis"] for x in self.exemples["lectures"] if x["id"] == l["id"])
            e, c = (self.elements.get(depart) or [None])[0], par_nom.get(l["collection"], {"uniques": [], "index": []})
            if e and e.collection["nom"] != l["collection"] or l["par"] and l["par"] not in [x["nom"] for x in c["uniques"] + c["index"]]:
                self.pb.append(f"{l['id']} : collection ou index de lecture inexact")
            elif e:
                d = next(x for x in self.exemples["lectures"] if x["id"] == l["id"])
                if faux := self._acces_faux(l, d, e):
                    self.pb.append(f"{l['id']} : {faux}")
                elif faux := self._requete_fausse(l, d):
                    self.pb.append(f"{l['id']} : {faux}")
                self._suivis_tus(l, d)
        reste = [(c, i) for c in self.mpd["collections"] for i in c["index"]]
        origines = {(f.collection["nom"], f.chemin): {f.champ["origine"]} for k in self.natures.values() for f in k}
        for f in self.natures["reference"]:     # un lien se cite aussi par son côté : REL-001/rôle
            for x in self.rels.get(f.champ["origine"], {"pattes": []})["pattes"]:
                if self._est(x, f.champ["reference"]["patte"]):
                    origines[(f.collection["nom"], f.chemin)] |= {f"{f.champ['origine']}/{n}" for n in (x.get("role"), x["entite"])}
        origines |= {(c["nom"], "id"): {a} for c in self.mpd["collections"] for a in c["cle"]["origines"]}
        for d in self.dec["index"]:
            e = (self.elements.get(d["table"]) or [None])[0]
            trouve = next((x for x in reste if e and x[0] is e.collection and x[1]["justification"] == d["justification"]
                           and len(x[1]["champs"]) == len(d["attributs"])
                           and all(a in origines.get((x[0]["nom"], f["chemin"]), ()) for a, f in zip(d["attributs"], x[1]["champs"]))), None)
            if trouve is None:
                self.dire(d["table"], f"index décidé ({', '.join(d['attributs'])}), absent du schéma")
            else:
                reste.remove(trouve)
        self.pb += [f"{i['nom']} : index que rien ne justifie" for _, i in reste]
        for c in self.mpd["collections"]:
            for i in c["index"]:
                self._index_oriente(c, i)

    # Les chemins ne sont pas recalculés. Une annonce est fausse quand rien ne la rend possible ; dans le doute, rien n'est signalé.
    def _ou(self, a: str, c: dict) -> set[str]:
        """Champs de cette collection où se lit une donnée : la sienne, une copie, ou une référence dont elle est la clé."""
        out = {self.chemins[a][1]} if a in self.chemins and self.chemins[a][0].collection is c else set()
        out |= {f.chemin for f in self.natures["copie"] if f.collection is c and f.champ["origine"] == a}
        cles = {k["nom"] for k in self.mpd["collections"] if a in k["cle"]["origines"]}
        return out | {f.chemin for f in self.natures["reference"] if f.collection is c and f.champ["reference"]["collection"] in cles}

    def _bornes(self, d: dict, c: dict) -> set[str]:
        return {p for x in d.get("filtre", []) if x["operateur"] in ("<", "<=", ">", ">=") for p in self._ou(x["donnee"], c)}

    def _cherches(self, l: dict, d: dict, c: dict, saut: dict | None = None) -> set[str]:
        """Champs de cette collection qui peuvent être cherchés par égalité. `saut` : la référence suivie pour y venir."""
        filtres = {x["donnee"] for x in d.get("filtre", [])}
        filtres_ailleurs = [s for s in l["suit"] if filtres & set(s["pour"])]
        sien = {saut["reference"] if saut.get("inverse") else "id"} if saut else set()
        if saut and not filtres_ailleurs:
            return sien     # lu à partir du document d'avant
        out = {p for x in d.get("filtre", []) if x["operateur"] in ("=", "parmi") for p in self._ou(x["donnee"], c)}
        if filtres_ailleurs:
            siens = {f.chemin for f in self.natures["reference"] if f.collection is c}
            out |= {"id"} if any(s.get("inverse") for s in l["suit"] if s is not saut) else set()
            out |= {s["reference"] for s in l["suit"] if not s.get("inverse") and s["reference"] in siens}
        # Il porte peut-être lui-même le filtre : il est alors lu d'abord, et le lien vers lui ne sert à rien.
        ici = filtres & set(saut["pour"]) if saut else set()
        return out if any(sum(a in s["pour"] for s in l["suit"]) == 1 and not self._ou(a, self._collection(l)) for a in ici) else out | sien

    def _collection(self, l: dict) -> dict:
        return next(c for c in self.mpd["collections"] if c["nom"] == l["collection"])

    def _peut_manquer(self, c: dict, p: str) -> bool:
        return any(f.collection is c and f.chemin == p and not (f.champ["obligatoire"] and self._toujours(f.element)) for k in self.natures.values() for f in k)

    def _entrees(self, c: dict) -> list[tuple[str, list[tuple[str, str]], set[str]]]:
        """(nom, [(champ, sens)], champs sans lesquels un document n'y est pas) de ce qui sert à chercher : index, et unicités que la base indexe."""
        cle_valeur = self.mpd["famille"] == "cle_valeur"
        uniques = [] if self.base == "firestore" or cle_valeur else [u for u in c["uniques"] if "si" not in u]
        index = [(i["nom"], [(f["chemin"], f["sens"]) for f in i["champs"]], cle_valeur) for i in c["index"]]
        return [(nom, champs, {p for p, _ in champs if partiel and self._peut_manquer(c, p)}) for nom, champs, partiel in index + [
            (u["nom"], [(p, "croissant") for p in u["champs"]], u["ignore_absents"]) for u in uniques]]

    def _partition(self, n: int) -> int:
        """DynamoDB : au plus 4 champs de tri, le reste est la partition."""
        return max(1, n - BORNES["dynamodb"]["tri"]) if self.base == "dynamodb" else 1

    def _sert(self, x: tuple[str, list[tuple[str, str]], set[str]], cherches: set[str], bornes: set[str]) -> bool:
        """Cet index commence par ce qu'on cherche, et contient tous les documents voulus."""
        premier = x[1][0][0]
        if not {p for p, _ in x[1][:self._partition(len(x[1]))]} <= cherches and self.mpd["famille"] == "cle_valeur":
            return False        # toute la partition se cherche par égalité
        return (premier in cherches or premier in bornes and self.mpd["famille"] != "cle_valeur") and x[2] <= cherches | bornes

    def _acces_faux(self, l: dict, d: dict, e: Element) -> str | None:
        voulues = {x if isinstance(x, str) else x["donnee"] for x in [*d["donnees"], *d.get("filtre", []), *d.get("tri", [])]}
        par_nom, c = {k["nom"]: k for k in self.mpd["collections"]}, e.collection
        if l["requetes"] != (n := self._requetes(l, par_nom)):
            return f"{l['requetes']} requête(s) annoncée(s), {n} avec les documents suivis et une par valeur cherchée dans une clé"
        atteintes, lues = {c["nom"]}, {a for a in voulues if self._ou(a, c)}
        for n, s in enumerate(l["suit"]):
            if s["collection"] not in par_nom or not any(f.chemin == s["reference"] and (
                    f.collection["nom"] == s["collection"] and f.champ["reference"]["collection"] in atteintes if s.get("inverse")
                    else f.collection["nom"] in atteintes and f.champ["reference"]["collection"] == s["collection"]) for f in self.natures["reference"]):
                return f"aucune référence {s['reference']} ne mène à {s['collection']}"
            atteintes.add(s["collection"])
            if not all(a in voulues and self._ou(a, par_nom[s["collection"]]) for a in s["pour"]):
                return f"{s['collection']} suivie pour une donnée qu'elle n'a pas, ou que la lecture ne demande pas"
            if not s["pour"] and not any(f.chemin == x["reference"] and s["collection"] in (f.champ["reference"]["collection"] if x.get("inverse") else f.collection["nom"],)
                                         for x in l["suit"][n + 1:] for f in self.natures["reference"]):
                return f"{s['collection']} suivie pour rien"
            lues |= set(s["pour"])
        if manque := voulues - lues:
            return f"{', '.join(sorted(manque))} n'est lue nulle part"
        return self._annonce_fausse(l, d, e) or self._tri_faux(l, d, c)

    def _requetes(self, l: dict, par_nom: dict[str, dict]) -> int:
        """Une par document ; avec une base clé-valeur, une par valeur cherchée dans la clé ou l'index employé."""
        docs = [l, *l["suit"]]
        if self.mpd["famille"] != "cle_valeur" or any("filtre" not in x for x in docs):
            return len(docs)
        total = 0
        for n, x in enumerate(docs):
            liens = {"id" if s.get("inverse") else s["reference"] for s in l["suit"] if s.get("avant") and s["de"] == n}
            if n and not x.get("avant"):
                liens = {x["reference"] if x.get("inverse") else "id"}
            index = next((i for i in par_nom.get(x["collection"], {"index": []})["index"] if i["nom"] == x["par"]), {"champs": []})
            fois = 1
            for p in ["id"] if x["acces"] == "cle" else [f["chemin"] for f in index["champs"]]:
                listes = [len(set(y["valeurs"])) for y in x["filtre"] if y["chemin"] == p and y["operateur"] == "parmi"]
                seule = any(y["chemin"] == p and y["operateur"] == "=" for y in x["filtre"])
                if not (seule or listes or p in liens):
                    break
                fois *= min(listes) if listes and not seule else 1
            total += fois
        return total

    def _annonce_fausse(self, l: dict, d: dict, e: Element) -> str | None:
        c, filtres, firestore = e.collection, d.get("filtre", []), self.base == "firestore"
        cherches, bornes, entrees = self._cherches(l, d, c), self._bornes(d, c), self._entrees(c)
        tries = {p for x in d.get("tri", []) for p in self._ou(x["donnee"], c)}
        # Une donnée qui n'est lue que dans le document de départ, à un seul endroit : là, aucun doute.
        ici = {x["donnee"] for x in filtres + d.get("tri", []) if len(self._ou(x["donnee"], c)) == 1 and not any(x["donnee"] in s["pour"] for s in l["suit"])}
        surs = {p for x in filtres if x["operateur"] == "=" and x["donnee"] in ici for p in self._ou(x["donnee"], c)}
        en_liste = {p for p in cherches | bornes | tries if any(x.liste and x.collection is c and p.startswith(f"{x.liste}.") for y in self.elements.values() for x in y)}
        if (l["par"] is not None) != (l["acces"] == "index" and not (firestore and l["par"] is None)):
            return "un index est nommé, ou manque, sans raison"
        if l["acces"] == "cle":
            return None if "id" in cherches else "lue par la clé, que rien ne donne"
        if "id" in surs:
            return "la clé est cherchée, et l'accès ne le dit pas"
        if l["acces"] == "index_manquant":
            return None if firestore and (filtres or tries) else "index composite manquant annoncé sans raison"
        if l["acces"] == "parcours":
            sert = any(self._sert(x, surs, set()) for x in entrees) or firestore and surs - en_liste
            return "un index sert cette lecture, que le schéma dit lire toute la collection" if sert else None
        if l["par"]:
            x = next((x for x in entrees if x[0] == l["par"]), None)
            if x is None:
                return "l'index annoncé ne sert pas à chercher"
            plusieurs = {p for y in filtres if y["operateur"] == "parmi" and y["donnee"] in ici for p in self._ou(y["donnee"], c)} - surs
            if self.mpd["famille"] == "cle_valeur" and x[1][0][0] in plusieurs and "requête par valeur" not in (l["remarque"] or ""):
                return "une requête par valeur cherchée, et rien ne le dit"
            seul = x[1][0][0] in tries and not x[2] and (firestore or not filtres and self.mpd["famille"] != "cle_valeur")
            return None if self._sert(x, cherches, bornes) or seul else "l'index annoncé ne commence par aucun champ cherché, ou ignore des documents"
        if not (cherches | bornes if filtres else tries) - en_liste:
            return "l'index annoncé ne commence par aucun champ cherché"
        # Les index automatiques de Firestore, un par champ, ne combinent pas un ordre avec autre chose.
        ordre = {p for x in filtres if x["donnee"] in ici and x["operateur"] in ("<", "<=", ">", ">=") for p in self._ou(x["donnee"], c)}
        ordre |= set() if self._apres(l) else {p for x in d.get("tri", []) if x["donnee"] in ici for p in self._ou(x["donnee"], c)}
        ordre -= en_liste | cherches | {"id"}
        # Une égalité sûre : cherchée ici, où que ce soit, ou dans un autre document, dont le lien donne alors la valeur.
        ailleurs = {a for s in l["suit"] for a in s["pour"]}
        egal = any(x["operateur"] in ("=", "parmi") and x["donnee"] not in ailleurs and not self._ou(x["donnee"], c) & (en_liste | {"id"})
                   or not self._ou(x["donnee"], c) and e.boite is None for x in filtres)
        return "Firestore exige un index composite, que rien n'annonce" if ordre and (egal or len(ordre) > 1) else None

    def _requete_fausse(self, l: dict, d: dict) -> str | None:
        """Filtre, tri et accès de chaque document : facultatifs, absents d'un plan plus ancien."""
        par_nom, docs = {c["nom"]: c for c in self.mpd["collections"]}, [l, *l["suit"]]
        cles = [("filtre", "tri", "tri_par"), *[("filtre", "de", "acces", "par")] * len(l["suit"])]
        presents = [k in x for x, ks in zip(docs, cles) for k in ks]
        if not any(presents):
            return None
        if not all(presents):
            return "filtre, tri ou accès donnés en partie seulement"
        cols = [par_nom[x["collection"]] for x in docs]

        def pareil(x: dict, y: dict, c: dict) -> bool:
            if x["operateur"] != y["operateur"] or any(x.get(k) != y.get(k) for k in ("valeur", "valeurs")) or y["chemin"] not in self._ou(x["donnee"], c):
                return False
            a = y.get("autre")
            return ("autre" in x) == (a is not None) and (a is None or a["collection"] in par_nom and a["chemin"] in self._ou(x["autre"], par_nom[a["collection"]])
                                                          and (a.get("ailleurs") or a["collection"] == c["nom"]))
        reste = [(y, c) for x, c in zip(docs, cols) for y in x["filtre"]]
        for x in d.get("filtre", []):
            trouve = next((y for y in reste if pareil(x, *y)), None)
            if trouve is None:
                return f"le filtre sur {x['donnee']} manque, ou diffère de la demande"
            reste.remove(trouve)
        if reste:
            return f"filtre sur {reste[0][1]['nom']}.{reste[0][0]['chemin']}, que la lecture ne demande pas"
        voulu = d.get("tri", [])
        if len(voulu) != len(l["tri"]) or not all(t["de"] < len(docs) and t["sens"] == x["sens"] and t["chemin"] in self._ou(x["donnee"], cols[t["de"]])
                                                  for x, t in zip(voulu, l["tri"])):
            return "tri différent de la demande"
        return self._suite_fausse(l, docs, cols)

    def _suite_fausse(self, l: dict, docs: list[dict], cols: list[dict]) -> str | None:
        """Ordre des requêtes : ce qui est filtré se lit d'abord, et donne une valeur au document d'où l'on vient."""
        for n, s in enumerate(l["suit"], 1):
            if s["de"] >= n:
                return f"{s['collection']} suivie depuis un document pas encore cité"
            source, but = (cols[n], cols[s["de"]]) if s.get("inverse") else (cols[s["de"]], cols[n])
            if not any(f.collection is source and f.chemin == s["reference"] and f.champ["reference"]["collection"] == but["nom"] for f in self.natures["reference"]):
                return f"{s['reference']} ne relie pas {cols[s['de']]['nom']} à {s['collection']}"
            if bool(s.get("avant")) != bool(s["filtre"] or any(x["de"] == n and x.get("avant") for x in l["suit"])):
                return f"{s['collection']} : à lire d'abord, ou non, à l'inverse de son filtre"
        sus = []
        for n, x in enumerate(docs):
            cherches = {y["chemin"] for y in x["filtre"] if y["operateur"] in ("=", "parmi")}
            cherches |= {"id" if s.get("inverse") else s["reference"] for s in l["suit"] if s["de"] == n and s.get("avant")}
            if n and not x.get("avant"):
                cherches = {x["reference"] if x.get("inverse") else "id"}
            sus.append(cherches)
            bornes = {y["chemin"] for y in x["filtre"] if y["operateur"] in ("<", "<=", ">", ">=")}
            ici, entrees = f"{x['collection']} : accès « {x['acces']} »", self._entrees(cols[n])
            if ("id" in cherches) != (x["acces"] == "cle"):
                return f"{ici}, alors que la clé est cherchée, ou ne l'est pas"
            if n == 0:
                continue        # son index est déjà relu, tri compris
            if x["par"] and (x["acces"] != "index" or not any(y[0] == x["par"] and self._sert(y, cherches, bornes) for y in entrees)):
                return f"{ici} par {x['par']}, qui ne sert pas ce qui est cherché"
            if self.base != "firestore" and (x["acces"] == "index_manquant" or x["acces"] == "index" and not x["par"]
                                             or x["acces"] == "parcours" and any(self._sert(y, cherches, bornes) for y in entrees)):
                return f"{ici}, démenti par les index"
        reste = [t for t in l["tri"] if t["de"] or t["chemin"] not in {y["chemin"] for y in l["filtre"] if y["operateur"] == "="}]
        if (l["tri_par"] == "application") != self._apres(l) or l["tri_par"] is None and reste and "id" not in sus[0] or l["tri_par"] and not l["tri"]:
            return "le tri est dit fait par la base, ou par l'application, à tort"
        return None

    @staticmethod
    def _apres(l: dict) -> bool:
        """Le schéma dit que l'accès ne rend pas l'ordre demandé."""
        return "Tri à faire après la lecture" in (l["remarque"] or "")

    def _tri_faux(self, l: dict, d: dict, c: dict) -> str | None:
        """Un ordre que l'accès ne rend pas doit être dit."""
        cherches, bornes = self._cherches(l, d, c), self._bornes(d, c)
        voulu = [(self._ou(x["donnee"], c), x["sens"]) for x in d.get("tri", [])]
        voulu = [(ou, s) for ou, s in voulu if not ou & cherches]       # une valeur connue ne trie rien
        if not voulu or self._apres(l) or l["acces"] in ("cle", "index_manquant"):
            return None
        muet = "l'accès ne rend pas l'ordre demandé, et rien ne le dit"
        if l["acces"] == "parcours" or self.base in ("firestore", *CLES_VALEUR) and any(
                all(self._peut_manquer(c, p) and p not in bornes for p in ou) for ou, _ in voulu):
            return muet
        if l["par"] is None:
            return None if len(voulu) == 1 and voulu[0][0] else muet
        champs = next(x[1] for x in self._entrees(c) if x[0] == l["par"])
        n = next((k for k, (p, _) in enumerate(champs) if any(p in ou for ou, _ in voulu)), len(champs))
        plusieurs = {p for x in d.get("filtre", []) if x["operateur"] == "parmi" for p in self._ou(x["donnee"], c)}
        suite = champs[n:n + len(voulu)]
        if len(suite) < len(voulu) or not all(p in ou for (p, _), (ou, _) in zip(suite, voulu)) or not {p for p, _ in champs[:n]} <= cherches or (
                self.base != "firestore" and {p for p, _ in champs[:n]} & plusieurs):
            return muet
        pareils = [s == v for (_, s), (_, v) in zip(suite, voulu)]
        if self.base == "firestore":        # chaque sens compte, et les champs bornés suivent le dernier tri
            return None if all(pareils) and all(s == voulu[-1][1] for _, s in champs[n + len(voulu):]) else muet
        return None if all(pareils) or not any(pareils) else muet

    def _suivis_tus(self, l: dict, d: dict) -> None:
        """Un document suivi que ni la clé ni un index ne donne : toute sa collection est lue, et cela se dit."""
        for s in l["suit"]:
            c = next((c for c in self.mpd["collections"] if c["nom"] == s["collection"]), None)
            if c is None:
                continue
            cherches, bornes = self._cherches(l, d, c, s), self._bornes(d, c)
            en_liste = {p for p in cherches | bornes if any(x.liste and x.collection is c and p.startswith(f"{x.liste}.") for y in self.elements.values() for x in y)}
            if not ("id" in cherches or any(self._sert(x, cherches, bornes) for x in self._entrees(c)) or self.base == "firestore" and (cherches | bornes) - en_liste):
                self._dit("avertissements", f"{l['id']} : {s['collection']} lue en entier", l["id"], s["collection"], "lue")

    def _index_oriente(self, c: dict, i: dict) -> None:
        """Chaque lecture citée se sert de l'index, et son sens est celui que demande l'une des lectures."""
        demandes, lectures = {d["id"]: d for d in self.exemples.get("lectures", [])}, {l["id"]: l for l in self.mpd["lectures"]}
        servies = {l["id"] for l in self.mpd["lectures"] if l["par"] == i["nom"]}
        if not servies <= set(i["lectures"]) or any(x not in lectures or x not in servies and c["nom"] not in [s["collection"] for s in lectures[x]["suit"]]
                                                    for x in i["lectures"]):
            self.pb.append(f"{i['nom']} : lectures servies inexactes")

        def demande(l: dict, d: dict) -> bool:
            cherches, bornes = self._cherches(l, d, c), self._bornes(d, c) if self.base == "firestore" else set()
            voulus = [(self._ou(x["donnee"], c), x["sens"]) for x in d.get("tri", [])]

            def permis(p: str) -> list[str]:
                siens = [s for ou, s in voulus if p in ou]
                if not siens:
                    ranges = [] if self._apres(l) else [s for ou, s in voulus if not ou & cherches]
                    return ranges[-1:] if p in bornes and ranges else ["croissant"]     # un champ borné suit le dernier tri
                return [*siens, "croissant"] if p in cherches else siens            # une valeur connue ne donne aucun sens
            return bool(voulus) and l["collection"] == c["nom"] and all(f["sens"] in permis(f["chemin"]) for f in i["champs"])
        range_ = any(demandes.get(x, {}).get("tri") and not self._apres(lectures[x]) for x in servies)
        if (range_ or any(f["sens"] != "croissant" for f in i["champs"])) and not any(demande(l, demandes[k]) for k, l in lectures.items() if k in demandes):
            self.pb.append(f"{i['nom']} : sens différent de celui du tri des lectures")

    # --- 11 : en-tête, tailles, et tout ce qui doit être dit ------------------------------------
    def verifier_entete(self) -> None:
        g = self.mpd["garanties"]
        voulue = self.famille or ("cle_valeur" if self.base in CLES_VALEUR else "document" if self.base in DOCUMENTS else self.mpd["famille"])
        if self.mpd["famille"] != voulue:
            self.pb.append(f"famille « {self.mpd['famille']} », « {voulue} » choisie")
        transaction = None if self.table is None else self.table.get("transaction", "non")
        faux = [k for k, v in g.items() if k not in ("moteur", "transaction") and v != self.niveau(k)]
        if "version" in self.mpd and self.mpd["version"] != (self.dec.get("moteur") or {}).get("version"):
            self.pb.append(f"version « {self.mpd['version']} » de la base, différente de la décision")
        faux += ["moteur"] * (g["moteur"] != self.base) + ["transaction"] * (g["transaction"] != transaction)
        self.pb += [f"garanties : « {k} » ne dit pas ce que la base tient" for k in faux]

    def _peser(self, c: dict) -> tuple[int, list[str]]:
        """Poids d'un document plein, champ par champ : chaque champ compte autant de fois qu'il peut apparaître."""
        base = self.base if self.base in VALEURS else "mongodb"
        texte, champ, boite, element = SURCOUTS[base]
        inconnues: list[str] = []

        def valeur(t: dict, chemin: str) -> int:
            if t["base"] == "texte" and t["longueur"]:
                return 4 * int(t["longueur"]) + texte
            if t["base"] == "decimal" and base == "firestore" and t["precision"]:
                return max(8, int(t["precision"]) + 3 + texte)      # en texte, ou en nombre
            if t["base"] == "decimal" and base == "dynamodb" and t["precision"]:
                return min(21, int(t["precision"]) // 2 + 3)        # deux chiffres par octet, même décalés, et le signe
            if t["base"] not in VALEURS[base]:
                inconnues.append(chemin)
                return 0
            return VALEURS[base][t["base"]]
        cle = valeur(self.type_cle(c), "id")
        total = boite + (17 + len(c["nom"]) + max(cle, 33) if self.base == "firestore" else 3 + champ + cle)
        a_voir = [(x, x["nom"], 1) for x in reversed(c["champs"])]
        while a_voir:
            x, chemin, fois = a_voir.pop()
            total += fois * (len(x["nom"]) + champ)
            if x.get("multiple"):
                n = x["max"] or 0       # une liste sans maximum est déjà signalée
                total += fois * boite + fois * n * (element + (len(str(n - 1)) if base == "mongodb" else 0))
                fois *= n
            if x["nature"] == "objets":
                total += fois * boite
                a_voir += [(y, f"{chemin}.{y['nom']}", fois) for y in reversed(x["champs"])]
            else:
                total += fois * valeur(x["type"], chemin)
        return total, inconnues

    def verifier_tailles(self) -> None:
        limite = TAILLES_MAX.get(self.base)
        for c in self.mpd["collections"]:
            octets, inconnues = self._peser(c)
            if c["taille"] != {"octets": octets, "limite": limite, "inconnue": inconnues}:
                self.pb.append(f"{c['nom']} : taille annoncée {c['taille']['octets']} octets, {octets} calculés, ou limite et champs inconnus différents")
            if limite and octets > limite:
                self.pb.append(f"{c['nom']} : jusqu'à {octets} octets, la base en accepte {limite}")
            elif limite and octets > limite / 2:
                self._dit("avertissements", f"{c['nom']} : taille proche de la limite", c["nom"], "limite")
            for chemin in inconnues:
                self._dit("avertissements", f"{c['nom']}.{chemin} : taille inconnue", c["nom"], chemin)

    def verifier_limites(self) -> None:
        """Ce que la base refuserait à la création, ou à l'écriture d'un document plein."""
        b, composites = BORNES.get(self.base, {}), 0
        for c in self.mpd["collections"]:
            champs = {f.chemin: f for k in self.natures.values() for f in k if f.collection is c}
            types = {"id": self.type_cle(c)} | {p: f.champ["type"] for p, f in champs.items()}
            composites += len(c["index"])
            n = len(c["index"]) + (1 + len(c["uniques"]) if self.base == "mongodb" else 0)
            if self.base == "mongodb":
                self.pb += [f"{c['nom']}.{p} : nom de champ fait seulement de chiffres" for p in champs if re.fullmatch(r"\d+", p.rpartition(".")[2])]
            if n > b.get("index", n):
                self.pb.append(f"{c['nom']} : {n} index, la base en accepte {b['index']}")
            for x in c["index"] + (c["uniques"] if self.base == "mongodb" else []):
                chemins = [f if isinstance(f, str) else f["chemin"] for f in x["champs"]]
                if len(chemins) > b.get("champs", len(chemins)):
                    self.pb.append(f"{x['nom']} : {len(chemins)} champs, la base en accepte {b['champs']}")
                listes = {p if champs[p].champ.get("multiple") else self.elements[champs[p].element][0].liste for p in chemins if p in champs} - {None}
                if len(listes) > 1:
                    self.pb.append(f"{x['nom']} : suit deux listes, un index n'en suit qu'une")
                if self.base != "dynamodb":
                    if "cles" in x:
                        self.pb.append(f"{x['nom']} : `cles` n'existe que pour DynamoDB")
                    continue
                k = self._partition(len(chemins))
                if x.get("cles", {"partition": chemins[:k], "tri": chemins[k:]}) != {"partition": chemins[:k], "tri": chemins[k:]}:
                    self.pb.append(f"{x['nom']} : partition et tri ne suivent pas l'ordre des champs")
                for rang, p in enumerate(chemins):
                    t = types.get(p, {"base": None, "longueur": None})
                    maxi = b["octets_partition" if rang < k else "octets_tri"]
                    if t["base"] in ("booleen", "json", "binaire", None) or "." in p:
                        self.pb.append(f"{x['nom']} : {p} ne peut pas être une clé DynamoDB")
                    elif t["base"] == "texte" and (t["longueur"] or 0) > maxi:
                        self.pb.append(f"{x['nom']} : {p} dépasse {maxi} octets")
                    elif t["base"] == "texte" and (t["longueur"] or maxi) * 4 > maxi:
                        self._dit("avertissements", f"{x['nom']} : longueur de {p}", x["nom"], p, "refuse l'écriture")
            for p in (p for p, t in types.items() if t["base"] == "decimal"):
                if self.base == "mongodb" and (types[p]["precision"] or 0) > 34:
                    self.pb.append(f"{c['nom']}.{p} : plus de 34 chiffres, la base n'en garde pas autant")
                if self.base == "firestore":
                    self._dit("avertissements", f"{c['nom']}.{p} : pas de décimal exact", c["nom"], p, "décimal exact")
            if self.base == "dynamodb":
                if types["id"]["base"] == "booleen":
                    self.pb.append(f"{c['nom']} : un oui/non ne peut pas être une clé DynamoDB")
                if len(c["nom"]) < b["nom"]:
                    self.pb.append(f"{c['nom']} : nom de table trop court pour DynamoDB")
                for p in {p for p in ["id", *(f["chemin"] for i in c["index"] for f in i["champs"])] if types.get(p, {}).get("base") == "texte"}:
                    self._dit("hors_base", f"{c['nom']}.{p} : texte vide", c["nom"], p, "texte vide")
            if self.base == "firestore":
                def entrees(champs: list[dict]) -> int:
                    return sum(x["max"] or 0 if x.get("multiple") else entrees(x["champs"]) if x["nature"] == "objets" else 2 for x in champs)
                if entrees(c["champs"]) > b["entrees"]:
                    self.pb.append(f"{c['nom']} : plus de {b['entrees']} entrées d'index par document")
        if composites > b.get("composites", composites):
            self.pb.append(f"{composites} index composites, la base en accepte {b['composites']}")

    def _complet(self, a: str) -> str:
        return f"{self.chemins[a][0].collection['nom']}.{self.chemins[a][1]}"

    def _dit(self, ou: str, quoi: str, *mots: str | tuple[str, ...]) -> None:
        """Une même ligne doit contenir tous ces mots, entiers ; un groupe de mots, au moins l'un d'eux."""
        def dans(m: str, x: str) -> bool:
            return re.search(rf"(?<![\w.-]){re.escape(m)}" + (r"(?!\w|\.\w)" if m[-1:].isalnum() else ""), x) is not None
        if not any(all(any(dans(m, x) for m in ((mot,) if isinstance(mot, str) else mot)) for mot in mots) for x in self.mpd[ou]):
            self.pb.append(f"{quoi} : passé sous silence dans `{ou}`")

    def verifier_hors_base(self) -> None:
        for k, mot in GENERALES.items():
            if self.niveau(k) not in TENUS:
                self._dit("hors_base", f"contrôle « {mot} »", "À contrôler par l'application", mot)
        for (rel, n), f in self.porteuses.items():
            ici, x = f"{f.collection['nom']}.{f.chemin}", f.champ["reference"]
            if self.niveau("reference") not in TENUS:
                self._dit("hors_base", f"{ici} : existence de l'élément désigné", ici, "existe")
            if self.niveau("suppression") not in TENUS:
                self._dit("hors_base", f"{ici} : suppression", f"Suppression dans {x['collection']}", ici, ACTIONS[x["suppression"]])
            if self.rels[rel]["pattes"][n]["entite"] in self.parents:
                self._dit("hors_base", f"{ici} : sous-type désigné", ici, "sous-type")
        if self.porteuses and self.niveau("suppression") not in TENUS:
            for vers in {f.champ["reference"]["collection"] for f in self.porteuses.values()}:
                self._dit("hors_base", f"{vers} : lien ajouté pendant une suppression", "Supprimer dans", vers, "ajouté entre-temps")
        for f in self.natures["copie"]:
            x = f.champ["copie"]
            self._dit("hors_base", f"{f.collection['nom']}.{f.chemin} : copie", f"{f.collection['nom']}.{f.chemin} recopie {x['collection']}.{x['champ']}",
                      "même opération" if x["mise_a_jour"] == "immediate" else "retard")
        for a in self.dico.values():
            ici = self._complet(a["id"]) if a["id"] in self.chemins else a["id"]
            if a.get("calcul"):
                self._dit("hors_base", f"{ici} : calcul", ici, "calculée")
            if a["defaut"] is not None and a["id"] in self.chemins and self.chemins[a["id"]][1] != "id":
                self._dit("hors_base", f"{ici} : valeur par défaut", ici, "par défaut")
        for cle in self.dec.get("colonnes_techniques") or {}:
            for nom in {f.champ["nom"] for f in self.natures["technique"] if f.champ["origine"] == f"decision:{cle}"}:
                self._dit("hors_base", f"champ technique {nom}", nom)
        for r in self.mcd["associations"]:
            for n, x in enumerate(r["pattes"]):
                contenant, via = self.places.get(x["entite"], (None, None))[:2]
                l = self.formes.get(r["id"], {"forme": None})
                garde = via == r["id"] or any(rel == r["id"] and l["forme"] == "referencer" and v == 1 - n for rel, v, *_ in self.refs) or (
                    l["forme"] == "imbriquer" and self._est(x, l.get("dans")))
                if x["min"] == 1 and not garde:
                    self._dit("hors_base", f"{r['id']} : lien obligatoire d'un {self.noms[x['entite']]}", r["id"], self.noms[x["entite"]], "au moins un lien")
        for sujet in self.dec.get("notes") or {}:
            self._dit("hors_base", f"note « {sujet} »", f"{sujet} : ")
        for r in self.regles:
            if "application" in (r["destination"] or []):
                self._dit("hors_base", f"{r['id']} : règle laissée à l'application", f"{r['id']} ")
        if self.dec.get("classement") not in (None, "sensible"):
            self._dit("hors_base", "classement", "classement")
        for x in self.dec.get("donnees_personnelles") or []:
            if x["attribut"] in self.chemins:
                self._dit("hors_base", f"{x['attribut']} : conservation", self._complet(x["attribut"]), "conservation")

    def verifier_avertissements(self) -> None:
        def dit(quoi: str, *mots: str | tuple[str, ...]) -> None:
            self._dit("avertissements", quoi, *mots)
        if self.table is None:
            dit("absence de traducteur", "Aucun traducteur")
        listes = {(e.collection["nom"], e.chemin) for l in self.elements.values() for e in l if e.liste}
        for l in self.mpd["lectures"]:
            if l["acces"] in ("parcours", "index_manquant"):
                dit(f"{l['id']} : accès", l["id"], l["collection"], "lue" if l["acces"] == "parcours" else "refuse")
            depart = next((x["depuis"] for x in self.exemples.get("lectures", []) if x["id"] == l["id"]), None)
            if any((e.collection["nom"], e.chemin) in listes for e in self.elements.get(depart, [])):
                dit(f"{l['id']} : part d'une liste", l["id"], "part d'éléments rangés")

        for c in self.mpd["collections"]:
            if c["cle"]["nature"] == "metier":
                dit(f"{c['nom']} : clé métier", c["nom"], "ne pourra plus changer")
                if self.base == "firestore" and self.type_cle(c)["base"] == "texte":
                    self._dit("hors_base", f"{c['nom']}.id : valeurs que Firestore refuse", f"{c['nom']}.id", "refuse une clé")
        for l in self.elements.values():
            for e in l:
                if e.boite and e.boite["via"].startswith("REL"):
                    dit(f"{e.collection['nom']}.{e.chemin} : suppression du contenant", f"{e.collection['nom']}.{e.chemin}", "supprimer un document")
                if e.boite and e.boite["multiple"] and e.boite["max"] > 1000:
                    dit(f"{e.collection['nom']}.{e.chemin} : longue liste", f"{e.collection['nom']}.{e.chemin}", str(e.boite["max"]))
        for s in self.mcd.get("specialisations", []):
            dit(f"{s['id']} : sous-types réunis", s["id"])
        copies = Counter(f.champ["origine"] for f in self.natures["copie"])
        for a in (a for a, n in copies.items() if n > 1 and a in self.chemins):
            dit(f"{a} : plusieurs copies", self._complet(a), "recopiée")
        conservees = {x["attribut"] for x in self.dec.get("donnees_personnelles") or []}
        for f in self.natures["donnee"]:
            a, ici = self.dico.get(f.champ["origine"], {}), f"{f.collection['nom']}.{f.chemin}"
            if a.get("donnee_personnelle") and self.dec.get("donnees_personnelles") is not None and a["id"] not in conservees:
                dit(f"{ici} : donnée personnelle", ici, "conservation")
            if f.champ["type"]["base"] == "decimal" and not f.champ["type"]["precision"]:
                dit(f"{ici} : précision", ici, "précision")
            if f.champ["type"]["base"] == "flottant":
                dit(f"{ici} : valeur approchée", ici, "approchée")

    def verifier_techniques(self) -> None:
        choix = self.dec.get("colonnes_techniques") or {}
        for c in self.mpd["collections"]:
            voulus = {f"decision:{k}" for k, v in choix.items() if v["tables"] == "toutes" or c["origine"] in v["tables"]}
            trouves = {f.champ["origine"] for f in self.natures["technique"] if f.collection is c and f.element == c["origine"]}
            if voulus != trouves:
                self.dire(c["origine"], "champs techniques différents de la décision")
                continue
            attendus = [(f"decision:{k}", nom, {"base": base, "longueur": n, "precision": None, "echelle": None}, oblige, defaut) for k in TECHNIQUES
                        if f"decision:{k}" in voulus for nom, base, n, oblige, defaut, auteur in TECHNIQUES[k] if not auteur or choix[k].get("auteur")]
            siens = [(x["origine"], x["nom"].replace("_", "").lower(), x["type"], x["obligatoire"], x["defaut"]) for x in c["champs"] if x["nature"] == "technique"]
            if sorted(attendus, key=str) != sorted(siens, key=str):
                self.dire(c["origine"], "nom, type ou obligation d'un champ technique différents de ce que la décision ajoute")
        if any(e.boite and x["nature"] == "technique" for l in self.elements.values() for e in l for x in e.champs):
            self.pb.append("champ technique dans un élément imbriqué")

    def verifier_decisions(self) -> None:
        """Une décision sans effet, ou prise deux fois, trompe celui qui la relit."""
        for i, n in Counter(l["association"] for l in self.liens).items():
            if n > 1 or i not in self.rels:
                self.dire(i, "forme décidée deux fois" if i in self.rels else "décision sur une association inconnue")
        doubles = Counter((c["donnee"], c["dans"], c["par"]) for c in self.copies)
        self.pb += [f"{a} : copie décidée {n} fois dans {self.noms.get(d, d)}" for (a, d, _), n in doubles.items() if n > 1]
        self.pb += [f"{s['association']} : suppression décidée sans effet, association inconnue" for s in self.dec["suppressions"] if s["association"] not in self.rels]


def fidelite(mcd: dict, dico: dict, mpd: dict, decisions: dict, exemples: dict, famille: str | None = None, garanties: dict | None = None,
             regles: dict | None = None) -> list[str]:
    """Écarts entre le schéma de documents et ce que l'utilisateur a validé. `garanties` : table du traducteur, None s'il n'y en a pas."""
    r = Relecture(mcd, dico, mpd, decisions, exemples, famille, garanties, regles)
    r.attendus()
    for verifier in (r.verifier_places, r.verifier_references, r.verifier_donnees, r.verifier_copies, r.verifier_cles, r.verifier_contraintes,
                     r.verifier_silences, r.verifier_lectures, r.verifier_techniques, r.verifier_decisions, r.verifier_entete, r.verifier_tailles, r.verifier_limites,
                     r.verifier_hors_base, r.verifier_avertissements):
        try:
            verifier()
        except (LookupError, TypeError, AttributeError, StopIteration, ValueError) as exc:      # schéma trop faux pour aller au bout : jamais accepté pour autant
            r.pb.append(f"relecture arrêtée ({verifier.__name__.replace('_', ' ')}) : le schéma ne suit pas le modèle, ou ce contrôle a un défaut "
                        f"({type(exc).__name__} {exc})")
    return list(dict.fromkeys(r.pb))
