"""MongoDB : plan des documents -> `schema.mongodb.js` (collections, validateurs, index). Contrat : base.py.

Joué sur mongo:8.0 par `tests/test_documents_reels.py`, quand l'image et `pymongo` sont là ; chaque projet a son propre verdict. Ce qui suit vient de la
documentation, relue le 29/12/2026.

- Mots-clés de `$jsonSchema`, brouillon 4 (`exclusiveMinimum` est un booléen), `description` recopiée dans l'erreur :
  https://www.mongodb.com/docs/manual/reference/operator/query/jsonSchema/
- `$expr` dans un validateur, `$and` avec `$jsonSchema`, règle rendue dans `specifiedAs` :
  https://www.mongodb.com/docs/manual/core/schema-validation/specify-query-expression-rules/
- `maxLength` compte des points de code, pas des octets : `lengthInUTF8CodePoints`, dans le code du serveur 8.0,
  https://github.com/mongodb/mongo/blob/v8.0/src/mongo/db/matcher/schema/expression_internal_schema_str_length.h
- `db.runCommand` ne lève pas d'erreur sur `ok: 0` : https://jira.mongodb.org/browse/MONGOSH-320. Le script lit donc chaque réponse.
- `create` d'une collection qui existe avec les mêmes options réussit sans rien dire : https://www.mongodb.com/docs/manual/reference/command/create/.
  Le script regarde donc avant.
- `EJSON.deserialize` : https://github.com/mongodb/js-bson/blob/main/src/extended_json.ts. En mode souple, le mode par défaut, `$numberLong` peut
  perdre des chiffres : un nombre hors de 32 bits s'écrit `$numberDecimal`. Tous les types de nombres se comparent entre eux :
  https://www.mongodb.com/docs/manual/reference/bson-type-comparison-order/

Reste à constater sur une base : plusieurs index de mêmes champs et de filtres différents ; `(?s:…)` dans `pattern` ; le passage du script dans `mongosh`,
car l'essai en joue les commandes par `pymongo`.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import secrets
import subprocess
import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from moteur import valeurs
from moteur.dialectes import conteneur, local
from moteur.dialectes.base import BaseIndisponible, expression_reguliere
from moteur.dialectes_documents.base import Essai
from moteur.documents import parcourir

FICHIER, IMAGE = "schema.mongodb.js", "mongo:8.0"
GARANTIES = {
    # Mots-clés de `$jsonSchema`.
    **dict.fromkeys(("obligation", "type", "longueur", "structure_fermee", "minimum_imbrique", "maximum_imbrique", "valeurs", "intervalle", "format",
                     "condition", "exclusion", "sous_type"), "base"),
    # `$expr`, sauf avec `$function`.
    "comparaison": "base", "cle_tableau": "base",
    # https://www.mongodb.com/docs/manual/core/index-unique/ et .../core/index-partial/ ; `_id` a toujours un index unique.
    "cle": "base", "unique": "base", "unique_si": "base",
    # Raisons : `limites_documents.UNICITES`.
    "unique_si_vide": "application", "unique_si_liste": "application", "unique_absents_liste": "application",
    # La même clé couvre « au plus n éléments de la collection visent ce document », que MongoDB ne sait pas compter.
    "maximum": "application",
    "reference": "application", "suppression": "application", "defaut": "application", "copie": "application",
    "transitions": "application", "verrou": "application",       # un validateur ne voit que le nouvel état
    # https://www.mongodb.com/docs/manual/core/transactions-production-consideration/ : jeu de réplicas de plusieurs nœuds, pas un serveur seul.
    "transaction": "sous_condition"}

# https://www.mongodb.com/docs/manual/reference/bson-types/
UUID = "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$(?!\\n)"      # sans (?!\n), `$` accepte un retour à la ligne final
HEURE = "^([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\\.(?!000000)[0-9]{6})?$(?!\\n)"     # une seule écriture par heure : elles se comparent en texte
TYPES = {"texte": {"bsonType": "string"}, "entier": {"bsonType": "int"}, "grand_entier": {"bsonType": "long"}, "decimal": {"bsonType": "decimal"},
         "flottant": {"bsonType": "double"}, "booleen": {"bsonType": "bool"}, "date": {"bsonType": "date"}, "date_heure": {"bsonType": "date"},
         "date_heure_fuseau": {"bsonType": "date"}, "heure": {"bsonType": "string", "pattern": HEURE}, "uuid": {"bsonType": "string", "pattern": UUID},
         "natif": {"bsonType": "objectId"}, "binaire": {"bsonType": "binData"}, "json": {"bsonType": ["object", "array"]}}
OPERATEURS = {"<": "$lt", "<=": "$lte", "=": "$eq", "<>": "$ne", ">=": "$gte", ">": "$gt"}
OUVRE, FERME = "verifier(db.runCommand(EJSON.deserialize(", ")));"


# --- valeurs et noms ------------------------------------------------------------------
def litteral(v: Any, base: str) -> Any:
    """Valeur du plan en JSON étendu, du type du champ : elle se compare à ce que l'application écrit."""
    x = valeurs.lire(v, base)
    if base == "flottant":
        if not math.isfinite(float(x)):
            raise ValueError(f"{v} n'est pas un nombre sur 64 bits")
        return float(x)
    if base in valeurs.NOMBRES:
        if not x.is_finite():
            raise ValueError(f"{v} n'est pas un nombre")
        if x == x.to_integral_value() and abs(x) < 2 ** 31:
            return int(x)
        exact = format(x, "f")
        return {"$numberDecimal": exact.rstrip("0").rstrip(".") if "." in exact else exact}
    if base == "booleen":
        if not isinstance(x, bool):
            raise ValueError(f"{v} n'est ni vrai ni faux")
        return x
    if base == "heure":
        return x.isoformat()
    if base in valeurs.INSTANTS:
        d = x if isinstance(x, dt.datetime) else dt.datetime.combine(x, dt.time())
        d = d.astimezone(dt.timezone.utc) if d.tzinfo else d
        return {"$date": d.replace(tzinfo=None).isoformat(timespec="milliseconds") + "Z"}
    if base == "natif":
        return {"$oid": x}
    return x.lower() if base == "uuid" else x


