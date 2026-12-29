"""Plan des documents -> tables et lectures DynamoDB. Une table par collection, un index secondaire global par index du plan.

    schema.dynamodb/<table>.json   entrée exacte de CreateTable
    lectures.dynamodb.json         {lecture: opération, paramètres, lectures à faire avant et ensuite, ce qui reste à compléter}

Une valeur entre chevrons, « <statut> », est à remplacer. Les noms de champs passent toujours par ExpressionAttributeNames : aucun mot réservé
ne peut gêner. Pages d'AWS relues le 29/12/2026 ; AWS = https://docs.aws.amazon.com/amazondynamodb/latest
"""
from __future__ import annotations

import base64
import json
import secrets
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any

from moteur import cas_documents
from moteur.dialectes import conteneur
from moteur.dialectes_documents.base import GARANTIES_CLES, BaseIndisponible, Essai
from moteur.documents import parcourir

# AWS/APIReference/API_PutItem.html : seule la clé est exigée, et un élément de même clé est remplacé sans erreur. Rien d'autre n'est contrôlé, sauf
# le type d'un champ d'index quand il est présent. AWS/APIReference/API_TransactWriteItems.html : tout ou rien, 100 éléments et 4 Mo au plus.
GARANTIES = {**dict.fromkeys(GARANTIES_CLES, "application"), "transaction": "sous_condition"}
# AWS/APIReference/API_AttributeDefinition.html : une clé est S, N ou B. Pas de type date : un texte ISO 8601.
TYPES = {**dict.fromkeys(("texte", "uuid", "date", "date_heure", "date_heure_fuseau", "heure"), "S"),
         **dict.fromkeys(("entier", "grand_entier", "decimal", "flottant"), "N"), "binaire": "B"}
CHIFFRES = 38       # AWS/developerguide/Constraints.html, « Number »
IMAGE = "amazon/dynamodb-local:3.3.2"       # clés d'index à plusieurs champs depuis 3.3.0 : AWS/developerguide/DynamoDBLocalHistory.html
DANS = 100          # valeurs d'un IN : AWS/developerguide/Expressions.OperatorsAndFunctions.html
COMPARER = {"plus_petit_que": "<", "au_plus": "<=", "egal_a": "=", "au_moins": ">=", "plus_grand_que": ">"}


# --- tables ------------------------------------------------------------------------------
def _types(col: dict) -> dict[str, dict]:
    cle = col["cle"]
    return {"id": cle.get("type") or {"base": cle["nature"]}, **{x["nom"]: x["type"] for x in col["champs"] if "type" in x}}


def _lettre(col: dict, champ: str) -> str:
    base = _types(col)[champ]["base"]
    if base not in TYPES:
        raise ValueError(f"{col['nom']}.{champ} : DynamoDB n'accepte pas ce type en clé ({base}), seulement un texte, un nombre ou un binaire")
    return TYPES[base]


def _controler(col: dict) -> None:
    for chemin, t in [("id", _types(col)["id"]), *((p, x["type"]) for p, x in parcourir(col["champs"]) if "type" in x)]:
        if t["base"] == "decimal" and (t["precision"] or 0) > CHIFFRES:
            raise ValueError(f"{col['nom']}.{chemin} : {t['precision']} chiffres, un nombre DynamoDB en garde {CHIFFRES} ; baisse la précision, ou garde "
                             "ce nombre en texte")


def _cles(partition: list[str], tri: list[str]) -> list[dict]:
    """Tous les HASH, puis tous les RANGE, dans l'ordre : AWS/developerguide/GSI.DesignPattern.MultiAttributeKeys.html (4 et 4 au plus)."""
    return [{"AttributeName": n, "KeyType": k} for k, noms in (("HASH", partition), ("RANGE", tri)) for n in noms]


def _table(col: dict) -> dict:
    """AWS/APIReference/API_CreateTable.html. Tout est projeté : une requête sur un index global ne sait pas aller lire le reste dans la table."""
    _controler(col)
    cles = dict.fromkeys(["id", *(n for i in col["index"] for n in (*i["cles"]["partition"], *i["cles"]["tri"]))])
    index = [{"IndexName": i["nom"], "KeySchema": _cles(i["cles"]["partition"], i["cles"]["tri"]), "Projection": {"ProjectionType": "ALL"}}
             for i in col["index"]]
    return {"TableName": col["nom"], "AttributeDefinitions": [{"AttributeName": n, "AttributeType": _lettre(col, n)} for n in cles],
            "KeySchema": _cles(["id"], []), "BillingMode": "PAY_PER_REQUEST", **({"GlobalSecondaryIndexes": index} if index else {})}


