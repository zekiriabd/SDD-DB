"""Plan des documents : où vit chaque élément du modèle, d'après les décisions. Sans IA.

`Plan` relève les décisions fausses, une phrase par erreur, puis donne la place de chaque élément. `proposer` dit la
forme que le moteur conseille pour chaque association, avec sa raison ; il ne décide jamais.
"""
from __future__ import annotations

from typing import Any, NamedTuple

from moteur import lectures, mld

SANS_COPIE = ("binaire", "json")
PROFONDEUR_MAX = 2      # niveaux d'imbrication
NUMEROS = ("int_auto", "bigint_auto", "mixte")
COMPOSABLES = ("date", "entier", "grand_entier", "uuid")        # ni « / », ni majuscule ou accent qui changerait la clé
SIGNES = {"date": 10, "entier": 11, "grand_entier": 20, "uuid": 36}        # longueur de chaque valeur une fois écrite dans une clé
NATIFS = ("mongodb", "firestore")       # bases qui créent elles-mêmes un identifiant
FORMES = {"imbriquer": "imbriquer", "referencer": "référencer", "collection": "collection à part"}


class Reference(NamedTuple):
    """Un champ qui garde l'identifiant d'un élément : dans `porteur`, vers la patte `patte` de l'association."""
    rel: str
    patte: int
    porteur: str
    multiple: bool
    obligatoire: bool


class Contenu(NamedTuple):
    """Place d'un élément imbriqué : dans `parent`, par l'association ou la spécialisation `via`."""
    parent: str
    via: str
    patte: int | None       # patte du contenant
    multiple: bool