def _js(x: Any) -> str:
    """JSON lisible, sans caractère qui coupe une ligne, change le sens de lecture ou ne s'écrit pas en UTF-8."""
    return re.sub("[\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u2069\ud800-\udfff\ufeff]", lambda m: f"\\u{ord(m[0]):04x}",
                  json.dumps(x, ensure_ascii=False, indent=2))


def _verifier_noms(col: dict) -> None:
    """https://www.mongodb.com/docs/manual/reference/limits/ ; un nom qui porte « $ » ou « . » deviendrait un opérateur ou un chemin."""
    nom = col["nom"]
    if not re.fullmatch(r"[^\W\d][^$\0]*", nom) or nom.startswith("system.") or ".system." in nom:
        raise ValueError(f"collection {nom!r} : nom refusé par MongoDB ; renomme l'entité ou l'association")
    for chemin, x in parcourir(col["champs"]):
        # `__proto__` : JavaScript en ferait le prototype de l'objet, et le champ disparaîtrait.
        # JavaScript range d'abord les clés entières d'un objet : un index sur (b, 2024) deviendrait (2024, b).
        if x["nom"].isdecimal():
            raise ValueError(f"{nom} : champ {chemin!r}, nom fait seulement de chiffres, ambigu avec MongoDB ; renomme la donnée")
        if not x["nom"] or re.search(r"[$.\0]", x["nom"]) or x["nom"] == "__proto__" or chemin == "_id":
            raise ValueError(f"{nom} : champ {chemin!r}, nom impossible dans MongoDB ; renomme la donnée")


# --- lire le plan -----------------------------------------------------------------------
class Collection:
    def __init__(self, col: dict) -> None:
        _verifier_noms(col)
        self.col, self.nom = col, col["nom"]
        self.cle = {"nom": "_id", "obligatoire": True, "type": col["cle"].get("type") or {"base": col["cle"]["nature"], "longueur": None}}
        self.champs = {"id": self.cle, **dict(parcourir(col["champs"]))}

    def champ(self, chemin: str) -> dict:
        if chemin not in self.champs:
            raise ValueError(f"{self.nom} : {chemin!r} n'est pas un champ de cette collection")
        return self.champs[chemin]

    def reel(self, chemin: str) -> str:
        self.champ(chemin)
        return "_id" if chemin == "id" else chemin

    def base(self, chemin: str) -> str:
        return self.champ(chemin)["type"]["base"]

    def boites(self, chemin: str) -> list[str]:
        """Ce champ et ceux qui le contiennent, du plus large au plus étroit."""
        self.champ(chemin)
        return [p for p in self.champs if chemin == p or chemin.startswith(f"{p}.")]

    def listes(self, chemin: str) -> list[str]:
        return [p for p in self.boites(chemin) if self.champs[p].get("multiple")]

    def toujours(self, chemin: str) -> bool:
        return all(self.champs[p]["obligatoire"] for p in self.boites(chemin))


def _tenues(col: dict, quoi: str) -> list[dict]:
    return [x for x in col[quoi] if x["garantie"] == "base"]


# --- $jsonSchema ---------------------------------------------------------------------------
def _parent(c: Collection, chemins: Iterable[str]) -> str:
    """Objet qui porte tous ces champs : une règle entre eux s'écrit là."""
    parents = {c.reel(x).rpartition(".")[0] for x in chemins}
    if len(parents) != 1:
        raise ValueError(f"{c.nom} : {', '.join(chemins)} ne sont pas dans le même élément")
    return parents.pop()