# --- lectures ------------------------------------------------------------------------------
class Requete:
    """Expressions d'une requête : chaque nom et chaque valeur y passe par un sigle, écrit une seule fois."""
    def __init__(self, col: dict) -> None:
        self.col, self.types, self.champs = col, _types(col), dict(parcourir(col["champs"]))
        self.types |= {p: x["type"] for p, x in self.champs.items() if "type" in x}
        self.noms: dict[str, str] = {}
        self.valeurs: dict[str, dict] = {}
        self.exemples: dict[str, Any] = {}

    def nom(self, chemin: str, sigle: str = "n") -> str:
        for x in chemin.split("."):
            self.noms.setdefault(x, f"#{sigle}{sum(s.startswith(f'#{sigle}') for s in self.noms.values()) + 1}")
        return ".".join(self.noms[x] for x in chemin.split("."))

    def lettre(self, chemin: str) -> str | None:
        base = self.types.get(chemin, {}).get("base")
        return "BOOL" if base == "booleen" else TYPES.get(base)

    def poser(self, c: dict, valeur: Any = None, sigle: str = "v") -> str:
        s = f":{sigle}{sum(x.startswith(f':{sigle}') for x in self.valeurs) + 1}"
        self.valeurs[s] = {self.lettre(c["chemin"]): f"<{c.get('lien', c['chemin'])}>"}
        if valeur is not None:
            self.exemples[s] = valeur
        return s

    def filtrer(self, c: dict) -> str | None:
        """Condition de FilterExpression (AWS/developerguide/Expressions.OperatorsAndFunctions.html) ; None : à l'application."""
        p, op, x = c["chemin"], c["operateur"], self.champs.get(c["chemin"], {})
        if any(self.champs[q].get("multiple") for q in self.champs if p.startswith(f"{q}.")) or c.get("autre", {}).get("ailleurs"):
            return None         # un chemin ne traverse pas une liste
        if op in ("vide", "non_vide"):
            return f"attribute_{'not_' * (op == 'vide')}exists({self.nom(p)})"
        if op in COMPARER:
            return f"{self.nom(p)} {COMPARER[op]} {self.nom(c['autre']['chemin'])}"
        valeurs = c.get("valeurs", [c.get("valeur")])
        if self.lettre(p) is None or len(valeurs) > DANS or x.get("multiple") and op not in ("=", "parmi"):
            return None
        sigles, n = [self.poser(c, v) for v in valeurs], self.nom(p)
        if x.get("multiple"):
            return "(" + " OR ".join(f"contains({n}, {s})" for s in sigles) + ")"
        if op == "parmi":
            return f"{n} IN ({', '.join(sigles)})"
        # Le modèle garde les valeurs absentes dans « <> » : écrit, au lieu de compter sur ce que la base fait d'un champ absent.
        return f"(attribute_not_exists({n}) OR {n} <> {sigles[0]})" if op == "<>" else f"{n} {op} {sigles[0]}"

    def parametres(self, **autres: Any) -> dict:
        return {"TableName": self.col["nom"], **autres, **({"ExpressionAttributeNames": {s: x for x, s in self.noms.items()}} if self.noms else {}),
                **({"ExpressionAttributeValues": self.valeurs} if self.valeurs else {})}


def _dire(c: dict) -> str:
    a = c.get("autre")
    droite = f"{a['collection']}.{a['chemin']}" if a else ", ".join(str(v) for v in c.get("valeurs", [c["valeur"]] if "valeur" in c else []))
    return f"{c['chemin']} {COMPARER.get(c['operateur'], c['operateur'].replace('_', ' '))} {droite}".rstrip()


def _egal(conditions: list[dict], chemin: str) -> dict | None:
    """Une seule valeur d'abord, sinon plusieurs : il faut alors une requête pour chacune."""
    siennes = [c for c in conditions if c["chemin"] == chemin and c["operateur"] in ("=", "parmi")]
    return min(siennes, key=lambda c: (c["operateur"] == "parmi", "lien" in c), default=None)


