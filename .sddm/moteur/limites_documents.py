"""Limites documentées de chaque base qu'un plan de documents peut dépasser. Ce qu'on sait dépassé est refusé, ce qui en dépend est signalé.

Pages relues le 29/12/2026. Une limite que la documentation n'écrit pas n'est pas inventée : elle est dite comme telle.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from moteur.documents import Constructeur

LIMITES: dict[str, dict[str, int]] = {
    # https://www.mongodb.com/docs/manual/reference/limits/ : 16 Mio par document, 64 index par collection, 32 champs par index composé.
    # https://www.mongodb.com/docs/manual/reference/bson-types/ : decimal128, 34 chiffres.
    "mongodb": {"document": 16 * 1024 * 1024, "index": 64, "champs_index": 32, "chiffres": 34},
    # https://firebase.google.com/docs/firestore/quotas : document, identifiant, 100 champs par index composite, 200 index composites sans
    # facturation et 1 000 avec, 40 000 entrées d'index par document, 7,5 Kio par entrée, valeur indexée coupée à 1 500 octets.
    "firestore": {"document": 1024 * 1024, "cle": 1500, "champs_index": 100, "composites": 200, "composites_max": 1000, "entrees": 40_000,
                  "entree": 7680, "indexe": 1500},
    # https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Constraints.html : 400 Ko, partition 2 048 octets, tri 1 024, noms de 3
    # caractères au moins. https://docs.aws.amazon.com/general/latest/gr/ddb.html : 20 index globaux par table, quota que AWS peut relever.
    # .../developerguide/GSI.DesignPattern.MultiAttributeKeys.html : jusqu'à 4 champs de partition et 4 de tri par index global.
    "dynamodb": {"document": 400 * 1024, "index": 20, "cle": 2048, "champs_index": 8, "champs_tri": 4, "cle_tri": 1024, "nom_min": 3}}
OCTETS_CARACTERE = 4    # pire cas en UTF-8
# Pourquoi une unicité reste à l'application avec MongoDB, tant que le traducteur ne dit pas le contraire dans GARANTIES.
UNICITES = {
    # https://www.mongodb.com/docs/manual/core/index-partial/ admet l'égalité, sans parler de null. À essayer sur une vraie base.
    "unique_si_vide": "un index partiel sur « champ vide » semble possible, mais n'a pas été essayé sur une vraie base",
    "unique_si_liste": "la condition d'un index partiel porte sur le document entier, pas sur un élément de la liste",
    # https://www.mongodb.com/docs/manual/core/index-unique/ : un champ absent compte comme null.
    "unique_absents_liste": "dans une liste, un index unique prend un champ absent pour une valeur, et refuserait deux éléments sans elle"}


def nombre(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def partition(moteur: str, n: int) -> int:
    """Combien des premiers champs d'un index doivent tous être cherchés par égalité. Un seul, tant que les suivants tiennent dans le tri."""
    return max(1, n - LIMITES["dynamodb"].get("champs_tri", 4)) if moteur == "dynamodb" else 1


def verifier(c: "Constructeur") -> None:
    if f := {"mongodb": _mongodb, "firestore": _firestore, "dynamodb": _dynamodb}.get(c.moteur):
        f(c)


def _types(c: "Constructeur", col: dict) -> dict[str, dict]:
    from moteur.documents import parcourir
    return {"id": c.types_cles[col["origine"]], **{p: x["type"] for p, x in parcourir(col["champs"]) if "type" in x}}


def _chemins(col: dict) -> list[str]:
    from moteur.documents import parcourir
    return [p for p, _ in parcourir(col["champs"])]