def _rempli(c: Collection, chemin: str) -> dict:
    """Champ présent ; une liste vide compte comme une valeur absente."""
    x = c.champ(chemin)
    return {"required": [x["nom"]], **({"properties": {x["nom"]: {"minItems": 1}}} if x.get("multiple") else {})}


def _parmi(c: Collection, chemin: str, voulues: list) -> list:
    out = []
    for v in (litteral(v, c.base(chemin)) for v in voulues):
        if not any(v == x and type(v) is type(x) for x in out):      # `enum` refuse les doublons
            out.append(v)
    return out


def _si(c: Collection, si: dict) -> dict:
    x = c.champ(si["chemin"])
    if "valeurs" in si:
        return {"required": [x["nom"]], "properties": {x["nom"]: {"enum": _parmi(c, si["chemin"], si["valeurs"])}}}
    return {"not": _rempli(c, si["chemin"])} if si["vide"] else _rempli(c, si["chemin"])


def _combien(c: Collection, chemins: list[str], un_au_plus: bool, un_au_moins: bool) -> list[dict]:
    remplis = [_rempli(c, x) for x in chemins]
    if un_au_plus and un_au_moins:
        return [{"oneOf": remplis}]
    if un_au_plus:
        return [{"anyOf": [{"not": {"anyOf": remplis}}, {"oneOf": remplis}]}]
    return [{"anyOf": remplis}] if un_au_moins else []


def _en_schema(c: Collection, r: dict) -> tuple[tuple[str, str], dict] | None:
    """((chemin, « element » ou « liste »), schéma) d'une règle ; None si elle demande `$expr`."""
    t = r["type"]
    if t == "valeurs":
        return (r["chemin"], "element"), {"enum": _parmi(c, r["chemin"], r["valeurs"])}
    if t == "format":
        return (r["chemin"], "element"), {"pattern": f"^(?s:{'|'.join(map(expression_reguliere, r['modeles']))})$(?!\\n)"}
    if t == "intervalle" and c.base(r["chemin"]) in valeurs.NOMBRES:
        out = {}
        for borne, cle, exclu in (("min", "minimum", "exclusiveMinimum"), ("max", "maximum", "exclusiveMaximum")):
            if r[borne] is not None:
                out |= {cle: litteral(r[borne], c.base(r["chemin"])), **({exclu: True} if r[f"{borne}_exclu"] else {})}
        return (r["chemin"], "element"), out
    if t == "maximum" and r["portee"] == "liste" and "si" not in r:
        return (r["chemin"], "liste"), {"maxItems": r["max"]}
    if t == "cle_tableau" and not r["champs"] and "si" not in r:
        return (r["chemin"], "liste"), {"uniqueItems": True}
    if t == "condition":
        suites = [_rempli(c, x) for x in r["obligatoires"]] + [{"not": _rempli(c, x)} for x in r["vides"]]
        ou = _parent(c, [r["si"]["chemin"], *r["obligatoires"], *r["vides"]])
        return (ou, "element"), {"anyOf": [{"not": _si(c, r["si"])}, {"allOf": suites}]}
    if t == "exclusion":
        return (_parent(c, r["elements"]), "element"), {"allOf": _combien(c, r["elements"], r["mode"] != "au_moins_un", r["mode"] != "au_plus_un")}
    if t == "sous_type":
        d, chemins = r["discriminant"], [x["chemin"] for x in r["enfants"]]
        suites = _combien(c, chemins, r["exclusif"], r["total"])
        if d:       # le sous-type présent est celui que dit le discriminant ; l'inverse n'est pas exigé
            suites += [{"anyOf": [{"not": _rempli(c, x["chemin"])}, _si(c, {"chemin": d, "valeurs": [x["valeur"]]})]} for x in r["enfants"]]
        return (_parent(c, [*chemins, *([d] if d else [])]), "element"), {"allOf": suites}
    return None


def _objet(champs: Iterable[tuple[str, dict]], poses: dict, ici: str, suite: Callable[[str, dict], dict]) -> dict:
    champs = list(champs)
    obligatoires = [x["nom"] for _, x in champs if x["obligatoire"]]
    return {"bsonType": "object", "additionalProperties": False, **({"required": obligatoires} if obligatoires else {}),
            "properties": {x["nom"]: suite(p, x) for p, x in champs}, **_regles(poses, ici, "element")}


def _regles(poses: dict, chemin: str, ou: str) -> dict:
    return {"allOf": siennes} if (siennes := poses.get((chemin, ou))) else {}