def _query(r: Requete, i: dict, conditions: list[dict]) -> tuple[dict, list[dict], list[dict]]:
    """AWS/APIReference/API_Query.html : toute la partition par égalité, puis les champs de tri dans l'ordre, une comparaison en dernier.
    (paramètres, conditions employées, conditions refusées : FilterExpression n'accepte aucun champ de la clé employée)."""
    cles, morceaux, pris = i["cles"], [], []
    for n in cles["partition"]:
        c = _egal(conditions, n) or {"chemin": n, "operateur": "="}
        morceaux.append(f"{r.nom(n, 'p')} = {r.poser(c, c.get('valeur'), 'p')}")
        pris.append(c)
    for n in cles["tri"]:
        if c := _egal(conditions, n):
            morceaux.append(f"{r.nom(n, 't')} = {r.poser(c, c.get('valeur'), 't')}")
            pris.append(c)
            continue
        bornes = {c["operateur"]: c for c in conditions if c["chemin"] == n and c["operateur"] in ("<", "<=", ">", ">=")}
        if ">=" in bornes and "<=" in bornes:
            siennes = [bornes[">="], bornes["<="]]
            bas, haut = (r.poser(c, c.get("valeur"), "t") for c in siennes)
            morceaux.append(f"{r.nom(n, 't')} BETWEEN {bas} AND {haut}")
            pris += siennes
        elif bornes:
            c = next(iter(bornes.values()))
            morceaux.append(f"{r.nom(n, 't')} {c['operateur']} {r.poser(c, c.get('valeur'), 't')}")
            pris.append(c)
        break
    refusees = [c for c in conditions if not any(c is x for x in pris) and {c["chemin"], c.get("autre", {}).get("chemin")} & {*cles["partition"], *cles["tri"]}]
    return {"IndexName": i["nom"], "KeyConditionExpression": " AND ".join(morceaux)}, pris, refusees


def _requete(cols: dict[str, dict], l: dict, n: int) -> dict:
    """La lecture du n-ième document : 0 pour celui de départ, puis ceux de `suit`."""
    x = [l, *l["suit"]][n]
    col = cols[x["collection"]]
    r, reste = Requete(col), []
    if n and not x.get("avant"):        # à partir du document d'où l'on vient
        liens = [(x["reference"], "id du document déjà lu") if x.get("inverse") else ("id", x["reference"])]
    else:
        liens = [("id", f"{s['reference']} de {s['collection']}") if s.get("inverse") else (s["reference"], f"id de {s['collection']}")
                 for s in l["suit"] if s.get("avant") and s["de"] == n]
    conditions = [*x["filtre"], *({"chemin": p, "operateur": "=", "lien": v} for p, v in liens)]
    if x["acces"] == "cle":
        c = _egal(conditions, "id") or {"chemin": "id", "operateur": "="}
        operation, pris, refusees = "GetItem", [c], [y for y in conditions if y is not c]
        parametres = {"TableName": col["nom"], "Key": {"id": {_lettre(col, "id"): f"<{c.get('lien', 'id')}>"}}}
        exemples = {"id": c["valeur"]} if "valeur" in c else {}
    else:
        operation, autres, pris, refusees = "Scan", {}, [], []
        if x["acces"] == "index":
            operation = "Query"
            autres, pris, refusees = _query(r, next(i for i in col["index"] if i["nom"] == x["par"]), conditions)
        filtres = []
        for c in conditions:
            if any(c is y for y in [*pris, *refusees]):
                continue
            if (e := r.filtrer(c)) is None:
                refusees.append(c)
            else:
                filtres.append(e)
        if filtres:
            autres["FilterExpression"] = " AND ".join(filtres)
        if operation == "Query" and n == 0 and l["tri_par"] == "base":
            fixes = {c["chemin"] for c in pris if c["operateur"] == "="}
            sens = next((t["sens"] for t in l["tri"] if t["de"] == 0 and t["chemin"] not in fixes), "croissant")
            autres["ScanIndexForward"] = sens == "croissant"        # un index est toujours rangé en croissant, et se lit dans les deux sens
        parametres, exemples = r.parametres(**autres), r.exemples
        if operation == "Scan":
            reste.append(f"aucune clé ne sert : toute la table {col['nom']} est lue, et facturée, même ce que FilterExpression écarte")
    if plusieurs := [_dire(c) for c in pris if c["operateur"] == "parmi"]:
        reste.append(f"une requête par valeur : {' ; '.join(plusieurs)}")
    if any("lien" in c for c in conditions) and (x.get("avant") or not n):
        reste.append(f"une requête par document trouvé dans {', '.join(s['collection'] for s in l['suit'] if s.get('avant') and s['de'] == n)}")
    if refusees:
        reste.append("à vérifier par l'application sur ce qui est lu, la requête ne pouvant pas le dire : "
                     + " ; ".join(f"{c['chemin']} = <{c['lien']}>" if "lien" in c else _dire(c) for c in refusees))
    return {"operation": operation, "parametres": parametres, **({"valeurs_d_exemple": exemples} if exemples else {}), "a_completer": reste}


