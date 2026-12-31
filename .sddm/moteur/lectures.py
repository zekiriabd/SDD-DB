"""Cas de lecture : chaque donnée demandée est reliée aux autres par un chemin d'associations, et un seul. Sans IA.

Le modèle est vu comme un graphe : entités et associations en sont les nœuds, les pattes en sont les traits.
Un chemin est une suite de pas : (association, patte d'entrée), puis (association, patte d'entrée, patte de sortie).
Entre un sous-type et son parent, un seul pas : (spécialisation, entité quittée, entité atteinte).
Quand plusieurs chemins existent, chaque donnée, filtre et tri écrit le sien : rien n'est repris d'une donnée à l'autre.
La traduction en SQL et l'essai sur une base sont dans `lectures_sql.py`.
"""
from __future__ import annotations

from collections.abc import Iterator
from itertools import islice
from pathlib import Path

from moteur import mld
from moteur.coherence import defaut_invalide
from moteur.commun import charger

Chemin = tuple[tuple, ...]
MONTRES = 5             # chemins cités quand il y en a plusieurs
TEXTE_MAX = 4000        # au-delà, Oracle ne sait ni comparer ni trier un texte
ORDRE = ("<", "<=", ">", ">=")
# Comparer deux données. Des noms à part : aucun index ne sert ces filtres, à la différence de « < » avec une valeur.
ENTRE_DONNEES = {"plus_petit_que": "<", "au_plus": "<=", "egal_a": "=", "au_moins": ">=", "plus_grand_que": ">"}
FAMILLES_COMPARABLES = {"entier": "nombre", "grand_entier": "nombre", "decimal": "nombre",
                        **{t: t for t in ("flottant", "date", "date_heure", "date_heure_fuseau", "heure")}}
SENS = {"croissant": "croissant", "decroissant": "décroissant"}


class Probleme(ValueError):
    """Lecture impossible, avec l'explication à montrer."""