def _schema(c: Collection, poses: dict) -> dict:
    def champ(chemin: str, x: dict) -> dict:
        if x.get("nature") == "objets":
            un = _objet(((f"{chemin}.{y['nom']}", y) for y in x["champs"]), poses, chemin, champ)
        else:
            t = x["type"]
            if t["base"] not in TYPES:
                raise ValueError(f"{c.nom}.{chemin} : type « {t['base']} » sans équivalent dans MongoDB")
            un = {**TYPES[t["base"]], **({"maxLength": int(t["longueur"])} if t["base"] == "texte" and t["longueur"] else {}),
                  **_regles(poses, chemin, "element")}
        if not x.get("multiple"):
            return un
        mini = x["min"] if "min" in x else int(x["obligatoire"])        # une liste de références obligatoire en a au moins une
        return {"bsonType": "array", **({"minItems": mini} if mini else {}), **({"maxItems": x["max"]} if x["max"] else {}), "items": un,
                **_regles(poses, chemin, "liste")}
    return _objet([("id", c.cle), *((x["nom"], x) for x in c.col["champs"])], poses, "", champ)


# --- $expr ------------------------------------------------------------------------------------
def _absent(ref: str) -> dict:
    return {"$eq": [{"$type": ref}, "missing"]}


def _tableau(ref: str) -> dict:
    """Jamais d'erreur de calcul sur une donnée du mauvais type : c'est `$jsonSchema` qui la refuse."""
    return {"$cond": [{"$isArray": [ref]}, ref, []]}


def _dans(c: Collection, listes: list[str], corps: Callable[[Callable[[str], str]], dict], devant: str = "$", boite: str = "") -> dict:
    """`corps` vrai pour le document ou, dans une liste, pour chacun de ses éléments. Il reçoit de quoi nommer un champ d'après son chemin."""
    def ref(chemin: str) -> str:
        return devant + c.reel(chemin).removeprefix(boite)
    if not listes:
        return corps(ref)
    var = f"e{listes[0].count('.')}"
    return {"$allElementsTrue": [{"$map": {"input": _tableau(ref(listes[0])), "as": var,
                                           "in": _dans(c, listes[1:], corps, f"$${var}.", f"{listes[0]}.")}}]}


def _en_expr(c: Collection, r: dict) -> dict | None:
    """Expression d'une règle que `$jsonSchema` ne sait pas écrire. Une valeur du plan passe par `$literal` : « $x » y reste un texte."""
    t = r["type"]
    if t == "comparaison":
        g, d = r["gauche"], r["droite"]
        _parent(c, [g, d])
        return _dans(c, c.listes(g), lambda ref: {"$or": [_absent(ref(g)), _absent(ref(d)), {OPERATEURS[r["operateur"]]: [ref(g), ref(d)]}]})
    if t == "intervalle":       # `minimum` ne juge que des nombres : dates et heures se comparent ici
        p, bornes = r["chemin"], [(op + ("" if r[f"{k}_exclu"] else "e"), r[k]) for k, op in (("min", "$gt"), ("max", "$lt")) if r[k] is not None]
        return _dans(c, c.listes(p), lambda ref: {"$or": [_absent(ref(p)), {
            "$and": [{op: [ref(p), {"$literal": litteral(v, c.base(p))}]} for op, v in bornes]}]})
    if t == "cle_tableau":
        return _cle_tableau(c, r)
    return None


def _cle_tableau(c: Collection, r: dict) -> dict:
    """Autant de valeurs différentes que d'éléments. Un élément sans l'un des champs, ou hors de la condition, ne compte pas."""
    liste, siens = r["chemin"], [f"$$x.{n}" for n in r["champs"]] or ["$$x"]
    for n in r["champs"]:
        c.champ(f"{liste}.{n}")

    def corps(ref: Callable[[str], str]) -> dict:
        compte = [{"$not": [_absent(x)]} for x in siens]
        if si := r.get("si"):
            p = si["chemin"]
            if p.startswith(f"{liste}."):
                x = f"$$x.{p.removeprefix(f'{liste}.')}"
            elif c.listes(p):
                raise ValueError(f"{r['nom']} : la condition porte sur {p}, dans une autre liste")
            else:
                x = f"${c.reel(p)}"
            compte.append({"$in": [x, [{"$literal": v} for v in _parmi(c, p, si["valeurs"])]]} if "valeurs" in si
                          else _absent(x) if si["vide"] else {"$not": [_absent(x)]})
        v = {"$map": {"input": {"$filter": {"input": _tableau(ref(liste)), "as": "x", "cond": {"$and": compte}}}, "as": "x", "in": siens}}
        return {"$let": {"vars": {"v": v}, "in": {"$eq": [{"$size": "$$v"}, {"$size": {"$setUnion": ["$$v", []]}}]}}}
    return _dans(c, c.listes(liste)[:-1], corps)