def _ancien(cols: dict[str, dict], l: dict) -> dict:
    """Un plan plus ancien ne garde ni filtre, ni tri, ni accès des documents liés : ce que ses accès permettent encore de dire."""
    suit = []
    for s in l["suit"]:
        col = cols[s["collection"]]
        surs = {x["nom"] for x in col["champs"] if x["obligatoire"]} | {"id"}
        # Un index dont un champ de tri peut manquer oublie des éléments.
        i = next((i for i in col["index"] if i["cles"]["partition"] == [s["reference"]] and set(i["cles"]["tri"]) <= surs), None) if s.get("inverse") else None
        suit.append({**s, "de": 0, "filtre": [], "acces": "index" if i else "parcours" if s.get("inverse") else "cle", "par": i and i["nom"]})
    return {**l, "filtre": [], "tri": [], "tri_par": None, "suit": suit}


def _lecture(cols: dict[str, dict], l: dict) -> dict:
    if ancien := l.get("filtre") is None:
        l = _ancien(cols, l)
    r, *autres = [{**_requete(cols, l, n), **({"par": l["suit"][n - 1]["reference"]} if n else {})} for n in range(len(l["suit"]) + 1)]
    if l["tri_par"] == "application":
        noms = [l["collection"], *(s["collection"] for s in l["suit"])]
        r["a_completer"].append("à ranger par l'application, après la lecture : " + ", ".join(
            f"{noms[t['de']]}.{t['chemin']} {t['sens'].replace('decroissant', 'décroissant')}" for t in l["tri"]))
    if ancien:
        r["a_completer"].append("plan plus ancien, sans le filtre ni le tri de cette lecture : refais le plan, ou complète d'après « remarque »")
    paires = list(zip(l["suit"], autres))
    return {"avant": [x for s, x in reversed(paires) if s.get("avant")], **r, "ensuite": [x for s, x in paires if not s.get("avant")], "remarque": l["remarque"]}


def _json(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, indent=2) + "\n"


def fichiers(mpd: dict) -> dict[str, str]:
    cols = {c["nom"]: c for c in mpd["collections"]}
    return {**{f"schema.dynamodb/{n}.json": _json(_table(c)) for n, c in cols.items()},
            "lectures.dynamodb.json": _json({l["id"]: _lecture(cols, l) for l in mpd["lectures"]})}


