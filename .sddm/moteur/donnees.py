"""Jeu de données de démonstration, facultatif : `modele/donnees.json` -> script d'insertion, à part du schéma.

L'agent propose des lignes fictives ; ce module les rejoue en Python contre le schéma neutre, puis exige qu'elles
montrent tout : chaque table, chaque valeur de liste, chaque champ facultatif vide et rempli, chaque lien multiple.
"""
from __future__ import annotations

from types import ModuleType
from typing import Any

from moteur import valeurs
from moteur.coherence import defaut_invalide
from moteur.exemples import Traducteur

# Clients qui, sinon, continueraient après une erreur et valideraient un jeu incomplet.
ARRET = {"sqlserver": ["SET XACT_ABORT ON;", "GO"], "oracle": ["WHENEVER SQLERROR EXIT FAILURE ROLLBACK"]}
CALCULEE = object()     # valeur donnée par la base au moment de l'insertion : présente, mais inconnue ici


class Lien(str):
    """Alias de la ligne visée ; vaut aussi pour la clé technique de cette ligne."""


class _Neutre:
    """Garde les valeurs telles quelles, au lieu d'écrire du SQL."""
    citer = staticmethod(str)
    litteral = staticmethod(lambda v, base: (None, v))


class Verificateur:
    def __init__(self, mpd: dict, mcd: dict) -> None:
        self.mpd, self.mcd = mpd, mcd
        self.trad = Traducteur(_Neutre, mpd)
        self.tables = {t["nom"]: t for t in mpd["tables"]}
        self.lignes: dict[str, tuple[dict, dict[str, Any]]] = {}

    def verifier(self, donnees: dict) -> list[str]:
        pb = []
        for i, e in enumerate(donnees["lignes"], 1):
            alias = e.get("alias") or e["modifier"]
            try:
                pb += [f"ligne {i} ({alias}) : {x}" for x in self._etape(e, alias)]
            except (ValueError, KeyError) as exc:
                pb.append(f"ligne {i} ({alias}) : {f'élément inconnu {exc}' if isinstance(exc, KeyError) else exc}")
        # Une ligne fausse fausserait aussi le compte de ce qui est montré.
        return pb or [f"couverture : {x}" for x in self.couverture()]

    def _etape(self, e: dict, alias: str) -> list[str]:
        neuve = "inserer" in e
        if neuve and alias in self.lignes:
            return [f"alias déjà pris : {alias}"]
        if not neuve and alias not in self.lignes:
            return [f"alias inconnu : {alias}"]
        t = self.trad.tables[e["inserer"]] if neuve else self.lignes[alias][0]
        donnees = {c: None if v == "NULL" else Lien(self._racine(v[0])) if v[0] is not None else v[1]
                   for c, v in self.trad._valeurs(t, e["valeurs"]).items()}
        avant = {} if neuve else self.lignes[alias][1]
        apres = {**(self._defauts(t, alias) if neuve else avant), **donnees}
        pb = self._types(t, donnees) + [f"{c['nom']} est obligatoire" for c in t["colonnes"]
                                        if not c.get("calcul") and not c["nullable"] and apres.get(c["nom"]) is None]
        if not pb:
            apres = valeurs.completer(t, apres)
            pb = self._types(t, {c["nom"]: v if isinstance(v := apres[c["nom"]], int) else str(v) for c in t["colonnes"] if c.get("calcul") and apres[c["nom"]] is not None})
        if not pb:
            pb = self._controles(t, apres) + self._uniques(t, apres, alias) + self._maximums(t, apres, alias) + self._sous_types(t, avant, apres, alias) + self._cycle(t, avant, apres, neuve) \
                + self._verrous(t, avant, apres, neuve)
        self.lignes[alias] = (t, apres)
        self.trad.lignes[alias] = (t, {})
        return pb

    def _racine(self, alias: str) -> str:
        """La clé d'un sous-type est celle de son parent : les deux désignent le même élément."""
        while alias in self.lignes:
            t, x = self.lignes[alias]
            v = x.get(t["cle_primaire"]["colonnes"][0])
            if not isinstance(v, Lien) or v == alias or len(t["cle_primaire"]["colonnes"]) > 1:
                break
            alias = v
        return alias

    def _sous_types(self, t: dict, avant: dict, apres: dict, alias: str) -> list[str]:
        """Exclusivité : le type d'un sous-type est celui de son parent, des deux côtés."""
        pb = []
        for f in (f for f in t["cles_etrangeres"] if len(f["colonnes"]) > 1):
            parent = next((x for t2, x in self.lignes.values() if t2["nom"] == f["table"]
                           and x.get(f["colonnes_cibles"][0]) == apres[f["colonnes"][0]]), None)
            if parent is None:
                pb.append(f"{f['nom']} : aucune ligne de {f['table']} ne correspond à cet alias")
                continue
            pb += [f"{f['nom']} : {f['table']} a un autre type" for a, b in list(zip(f["colonnes"], f["colonnes_cibles"]))[1:]
                   if apres.get(a) != parent.get(b)]
        cle = t["cle_primaire"]["colonnes"][0]
        for t2, x in self.lignes.values():
            for f in (f for f in t2["cles_etrangeres"] if len(f["colonnes"]) > 1 and f["table"] == t["nom"]):
                if avant and x[f["colonnes"][0]] == apres.get(cle) and any(
                        avant.get(b) != apres.get(b) for b in f["colonnes_cibles"][1:]):
                    pb.append(f"{f['nom']} : une ligne de {t2['nom']} garde l'ancien type")
        return pb

    def _defauts(self, t: dict, alias: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for c in t["colonnes"]:
            if [c["nom"]] == t["cle_primaire"]["colonnes"] and c["origine"] is None:
                out[c["nom"]] = Lien(alias)
            elif c["defaut"]:
                out[c["nom"]] = c["defaut"].get("valeur", CALCULEE)
        return out

    def _types(self, t: dict, donnees: dict) -> list[str]:
        types = {c["nom"]: c["type"] for c in t["colonnes"]}
        pb = []
        for col, v in donnees.items():
            if v is None or isinstance(v, Lien):
                continue
            if not isinstance(v, (str, int, float, bool)):
                pb.append(f"{col} : une valeur simple est attendue")
            elif types[col]["base"] != "binaire" and (x := defaut_invalide({**types[col], "type": types[col]["base"], "defaut": v})):
                pb.append(f"{col} : {x}")
        return pb

    def _controles(self, t: dict, ligne: dict) -> list[str]:
        bases = {c["nom"]: c["type"]["base"] for c in t["colonnes"]}
        connue = {c: v for c, v in ligne.items() if v is not CALCULEE}
        pb = []
        for k in t["checks"]:
            e = k["expression"]
            if e["type"] in valeurs.ENTIERS:        # une valeur donnée par la base est présente, même inconnue
                if "valeurs" in e.get("si", {}) and ligne.get(e["si"]["colonne"]) is CALCULEE:
                    continue
                juste = valeurs.respecte(e, ligne, bases)
            else:
                juste = valeurs.respecte(e, connue, bases)
            if not juste:
                pb.append(f"{k['nom']} n'est pas respecté")
        return pb

    def _maximums(self, t: dict, ligne: dict, alias: str) -> list[str]:
        bases = {c["nom"]: c["type"]["base"] for c in t["colonnes"]}
        pb = []
        for m in t.get("maximums", []):
            comptees = [x for a, (t2, x) in self.lignes.items() if t2 is t and a != alias
                        and x.get(m["colonne"]) == ligne.get(m["colonne"]) and valeurs.concerne(m.get("condition"), x, bases)]
            if ligne.get(m["colonne"]) is not None and valeurs.concerne(m.get("condition"), ligne, bases) and len(comptees) >= m["max"]:
                pb.append(f"{m['nom']} : plus de {m['max']} lignes pour le même {m['colonne']}")
        return pb

    def _uniques(self, t: dict, ligne: dict, alias: str) -> list[str]:
        bases = {c["nom"]: c["type"]["base"] for c in t["colonnes"]}

        def cle(x: dict, cols: list[str]) -> list | None:
            v = [x.get(c) for c in cols]
            return None if any(y is None or y is CALCULEE for y in v) else [
                y if isinstance(y, Lien) else valeurs.lire(y, bases[c]) for c, y in zip(cols, v)]
        return [f"{k['nom']} : même valeur que {autre}" for k in [t["cle_primaire"], *t["uniques"]]
                for autre, (t2, x) in self.lignes.items()
                if t2 is t and autre != alias and all(valeurs.concerne(k.get("condition"), y, bases) for y in (ligne, x)) and (v := cle(ligne, k["colonnes"])) is not None and v == cle(x, k["colonnes"])]

    def _cycle(self, t: dict, avant: dict, apres: dict, neuve: bool) -> list[str]:
        pb = []
        for r in t["transitions"]:
            a, b = avant.get(r["colonne"]), apres.get(r["colonne"])
            if neuve and b not in r["initiales"]:
                pb.append(f"{r['colonne']} ne peut pas commencer à « {b} » ; insère un état de départ, puis `modifier`")
            elif not neuve and a != b:
                if [a, b] not in [list(x) for x in r["transitions"]]:
                    pb.append(f"{r['colonne']} ne peut pas passer de « {a} » à « {b} »")
                pb += [f"passage à « {b} » interdit par {i['table']}" for i in r["interdit_si"]
                       if i["vers"] == b and self._liee(apres, i)]
        return pb

    def _verrous(self, t: dict, avant: dict, apres: dict, neuve: bool) -> list[str]:
        pb = []
        for v in t["verrous"]:
            k = v["condition"]
            if not neuve and all(avant.get(c) == apres.get(c) for c in {*avant, *apres} - set(v["colonnes_libres"])):
                continue
            fige = any(self._liee(x, k) for x in (avant, apres) if x) if k["liens"] else (
                not neuve and str(avant.get(k["colonne"])) in k["valeurs"])
            if fige:
                pb.append(f"ligne figée par {k['table']}.{k['colonne']}")
        return pb

    def _liee(self, ligne: dict, k: dict) -> bool:
        return any(t["nom"] == k["table"] and str(x.get(k["colonne"])) in k["valeurs"]
                   and all(ligne.get(a) is not None and ligne.get(a) == x.get(b) for a, b in k["liens"])
                   for t, x in self.lignes.values())

    # --- ce que le jeu montre ------------------------------------------------
    def couverture(self) -> list[str]:
        pb = []
        par_table = {n: [x for t, x in self.lignes.values() if t["nom"] == n] for n in self.tables}
        for t in self.mpd["tables"]:
            lignes = par_table[t["nom"]]
            if not lignes:
                pb.append(f"{t['nom']} n'a aucune ligne")
                continue
            for k in t["checks"]:
                e = k["expression"]
                if e["type"] == "valeurs":
                    vus = {str(x.get(e["colonne"])).lower() for x in lignes}
                    if manque := [str(v) for v in e["valeurs"] if str(v).lower() not in vus]:
                        pb.append(f"{t['nom']}.{e['colonne']} ne montre jamais {', '.join(manque)}")
            for c in t["colonnes"]:
                if c["nullable"] and c["origine"] and not c.get("calcul"):       # une colonne technique ne se remplit pas ici
                    vides = [x.get(c["nom"]) is None for x in lignes]
                    pb += [f"{t['nom']}.{c['nom']} n'est jamais {mot}" for mot, vu in (("vide", True), ("rempli", False))
                           if vu not in vides]
        pattes = {(r["id"], p.get("role") or p["entite"]): p for r in self.mcd["associations"] for p in r["pattes"]}
        for t in self.mpd["tables"]:
            for f in t["cles_etrangeres"]:
                vises = [x.get(f["colonnes"][0]) for x in par_table[t["nom"]]]
                p = pattes.get((f["origine"], f.get("patte")))
                if p and p["max"] == "n" and not any(v is not None and vises.count(v) > 1 for v in vises):
                    pb.append(f"aucune ligne de {f['table']} n'est liée à plusieurs lignes de {t['nom']} ({f['colonnes'][0]})")
        return pb


def controler(mpd: dict, mcd: dict, donnees: dict) -> list[str]:
    return Verificateur(mpd, mcd).verifier(donnees)


def instructions(d: ModuleType, mpd: dict, donnees: dict) -> list[str]:
    t = Traducteur(d, mpd)
    return [t.etape(e) for e in donnees["lignes"]]


def script(d: ModuleType, sql: list[str]) -> str:
    """Tout est inséré, ou rien."""
    fin = d.FIN_CAS.replace("IF @@TRANCOUNT > 0 ROLLBACK;", "COMMIT;").replace("ROLLBACK;", "COMMIT;")
    return "\n".join([d.ENTETE_TESTS, f"-- Données de démonstration pour {d.LIBELLE}, toutes fictives.",
                      "-- À jouer une seule fois, après le script du schéma, sur des tables vides.",
                      *ARRET.get(d.NOM, []), d.DEBUT_CAS, *(s + ";" for s in sql), fin]) + "\n"