# --- index --------------------------------------------------------------------------------------
def _filtre(c: Collection, u: dict, version: int | None) -> dict:
    """`partialFilterExpression` : https://www.mongodb.com/docs/manual/core/index-partial/ admet l'égalité, `$exists: true`, `$type` et `$in`."""
    def present(chemin: str) -> dict:
        # Une liste vide existe, et l'index la compterait comme une valeur : seul un élément du bon type fait entrer le document.
        return {"$type": TYPES[c.base(chemin)]["bsonType"]} if c.champ(chemin).get("multiple") else {"$exists": True}
    out = {}
    if si := u.get("si"):
        p = si["chemin"]
        if c.listes(p) or si.get("vide"):
            raise ValueError(f"{u['nom']} : un index partiel ne sait pas écrire cette condition sur {p} ; donne à la règle la destination `application`")
        voulues = _parmi(c, p, si["valeurs"]) if "valeurs" in si else []
        # La page 5.0 cite `$in`, mais le serveur 5.0 le refuse : `_checkValidFilterExpressions`, dans
        # https://github.com/mongodb/mongo/blob/v5.0/src/mongo/db/catalog/index_catalog_impl.cpp
        if len(voulues) > 1 and version and version < 6:
            raise ValueError(f"{u['nom']} : une unicité limitée à plusieurs valeurs de {p} demande MongoDB 6.0 ou plus ; vise une version plus récente, "
                             "ou donne à la règle la destination `application`")
        out[c.reel(p)] = present(p) if not voulues else voulues[0] if len(voulues) == 1 else {"$in": voulues}
    if u["ignore_absents"]:
        for p in u["champs"]:
            if not c.toujours(p):
                out.setdefault(c.reel(p), present(p))
    return out


def _index(c: Collection, version: int | None) -> list[dict]:
    out = []
    for u in _tenues(c.col, "uniques"):
        filtre = _filtre(c, u, version)
        out.append({"name": u["nom"], "key": {c.reel(p): 1 for p in u["champs"]}, "unique": True, **({"partialFilterExpression": filtre} if filtre else {})})
    return out + [{"name": i["nom"], "key": {c.reel(f["chemin"]): 1 if f["sens"] == "croissant" else -1 for f in i["champs"]}} for i in c.col["index"]]


# --- script ---------------------------------------------------------------------------------------
def _majeure(mpd: dict) -> int | None:
    m = re.search(r"\d+", str(mpd.get("version") or ""))
    return int(m[0]) if m else None


def commandes(mpd: dict) -> list[dict]:
    """Commandes de base de données, en JSON étendu : création de chaque collection, puis ses index."""
    out = []
    for col in mpd["collections"]:
        c, poses, exprs = Collection(col), {}, []
        for r in _tenues(col, "regles"):
            if pose := _en_schema(c, r):
                if pose[0][0]:
                    c.champ(pose[0][0])
                poses.setdefault(pose[0], []).append({"description": r["nom"], **pose[1]})
            elif expr := _en_expr(c, r):
                exprs.append({"$expr": expr})
            else:
                raise ValueError(f"{r['nom']} ({r['type']}) : dite garantie par la base, et MongoDB ne sait pas l'écrire")
        schema = {"$jsonSchema": _schema(c, poses)}
        out.append({"create": c.nom, "validator": {"$and": [schema, *exprs]} if exprs else schema, "validationLevel": "strict", "validationAction": "error"})
        if index := _index(c, _majeure(mpd)):
            out.append({"createIndexes": c.nom, "indexes": index})
    return out


DEBUT = """// Schéma MongoDB, produit par SDD-DB. À jouer avec mongosh, sur la base visée :
//   mongosh "mongodb://hote:27017/ma_base" --file schema.mongodb.js
// Si l'une de ses collections existe déjà, il s'arrête sans rien changer. Il ne supprime jamais rien.
// S'il s'arrête en cours de route, les collections déjà créées restent, vides : retire-les avant de le relancer.
const voulues = %s;
const prises = db.getCollectionNames().filter((nom) => voulues.includes(nom));
if (prises.length > 0) {
  throw new Error("Arrêt, rien n'a été changé. Collections déjà présentes dans cette base : " + prises.join(", "));
}
const verifier = (reponse) => {
  if (!reponse || reponse.ok !== 1) {
    throw new Error("Arrêt avant la fin : " + ((reponse && reponse.errmsg) || "pas de réponse") +
      ". Les collections déjà créées par ce script restent, vides : retire-les avant de le relancer.");
  }
};
"""


def fichiers(mpd: dict) -> dict[str, str]:
    suite = [f"{OUVRE}{_js(c)}{FERME}" for c in commandes(mpd)]
    return {FICHIER: DEBUT % _js([c["nom"] for c in mpd["collections"]]) + "\n" + "\n\n".join(suite) + "\n"}