class Plan:
    def __init__(self, dico: dict, mcd: dict, decisions: dict) -> None:
        self.dico, self.mcd, self.dec = {a["id"]: a for a in dico["donnees"]}, mcd, decisions
        self.ents, self.rels = ({x["id"]: x for x in mcd[k]} for k in ("entites", "associations"))
        self.noms = {x["id"]: x["nom"] for x in mcd["entites"] + mcd["associations"]}
        self.porteurs = {a: x["id"] for x in mcd["entites"] + mcd["associations"] for a in x["attributs"]}
        self.contenus = {i: Contenu(s["parent"], s["id"], None, False) for s in mcd.get("specialisations", []) for i in s["enfants"]}
        self.sous_types = set(self.contenus)
        self.liens: dict[str, dict] = {}        # association -> décision valable
        self.refs: list[Reference] = []
        self.sans_forme: list[str] = []
        self.pb: list[str] = []
        doc, vues = decisions.get("documents") or {}, set()
        for l in doc.get("liens", []):
            r = self.rels.get(l["association"])
            if r is None:
                self.pb.append(f"documents : association inconnue {l['association']}")
            elif r["id"] in vues:
                self.pb.append(f"{self.nom(r)} : deux formes décidées, garde la bonne")
            elif erreur := self._lien(r, l):
                self.pb.append(f"{self.nom(r)} : {erreur}")
            vues.add(l["association"])
        self.sans_forme = [i for i in self.rels if i not in vues]
        if not self.pb:
            self._structure()
        if not self.pb:
            self._copies(doc.get("copies", []))
            self._cles(), self._reste()

    def nom(self, r: dict) -> str:
        return f"{r['id']} {r['nom']}"

    # --- une association ----------------------------------------------------
    def _lien(self, r: dict, l: dict) -> str | None:
        """Ce qui rend la décision impossible, ou None. Range alors l'association."""
        p, forme, pa = r["pattes"], l["forme"], mld.porteur(r["pattes"])
        deux = len(p) == 2
        if "nom" in l and (forme != "imbriquer" or not mld.mots(l["nom"])):
            return "`nom` nomme le champ des éléments imbriqués ; il est ici sans effet" if forme != "imbriquer" else \
                f"le nom « {l['nom']} » ne contient ni lettre ni chiffre"
        if forme == "collection":
            if pa:
                return "l'un des côtés n'a qu'un lien au plus : une référence suffit, une collection à part ne servirait à rien"
            if "dans" in l or "max" in l:
                return "`dans` et `max` sont sans effet pour une collection à part, retire-les"
            self.refs += [Reference(r["id"], n, r["id"], False, True) for n in range(len(p))]
            self.liens[r["id"]] = l
            return None
        if not deux:
            return "une association à trois pattes ou plus devient une collection à part"
        boucle = p[0]["entite"] == p[1]["entite"]
        if forme == "imbriquer" and boucle:
            return "un élément ne se contient pas lui-même : choisis « referencer »" + (" ou « collection »" if not pa else "")
        n = None
        if "dans" in l:
            trouvees = [i for i, x in enumerate(p) if mld.designe(x, l["dans"])]
            attendu = " ou ".join(f"{x.get('role') or x['entite']} ({self.noms[x['entite']]})" for x in p)
            if not trouvees:
                return f"`dans` {l['dans']} n'est pas un côté de cette association ; attendu : {attendu}"
            if len(trouvees) > 1:
                return f"`dans` {l['dans']} désigne les deux côtés, donne le rôle : {attendu}"
            n = trouvees[0]
        if forme == "referencer" and pa:
            ici = next(i for i, x in enumerate(p) if x is pa[0])
            if "dans" in l and n != ici:
                return (f"la référence va dans {self.noms[pa[0]['entite']]}, qui a au plus un {self.noms[pa[1]['entite']]} en face ; "
                        "corrige ou retire `dans`")
            if "max" in l:
                return "`max` est sans effet, cette référence ne désigne qu'un élément"
            self.refs.append(Reference(r["id"], 1 - ici, p[ici]["entite"], False, p[ici]["min"] == 1))
            self.liens[r["id"]] = l
            return None
        if forme == "referencer" and r["attributs"]:
            return "l'association porte des données, qu'une liste de références ne peut pas garder : choisis « imbriquer » ou « collection »"
        if n is None:
            return "précise `dans` : l'entité qui contient"
        contenant, autre = p[n], p[1 - n]
        x, y = self.noms[contenant["entite"]], self.noms[autre["entite"]]
        multiple = contenant["max"] == "n"
        if forme == "imbriquer" and pa:
            if autre["max"] == "n":
                return f"un {y} a plusieurs {x} : il ne peut pas vivre dans un seul"
            if autre["min"] == 0:
                return f"un {y} peut exister sans {x} : il lui faut sa propre collection, référence-le"
        elif forme == "imbriquer" and not r["attributs"]:
            return "l'association ne porte aucune donnée à imbriquer : choisis « referencer », qui garde une liste de références"
        if multiple and "max" not in l:
            return "sans maximum, la liste peut dépasser la taille d'un document : donne un maximum, ou référence"
        if not multiple and "max" in l:
            return f"`max` est sans effet : un {x} n'a qu'un {y}"
        for c in self.mcd["contraintes"]:
            if c["type"] == "maximum" and c["association"] == r["id"] and "si" not in c and self.patte_visee(c) == n and l.get("max", 1) > c["max"]:
                return f"maximum de {l['max']} décidé, mais {c['id']} n'en permet que {c['max']}"
        if forme == "referencer":
            self.refs.append(Reference(r["id"], 1 - n, contenant["entite"], True, contenant["min"] == 1))
        else:
            element = autre["entite"] if pa else r["id"]
            if deja := self.contenus.get(element):
                return f"{y} vit déjà dans {self.noms[deja.parent]} ({deja.via}) : un élément n'a qu'une place"
            self.contenus[element] = Contenu(contenant["entite"], r["id"], n, multiple)
            if not pa:
                self.refs.append(Reference(r["id"], 1 - n, r["id"], False, True))
        self.liens[r["id"]] = l
        return None

    def patte_visee(self, c: dict) -> int | None:
        """Rang de la patte dont une contrainte `maximum` compte les liens."""
        p = self.rels[c["association"]]["pattes"]
        cotes = [x for x in mld.visees(self.rels[c["association"]]) if not c.get("patte") or mld.designe(x, c["patte"])]
        return next((i for i, x in enumerate(p) if x is cotes[0]), None) if len(cotes) == 1 else None

    # --- l'ensemble ---------------------------------------------------------
    def chaine(self, element: str) -> list[Contenu]:
        """Du contenant direct jusqu'à la collection."""
        out: list[Contenu] = []
        while (c := self.contenus.get(element)) and c not in out:
            out.append(c)
            element = c.parent
        return out

    def racine(self, element: str) -> str:
        return ([element] + [c.parent for c in self.chaine(element)])[-1]

    def identite(self, entite: str) -> str:
        """Un sous-type est le même élément que son parent."""
        while entite in self.sous_types:
            entite = self.contenus[entite].parent
        return entite

    def _structure(self) -> None:
        for i, c in self.contenus.items():
            chaine = self.chaine(i)
            if i in self.contenus and self.racine(i) in self.contenus:
                self.pb.append(f"{self.noms[i]} : imbrications en boucle ({', '.join(x.via for x in chaine)}), un élément n'a qu'une place")
                return
            if len(chaine) > PROFONDEUR_MAX:
                self.pb.append(f"{c.via} : {self.noms[i]} serait à {len(chaine)} niveaux de profondeur, {PROFONDEUR_MAX} au plus ; référence l'un d'eux")
            if c.multiple and (autour := next((x for x in chaine[1:] if x.multiple), None)):
                self.pb.append(self._liste_double(c.via, autour))
        for f in self.refs:
            r = self.rels[f.rel]
            cible = self.identite(r["pattes"][f.patte]["entite"])
            if f.multiple and (autour := next((x for x in self.chaine(f.porteur) if x.multiple), None)):
                self.pb.append(self._liste_double(self.nom(r), autour))
            if c := self.contenus.get(cible):
                self.pb.append(f"{self.nom(r)} désigne un {self.noms[cible]}, imbriqué dans {self.noms[c.parent]} : il lui faut sa propre adresse, "
                               f"donc sa propre collection ; référence-le dans {c.via}")

    def _liste_double(self, dedans: str, autour: Contenu) -> str:
        """Référencer la liste du dedans ne suffit pas : elle viserait un élément imbriqué, sans adresse. C'est celle du dehors qui sort."""
        return (f"{dedans} : une liste dans une liste n'est pas prise en charge ; écris « referencer » pour {autour.via} : l'élément sort de {self.noms[autour.parent]}, "
                "il a sa propre collection, et garde sa liste")

    def lignee(self, entite: str) -> list[str]:
        """L'entité et ce dont elle est un sous-type : leurs données sont dans le même document."""
        out = [entite]
        while out[-1] in self.sous_types:
            out.append(self.contenus[out[-1]].parent)
        return out

    def _copies(self, copies: list[dict]) -> None:
        self.copies: list[tuple[dict, Reference]] = []
        vues = set()
        for c in copies:
            a, r = self.dico.get(c["donnee"]), self.rels.get(c["par"])
            ici = f"copie de {c['donnee']}" + (f" ({a['nom']})" if a else "")
            if a is None or c["donnee"] not in self.porteurs:
                self.pb.append(f"{ici} : donnée inconnue, ou placée nulle part dans le modèle")
            elif r is None or c["dans"] not in self.noms:
                self.pb.append(f"{ici} : élément inconnu {c['par'] if r is None else c['dans']}")
            elif a["calculee"] or a["type"] in SANS_COPIE:
                self.pb.append(f"{ici} : une donnée calculée, un fichier ou un contenu JSON ne se recopie pas")
            elif (c["donnee"], c["dans"], c["par"]) in vues:
                self.pb.append(f"{ici} : décidée deux fois dans {self.noms[c['dans']]}")
            else:
                cles = [f for f in self.refs if f.rel == r["id"] and f.porteur == c["dans"]
                        and self.porteurs[c["donnee"]] in self.lignee(r["pattes"][f.patte]["entite"])]
                if len(cles) > 1:
                    self.pb.append(f"{ici} : {r['id']} relie deux fois le même élément, impossible de dire lequel recopier")
                elif not cles:
                    self.pb.append(f"{ici} : {c['donnee']} n'est pas atteinte par {r['id']} depuis {self.noms[c['dans']]}")
                elif cles[0].multiple:
                    self.pb.append(f"{ici} : {r['id']} est une liste de références, elle n'a pas de place pour une copie ; choisis « collection »")
                else:
                    self.copies.append((c, cles[0]))
            vues.add((c["donnee"], c["dans"], c["par"]))

    def _cles(self) -> None:
        cles, moteur = self.dec["cle_primaire"], (self.dec.get("moteur") or {}).get("nom")
        numero = "un numéro automatique n'existe pas dans cette base : choisis « uuid »"
        natif = "« natif » demande une base qui crée ses identifiants (MongoDB, Firestore) : choisis « uuid »"
        if cles["strategie"] in NUMEROS:
            self.pb.append(f"cle_primaire : {numero}")
        elif cles["strategie"] == "natif" and moteur not in NATIFS:
            self.pb.append(f"cle_primaire : {natif}")
        elif cles["strategie"] == "metier":
            self.pb.append("cle_primaire : « metier » se décide entité par entité, dans `exceptions`, quand l'identifiant ne change jamais")
        for i, s in cles["exceptions"].items():
            if i not in self.ents:
                self.pb.append(f"cle_primaire : exception pour une entité inconnue {i}")
                continue
            ici, ident = f"cle_primaire : {i} ({self.noms[i]})", self.ents[i]["identifiant"]
            if i in self.contenus:
                self.pb.append(f"{ici} vit dans {self.noms[self.contenus[i].parent]}, il n'a pas de clé à lui ; retire cette exception")
            elif s in NUMEROS:
                self.pb.append(f"{ici} : {numero}")
            elif s == "natif" and moteur not in NATIFS:
                self.pb.append(f"{ici} : {natif}")
            elif s == "composee" and (dit := self._compose(i, moteur)):
                self.pb.append(f"{ici} : {dit}")
            elif s == "metier" and (ident["nature"] != "metier" or len(ident["attributs"]) != 1):
                self.pb.append(f"{ici} : un seul champ peut servir de clé, et cet identifiant n'est pas une donnée unique du métier")
            elif s == "metier" and (self.dico[ident["attributs"][0]]["type"] in SANS_COPIE or self.dico[ident["attributs"][0]]["calculee"]):
                self.pb.append(f"{ici} : une donnée calculée, un fichier ou un contenu JSON ne sert pas de clé")

    def _compose(self, i: str, moteur: str | None) -> str | None:
        """Pourquoi l'identifiant de cet élément ne peut pas former la clé du document, ou None."""
        ident = self.ents[i]["identifiant"]
        if moteur != "firestore":
            return "une clé composée ne sert qu'avec Firestore, qui n'a pas d'unicité ; choisis « uuid »"
        if ident["nature"] != "relatif" or not ident["attributs"]:
            return "une clé composée demande un identifiant relatif à un autre élément ; choisis « uuid »"
        if autres := [self.dico[a]["nom"] for a in ident["attributs"] if self.dico[a]["type"] not in COMPOSABLES or self.dico[a]["calculee"]]:
            return f"{', '.join(autres)} ne s'écrit pas sans risque dans une clé ; choisis « uuid »"
        if (n := self.longueur_composee(i)) and n * 4 > 1500:
            return f"une clé de {n} caractères peut dépasser les 1 500 octets que Firestore accepte ; choisis « uuid »"
        return None

    def longueur_composee(self, i: str) -> int | None:
        """Caractères d'une clé composée : ses parties et un « _ » entre elles. None si l'une n'a pas de longueur décidée."""
        ident = self.ents[i]["identifiant"]
        n = [*map(self._longueur_cle, ident["relatif_a"]), *(SIGNES.get(self.dico[a]["type"]) for a in ident["attributs"])]
        return None if None in n else sum(n) + len(n) - 1

    def _longueur_cle(self, i: str) -> int | None:
        cles, ident = self.dec["cle_primaire"], self.ents[i]["identifiant"]
        nature = cles["exceptions"].get(i, cles["strategie"])
        if nature == "composee":
            return self.longueur_composee(i)
        a = self.dico[ident["attributs"][0]] if nature == "metier" and ident["attributs"] else {"type": nature}
        return a.get("longueur") if a["type"] == "texte" else SIGNES.get(a["type"])

    def composables(self, moteur: str | None) -> list[str]:
        """Éléments dont l'identifiant fait une bonne clé de document : deux ne peuvent alors pas exister ensemble."""
        return [i for i, e in self.ents.items() if i not in self.contenus and e["identifiant"]["nature"] == "relatif" and self._compose(i, moteur) is None]

    def _reste(self) -> None:
        """Suppressions, champs techniques, et ce qui n'a pas de sens sans tables."""
        # Dans une liste de références, « annuler » retire la référence : possible, alors qu'une table de liens n'a rien à vider.
        listes = {f.rel for f in self.refs if f.multiple}
        voulues = [{**s, "action": "interdire"} if s["action"] == "annuler" and s["association"] in listes else s for s in self.dec["suppressions"]]
        self.pb += mld.defauts_decisions(self.mcd, {**self.dec, "suppressions": voulues, "cle_primaire": {"exceptions": {}}, "colonnes_techniques": None,
                                                    "schema": None})
        for s, voulue in zip(self.dec["suppressions"], voulues):
            if voulue["action"] != "interdire" or s["association"] not in self.liens:
                continue
            r = self.rels[s["association"]]
            dedans = [c for c in self.contenus.values() if c.via == r["id"]]
            contenants = {c.patte for c in dedans} | {1 - f.patte for f in self.refs if f.rel == r["id"] and f.multiple}
            for n in contenants:
                if s.get("patte") is None or mld.designe(r["pattes"][n], s["patte"]):
                    x = self.noms[r["pattes"][n]["entite"]]
                    self.pb.append(f"{self.nom(r)} : supprimer un {x} supprime ce qu'il contient, « {s['action']} » est impossible ici ; décide « cascade » "
                                   "pour ce côté, ou choisis une autre forme" + ("" if s.get("patte") else " ; `patte` dit de quel côté tu parles"))
        for cle, choix in (self.dec.get("colonnes_techniques") or {}).items():
            if choix["tables"] != "toutes":
                self.pb += [f"colonnes_techniques, {cle} : {i} n'a pas sa propre collection" for i in choix["tables"] if i not in self.collections()]
        for k in ("schema", "reprise_existant"):
            if self.dec.get(k):
                self.pb.append(f"{k} : sans objet pour une base NoSQL, retire cette décision")

    def collections(self) -> list[str]:
        """Éléments qui ont leur propre collection."""
        return [i for i in self.ents if i not in self.contenus] + [i for i, l in self.liens.items() if l["forme"] == "collection"]