def _mongodb(c: "Constructeur") -> None:
    limites = LIMITES["mongodb"]
    for col in c.collections.values():
        for u in col["uniques"]:
            if len(u["champs"]) > limites["champs_index"]:
                raise ValueError(f"{u['nom']} : unicité sur {len(u['champs'])} champs, un index MongoDB en accepte {limites['champs_index']} ; "
                                 "garde ceux qui suffisent à distinguer deux documents")
            # https://www.mongodb.com/docs/manual/core/indexes/index-types/index-multikey/ : une seule liste par index composé.
            if len(listes := sorted({x for p in u["champs"] if (x := c.liste_de(col, p))})) > 1:
                raise ValueError(f"{u['nom']} : unicité sur deux listes ({', '.join(listes)}), un index MongoDB n'en suit qu'une ; donne à l'une "
                                 "des associations la forme `collection`, ou à la règle la destination `application`")
        for chemin in _chemins(col):
            # JavaScript range d'abord les clés entières d'un objet : l'ordre des champs d'un index changerait. Et « a.2024 » désigne aussi un rang de liste.
            if chemin.rpartition(".")[2].isdecimal():
                raise ValueError(f"{col['nom']}.{chemin} : un nom de champ fait seulement de chiffres est ambigu avec MongoDB ; renomme la donnée, par exemple "
                                 f"« annee_{chemin.rpartition('.')[2]} »")
        for chemin, t in _types(c, col).items():
            if t["base"] == "decimal" and (t["precision"] or 0) > limites["chiffres"]:
                raise ValueError(f"{col['nom']}.{chemin} : {t['precision']} chiffres, un décimal MongoDB en garde {limites['chiffres']} ; baisse la "
                                 "précision, ou garde ce nombre en texte")


def _firestore(c: "Constructeur") -> None:
    limites, total = LIMITES["firestore"], sum(len(col["index"]) for col in c.collections.values())
    if total > limites["composites_max"]:
        raise ValueError(f"{total} index composites, Firestore en accepte {nombre(limites['composites_max'])} par base ; retires-en")
    if total > limites["composites"]:
        c.avert.append(f"{total} index composites : Firestore en accepte {limites['composites']} par base sans compte de facturation, "
                       f"{nombre(limites['composites_max'])} avec")
    for col in c.collections.values():
        types = _types(c, col)
        for i in col["index"]:
            textes = [(f["chemin"], types[f["chemin"]]["longueur"]) for f in i["champs"] if types[f["chemin"]]["base"] == "texte"]
            if longs := [p for p, n in textes if not n or n * OCTETS_CARACTERE > limites["indexe"]]:
                c.avert.append(f"{i['nom']} : {', '.join(longs)} peut dépasser {nombre(limites['indexe'])} octets ; Firestore n'indexe que le début, "
                               "et une recherche peut alors être inexacte")
            if sum(min(n * OCTETS_CARACTERE if n else limites["indexe"], limites["indexe"]) for _, n in textes) > limites["entree"]:
                c.avert.append(f"{i['nom']} : ses textes pleins peuvent dépasser {nombre(limites['entree'])} octets, limite d'une entrée d'index "
                               "Firestore ; l'écriture serait refusée")
        # https://firebase.google.com/docs/firestore/query-data/index-overview : un champ simple a deux entrées, chaque élément de liste une.
        n = _entrees(col["champs"]) + sum(max([c.maximum_de(col, f["chemin"]) for f in i["champs"]]) for i in col["index"])
        if n > limites["entrees"]:
            raise ValueError(f"{col['nom']} : environ {nombre(n)} entrées d'index pour un document plein, Firestore en accepte "
                             f"{nombre(limites['entrees'])} ; baisse un maximum, ou référence au lieu d'imbriquer")
        # https://firebase.google.com/docs/firestore/manage-data/data-types : entier sur 64 bits ou nombre approché, pas de décimal exact.
        if decimaux := [p for p, t in types.items() if t["base"] == "decimal"]:
            c.avert.append(f"{col['nom']} : Firestore n'a pas de nombre décimal exact pour {', '.join(decimaux)} ; à trancher avant tout script : "
                           "un entier dans la plus petite unité (des centimes), ou un nombre approché")


def _entrees(champs: list[dict]) -> int:
    return sum(x["max"] if x.get("multiple") else _entrees(x["champs"]) if x["nature"] == "objets" else 2 for x in champs)


