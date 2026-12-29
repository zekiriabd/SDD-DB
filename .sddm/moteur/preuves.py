"""Cas générés par le moteur : ce que le modèle interdit, la base doit le refuser.

L'attendu vient du MCD et du dictionnaire, jamais du schéma physique : une cardinalité perdue à la conversion
se voit parce que la base accepte ce qu'elle devait refuser. Le schéma physique dit seulement où écrire.
Ces cas ne sont pas ceux que l'utilisateur a validés : identifiants GEN-nnn, fichier et compte à part.
Un cas impossible à construire ou à conclure est rendu « non prouvé », avec sa raison.
"""
from __future__ import annotations

from decimal import Decimal
from types import ModuleType
from typing import Any

from moteur import calcul, valeurs
from moteur.dialectes.base import AUCUNE_LIGNE
from moteur.exemples import Traducteur
from moteur.refus import Raisons, cles_exactes, decrire, sans_valeur

ABSENTS = {"entier": 2 ** 31 - 1, "grand_entier": 2 ** 31 - 1, "uuid": "ffffffff-ffff-4fff-bfff-ffffffffffff"}


LIGNES_MAX = 50        # lignes qu'un cas peut créer pour dépasser un nombre maximum
PASSAGES_MAX = 100     # départs et passages interdits essayés pour un même cycle de vie


class Impossible(Exception):
    """Le cas ne peut pas être construit ; le message dit pourquoi."""


class Lien(str):
    """Valeur d'une clé étrangère : l'alias de la ligne visée."""


def _chemins(cycle: dict) -> list[list]:
    """Pour chaque état du cycle de vie, le plus court chemin depuis un état de départ."""
    chemins, vus = [[v] for v in cycle["initiales"]], set(cycle["initiales"])
    for chemin in chemins:      # la liste s'allonge pendant le parcours
        for a, b in cycle["transitions"]:
            if a == chemin[-1] and b not in vus:
                vus.add(b)
                chemins.append([*chemin, b])
    return chemins