# --- ce que la base ne tient pas -------------------------------------------------------------
def non_traduits(mpd: dict) -> list[str]:
    cols, out = mpd["collections"], []
    if not cols:
        return out
    index = [(c, i) for c in cols for i in c["index"]]
    out.append(f"Clé de {', '.join(c['nom'] for c in cols)} : une écriture simple (PutItem) remplace sans erreur l'élément de même id. Pour créer : "
               "ConditionExpression « attribute_not_exists(#id) », avec ExpressionAttributeNames {\"#id\": \"id\"}. UpdateItem crée l'élément absent : pour "
               "modifier, condition « attribute_exists(#id) »")
    out.append("Types : la base ne contrôle que ceux de la clé et des champs d'index. Tout autre champ, absent, inconnu ou d'un autre type, est accepté")
    # AWS/developerguide/Constraints.html, « Item size ».
    out.append("Taille : un élément fait 400 Ko au plus, noms des champs compris ; au-delà, l'écriture est refusée. L'application borne les textes et les listes")
    if any(u["garantie"] == "application" for c in cols for u in c["uniques"]):
        out.append("Unicités hors clé : un index DynamoDB accepte les doublons, et une Query n'entre pas dans une transaction ; chercher avant d'écrire laisse "
                   "passer deux écritures simultanées. L'application écrit, dans la même transaction (TransactWriteItems), un élément de réservation dont "
                   "la clé est la valeur, sous condition attribute_not_exists ; elle le remplace ou le retire avec l'original. La table des "
                   "réservations n'est pas dans ce plan")
    if any(r["type"] == "maximum" and r["portee"] == "collection" and r["garantie"] == "application" for c in cols for r in c["regles"]):
        out.append("Maximums comptés sur toute une table : une Query n'entre pas dans une transaction ; l'application tient un compteur par élément visé, "
                   "dans une table à part, l'augmente sous condition dans la transaction de l'ajout, et le diminue dans celle du retrait. Dans l'élément visé lui-même, "
                   "il se heurterait au ConditionCheck du lien : une transaction ne vise qu'une fois un même élément. La table des compteurs n'est pas dans ce plan")
    if any(x["nature"] == "reference" for c in cols for _, x in parcourir(c["champs"])):
        out.append("Liens : pour vérifier que l'élément désigné existe, ConditionCheck « attribute_exists(#id) » dans la transaction de l'écriture. Une "
                   "transaction ne vise qu'une fois un même élément : un seul contrôle pour plusieurs liens vers lui, et une condition dans l'Update s'il est aussi "
                   "modifié. 100 éléments et 4 Mo par transaction")
    if index:
        # AWS/developerguide/GSI.html, « Data synchronization » et « Read capacity units ».
        out.append(f"Index {', '.join(i['nom'] for _, i in index)} : mis à jour après la table. Une lecture par index peut rendre un état ancien, et "
                   "ConsistentRead y est refusé ; relire par la clé (GetItem, ConsistentRead) ce qui doit être à jour. Chacun recopie tout l'élément : stockage et "
                   "écritures facturés en plus")
    for c, i in index:
        if creux := [x["nom"] for x in c["champs"] if x["nom"] in [f["chemin"] for f in i["champs"]] and not x["obligatoire"]]:
            out.append(f"{i['nom']} : un élément de {c['nom']} sans {', '.join(creux)} n'est pas dans cet index ; laisser le champ absent, jamais NULL, que la "
                       "base refuse dans une clé")
    tris = [_types(c)[n]["base"] for c, i in index for n in i["cles"]["tri"]]
    if any(x["type"]["base"].startswith(("date", "heure")) for c in cols for _, x in parcourir(c["champs"]) if "type" in x) or \
            any(_types(c)["id"]["base"].startswith(("date", "heure")) for c in cols):
        out.append("Dates et heures : pas de type en base. L'application les écrit en texte ISO 8601, toujours de la même longueur et en UTC ; sinon l'ordre "
                   "d'un index et les comparaisons sont faux")
    if "texte" in tris:
        out.append("Ordre des textes dans un index : octet par octet (UTF-8), majuscules avant minuscules et lettres accentuées après z")
    out.append("Facturation à la demande (PAY_PER_REQUEST), sans débit à prévoir ; sauvegardes, chiffrement par clé propre, durée de vie des éléments et droits "
               "d'accès ne sont pas dans ces fichiers")
    if mpd["lectures"]:
        out.append("lectures.dynamodb.json : « avant » se lit d'abord, dans l'ordre, puis la lecture, puis « ensuite » ; ce qu'une requête ne sait "
                   "pas faire est dit dans « a_completer ». Une Query ou un Scan rend 1 Mo au plus : continuer avec LastEvaluatedKey")
    return out


# --- essai sur l'émulateur officiel ------------------------------------------------------------
def disponible() -> tuple[bool, str]:
    quoi_faire = f"docker pull {IMAGE}"
    try:
        if conteneur._docker("info", "--format", "{{.ServerVersion}}", delai=20).returncode:
            return False, f"Docker n'est pas démarré ; l'émulateur officiel demande aussi : {quoi_faire}"
        if conteneur._docker("image", "inspect", IMAGE, delai=20).returncode:
            return False, f"émulateur officiel DynamoDB absent : {quoi_faire}"
    except BaseIndisponible as exc:
        return False, f"{exc} ; l'émulateur officiel demande aussi : {quoi_faire}"
    return True, ""


class Refus(Exception):
    """Réponse d'erreur : `code` est le nom de l'exception d'AWS."""
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code} {message}")
        self.code = code


class Valeur(dict):
    """Un AttributeValue déjà écrit, à ne pas prendre pour un objet du document."""