class Graphe:
    def __init__(self, mcd: dict) -> None:
        self.ents = {e["id"]: e for e in mcd["entites"]}
        self.rels = {r["id"]: r for r in mcd["associations"]}
        self.spes = mcd.get("specialisations", [])
        self.noms = {i: x["nom"] for i, x in {**self.ents, **self.rels}.items()}
        self.porteur = {a: x["id"] for x in mcd["entites"] + mcd["associations"] for a in x["attributs"]}

    def pas(self, ici: str, chemin: Chemin) -> Iterator[tuple[tuple, str]]:
        """(pas, élément atteint) pour chaque trait qui part d'un élément."""
        if ici in self.rels:
            entree = chemin[-1][1] if chemin else None
            for j, p in enumerate(self.rels[ici]["pattes"]):
                if j != entree:
                    yield (ici, entree, j), p["entite"]
            return
        for r in self.rels.values():
            for i, p in enumerate(r["pattes"]):
                if p["entite"] == ici:
                    yield (r["id"], i), r["id"]
        for s in self.spes:
            autres = [*(s["enfants"] if s["parent"] == ici else []), *([s["parent"]] if ici in s["enfants"] else [])]
            for x in autres:
                yield (s["id"], ici, x), x

    def _atteint(self, ici: str, cible: str, vus: set[str]) -> bool:
        reste, faits = [ici], set(vus)
        while reste:
            x = reste.pop()
            if x == cible:
                return True
            faits.add(x)
            reste += [y for _, y in self.pas(x, ()) if y not in faits]
        return False

    def chemins(self, ici: str, cible: str, chemin: Chemin = (), vus: frozenset[str] = frozenset()) -> Iterator[Chemin]:
        """Chemins qui ne repassent jamais par le même élément. Une branche sans issue n'est pas explorée."""
        if ici == cible:
            yield chemin
            return
        vus = vus | {ici}
        for pas, suivant in self.pas(ici, chemin):
            if suivant not in vus and self._atteint(suivant, cible, set(vus)):
                yield from self.chemins(suivant, cible, (*chemin, pas), vus)

    def directs(self, ici: str, cible: str) -> list[Chemin]:
        """Chemins d'une seule association : ou l'élément lui-même, ou l'association qui porte la donnée."""
        if ici == cible:
            return [()]
        out: list[Chemin] = []
        for pas, x in self.pas(ici, ()):
            if x == cible:
                out.append((pas,))
            elif x in self.rels and ici not in self.rels:
                out += [(pas, q) for q, y in self.pas(x, (pas,)) if y == cible]
        return out

    def suivre(self, depart: str, etapes: list[dict], cible: str) -> list[Chemin]:
        """Chemins qui passent par les associations et les liens de sous-type cités, dans l'ordre. Ici, repasser par un
        élément est permis."""
        etats: list[tuple[str, Chemin]] = [(depart, ())]
        for n, e in enumerate(etapes):
            suite = []
            for ici, chemin in etats:
                if e["association"].startswith("SPE-"):
                    suite += [(y, (*chemin, pas)) for pas, y in self.pas(ici, chemin) if pas[0] == e["association"]
                              and e.get("de") in (None, ici, self.noms[ici]) and e.get("vers") in (None, y, self.noms[y])]
                    continue
                entrees = [(ici, chemin)] if ici == e["association"] else [
                    (x, (*chemin, pas)) for pas, x in self.pas(ici, chemin)
                    if x == e["association"] and (not e.get("de") or mld.designe(self.rels[x]["pattes"][pas[1]], e["de"]))]
                for x, c in entrees:
                    if n == len(etapes) - 1 and x == cible and not e.get("vers"):
                        suite.append((x, c))
                        continue
                    suite += [(y, (*c, pas)) for pas, y in self.pas(x, c) if x in self.rels
                              and (not e.get("vers") or mld.designe(self.rels[x]["pattes"][pas[2]], e["vers"]))]
            etats = suite
        return [c for x, c in etats if x == cible]

    def multiple(self, pas: tuple) -> bool:
        """Vrai si un même élément peut avoir plusieurs lignes en face : la lecture le répète alors."""
        return len(pas) == 2 and self.rels[pas[0]]["pattes"][pas[1]]["max"] == "n"

    def decrire(self, depart: str, chemin: Chemin) -> str:
        morceaux = [self.noms[depart]]
        for pas in chemin:
            if pas[0] not in self.rels:
                monte = any(s["id"] == pas[0] and s["parent"] == pas[2] for s in self.spes)
                morceaux.append(f"{self.noms[pas[2]]} ({pas[0]}, {'type général' if monte else 'sous-type'})")
                continue
            pattes = self.rels[pas[0]]["pattes"]
            if len(pas) == 2:
                role = pattes[pas[1]].get("role")
                morceaux.append(f"{pas[0]} {self.noms[pas[0]]}" + (f" (en tant que {role})" if role else ""))
            else:
                p = pattes[pas[2]]
                morceaux.append(self.noms[p["entite"]] + (f" ({p['role']})" if p.get("role") else ""))
        return " → ".join(morceaux)


def resoudre(g: Graphe, l: dict) -> dict[str, list[tuple[dict, Chemin]]]:
    """{"donnees" | "filtre" | "tri": [(demande, chemin)]}. Lève un seul `Probleme`, avec tous les chemins absents ou ambigus."""
    out, pb = {}, []
    for k, liste in _demandes(l).items():
        out[k] = []
        for x in liste:
            try:
                out[k].append((x, _chemin(g, l, x)))
            except Probleme as exc:
                pb += exc.args
    if pb:
        raise Probleme(*dict.fromkeys(pb))
    return out


def _demandes(l: dict) -> dict[str, list[dict]]:
    return {"donnees": [{"donnee": x} if isinstance(x, str) else x for x in l["donnees"]],
            "filtre": l.get("filtre", []), "tri": l.get("tri", [])}