class Scene:
    """Les lignes d'un cas, dans l'ordre où elles s'insèrent."""

    def __init__(self, d: ModuleType, mpd: dict) -> None:
        self.trad, self.sql = Traducteur(d, mpd), []
        self.tables = {t["nom"]: t for t in mpd["tables"]}
        self.lignes: dict[str, list[dict[str, Any]]] = {n: [] for n in self.tables}
        self.par_alias: dict[str, tuple[dict, dict[str, Any]]] = {}
        # États qui figent d'autres lignes : on ne pourrait plus rien leur rattacher.
        self.figeants: dict[tuple[str, str], set[str]] = {}
        for t in mpd["tables"]:
            for v in t["verrous"]:
                if v["condition"]["liens"]:
                    k = v["condition"]
                    self.figeants.setdefault((k["table"], k["colonne"]), set()).update(k["valeurs"])

    def creer(self, nom: str, parents: dict[str, str], fixes: dict[str, Any] | None = None,
              enfreint: set[tuple] = frozenset(), pile: tuple[str, ...] = (), remplis: set[str] = frozenset()) -> Lien:
        """Insère une ligne valide, sauf `fixes` et les règles `enfreint`. `parents` : lignes déjà créées, par table.
        `remplis` : colonnes à remplir, même facultatives."""
        if nom in pile:
            raise Impossible(f"cycle de liens obligatoires ({' -> '.join((*pile[pile.index(nom):], nom))}) : "
                             "aucune ligne ne peut être créée la première")
        t, ligne, rang = self.tables[nom], dict(fixes or {}), len(self.lignes[nom])
        t = {**t, "checks": [k for k in t["checks"] if ("nom", k["nom"]) not in enfreint]}
        alias = Lien(f"{nom}{rang + 1}")
        cle = t["cle_primaire"]["colonnes"]
        cols = {c["nom"]: c for c in t["colonnes"]}
        for c in cle:       # une clé UUID se donne : la ligne se retrouve alors à coup sûr
            if cols[c]["origine"] is None and not cols[c]["auto"]:
                ligne.setdefault(c, f"00000000-0000-4000-8000-{list(self.tables).index(nom) + 1:04}{rang + 1:08}")
        liens = {f["colonnes"][0]: f for f in t["cles_etrangeres"]}
        remplis = set(remplis)
        presences = [k["expression"] for k in t["checks"] if k["expression"]["type"] == "presence" and k["expression"]["mode"] != "au_plus_un"]
        for e in presences:         # il en faut un : une donnée de préférence, sinon un lien
            if not any(ligne.get(c) is not None or c in remplis for c in e["colonnes"]):
                remplis |= set(sorted((c for c in e["colonnes"] if c not in ligne), key=lambda c: c in liens)[:1])
        for col, f in liens.items():
            if col in ligne or cols[col]["nullable"] and col not in remplis:
                continue
            if f["table"] == nom and cle[0] in ligne:
                ligne[col] = alias          # la première ligne se désigne elle-même
                continue
            # Un sous-type exclusif exige un parent de son type, valeur que donne la colonne qui l'accompagne.
            type_ = {b: cols[a]["defaut"]["valeur"] for a, b in list(zip(f["colonnes"], f["colonnes_cibles"]))[1:]}
            deja = parents.get(f["table"])
            if deja is None or self._deja_pris(t, col, deja, liens) or any(self.par_alias[deja][1].get(b) != v for b, v in type_.items()):
                parents[f["table"]] = self.creer(f["table"], parents, type_, pile=(*pile, nom))
            ligne[col] = parents[f["table"]]
        donnees = [c for c in t["colonnes"] if c["origine"] and c["nom"] not in liens and c["nom"] not in ligne
                   and not c.get("calcul")]
        # Une donnée facultative dont dépend un contrôle se remplit si, et seulement si, il l'exige.
        jugees = {c for k in t["checks"] if valeurs.d_ensemble(t, k["expression"]) for c in valeurs.visees(t, k["expression"])}
        a_remplir = [c["nom"] for c in donnees if not c["nullable"] or c["nom"] in remplis | jugees]
        cles = [k["colonnes"] for k in [t["cle_primaire"], *t["uniques"]] if not k.get("condition")]
        retrouvable = any(set(k) <= {*ligne, *a_remplir} and None not in map(ligne.get, set(k) & set(ligne)) for k in cles)
        if not retrouvable:
            a_remplir = [c["nom"] for c in donnees]
        if not ligne and not a_remplir:
            raise Impossible(f"{nom} n'a aucune donnée : rien ne permet d'écrire une ligne, ni de la retrouver")
        gardees = [(k["colonnes"], k.get("condition")) for k in [t["cle_primaire"], *t["uniques"]] if ("nom", k["nom"]) not in enfreint]
        if not retrouvable and not enfreint and None not in ligne.values():
            gardees.append(([*ligne, *a_remplir], None))
        bases = {n: c["type"]["base"] for n, c in cols.items()}

        def distincte(x: dict, colonne: str | None) -> bool:
            for k, si in gardees:
                if si and si["colonne"] in a_remplir and si["colonne"] not in x:
                    continue        # la condition se juge quand sa colonne est posée
                if (colonne is None or colonne in k or si and colonne == si["colonne"]) and all(x.get(c) is not None for c in k):
                    if valeurs.concerne(si, x, bases) and any(all(x[c] == y.get(c) for c in k) and valeurs.concerne(si, y, bases)
                                                              for y in self.lignes[nom]):
                        return False
            return True
        pleine = valeurs.remplir(t, a_remplir, ligne, rang, distincte, lambda c: self.figeants.get((nom, c), set()), remplis) \
            if distincte(ligne, None) else None
        if pleine is None:
            raise Impossible(f"aucune valeur trouvée pour une ligne de {nom} qui respecte tous ses contrôles"
                             + (f" et diffère des {rang} précédentes" if rang else ""))
        sql = {}
        for c, v in pleine.items():
            v = pleine[cle[0]] if v == alias and isinstance(v, Lien) else v
            sql[c] = (v, liens[c]["colonnes_cibles"][0]) if isinstance(v, Lien) else self.trad.d.litteral(v, cols[c]["type"]["base"])
        self.sql.append(self.trad.inserer(alias, t, sql))
        pleine = valeurs.completer(t, pleine)
        self.lignes[nom].append(pleine)
        self.par_alias[alias] = (t, pleine)
        return alias

    def passer(self, alias: str, colonne: str, vers: Any, enfreint: set[tuple] = frozenset(), fixes: dict[str, Any] | None = None,
               remplis: set[str] = frozenset()) -> None:
        """Change l'état d'une ligne, avec ce que les autres contrôles exigent dans ce nouvel état. `fixes` et `remplis` : comme `creer`."""
        t, ligne = self.par_alias[alias]
        cols = {c["nom"]: c for c in t["colonnes"]}
        bases = {n: c["type"]["base"] for n, c in cols.items()}
        t = {**t, "checks": [k for k in self.tables[t["nom"]]["checks"] if ("nom", k["nom"]) not in enfreint]}
        checks = [k["expression"] for k in t["checks"]]
        neuf, manquantes = {colonne: vers, **{c: v for c, v in (fixes or {}).items() if ligne.get(c) != v}}, []
        for e in (e for e in checks if e["type"] == "condition" and valeurs.concerne(e["si"], {**ligne, **neuf}, bases)):
            for c in e["obligatoires"]:
                if ligne.get(c) is None and c not in neuf and c not in (fixes or {}):
                    neuf[c] = None
                    manquantes += [c] if (cols[c]["origine"] or "").startswith("ATT-") else []
            neuf |= {c: None for c in e["vides"] if c not in neuf}
        for c in cols:
            if c in remplis and c not in (fixes or {}) and {**ligne, **neuf}.get(c) is None:
                neuf[c] = None
                manquantes += [c] if c not in manquantes else []
        gardees = [(k["colonnes"], k.get("condition")) for k in t["uniques"] if ("nom", k["nom"]) not in enfreint]

        def valide(x: dict, c: str) -> bool:
            return not any(
                c in k and all(x.get(y) is not None for y in k) and valeurs.concerne(si, x, bases)
                and any(z is not ligne and all(z.get(y) == x[y] for y in k) and valeurs.concerne(si, z, bases) for z in self.lignes[t["nom"]])
                for k, si in gardees)
        depart = {c: v for c, v in {**ligne, **neuf}.items() if c not in manquantes and not cols[c].get("calcul")}
        pleine = valeurs.remplir(t, manquantes, depart, 0, valide, pleines=manquantes)
        if pleine is None or not all(valeurs.respecte(e, valeurs.completer(t, pleine), bases) for e in checks):
            raise Impossible(f"{t['nom']}.{colonne} ne passe pas à « {vers} » sans enfreindre un autre contrôle")
        neuf = {c: pleine[c] for c in neuf}
        changees = {c for c, v in neuf.items() if ligne.get(c) != v}
        for v in t["verrous"] if not enfreint else ():      # pour le pas qui doit être refusé, la base dit elle-même par qui
            figees = [c for c in cols if c in changees and c not in v["colonnes_libres"]]
            if figees and not v["condition"]["liens"] and valeurs.concerne(v["condition"], ligne, bases):
                raise Impossible(f"{t['nom']}.{', '.join(figees)} est déjà figée à l'état « {ligne[colonne]} » par {v['nom']} : "
                                 f"le passage à « {vers} » serait refusé par ce verrou")
        self.sql.append(self.trad.modifier(alias, {c: self.trad.d.litteral(v, bases[c]) for c, v in neuf.items()}))
        ligne.update(valeurs.completer(t, pleine))

    def _essayer(self, *constructions) -> Any:
        """La première construction possible ; celles qui échouent ne laissent aucune ligne derrière elles."""
        for n, construire in enumerate(constructions, 1):
            garde = (len(self.sql), {k: [(x, dict(x)) for x in v] for k, v in self.lignes.items()}, dict(self.par_alias), dict(self.trad.lignes))
            try:
                return construire()
            except Impossible:
                if n == len(constructions):
                    raise
                del self.sql[garde[0]:]
                for x, avant in (y for v in garde[1].values() for y in v):
                    x.clear(), x.update(avant)
                self.lignes, self.par_alias, self.trad.lignes = {k: [x for x, _ in v] for k, v in garde[1].items()}, garde[2], garde[3]

    def creer_si(self, nom: str, si: dict | None, fixes: dict[str, Any], enfreint: set[tuple] = frozenset(),
                 remplis: set[str] = frozenset()) -> Lien:
        """Une ligne qui remplit la condition. Un état qui ne se donne pas à l'insertion s'atteint pas à pas ; la règle
        `enfreint` ne l'est alors qu'au dernier pas."""
        if si is None:
            return self.creer(nom, {}, fixes, enfreint, remplis=remplis)
        col, t = si["colonne"], self.tables[nom]
        if "vide" in si:
            return self.creer_ou_passer(nom, {**fixes, **({col: None} if si["vide"] else {})}, enfreint,
                                        remplis | (set() if si["vide"] else {col}))
        cycle = next((r for r in t["transitions"] if r["colonne"] == col), None)
        if cycle is None:
            return self.creer_ou_passer(nom, {**fixes, col: si["valeurs"][0]}, enfreint, remplis)
        chemin = next((c for c in _chemins(cycle) if c[-1] in si["valeurs"]), None)
        if chemin is None:
            raise Impossible(f"{nom}.{col} n'atteint jamais {' ou '.join(map(str, si['valeurs']))}")
        depart, *suite = chemin
        if not suite:
            return self.creer(nom, {}, {**fixes, col: depart}, enfreint, remplis=remplis)
        # Une donnée que les états d'avant interdisent ou exigent ne prend sa valeur qu'au dernier pas.
        avant = [e for e in (k["expression"] for k in t["checks"]) if e["type"] == "condition" and e["si"]["colonne"] == col
                 and set(e["si"].get("valeurs", [])) & set(chemin[:-1])]
        tardives = {c["nom"] for c in t["colonnes"] if (c["origine"] or "").startswith("ATT-") and c["nullable"]
                    and any(c["nom"] in e["obligatoires"] + e["vides"] for e in avant)}
        alias = self.creer(nom, {}, {**{c: v for c, v in fixes.items() if c not in tardives}, col: depart}, remplis=remplis - tardives)
        for etat in suite[:-1]:
            self.passer(alias, col, etat)
        self.passer(alias, col, suite[-1], enfreint, fixes, remplis & tardives)
        return alias

    def creer_ou_passer(self, nom: str, fixes: dict[str, Any], enfreint: set[tuple], remplis: set[str] = frozenset()) -> Lien:
        """Une ligne avec ces valeurs, dès l'insertion, sinon dans le premier état qui les admet."""
        def dans(col: str, etat: Any):
            return lambda: self.creer_si(nom, {"colonne": col, "valeurs": [etat]}, fixes, enfreint, remplis)
        return self._essayer(lambda: self.creer(nom, {}, fixes, enfreint, remplis=remplis),
                             *(dans(r["colonne"], c[-1]) for r in self.tables[nom]["transitions"] if r["colonne"] not in fixes
                               for c in _chemins(r) if len(c) > 1))

    def _deja_pris(self, t: dict, col: str, alias: str, liens: dict) -> bool:
        """Une unicité faite seulement de liens exige un autre élément lié."""
        return any(col in k["colonnes"] and set(k["colonnes"]) <= set(liens) for k in [t["cle_primaire"], *t["uniques"]]) \
            and any(x.get(col) == alias for x in self.lignes[t["nom"]])


