"""Pourquoi la base a refusé, et pourquoi elle devait refuser.

Une raison est un couple neutre, le même pour les quatre bases :
    ("nom", contrainte)        clé, unicité, clé étrangère, contrôle ou trigger, sous son nom du schéma neutre
    ("vide", table, colonne)   donnée obligatoire absente : aucune base ne lui donne de nom de contrainte
    ("format", table, colonne) valeur trop longue, trop grande ou du mauvais type

Chaque base écrit son refus autrement. On lit des codes d'erreur et des noms, jamais une phrase : sa langue
dépend du serveur. Un message qui ne départage pas plusieurs raisons les rend toutes.
"""
from __future__ import annotations

import re
from types import ModuleType

from moteur.dialectes.base import AUCUNE_LIGNE

CONTRAINTE, VIDE, FORMAT, REGLE = "contrainte", "vide", "format", "regle"
CODES = {
    "mysql": {1062: CONTRAINTE, 1451: CONTRAINTE, 1452: CONTRAINTE, 3819: CONTRAINTE, 1048: VIDE, 1364: VIDE,
              1264: FORMAT, 1265: FORMAT, 1292: FORMAT, 1366: FORMAT, 1406: FORMAT, 1411: FORMAT, 1644: REGLE},
    "sqlserver": {547: CONTRAINTE, 2601: CONTRAINTE, 2627: CONTRAINTE, 515: VIDE, 241: FORMAT, 242: FORMAT, 245: FORMAT,
                  2628: FORMAT, 8114: FORMAT, 8115: FORMAT, 8152: FORMAT, 8169: FORMAT, 50001: REGLE},
    # Un trigger Oracle signe son refus (ORA-04088 ... 'SCHEMA.TR_X') : il se lit comme une contrainte.
    "oracle": {1: CONTRAINTE, 2290: CONTRAINTE, 2291: CONTRAINTE, 2292: CONTRAINTE, 20001: CONTRAINTE, 20002: CONTRAINTE,
               1400: VIDE, 1407: VIDE, 1438: FORMAT, 1722: FORMAT, 12899: FORMAT},
}
LECTURE_CODE = {"mysql": r"^(\d+) : ", "sqlserver": r"\((\d+)\)(?=;| \(SQL|$)", "oracle": r"ORA-0*(\d+)"}


