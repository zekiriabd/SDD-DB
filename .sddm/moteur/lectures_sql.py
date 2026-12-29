"""Cas de lecture -> SELECT d'une base donnée, essai sur la base jetable, comparaison au résultat attendu.

Tous les liens sont des LEFT JOIN depuis l'élément de départ : une ligne dont un lien facultatif est vide reste là.
Un filtre qui passe par un lien multiple non affiché devient un EXISTS : il ne répète pas les lignes.
« <> » garde les valeurs absentes, et un tri les met à la fin : les quatre bases répondent alors la même chose.
Un texte se compare pareil partout, voir `comparaisons.py`. Son ordre de tri reste celui de chaque base : la langue et les
majuscules y comptent autrement. L'essai ne compare donc que l'ordre garanti partout, et dit quand il en reste.
"""
from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter
from types import ModuleType
from typing import Any

from moteur import comparaisons, lectures, mld, valeurs
from moteur.exemples import Traducteur
from moteur.lectures import Chemin, Graphe

ECARTS_MONTRES = 3


class _Portee:
    """Tables jointes d'un SELECT, ou d'un EXISTS et de ce qui l'entoure."""

    def __init__(self, r: "_Requete", debut: Chemin, dehors: "_Portee | None" = None) -> None:
        self.r, self.debut, self.dehors = r, debut, dehors
        self.alias: dict[Chemin, str] = {}
        self.jointures: list[str] = []
        self.lien = ""      # condition qui rattache un EXISTS à la requête principale

    def noeud(self, c: Chemin) -> str:
        """Alias de la table atteinte par un chemin, jointe au premier usage."""
        if c in self.alias:
            return self.alias[c]
        if self.dehors and c[:len(self.debut)] != self.debut:
            return self.dehors.noeud(c)
        t, parent, paires = self.r.jonction(c)
        gauche = self.noeud(parent)
        self.alias[c] = a = self.r.nommer(t)
        q = self.r.d.citer
        condition = " AND ".join(f"{q(a)}.{q(x)} = {q(gauche)}.{q(y)}" for x, y in paires)
        if self.dehors and not self.lien:
            self.lien, source = condition, f"{self.r.table(t)} {q(a)}"
            self.jointures.insert(0, source)
        else:
            self.jointures.append(f"LEFT JOIN {self.r.table(t)} {q(a)} ON {condition}")
        return a