class Generateur:
    def __init__(self, d: ModuleType, mpd: dict, mcd: dict, dico: dict) -> None:
        self.d, self.mpd, self.mcd, self.dico = d, mpd, mcd, dico
        self.noms = {e["id"]: e["nom"] for e in mcd["entites"] + mcd["associations"]}
        self.cas: list[dict] = []
        self.non_prouves: list[str] = []
        self.restes: list[dict] = []        # les mêmes, avec les raisons attendues : un cas validé les prouve-t-il ?
        self.structure: list[str] = []

    def laisser(self, texte: str, attendues: set[tuple] = frozenset(), defaut: tuple | None = None, si: tuple | None = None,
                passage: tuple | None = None) -> None:
        self.non_prouves.append(texte)
        self.restes.append({"texte": texte, "attendues": sorted(attendues), "defaut": defaut, "si": si, "passage": passage})

    def essai(self, phrase: str, attendues: set[tuple], construire, attendu: str = "refuse", defaut: tuple | None = None,
              si: dict | None = None, passage: tuple | None = None) -> None:
        """`defaut` : ce qui manque ou dépasse, quand un même contrôle regarde plusieurs colonnes. `si` : l'état essayé.
        `passage` : (colonne, état d'avant ou None à la création, état visé ou None s'il est inconnu)."""
        s, vise = Scene(self.d, self.mpd), {}
        if defaut:
            vise["defaut"] = defaut
        if len((si or {}).get("valeurs", [])) == 1:
            vise["si"] = (si["colonne"], si["valeurs"][0])
        if passage:
            vise["passage"] = passage
        try:
            construire(s)
            if defaut:
                self._seul_defaut(s, attendues, defaut)
        except (Impossible, ValueError) as exc:
            self.laisser(f"{phrase} : {exc}", attendues, **vise)
            return
        self.cas.append({"id": f"GEN-{len(self.cas) + 1:03}", "phrase": phrase, "attendu": attendu,
                         "attendues": sorted(attendues), "sql": s.sql, **vise})

    def _seul_defaut(self, s: Scene, attendues: set[tuple], defaut: tuple) -> None:
        """Avec un second défaut, le contrôle refuserait encore après avoir perdu celui que l'on vise : le cas ne prouverait rien."""
        for t in self.mpd["tables"]:
            for e in (k["expression"] for k in t["checks"] if ("nom", k["nom"]) in attendues):
                reels = _defauts(e, {c for c, v in s.lignes[t["nom"]][-1].items() if v is not None})
                if reels != {defaut}:
                    autres = ", ".join(f"{c} {x}".strip() for c, x in sorted(reels - {defaut})) or "aucun défaut"
                    raise Impossible(f"la ligne construite n'a pas ce seul défaut ({autres}), son refus ne prouverait rien")

    def donnees(self) -> None:
        """Chaque donnée obligatoire : la même ligne, sans elle, est refusée."""
        places = {c["origine"]: (t, c) for t in self.mpd["tables"] for c in t["colonnes"]
                  if (c["origine"] or "").startswith("ATT-")}
        for a in self.dico["donnees"]:
            if not a["obligatoire"] or (a["calculee"] and a["id"] not in places):
                continue
            if a["id"] not in places:
                self.laisser(f"{a['id']} {a['nom']} obligatoire : aucune colonne ne la porte")
                continue
            t, c = places[a["id"]]
            if c.get("calcul"):
                continue        # vide si une donnée manque, et le modèle exige alors ses données
            self._vide(f"{self.noms[t['origine']]} sans « {a['nom']} »", t, c["nom"])

    def calculs(self) -> None:
        """La base trouve-t-elle la valeur que le modèle prévoit ? Retrouver la ligne par cette valeur le prouve."""
        for t in self.mpd["tables"]:
            for c in (c for c in t["colonnes"] if c.get("calcul")):
                lues = calcul.donnees(c["calcul"])

                def retrouver(s: Scene, t=t, c=c, lues=lues) -> None:
                    for _ in range(3):      # avec 1 et 1, ou 2 et 2, une somme et un produit se confondraient
                        alias = s.creer(t["nom"], {}, remplis=set(lues))
                    v = s.par_alias[alias][1][c["nom"]]
                    q = self.d.citer
                    s.sql.append(f"UPDATE {s.trad._table(t)} SET {q(lues[0])} = {q(lues[0])} WHERE {s.trad._filtre(alias)} AND {q(c['nom'])} = {Decimal(v):f}")
                self.essai(f"{t['nom']}.{c['nom']} vaut {calcul.lisible(c['calcul'])} : la ligne se retrouve par la valeur prévue", set(),
                           retrouver, "accepte")

    def _vide(self, phrase: str, t: dict, col: str) -> None:
        self.essai(f"{phrase} est refusé", sans_valeur(self.d, t, col), lambda s: s.creer(t["nom"], {}, {col: None}))

    def liens(self) -> None:
        for r in self.mcd["associations"]:
            trouves = [(t, f) for t in self.mpd["tables"] for f in t["cles_etrangeres"] if f["origine"] == r["id"]]
            if not trouves:
                self.laisser(f"{r['id']} {r['nom']} : aucune clé étrangère ne la porte")
            for t, f in trouves:
                patte = next((p for p in r["pattes"] if f.get("patte") in (p.get("role"), p["entite"])), None)
                if patte is None:
                    self.laisser(f"{r['id']} {r['nom']} : {f['nom']} ne désigne aucune patte")
                    continue
                self._lien(r, t, f, patte)

    def _lien(self, r: dict, t: dict, f: dict, patte: dict) -> None:
        (col,), qui, table = f["colonnes"], patte.get("role") or self.noms[patte["entite"]], self.noms[t["origine"]]
        base = next(c["type"]["base"] for c in t["colonnes"] if c["nom"] == col)
        self.essai(f"{r['nom']} : {table} lié à un {qui} qui n'existe pas est refusé", {("nom", f["nom"])},
                   lambda s: s.creer(t["nom"], {}, {col: ABSENTS[base]}))
        porteur = next((p for p in r["pattes"] if p is not patte), patte) if t["origine"] != r["id"] else None
        if porteur is None or porteur["min"] == 1:
            self._vide(f"{r['nom']} : {table} sans {qui}", t, col)
        if porteur is not None and porteur["max"] == "1":
            self.structure.append(f"{r['nom']} : un {porteur.get('role') or table} a au plus un {qui}, "
                                  f"la colonne {t['nom']}.{col} n'en contient qu'un")
        if patte["max"] != "1":
            return
        attendues = cles_exactes(t, [col])

        def second(s: Scene) -> None:
            premiers: dict[str, str] = {}
            vise = premiers[f["table"]] = s.creer(f["table"], premiers)
            if t["nom"] != f["table"] or s.lignes[t["nom"]][-1].get(col) != vise:     # sinon il est déjà lié à lui-même
                s.creer(t["nom"], premiers, {col: vise})
            s.creer(t["nom"], {}, {col: vise}, attendues)
        self.essai(f"{r['nom']} : un second lien pour le même {qui} est refusé", attendues, second)


    # --- sous-types ---------------------------------------------------------------
    def specialisations(self) -> None:
        tables = {t["origine"]: t for t in self.mpd["tables"]}
        for s in self.mcd.get("specialisations", []):
            enfants = [(tables[i], f) for i in s["enfants"] for f in tables[i]["cles_etrangeres"] if f["origine"] == s["id"]]
            for t, f in enfants:
                nom, col = self.noms[t["origine"]], f["colonnes"][0]
                base = next(c["type"]["base"] for c in t["colonnes"] if c["nom"] == col)
                self.essai(f"{s['id']} : un {nom} sans son élément de {f['table']} est refusé", {("nom", f["nom"])},
                           lambda x, t=t, col=col, base=base: x.creer(t["nom"], {}, {col: ABSENTS[base]}))
            if not s["exclusif"]:
                continue
            for (t, f), (t2, f2) in zip(enfants, enfants[1:]):
                def deux(x: Scene, t=t, f=f, t2=t2, f2=f2) -> None:
                    vise = x.par_alias[x.creer(t["nom"], {})][1][f["colonnes"][0]]
                    x.creer(t2["nom"], {}, {f2["colonnes"][0]: vise})
                self.essai(f"{s['id']} : le même élément à la fois {self.noms[t['origine']]} et {self.noms[t2['origine']]} est refusé",
                           {("nom", f2["nom"])}, deux)
            parent = tables[s["parent"]]
            for c in parent["colonnes"]:
                if s["total"] and c["origine"] == s["id"]:
                    self._vide(f"{s['id']} : {self.noms[s['parent']]} sans sous-type", parent, c["nom"])

    # --- contraintes ------------------------------------------------------------
    def contraintes(self) -> None:
        """Celles qui jouent sous condition, comptent des lignes, regardent plusieurs colonnes ou suivent un état. Les autres se prouvent
        par les cas que l'utilisateur a validés : chaque règle destinée à la base en a un."""
        for c in self.mcd["contraintes"]:
            if c["type"] in ("condition", "exclusion", "format", "maximum", "transitions") or "si" in c:
                getattr(self, f"_c_{c['type']}")(c)

    def _regle(self, c: dict) -> tuple[Raisons, set[tuple]]:
        r = Raisons(self.d, self.mpd, self.mcd)
        return r, r.attendues({"viole": {"nature": "contrainte", "element": c["id"]}, "etapes": [{}]})

    def _c_condition(self, c: dict) -> None:
        r, attendues = self._regle(c)
        t = r._colonne(c["si"]["attribut"])[0]
        exigees, interdites = r._cols(c.get("obligatoires", [])), r._cols(c.get("vides", []))
        for si, quand in _etats(r._si(c)):
            # Tout le reste est juste, ce que le contrôle exige comme ce qu'il interdit : seule la colonne visée est en défaut.
            for col in exigees:
                self.essai(f"{c['id']} : {self.noms[t['origine']]} sans {col}{quand}, alors que la condition l'exige, est refusé", attendues,
                           lambda s, si=si, col=col: s.creer_si(t["nom"], si, dict.fromkeys([col, *interdites]), attendues, set(exigees) - {col}),
                           defaut=(col, "vide"), si=si)
            for col in interdites:
                self.essai(f"{c['id']} : {self.noms[t['origine']]} avec {col}{quand}, alors que la condition l'interdit, est refusé", attendues,
                           lambda s, si=si, col=col: s.creer_si(t["nom"], si, dict.fromkeys(x for x in interdites if x != col), attendues,
                                                                {*exigees, col}),
                           defaut=(col, "rempli"), si=si)

    def _c_exclusion(self, c: dict) -> None:
        r, attendues = self._regle(c)
        t, cols = r._lieu(c["elements"][0])[0], r._cols(c["elements"])
        if c["mode"] != "au_moins_un":
            self.essai(f"{c['id']} : {self.noms[t['origine']]} avec {cols[0]} et {cols[1]} à la fois est refusé", attendues,
                       lambda s: s.creer_ou_passer(t["nom"], {}, attendues, set(cols[:2])), defaut=("", "plusieurs"))
        if c["mode"] != "au_plus_un":
            self.essai(f"{c['id']} : {self.noms[t['origine']]} sans {' ni '.join(cols)} est refusé", attendues,
                       lambda s: s.creer_ou_passer(t["nom"], dict.fromkeys(cols), attendues), defaut=("", "aucun"))

    def _c_format(self, c: dict) -> None:
        r, attendues = self._regle(c)
        t, col = r._colonne(c["attribut"])
        type_ = next(x["type"] for x in t["colonnes"] if x["nom"] == col)
        e = {"type": "format", "colonne": col, "modeles": c["modeles"]}
        phrase = f"{c['id']} : {self.noms[t['origine']]} avec {col} d'une autre forme est refusé"
        faux = next((x for x in ("?", "a", "1", "A?", "zz9") if len(x) <= (type_["longueur"] or 9)
                     and not valeurs.respecte(e, {col: x}, {col: "texte"})), None)
        if faux is None:
            self.laisser(f"{phrase} : aucun texte court ne contredit cette forme", attendues)
        else:
            self.essai(phrase, attendues, lambda s: s.creer_ou_passer(t["nom"], {col: faux}, attendues))

    def _c_unique(self, c: dict) -> None:
        r, attendues = self._regle(c)
        t, cols = r._lieu(c["attributs"][0])[0], r._cols(c["attributs"])
        for si, quand in _etats(r._si(c)):
            def second(s: Scene, si=si) -> None:
                premier = s.creer_si(t["nom"], si, {}, remplis=set(cols))
                _, ligne = s.par_alias[premier]
                s.creer_si(t["nom"], si, {x: ligne[x] for x in cols}, attendues)
            self.essai(f"{c['id']} : un second {self.noms[t['origine']]} de même {' et '.join(cols)}{quand}, sous la même condition, est refusé",
                       attendues, second, si=si)

    def _c_transitions(self, c: dict) -> None:
        """Chaque départ et chaque passage que le cycle de vie n'admet pas, puis une valeur inconnue."""
        r, attendues = self._regle(c)
        t, col = r._colonne(c["attribut"])
        etats, table = _declares(t, col), self.noms[t["origine"]]
        essais = [(None, b) for b in etats if b not in c["initiales"]]
        essais += [(a, b) for a in etats for b in etats if a != b and [a, b] not in c["transitions"]]
        for n, (a, b) in enumerate(essais):
            phrase = f"{c['id']} : {table} " + (f"à l'état « {b} » dès la création" if a is None else f"de l'état « {a} » à « {b} »") + " est refusé"
            if n >= PASSAGES_MAX:
                self.laisser(f"{phrase} : {len(essais)} départs et passages interdits, {PASSAGES_MAX} au plus sont essayés par cycle de vie", attendues,
                             passage=(col, a, b))
                continue

            def tenter(s: Scene, a=a, b=b) -> None:
                if a is None:
                    s.creer_ou_passer(t["nom"], {col: b}, attendues)
                else:
                    s.passer(s.creer_si(t["nom"], {"colonne": col, "valeurs": [a]}, {}), col, b, attendues)
            self.essai(phrase, attendues, tenter, passage=(col, a, b))
        if next(x["type"]["base"] for x in t["colonnes"] if x["nom"] == col) == "texte" and "?" not in etats:
            # La liste des valeurs peut refuser avant le cycle de vie : les deux tiennent la même règle.
            attendues = attendues | r._hors_liste(t, col, "?")
            self.essai(f"{c['id']} : {table} à l'état inconnu « ? » est refusé", attendues,
                       lambda s: s.creer_ou_passer(t["nom"], {col: "?"}, attendues), passage=(col, None, None))

    def _c_maximum(self, c: dict) -> None:
        r, attendues = self._regle(c)
        t, (col,) = r._lieu(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
        table = next(f["table"] for f in t["cles_etrangeres"] if f["colonnes"] == [col])
        for si, quand in _etats(r._si(c)):
            phrase = f"{c['id']} : un {self.noms[t['origine']]} de plus que {c['max']} pour le même {col}{quand} est refusé"
            if c["max"] > LIGNES_MAX:
                self.laisser(f"{phrase} : il faudrait {c['max'] + 1} lignes, {LIGNES_MAX} au plus par cas", attendues)
                continue

            def dernier(s: Scene, si=si) -> None:
                vise = s.creer(table, {})
                for n in range(c["max"] + 1):
                    s.creer_si(t["nom"], si, {col: vise}, attendues if n == c["max"] else frozenset())
            self.essai(phrase, attendues, dernier, si=si)


def _declares(t: dict, col: str) -> list:
    """États d'une colonne : ceux de son cycle de vie et de sa liste de valeurs."""
    cycles = [r for r in t["transitions"] if r["colonne"] == col]
    listes = [k["expression"]["valeurs"] for k in t["checks"] if k["expression"]["type"] == "valeurs" and k["expression"]["colonne"] == col]
    return list(dict.fromkeys(v for l in [*(r["initiales"] for r in cycles), *(p for r in cycles for p in r["transitions"]), *listes] for v in l))


def _etats(si: dict | None) -> list[tuple[dict | None, str]]:
    """Une condition sur plusieurs valeurs s'essaie pour chacune : la base pourrait n'en avoir oublié qu'une."""
    if len((si or {}).get("valeurs", [])) < 2:
        return [(si, "")]
    return [({**si, "valeurs": [v]}, f" (quand {si['colonne']} vaut « {v} »)") for v in si["valeurs"]]


def generer(d: ModuleType, mpd: dict, mcd: dict, dico: dict) -> Generateur:
    g = Generateur(d, mpd, mcd, dico)
    g.donnees(), g.calculs(), g.liens(), g.specialisations(), g.contraintes()
    return g


def _defauts(e: dict, remplies: set[str]) -> set[tuple]:
    """Tout ce qu'une ligne a de contraire à un contrôle qui regarde plusieurs colonnes."""
    if e["type"] == "condition":
        return {(c, "vide") for c in e["obligatoires"] if c not in remplies} | {(c, "rempli") for c in e["vides"] if c in remplies}
    n = len(remplies & set(e.get("colonnes", [])))
    return {("", "aucun" if not n else "plusieurs")} if n != 1 else set()


def sans_autre_preuve(d: ModuleType, mpd: dict, exemples: dict, raisons: Raisons, restes: list[dict], sauf: set[str] = frozenset()) -> list[str]:
    """Parmi ce que les cas générés ne prouvent pas, ce qu'aucun cas validé par l'utilisateur ne prouve non plus.

    Un cas refusé compte s'il vise le même contrôle, avec ce seul défaut et dans le même état. `sauf` : cas dont la raison du refus n'est pas vérifiée.
    Une suppression refusée prouve qu'une ligne est retenue, pas qu'un lien vers une ligne absente est refusé.
    """
    controles = {k["nom"]: k["expression"] for t in mpd["tables"] for k in t["checks"]}
    vus = []
    for c in exemples["cas"]:
        derniere = c["etapes"][-1]
        if c["attendu"] != "refuse" or c["id"] in sauf or "supprimer" in derniere or not (voulues := raisons.attendues(c)):
            continue
        t = Traducteur(d, mpd)
        for e in [*exemples["preparation"], *c["etapes"][:-1]]:
            t.etape(e)
        avant = t.lignes[derniere["modifier"]][1] if "modifier" in derniere else None
        t.etape(derniere)
        table, vals = t.lignes[derniere.get("alias") or derniere["modifier"]]
        initiales = {x["nom"]: d.litteral(x["defaut"]["valeur"], x["type"]["base"]) if "valeur" in (x["defaut"] or {}) else "NULL" if x["defaut"] is None
                   else "" for x in table["colonnes"]}
        vals, avant = {**initiales, **vals}, None if avant is None else {**initiales, **avant}
        remplies = {x for x, v in vals.items() if v != "NULL"}
        vus.append((voulues, set().union(*(_defauts(controles[n[1]], remplies) for n in voulues if n[0] == "nom" and n[1] in controles
                                           and controles[n[1]]["type"] in valeurs.ENTIERS)), table, vals, avant))

    def dans_l_etat(si: tuple | None, table: dict, vals: dict) -> bool:
        return si is None or any(c["nom"] == si[0] and vals.get(si[0]) == d.litteral(si[1], c["type"]["base"]) for c in table["colonnes"])

    def meme_passage(passage: tuple | None, table: dict, vals: dict, avant: dict | None) -> bool:
        c = next((c for c in table["colonnes"] if passage and c["nom"] == passage[0]), None)
        if c is None:
            return passage is None
        col, a, b = passage
        if b is None:
            return vals[col] not in [d.litteral(v, c["type"]["base"]) for v in _declares(table, col)]
        return vals[col] == d.litteral(b, c["type"]["base"]) and (avant[col] == d.litteral(a, c["type"]["base"]) if avant and a is not None else avant is a)

    def prouve(r: dict) -> bool:
        attendues = {tuple(x) for x in r["attendues"]}
        obligation = any(x[0] == "vide" for x in attendues)
        return any(voulues <= attendues and (not obligation or any(x[0] == "vide" for x in voulues))
                   and (r["defaut"] is None or defauts == {tuple(r["defaut"])}) and dans_l_etat(r.get("si"), table, vals)
                   and meme_passage(r.get("passage"), table, vals, avant) for voulues, defauts, table, vals, avant in vus)
    return [r["texte"] for r in restes if not prouve(r)]


def reserve(r: dict | None) -> str | None:
    """Ce qu'un script « testé » ne prouve pas, en une phrase. None : rien à dire."""
    g = (r or {}).get("cas_generes")
    if not g or r["verdict"] != "teste" or not (n := len(g["non_prouves"])):
        return None
    essayes = sum(x.startswith("GEN-") for x in g["non_prouves"])
    total = g["construits"] + n - essayes
    quoi = " et ".join(x for x in (f"{n - essayes} non essayé(s)" if n > essayes else "", f"{essayes} sans conclusion" if essayes else "") if x)
    if "sans_autre_preuve" not in g:        # résultat d'une version précédente
        return f"{quoi} sur {total} cas générés ; relance la génération pour savoir lesquels aucun cas validé ne prouve"
    seuls = len(g["sans_autre_preuve"])
    return f"{quoi} sur {total} cas générés, " + (f"dont {seuls} qu'aucun cas validé ne prouve" if seuls else "tous prouvés par un cas validé")


def jouer(base, cas: list[dict], raisons: Raisons) -> tuple[list[str], list[str]]:
    """(ce que la base accepte à tort, ce qui n'est pas prouvé)."""
    pb, non_prouves = [], []
    for c in cas:
        r = base.jouer(c["sql"])
        if c["attendu"] == "accepte":
            if r and r == (len(c["sql"]) - 1, AUCUNE_LIGNE):
                pb.append(f"{c['id']} : la base donne une autre valeur : {c['phrase']}")
            elif r:
                non_prouves.append(f"{c['id']} {c['phrase']} : la base refuse une ligne : {r[1]}")
        elif r is None:
            pb.append(f"{c['id']} : la base accepte ce que le modèle interdit : {c['phrase']}")
        elif r[0] != len(c["sql"]) - 1:
            non_prouves.append(f"{c['id']} {c['phrase']} : la base refuse une ligne de préparation : {r[1]}")
        else:
            lues, voulues = raisons.lue(c["sql"][-1], r[1]), raisons.attendues(c)
            if not lues or not lues <= voulues:
                non_prouves.append(f"{c['id']} {c['phrase']} : refus dû à autre chose que {decrire(voulues)} : {r[1]}")
    return pb, non_prouves