class Raisons:
    def __init__(self, d: ModuleType, mpd: dict, mcd: dict) -> None:
        self.d, self.mcd = d, mcd
        self.tables = {t["origine"]: t for t in mpd["tables"]}
        self.par_nom = {t["nom"]: t for t in mpd["tables"]}
        self.mpd, self._triggers = mpd, None
        self._noms: dict[str, tuple] | None = None

    # --- raison attendue ---------------------------------------------------
    def attendues(self, cas: dict) -> set[tuple]:
        """Raisons admises pour un cas : fixées par le générateur, ou décrites par `viole`. Vide : rien n'est annoncé."""
        if "attendues" in cas:
            return set(cas["attendues"])
        v = cas.get("viole")
        if v is None:
            return set()
        derniere = cas["etapes"][-1].get("valeurs", {})
        return getattr(self, f"_a_{v['nature']}")(v["element"], v.get("patte"), derniere)

    def _colonne(self, att: str) -> tuple[dict, str]:
        for t in self.tables.values():
            for c in t["colonnes"]:
                if c["origine"] == att:
                    return t, c["nom"]
        raise ValueError(f"viole : {att} ne correspond à aucune colonne")

    def _lieu(self, ref: str) -> tuple[dict, list[str]]:
        """Table et colonnes d'une donnée, d'un lien ou d'une patte."""
        if ref.startswith("ATT-"):
            t, col = self._colonne(ref)
            return t, [col]
        rel, _, patte = ref.partition("/")
        t, f = self._liens(rel, patte or None)[0]
        return t, f["colonnes"]

    def _cols(self, refs: list[str]) -> list[str]:
        return [c for r in refs for c in self._lieu(r)[1]]

    def _si(self, c: dict) -> dict | None:
        return {"colonne": self._colonne(c["si"]["attribut"])[1], **{k: v for k, v in c["si"].items() if k != "attribut"}} \
            if "si" in c else None

    def _liens(self, rel: str, patte: str | None) -> list[tuple[dict, dict]]:
        """(table, clé étrangère) d'une association, pour la patte visée ou pour toutes."""
        out = [(t, f) for t in self.tables.values() for f in t["cles_etrangeres"]
               if f["origine"] == rel and patte in (None, f.get("patte"), self._entite(f["table"]))]
        if not out:
            raise ValueError(f"viole : {rel} {patte or ''} ne correspond à aucune clé étrangère".replace("  ", " "))
        return out

    def _entite(self, table: str) -> str:
        return self.par_nom[table]["origine"]

    def _hors_liste(self, t: dict, col: str, valeur) -> set[tuple]:
        """Liste de valeurs et cycle de vie d'une même colonne : une valeur inconnue ou absente est refusée par
        celui des deux que la base contrôle en premier."""
        listes = [k for k in t["checks"] if k["expression"]["type"] == "valeurs" and k["expression"]["colonne"] == col]
        connue = valeur is not None and all(str(valeur) in map(str, k["expression"]["valeurs"]) for k in listes)
        return set() if connue else {("nom", x["nom"]) for x in listes + [r for r in t["transitions"] if r["colonne"] == col]}

    def _a_obligation(self, element: str, patte: str | None, valeurs: dict) -> set[tuple]:
        if element.startswith("ATT-"):
            t, col = self._colonne(element)
            return {("vide", t["nom"], col)} if valeurs.get(element) is not None else sans_valeur(self.d, t, col)
        return {("vide", t["nom"], c) for t, f in self._liens(element, patte) for c in f["colonnes"]}

    def _a_format(self, att: str, patte: str | None, valeurs: dict) -> set[tuple]:
        t, col = self._colonne(att)
        return {("format", t["nom"], col)} | (self._hors_liste(t, col, valeurs[att]) if att in valeurs else set())

    def _a_lien(self, rel: str, patte: str | None, valeurs: dict) -> set[tuple]:
        return {("nom", f["nom"]) for _, f in self._liens(rel, patte)}

    def _a_maximum(self, rel: str, patte: str | None, valeurs: dict) -> set[tuple]:
        out = {x for t, f in self._liens(rel, patte) for x in cles_exactes(t, f["colonnes"])}
        if not out:
            if chiffres := [c["id"] for c in self.mcd["contraintes"] if c["type"] == "maximum" and c["association"] == rel]:
                raise ValueError(f"viole : {rel} : ce maximum est un nombre donné par une contrainte ; écris la nature `contrainte`, et "
                                 f"{' ou '.join(chiffres)} comme élément")
            raise ValueError(f"viole : {rel} {patte or ''} : aucune unicité ne porte ce maximum ; une clé étrangère seule "
                             "dans sa colonne ne peut pas désigner deux éléments".replace("  ", " "))
        return out

    def _a_identifiant(self, element: str, patte: str | None, valeurs: dict) -> set[tuple]:
        t = self.tables.get(element)
        if t is None:
            raise ValueError(f"viole : {element} n'est pas une table")
        if element.startswith("REL-"):      # le même lien deux fois
            return {("nom", t["cle_primaire"]["nom"])}
        i = next(e["identifiant"] for e in self.mcd["entites"] if e["id"] == element)
        # Un sous-type s'identifie par son parent, et par son propre identifiant s'il en a un.
        herite = {("nom", t["cle_primaire"]["nom"])} if any(f["origine"].startswith("SPE-") for f in t["cles_etrangeres"]) else set()
        if herite and not i["attributs"]:
            return herite
        cols = [self._colonne(a)[1] for a in i["attributs"]]
        cols += [c for p in i.get("relatif_a") or [] for f in t["cles_etrangeres"]
                 if self._entite(f["table"]) == p for c in f["colonnes"]]
        if out := cles_exactes(t, cols):
            return out | herite
        raise ValueError(f"viole : {element} n'a pas d'identifiant que la base garde unique")

    def _a_contrainte(self, element: str, patte: str | None, valeurs: dict) -> set[tuple]:
        if element.startswith("SPE-"):
            if out := {("nom", f["nom"]) for t in self.tables.values() for f in t["cles_etrangeres"] if f["origine"] == element}:
                return out
            raise ValueError(f"viole : spécialisation inconnue {element}")
        c = next((c for c in self.mcd["contraintes"] if c["id"] == element), None)
        if c is None:
            raise ValueError(f"viole : contrainte inconnue {element}")
        g = c["type"]
        if g == "unique":
            t = self._lieu(c["attributs"][0])[0]
            return cles_exactes(t, [col for a in c["attributs"] for col in self._lieu(a)[1]], self._si(c))
        if g == "maximum":
            t, (col,) = self._lieu(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
            return {("nom", m["nom"]) for m in t.get("maximums", [])
                    if (m["colonne"], m["max"], m.get("condition")) == (col, c["max"], self._si(c))}
        if g in ("condition", "exclusion"):
            t = self._lieu(c["elements"][0] if g == "exclusion" else c["si"]["attribut"])[0]
            if g == "exclusion":
                voulu = {"type": "presence", "colonnes": self._cols(c["elements"]), "mode": c["mode"]}
            else:
                voulu = {"type": g, "si": self._si(c), "obligatoires": self._cols(c.get("obligatoires", [])),
                         "vides": self._cols(c.get("vides", []))}
            return {("nom", k["nom"]) for k in t["checks"] if k["expression"] == voulu}
        if g == "verrou":
            source, col = self._colonne(c["attribut"])
            return {("nom", v["nom"]) for v in self.tables[c["cible"]]["verrous"]
                    if (v["condition"]["table"], v["condition"]["colonne"]) == (source["nom"], col)
                    and v["condition"]["valeurs"] == c["valeurs"] and v["justifie_par"] == c["justifie_par"]}
        t, col = self._colonne(c["gauche"] if g == "comparaison" else c["attribut"])
        if g == "transitions":
            return {("nom", r["nom"]) for r in t["transitions"] if r["colonne"] == col} | (
                self._hors_liste(t, col, valeurs[c["attribut"]]) if c["attribut"] in valeurs else set())
        if g == "comparaison":
            voulu = {"type": g, "gauche": col, "operateur": c["operateur"], "droite": self._colonne(c["droite"])[1]}
        elif g in ("valeurs", "format"):
            voulu = {"type": g, "colonne": col, **{k: c[k] for k in ("valeurs", "modeles") if k in c}}
        else:
            voulu = {"type": g, "colonne": col, "min": c["min"], "max": c["max"],
                     "min_exclu": c.get("min_exclu", False), "max_exclu": c.get("max_exclu", False)}
        out = {("nom", k["nom"]) for k in t["checks"] if k["expression"] == voulu}
        return out | (self._hors_liste(t, col, valeurs[c["attribut"]]) if g == "valeurs" and c["attribut"] in valeurs else set())

    # --- raison donnée par la base -----------------------------------------
    def _index(self) -> dict[str, tuple]:
        """Nom tel que la base le rend -> raison neutre."""
        n, out = self.d.nom_physique, {}
        for t in self.mpd["tables"]:
            for o in [t["cle_primaire"], *t["uniques"], *t["cles_etrangeres"], *t["checks"], *regles_suivies(t)]:
                out[n(o["nom"])] = ("nom", o["nom"])
            for o in regles_suivies(t):       # MySQL : un trigger par événement
                out |= {n(o["nom"] + s): ("nom", o["nom"]) for s in ("_ins", "_upd", "_del")}
            for c in t["colonnes"]:                         # contrôles techniques qui complètent un type
                for nom in (f"ct_{t['nom']}__{c['nom']}", f"DOM_{t['nom']}_{c['nom']}"):
                    out[n(nom)] = ("format", t["nom"], c["nom"])
        return out

    def _table(self, sql: str) -> dict | None:
        """Table touchée par une instruction du traducteur."""
        return next((t for t in self.mpd["tables"] if re.match(
            r"\s*(INSERT INTO|UPDATE|DELETE FROM) " + re.escape(
                (f"{self.d.citer(t['schema'])}." if t.get("schema") else "") + self.d.citer(t["nom"])) + r"(?=\s)", sql)), None)

    def _colonnes(self, sql: str, cites: list[str], nature: str) -> set[tuple]:
        """La première colonne citée ; sans colonne citée, toutes celles de la table restent possibles."""
        t = self._table(sql)
        if t is None:
            return set()
        cols = {self.d.nom_physique(c["nom"]): c["nom"] for c in t["colonnes"]}
        nom = next((cols[x] for x in cites if x in cols), None)
        return {(nature, t["nom"], c) for c in ([nom] if nom else cols.values())}

    def lue(self, sql: str, message: str) -> set[tuple]:
        """Raisons que le message désigne ; vide si le refus ne vient ni d'une contrainte ni d'un type."""
        if message == AUCUNE_LIGNE:
            return set()
        if self._noms is None:
            self._noms = self._index()
        index = self._noms
        if self.d.NOM == "postgresql":
            m = re.search(r" \[(?P<etat>\w{5})(?: ; table (?P<table>.+?))?(?: ; colonne (?P<colonne>.+?))?"
                          r"(?: ; contrainte (?P<contrainte>.+?))?\]$", message)
            if m is None:
                return set()
            if m["contrainte"]:
                return {index[m["contrainte"]]} if m["contrainte"] in index else set()
            nature = VIDE if m["etat"] == "23502" else FORMAT if m["etat"][:2] == "22" or m["etat"] == "42804" else None
            return self._colonnes(sql, [m["colonne"]], nature) if nature else set()
        codes = [int(x) for x in re.findall(LECTURE_CODE[self.d.NOM], message)]
        nature = next((CODES[self.d.NOM][c] for c in codes if c in CODES[self.d.NOM]), None)
        if nature == CONTRAINTE:
            if cle := re.search(r"'([^'.]+)\.PRIMARY'$", message):      # MySQL ne nomme pas ses clés primaires
                t = next((t for t in self.mpd["tables"] if self.d.nom_physique(t["nom"]) == cle[1]), None)
                return {("nom", t["cle_primaire"]["nom"])} if t else set()
            connus = [index[x] for x in re.findall(r"\w+", message) if x in index]
            # MySQL cite la valeur en double avant la clé ; ailleurs, la contrainte vient en premier.
            return {connus[-1 if codes[0] == 1062 else 0]} if connus else set()
        if nature == REGLE:
            return self._regles(message, index)
        if nature is None:
            return set()
        if self.d.NOM == "mysql":       # la valeur refusée est citée avant la colonne
            cites = re.findall(r"(?:column|field) '([^']+)'", message, re.I)
        else:
            cites = re.findall(r"['\"«]\s*([^'\"«»]+?)\s*['\"»]", message)
        return self._colonnes(sql, cites[::-1] if self.d.NOM == "oracle" else cites, nature)

    def _regles(self, message: str, index: dict[str, tuple]) -> set[tuple]:
        """MySQL et SQL Server ne nomment pas le trigger qui refuse : on cherche lesquels écrivent ce texte."""
        if self._triggers is None:
            blocs = re.split(r"^CREATE TRIGGER ", self.d.generer(self.mpd), flags=re.M)[1:]
            self._triggers = [(re.match(r"(?:\[\w+\]\.)?[\[`]([^\]`]+)", b)[1], b) for b in blocs]
        texte = message.split(" : ", 1)[1] if self.d.NOM == "mysql" else re.sub(
            r" \(50001\).*$", "", message.rsplit("[SQL Server]", 1)[-1], flags=re.S)
        ecrit = "'" + texte.replace("\\", "\\\\" if self.d.NOM == "mysql" else "\\").replace("'", "''") + "'"
        out = set()
        for nom, bloc in self._triggers:
            if ecrit in bloc:
                # Garde MySQL posée sur la table mère : elle protège les verrous de la table fille qu'elle nomme.
                out |= {index[nom]} if nom in index else {
                    ("nom", v["nom"]) for t in self.mpd["tables"] if f", {t['nom']} est verrouillée" in texte
                    for v in t["verrous"]}
        return out


def regles_suivies(t: dict) -> list[dict]:
    """Règles tenues par un trigger."""
    return [*t["transitions"], *t["verrous"], *t.get("maximums", [])]


def sans_valeur(d: ModuleType, t: dict, col: str) -> set[tuple]:
    """Refus admis pour une donnée obligatoire absente. Seul MySQL joue le trigger d'un cycle de vie avant de regarder si la
    colonne est obligatoire ; ailleurs, un refus du trigger montrerait que la colonne ne l'est plus."""
    return {("vide", t["nom"], col)} | {("nom", r["nom"]) for r in t["transitions"] if r["colonne"] == col and d.NOM == "mysql"}


def cles_exactes(t: dict, cols: list[str], condition: dict | None = None) -> set[tuple]:
    """Clé primaire ou unicités qui portent exactement ces colonnes, sous cette condition."""
    return {("nom", k["nom"]) for k in [t["cle_primaire"], *t["uniques"]]
            if set(k["colonnes"]) == set(cols) and k.get("condition") == condition}


def decrire(raisons: set[tuple]) -> str:
    mots = {"nom": lambda n: n, "vide": lambda t, c: f"{t}.{c} obligatoire", "format": lambda t, c: f"type ou longueur de {t}.{c}"}
    return " ou ".join(sorted(mots[r[0]](*r[1:]) for r in raisons)) or "aucune contrainte reconnue"