# --- ce que le moteur propose --------------------------------------------------------
def _parcours(mcd: dict, demandees: list[dict]) -> dict[str, dict[int, list[str]]]:
    """{association: {patte d'où vient une lecture: [lectures]}}."""
    g, out = lectures.Graphe(mcd), {}
    for l in demandees:
        try:
            resolue = lectures.resoudre(g, l)
        except (KeyError, lectures.Probleme):
            continue        # le contrôle du modèle dit ce qui ne va pas
        for pas in (x for liste in resolue.values() for _, chemin in liste for x in chemin if len(x) == 2):
            ids = out.setdefault(pas[0], {}).setdefault(pas[1], [])
            if l["id"] not in ids:
                ids.append(l["id"])
    return out


def _indices(plan: Plan, y: str, x: str, demandees: list[dict], ecrans: list[dict], imbriquer: bool) -> str:
    """Ce qui appuie ou affaiblit l'imbrication de Y dans X."""
    out = []
    concepts = {plan.ents[i].get("concept") for i in (x, y)}
    if None not in concepts and len(concepts) == 2:
        out += [f"créés par le même écran ({e['id']})" for e in ecrans
                if concepts <= {a.get("concept") for a in e["actions"] if a["type"] == "creer"}]
    if imbriquer and (lues := [l["id"] for l in demandees if l["depuis"] == y]):
        out.append(f"{', '.join(lues)} lit les {plan.noms[y]} de tous les {plan.noms[x]}, ce qui plaide contre l'imbrication")
    return "".join(f" ; {i}" for i in out)