def decouper(script: str) -> list[str]:
    """Le JSON de chaque commande, relu dans le script livré : aucun retour à la ligne d'un texte n'y est écrit tel quel."""
    return re.findall(f"^{re.escape(OUVRE)}(.*?^}}){re.escape(FERME)}$", script, re.M | re.S)


def non_traduits(mpd: dict) -> list[str]:
    par_type: dict[str, list[str]] = {}
    vides = []
    for col in mpd["collections"]:
        for chemin, x in Collection(col).champs.items():
            if "type" in x:
                par_type.setdefault(x["type"]["base"], []).append(f"{col['nom']}.{chemin if chemin != 'id' else '_id'}")
            if x.get("multiple") and not x["obligatoire"]:
                vides.append(f"{col['nom']}.{chemin}")

    def ou(*types: str) -> str:
        return ", ".join(p for t in types for p in par_type.get(t, []))
    out = ["Validation : un compte qui a l'action `bypassDocumentValidation` (rôles `dbAdmin` et `restore`) peut écrire un document non conforme. "
           "L'application se connecte avec un compte qui ne l'a pas",
           "Donnée vide : la base refuse `null`. L'application n'écrit pas le champ, et le retire (`$unset`) pour vider une donnée",
           "Plusieurs écritures, tout ou rien : une transaction demande un jeu de réplicas de plusieurs nœuds, pas un serveur seul. À prévoir à l'installation"]
    if x := ou("decimal"):
        out.append(f"{x} : la base contrôle le type décimal, pas le nombre de chiffres, et n'écarte ni NaN ni l'infini. L'application arrondit et contrôle avant d'écrire")
    if x := ou("grand_entier", "flottant", "decimal"):
        out.append(f"{x} : le type est exact. L'application emploie le type du pilote (Long ou Int64, Double, Decimal128) ; un nombre écrit sous un autre type est refusé")
    if x := ou("date"):
        out.append(f"{x} : MongoDB n'a pas de date sans heure, et accepte une heure. L'application écrit minuit UTC")
    if x := ou("date_heure", "date_heure_fuseau"):
        out.append(f"{x} : un instant est gardé en UTC, à la milliseconde, sans son décalage. L'application convertit, et garde le décalage à part s'il compte")
    if "uuid" in par_type:
        out.append("Clés et références UUID : gardées en texte, en minuscules. L'application crée chaque UUID et l'écrit ainsi")
    if x := ou("json"):
        out.append(f"{x} : contenu JSON libre, sa structure n'est pas contrôlée. L'application la vérifie")
    if vides:
        out.append(f"{', '.join(vides)} : la base accepte une liste vide, comptée comme une absence. L'application n'écrit pas le champ")
    if x := ", ".join(f"{c['nom']}.{u['nom']}" for c in mpd["collections"] for u in c["uniques"] if u["garantie"] == "application"):
        out.append(f"{x} : unicité à programmer. La collection de réservations, un document dont `_id` est la valeur, n'est pas dans ce plan : l'application la crée")
    if x := ", ".join(r["nom"] for c in mpd["collections"] for r in c["regles"] if r["type"] == "maximum" and r["portee"] == "collection"):
        out.append(f"{x} : maximum à programmer. La collection de compteurs n'est pas dans ce plan : l'application la crée. Un compteur ajouté dans un document du "
                   "plan serait refusé, son validateur n'admettant aucun champ inconnu")
    if any(x["nature"] == "reference" for c in mpd["collections"] for _, x in parcourir(c["champs"])):
        out.append("Liens : la collection de verrous, un document par élément désigné, n'est pas dans ce plan : l'application la crée")
    return out


# --- essai sur une base jetable -----------------------------------------------------------------------
def disponible() -> tuple[bool, str]:
    """Ne télécharge rien : dit ce qui manque, et la commande que l'utilisateur peut lancer."""
    manque = []
    if pb := conteneur.manque(IMAGE):
        if not local.present("mongodb"):
            manque.append(f"{pb} ; et MongoDB n'est pas installé sur cette machine")
        elif not local.trouver("mongosh", "mongosh"):
            manque.append("mongosh n'est pas installé : c'est lui qui joue le script")
    try:
        import pymongo  # noqa: F401
    except ImportError:
        manque.append("pilote pymongo absent : pip install pymongo")
    return not manque, " ; ".join(manque)