class _Requete:
    def __init__(self, d: ModuleType, mpd: dict, g: Graphe, l: dict) -> None:
        self.d, self.g, self.l = d, g, l
        self.tables = {t["origine"]: t for t in mpd["tables"]}
        self.colonnes = {c["origine"]: (t, c) for t in mpd["tables"] for c in t["colonnes"] if c["origine"]}
        self.table = Traducteur(d, mpd)._table        # nom précédé du schéma SQL, s'il y en a un
        self.pris = {t["nom"].lower() for t in mpd["tables"]}
        self.noms: set[str] = set()

    def nommer(self, t: dict) -> str:
        """Le nom de la table, puis un numéro si elle sert plusieurs fois."""
        a, n = t["nom"], 2
        while a.lower() in self.noms or (a != t["nom"] and a.lower() in self.pris):
            a, n = f"{t['nom'][:mld.LONGUEUR_MAX_NOM - 3]}_{n}", n + 1
        self.noms.add(a.lower())
        return a

    def _cle(self, rel: str, patte: int, table: dict | None = None) -> tuple[dict, dict] | None:
        """(table, clé étrangère) de l'association qui vise cette patte."""
        p = self.g.rels[rel]["pattes"][patte]
        return next(((t, f) for t in ([table] if table else self.tables.values()) for f in t["cles_etrangeres"]
                     if f["origine"] == rel and mld.designe(p, f["patte"])), None)

    def jonction(self, c: Chemin) -> tuple[dict, Chemin, list[tuple[str, str]]]:
        """(table atteinte, chemin d'où l'on vient, [(colonne de cette table, colonne de l'autre)])."""
        pas, table = c[-1], self.tables.get(c[-1][0])
        if pas[0] not in self.g.rels:       # sous-type et parent : la même clé, dont le sous-type porte la clé étrangère
            ici, cible = self.tables[pas[1]], self.tables[pas[2]]
            f = next((f for f in ici["cles_etrangeres"] if f["origine"] == pas[0]), None)
            if f:
                return cible, c[:-1], [(f["colonnes_cibles"][0], f["colonnes"][0])]
            f = next(f for f in cible["cles_etrangeres"] if f["origine"] == pas[0])
            return cible, c[:-1], [(f["colonnes"][0], f["colonnes_cibles"][0])]
        if len(pas) == 2:       # table d'association : elle porte la clé vers l'élément d'où l'on vient
            f = self._cle(pas[0], pas[1], table)[1]
            return table, c[:-1], list(zip(f["colonnes"], f["colonnes_cibles"]))
        rel, entree, sortie = pas
        cible = self.tables[self.g.rels[rel]["pattes"][sortie]["entite"]]
        parent = c[:-1] if table else c[:-2]
        if trouve := self._cle(rel, sortie, table):         # l'élément d'où l'on vient porte la clé
            return cible, parent, list(zip(trouve[1]["colonnes_cibles"], trouve[1]["colonnes"]))
        f = self._cle(rel, entree)[1]
        return cible, parent, list(zip(f["colonnes"], f["colonnes_cibles"]))

    def jonctions(self, c: Chemin) -> list[tuple[dict, dict, list[tuple[str, str]]]]:
        """[(table, table d'où l'on vient, paires de colonnes)] le long d'un chemin."""
        out = []
        while c:
            table, parent, paires = self.jonction(c)
            out.append((table, self.tables[self._element(parent)], paires))
            c = parent
        return out

    def _element(self, c: Chemin) -> str:
        """Entité ou association atteinte par un chemin."""
        if not c:
            return self.l["depuis"]
        pas = c[-1]
        if len(pas) == 2:
            return pas[0]
        return self.g.rels[pas[0]]["pattes"][pas[2]]["entite"] if pas[0] in self.g.rels else pas[2]

    # --- morceaux du SELECT ---
    def _colonne(self, portee: _Portee, att: str, c: Chemin) -> tuple[str, dict]:
        col = self.colonnes[att][1]
        q = self.d.citer
        return f"{q(portee.noeud(c))}.{q(col['nom'])}", col

    def _condition(self, portee: _Portee, f: dict, c: Chemin) -> str:
        sql, col = self._colonne(portee, f["donnee"], c)
        if f["operateur"] in lectures.ENTRE_DONNEES:        # une des deux est vide : la ligne ne sort pas
            return f"{sql} {lectures.ENTRE_DONNEES[f['operateur']]} {self._colonne(portee, f['autre'], c)[0]}"
        return comparaisons.condition(self.d, sql, col, f["operateur"], lectures.valeurs_de(f))

    def sql(self, avec_tri: bool = False) -> str:
        """Le SELECT livré. `avec_tri` : pour l'essai, les données de tri sont lues en plus, à la fin de chaque ligne."""
        q, r = self.d.citer, lectures.resoudre(self.g, self.l)
        base = self.tables[self.l["depuis"]]
        tout = _Portee(self, ())
        tout.alias[()] = self.nommer(base)
        montres, vus, colonnes = lectures.affichees(r), set(), []
        for x, c in r["donnees"]:
            sql, col = self._colonne(tout, x["donnee"], c)
            nom, n = col["nom"], 2
            if nom.lower() in vus:      # deux données de même nom : la table, ou le rôle, les distingue
                nom = f"{tout.noeud(c)}_{col['nom']}"[:mld.LONGUEUR_MAX_NOM]
            libre = nom
            while nom.lower() in vus:
                nom, n = f"{libre[:mld.LONGUEUR_MAX_NOM - 3]}_{n}", n + 1
            vus.add(nom.lower())
            colonnes.append(f"{sql} AS {q(nom)}")
        conditions, groupes = [], {}
        for f, c in r["filtre"]:
            if (n := lectures.coupure(self.g, c, montres)) is None:
                conditions.append(self._condition(tout, f, c))
            else:
                groupes.setdefault(c[:n + 1], []).append((f, c))
        for debut, filtres in groupes.items():
            dedans = _Portee(self, debut, tout)
            ou = [self._condition(dedans, f, c) for f, c in filtres]
            conditions.append(f"EXISTS (SELECT 1 FROM {' '.join(dedans.jointures)} WHERE {' AND '.join([dedans.lien, *ou])})")
        tri = []
        for n, (x, c) in enumerate(r["tri"], 1):
            sql, col = self._colonne(tout, x["donnee"], c)
            if avec_tri:
                colonnes.append(f"{sql} AS {q(f'sddm_tri_{n}')}")
            if c or col["nullable"]:
                tri.append(f"CASE WHEN {sql} IS NULL THEN 1 ELSE 0 END")
            tri.append(sql + (" DESC" if x["sens"] == "decroissant" else ""))
        lignes = ["SELECT " + ",\n       ".join(colonnes), f"FROM {self.table(base)} {q(tout.alias[()])}", *tout.jointures]
        lignes += ["WHERE " + "\n  AND ".join(conditions)] if conditions else []
        return "\n".join(lignes + (["ORDER BY " + ", ".join(tri)] if tri else []))