def proposer(plan: Plan, demandees: list[dict], ecrans: list[dict]) -> list[dict]:
    """Une proposition par association, avec sa règle et sa raison. `a_donner` : ce que seul l'utilisateur sait."""
    venues = _parcours(plan.mcd, demandees)
    departs: dict[str, list[str]] = {}
    for l in demandees:
        departs.setdefault(l["depuis"], []).append(l["id"])

    def vise(y: str, sauf: str) -> bool:
        """Une autre association garde-t-elle, ou pourrait-elle garder, l'identifiant de Y ?"""
        for r in plan.rels.values():
            pa = mld.porteur(r["pattes"])
            if r["id"] != sauf and y in ([pa[1]["entite"]] if pa else [x["entite"] for x in r["pattes"]]):
                return True
        return False

    def vie_propre(y: str, x: str, r: dict, mini: int) -> str:
        """Pourquoi Y ne vit pas dans X : ce que disent le modèle et les lectures."""
        ny, ident = plan.noms[y], plan.ents[y]["identifiant"]
        causes = [f"un {ny} est aussi un {plan.noms[plan.contenus[y].parent]}, et vit déjà dans son document"] if y in plan.sous_types else []
        causes += [f"un {ny} peut exister sans {plan.noms[x]}"] if not mini else []
        causes += [f"un autre lien désigne les {ny}"] if vise(y, r["id"]) else []
        causes += [f"un {ny} a son propre identifiant"] if ident["nature"] == "metier" else []
        causes += [f"{', '.join(departs[y])} part des {ny}"] if y in departs else []
        return " ; ".join(causes) or f"l'identifiant d'un {ny} dépend d'un autre élément"

    out = []
    for r in plan.rels.values():
        p, pa, forme = r["pattes"], mld.porteur(r["pattes"]), {}
        venus = venues.get(r["id"], {})
        if len(p) > 2:
            regle, forme, raison = "P7", {"forme": "collection"}, f"elle relie {len(p)} éléments"
        elif p[0]["entite"] == p[1]["entite"]:
            regle, raison = "P8", "un élément ne se contient pas lui-même"
            if pa:
                forme = {"forme": "referencer"}
            elif r["attributs"] or len(venus) != 1:
                forme = {"forme": "collection"}
                raison += ", et " + ("l'association porte des données" if r["attributs"] else "les lectures ne partent pas d'un seul côté")
            else:
                forme = {"forme": "referencer", "dans": p[min(venus)].get("role") or p[min(venus)]["entite"]}
        elif pa:
            y, x = pa[0]["entite"], pa[1]["entite"]
            ny, nx, ident = plan.noms[y], plan.noms[x], plan.ents[y]["identifiant"]
            libre = pa[0]["min"] == 1 and y not in plan.sous_types and not vise(y, r["id"])
            lues = venus.get(next(n for n, z in enumerate(p) if z is pa[1]), [])
            # Une lecture isolée ne sépare pas ce que plusieurs autres lisent ensemble.
            seul = libre and ident["nature"] == "technique" and (y not in departs or len(lues) > 2 * len(departs[y]))
            lu = f"{', '.join(lues)} lit les {ny} avec leur {nx}, " if lues else ""
            if pa[1]["max"] == "1":
                regle, bon, combien = "P4", seul, "au plus un"
            elif libre and ident["nature"] == "relatif" and x in (ident.get("relatif_a") or []):
                regle, bon, combien = "P1", True, ""
            else:
                regle, bon, combien = "P2" if seul else "P3", seul, "plusieurs"
            raison = f"un {ny} n'existe pas sans son {nx}" if regle == "P1" else (
                f"{lu}{'c’est plus souvent que seuls' if y in departs else f'aucune lecture ne part des {ny}'}, et rien d'autre ne les désigne" if bon else f"un {nx} a {combien} {ny}, et {vie_propre(y, x, r, pa[0]['min'])}")
            forme = {"forme": "imbriquer", "dans": x} if bon else {"forme": "referencer"}
            raison += _indices(plan, y, x, demandees, ecrans, bon)
        elif r["attributs"]:
            regle = "P5"
            bons = [n for n in (0, 1) if (p[n]["min"] == 1 or n in venus) and 1 - n not in venus and r["id"] not in departs]
            if len(bons) == 1:
                x = p[bons[0]]["entite"]
                forme, raison = {"forme": "imbriquer", "dans": x}, (
                    f"{', '.join(venus[bons[0]])} part des {plan.noms[x]}" if bons[0] in venus else f"un {plan.noms[x]} a toujours au moins un lien") + ", et aucune lecture ne vient de l'autre côté"
            else:
                forme, raison = {"forme": "collection"}, "elle porte des données, et aucun des deux côtés ne s'impose pour les contenir"
        else:
            regle = "P6"
            if len(venus) == 1:
                n = min(venus)
                forme = {"forme": "referencer", "dans": p[n]["entite"]}
                raison = f"{', '.join(venus[n])} va des {plan.noms[p[n]['entite']]} aux {plan.noms[p[1 - n]['entite']]}, jamais l'inverse"
            else:
                forme, raison = {"forme": "collection"}, f"les lectures partent {'des deux côtés' if venus else 'd’aucun côté'}"
        out.append({"association": r["id"], "nom": r["nom"], "regle": regle, **forme, "raison": raison, "a_donner": []})
    _accorder(plan, out, venues)
    for x in out:
        p = plan.rels[x["association"]]["pattes"]
        if not _liste(p, x):
            continue
        x["a_donner"] = ["max"]
        for c in plan.mcd["contraintes"]:
            if c["type"] == "maximum" and c["association"] == x["association"] and "si" not in c:
                n = plan.patte_visee(c)
                if n is not None and mld.designe(p[n], x["dans"]):
                    x |= {"max": min(c["max"], x.get("max", c["max"])), "a_donner": [], "raison": f"{x['raison']} ; {c['id']} donne le maximum"}
    return out