class Client:
    """API HTTP, sans boto3. Une clé d'accès inventée suffit, en lettres et chiffres : AWS/developerguide/DynamoDBLocal.UsageNotes.html."""
    def __init__(self, port: int, acces: str = "") -> None:
        # L'émulateur garde en mémoire une base par clé d'accès, jamais libérée : une seule clé par essai (constaté : mémoire pleine).
        self.url, self.acces = f"http://127.0.0.1:{port}/", acces or secrets.token_hex(8)
        self.ouvrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def __call__(self, action: str, corps: dict) -> dict:
        req = urllib.request.Request(self.url, json.dumps(corps).encode(), {
            "Content-Type": "application/x-amz-json-1.0", "X-Amz-Target": f"DynamoDB_20120810.{action}", "X-Amz-Date": "20260101T000000Z",
            "Authorization": f"AWS4-HMAC-SHA256 Credential={self.acces}/20260101/us-east-1/dynamodb/aws4_request, SignedHeaders=host, Signature=0"})
        try:
            with self.ouvrir(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            try:
                x = json.loads(exc.read())
            except ValueError:
                x = {}
            raise Refus(x.get("__type", f"HTTP {exc.code}").rpartition("#")[2], x.get("message") or x.get("Message") or "") from exc


def _simple(t: dict, v: Any) -> Valeur:
    """Valeur du bon type, ou ValueError : `convertir` la laisse alors telle quelle."""
    if t["base"] == "json":
        return Valeur(_attribut(v))
    if t["base"] == "booleen" or isinstance(v, bool):
        if t["base"] != "booleen" or not isinstance(v, bool):
            raise ValueError(v)
        return Valeur(BOOL=v)
    lettre = TYPES[t["base"]]
    if lettre == "N":
        try:
            fini = Decimal(str(v)).is_finite()
        except InvalidOperation as exc:
            raise ValueError(v) from exc
        if not fini:
            raise ValueError(v)
        return Valeur(N=str(v))
    if not isinstance(v, str):
        raise ValueError(v)
    return Valeur({lettre: base64.b64encode(v.encode()).decode() if lettre == "B" else v})


def _attribut(v: Any) -> dict:
    if isinstance(v, Valeur):
        return v
    if isinstance(v, dict):
        return {"M": {k: _attribut(x) for k, x in v.items()}}
    if isinstance(v, list):
        return {"L": [_attribut(x) for x in v]}
    if v is None or isinstance(v, bool):
        return {"NULL": True} if v is None else {"BOOL": v}
    return {"S": v} if isinstance(v, str) else {"N": str(v)}


def _operation(mpd: dict, op: cas_documents.Operation) -> tuple[str, dict, dict]:
    """(action, paramètres, champs écrits). L'insertion est une écriture simple : l'essai montre qu'elle remplace."""
    try:
        cle = _simple(cas_documents.type_cle(mpd, op.collection), op.cle)
    except ValueError:
        cle = _attribut(op.cle)

    def ecrits(d: dict) -> dict:
        return {k: _attribut(v) for k, v in cas_documents.convertir(mpd, op.collection, d, _simple).items()}
    if op.genre == "inserer":
        champs = {"id": cle, **ecrits(op.document)}
        return "PutItem", {"TableName": op.collection, "Item": champs}, champs
    corps: dict = {"TableName": op.collection, "Key": {"id": cle}}
    if op.genre == "supprimer":
        return "DeleteItem", corps, {"id": cle}
    champs = ecrits(op.poser)
    noms = {f"#c{n}": k for n, k in enumerate([*champs, *op.retirer])}
    sigles = {k: a for a, k in noms.items()}
    parties = ["SET " + ", ".join(f"{sigles[k]} = :v{n}" for n, k in enumerate(champs))] * bool(champs)
    parties += ["REMOVE " + ", ".join(sigles[k] for k in op.retirer)] * bool(op.retirer)
    if parties:
        corps |= {"UpdateExpression": " ".join(parties), "ExpressionAttributeNames": noms}
    if champs:
        corps["ExpressionAttributeValues"] = {f":v{n}": v for n, v in enumerate(champs.values())}
    return "UpdateItem", corps, {"id": cle, **champs}


def _cles_fausses(table: dict, champs: dict) -> set[str]:
    """Champs de clé que la base doit refuser : mauvais type, texte vide, ou trop long (2 048 octets en partition, 1 024 en tri)."""
    types, out = {a["AttributeName"]: a["AttributeType"] for a in table["AttributeDefinitions"]}, set()
    for k in (k for x in [table, *table.get("GlobalSecondaryIndexes", [])] for k in x["KeySchema"]):
        n = k["AttributeName"]
        if n in champs:
            (lettre, v), = champs[n].items()
            if lettre != types[n] or lettre == "S" and not 0 < len(v.encode()) <= (2048 if k["KeyType"] == "HASH" else 1024):
                out.add(n)
    return out


def _jouer(client: Client, mpd: dict, tables: dict[str, dict], cas: cas_documents.Cas) -> tuple[str, str]:
    if cas.prevu in ("sans_objet", "non_joue"):
        return cas.prevu, cas.raison
    if cas.prevu == "refuse":
        return "echec", "refus attendu de la base, alors que DynamoDB ne tient aucune règle"
    ops = [*cas.preparation, *cas.operations]
    for n, op in enumerate(ops, 1):
        action, corps, champs = _operation(mpd, op)
        try:
            client(action, corps)
        except Refus as exc:
            faux = _cles_fausses(tables[op.collection], champs)
            if n == len(ops) and cas.prevu == "application" and exc.code == "ValidationException" and any(
                    v.collection == op.collection and v.chemin in faux for v in cas.vise):
                return "refuse", f"{exc.code} : champ de clé ou d'index"
            return "echec", f"{action} sur {op.collection} refusé : {exc}"
    return cas.prevu, cas.raison


def _forme(t: dict) -> dict:
    """Ce qui se compare entre l'entrée de CreateTable et la réponse de DescribeTable."""
    return {"champs": {a["AttributeName"]: a["AttributeType"] for a in t["AttributeDefinitions"]}, "cle": t["KeySchema"],
            "index": {i["IndexName"]: (i["KeySchema"], i["Projection"]["ProjectionType"]) for i in t.get("GlobalSecondaryIndexes") or []}}


def _neutre(x: Any) -> Any:
    """Paramètres d'une lecture, valeurs à remplacer remplies : on n'essaie que leur forme."""
    if isinstance(x, dict):
        return {k: {"S": "x", "N": "0", "B": "eA==", "BOOL": True}[k] if isinstance(v, str) and v.startswith("<") else _neutre(v) for k, v in x.items()}
    return x


def _structure(client: Client, tables: dict[str, dict], lectures: dict) -> list[str]:
    pb = [f"{n} : la table relue diffère de sa définition" for n, t in tables.items()
          if _forme(client("DescribeTable", {"TableName": n})["Table"]) != _forme(t)]
    for i, l in lectures.items():
        for r in (*l["avant"], l, *l["ensuite"]):
            try:
                client(r["operation"], _neutre(r["parametres"]))
            except Refus as exc:
                pb.append(f"{i} : {r['operation']} refusé : {exc}")
    return pb


def essayer(rendu: dict[str, str], mpd: dict, exemples: dict) -> Essai:
    # AWS/developerguide/DynamoDBLocalTelemetry.html : sans cette option, l'émulateur envoie des mesures d'usage à AWS.
    c = conteneur.demarrer("dynamodb", IMAGE, 8000, "SDDM_INUTILE", lambda c: Client(c.port, "pret")("ListTables", {}), memoire="512m",
                           commande=("-jar", "DynamoDBLocal.jar", "-inMemory", "-disableTelemetry"))
    tables = {t["TableName"]: t for f, x in rendu.items() if f.startswith("schema.dynamodb/") for t in [json.loads(x)]}
    essai = Essai(support="emulateur", non_verifies=[
        "essai sur l'émulateur officiel, pas sur le service : débit, facturation et conflits de transactions ignorés, noms de tables sans différence de "
        "majuscules", "retard des index : l'émulateur les met à jour presque aussitôt",
        "lectures : la forme des requêtes est acceptée, leurs résultats ne sont pas comparés"])

    client = Client(c.port)

    def sur_base_propre(faire):
        creees = []
        try:
            for n, t in tables.items():
                client("CreateTable", t)
                creees.append(n)
            return faire(client)
        finally:
            for n in creees:
                client("DeleteTable", {"TableName": n})

    try:
        essai.problemes += sur_base_propre(lambda k: _structure(k, tables, json.loads(rendu["lectures.dynamodb.json"])))
    except Refus as exc:
        essai.problemes.append(f"table refusée : {exc}")
        return essai
    for cas in cas_documents.traduire(mpd, exemples, GARANTIES):
        essai.cas[cas.id] = sur_base_propre(lambda k, cas=cas: _jouer(k, mpd, tables, cas))
    return essai