class _SansBase:
    """Pour lire les liens entre tables sans écrire de SQL."""

    @staticmethod
    def citer(nom: str) -> str:
        return nom


def structure(mpd: dict, mcd: dict, l: dict) -> _Requete:
    return _Requete(_SansBase, mpd, Graphe(mcd), l)


def select(d: ModuleType, mpd: dict, mcd: dict, l: dict, avec_tri: bool = False) -> str:
    return _Requete(d, mpd, Graphe(mcd), l).sql(avec_tri)


def traduire(d: ModuleType, mpd: dict, mcd: dict, exemples: dict) -> list[dict]:
    """[{"lecture", "sql", "essai"}], dans l'ordre du fichier. `essai` : la même requête, qui lit aussi les données de tri."""
    return [{"lecture": l, "sql": select(d, mpd, mcd, l), "essai": select(d, mpd, mcd, l, True) if l.get("tri") else None}
            for l in exemples.get("lectures", [])]


# --- essai et comparaison -----------------------------------------------------------
def _lue(v: Any, base: str, d: ModuleType) -> Any:
    """Valeur rendue par un pilote, ou valeur attendue, sous une seule forme."""
    if v is None or (v == "" and d.NOM == "oracle"):    # Oracle ne distingue pas un texte vide d'une valeur absente
        return None
    if base == "uuid":
        if isinstance(v, (bytes, bytearray)):
            # MySQL range d'abord la fin de l'instant : voir UUID_TO_BIN(…, 1).
            v = uuid.UUID(bytes=v[4:8] + v[2:4] + v[:2] + v[8:] if d.NOM == "mysql" else bytes(v))
        return uuid.UUID(str(v))
    if base == "heure" and isinstance(v, dt.timedelta):
        return (dt.datetime.min + v).time()
    if base == "date" and isinstance(v, dt.datetime):
        return v.date()
    if base == "date_heure_fuseau":     # un instant : MySQL le rend en UTC, sans le dire
        v = v if isinstance(v, dt.datetime) else valeurs.lire(v, base)
        return v.replace(tzinfo=v.tzinfo or dt.timezone.utc).astimezone(dt.timezone.utc)
    return v if isinstance(v, (dt.date, dt.time)) else valeurs.lire(v, base)


def _montrer(lignes: list[tuple]) -> str:
    texte = " ; ".join("(" + ", ".join("vide" if v is None else str(v) for v in l) + ")" for l in lignes[:ECARTS_MONTRES])
    return texte + (f" ; et {len(lignes) - ECARTS_MONTRES} de plus" if len(lignes) > ECARTS_MONTRES else "")


def comparer(l: dict, bases: list[str], lignes: list[tuple], d: ModuleType) -> list[str]:
    """Lignes manquantes ou en trop, sans regarder l'ordre."""
    lues, voulues = _formes(lignes, bases, d), _formes(l["attendu"], bases, d)
    manque, trop = Counter(voulues) - Counter(lues), Counter(lues) - Counter(voulues)
    return [*([f"lignes attendues, absentes : {_montrer(list(manque.elements()))}"] if manque else []),
            *([f"lignes en trop : {_montrer(list(trop.elements()))}"] if trop else [])]