def raisons(code: int | None, details: dict, voulu: list[dict]) -> set[tuple[str, str]]:
    """Règles enfreintes : ("nom", règle ou unicité), ou (clé de GARANTIES, chemin). Lues dans des codes et des noms, jamais dans une phrase."""
    out: set[tuple[str, str]] = set()
    if code == 11000:
        cles = list((details.get("keyPattern") or {}).items())
        siens = [("nom", i["name"]) for c in voulu if "indexes" in c for i in c["indexes"] if i.get("unique") and list(i["key"].items()) == cles]
        return set(siens) if cles != [("_id", 1)] else {("cle", "id")}
    if code != 121:
        return out
    genres = {"bsonType": "type", "maxLength": "longueur", "minItems": "minimum_imbrique", "maxItems": "maximum_imbrique", "pattern": "type"}

    def voir(x: Any, chemin: str) -> None:
        if isinstance(x, list):
            for y in x:
                voir(y, chemin)
        if not isinstance(x, dict):
            return
        if "description" in x:      # posée par ce module : le nom de la règle ; ce qui suit en est le détail
            out.add(("nom", x["description"]))
            return
        op, ici = x.get("operatorName"), f"{chemin}.{x['propertyName']}".lstrip(".") if "propertyName" in x else chemin
        if op == "$expr":
            out.add(("expr", json.dumps(x.get("specifiedAs"), sort_keys=True, default=str)))
        elif op == "required":
            out.update(("obligation", f"{ici}.{m}".lstrip(".")) for m in x.get("missingProperties", []))
        elif op == "additionalProperties":
            out.update(("structure_fermee", f"{ici}.{m}".lstrip(".")) for m in x.get("additionalProperties", []))
        elif op in genres:
            out.add((genres[op], ici))
        for k, y in x.items():
            if k not in ("specifiedAs", "consideredValue", "consideredValues"):
                voir(y, ici)
    voir(details.get("errInfo", {}).get("details", {}), "")
    return out


def _bson(type_: dict, v: Any) -> Any:
    """Valeur neutre d'un cas, telle que le pilote doit l'écrire. ValueError : elle part telle quelle, la base la jugera."""
    from bson import Decimal128, Int64, ObjectId
    base = type_["base"]
    if base == "json":
        return json.loads(v) if isinstance(v, str) else v
    if base == "binaire":
        return bytes.fromhex(v)
    if base == "natif":
        return ObjectId(v) if re.fullmatch("[0-9a-f]{24}", str(v)) else v
    x = valeurs.lire(v, base)
    if base in ("entier", "grand_entier"):
        if x != x.to_integral_value():
            raise ValueError(f"{v} n'est pas entier")
        return int(x) if base == "entier" else Int64(int(x))
    if base in ("decimal", "flottant"):
        try:
            return Decimal128(x) if base == "decimal" else float(x)
        except ArithmeticError as exc:      # plus de 34 chiffres
            raise ValueError(str(exc)) from exc
    if base == "heure":
        return x.isoformat()
    if base in valeurs.INSTANTS:
        return x if isinstance(x, dt.datetime) else dt.datetime.combine(x, dt.time())
    return v if base in ("booleen", "texte") else str(x).lower()


def essayer(fichiers: dict[str, str], mpd: dict, exemples: dict) -> Essai:
    """Joué sur mongo:8.0 par tests/test_documents_reels.py."""
    try:
        import pymongo
        from bson import json_util
        options = json_util.JSONOptions(tz_aware=False)     # le pilote relit les dates ainsi
    except ImportError as exc:
        raise BaseIndisponible("pilote pymongo absent") from exc
    from moteur import cas_documents

    def ouvrir(c: conteneur.Conteneur) -> Any:
        return pymongo.MongoClient("127.0.0.1", c.port, username="root", password=c.mot_de_passe, serverSelectionTimeoutMS=3000)

    def pret(c: conteneur.Conteneur) -> None:
        with ouvrir(c) as x:
            x.admin.command("ping")
    c = conteneur.demarrer("mongodb", IMAGE, 27017, "MONGO_INITDB_ROOT_PASSWORD", pret, env={"MONGO_INITDB_ROOT_USERNAME": "root"},
                           tmpfs="/data/db:size=1g", memoire="1536m")      # MongoDB refuse un index sous 500 Mo libres
    script, essai = fichiers[FICHIER], Essai(non_verifies=["lectures : non jouées, et aucun plan d'exécution relu"])
    if _majeure(mpd) not in (None, 8):
        essai.non_verifies.append(f"version visée {mpd['version']} : l'essai se fait sur {IMAGE}")
    voulu = [json_util.loads(x, json_options=options) for x in decouper(script)]
    noms = {json.dumps(e, sort_keys=True, default=str): r["nom"] for col in mpd["collections"] for r in _tenues(col, "regles")
            if not _en_schema(Collection(col), r) for e in [json_util.loads(json.dumps({"$expr": _en_expr(Collection(col), r)}), json_options=options)]}
    client, bases = ouvrir(c), []

    def neuve() -> str:
        bases.append(f"sddm_{secrets.token_hex(8)}")
        return bases[-1]

    def mongosh(base: str) -> subprocess.CompletedProcess:
        """Le script livré, dans le client officiel : c'est lui que l'utilisateur lancera."""
        if c.nom == conteneur.LOCAL:
            with tempfile.TemporaryDirectory(prefix="sddm-") as d:
                (Path(d) / "script.js").write_bytes(script.encode())
                return subprocess.run([local.trouver("mongosh", "mongosh"), f"mongodb://127.0.0.1:{c.port}/{base}", "--quiet", "-u", "root", "-p", c.mot_de_passe,
                                       "--authenticationDatabase", "admin", "--file", str(Path(d) / "script.js")], capture_output=True, timeout=120)
        return subprocess.run(["docker", "exec", "-i", c.nom, "sh", "-c", 'cat > "/tmp/$0.js" && mongosh "mongodb://127.0.0.1:27017/$0" --quiet -u root '
                               '-p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --file "/tmp/$0.js"', base],
                              input=script.encode(), capture_output=True, timeout=120)
    try:
        base = neuve()
        if (r := mongosh(base)).returncode != 0:
            essai.problemes.append(f"script refusé : {(r.stderr or r.stdout).decode(errors='replace').strip()[:500]}")
            return essai
        essai.problemes += _relire(client[base], voulu)
        if mongosh(base).returncode == 0:
            essai.problemes.append("script relancé sur la même base : il devait s'arrêter")
        for cas in cas_documents.traduire(mpd, exemples, GARANTIES):
            if cas.prevu in ("sans_objet", "non_joue"):
                essai.cas[cas.id] = (cas.prevu, cas.raison)
                continue
            db = client[neuve()]
            for commande in voulu:
                db.command(commande)
            essai.cas[cas.id] = _jouer(db, mpd, cas, voulu, noms, cas_documents, pymongo.errors.PyMongoError)
            client.drop_database(db.name)
    finally:
        for b in bases:
            client.drop_database(b)
        client.close()
    return essai


