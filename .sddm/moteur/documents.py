"""Modèle validé + décisions -> schéma neutre de documents (mpd-documents.json). Déterministe, sans IA.

Deux entrées : `propositions`, ce que le moteur conseille et pourquoi, jamais appliqué ; `construire`, le schéma, à partir
de ce que l'utilisateur a tranché. Une décision impossible lève ValueError.
Une donnée facultative sans valeur est un champ absent, jamais `null`.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, NamedTuple

from moteur import acces_documents, calcul, dialectes, limites_documents, mld
from moteur.commun import FONCTIONS
from moteur.dialectes.base import jetons
from moteur.index import peu_de_valeurs
from moteur.limites_documents import LIMITES, OCTETS_CARACTERE, UNICITES, nombre
from moteur.plan_documents import Plan, en_clair, en_decision, proposer

PART_ALERTE = 0.5       # part de la limite d'un document à partir de laquelle on prévient
TABLEAU_GRAND = 1000    # éléments


class Poids(NamedTuple):
    """Plus grand nombre d'octets de chaque type, et ce que le format ajoute, d'après la documentation de la base."""
    types: dict[str, int]
    texte: int      # en plus des caractères
    champ: int      # en plus du nom
    boite: int      # pour chaque document, objet ou liste
    element: int    # pour chaque élément d'une liste, en plus de son rang


POIDS = {
    # BSON : type, nom, zéro final, valeur ; un élément de liste a son rang pour nom.
    "mongodb": Poids({"entier": 8, "grand_entier": 8, "flottant": 8, "decimal": 16, "booleen": 1, "date": 8, "date_heure": 8, "date_heure_fuseau": 37,
                      "heure": 20, "uuid": 41, "natif": 12}, 5, 2, 5, 2),
    # Pas de décimal exact : il se garde en texte.
    "firestore": Poids({"entier": 8, "grand_entier": 8, "flottant": 8, "booleen": 1, "date": 8, "date_heure": 8, "date_heure_fuseau": 33,
                        "heure": 16, "uuid": 37, "natif": 21}, 1, 1, 32, 0),
    # Un nombre prend un octet pour deux chiffres ; les dates sont des textes ISO 8601.
    "dynamodb": Poids({"entier": 8, "grand_entier": 12, "flottant": 11, "decimal": 21, "booleen": 1, "date": 10, "date_heure": 26, "date_heure_fuseau": 32,
                       "heure": 15, "uuid": 36}, 0, 1, 3, 1)}
NIVEAUX = {"base": "garanti par la base", "structure": "garanti par la forme du document",
           "client": "garanti seulement pour les applications web et mobiles ; un programme serveur passe outre",
           "application": "à programmer dans l'application", None: "non établi, faute de traducteur : à programmer dans l'application"}
TENUS = ("base", "structure")
GARANTIES = ("obligation", "type", "longueur", "structure_fermee", "minimum_imbrique", "maximum_imbrique", "reference", "suppression",
             "defaut", "copie")
GENERALES = {"obligation": "données obligatoires", "type": "types", "longueur": "longueurs maximales", "structure_fermee": "refus d'un champ inconnu",
             "minimum_imbrique": "minimum des listes et objets imbriqués", "maximum_imbrique": "maximum des listes"}
# Ce que l'application écrit elle-même dans chaque champ technique.
A_FAIRE = {
    "creation": "{0} : à écrire par l'application à la création, en UTC pour la date",
    "modification": "{0} : à écrire par l'application à chaque modification, en UTC pour la date",
    "suppression_logique": "{0} : un document supprimé ainsi reste en base ; l'application l'écarte de ses lectures, et ses valeurs uniques "
                           "restent prises",
    "version": "{0} : l'application l'augmente de 1 à chaque modification, et refuse d'écrire si elle a changé depuis la lecture",
    "societe": "{0} : la base n'oblige pas à la remplir ; l'application la renseigne et filtre dessus. Les unicités valent toutes sociétés "
               "confondues",
}
# Chercher ou compter, puis écrire, laisse passer deux écritures simultanées : les deux doivent toucher un même élément. Pages relues le 29/12/2026.
# DynamoDB : aucune Query dans une transaction (docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_TransactWriteItems.html).
# Firestore : une transaction des SDK web ne lit que par clé (firebase.google.com/docs/reference/js/firestore_.transaction).
# MongoDB : une transaction peut lire un état ancien, et n'échoue que si une autre écriture modifie un document qu'elle modifie aussi
# (mongodb.com/docs/manual/core/transactions-production-consideration).
# https://firebase.google.com/docs/firestore/transaction-data-contention : isolation sérialisable.
# Réservations, compteurs et verrous vont à part : les fichiers livrés refusent un champ ou une collection que le plan ne connaît pas, et DynamoDB refuse
# une transaction qui vise deux fois le même élément (docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html).
RESERVER = "réserver la valeur, car la chercher avant d'écrire laisse passer deux écritures simultanées : créer dans la même transaction {0} ; le remplacer " \
           "ou le retirer avec l'original"
COMPTER = "tenir un compteur par valeur de {{champ}}, dans une {0} à part, créée par l'application (absent, il vaut zéro). Dans la transaction de chaque écriture, " \
          "l'augmenter quand un élément commence à compter ({{plus}}), {1} ; le diminuer quand il cesse de compter ({{moins}})"
CONSEILS = {
    None: {"unique": RESERVER.format("un élément dont la clé est cette valeur, en exigeant qu'il n'existe pas"),
           "compteur": COMPTER.format("collection", "en refusant au-delà du maximum"),
           "transitions": "changer l'état par une mise à jour conditionnelle, qui nomme l'état de départ attendu",
           "document": "contrôler le document lu, et ne l'écrire que s'il n'a pas changé depuis",
           "autre": "le lire dans la transaction de l'écriture, et refuser si un autre le change entre-temps",
           "suppression": "chercher et supprimer dans une même transaction, qu'un lien ajouté entre-temps fait échouer ; si la base ne le permet pas, tenir un "
                          "compteur des liens, et ne supprimer qu'à zéro"},
    "dynamodb": {"unique": RESERVER.format("(TransactWriteItems) un élément dont la clé est cette valeur, sous condition attribute_not_exists"),
                 "compteur": COMPTER.format("table", "sous la condition qu'il soit absent ou sous le maximum"),
                 "document": "contrôler l'élément lu, et ne l'écrire que sous condition (ConditionExpression) qu'il n'a pas changé depuis",
                 "autre": "le contrôler par un ConditionCheck, dans la transaction de l'écriture ; une transaction ne vise qu'une fois un même élément : y réunir "
                          "toutes ses conditions, dans l'écriture elle-même si elle le modifie",
                 "suppression": "tenir un compteur des liens par élément désigné, dans une table à part, créée par l'application : l'augmenter et le diminuer dans la "
                                "transaction qui ajoute ou retire un lien ; ne supprimer que dans une transaction qui le contrôle, absent ou à zéro"},
    "firestore": {"unique": RESERVER.format("un document dont l'identifiant est tiré de cette valeur, après y avoir lu qu'il n'existe pas"),
                  "compteur": COMPTER.format("collection", "après l'avoir lu, et refuser au-delà du maximum"),
                  "transitions": "lire l'état dans la transaction qui le change, et refuser si le passage n'est pas permis",
                  "document": "lire le document dans la transaction qui l'écrit, et y faire ce contrôle",
                  "autre": "le lire dans la transaction de l'écriture",
                  "suppression": "supprimer depuis un programme serveur, qui cherche d'abord, dans la même transaction, ce qui désigne le document ; une transaction "
                                 "web ou mobile ne sait pas chercher"},
    "mongodb": {"unique": RESERVER.format("un document dont `_id` est cette valeur, que la base refuse en double"),
                "compteur": COMPTER.format("collection", "par une mise à jour avec `upsert` dont le filtre exige qu'il soit sous le maximum : au maximum, la base refuse un second `_id`"),
                "document": "contrôler le document lu, et ne l'écrire que par une mise à jour dont le filtre exige qu'il n'a pas changé depuis",
                "autre": "le lire dans la transaction de l'écriture, après y avoir modifié son verrou, car une simple lecture peut rendre un état ancien. Un verrou est "
                         "un document de même `_id`, dans une collection à part, créée par l'application, dont findOneAndUpdate, avec `upsert`, augmente un "
                         "nombre ; toute transaction qui supprime l'élément, ou en change l'état contrôlé, commence par le même verrou",
                "suppression": "dans une même transaction, modifier d'abord le verrou du document, puis chercher ce qui le désigne, puis supprimer"}}
CONTROLER = "contrôler la valeur avant d'écrire"


@dataclass
class Lieu:
    """Place d'un élément du modèle : sa collection, son chemin dans le document, et ce qu'on y trouve."""
    collection: dict
    chemin: str             # vide à la racine du document
    champs: list[dict]
    objet: dict | None      # le champ `objets` qui le porte
    liste: str | None       # chemin de la liste qui le contient, directement ou non
    facultatif: bool

    def vers(self, nom: str) -> str:
        return f"{self.chemin}.{nom}" if self.chemin else nom


@dataclass
class Place:
    """Où se lit une donnée ou une référence. `dedans` : lien vers le contenant, tenu par la forme, sans champ."""
    lieu: Lieu
    champ: dict | None
    dedans: bool = False

    @property
    def chemin(self) -> str:
        return self.lieu.vers(self.champ["nom"]) if self.champ else "id" if not self.dedans else self.lieu.chemin


def parcourir(champs: list[dict], devant: str = "") -> Iterator[tuple[str, dict]]:
    """(chemin, champ) de tous les champs, éléments imbriqués compris."""
    for c in champs:
        yield devant + c["nom"], c
        if c["nature"] == "objets":
            yield from parcourir(c["champs"], f"{devant}{c['nom']}.")


def _type(a: dict) -> dict:
    return {"base": a["type"], "longueur": a.get("longueur"), "precision": a.get("precision"), "echelle": a.get("echelle")}


def _simple(base: str, longueur: int | None = None) -> dict:
    return {"base": base, "longueur": longueur, "precision": None, "echelle": None}


class Constructeur:
    def __init__(self, dico: dict, regles: dict, mcd: dict, exemples: dict, decisions: dict, famille: str, designation=None) -> None:
        self.designation = designation
        self.plan = Plan(dico, mcd, decisions)
        self.dico, self.mcd, self.dec, self.famille = self.plan.dico, mcd, decisions, famille
        self.brut, self.regles, self.lectures = dico, regles["regles"], exemples.get("lectures", [])
        self.ents, self.rels = self.plan.ents, self.plan.rels
        self.moteur = (decisions.get("moteur") or {}).get("nom") or "autre"
        self.table = dialectes.garanties(self.moteur)
        self.poids = POIDS.get(self.moteur, POIDS["mongodb"])       # base inconnue : un ordre de grandeur
        self.collections: dict[str, dict] = {}
        self.types_cles: dict[str, dict] = {}
        self.lieux: dict[str, Lieu] = {}
        self.places: dict[str, Place] = {}                      # ATT -> place
        self.refs: dict[tuple[str, int], Place] = {}            # (association, patte visée) -> place
        self.copies: dict[tuple[str, str, int], Place] = {}     # (ATT, association, patte visée) -> place
        self.noms: set[str] = set()
        self.uniques_indexees = famille != "cle_valeur" and self.moteur != "firestore"
        self.ignore_absents = not self.uniques_indexees     # un document sans l'un des champs d'un index n'y est pas
        self.avert: list[str] = []
        self.hors: list[str] = []

    def niveau(self, cle: str) -> str | None:
        """Ce que le traducteur dit de cette règle ; ce qu'il ne connaît pas va à l'application."""
        return None if self.table is None else self.table.get(cle, "application")

    # --- noms ---------------------------------------------------------------
    def nom(self, *parties: str) -> str:
        liste, style = mld.mots("_".join(parties)), self.dec["nommage"]
        if style == "snake_case":
            n = "_".join(m.lower() for m in liste)
        else:
            n = "".join(m[:1].upper() + (m[1:].lower() if m.isupper() else m[1:]) for m in liste)
            n = n[:1].lower() + n[1:] if style == "camelCase" else n
        if len(n) > mld.LONGUEUR_MAX_NOM:
            n = f"{n[:mld.LONGUEUR_MAX_NOM - 9]}_{hashlib.sha256(n.encode()).hexdigest()[:8]}"
        return n

    def nom_unique(self, *parties: str) -> str:
        """Nom d'une règle ou d'un index : le même ne sert qu'une fois dans tout le schéma."""
        base = n = self.nom(*parties)
        i = 2
        while n.lower() in self.noms:
            n, i = f"{base[:mld.LONGUEUR_MAX_NOM - 4]}_{i}", i + 1
        self.noms.add(n.lower())
        return n

    # --- collections et champs ------------------------------------------------
    def poser(self, l: Lieu, champ: dict) -> Place:
        if any(c["nom"].lower() == champ["nom"].lower() for c in l.champs) or not l.chemin and champ["nom"].lower() == "id":
            ou = l.collection["nom"] + (f".{l.chemin}" if l.chemin else "")
            raise ValueError(f"champ en double dans {ou} : {champ['nom']} ; renomme la donnée, ou donne un rôle ou un `nom` au lien")
        l.champs.append(champ)
        return Place(l, champ)

    def creer(self) -> None:
        cles = self.dec["cle_primaire"]
        for i in self.plan.collections():
            x = self.ents.get(i) or self.rels[i]
            nature = cles["exceptions"].get(i, cles["strategie"])
            origines = x["identifiant"]["attributs"] if nature == "metier" else []
            type_ = _type(self.dico[origines[0]]) if origines else _simple("texte", self.plan.longueur_composee(i)) if nature == "composee" else _simple(nature)
            self.types_cles[i] = type_
            self.collections[i] = {"nom": self.nom(x["nom"]), "origine": i, "commentaire": x.get("definition") or f"Association {x['nom']}",
                                   "cle": {"champ": "id", "nature": nature, "origines": list(origines), **(
                                       {"nom": self.dico[origines[0]]["nom"], "type": type_} if origines else {"type": type_} if nature == "composee" else {})},
                                   "champs": [], "uniques": [], "index": [], "regles": []}
            if origines:
                self.cle_metier(self.collections[i]["nom"], self.dico[origines[0]])
        noms = [c["nom"].lower() for c in self.collections.values()]
        if len(set(noms)) < len(noms):
            raise ValueError("deux collections portent le même nom : renomme une entité ou une association")
        for i, c in self.collections.items():
            self.lieux[i] = Lieu(c, "", c["champs"], None, None, False)
            self.remplir(i)

    def cle_metier(self, nom: str, a: dict) -> None:
        """Ce que la base exige d'une clé, et ce qu'elle interdit ensuite."""
        base, limite = dialectes.NOSQL.get(self.moteur, self.moteur), LIMITES.get(self.moteur, {}).get("cle")
        ici = f"{nom} : la clé est « {a['nom']} »"
        limites_documents.sans_booleen(self.moteur, ici, {a["nom"]: a["type"]})
        if limite and a["type"] == "texte":
            if not a.get("longueur"):
                self.avert.append(f"{ici}, de longueur non décidée ; {base} refuse une clé de plus de {nombre(limite)} octets")
            elif (n := int(a["longueur"]) * OCTETS_CARACTERE) > limite:
                raise ValueError(f"{ici}, jusqu'à {nombre(n)} octets, et {base} en accepte {nombre(limite)} ; choisis « uuid »")
            if self.moteur == "firestore":
                siennes = [c for c in self.mcd["contraintes"] if c.get("attribut") == a["id"]]
                permis = {str(v): str(v) for v in [*(a.get("valeurs") or []), *(v for c in siennes if c["type"] == "valeurs" for v in c["valeurs"])]}
                permis |= {m: "".join("a" if genre else x for genre, x in jetons(m)) for c in siennes if c["type"] == "format" for m in c["modeles"]}
                for dit, v in permis.items():
                    if "/" in v or v in (".", "..") or re.fullmatch("__.*__", v):
                        raise ValueError(f"{ici}, et le modèle y permet « {dit} » ; Firestore refuse une clé qui contient « / », qui vaut « . » ou "
                                         "« .. », ou de la forme __x__ ; choisis « uuid »")
                self.hors.append(f"{nom}.id : Firestore refuse une clé qui contient « / », qui vaut « . » ou « .. », ou de la forme __x__ ; "
                                 "à contrôler par l'application avant d'écrire")
        self.avert.append(f"{ici} : sa valeur ne pourra plus changer. La corriger demande de recréer le document et chaque référence vers lui")

    def remplir(self, i: str) -> None:
        l = self.lieux[i]
        for a in (self.ents.get(i) or self.rels[i])["attributs"]:
            if a in l.collection["cle"]["origines"]:
                self.places[a] = Place(l, None)
            else:
                self.donnee(l, a)
        for r in self.mcd["associations"]:
            for f in (f for f in self.plan.refs if f.rel == r["id"] and f.porteur == i):
                self.reference(l, f)
            for j, c in self.plan.contenus.items():
                if c.parent == i and c.via == r["id"]:
                    self.imbriquer(l, j, r["pattes"][c.patte]["min"], self.plan.liens[r["id"]])
        for s in self.mcd.get("specialisations", []):
            for j in s["enfants"] if s["parent"] == i else []:
                self.imbriquer(l, j, 0, {})

    def donnee(self, l: Lieu, att: str) -> None:
        a = self.dico[att]
        if a["type"] is None or a["obligatoire"] is None:
            raise ValueError(f"{att} ({a['nom']}) : type ou caractère obligatoire non décidé")
        defaut = a["defaut"] if a["defaut"] is None or isinstance(a["defaut"], dict) else {"valeur": a["defaut"]}
        self.places[att] = self.poser(l, {"nom": self.nom_court(att), "nature": "donnee", "origine": att, "obligatoire": a["obligatoire"],
                                          "type": _type(a), "defaut": defaut, "commentaire": a["definition"]})

    def nom_court(self, att: str) -> str:
        """Le nom de l'élément n'est pas répété dans celui du champ, sauf si ce qui reste est déjà pris. Les plans d'avant gardent leurs noms."""
        a, element = self.dico[att], self.plan.porteurs[att]
        if not self.designation:
            return self.nom(a["nom"])
        x = self.ents.get(element) or self.rels[element]

        def utiles(mots: list[str]) -> str:
            return self.nom("_".join(m for i, m in enumerate(mots, 1) if m.lower() not in mld.ARTICLES or i == len(mots)) or a["nom"])
        court = utiles(mld.sans_element(a["nom"], x["nom"]))
        autres = {utiles(mld.mots(self.dico[i]["nom"])).lower() for i in x["attributs"] if i != att} | {
            utiles(mld.sans_element(self.dico[i]["nom"], x["nom"])).lower() for i in x["attributs"] if i != att}
        return court if court.lower() not in autres | {"id"} else utiles(mld.mots(a["nom"]))

    def designer(self, patte: dict, entite: dict) -> tuple[str, ...]:
        """Ce qui nomme une référence. Un projet né avec le parcours unique dit l'élément visé puis son rôle : `agent_retour_id`."""
        return self.designation(patte, entite) if self.designation else (patte.get("role") or entite["nom"],)

    def reference(self, l: Lieu, f) -> None:
        r = self.rels[f.rel]
        patte = r["pattes"][f.patte]
        cible = self.plan.identite(patte["entite"])
        vise = self.collections[cible]["nom"]
        # Un sous-type a l'adresse de son parent, mais garde son nom : « client_id », pas « personne_id ».
        nom = self.nom(*self.designer(patte, self.ents[patte["entite"]]), "id")
        action = next((s["action"] for s in self.dec["suppressions"] if s["association"] == r["id"]
                       and (s.get("patte") is None or mld.designe(patte, s["patte"]))), "interdire")
        self.refs[(r["id"], f.patte)] = self.poser(l, {
            "nom": nom, "nature": "reference", "origine": r["id"], "obligatoire": f.obligatoire, "type": dict(self.types_cles[cible]),
            "multiple": f.multiple, "max": self.plan.liens[r["id"]]["max"] if f.multiple else None,
            "reference": {"collection": vise, "patte": patte.get("role") or patte["entite"], "suppression": action},
            "commentaire": f"Association {r['nom']}"})
        for c in (c for c, g in self.plan.copies if g == f):
            a = self.dico[c["donnee"]]
            champ = self.nom(a["nom"])
            if self.designation:        # `parent_employeur_1_nom` : on voit de qui vient la copie
                element = self.ents[patte["entite"]]["nom"]
                mots = min((mld.sans_element(a["nom"], x) for x in (element, mld.mots(element)[0])), key=len)
                reste = [m for m in mots if m.lower() not in mld.ARTICLES]
                champ = self.nom(nom.removesuffix("_id"), "_".join(reste) or a["nom"])
            if any(x["nom"].lower() == champ.lower() for x in l.champs):
                champ = self.nom(nom.removesuffix("_id") if nom.endswith("_id") else nom, a["nom"])
            # Le chemin de l'original se complète une fois toutes les collections remplies.
            self.copies[(c["donnee"], r["id"], f.patte)] = self.poser(l, {
                "nom": champ, "nature": "copie", "origine": c["donnee"], "obligatoire": bool(a["obligatoire"]) and f.obligatoire, "type": _type(a),
                "copie": {"collection": vise, "champ": "", "par": nom, "mise_a_jour": c["mise_a_jour"]},
                "commentaire": f"{a['definition']} (recopié)"})

    def imbriquer(self, l: Lieu, j: str, mini: int, lien: dict) -> None:
        x, c = self.ents.get(j) or self.rels[j], self.plan.contenus[j]
        champ = {"nom": self.nom(lien.get("nom") or x["nom"]), "nature": "objets", "origine": j, "via": c.via, "obligatoire": mini == 1,
                 "multiple": c.multiple, "min": mini, "max": lien.get("max", 1), "cle": [], "commentaire": x.get("definition") or f"Association {x['nom']}",
                 "champs": []}
        chemin = self.poser(l, champ).chemin
        self.lieux[j] = Lieu(l.collection, chemin, champ["champs"], champ, chemin if c.multiple else l.liste, l.facultatif or not mini)
        self.remplir(j)

    def techniques(self) -> None:
        choix = self.dec.get("colonnes_techniques") or {}
        for cle in (k for k in mld.TECHNIQUES if k in choix):
            cols = [c for c in mld.TECHNIQUES[cle] if choix[cle].get("auteur") or not c[-1]]
            for i, col in self.collections.items():
                if choix[cle]["tables"] == "toutes" or i in choix[cle]["tables"]:
                    for nom, base, longueur, vide, defaut, commentaire, _ in cols:
                        self.poser(self.lieux[i], {"nom": self.nom(nom), "nature": "technique", "origine": f"decision:{cle}", "obligatoire": not vide,
                                                   "type": _simple(base, longueur), "defaut": defaut and dict(defaut), "commentaire": commentaire})
            self.hors.append(A_FAIRE[cle].format(", ".join(self.nom(c[0]) for c in cols)))

    def completer(self) -> None:
        """Ce qui demande que toutes les collections soient remplies : original d'une copie, calculs."""
        for (att, *_), p in self.copies.items():
            p.champ["copie"]["champ"] = self.places[att].chemin
        for a in (a for a in self.dico.values() if a.get("calcul")):
            if pb := calcul.defauts(a, self.dico):
                raise ValueError(pb[0])
            texte = calcul.lisible(calcul.remplacer(a["calcul"], lambda i: {"colonne": self.dico[i]["nom"]}))
            if a["id"] not in self.places:
                self.hors.append(f"{a['id']} {a['nom']} : donnée calculée, non stockée ; l'application calcule {texte}")
                continue
            p = self.places[a["id"]]
            if dehors := [i for i in calcul.donnees(a["calcul"]) if i not in self.places or self.places[i].lieu is not p.lieu]:
                raise ValueError(f"{a['id']} ({a['nom']}) : {', '.join(dehors)} n'est pas dans le même élément ; retire la donnée du modèle, "
                                 "l'application la calcule")
            p.champ["calcul"] = calcul.remplacer(a["calcul"], lambda i: {"colonne": self.places[i].chemin, "base": self.dico[i]["type"]})
            self.hors.append(f"{self.complet(p)} : calculée par l'application à chaque écriture, {texte} ; la base ne la calcule pas")

    @staticmethod
    def complet(p: Place) -> str:
        return f"{p.lieu.collection['nom']}.{p.chemin}"

    # --- contraintes ----------------------------------------------------------
    def place(self, ref: str) -> Place:
        """Une donnée, un lien, ou une patte : REL-001/ENT-002, REL-001/rôle."""
        rel, _, patte = ref.partition("/")
        if (r := self.rels.get(rel)) is None:
            if ref not in self.places:
                raise ValueError(f"{ref} : ne correspond à aucun champ")
            return self.places[ref]
        lien = next(((i, c) for i, c in self.plan.contenus.items() if c.via == rel), None)
        if lien and mld.porteur(r["pattes"]):       # l'élément vit dans son contenant : ce lien n'a pas de champ
            return Place(self.lieux[lien[0]], None, True)
        cotes = [n for n, x in enumerate(r["pattes"]) if any(x is y for y in mld.visees(r)) and (not patte or mld.designe(x, patte))]
        if len(cotes) != 1:
            raise ValueError(f"{ref} : ne désigne pas un seul lien ; attendu : " + " ou ".join(
                f"{rel}/{x.get('role') or x['entite']}" for x in mld.visees(r)))
        if (rel, cotes[0]) in self.refs:
            return self.refs[(rel, cotes[0])]
        # Côté du contenant : l'association est imbriquée, ou c'est une liste de références.
        return Place(self.lieux[rel], None, True) if lien else Place(self.refs[(rel, 1 - cotes[0])].lieu, self.refs[(rel, 1 - cotes[0])].champ, True)

    def champ(self, c: dict, ref: str) -> str:
        """Chemin d'un élément de contrainte qui doit être un vrai champ."""
        p = self.place(ref)
        if p.dedans:
            raise ValueError(f"{c['id']} ({c['type']}) : le lien {ref} est tenu par l'imbrication, il n'est jamais vide et ne se contrôle pas ; "
                             "choisis une autre forme pour cette association")
        return p.chemin

    def si(self, c: dict) -> dict:
        return {"si": {"chemin": self.champ(c, c["si"]["attribut"]), **{k: v for k, v in c["si"].items() if k != "attribut"}}} if "si" in c else {}

    def regle(self, l: Lieu, type_: str, origine: str, justifie: list[str], nom: tuple[str, ...], garantie: str | None, **k: Any) -> dict:
        """Le nom de la collection s'intercale après le préfixe : ck_commande_remise."""
        r = {"nom": self.nom_unique(nom[0], l.collection["nom"], *nom[1:]), "type": type_, "origine": origine, "justifie_par": list(justifie),
             "garantie": garantie, **k}
        l.collection["regles"].append(r)
        return r

    def sans_opaque(self, ici: str, places: list[Place]) -> None:
        for p in places:
            if p.champ and p.champ.get("type", {}).get("base") in ("json", "binaire"):
                raise ValueError(f"{ici} : {self.complet(p)} est un fichier ou un contenu JSON, il ne porte ni clé, ni index, ni règle")

    def contraintes(self) -> None:
        listees = {c["attribut"] for c in self.mcd["contraintes"] if c["type"] == "valeurs"}
        for a in self.dico.values():
            if a.get("valeurs") and a["id"] in self.places and a["id"] not in listees:
                p = self.places[a["id"]]
                self.regle(p.lieu, "valeurs", a["id"], [a["id"]], ("ck", p.chemin), self.niveau("valeurs"), chemin=p.chemin, valeurs=list(a["valeurs"]))
                listees.add(a["id"])
        for c in self.mcd["contraintes"]:
            if (f := getattr(self, f"c_{c['type']}", None)) is None:
                raise ValueError(f"{c['id']} : contrainte « {c['type']} » inconnue du plan des documents")
            f(c, listees)

    def _simple_regle(self, c: dict, suffixe: tuple[str, ...] = (), **k: Any) -> None:
        p = self.place(c["attribut"])
        self.sans_opaque(c["id"], [p])
        self.regle(p.lieu, c["type"], c["id"], c["justifie_par"], ("ck", p.chemin, *suffixe), self.niveau(c["type"]), chemin=p.chemin, **k)

    def c_valeurs(self, c: dict, _) -> None:
        self._simple_regle(c, valeurs=c["valeurs"])

    def c_intervalle(self, c: dict, _) -> None:
        self._simple_regle(c, min=c["min"], max=c["max"], min_exclu=c.get("min_exclu", False), max_exclu=c.get("max_exclu", False))

    def c_format(self, c: dict, _) -> None:
        self._simple_regle(c, ("format",), modeles=c["modeles"])

    def meme_element(self, c: dict, refs: list[str]) -> Lieu:
        lieux = [self.place(x).lieu for x in refs]
        if dehors := [x for x, l in zip(refs, lieux) if l is not lieux[0]]:
            raise ValueError(f"{c['id']} ({c['type']}) : {', '.join(dehors)} n'est pas dans le même document ou le même élément imbriqué ; "
                             "donne à la règle la destination `application`")
        return lieux[0]

    def c_comparaison(self, c: dict, _) -> None:
        l = self.meme_element(c, [c["gauche"], c["droite"]])
        g, d = self.champ(c, c["gauche"]), self.champ(c, c["droite"])
        self.regle(l, "comparaison", c["id"], c["justifie_par"], ("ck", g, d), self.niveau("comparaison"), gauche=g, operateur=c["operateur"], droite=d)

    def c_condition(self, c: dict, _) -> None:
        l = self.meme_element(c, [c["si"]["attribut"], *c.get("obligatoires", []), *c.get("vides", [])])
        remplis, vides = ([self.champ(c, x) for x in c.get(k, [])] for k in ("obligatoires", "vides"))
        self.regle(l, "condition", c["id"], c["justifie_par"], ("ck", self.si(c)["si"]["chemin"], *remplis, *vides), self.niveau("condition"),
                   **self.si(c), obligatoires=remplis, vides=vides)

    def c_exclusion(self, c: dict, _) -> None:
        l, elements = self.meme_element(c, c["elements"]), [self.champ(c, x) for x in c["elements"]]
        self.regle(l, "exclusion", c["id"], c["justifie_par"], ("ck", *elements), self.niveau("exclusion"), elements=elements, mode=c["mode"])

    def c_unique(self, c: dict, _) -> None:
        self.unique(c["id"], self.meme_element(c, c["attributs"]), [self.place(x) for x in c["attributs"]], c["justifie_par"], self.si(c))

    def c_maximum(self, c: dict, _) -> None:
        p = self.place(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
        if p.dedans:
            liste = p.chemin
            self.regle(p.lieu, "maximum", c["id"], c["justifie_par"], ("mx", liste), self.niveau("maximum" if "si" in c else "maximum_imbrique"),
                       chemin=liste, portee="liste", max=c["max"], **self.si(c))
        else:
            self.regle(p.lieu, "maximum", c["id"], c["justifie_par"], ("mx", p.chemin), self.niveau("maximum"), chemin=p.chemin, portee="collection",
                       max=c["max"], **self.si(c))

    def relie(self, cible: str, source: str, rel: str | None = None) -> dict:
        """Référence qui mène de l'élément `cible` au document de `source` : {} s'ils sont dans le même document."""
        a, b = self.lieux.get(cible), self.lieux[source]
        if a is b or source in self.plan.lignee(cible) or cible in self.plan.lignee(source):
            return {}
        possibles = []
        for r in self.mcd["associations"]:
            pa = mld.porteur(r["pattes"])
            if rel not in (None, r["id"]):
                continue
            if r["id"] == cible:
                possibles += [(r, n) for n, x in enumerate(r["pattes"]) if x["entite"] == source]
            elif pa and pa[0]["entite"] == cible and pa[1]["entite"] == source:
                possibles.append((r, next(n for n, x in enumerate(r["pattes"]) if x is pa[1])))
        if len(possibles) != 1:
            raise ValueError(f"{self.plan.noms[cible]} et {self.plan.noms[source]} : une seule association directe attendue")
        (r, n), = possibles
        if (r["id"], n) not in self.refs:
            return {}
        p = self.refs[(r["id"], n)]
        return {"par": {"collection": p.lieu.collection["nom"], "chemin": p.chemin}}

    def c_transitions(self, c: dict, listees: set[str]) -> None:
        p, interdits = self.place(c["attribut"]), []
        if c["attribut"] not in listees:
            etats = list(dict.fromkeys(c["initiales"] + [x for t in c["transitions"] for x in t]))
            self.regle(p.lieu, "valeurs", c["id"], c["justifie_par"], ("ck", p.chemin), self.niveau("valeurs"), chemin=p.chemin, valeurs=etats)
        ici = self.plan.porteurs[c["attribut"]]
        for i in c.get("interdit_si", []):
            autre, la = self.place(i["attribut"]), self.plan.porteurs[i["attribut"]]
            try:
                par = self.relie(la, ici, i["association"])
            except ValueError:
                par = self.relie(ici, la, i["association"])
            interdits.append({"vers": i["vers"], "collection": autre.lieu.collection["nom"], "chemin": autre.chemin, **par, "valeurs": i["valeurs"]})
        self.regle(p.lieu, "transitions", c["id"], c["justifie_par"], ("tr", p.chemin), self.niveau("transitions"), chemin=p.chemin,
                   initiales=c["initiales"], transitions=c["transitions"], interdit_si=interdits)

    def cible(self, i: str) -> tuple[Lieu, str]:
        """Élément figé par un verrou : (son lieu, son chemin complet)."""
        if i in self.lieux:
            l = self.lieux[i]
            return l, l.collection["nom"] + (f".{l.chemin}" if l.chemin else "")
        p = next((p for (r, _), p in self.refs.items() if r == i and p.champ["multiple"]), None)
        if p is None:
            raise ValueError(f"{i} n'a pas de document ni d'élément à figer")
        return p.lieu, self.complet(p)

    def c_verrou(self, c: dict, _) -> None:
        source, (l, cible) = self.place(c["attribut"]), self.cible(c["cible"])
        par = self.relie(c["cible"], self.plan.porteurs[c["attribut"]])
        libres = [self.champ(c, a) for a in c.get("sauf", [])]
        if c["cible"] in self.lieux:
            # Le verrou fige l'élément du modèle, pas ce que le document contient d'autre : éléments imbriqués, listes, copies tenues à jour.
            for x in l.champs:
                autre = x["nature"] in ("objets", "copie") or x["nature"] == "reference" and x["multiple"] or bool(x.get("calcul"))
                if autre or c.get("sauf") and x["origine"] in ("decision:modification", "decision:version"):
                    libres.append(l.vers(x["nom"]))
        n = 1 + sum(r["type"] == "verrou" for r in l.collection["regles"])
        self.regle(l, "verrou", c["id"], c["justifie_par"], ("vr", str(n)), self.niveau("verrou"), condition={
            "collection": source.lieu.collection["nom"], "chemin": source.chemin, **par, "valeurs": c["valeurs"]}, cible=cible, libres=libres)

    # --- identifiants et unicités -----------------------------------------------
    def cle_unicite(self, col: dict, chemins: list[str], si: dict | None) -> str:
        """Entrée de `GARANTIES` qui répond de cette unicité : une base peut tenir l'une et pas l'autre."""
        if liste := next((x for p in chemins if (x := self.liste_de(col, p))), None):
            if si:
                return "unique_si_liste"
            dans = [x for p, x in parcourir(col["champs"]) if p.startswith(f"{liste}.") and any(q == p or q.startswith(f"{p}.") for q in chemins)]
            return "unique" if all(x["obligatoire"] for x in dans) else "unique_absents_liste"
        return "unique" if not si else "unique_si_vide" if si.get("vide") else "unique_si"

    def unique(self, origine: str, l: Lieu, places: list[Place], justifie: list[str], si: dict | None = None) -> None:
        """Unicité dans toute la collection, ou chez un seul contenant quand elle comprend le lien vers lui."""
        si, champs, dedans = si or {}, [p for p in places if not p.dedans], next((p for p in places if p.dedans), None)
        self.sans_opaque(origine, champs)
        chemins = [p.chemin for p in champs]
        if dedans is None:
            if chemins == ["id"]:
                return      # la clé du document
            if deja := next((u for u in l.collection["uniques"] if set(u["champs"]) == set(chemins) and u.get("si") == si.get("si")), None):
                deja["justifie_par"] += [j for j in justifie if j not in deja["justifie_par"]]
                if origine.startswith("CTR"):
                    deja["contraintes"] = [*deja.get("contraintes", []), origine]
            else:
                l.collection["uniques"].append({
                    "nom": self.nom_unique("uq", l.collection["nom"], *chemins), "champs": chemins, **si,
                    "ignore_absents": l.facultatif or any(p.champ and not p.champ["obligatoire"] for p in champs), "justifie_par": list(justifie),
                    "garantie": self.niveau(self.cle_unicite(l.collection, chemins, si.get("si"))),
                    **({"contraintes": [origine]} if origine.startswith("CTR") else {})})
            if l.liste is None:
                return      # sinon, un index unique ne compare pas deux éléments de la même liste
            liste, plusieurs, noms = l.liste, True, [x.removeprefix(f"{l.liste}.") for x in chemins]
        else:
            # `dedans.champ` : le contenant garde une liste de références, dont chaque élément est sa propre valeur.
            boite, liste = dedans.champ or l.objet, dedans.chemin
            plusieurs, noms = boite["multiple"], [] if dedans.champ else [p.champ["nom"] for p in champs]
            if plusieurs and not champs:
                if not si:
                    raise ValueError(f"{origine} : un seul {boite['nom']} par document, alors que la liste en permet plusieurs ; "
                                     "corrige la cardinalité du modèle")
                self.regle(l, "maximum", origine, justifie, ("mx", liste), self.niveau("maximum"), chemin=liste, portee="liste", max=1, **si)
                return
        if any(r["type"] == "cle_tableau" and r["chemin"] == liste and set(r["champs"]) == set(noms) and r.get("si") in (None, si.get("si"))
               for r in l.collection["regles"]):
            return
        if not si:      # sans condition, elle couvre celle qui en avait une
            l.collection["regles"][:] = [r for r in l.collection["regles"] if not (r["type"] == "cle_tableau" and r["chemin"] == liste and set(r["champs"]) == set(noms))]
        # Un contenant qui n'a qu'un élément ne peut pas avoir de doublon : la forme du document suffit.
        self.regle(l, "cle_tableau", origine, justifie, ("ct", liste, *(noms if origine.startswith("CTR") else ())),
                   self.niveau("cle_tableau") if plusieurs else "structure", chemin=liste, champs=noms, **si)

    def identifiants(self) -> None:
        for e in self.mcd["entites"]:
            i, l = e["identifiant"], self.lieux[e["id"]]
            places = [self.places[a] for a in i["attributs"]]
            for parent in reversed(i.get("relatif_a") or []):
                rels = [r["id"] for r in self.rels.values() if (pa := mld.porteur(r["pattes"])) and (pa[0]["entite"], pa[1]["entite"]) == (e["id"], parent)]
                if len(rels) != 1:
                    raise ValueError(f"{e['nom']} et {self.plan.noms[parent]} : une seule association directe attendue")
                places.insert(0, self.place(rels[0]))
            if places:
                self.unique(e["id"], l, places, [e["id"]])
            if l.objet is None and l.collection["cle"]["nature"] == "composee" and l.collection["origine"] == e["id"]:
                l.collection["cle"]["parties"] = [p.chemin for p in places]
                self.avert.append(f"{l.collection['nom']} : la clé réunit {' et '.join(p.chemin for p in places)} : ces valeurs ne pourront plus changer")
            if l.objet and l.objet["multiple"]:
                l.objet["cle"] = [p.champ["nom"] for p in places if not p.dedans]
        for r in self.mcd["associations"]:
            pa, lien = mld.porteur(r["pattes"]), self.plan.liens[r["id"]]
            siennes = [(n, p) for (i, n), p in self.refs.items() if i == r["id"]]
            if pa:
                if siennes and pa[1]["max"] == "1":
                    self.unique(r["id"], siennes[0][1].lieu, [siennes[0][1]], [r["id"]])
            elif lien["forme"] == "imbriquer":
                l = self.lieux[r["id"]]
                l.objet["cle"] = [p.champ["nom"] for _, p in siennes]
                self.unique(r["id"], l, [Place(l, None, True), *(p for _, p in siennes)], [r["id"]])
            elif lien["forme"] == "referencer":
                (_, p), = siennes
                self.unique(r["id"], p.lieu, [Place(p.lieu, p.champ, True), p], [r["id"]])
            else:
                seules = [p for n, p in siennes if r["pattes"][n]["max"] == "1"]
                for places in [[p] for p in seules] or [[p for _, p in siennes]]:
                    self.unique(r["id"], self.lieux[r["id"]], places, [r["id"]])

    def sous_types(self) -> None:
        for s in self.mcd.get("specialisations", []):
            l, d = self.lieux[s["parent"]], s.get("discriminant")
            if d and self.places[d["attribut"]].lieu is not l:
                raise ValueError(f"{s['id']} : le discriminant {d['attribut']} n'est pas une donnée de {self.plan.noms[s['parent']]}")
            enfants = [{"chemin": self.lieux[i].chemin, "valeur": d["valeurs"][i] if d else None} for i in s["enfants"]]
            if d or s["exclusif"] and len(enfants) > 1 or s["total"]:
                self.regle(l, "sous_type", s["id"], [s["id"]], ("st", s.get("nom") or self.plan.noms[s["parent"]]), self.niveau("sous_type"),
                           discriminant=self.places[d["attribut"]].chemin if d else None, exclusif=s["exclusif"], total=s["total"], enfants=enfants)
            self.avert.append(f"{s['id']} : {', '.join(self.plan.noms[i] for i in s['enfants'])} sont dans le même document que "
                              f"{self.plan.noms[s['parent']]}, car c'est le même élément ; les supprimer sépare ce que le modèle unit")

    # --- index ------------------------------------------------------------------
    def dans_collection(self, i: str, ref: str) -> Place | None:
        """Champ de cette collection qui porte une donnée, une copie de cette donnée, ou un lien."""
        col = self.lieux[i].collection
        rel, _, patte = ref.partition("/")
        siennes = [p for (r, n), p in self.refs.items() if r == rel and (not patte or mld.designe(self.rels[r]["pattes"][n], patte))]
        siennes += [p for (a, *_), p in self.copies.items() if a == ref]
        siennes = ([self.places[ref]] if ref in self.places else []) + siennes
        trouvees = [p for p in siennes if p.lieu.collection is col]
        proches = [p for p in trouvees if p.lieu is self.lieux[i]] or trouvees
        if len(proches) > 1:
            cotes = [self.reference_nommee(r, n) for (r, n), p in self.refs.items() if any(p is x for x in proches)]
            raise ValueError(f"index sur {col['nom']} : {ref} désigne plusieurs champs ({', '.join(p.chemin for p in proches)})"
                             + (f" ; écris {' ou '.join(cotes)}" if cotes else ""))
        return proches[0] if proches else None

    def retrouve(self, i: str, ref: str, chemin: str) -> bool:
        """Une décision d'index qui cite `ref` donne-t-elle bien ce champ ?"""
        try:
            p = self.dans_collection(i, ref)
        except ValueError:
            return False
        return p is not None and p.chemin == chemin

    def reference_nommee(self, rel: str, patte: int) -> str:
        """REL-001, ou REL-001/rôle quand plusieurs champs gardent un lien de cette association."""
        x = self.rels[rel]["pattes"][patte]
        return f"{rel}/{x.get('role') or x['entite']}" if sum(r == rel for r, _ in self.refs) > 1 else rel

    def indexable(self, col: dict, chemin: str) -> bool:
        """DynamoDB n'indexe qu'un champ simple à la racine, et jamais un oui/non ; Firestore n'entre pas dans une liste d'objets."""
        liste = self.liste_de(col, chemin)
        if self.famille == "cle_valeur":
            type_ = self.types_cles[col["origine"]] if chemin == "id" else next((x["type"] for x in col["champs"] if x["nom"] == chemin and "type" in x), {})
            return "." not in chemin and liste is None and not (self.moteur == "dynamodb" and type_.get("base") == "booleen")
        return self.moteur != "firestore" or liste in (None, chemin)

    @staticmethod
    def liste_de(col: dict, chemin: str) -> str | None:
        """Liste où se trouve ce champ, lui-même compris."""
        return next((p for p, x in parcourir(col["champs"]) if x.get("multiple") and (chemin == p or chemin.startswith(f"{p}."))), None)

    def maximum_de(self, col: dict, chemin: str) -> int:
        """Nombre de valeurs de ce champ dans un document plein."""
        return next((x["max"] for x in self._boites(col, chemin) if x.get("multiple")), 1)

    @staticmethod
    def _boites(col: dict, chemin: str) -> list[dict]:
        """Ce champ, et les objets qui le contiennent."""
        return [x for p, x in parcourir(col["champs"]) if chemin == p or chemin.startswith(f"{p}.")]

    def toujours(self, col: dict, chemin: str) -> bool:
        return all(x["obligatoire"] for x in self._boites(col, chemin))

    def en_liste(self, col: dict, chemin: str) -> bool:
        return any(x.get("multiple") for x in self._boites(col, chemin))

    def absents(self, col: dict, x: dict) -> list[str]:
        """Champs dont l'absence fait sortir un document de cet index, ou de cette unicité."""
        champs = [f["chemin"] if isinstance(f, dict) else f for f in x["champs"]]
        return [p for p in champs if not self.toujours(col, p)] if x.get("ignore_absents", self.ignore_absents) else []

    def commence(self, col: dict, champs: list[str], debut: list[str]) -> bool:
        """Un index sur `champs` sert-il partout où un index sur `debut` servirait ?"""
        if self.moteur == "firestore":
            return champs == debut
        if self.partition(len(champs)) > self.partition(len(debut)):
            return False        # il exige plus de champs cherchés que l'autre
        return champs[:len(debut)] == debut and not (self.ignore_absents and not all(self.toujours(col, p) for p in champs[len(debut):]))

    def partition(self, n: int) -> int:
        return limites_documents.partition(self.moteur, n)

    def deja_servi(self, col: dict, chemins: list[str]) -> bool:
        autres = [["id"]] + [u["champs"] for u in col["uniques"] if self.uniques_indexees and "si" not in u and not u["ignore_absents"]]
        return any(self.commence(col, x, chemins) for x in autres + [[f["chemin"] for f in i["champs"]] for i in col["index"]])

    def sollicites(self) -> None:
        """Une base clé-valeur range ses éléments d'après la clé ou le premier champ d'un index : trop peu de valeurs, et tout va au même endroit."""
        for d in self.dec["index"]:
            att, col = d["attributs"][0], self.lieux[d["table"]].collection["nom"]
            if att not in self.dico:
                continue
            ici, peu = f"index sur {col} ({self.dico[att]['nom']} en tête)", peu_de_valeurs(att, self.brut, self.mcd)
            if self.famille == "cle_valeur" and (peu or self.dico[att]["type"].startswith("date")):
                self.avert.append(f"{ici} : {'très peu de valeurs différentes' if peu else 'une date'} ; toutes les écritures iront au même endroit")
            elif peu and len(d["attributs"]) == 1:
                self.avert.append(f"{ici} : très peu de valeurs différentes, il servira rarement seul")
        if self.famille == "cle_valeur":
            for c in (c for c in self.collections.values() if c["cle"]["origines"]):
                if self.types_cles[c["origine"]]["base"].startswith("date"):
                    self.avert.append(f"{c['nom']} : la clé est une date ; toutes les écritures iront au même endroit")

    def index(self) -> None:
        for d in self.dec["index"]:
            if d["table"] not in self.lieux:
                raise ValueError(f"index : {d['table']} ne donne pas de collection")
            col, places = self.lieux[d["table"]].collection, []
            for a in d["attributs"]:
                if (p := self.dans_collection(d["table"], a)) is None:
                    raise ValueError(f"index sur {col['nom']} : {a} n'est pas un champ de cette collection")
                places.append(p)
            self.sans_opaque(f"index sur {col['nom']}", places)
            chemins = [p.chemin for p in places]
            if len({p.chemin if p.champ and p.champ.get("multiple") else p.lieu.liste for p in places} - {None}) > 1:
                raise ValueError(f"index sur {col['nom']} : {', '.join(chemins)} viennent de deux listes différentes, un index n'en suit qu'une")
            limites_documents.sans_booleen(self.moteur, f"index sur {col['nom']}", {
                p.chemin: (p.champ or {}).get("type", self.types_cles[col["origine"]])["base"] for p in places})
            maxi = LIMITES.get(self.moteur, {}).get("champs_index")
            if maxi and len(chemins) > maxi:
                raise ValueError(f"index sur {col['nom']} : {len(chemins)} champs, {dialectes.NOSQL[self.moteur]} en accepte {maxi} par index"
                                 + (", 4 de partition et 4 de tri" if self.moteur == "dynamodb" else "") + " ; garde ceux qui trient ou filtrent le plus")
            if hors := [x for x in chemins if x != "id" and not self.indexable(col, x)]:
                raise ValueError(f"index sur {col['nom']} : {dialectes.NOSQL.get(self.moteur, 'cette base')} n'indexe pas {', '.join(hors)}, dans un "
                                 "élément imbriqué ou une liste ; retire-le")
            if self.moteur == "firestore" and len(chemins) == 1:
                raise ValueError(f"index sur {col['nom']} ({chemins[0]}) : Firestore crée seul l'index de chaque champ, retire-le")
            if self.deja_servi(col, chemins):
                raise ValueError(f"index sur {col['nom']} ({', '.join(chemins)}) : la clé, une unicité ou un autre index sert déjà cette recherche, retire-le")
            tete = self.partition(len(chemins))
            col["index"].append({"nom": self.nom_unique("ix", col["nom"], *chemins), "champs": [{"chemin": x, "sens": "croissant"} for x in chemins],
                                 **({"cles": {"partition": chemins[:tete], "tri": chemins[tete:]}} if self.moteur == "dynamodb" else {}),
                                 "justification": d["justification"], "lectures": []})
        for c in self.collections.values():
            n, limite = len(c["index"]), LIMITES.get(self.moteur, {}).get("index")
            if self.uniques_indexees:
                n += 1 + len(c["uniques"])      # la clé et les unicités sont des index
            if limite and n > limite:
                raise ValueError(f"{c['nom']} : {n} index, {dialectes.NOSQL[self.moteur]} en accepte {limite} par collection ; retires-en"
                                 + (" (quota par défaut, que AWS peut relever sur demande)" if self.moteur == "dynamodb" else ""))

    # --- taille -------------------------------------------------------------------
    def octets(self, champs: list[dict], devant: str, inconnue: list[str]) -> int:
        """Octets d'un document ou d'un objet plein, noms des champs et surcoûts du format compris."""
        p = self.poids
        total = p.boite
        for c in champs:
            chemin = devant + c["nom"]
            un = self.octets(c["champs"], f"{chemin}.", inconnue) if c["nature"] == "objets" else self._octets(c["type"], chemin, inconnue)
            if c.get("multiple"):
                rang = len(str(c["max"] - 1)) if p.element > 1 else 0
                un = p.boite + (un + p.element + rang) * c["max"]
            total += len(c["nom"]) + p.champ + un
        return total

    def _octets(self, t: dict, chemin: str, inconnue: list[str]) -> int:
        if t["base"] == "texte" and t["longueur"]:
            return int(t["longueur"]) * OCTETS_CARACTERE + self.poids.texte
        if t["base"] == "decimal" and "decimal" not in self.poids.types and t["precision"]:
            # En texte : signe, virgule et zéro de tête. Une application peut aussi le garder en nombre : le plus grand des deux.
            return max(int(t["precision"]) + 3 + self.poids.texte, self.poids.types["flottant"])
        if t["base"] == "decimal" and self.moteur == "dynamodb" and t["precision"]:
            return min(int(t["precision"]) // 2 + 3, self.poids.types["decimal"])      # deux chiffres par octet, même décalés, et le signe
        if t["base"] not in self.poids.types:
            inconnue.append(chemin)
        return self.poids.types.get(t["base"], 0)

    def _octets_cle(self, c: dict, inconnue: list[str]) -> int:
        n = self._octets(self.types_cles[c["origine"]], "id", inconnue)
        if self.moteur == "firestore":      # la clé est dans le nom du document, toujours en texte
            return 16 + len(c["nom"]) + 1 + max(n, self.poids.types["date_heure_fuseau"])
        return len("_id") + self.poids.champ + n

    def tailles(self) -> None:
        base = dialectes.NOSQL.get(self.moteur, self.moteur)
        limite = LIMITES.get(self.moteur, {}).get("document")
        for i, c in self.collections.items():
            inconnue: list[str] = []
            n = self._octets_cle(c, inconnue) + self.octets(c["champs"], "", inconnue)
            c["taille"] = {"octets": n, "limite": limite, "inconnue": inconnue}
            dit = f"{c['nom']} : {taille_en_clair(c)}"
            if limite and n > limite:
                raise ValueError(f"{dit}, {base} en accepte {nombre(limite)} ; baisse un maximum, ou référence au lieu d'imbriquer")
            if limite and n > limite * PART_ALERTE:
                self.avert.append(f"{dit}, plus de {PART_ALERTE:.0%} de la limite de {base}, {nombre(limite)}")
            if inconnue:
                types = {"id": self.types_cles[i]} | {p: x["type"] for p, x in parcourir(c["champs"]) if "type" in x}
                textes = [p for p in inconnue if types[p]["base"] == "texte"]
                if textes:
                    self.avert.append(f"{c['nom']} : longueur non décidée pour {', '.join(textes)} ; la taille du document n'est pas connue")
                if decimaux := [p for p in inconnue if types[p]["base"] == "decimal"]:
                    self.avert.append(f"{c['nom']} : nombre de chiffres non décidé pour {', '.join(decimaux)} ; la taille du document n'est pas connue")
                if autres := [p for p in inconnue if p not in textes + decimaux]:
                    self.avert.append(f"{c['nom']} : taille inconnue pour {', '.join(autres)} ; un fichier dans un document compte dans sa limite : "
                                      "garde plutôt son adresse")
            for chemin, x in parcourir(c["champs"]):
                if x.get("multiple") and x["max"] > TABLEAU_GRAND:
                    self.avert.append(f"{c['nom']}.{chemin} : jusqu'à {x['max']} éléments, plus de {TABLEAU_GRAND} ; chaque lecture et chaque "
                                      "écriture transporte toute la liste")

    # --- à programmer, à savoir -----------------------------------------------------
    def conseil(self, quoi: str) -> str:
        return {**CONSEILS[None], **CONSEILS.get(self.moteur, {})}[quoi]

    def conseil_regle(self, c: dict, r: dict) -> str:
        """Ce que l'application écrit pour cette règle, juste même quand deux écritures arrivent ensemble."""
        if r["type"] == "maximum" and r["portee"] == "collection":
            change = f"changement de {r['chemin']}" + (f" ou de {r['si']['chemin']}" if "si" in r else "")
            return self.conseil("compteur").format(champ=r["chemin"], plus=f"création, {change}", moins=f"suppression, {change}")
        if r["type"] in ("maximum", "cle_tableau"):
            return self.conseil("document")
        ailleurs = [x["collection"] for x in ([r["condition"]] if r["type"] == "verrou" else r.get("interdit_si", [])) if x["collection"] != c["nom"]]
        lire = f"l'état qui l'interdit est dans {', '.join(dict.fromkeys(ailleurs))} : {self.conseil('autre')}" if ailleurs else ""
        if r["type"] == "transitions":
            return self.conseil("transitions") + (f" ; {lire}" if lire else "")
        return (lire or self.conseil("document")) if r["type"] == "verrou" else CONTROLER

    def dire(self) -> None:
        """Tout ce que la base ne tient pas, ou dont on ne sait rien, est nommé : jamais passé sous silence."""
        base = dialectes.NOSQL.get(self.moteur) or self.dec["moteur"].get("saisi") or "cette base"
        if self.table is None:
            self.avert.insert(0, f"Aucun traducteur pour {base} : ce que la base garantit elle-même n'est pas établi. Chaque règle est donc comptée "
                                 "comme à programmer dans l'application.")
        if sans := [mot for k, mot in GENERALES.items() if self.niveau(k) not in TENUS]:
            self.hors.append(f"À contrôler par l'application avant d'écrire : {', '.join(sans)}")
        for c in self.collections.values():
            for u in c["uniques"]:
                if u["garantie"] not in TENUS and u["champs"] == c["cle"].get("parties"):
                    self.hors.append(f"{u['nom']} ({', '.join(u['justifie_par'])}) : {unicite_en_clair(c, u)}. À programmer : donner au document la clé "
                                     f"« {'_'.join('{' + p + '}' for p in u['champs'])} », dates écrites AAAA-MM-JJ, et exiger à la création qu'il n'existe pas ; deux documents "
                                     "ne peuvent pas avoir la même clé, donc rien à réserver ailleurs")
                    continue
                if u["garantie"] not in TENUS:
                    self.hors.append(f"{u['nom']} ({', '.join(u['justifie_par'])}) : {unicite_en_clair(c, u)}. À programmer : {self.conseil('unique')}"
                                     + (f" ({pourquoi})" if self.moteur == "mongodb" and (pourquoi := UNICITES.get(self.cle_unicite(c, u["champs"], u.get("si")))) else ""))
            for r in c["regles"]:
                if r["garantie"] not in TENUS:
                    preuves = ", ".join(dict.fromkeys([r["origine"], *r["justifie_par"]]))
                    self.hors.append(f"{r['nom']} ({preuves}) : {regle_en_clair(c, r)}. À programmer : {self.conseil_regle(c, r)}")
        self._dire_liens()
        for c in self.collections.values():
            for chemin, x in parcourir(c["champs"]):
                if x.get("defaut") is not None and x["nature"] == "donnee":
                    d = x["defaut"]
                    v = f"« {_mot(d['valeur'])} »" if "valeur" in d else FONCTIONS[d["fonction"]]
                    self.hors.append(f"{c['nom']}.{chemin} : la valeur par défaut {v} est posée par l'application, la base ne la remplit pas")
                if x["nature"] == "copie":
                    y = x["copie"]
                    quand = "un retard est accepté" if y["mise_a_jour"] != "immediate" else "dans la même opération" + (
                        ", depuis un programme serveur : une transaction web ou mobile ne sait pas chercher les documents à corriger" if self.moteur == "firestore" else "")
                    self.hors.append(f"{c['nom']}.{chemin} recopie {y['collection']}.{y['champ']} : à mettre à jour quand l'original change ; {quand}")
        self._dire_reponses()

    def _dire_liens(self) -> None:
        places = [((r, n), p) for r in self.rels for (i, n), p in self.refs.items() if i == r]
        if places and self.niveau("reference") not in TENUS:
            self.hors.append(f"{', '.join(self.complet(p) for _, p in places)} : la base ne vérifie pas que l'élément désigné existe. À programmer : "
                             + self.conseil("autre") + (". Vers une collection où rien n'est jamais supprimé, une simple lecture suffit" if self.moteur == "mongodb" else ""))
        prudents: dict[str, list[str]] = {}
        for (rel, n), p in places:
            patte, x = self.rels[rel]["pattes"][n], p.champ["reference"]
            if patte["entite"] in self.plan.sous_types:
                self.hors.append(f"{self.complet(p)} désigne un {self.plan.noms[patte['entite']]} : l'application vérifie que ce document de "
                                 f"{x['collection']} est bien de ce sous-type")
            if self.niveau("suppression") not in TENUS:
                decide = any(s["association"] == rel and (s.get("patte") is None or mld.designe(patte, s["patte"])) for s in self.dec["suppressions"])
                ici = self.complet(p)
                retirer = f"retirer sa référence de {ici}, sans supprimer le document qui garde cette liste" + (
                    " ; elle doit en garder au moins une" if p.champ["obligatoire"] else "")
                emporter = f"supprimer aussi chaque document de {p.lieu.collection['nom']} qui le désigne par {ici}" if p.lieu.objet is None else (
                    f"retirer de {p.lieu.collection['nom']} chaque {p.lieu.chemin} qui le désigne par {ici}, sans supprimer le document qui le contient")
                effet = {"interdire": f"à refuser tant que {ici} désigne le document", "cascade": retirer if p.champ["multiple"] else emporter,
                         "annuler": retirer if p.champ["multiple"] else f"vider {ici} partout où il désigne le document"}[x["suppression"]]
                if not decide:
                    prudents.setdefault(x["collection"], []).append(ici)
                    continue
                self.hors.append(f"Suppression dans {x['collection']} : {effet} ; à programmer")
        self.hors += [f"Suppression dans {vers} : à refuser tant que {' ou '.join(l)} désigne le document (aucune décision : le choix le plus prudent) ; à programmer"
                      for vers, l in prudents.items()]
        if places and self.niveau("suppression") not in TENUS:
            vises = ", ".join(dict.fromkeys(p.champ["reference"]["collection"] for _, p in places))
            self.hors.append(f"Supprimer dans {vises} : chercher les liens, puis supprimer, laisse passer un lien ajouté entre-temps. À programmer : "
                             + self.conseil("suppression"))
        for r in self.rels.values():
            contenant = next((c.patte for c in self.plan.contenus.values() if c.via == r["id"]), None)
            if self.plan.liens[r["id"]]["forme"] == "referencer":
                contenant = next(1 - f.patte for f in self.plan.refs if f.rel == r["id"])
            for n, x in enumerate(r["pattes"]):
                seul = contenant is not None and n != contenant and (r["id"], n) not in self.refs       # l'élément imbriqué a toujours son contenant
                if x["min"] == 1 and n != contenant and not seul:
                    self.hors.append(f"{r['id']} {r['nom']} : un {self.plan.noms[x['entite']]} doit avoir au moins un lien ; la base ne le garantit "
                                     "pas, à contrôler dans l'application")
        for c in self.collections.values():
            for chemin, x in parcourir(c["champs"]):
                if x["nature"] == "objets" and x["via"].startswith("REL"):
                    self.avert.append(f"{c['nom']}.{chemin} : supprimer un document de {c['nom']} supprime aussi ce qu'il contient")
        places_ = {}
        for (a, *_), p in self.copies.items():
            places_.setdefault(a, []).append(self.complet(p))
        self.avert += [f"{self.complet(self.places[a])} est recopiée à {len(l)} endroits ({', '.join(l)}) : chaque modification réécrit tous les documents "
                       "concernés" for a, l in places_.items() if len(l) > 1]

    def _dire_reponses(self) -> None:
        """Réponses sans effet sur la forme des documents : elles vont à l'application, jamais à l'oubli."""
        personnelles = {x["attribut"]: x["conservation"] for x in self.dec.get("donnees_personnelles") or []}
        for i in personnelles:
            if i not in self.places or not self.dico[i]["donnee_personnelle"]:
                raise ValueError(f"donnees_personnelles : {i} n'est pas une donnée personnelle placée dans le modèle")
        for i, a in self.dico.items():
            if a["donnee_personnelle"] and i in self.places and self.dec.get("donnees_personnelles") is not None:
                ou = ", ".join(self.complet(p) for p in [self.places[i], *(p for (x, *_), p in self.copies.items() if x == i)])
                if i in personnelles:
                    self.hors.append(f"{ou} : donnée personnelle, conservation : {' '.join(personnelles[i].split())}")
                else:
                    self.avert.append(f"{ou} : donnée personnelle sans durée de conservation décidée")
        if self.dec.get("classement") not in (None, "sensible"):
            self.hors.append("classement : le schéma compare les textes lettre à lettre. Pour confondre majuscules" + (
                " et accents" if self.dec["classement"].endswith("accents") else "") + ", l'application garde et compare une forme normalisée")
        self.hors += [f"{sujet} : {' '.join(note.split())}" for sujet, note in (self.dec.get("notes") or {}).items()]
        for r in self.regles:
            if "application" in (r["destination"] or []):
                self.hors.append(f"{r['id']} {r['enonce']}" + (f" : {r['explication']}" if r.get("explication") else ""))
        for c in self.collections.values():
            for chemin, x in parcourir(c["champs"]):
                t = x.get("type") or {}
                if t.get("base") == "decimal" and not t["precision"]:
                    self.avert.append(f"{c['nom']}.{chemin} : précision non décidée, aucun nombre de chiffres n'est contrôlé")
                elif t.get("base") == "flottant":
                    self.avert.append(f"{c['nom']}.{chemin} : valeur approchée ; pour un montant ou un compte exact, utilise un décimal")

    def construire(self) -> dict[str, Any]:
        if self.plan.pb:
            raise ValueError(self.plan.pb[0])
        if self.plan.sans_forme:
            raise ValueError(f"{', '.join(self.plan.sans_forme)} : aucune forme décidée")
        self.creer(), self.techniques(), self.completer(), self.contraintes(), self.identifiants(), self.sous_types(), self.index(), self.sollicites()
        limites_documents.verifier(self), self.tailles()
        lues = acces_documents.lire(self)
        self.dire()
        self.avert += lues.avertissements
        return {"type": "documents", "famille": self.famille,
                "version": (self.dec.get("moteur") or {}).get("version"), "garanties": {"moteur": self.moteur, **{k: self.niveau(k) for k in GARANTIES},
                              "transaction": None if self.table is None else self.table.get("transaction", "non")},
                "collections": sorted(self.collections.values(), key=lambda c: c["nom"]), "lectures": lues.lectures,
                "avertissements": self.avert, "hors_base": self.hors}


# --- en clair ------------------------------------------------------------------------
def niveau_en_clair(garantie: str | None, resultat: dict | None) -> str:
    """Le niveau tenu, et d'où on le sait : la documentation, un émulateur ou une vraie base. La forme du document et l'application se passent d'essai."""
    if garantie not in ("base", "client"):
        return NIVEAUX[garantie]
    r = resultat or {"verdict": "non_teste"}
    if r["verdict"] == "teste":
        return NIVEAUX[garantie] + (" ; essayé sur l'émulateur officiel, pas sur le service" if r.get("support") == "emulateur" else "")
    return f"{NIVEAUX[garantie]} ; d'après la documentation, " + ("non prouvé : l'essai a échoué" if r["verdict"] == "echec" else "non essayé")


def taille_en_clair(c: dict) -> str:
    """« Au plus » seulement quand c'en est un : base dont le format est connu, et aucune donnée sans taille."""
    t = c["taille"]
    n = f"{nombre(t['octets'])} octets"
    if t["inconnue"]:
        return f"{n} pour un document plein, sans compter {', '.join(t['inconnue'])}, de taille inconnue"
    return f"au plus {n} par document" if t["limite"] else f"environ {n} pour un document plein ; les surcoûts de cette base ne sont pas connus"


def _liste(v: list) -> str:
    return ", ".join(f"« {_mot(x)} »" for x in v)


def _mot(x: Any) -> Any:
    return ("oui" if x else "non") if isinstance(x, bool) else x


def _si(r: dict) -> str:
    if "si" not in r:
        return ""
    s = r["si"]
    return f", quand {s['chemin']} " + (f"vaut {_liste(s['valeurs'])}" if "valeurs" in s else "est vide" if s["vide"] else "est rempli")


def unicite_en_clair(c: dict, u: dict) -> str:
    return f"jamais deux fois la même valeur pour {' + '.join(u['champs'])} dans {c['nom']}{_si(u)}"


def regle_en_clair(c: dict, r: dict) -> str:
    """Une règle du schéma neutre, en une phrase."""
    t, ici = r["type"], f"{c['nom']}.{r['chemin']}" if "chemin" in r else c["nom"]
    if t == "valeurs":
        return f"{ici} : une valeur parmi {_liste(r['valeurs'])}"
    if t == "intervalle":
        bas = [f"{'plus de' if r['min_exclu'] else 'au moins'} {r['min']}"] if r["min"] is not None else []
        haut = [f"{'moins de' if r['max_exclu'] else 'au plus'} {r['max']}"] if r["max"] is not None else []
        return f"{ici} : {' et '.join(bas + haut) or 'sans limite'}"
    if t == "comparaison":
        return f"{ici} : {r['gauche']} {r['operateur']} {r['droite']}"
    if t == "condition":
        return f"{ici}{_si(r)} : " + " ; ".join(f"{', '.join(r[k])} {mot}" for k, mot in (("obligatoires", "obligatoire"), ("vides", "sans valeur")) if r[k])
    if t == "exclusion":
        return f"{ici} : {({'au_plus_un': 'au plus un', 'au_moins_un': 'au moins un', 'exactement_un': 'un et un seul'})[r['mode']]} parmi {', '.join(r['elements'])}"
    if t == "format":
        return f"{ici} : de la forme {' ou '.join(r['modeles'])}"
    if t == "maximum":
        return f"{ici} : au plus {r['max']} élément{'s' if r['max'] > 1 else ''} " + ("dans la liste" if r["portee"] == "liste" else "pour la même référence") + _si(r)
    if t == "cle_tableau" and r["garantie"] == "structure":
        return f"{ici} : un seul élément par contenant, donc jamais de doublon"
    if t == "cle_tableau":
        return f"{ici} : deux éléments n'ont pas " + (f"la même valeur pour {' + '.join(r['champs'])}" if r["champs"] else "la même référence") + _si(r)
    if t == "transitions":
        interdits = "".join(f" ; passage à « {x['vers']} » interdit si {x['collection']}.{x['chemin']} vaut {_liste(x['valeurs'])}" for x in r["interdit_si"])
        return f"{ici} commence à {_liste(r['initiales'])}, puis " + (", ".join(f"« {a} » → « {b} »" for a, b in r["transitions"]) or "ne change plus") + interdits
    if t == "verrou":
        x = r["condition"]
        return f"{r['cible']} n'est plus modifiable quand {x['collection']}.{x['chemin']} vaut {_liste(x['valeurs'])}" + (
            f", sauf {', '.join(r['libres'])}" if r["libres"] else "")
    morceaux = [x["chemin"] + (f" (si {r['discriminant']} vaut « {x['valeur']} »)" if r["discriminant"] else "") for x in r["enfants"]]
    combien = {(True, True): "un et un seul", (True, False): "au plus un", (False, True): "au moins un", (False, False): "autant que voulu"}
    return f"{ici} : {combien[(r['exclusif'], r['total'])]} parmi {', '.join(morceaux)}"


def arbre(c: dict) -> list[str]:
    """Une collection et ses champs, en retrait : montrée avant la validation, dans le rapport et le dossier."""
    def lignes(champs: list[dict], marge: str) -> Iterator[str]:
        for x in champs:
            etoile = " *" if x["obligatoire"] else ""
            if x["nature"] == "objets":
                bornes = f" [{x['min']}..{x['max']}]" if x["multiple"] else ""
                yield f"{marge}{x['nom']}{bornes}{etoile} :"
                yield from lignes(x["champs"], marge + "  ")
                continue
            t = x["type"]
            taille = f" {t['longueur']}" if t["longueur"] else f" {t['precision']},{t['echelle'] or 0}" if t["precision"] else ""
            suite = ""
            if x["nature"] == "reference":
                suite = ", " + (f"liste de {x['max']} au plus, " if x["multiple"] else "") + f"référence vers {x['reference']['collection']}"
            elif x["nature"] == "copie":
                suite = f", copie de {x['copie']['collection']}.{x['copie']['champ']}"
            elif x.get("calcul"):
                suite = ", calculée par l'application"
            yield f"{marge}{x['nom']}{etoile} ({t['base'].replace('_', ' ')}{taille}{suite})"
    cle = {"uuid": "UUID", "natif": "créé par la base", "metier": c["cle"].get("nom"), "composee": " + ".join(c["cle"].get("parties", []))}[c["cle"]["nature"]]
    return [c["nom"], f"  id * ({cle})", *lignes(c["champs"], "  ")]


def a_programmer(mpd: dict) -> int:
    """Tout ce que la base ne tient pas elle-même : règles, unicités, références, copies, suppressions…"""
    return len(mpd["hors_base"])


# --- entrées du module -----------------------------------------------------------------
def construire(dico: dict, regles: dict, mcd: dict, exemples: dict, decisions: dict, famille: str = "document", designation=None) -> dict:
    mpd = Constructeur(dico, regles, mcd, exemples, decisions, famille, designation).construire()
    return json.loads(json.dumps(mpd))      # aucune partie partagée avec le modèle


def defauts(dico: dict, regles: dict, mcd: dict, exemples: dict, decisions: dict, famille: str, ecrans: list[dict]) -> list[str]:
    """Ce qui empêche de construire : une phrase par décision fausse ou absente."""
    if pb := limites_documents.sans_decimal(dico, mcd, decisions):
        return pb
    plan = Plan(dico, mcd, decisions)
    conseils = {x["association"]: x for x in proposer(plan, exemples.get("lectures", []), ecrans)} if plan.sans_forme else {}
    if pb := plan.pb + [en_clair(plan, conseils[i]) for i in plan.sans_forme]:
        return pb
    try:
        construire(dico, regles, mcd, exemples, decisions, famille)
    except ValueError as exc:
        return [f"plan des documents : {exc}"]
    return []


ESSAI = {"cle_primaire": {"strategie": "uuid", "exceptions": {}}, "nommage": "snake_case", "moteur": {"nom": "autre", "saisi": None, "version": None},
         "suppressions": [], "index": []}


def _base_decidee(dico: dict, mcd: dict, decisions: dict, famille: str) -> dict:
    """La clé, la base et les suppressions déjà tranchées changent ce qui est à proposer. Celles d'un autre type de base sont laissées."""
    out = dict(ESSAI)
    if (decisions.get("moteur") or {}).get("nom") in (*dialectes.FAMILLES[famille], "autre"):
        out["moteur"] = decisions["moteur"]
    for k in ("cle_primaire", "suppressions", "nommage"):
        if k in decisions and not Plan(dico, mcd, {**out, k: decisions[k]}).pb:
            out[k] = decisions[k]
    return out


def propositions(dico: dict, regles: dict, mcd: dict, exemples: dict, ecrans: list[dict], decisions: dict | None, famille: str = "document",
                 designation=None) -> dict:
    """{"liens", "copies", "index"} : ce que le moteur conseille d'après les lectures. Rien n'en est appliqué."""
    demandees = exemples.get("lectures", [])
    documents = (decisions or {}).get("documents") or {}
    base = _base_decidee(dico, mcd, decisions or {}, famille)
    liens = proposer(Plan(dico, mcd, {**base, "documents": {"liens": documents.get("liens", [])}}), demandees, ecrans)
    decidees = {l["association"] for l in documents.get("liens", [])}
    # Copies et index se calculent sur le plan décidé, complété par ce qui est proposé : un index dépend des copies.
    plan = {"liens": documents.get("liens", []) + [en_decision(x, next(r for r in mcd["associations"] if r["id"] == x["association"])["pattes"])
                                                   for x in liens if x["association"] not in decidees], "copies": documents.get("copies", [])}
    decides = (decisions or {}).get("index", [])

    def bati(copies: list[dict], index: list[dict]) -> Constructeur:
        c = Constructeur(dico, regles, mcd, exemples, {**base, "documents": {**plan, "copies": plan["copies"] + copies}, "index": decides + index}, famille, designation)
        c.construire()
        return c
    try:
        copies, index = acces_documents.proposer(bati([], []))
        # Une fois les formes décidées, une copie encore proposée a été refusée : les index ne comptent plus dessus.
        avec = [{**{k: x[k] for k in ("donnee", "dans", "par")}, "mise_a_jour": "differee"} for x in copies if any(l["association"] not in decidees for l in liens)]
        if avec:
            index = acces_documents.proposer(bati(avec, []))[1]
        # Seul un index qui sert est proposé, avec les lectures qu'il sert vraiment.
        servis = [(col["origine"], i) for col in bati(avec, index).collections.values() for i in col["index"]] if index else []
    except ValueError as exc:       # une décision est à corriger : elle est signalée à part
        return {"liens": liens, "copies": [], "index": [], "remarque": f"copies et index à proposer une fois ceci corrigé : {exc}"}
    for x in index:
        x["lectures"] = next(i["lectures"] for t, i in servis if t == x["table"] and [f["chemin"] for f in i["champs"]] == x["champs"])
        x["justification"] = ", ".join(x["lectures"])
    return {"liens": liens, "copies": copies, "index": [x for x in index if x["lectures"]]}