def _chemin(g: Graphe, l: dict, x: dict) -> Chemin:
    cible = g.porteur[x["donnee"]]
    if x.get("chemin"):
        trouves = list(dict.fromkeys(g.suivre(l["depuis"], x["chemin"], cible)))
        if not trouves:
            raise Probleme(f"{x['donnee']} : le chemin donné ne mène pas de {g.noms[l['depuis']]} à {g.noms[cible]}")
        return _seul(g, l, x, trouves)
    directs = g.directs(l["depuis"], cible)
    if len(directs) == 1:       # un seul lien direct : c'est lui, et `en_clair` montre ce choix
        return directs[0]
    trouves = list(islice(g.chemins(l["depuis"], cible), 50))
    if not trouves:
        raise Probleme(f"aucune association ne relie {g.noms[l['depuis']]} à {g.noms[cible]}, qui porte {x['donnee']} : "
                       "il manque un lien dans le modèle, ou la donnée n'est pas au bon endroit")
    return _seul(g, l, x, trouves)


def _seul(g: Graphe, l: dict, x: dict, trouves: list[Chemin]) -> Chemin:
    if len(trouves) > 1:
        trouves = sorted(trouves, key=len)
        raise Probleme(f"{x['donnee']} : plusieurs chemins possibles, écris `chemin` sur cette donnée : "
                       + " ; ".join(g.decrire(l["depuis"], c) for c in trouves[:MONTRES])
                       + (" ; …" if len(trouves) > MONTRES else ""))
    return trouves[0]


def prefixes(chemin: Chemin) -> list[Chemin]:
    return [chemin[:n] for n in range(1, len(chemin) + 1)]


def affichees(resolue: dict) -> set[Chemin]:
    """Points de passage des données montrées et du tri."""
    return {p for k in ("donnees", "tri") for _, c in resolue[k] for p in prefixes(c)}


def coupure(g: Graphe, chemin: Chemin, montres: set[Chemin]) -> int | None:
    """Rang du premier lien multiple qui ne sert qu'à filtrer : « ayant au moins un… », sans répéter les lignes."""
    return next((n for n, p in enumerate(prefixes(chemin)) if g.multiple(p[-1]) and p not in montres), None)


# --- contrôle ---------------------------------------------------------------------
def controler(lectures: list[dict], mcd: dict, dico: dict, ecrans: set[str], sources: set[str], documents: bool = False) -> list[str]:
    """`documents` : un document rend ses listes sans rien croiser, deux listes indépendantes y sont ordinaires."""
    g, donnees = Graphe(mcd), {a["id"]: a for a in dico["donnees"]}
    return [f"{l['id']} : {x}" for l in lectures for x in _lecture(g, l, mcd, donnees, ecrans, sources, documents)]


def _lecture(g: Graphe, l: dict, mcd: dict, donnees: dict[str, dict], ecrans: set[str], sources: set[str],
             documents: bool = False) -> list[str]:
    pb = [f"écran inconnu {l['ecran']}"] if l.get("ecran") and l["ecran"] not in ecrans else []
    pb += [f"source inconnue {l['source']}"] if l.get("source") and l["source"] not in sources else []
    if l["depuis"] not in g.noms:
        pb.append(f"`depuis` désigne un élément inconnu {l['depuis']}")
    elif l["depuis"] in g.rels and mld.porteur(g.rels[l["depuis"]]["pattes"]):
        pb.append(f"{l['depuis']} {g.noms[l['depuis']]} ne devient pas une table : pars de l'une des entités qu'elle relie")
    for a in dict.fromkeys(x[k] for liste in _demandes(l).values() for x in liste for k in ("donnee", "autre") if k in x):
        if a not in donnees:
            pb.append(f"donnée inconnue {a}")
        elif donnees[a]["calculee"] and a not in g.porteur:
            pb.append(f"{a} ({donnees[a]['nom']}) est calculée, donc non stockée : demande les données qui servent à la calculer")
        elif a not in g.porteur:
            pb.append(f"{a} ({donnees[a]['nom']}) n'est placée nulle part dans le modèle")
    if pb:
        return pb
    try:
        r = resoudre(g, l)
    except Probleme as exc:
        return list(exc.args)
    return _repetitions(g, l, r, documents) + _tri(g, r, donnees) + _filtre(g, r, mcd, donnees) + _attendu(l, r, donnees)