def _formes(lignes: list, bases: list[str], d: ModuleType) -> list[tuple]:
    return [tuple(_lue(v, b, d) for v, b in zip(ligne, bases)) for ligne in lignes]


def comparer_ordre(l: dict, bases: list[str], bases_tri: list[str], lignes: list[tuple], d: ModuleType) -> tuple[list[str], str | None]:
    """(écarts d'ordre, ce qui n'a pas pu être comparé). Chaque ligne lue finit par ses données de tri.

    Les lignes à égalité sur tout le tri peuvent s'échanger. Entre deux lignes que toutes les bases ne rangent pas dans
    le même ordre, rien n'est comparé.
    """
    n = len(bases)
    lues, voulues = _formes(lignes, [*bases, *bases_tri], d), _formes(l["attendu"], bases, d)
    cles = [v[n:] for v in lues]

    def garanti(a: tuple, b: tuple) -> bool:
        x, y, base = next((x, y, base) for x, y, base in zip(a, b, bases_tri) if x != y)
        return comparaisons.ordre_sur(x, y, base)
    debut, incertain = 0, None
    for k in range(1, len(lues) + 1):
        if k < len(lues):
            if cles[k - 1] == cles[k]:
                continue
            # Une coupure n'est sûre que si tout ce qui précède se range avant tout ce qui suit, sur toutes les bases.
            if douteux := next(((a, b) for a in cles[:k] for b in cles[k:] if a == b or not garanti(a, b)), None):
                incertain = incertain or douteux
                continue
        if Counter(v[:n] for v in lues[debut:k]) != Counter(voulues[debut:k]):
            return [f"ordre différent, lu : {_montrer([v[:n] for v in lues])}"], None
        debut = k
    return [], incertain and f"l'ordre entre {_montrer([incertain[0]])} et {_montrer([incertain[1]])} dépend de la base, il n'est pas comparé"


def bilan(exemples: dict, avertissements: list[str]) -> dict | None:
    """Compte tenu à part des cas. None si aucune lecture n'est demandée et qu'aucun écran n'en attend."""
    demandees = exemples.get("lectures", [])
    if not demandees and not avertissements:
        return None
    return {"demandees": len(demandees), "jouees": 0, "conformes": 0, "vides": 0, "sans_ordre": 0, "avertissements": avertissements,
            "details": [{"id": l["id"], "statut": "non_jouee", "lignes": None, "remarque": None} for l in demandees]}


def jouer(base, d: ModuleType, mpd: dict, exemples: dict, traduites: list[dict], b: dict) -> list[str]:
    """Joue chaque lecture sur les données de `preparation`, complète le bilan et rend les problèmes."""
    t, pb = Traducteur(d, mpd), []
    preparation = [t.etape(e) for e in exemples["preparation"]]
    types = {c["origine"]: c["type"]["base"] for x in mpd["tables"] for c in x["colonnes"]}
    for x, detail in zip(traduites, b["details"]):
        l, ordre = x["lecture"], None
        lignes, erreur = base.interroger(preparation, x["sql"])
        b["jouees"] += 1
        if erreur is not None:
            ecarts = [f"refusée par la base : {erreur}"]
        else:
            detail["lignes"], ecarts = len(lignes), []
            if "attendu" in l:
                bases = [types[a if isinstance(a, str) else a["donnee"]] for a in l["donnees"]]
                ecarts = comparer(l, bases, lignes, d)
                if not ecarts and lignes and x["essai"]:
                    lignes, erreur = base.interroger(preparation, x["essai"])
                    ecarts, ordre = ([f"ordre invérifiable, requête d'essai refusée : {erreur}"], None) if erreur is not None else \
                        comparer_ordre(l, bases, [types[t_["donnee"]] for t_ in l["tri"]], lignes, d)
                    detail["remarque"] = ordre
            elif not lignes:
                detail["remarque"] = "aucune ligne : ajoute à `preparation` des données que cette lecture trouve"
        detail["statut"] = ("echec" if ecarts else "jouee" if "attendu" not in l else "vide" if not lignes
                            else "sans_ordre" if ordre else "conforme")
        for compte, statut in (("conformes", "conforme"), ("vides", "vide"), ("sans_ordre", "sans_ordre")):
            b[compte] += detail["statut"] == statut
        pb += [f"{l['id']} : {l['phrase']} -> {e}" for e in ecarts]
    return pb