def _relire(db: Any, voulu: list[dict]) -> list[str]:
    """Structure réelle, comparée à chaque commande du script."""
    reelles, pb = {x["name"]: x["options"] for x in db.list_collections()}, []
    for c in voulu:
        if "create" in c:
            if any(reelles.get(c["create"], {}).get(k) != c[k] for k in ("validator", "validationLevel", "validationAction")):
                pb.append(f"{c['create']} : validateur relu différent du script")
            continue
        lus = {i["name"]: i for i in db[c["createIndexes"]].list_indexes()}
        for i in c["indexes"]:
            lu = lus.get(i["name"], {})
            if list(dict(lu.get("key", {})).items()) != list(i["key"].items()) or any(lu.get(k) != i.get(k) for k in ("unique", "partialFilterExpression")):
                pb.append(f"{i['name']} : index relu différent du script")
    return pb


def _jouer(db: Any, mpd: dict, cas: Any, voulu: list[dict], noms: dict[str, str], cas_documents: Any, erreur: type[Exception]) -> tuple[str, str]:
    operations = [*cas.preparation, *cas.operations]
    for n, o in enumerate(operations):
        try:
            cle = _bson(cas_documents.type_cle(mpd, o.collection), o.cle)
        except ValueError:
            cle = o.cle
        vers = db[o.collection]
        try:
            if o.genre == "inserer":
                vers.insert_one({"_id": cle, **cas_documents.convertir(mpd, o.collection, o.document, _bson)})
            elif o.genre == "modifier":
                poser = cas_documents.convertir(mpd, o.collection, o.poser, _bson)
                touches = vers.update_one({"_id": cle}, {k: v for k, v in (("$set", poser), ("$unset", dict.fromkeys(o.retirer, ""))) if v}).matched_count
            else:
                touches = vers.delete_one({"_id": cle}).deleted_count
            if o.genre != "inserer" and not touches:
                return "echec", f"{o.genre} dans {o.collection} : aucun document trouvé"
        except (erreur, OverflowError) as exc:      # le second : un entier au-delà de 64 bits, refusé par le pilote
            code = getattr(exc, "code", None)
            lues = {("nom", noms.get(y, "règle inconnue")) if x == "expr" else (x, y) for x, y in raisons(code, getattr(exc, "details", None) or {}, voulu)}
            dit = f"code {code} : {', '.join(sorted(f'{x} {y}' for x, y in lues)) or 'raison non lue'}"
            if cas.prevu != "refuse" or n < len(operations) - 1:
                return "echec", f"{o.genre} dans {o.collection} refusé, {dit}"
            attendues = {("nom", v.nom) if v.nom else (v.genre, v.chemin) for v in cas.vise}
            attendues |= {("obligation", v.chemin) for v in cas.vise if v.genre == "minimum_imbrique"}      # une liste vide s'écrit absente
            return ("refuse", dit) if attendues & lues else ("echec", f"refusé pour une autre raison, {dit}")
    if cas.prevu == "refuse":
        return "echec", "la base accepte ce qu'elle devait refuser"
    return cas.prevu, cas.raison