def _repetitions(g: Graphe, l: dict, r: dict, documents: bool = False) -> list[str]:
    """Deux liens multiples indépendants se croisent : chaque ligne de l'un serait répétée pour chaque ligne de l'autre."""
    vues = [(x["donnee"], c) for x, c in r["donnees"]]
    pb = [f"{a} est demandée deux fois par le même chemin" for a in dict.fromkeys(a for a, _ in vues)
          if len({c for b, c in vues if b == a}) < sum(b == a for b, _ in vues)]
    if documents:
        return pb
    multiples = sorted({p for _, c in r["donnees"] for p in prefixes(c) if g.multiple(p[-1])}, key=lambda p: (len(p), str(p)))
    for n, a in enumerate(multiples):
        if b := next((b for b in multiples[n + 1:] if b[:len(a)] != a), None):
            pb.append(f"deux listes indépendantes se croiseraient et répéteraient les lignes : {g.decrire(l['depuis'], a)}, et "
                      f"{g.decrire(l['depuis'], b)} ; fais-en deux lectures")
            break
    return pb


def _comparable(a: dict) -> str | None:
    if a["type"] == "binaire":
        return "un fichier ne se compare pas"
    if a["type"] == "json":
        return "un contenu JSON ne se compare pas de la même façon dans toutes les bases"
    if a["type"] == "texte" and (a.get("longueur") or 0) > TEXTE_MAX:
        return f"un texte de plus de {TEXTE_MAX} caractères ne se compare pas dans toutes les bases"
    return None


def _tri(g: Graphe, r: dict, donnees: dict[str, dict]) -> list[str]:
    pb, vus = [], set()
    montres = {p for _, c in r["donnees"] for p in prefixes(c)}
    for x, c in r["tri"]:
        ici = f"tri sur {x['donnee']} ({donnees[x['donnee']]['nom']})"
        if (x["donnee"], c) in vus:
            pb.append(f"{ici} : demandé deux fois")
        vus.add((x["donnee"], c))
        if non := _comparable(donnees[x["donnee"]]):
            pb.append(f"{ici} : {non}")
        if coupure(g, c, montres) is not None:
            pb.append(f"{ici} : plusieurs valeurs possibles par ligne, affiche cette donnée ou trie sur une autre")
    return pb


def _filtre(g: Graphe, r: dict, mcd: dict, donnees: dict[str, dict]) -> list[str]:
    pb, montres = [], affichees(r)
    for f, c in r["filtre"]:
        a, op = donnees[f["donnee"]], f["operateur"]
        ici = f"filtre sur {a['id']} ({a['nom']})"
        if op in ENTRE_DONNEES:
            pb += [f"{ici} : {x}" for x in _deux_donnees(g, a, donnees[f["autre"]])]
            continue
        if op not in ("vide", "non_vide"):
            if non := _comparable(a):
                pb.append(f"{ici} : {non}")
                continue
            if op in ORDRE and a["type"] in ("booleen", "uuid"):
                pb.append(f"{ici} : « {op} » n'a pas de sens pour une donnée de type {a['type']}")
        listes = [a["valeurs"]] if a.get("valeurs") else []
        listes += [k["valeurs"] for k in mcd["contraintes"] if k["type"] == "valeurs" and k["attribut"] == a["id"]]
        listes += [[*k["initiales"], *(e for t in k["transitions"] for e in t)] for k in mcd["contraintes"]
                   if k["type"] == "transitions" and k["attribut"] == a["id"]]
        for v in valeurs_de(f):
            if v == "":
                pb.append(f"{ici} : une valeur vide se cherche avec l'opérateur « vide »")
            elif x := defaut_invalide({**a, "defaut": v}):
                pb.append(f"{ici} : {x}")
            elif op not in ORDRE and any(str(v) not in map(str, l) for l in listes):
                pb.append(f"{ici} : « {v} » n'est pas une valeur possible, la lecture ne rendrait jamais rien d'utile")
        if op in ("<>", "vide") and coupure(g, c, montres) is not None:
            pb.append(f"{ici} : « {op} » est ambigu quand il y a plusieurs éléments liés (aucun, ou l'un d'eux ?) ; "
                      "affiche cette donnée, ou pars de l'élément qui la porte")
    return pb