def en_decision(x: dict, pattes: list[dict]) -> dict:
    """Une proposition, écrite comme une décision ; 1 tient la place du maximum que l'utilisateur donnera."""
    return {k: x[k] for k in ("association", "forme", "dans", "max") if k in x} | ({"max": x.get("max", 1)} if _liste(pattes, x) else {})


def _accorder(plan: Plan, conseils: list[dict], venues: dict[str, dict[int, list[str]]]) -> None:
    """Les propositions tiennent ensemble, et avec ce qui est décidé : celle qui ne le peut pas prend la forme la plus simple."""
    def essai(liens: dict[str, dict]) -> list[str]:
        return Plan({"donnees": list(plan.dico.values())}, plan.mcd, {**plan.dec, "documents": {"liens": list(liens.values())}}).pb

    def pattes(i: str) -> list[dict]:
        return plan.rels[i]["pattes"]

    simples = {i: {"association": i, "forme": "referencer" if mld.porteur(r["pattes"]) else "collection"} for i, r in plan.rels.items()}
    retenus = simples | plan.liens
    # L'identifiant d'abord, puis le lien que le plus de lectures suivent.
    for x in sorted(conseils, key=lambda x: (x["regle"] != "P1", -sum(map(len, venues.get(x["association"], {}).values())))):
        i = x["association"]
        voulus = {**retenus, i: en_decision(x, pattes(i))}
        if voulus[i] != simples[i] and (neuves := [e for e in essai(voulus) if e not in essai({**retenus, i: simples[i]})]):
            contenant = next((v for v in voulus.values() if v["forme"] == "imbriquer" and v["association"] != i and mld.porteur(pattes(i))
                              and mld.porteur(pattes(v["association"])) and mld.porteur(pattes(i))[0]["entite"] == mld.porteur(pattes(v["association"]))[0]["entite"]), None)
            y = plan.noms[mld.porteur(pattes(i))[0]["entite"]] if contenant else ""
            x.pop("dans", None)
            x |= {"forme": simples[i]["forme"], "raison": f"un {y} vit déjà dans son {plan.noms.get(contenant['dans'], contenant['dans'])} ({contenant['association']}), "
                  "et n'a qu'une place" if contenant else f"l'autre forme ne va pas avec le reste du plan ({neuves[0]})"}
        elif i not in plan.liens:
            retenus = voulus


def _liste(pattes: list[dict], forme: dict[str, Any]) -> bool:
    return "dans" in forme and next(x for x in pattes if mld.designe(x, forme["dans"]))["max"] == "n"


def en_clair(plan: Plan, x: dict) -> str:
    """Une proposition, en une phrase."""
    r = plan.rels[x["association"]]
    ou = ""
    if "dans" in x:
        ou = f" dans {x['dans'] if x['dans'] not in plan.noms else plan.noms[x['dans']]}"
    return f"{plan.nom(r)} : imbriquer, référencer ou collection à part ? Proposition ({x['regle']}) : {FORMES[x['forme']]}{ou}, parce que {x['raison']}" + (
        " ; demande le nombre maximum d'éléments" if x["a_donner"] else "")