def _dynamodb(c: "Constructeur") -> None:
    limites = LIMITES["dynamodb"]
    for col in c.collections.values():
        if len(col["nom"]) < limites.get("nom_min", 0):
            raise ValueError(f"{col['nom']} : DynamoDB refuse un nom de table de moins de {limites['nom_min']} caractères ; renomme l'entité ou "
                             "l'association")
        types, textes = _types(c, col), []
        if types["id"]["base"] == "texte":
            textes.append("id")
        for i in col["index"]:
            chemins = [f["chemin"] for f in i["champs"]]
            for k, p in enumerate(chemins):
                if types[p]["base"] != "texte":
                    continue
                textes.append(p)
                en_tri = k >= partition("dynamodb", len(chemins))
                maxi, n = limites["cle_tri" if en_tri else "cle"], types[p]["longueur"]
                ici = f"{i['nom']} : {p}, champ de {'tri' if en_tri else 'partition'}"
                if n and n > maxi:
                    raise ValueError(f"{ici}, jusqu'à {nombre(int(n))} caractères, et DynamoDB y accepte {nombre(maxi)} octets ; retire-le de "
                                     "l'index, ou réduis sa longueur")
                if not n or n * OCTETS_CARACTERE > maxi:
                    c.avert.append(f"{ici}, {'de longueur non décidée' if not n else f'peut prendre {nombre(int(n) * OCTETS_CARACTERE)} octets'} ; "
                                   f"DynamoDB refuse l'écriture au-delà de {nombre(maxi)}")
            if len(chemins) > 2:
                c.avert.append(f"{i['nom']} : clé d'index à {len(chemins)} champs. AWS ne dit pas si la longueur maximale vaut pour chaque champ ou "
                               "pour leur ensemble : à constater à l'essai")
        if textes:
            c.hors.append(f"{col['nom']} : DynamoDB refuse un texte vide dans une clé ou un index ({', '.join(dict.fromkeys(textes))}) ; l'application "
                          "laisse le champ absent, ou refuse la saisie")


def sans_decimal(dico: dict, mcd: dict, decisions: dict) -> list[str]:
    """Firestore ne garde pas de décimal exact : à trancher dès le choix de la base, pour toutes les données à la fois, car le dictionnaire validé change."""
    if (decisions.get("moteur") or {}).get("nom") != "firestore":
        return []
    placees = {a for x in mcd["entites"] + mcd["associations"] for a in x["attributs"]}
    if not (touchees := [f"{a['nom']} ({a['id']})" for a in dico["donnees"] if a["type"] == "decimal" and a["id"] in placees]):
        return []
    return [f"Firestore n'a pas de nombre décimal exact, et le dictionnaire en demande pour {', '.join(touchees)}. L'utilisateur choisit, pour chaque donnée : un entier "
            "dans la plus petite unité (19,90 € s'écrit 1990 centimes), ou un nombre approché (`flottant`) si une très petite erreur est sans conséquence ; ou bien "
            "une autre base, car MongoDB et DynamoDB gardent les décimaux exacts. Changer un type modifie le dictionnaire validé : le dictionnaire et les règles, "
            "puis le modèle et les cas concrets, seront à relire et à valider de nouveau ; avec un entier, les valeurs des cas, des bornes, des lectures et des "
            "calculs changent aussi d'unité"]


def sans_booleen(moteur: str, ici: str, types: dict[str, str]) -> None:
    """DynamoDB n'accepte en clé, de table ou d'index, que texte, nombre et binaire : .../APIReference/API_AttributeDefinition.html."""
    if moteur == "dynamodb" and (faux := [p for p, t in types.items() if t == "booleen"]):
        raise ValueError(f"{ici} : DynamoDB n'accepte pas de oui/non en clé ({', '.join(faux)}), seulement un texte, un nombre ou un binaire ; "
                         "retire-le, ou garde cette donnée en texte (« oui », « non »)")