def _deux_donnees(g: Graphe, a: dict, b: dict) -> list[str]:
    """Deux données de la même ligne, d'un type que toutes les bases comparent pareil."""
    if a["id"] == b["id"]:
        return ["une donnée ne se compare pas à elle-même"]
    if g.porteur[a["id"]] != g.porteur[b["id"]]:
        return [f"{b['id']} ({b['nom']}) est dans {g.noms[g.porteur[b['id']]]} : seules deux données du même élément se comparent"]
    x, y = (FAMILLES_COMPARABLES.get(d["type"]) for d in (a, b))
    return [] if x and x == y else [f"une donnée de type {a['type']} ne se compare pas à {b['id']} ({b['nom']}), de type {b['type']} : "
                                    "deux entiers ou décimaux, sinon deux données du même type (flottant, date, date et heure, heure)"]


def valeurs_de(f: dict) -> list:
    return f["valeurs"] if "valeurs" in f else [f["valeur"]] if "valeur" in f else []


def _attendu(l: dict, r: dict, donnees: dict[str, dict]) -> list[str]:
    pb, cols = [], [donnees[x["donnee"]] for x, _ in r["donnees"]]
    if "attendu" in l and any(a["type"] in ("binaire", "json") for a in cols):
        return ["un fichier ou un contenu JSON ne se compare pas : retire-le des données, ou retire `attendu`"]
    for n, ligne in enumerate(l.get("attendu", []), 1):
        if len(ligne) != len(cols):
            pb.append(f"attendu, ligne {n} : {len(cols)} valeurs attendues, dans l'ordre de `donnees`, {len(ligne)} données")
            continue
        pb += [f"attendu, ligne {n}, {a['nom']} : {x}" for a, v in zip(cols, ligne) if (x := defaut_invalide({**a, "defaut": v}))]
    return pb


# --- écrans sans lecture ------------------------------------------------------------
def ecrans_sans_lecture(ecrans: list[dict], lectures: list[dict], dico: dict) -> list[str]:
    """Écrans qui lisent des données que rien ne prouve lisibles. Un avertissement, jamais un blocage."""
    noms, out = {a["id"]: a["nom"] for a in dico["donnees"]}, []
    for e in ecrans:
        siennes, actions = [l for l in lectures if l.get("ecran") == e["id"]], {a["type"] for a in e["actions"]} - {"aucune"}
        # Une fiche à consulter et à modifier montre aussi ses champs de saisie, déjà remplis.
        montres = [c["destination"]["ref"] for c in e["champs"] if c["destination"]["type"] == "donnee" and c["controle"] != "recherche" and (
            c["lecture_seule"] or c["controle"] in ("affichage", "tableau") or {"lire", "modifier"} <= actions)]
        if not siennes:
            if "lire" in actions or (montres and actions and actions != {"creer"}):
                out.append(f"{e['id']} ({e['titre']}) lit des données, mais aucune lecture ne prouve qu'il peut être alimenté")
            continue
        lues = {x if isinstance(x, str) else x["donnee"] for l in siennes for x in l["donnees"]}
        manque = [a for a in montres if a not in lues]
        if manque:
            out.append(f"{e['id']} ({e['titre']}) affiche des données qu'aucune de ses lectures ne demande : "
                       + ", ".join(f"{a} {noms.get(a, '')}".strip() for a in dict.fromkeys(manque)))
    return out