# --- ce qui est livré -----------------------------------------------------------------
def script(d: ModuleType, traduites: list[dict]) -> str:
    L = [d.ENTETE_TESTS, f"-- Lectures attendues, pour {d.LIBELLE}, à jouer après le script du schéma. Elles ne modifient rien.",
         "-- Les valeurs des filtres sont des exemples, à remplacer par des paramètres dans l'application."]
    for x in traduites:
        L += ["", f"-- {x['lecture']['id']} : {' '.join(x['lecture']['phrase'].split())}", x["sql"] + ";"]
    return "\n".join(L) + "\n"


STATUTS = {"conforme": "conforme au résultat attendu", "jouee": "jouée, sans résultat attendu à comparer",
           "vide": "aucune ligne, comme attendu", "sans_ordre": "lignes conformes, ordre vérifié en partie seulement",
           "echec": "en échec", "non_jouee": "non jouée"}


def resultat_en_clair(detail: dict) -> str:
    n = detail["lignes"]
    return STATUTS[detail["statut"]] + ("" if n is None or detail["statut"] == "vide" else f", {n} ligne{'s' if n > 1 else ''}") + (
        f" ; {detail['remarque']}" if detail["remarque"] else "")


def section(b: dict | None, exemples: dict, mcd: dict, dico: dict, moteur: str, livre: bool) -> list[str]:
    """Partie du rapport."""
    if b is None:
        return []
    L = ["", "## Lectures", ""]
    if b["demandees"]:
        a_part = [f"{b[k]} {mot}" for k, mot in (
            ("sans_ordre", "aux lignes conformes mais à l'ordre vérifié en partie"), ("vides", "sans aucune ligne, comme attendu : le filtre "
             "n'a rien trouvé, cela ne prouve pas qu'il trouve")) if b.get(k)]
        L += [f"**{b['conformes']} conformes au résultat attendu sur {b['demandees']}**, {b['jouees']} jouées sur la base jetable."
              + (f" À part : {' ; '.join(a_part)}." if a_part else "")
              if b["jouees"] else f"**Aucune n'a été jouée**, sur {b['demandees']} demandées.",
              *(["", f"Requêtes : `lectures.{moteur}.sql`."] if livre else []), "",
              "| Lecture | Données | Filtre | Tri | Chemin | Résultat |", "|---|---|---|---|---|---|"]
        for l, detail in zip(exemples["lectures"], b["details"]):
            m = lectures.en_clair(l, dico, mcd)
            cases = (f"{l['id']} : {l['phrase']}", m["donnees"], m["filtre"], m["tri"], m["chemin"], resultat_en_clair(detail))
            L.append("| " + " | ".join(" ".join(c.replace("|", "\\|").split()) for c in cases) + " |")
        L.append("")
        types = {a["id"]: a["type"] for a in dico["donnees"]}
        if any(types[t["donnee"]] in ("texte", "uuid") for l in exemples["lectures"] for t in l.get("tri", [])):
            L += ["L'ordre d'un tri sur un texte (majuscules, accents, ponctuation) ou sur un uuid dépend de la base et de sa langue : "
                  "vérifie-le sur ta base.", ""]
        bornes = [l["id"] for l in exemples["lectures"] if any(
            types[f["donnee"]] == "texte" and f["operateur"] in lectures.ORDRE for f in l.get("filtre", []))]
        if bornes:
            L += [f"{', '.join(bornes)} : une borne sur un texte (« < », « >= »…) compare les codes des caractères, majuscules avant minuscules. "
                  "Avec un classement insensible, elle suit l'ordre de la base.", ""]
    return L + [f"- {x}" for x in b["avertissements"]]
