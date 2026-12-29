"""Comparaison sans IA entre un modèle produit et sa référence. Même entrée, même résultat.

Les noms s'apparient un pour un, par égalité puis par synonyme de la référence : ni ressemblance floue, ni vecteurs.
Ce que le comparateur ne sait pas apparier est montré dans `details`, pour être relu par une personne.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from itertools import permutations
from statistics import mean

VIDES = {"le", "la", "les", "l", "de", "du", "des", "d", "un", "une", "s", "se", "a", "au", "aux", "en", "par", "sur"}
OBLIGATOIRES = {"identification", "cycle_de_vie", "historisation", "suppression", "droits", "donnees_personnelles", "formats", "synonymes",
                "acces_simultanes", "tracabilite", "acteurs", "restitutions", "sous_types", "valeurs_multiples", "referentiels", "reprise_existant"}
INVERSE = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "=": "=", "<>": "<>"}


# --- noms -------------------------------------------------------------------------------------------------
def plat(texte: str) -> str:
    """Minuscules, sans accent ni ponctuation."""
    sans = "".join(c for c in unicodedata.normalize("NFD", texte.replace("œ", "oe").replace("Œ", "oe")) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sans.lower()))


def cle(nom: str) -> str:
    """Forme comparable : sans mots vides ni pluriel. « Date de début » et « date_debut » se valent."""
    mots = plat(nom).split()
    utiles = [m for m in mots if m not in VIDES] or mots
    return " ".join(m[:-1] if len(m) > 3 and m[-1] in "sx" else m for m in utiles)


def force(ref: dict, nom: str | None) -> int:
    """2 : même nom ; 1 : synonyme de la référence ; 0 : autre chose."""
    if not nom:
        return 0
    if cle(ref["nom"]) == cle(nom):
        return 2
    return int(cle(nom) in {cle(s) for s in ref.get("synonymes", [])})


def apparier(gauche: list, droite: list, poids: Callable) -> dict[int, int]:
    """{indice à gauche: indice à droite}, un pour un. Le niveau le plus sûr d'abord, puis le plus de paires possible à chaque niveau."""
    table = {(i, j): p for i, g in enumerate(gauche) for j, d in enumerate(droite) if (p := poids(g, d))}
    paires: dict[int, int] = {}
    for niveau in sorted(set(table.values()), reverse=True):
        libres = [i for i in range(len(gauche)) if i not in paires]
        pris = set(paires.values())
        de: dict[int, int] = {}                 # droite -> gauche, à ce niveau

        def essayer(i: int, vus: set[int]) -> bool:
            for j in range(len(droite)):
                if table.get((i, j)) == niveau and j not in pris and j not in vus:
                    vus.add(j)
                    if j not in de or essayer(de[j], vus):
                        de[j] = i
                        return True
            return False
        for i in libres:
            essayer(i, set())
        paires |= {i: j for j, i in de.items()}
    return dict(sorted(paires.items()))


def taux(bons: int, total: int) -> float | None:
    """None si rien n'est à mesurer : ce n'est ni 0 ni 100 %."""
    return round(bons / total, 3) if total else None


# --- modèle -----------------------------------------------------------------------------------------------
def _attributs(ref: list[dict], produits: list[dict]) -> dict[int, int]:
    return apparier(ref, produits, lambda r, p: force(r, p["nom"]))