def avertissements(projet: Path) -> list[str]:
    """Pour le pilote, une fois le modèle écrit. Des fichiers encore à corriger ne donnent rien : le contrôle les signale."""
    from moteur import controles      # il appelle lui-même ce module
    f = {n: charger(projet, n) for n in ("dictionnaire", "ecrans", "mcd", "exemples")}
    if any(f[n] is None or controles.schema(n, f[n]) for n in f):
        return []
    return ecrans_sans_lecture(f["ecrans"]["ecrans"], f["exemples"].get("lectures", []), f["dictionnaire"])


# --- en clair --------------------------------------------------------------------
def en_clair(l: dict, dico: dict, mcd: dict) -> dict[str, str]:
    """Ce que demande une lecture, en mots : pour l'utilisateur, le rapport et le dossier."""
    noms, g = {a["id"]: a["nom"] for a in dico["donnees"]}, Graphe(mcd)
    r = resoudre(g, l)
    mots = {"=": "vaut", "<>": "est différent de", "parmi": "est parmi", "vide": "est vide", "non_vide": "est rempli",
            "<": "est inférieur à", "<=": "est au plus", ">": "est supérieur à", ">=": "est au moins"}
    mots |= {"plus_petit_que": "est plus petit que", "au_plus": "est au plus égal à", "egal_a": "est égal à", "au_moins": "est au moins égal à",
             "plus_grand_que": "est plus grand que"}
    montres = affichees(r)

    filtres: list[str] = []
    groupes: dict[Chemin, list[str]] = {}
    for f, c in r["filtre"]:
        droite = noms[f["autre"]] if "autre" in f else ", ".join(f"« {v} »" for v in valeurs_de(f))
        texte = " ".join([noms[f["donnee"]], mots[f["operateur"]], droite]).strip()
        n = coupure(g, c, montres)
        (filtres if n is None else groupes.setdefault(c[:n + 1], [])).append(texte)
    filtres += [f"au moins un lien {g.noms[c[-1][0]]} où {' et '.join(l_)}" for c, l_ in groupes.items()]
    # Dès qu'il y avait un choix, le chemin se lit donnée par donnée : c'est lui que l'utilisateur valide.
    chemins, vus = [], {(x["donnee"], c) for liste in r.values() for x, c in liste}
    for genre, mot in (("donnees", ""), ("filtre", "filtre sur "), ("tri", "tri sur ")):
        for x, c in r[genre]:
            if _choisi(g, l["depuis"], x, c, vus):
                chemins.append(f"{mot}{noms[x['donnee']]} : {g.decrire(l['depuis'], c)}" + ("" if c else " (élément de départ)"))
            elif c:
                chemins.append(g.decrire(l["depuis"], c))
    return {"depuis": g.noms[l["depuis"]], "donnees": ", ".join(noms[x["donnee"]] for x, _ in r["donnees"]),
            "filtre": " et ".join(filtres) or "aucun",
            "tri": ", puis ".join(f"{noms[x['donnee']]} {SENS[x['sens']]}" for x, _ in r["tri"]) or "aucun",
            "chemin": " ; ".join(dict.fromkeys(chemins)) or "direct"}


def _choisi(g: Graphe, depart: str, x: dict, c: Chemin, vus: set[tuple[str, Chemin]]) -> bool:
    """Un autre chemin était possible : écrit, pris ailleurs dans la lecture, ou ouvert par un élément lié à lui-même."""
    cible = g.porteur[x["donnee"]]
    return bool(x.get("chemin")) or bool(c) and len(list(islice(g.chemins(depart, cible), 2))) > 1 or any(g.porteur[a] == cible and autre != c for a, autre in vus) or any(
        sum(p["entite"] == cible for p in r["pattes"]) > 1 for r in g.rels.values())