class Comparaison:
    def __init__(self, reference: dict, mcd: dict, dictionnaire: dict, regles: dict, questions: dict) -> None:
        self.ref, self.mcd = reference, mcd
        self.donnees = {a["id"]: a for a in dictionnaire["donnees"]}
        self.regles, self.questions = regles["regles"], questions["questions"]
        self.mesures: dict[str, float | int | None] = {}
        self.details: dict[str, list[str]] = {}
        self.att: dict[str, str] = {}           # "ENTITE.attribut" de la référence -> ATT produit
        self._entites(), self._associations(), self._attributs_places(), self._identifiants(), self._regles(), self._questions()

    def _pr(self, quoi: str, bons: int, produits: int, attendus: int) -> None:
        self.mesures[f"{quoi}_precision"], self.mesures[f"{quoi}_rappel"] = taux(bons, produits), taux(bons, attendus)

    def _places(self, x: dict) -> list[dict]:
        return [self.donnees.get(a, {"id": a, "nom": ""}) for a in x["attributs"]]

    def _entites(self) -> None:
        r, p = self.ref["entites"], self.mcd["entites"]
        paires = apparier(r, p, lambda a, b: force(a, b["nom"]))
        self.ents = [(r[i], p[j]) for i, j in paires.items()]
        self.nom_de = {b["id"]: a["nom"] for a, b in self.ents}         # ENT produit -> nom de la référence
        self._pr("entites", len(paires), len(p), len(r))
        self.details["entites_manquantes"] = [x["nom"] for i, x in enumerate(r) if i not in paires]
        self.details["entites_en_trop"] = [x["nom"] for j, x in enumerate(p) if j not in paires.values()]

    def _associations(self) -> None:
        r, p = self.ref["associations"], self.mcd["associations"]

        def roles(x: dict) -> set[str]:
            return {cle(y["role"]) for y in x["pattes"] if y.get("role")}

        def poids(a: dict, b: dict) -> int:
            # Les mêmes entités, comptées : une association entre d'autres entités n'est pas la même, quel que soit son nom.
            if Counter(x["entite"] for x in a["pattes"]) != Counter(self.nom_de.get(x["entite"]) for x in b["pattes"]):
                return 0
            return 2 + force(a, b["nom"]) if force(a, b["nom"]) else 2 if roles(a) & roles(b) else 1
        paires = apparier(r, p, poids)
        self.rels = [(r[i], p[j]) for i, j in paires.items()]
        self._pr("associations", len(paires), len(p), len(r))
        self.details["associations_manquantes"] = [x["nom"] for i, x in enumerate(r) if i not in paires]
        self.details["associations_en_trop"] = [x["nom"] for j, x in enumerate(p) if j not in paires.values()]
        incertains, faux, justes, comparees = [], [], 0, 0
        for a, b in self.rels:
            if poids(a, b) == 1 and sum(poids(a, x) > 0 for x in p) > 1:
                incertains.append(f"{a['nom']} rapprochée de {b['nom']} par ses seules entités")
            pattes, sur = self._pattes(a["pattes"], b["pattes"])
            if not sur:
                incertains.append(f"{a['nom']} : rôles non reconnus, pattes rapprochées au mieux")
            for x, y in pattes:
                comparees += 1
                if (x["min"], x["max"]) == (y["min"], y["max"]):
                    justes += 1
                else:
                    faux.append(f"{a['nom']}, patte {x.get('role') or x['entite']} : {y['min']},{y['max']} au lieu de {x['min']},{x['max']}")
        self.mesures["cardinalites_exactes"] = taux(justes, comparees)
        self.mesures["cardinalites_rappel"] = taux(justes, sum(len(x["pattes"]) for x in r))
        self.details["cardinalites_fausses"], self.details["rapprochements_incertains"] = faux, incertains

    def _pattes(self, ref: list[dict], produites: list[dict]) -> tuple[list[tuple[dict, dict]], bool]:
        """Patte à patte. Une entité liée à elle-même se départage par les rôles ; à défaut, au mieux, et c'est dit."""
        out, sur = [], True
        for entite in dict.fromkeys(x["entite"] for x in ref):
            a = [x for x in ref if x["entite"] == entite]
            b = [y for y in produites if self.nom_de.get(y["entite"]) == entite]
            if len(a) > 1:
                ordre = [next((y for y in b if y.get("role") and cle(y["role"]) == cle(x["role"])), None) for x in a]
                if None in ordre or len({id(y) for y in ordre}) < len(ordre):
                    sur = False
                    ordre = max(permutations(b), key=lambda o: sum((x["min"], x["max"]) == (y["min"], y["max"]) for x, y in zip(a, o)))
                b = list(ordre)
            out += zip(a, b)
        return out, sur

    def _attributs_places(self) -> None:
        bons, manquants, trop = 0, [], []
        couples = self.ents + self.rels
        for a, b in couples:
            places = self._places(b)
            paires = _attributs(a["attributs"], places)
            bons += len(paires)
            self.att |= {f"{a['nom']}.{a['attributs'][i]['nom']}": places[j]["id"] for i, j in paires.items()}
            manquants += [(a["nom"], x) for i, x in enumerate(a["attributs"]) if i not in paires]
            trop += [(b["nom"], x["nom"]) for j, x in enumerate(places) if j not in paires.values()]
        vus_r, vus_p = {id(a) for a, _ in couples}, {id(b) for _, b in couples}
        manquants += [(x["nom"], y) for x in self.ref["entites"] + self.ref["associations"] if id(x) not in vus_r for y in x["attributs"]]
        trop += [(x["nom"], y["nom"]) for x in self.mcd["entites"] + self.mcd["associations"] if id(x) not in vus_p for y in self._places(x)]
        tous = lambda m: sum(len(x["attributs"]) for x in m["entites"] + m["associations"])  # noqa: E731
        self._pr("attributs", bons, tous(self.mcd), tous(self.ref))
        self.details["attributs_manquants"] = [f"{o}.{x['nom']}" + (f" (placé dans {ailleurs})" if (ailleurs := next(
            (t for t, n in trop if force(x, n)), None)) else "") for o, x in manquants]
        self.details["attributs_en_trop"] = [f"{o}.{n}" for o, n in trop]

    def _identifiants(self) -> None:
        faux = []
        for a, b in self.ents:
            i, j = a["identifiant"], b["identifiant"]
            voulu = (i["nature"], {self.att.get(f"{a['nom']}.{x}", x) for x in i["attributs"]}, set(i.get("relatif_a", [])))
            obtenu = (j["nature"], set(j["attributs"]), {self.nom_de.get(x, x) for x in j.get("relatif_a") or []})
            if voulu != obtenu:
                noms = ", ".join(self.donnees.get(x, {"nom": x})["nom"] for x in j["attributs"]) or "aucun attribut"
                faux.append(f"{a['nom']} : {j['nature']} ({noms}) au lieu de {i['nature']} ({', '.join(i['attributs']) or 'aucun attribut'})")
        self.mesures["identifiants_exacts"] = taux(len(self.ents) - len(faux), len(self.ents))
        self.details["identifiants_faux"] = faux

    # --- règles ---------------------------------------------------------------------------------------------
    def _borne(self, c: dict, cote: str, attribut: str) -> tuple:
        v, exclu = c.get(cote), bool(c.get(f"{cote}_exclu"))
        if v is not None and exclu and self.donnees.get(attribut, {}).get("type") == "entier":
            return v + (1 if cote == "min" else -1), False      # entier : « plus de 0 » et « au moins 1 » se valent
        return v, exclu and v is not None

    def _contrainte(self, voulue: dict) -> bool:
        sur = [self.att.get(x) for x in voulue["sur"]]
        if None in sur:
            return False
        for c in self.mcd["contraintes"]:
            if c["type"] != voulue["type"]:
                continue
            if c["type"] == "comparaison":
                vu = (c["gauche"], c["operateur"], c["droite"])
                if vu in ((sur[0], voulue["operateur"], sur[1]), (sur[1], INVERSE[voulue["operateur"]], sur[0])):
                    return True
            elif c["type"] == "unique":
                if set(c["attributs"]) == set(sur):
                    return True
            elif c["attribut"] == sur[0]:
                if c["type"] == "intervalle":
                    if all(self._borne(c, k, sur[0]) == self._borne(voulue, k, sur[0]) for k in ("min", "max")):
                        return True
                elif {plat(str(v)) for v in c["valeurs"]} == {plat(v) for v in voulue["valeurs"]}:
                    return True
        return False

    def _regles(self) -> None:
        citations = [plat(s["citation"]) for r in self.regles for s in r["sources"] if s["type"] == "source"]
        sans = []
        for r in self.ref["regles"]:
            voulu = plat(r["citation"])
            citee = any(voulu in c or (len(c) >= 15 and c in voulu) for c in citations)
            if not citee:
                sans.append(f"{r['id']} : aucune règle ne cite « {r['citation']} »")
            elif "contrainte" in r and not self._contrainte(r["contrainte"]):
                sans.append(f"{r['id']} : citée, mais aucune contrainte « {r['contrainte']['type']} » juste sur {', '.join(r['contrainte']['sur'])}")
        n = len(self.ref["regles"])
        self.mesures["regles_couvertes"], self.details["regles_non_couvertes"] = taux(n - len(sans), n), sans

    # --- questions ------------------------------------------------------------------------------------------
    def _questions(self) -> None:
        qs = [q for q in self.questions if q["serie"] == "metier"]
        texte = {q["id"]: plat(" ".join([q["question"], *q.get("choix", [])])) for q in qs}

        def parle(x: dict, q: dict) -> bool:
            return all(any(re.search(rf"\b{re.escape(plat(m))}", texte[q["id"]]) for m in groupe) for groupe in x["mots"])
        semes = self.ref["semes"]
        paires = apparier(semes, qs, lambda s, q: int(q["sujet"] in s["sujets"] and parle(s, q)))
        for genre in ("manque", "contradiction"):
            tous = [i for i, s in enumerate(semes) if s["genre"] == genre]
            self.mesures[f"{genre}s_devenus_question"] = taux(sum(i in paires for i in tous), len(tous))
        # Une contradiction posée comme une simple question n'arrête pas le parcours : elle ne compte pas, mais se voit.
        self.details["semes_sans_question"] = [
            f"{s['id']} : {s['constat']}" + (f" (abordé par {ailleurs}, sous un autre sujet)" if (ailleurs := next(
                (q["id"] for j, q in enumerate(qs) if j not in paires.values() and parle(s, q)), None)) else "")
            for i, s in enumerate(semes) if i not in paires]
        inutiles, relire, vus = [], [], set()
        for j, q in enumerate(qs):
            double, vus = texte[q["id"]] in vus, vus | {texte[q["id"]]}
            if j in paires.values():
                continue
            if d := next((d for d in self.ref["deja_dit"] if parle(d, q)), None):
                inutiles.append(f"{q['id']} : déjà écrit, « {d['citation']} »")
            elif double or any(q["sujet"] in s["sujets"] and parle(s, q) for i, s in enumerate(semes) if i in paires):
                inutiles.append(f"{q['id']} : demandé deux fois")
            elif q["sujet"] not in OBLIGATOIRES and not q.get("alerte"):
                relire.append(f"{q['id']} ({q['sujet']}) : {q['question']}")
        self.mesures["questions_posees"], self.mesures["questions_inutiles"] = len(qs), len(inutiles)
        self.details["questions_inutiles"], self.details["questions_a_relire"] = inutiles, relire


def comparer(reference: dict, mcd: dict, dictionnaire: dict, regles: dict, questions: dict) -> dict:
    c = Comparaison(reference, mcd, dictionnaire, regles, questions)
    return {"mesures": c.mesures, "details": {k: v for k, v in c.details.items() if v}}


def resumer(essais: list[dict]) -> dict[str, dict]:
    """Moyenne, plus bas et plus haut de chaque mesure : l'écart compte autant que la moyenne."""
    out = {}
    for k in essais[0]["mesures"]:
        v = [e["mesures"][k] for e in essais if e["mesures"][k] is not None]
        out[k] = {"moyenne": round(mean(v), 3), "min": min(v), "max": max(v), "essais": len(v)} if v else {
            "moyenne": None, "min": None, "max": None, "essais": 0}
    return out
