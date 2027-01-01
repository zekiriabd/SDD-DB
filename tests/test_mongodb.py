"""Traducteur MongoDB, SANS MongoDB : aucun test d'ici ne prouve que la base accepte ce script, ni qu'elle refuse un document. Les essais réels sont dans test_documents_reels.py.

Le script est vérifié par `node --check`, puis joué dans Node avec un faux `db` qui note les commandes. Le sens des validateurs est jugé par un petit
évaluateur écrit ici d'après la documentation (`valide`) : il attrape une règle mal écrite, pas un écart de MongoDB à sa documentation.
"""
import copy
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from itertools import product
from types import SimpleNamespace

import pytest

from moteur import commun, controles, dialectes_documents, documents, projet as pilote
from moteur.dialectes_documents import base, mongodb
from test_contraintes import CAS as CAS_PRETS, DICO, MCD, att, ctr, ent, rel
from test_documents import commandes, decisions, lien, monde
from test_parcours import p  # noqa: F401
from test_parcours_nosql import genere
from test_specialisations import CAS as CAS_SOUS_TYPES, CLIENT, MONDES, cas, pose, spe
from test_specialisations import monde as monde_sous_types

NODE = shutil.which("node")
U = "00000000-0000-4000-8000-00000000000"
JOUR = dt.datetime(2026, 1, 1)
FAUX = """
const fs = require("fs"), vm = require("vm");
const [, , script, presentes, refusee] = process.argv, vues = [];
const db = {getCollectionNames: () => JSON.parse(presentes),
            runCommand: (c) => { vues.push(c); return vues.length === Number(refusee) ? {ok: 0, errmsg: "non"} : {ok: 1}; }};
let erreur = null;
try { vm.runInNewContext(fs.readFileSync(script, "utf8"), {db, EJSON: {deserialize: (x) => JSON.parse(JSON.stringify(x))}}); }
catch (e) { erreur = e.message; }
process.stdout.write(JSON.stringify({vues, erreur}));
"""


class Long(int):
    """Entier sur 64 bits."""


def plan(mcd, dico, dec, lectures=()):
    mpd = documents.construire(dico, {"regles": []}, mcd, {"lectures": list(lectures)}, dec)
    assert controles.schema("mpd-documents", mpd) == []
    return mpd


def prets():
    liens = [lien(f"REL-00{n}", "referencer") for n in (1, 2, 3)] + [lien("REL-004", "imbriquer", dans="ENT-001", max=5, nom="reservations")]
    return plan(MCD, DICO, decisions(*liens))


def sous_types(nom):
    return plan(*MONDES[nom], decisions(lien("REL-001", "referencer")))


# Un seul niveau : les cas du dépôt n'y disent pas de cadre, que le second niveau, total, exigerait.
PLANS = {"un niveau": lambda: plan(*monde_sous_types(spe()), decisions(lien("REL-001", "referencer"))), "commandes": lambda: plan(*commandes()), "prets": prets, **{n: lambda n=n: sous_types(n) for n in MONDES}}


def jouer(tmp_path, script, presentes=(), refusee=0):
    if NODE is None:
        pytest.skip("Node absent")
    f, faux = tmp_path / "schema.mongodb.js", tmp_path / "faux.cjs"
    f.write_text(script, encoding="utf-8"), faux.write_text(FAUX, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    r = subprocess.run([NODE, str(faux), str(f), json.dumps(list(presentes)), str(refusee)], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def script_de(mpd):
    return mongodb.fichiers(mpd)[mongodb.FICHIER]


def validateur(mpd, nom):
    return next(c["validator"] for c in mongodb.commandes(mpd) if c.get("create") == nom)


def index(mpd, nom):
    return {i["name"]: i for c in mongodb.commandes(mpd) if c.get("createIndexes") == nom for i in c["indexes"]}


# --- évaluateur, d'après la documentation --------------------------------------------------------
ALIAS = [(bool, "bool"), (Long, "long"), (int, "int"), (float, "double"), (Decimal, "decimal"), (str, "string"), (dt.datetime, "date"), (bytes, "binData"),
         (dict, "object"), (list, "array"), (type(None), "null")]


def alias(v):
    return next(nom for t, nom in ALIAS if isinstance(v, t))


def lu(x):
    if isinstance(x, dict):
        if "$numberDecimal" in x:
            return Decimal(x["$numberDecimal"])
        if "$date" in x:
            return dt.datetime.fromisoformat(x["$date"]).replace(tzinfo=None)
        return {k: lu(v) for k, v in x.items()}
    return [lu(v) for v in x] if isinstance(x, list) else x


def egal(a, b):
    return isinstance(a, bool) == isinstance(b, bool) and a == b


def schema_ok(s, v):
    return not defauts(s, v)


def defauts(s, v):
    """Règles non satisfaites, dans la forme que la documentation montre pour l'erreur."""
    nombre = isinstance(v, (int, float, Decimal)) and not isinstance(v, bool)
    juges = {
        "bsonType": lambda x: alias(v) in ([x] if isinstance(x, str) else x), "enum": lambda x: any(egal(lu(y), v) for y in x),
        "allOf": lambda x: all(schema_ok(y, v) for y in x), "anyOf": lambda x: any(schema_ok(y, v) for y in x),
        "oneOf": lambda x: sum(schema_ok(y, v) for y in x) == 1, "not": lambda x: not schema_ok(x, v),
        "maxLength": lambda x: not isinstance(v, str) or len(v) <= x, "pattern": lambda x: not isinstance(v, str) or re.search(x, v) is not None,
        "minimum": lambda x: not nombre or (v > lu(x) if s.get("exclusiveMinimum") else v >= lu(x)),
        "maximum": lambda x: not nombre or (v < lu(x) if s.get("exclusiveMaximum") else v <= lu(x)),
        "required": lambda x: not isinstance(v, dict) or all(k in v for k in x),
        "properties": lambda x: not isinstance(v, dict) or all(schema_ok(y, v[k]) for k, y in x.items() if k in v),
        "additionalProperties": lambda x: x or not isinstance(v, dict) or not set(v) - set(s["properties"]),
        "items": lambda x: not isinstance(v, list) or all(schema_ok(x, y) for y in v),
        "minItems": lambda x: not isinstance(v, list) or len(v) >= x, "maxItems": lambda x: not isinstance(v, list) or len(v) <= x,
        "uniqueItems": lambda x: not isinstance(v, list) or all(not egal(a, b) for i, a in enumerate(v) for b in v[:i])}
    dit = lambda y: {k: y[k] for k in ("description",) if k in y}  # noqa: E731
    suites = {
        "properties": lambda x: {"propertiesNotSatisfied": [{"propertyName": k, **dit(y), "details": d} for k, y in x.items() if k in v and (d := defauts(y, v[k]))]},
        "items": lambda x: next({"itemIndex": i, "details": d} for i, y in enumerate(v) if (d := defauts(x, y))),
        "allOf": lambda x: {"schemasNotSatisfied": [{"index": i, **dit(y), "details": d} for i, y in enumerate(x) if (d := defauts(y, v))]},
        "required": lambda x: {"missingProperties": [k for k in x if k not in v]}, "additionalProperties": lambda x: {"additionalProperties": sorted(set(v) - set(s["properties"]))}}
    return [{"operatorName": k, **suites.get(k, lambda x: {"specifiedAs": {k: x}})(x)} for k, x in s.items()  # noqa: B023
            if k not in ("description", "exclusiveMinimum", "exclusiveMaximum") and not juges[k](x)]


ABSENT = object()


def reunion(l):
    return [x for i, x in enumerate(l) if x not in l[:i]]


def expr(e, v):
    """`v` : variables, dont la racine sous « »."""
    if isinstance(e, str) and e.startswith("$"):
        var, _, chemin = e[2:].partition(".") if e.startswith("$$") else ("", "", e[1:])
        x = v[var]
        for k in filter(None, chemin.split(".")):
            x = x.get(k, ABSENT) if isinstance(x, dict) else ABSENT
        return x
    if isinstance(e, list):
        return [None if (x := expr(y, v)) is ABSENT else x for y in e]
    if not isinstance(e, dict):
        return e
    (op, a), = e.items()
    if op == "$literal":
        return lu(a)
    if op == "$map":
        return [expr(a["in"], {**v, a["as"]: x}) for x in expr(a["input"], v)]
    if op == "$filter":
        return [x for x in expr(a["input"], v) if expr(a["cond"], {**v, a["as"]: x})]
    if op == "$let":
        return expr(a["in"], {**v, **{k: expr(x, v) for k, x in a["vars"].items()}})
    if op == "$cond":
        return expr(a[1] if expr(a[0], v) else a[2], v)
    if op == "$or":
        return any(expr(x, v) for x in a)
    if op == "$and":
        return all(expr(x, v) for x in a)
    if op in ("$type", "$size"):
        x = expr(a, v)
        return len(x) if op == "$size" else "missing" if x is ABSENT else alias(x)
    args = [expr(x, v) for x in a]
    return {"$not": lambda x: not x, "$isArray": lambda x: isinstance(x, list), "$allElementsTrue": all,
            "$setUnion": lambda *l: reunion([y for z in l for y in z]),
            "$in": lambda x, l: any(egal(x, y) for y in l), "$eq": lambda x, y: x == y, "$ne": lambda x, y: x != y, "$lt": lambda x, y: x < y,
            "$lte": lambda x, y: x <= y, "$gt": lambda x, y: x > y, "$gte": lambda x, y: x >= y}[op](*args)


def valide(validator, doc):
    return all(schema_ok(c["$jsonSchema"], doc) if "$jsonSchema" in c else expr(c["$expr"], {"": doc}) for c in validator.get("$and", [validator]))


def verdicts(mpd, nom, depart, *cas):
    """Chaque cas : ce qui change dans un document juste (None : champ absent), et s'il doit passer."""
    v = validateur(mpd, nom)
    assert valide(v, depart)
    for change, attendu in cas:
        doc = {k: x for k, x in {**copy.deepcopy(depart), **change}.items() if x is not None}
        assert valide(v, doc) is attendu, change


# --- script ------------------------------------------------------------------------------------------
def test_contrat():
    assert base.defauts("mongodb", mongodb) == [] and base.mal_nommes("mongodb", [mongodb.FICHIER]) == []
    assert set(mongodb.GARANTIES) == set(base.GARANTIES_CLES)


def champs_du_plan(champs):
    return {x["nom"]: champs_du_plan(x["champs"]) if x["nature"] == "objets" else x["type"]["base"] for x in champs}


def champs_captures(s):
    s = s.get("items", s)
    if "properties" in s:
        assert s["additionalProperties"] is False and s["bsonType"] == "object"
        return {k: champs_captures(x) for k, x in s["properties"].items()}
    return s["bsonType"]


BSON = {"texte": "string", "entier": "int", "grand_entier": "long", "decimal": "decimal", "date": "date", "uuid": "string"}


@pytest.mark.parametrize("nom", PLANS)
def test_le_script_joue_dans_node_dit_ce_que_dit_le_plan(tmp_path, nom):
    mpd = PLANS[nom]()
    avant, script = copy.deepcopy(mpd), script_de(mpd)
    assert script == script_de(mpd) and mpd == avant
    r = jouer(tmp_path, script)
    assert r["erreur"] is None and r["vues"] == mongodb.commandes(mpd) == [json.loads(x) for x in mongodb.decouper(script)]
    crees = {c["create"]: c for c in r["vues"] if "create" in c}
    assert list(crees) == [c["nom"] for c in mpd["collections"]]
    traduire = lambda x: {k: traduire(v) for k, v in x.items()} if isinstance(x, dict) else BSON[x]  # noqa: E731
    for col in mpd["collections"]:
        c = crees[col["nom"]]
        assert (c["validationLevel"], c["validationAction"]) == ("strict", "error")
        parties = c["validator"].get("$and", [c["validator"]])
        schema = parties[0]["$jsonSchema"]
        assert champs_captures(schema) == {"_id": "string", **traduire(champs_du_plan(col["champs"]))}
        assert schema["required"] == ["_id", *(x["nom"] for x in col["champs"] if x["obligatoire"])]
        # Chaque règle tenue par la base est posée, une fois ; aucune autre ne l'est.
        posees = re.findall(r'"description": "([^"]+)"', json.dumps(schema, ensure_ascii=False))
        tenues = [x for x in col["regles"] if x["garantie"] == "base"]
        assert len(posees) + len(parties) - 1 == len(tenues) and set(posees) <= {x["nom"] for x in tenues}
        faits = [i for x in r["vues"] if x.get("createIndexes") == col["nom"] for i in x["indexes"]]
        assert [(i["name"], list(i["key"].items())) for i in faits if i.get("unique")] == [
            (u["nom"], [(p, 1) for p in u["champs"]]) for u in col["uniques"] if u["garantie"] == "base"]
        assert [(i["name"], list(i["key"].items())) for i in faits if not i.get("unique")] == [
            (i["nom"], [(f["chemin"], 1 if f["sens"] == "croissant" else -1) for f in i["champs"]]) for i in col["index"]]


def test_relance_et_erreur_en_route(tmp_path):
    script = script_de(PLANS["commandes"]())
    r = jouer(tmp_path, script, ["autre", "commande"])
    assert r["vues"] == [] and "rien n'a été changé" in r["erreur"] and "commande" in r["erreur"] and "autre" not in r["erreur"]
    assert jouer(tmp_path, script, ["autre"])["erreur"] is None
    r = jouer(tmp_path, script, refusee=2)
    assert len(r["vues"]) == 2 and "Arrêt avant la fin : non" in r["erreur"]
    assert not re.search(r"drop|delete|remove|collMod", script)


def test_aucun_texte_ne_sort_de_sa_place(tmp_path):
    mechants = ['"})));process.exit(3);//', "`${1}`", "\u2028\u202e\ud800", "a\n})));\nb", "$nom_x", "*/ é"]
    mcd, dico = monde(contraintes=[ctr(1, "valeurs", attribut="ATT-001", valeurs=mechants)])
    mpd = plan(mcd, dico, decisions(lien("REL-001", "referencer")))
    mpd["collections"][0]["nom"] = 'x"\n});process.exit(3);//'
    script = script_de(mpd)
    r = jouer(tmp_path, script)
    assert r["erreur"] is None and r["vues"] == mongodb.commandes(mpd) and len(mongodb.decouper(script)) == len(r["vues"])
    script.encode("utf-8")
    assert not re.search("[\u2028\u202e]", script)
    assert r["vues"][0]["validator"]["$jsonSchema"]["properties"]["nom_x"]["allOf"][0]["enum"] == mechants


@pytest.mark.parametrize("nom, collection", [("a$b", False), ("a.b", False), ("__proto__", False), ("", False), ("system.x", True), ("a$b", True), ("", True)])
def test_noms_refuses(nom, collection):
    mpd = PLANS["commandes"]()
    (mpd["collections"][0] if collection else mpd["collections"][0]["champs"][0])["nom"] = nom
    with pytest.raises(ValueError, match="nom (refusé|impossible)"):
        mongodb.fichiers(mpd)


def test_un_chemin_inconnu_n_est_jamais_ecrit():
    mpd = PLANS["commandes"]()
    mpd["collections"][1]["index"][0]["champs"][0]["chemin"] = "$where"
    with pytest.raises(ValueError, match="n'est pas un champ"):
        mongodb.fichiers(mpd)


# --- sens des validateurs ------------------------------------------------------------------------------
LIGNE = {"rang": 1, "quantite": 2, "prix_unitaire": Decimal("6.90"), "produit_id": U + "1", "libelle_produit": "Thé"}
COMMANDE = {"_id": U + "0", "numero_commande": "C1", "date_commande": JOUR, "statut_commande": "brouillon", "client_id": U + "2", "nom_client": "Zoé", "lignes": [LIGNE]}


def test_types_obligations_et_bornes():
    verdicts(PLANS["commandes"](), "commande", COMMANDE,
             ({"_id": None}, False), ({"_id": "abc"}, False), ({"_id": (U + "0").replace("a", "A") + "\n"}, False), ({"numero_commande": None}, False),
             ({"numero_commande": 5}, False), ({"inconnu": 1}, False), ({"remise": Decimal(20)}, True), ({"remise": Decimal("20.01")}, False),
             ({"remise": 5}, False), ({"remise": Decimal(-1)}, False), ({"numero_commande": "é" * 20}, True), ({"numero_commande": "é" * 21}, False),
             ({"date_commande": "2026-01-01"}, False), ({"statut_commande": "perdue"}, False), ({"statut_commande": "validée"}, True),
             ({"lignes": []}, False), ({"lignes": None}, False), ({"lignes": [{**LIGNE, "rang": n} for n in range(200)]}, True),
             ({"lignes": [{**LIGNE, "rang": n} for n in range(201)]}, False), ({"lignes": [{**LIGNE, "quantite": 0}]}, False),
             ({"lignes": [{**LIGNE, "x": 0}]}, False), ({"lignes": [LIGNE, {**LIGNE, "rang": 2}]}, True), ({"lignes": [LIGNE, LIGNE]}, False),
             ({"lignes": [{k: v for k, v in LIGNE.items() if k != "rang"}]}, False))
    # Absent et null sont deux choses : une donnée facultative peut manquer, jamais valoir null.
    v = validateur(PLANS["commandes"](), "commande")
    assert valide(v, COMMANDE) and not valide(v, {**COMMANDE, "remise": None})


PRET = {"_id": U + "0", "reference": "P-0001", "etat": "en cours", "sorti_le": JOUR, "exemplaire_id": U + "1", "adherent_id": U + "2"}


def test_regles_entre_champs():
    mpd = PLANS["prets"]()
    depart = {k: v for k, v in PRET.items()}
    assert {x["nom"] for x in next(c for c in mpd["collections"] if c["nom"] == "pret")["champs"]} >= set(depart) - {"_id"}
    verdicts(mpd, "pret", depart,
             ({"etat": "rendu"}, False), ({"etat": "rendu", "rendu_le": JOUR}, True), ({"rendu_le": JOUR}, False),
             ({"service_id": U + "3"}, False), ({"adherent_id": None}, False), ({"adherent_id": None, "service_id": U + "3"}, True),
             ({"reference": "AB/x9Z"}, True), ({"reference": "P-00012"}, False), ({"reference": "xP-0001"}, False), ({"reference": "P-0001\n"}, False),
             ({"sorti_le": dt.datetime(2019, 12, 31)}, False), ({"sorti_le": dt.datetime(2030, 12, 31)}, True), ({"sorti_le": dt.datetime(2031, 1, 1)}, False),
             ({"adherent_id": None, "service_id": U + "3", "suspendu_le": JOUR}, False), ({"suspendu_le": JOUR}, True))


@pytest.mark.parametrize("nom, cas", [
    ("deux niveaux", [(["client"], True), (["enseignant"], True), (["client", "enseignant"], False), ([], True)]),
    ("XT", [([], False), (["client"], True), (["client", "enseignant"], False)]), ("T", [([], False), (["client", "enseignant"], True)]),
    ("libre", [([], True), (["client", "enseignant"], True)]),
    ("donnee", [(["client"], True), (["enseignant"], False), ([], False)]), ("donnee facultative", [(["client"], True), (["enseignant"], False), ([], True)])])
def test_sous_types(nom, cas):
    objets = {"client": {"siret": "S1", "etat": "ouvert"}, "enseignant": {"matiere": "maths", **({"cadre": {"prime": 3}} if nom == "deux niveaux" else {})}}
    mpd = sous_types(nom)
    v = validateur(mpd, "personne")
    for presents, attendu in cas:
        assert valide(v, {"_id": U + "1", "nom": "Zoé", "sorte": "cli", **{k: objets[k] for k in presents}}) is attendu, presents
    if nom == "deux niveaux":       # une règle entre les champs d'un objet imbriqué se juge dans cet objet
        assert not valide(v, {"_id": U + "1", "nom": "Zoé", "sorte": "x", "enseignant": {"matiere": "maths"}})


def imbrique(*contraintes, **types):
    """X contient jusqu'à 5 Y : nom y, note (entier, facultative), z et t."""
    mcd, dico = monde(contraintes=contraintes)
    mcd["entites"][1]["attributs"] += ["ATT-003", "ATT-004", "ATT-005"]
    for n in (3, 4, 5):
        dico["donnees"][n - 1] |= {"obligatoire": False, **types.get(f"a{n}", {})}
    return plan(mcd, dico, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=5)))


def y(**k):
    return {"nom_y": "a", **k}


def test_comparaison_dans_une_liste():
    dates = {"type": "date", "longueur": None}
    mpd = imbrique(ctr(1, "comparaison", gauche="ATT-004", operateur="<", droite="ATT-005"), a4=dates, a5=dates)
    fin = JOUR + dt.timedelta(1)
    verdicts(mpd, "x", {"_id": U + "1", "nom_x": "a"}, ({"y": [y(nom_z=JOUR, nom_t=fin)]}, True), ({"y": [y(nom_z=JOUR)]}, True), ({"y": []}, True),
             ({"y": [y(nom_z=JOUR, nom_t=fin), y(nom_z=fin, nom_t=fin)]}, False), ({"y": "pas une liste"}, False))


def test_heure_dans_une_liste():
    mpd = imbrique(ctr(1, "intervalle", attribut="ATT-004", min="08:00", max="12:00", max_exclu=True), a4={"type": "heure", "longueur": None})
    verdicts(mpd, "x", {"_id": U + "1", "nom_x": "a"}, *(({"y": [y(), y(nom_z=h)]}, ok) for h, ok in (
        ("08:00:00", True), ("11:59:59.500000", True), ("12:00:00", False), ("07:59:59", False), ("08:00", False), ("25:00:00", False), ("08:00:00.000000", False))))


@pytest.mark.parametrize("si, cas", [
    (None, [([y(), y()], False), ([y(), y(nom_y="b")], True)]),
    ({"attribut": "ATT-003", "valeurs": [1, 2]}, [([y(), y()], True), ([y(note=1), y(note=2)], False), ([y(note=1), y(note=3)], True)]),
    ({"attribut": "ATT-003", "vide": True}, [([y(), y()], False), ([y(), y(note=1)], True)]),
    ({"attribut": "ATT-003", "vide": False}, [([y(), y()], True), ([y(note=1), y(note=5)], False)])])
def test_unicite_dans_une_liste(si, cas):
    mpd = imbrique(ctr(1, "unique", attributs=["REL-001", "ATT-002"], **({"si": si} if si else {})))
    v = validateur(mpd, "x")
    for liste, attendu in cas:
        assert valide(v, {"_id": U + "1", "nom_x": "a", "y": liste}) is attendu, liste


def test_un_texte_qui_ressemble_a_un_chemin_reste_un_texte():
    mpd = imbrique(ctr(1, "unique", attributs=["REL-001", "ATT-002"], si={"attribut": "ATT-004", "valeurs": ["$nom_x"]}))
    v = validateur(mpd, "x")
    assert not valide(v, {"_id": U + "1", "nom_x": "a", "y": [y(nom_z="$nom_x")] * 2}) and valide(v, {"_id": U + "1", "nom_x": "a", "y": [y(nom_z="a")] * 2})


def test_liste_de_references():
    mpd = plan(*monde("0,n", "1,n"), decisions(lien("REL-001", "referencer", dans="ENT-002", max=2)))
    verdicts(mpd, "y", {"_id": U + "1", "nom_y": "a", "x_id": [U + "1"]}, ({"x_id": []}, False), ({"x_id": [U + "1", U + "2"]}, True),
             ({"x_id": [U + "1", U + "1"]}, False), ({"x_id": [U + str(n) for n in range(3)]}, False), ({"x_id": ["x"]}, False))


def test_une_liste_vide_compte_comme_absente():
    mcd, dico = monde("0,n", "0,n", contraintes=[ctr(1, "exclusion", elements=["REL-001/ENT-002", "ATT-003"], mode="exactement_un")])
    mcd["entites"][0]["attributs"].append("ATT-003")
    dico["donnees"][2]["obligatoire"] = False
    mpd = plan(mcd, dico, decisions(lien("REL-001", "referencer", dans="ENT-001", max=3)))
    verdicts(mpd, "x", {"_id": U + "1", "nom_x": "a", "note": 1}, ({"y_id": []}, True), ({"y_id": [U + "1"]}, False), ({"note": None, "y_id": []}, False),
             ({"note": None, "y_id": [U + "1"]}, True))


def test_nombre_maximum_dans_une_liste():
    mcd, dico = monde(contraintes=[ctr(1, "maximum", association="REL-001", max=2)])
    mpd = plan(mcd, dico, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=2)))
    verdicts(mpd, "x", {"_id": U + "1", "nom_x": "a"}, ({"y": [{"nom_y": "a"}, {"nom_y": "b"}]}, True), ({"y": [{"nom_y": c} for c in "abc"]}, False))
    assert "mx_x_y" in json.dumps(validateur(mpd, "x"))


@pytest.mark.parametrize("type_, attendu, bon, faux", [
    ("entier", "int", 5, Long(5)), ("grand_entier", "long", Long(5), 5.0), ("decimal", "decimal", Decimal(1), 1.0), ("flottant", "double", 1.5, Decimal(1)),
    ("booleen", "bool", True, 1), ("date", "date", JOUR, "2026-01-01"), ("date_heure", "date", JOUR, 0), ("date_heure_fuseau", "date", JOUR, 0),
    ("heure", "string", "08:00:00", "8h"), ("uuid", "string", U + "1", "x"), ("binaire", "binData", b"1", "1"), ("json", ["object", "array"], {"a": [None]}, "{}"),
    ("texte", "string", "a", 1)])
def test_types(type_, attendu, bon, faux):
    mpd = imbrique(a4={"type": type_, "longueur": None})
    s = validateur(mpd, "x")["$jsonSchema"]["properties"]["y"]["items"]["properties"]["nom_z"]
    assert s["bsonType"] == attendu and "maxLength" not in s and schema_ok(s, bon) and not schema_ok(s, faux) and not schema_ok(s, None)


def test_cle_native_et_cle_metier():
    mcd, dico = monde(contraintes=[ctr(1, "valeurs", attribut="ATT-001", valeurs=["a", "b"])])
    mpd = plan(mcd, dico, decisions(lien("REL-001", "referencer"), cle_primaire={"strategie": "natif", "exceptions": {"ENT-001": "metier"}}))
    x, y_ = (validateur(mpd, n)["$jsonSchema"]["properties"] for n in "xy")
    assert x["_id"]["maxLength"] == 20 and x["_id"]["allOf"][0]["enum"] == ["a", "b"] and "id" not in x
    assert y_["_id"] == {"bsonType": "objectId"} and y_["x_id"] == {"bsonType": "string", "maxLength": 20}


def test_regle_et_index_sur_la_cle():
    mcd, dico = monde(contraintes=[ctr(1, "comparaison", gauche="ATT-001", operateur="<>", droite="ATT-004")])
    mcd["entites"][0]["attributs"].append("ATT-004")
    dec = decisions(lien("REL-001", "referencer"), cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}},
                    index=[{"table": "ENT-001", "attributs": ["ATT-004", "ATT-001"], "justification": "essai"}])
    mpd = plan(mcd, dico, dec)
    verdicts(mpd, "x", {"_id": "a", "nom_z": "b"}, ({"nom_z": "a"}, False))
    assert [i["key"] for i in index(mpd, "x").values()] == [{"nom_z": 1, "_id": 1}]


@pytest.mark.parametrize("v, type_, attendu", [
    (5, "entier", 5), (5.0, "decimal", 5), ("1.50", "decimal", {"$numberDecimal": "1.5"}), (2 ** 40, "grand_entier", {"$numberDecimal": str(2 ** 40)}),
    (0.1, "flottant", 0.1), ("2026-01-02", "date", {"$date": "2026-01-02T00:00:00.000Z"}), ("oui", "booleen", True),
    ("2026-01-02T01:00:00+02:00", "date_heure_fuseau", {"$date": "2026-01-01T23:00:00.000Z"}), ("08:30", "heure", "08:30:00"), ("$a", "texte", "$a")])
def test_litteraux(v, type_, attendu):
    assert mongodb.litteral(v, type_) == attendu and type(mongodb.litteral(v, type_)) is type(attendu)


# --- index ------------------------------------------------------------------------------------------------
def test_uniques_partiels():
    assert index(PLANS["prets"](), "pret")["uq_pret_exemplaire_id"] == {
        "name": "uq_pret_exemplaire_id", "key": {"exemplaire_id": 1}, "unique": True, "partialFilterExpression": {"etat": "en cours"}}
    # Le champ d'une liste facultative : un document sans élément n'entre pas dans l'index.
    mpd = imbrique(ctr(1, "unique", attributs=["ATT-002"]))
    assert index(mpd, "x")["uq_x_y_nom_y"]["partialFilterExpression"] == {"y.nom_y": {"$exists": True}}
    # Une liste vide existe, et compterait comme une valeur : c'est le type d'un élément qui décide.
    refs = plan(*monde("0,n", "0,n", contraintes=[ctr(1, "unique", attributs=["REL-001/ENT-002"])]), decisions(lien("REL-001", "referencer", dans="ENT-001", max=3)))
    u, = [i for i in index(refs, "x").values() if "y_id" in i["key"]]
    assert u["unique"] and u["partialFilterExpression"] == {"y_id": {"$type": "string"}}


def deux_valeurs(version):
    mcd, dico = monde(plus=(ent(3, "Z", "ATT-004", "ATT-005"),), contraintes=[ctr(1, "unique", attributs=["ATT-004"], si={"attribut": "ATT-005", "valeurs": ["a", "b"]})])
    return plan(mcd, dico, decisions(lien("REL-001", "referencer"), moteur={"nom": "mongodb", "saisi": None, "version": version}))


def test_plusieurs_valeurs_selon_la_version():
    for version in ("8.0", "6.0", None):
        assert index(deux_valeurs(version), "z")["uq_z_nom_z"]["partialFilterExpression"] == {"nom_t": {"$in": ["a", "b"]}}
    with pytest.raises(ValueError, match="demande MongoDB 6.0"):
        mongodb.fichiers(deux_valeurs("5.0"))


@pytest.mark.parametrize("si, dans_liste", [({"attribut": "ATT-003", "vide": True}, False), ({"attribut": "ATT-003", "valeurs": [1]}, True), (None, True)])
def test_unicites_laissees_a_l_application(si, dans_liste):
    if dans_liste:
        mpd = imbrique(ctr(1, "unique", attributs=["ATT-004" if si is None else "ATT-002"], **({"si": si} if si else {})))
    else:
        mcd, dico = monde(contraintes=[ctr(1, "unique", attributs=["ATT-002"], si=si)])
        mcd["entites"][1]["attributs"].append("ATT-003")
        dico["donnees"][2]["obligatoire"] = False
        mpd = plan(mcd, dico, decisions(lien("REL-001", "referencer")))
    (nom, u), = [(c["nom"], u) for c in mpd["collections"] for u in c["uniques"] if u["garantie"] != "base"]
    assert u["nom"] not in index(mpd, nom) and any(h.startswith(f"{u['nom']} (") for h in mpd["hors_base"])


# --- honnêteté ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("nom", PLANS)
def test_rien_n_est_passe_sous_silence(nom):
    mpd = PLANS[nom]()
    dits, script = mpd["hors_base"] + mongodb.non_traduits(mpd), script_de(mpd)
    for col in mpd["collections"]:
        for x in col["uniques"] + col["regles"]:
            hors = any(re.search(rf"(?<!\w){re.escape(x['nom'])}(?!\w)", d) for d in dits)
            assert hors == (x["garantie"] == "application"), x["nom"]
            assert not hors or f'"{x["nom"]}"' not in script
        for chemin, x in documents.parcourir(col["champs"]):
            ici = f"{col['nom']}.{chemin}"
            if x["nature"] == "reference":
                assert any(ici in d and "ne vérifie pas que l'élément désigné existe" in d for d in dits), ici
            if x["nature"] == "copie":
                assert any(f"{ici} recopie" in d for d in dits), ici
            if x.get("type", {}).get("base") == "decimal":
                assert any(ici in d and "pas le nombre de chiffres" in d for d in dits), ici
    assert any("bypassDocumentValidation" in d for d in dits) and any("jeu de réplicas" in d for d in dits) and any("null" in d for d in dits)


def test_ce_que_l_application_cree_a_part_est_dit():
    """Le validateur est fermé : ni compteur ni verrou ne peut s'ajouter à un document du plan."""
    mcd, dico, dec, lectures = commandes()
    mcd["contraintes"].append(ctr(6, "maximum", association="REL-001", max=5))
    mpd = plan(mcd, dico, dec, lectures)
    client = next(c for c in mongodb.commandes(mpd) if c.get("create") == "client")["validator"]
    assert '"additionalProperties": false' in json.dumps(client)
    dits = mongodb.non_traduits(mpd)
    assert any(d.startswith("mx_commande_client_id : maximum à programmer") and "compteurs" in d for d in dits) and any("collection de verrous" in d for d in dits)


@pytest.mark.parametrize("type_", ["transitions", "verrou"])
def test_une_garantie_fausse_arrete(type_):
    mpd = PLANS["commandes"]()
    next(r for c in mpd["collections"] for r in c["regles"] if r["type"] == type_)["garantie"] = "base"
    with pytest.raises(ValueError, match="MongoDB ne sait pas l'écrire"):
        mongodb.fichiers(mpd)


# --- essai ----------------------------------------------------------------------------------------------------
def test_indisponible_sans_rien_telecharger(monkeypatch):
    vus = []

    def docker(*args, delai=60):
        vus.append(args)
        return subprocess.CompletedProcess(args, int(args[0] == "image"), "", "")
    monkeypatch.setattr(mongodb.conteneur, "_docker", docker)
    monkeypatch.setitem(sys.modules, "pymongo", None)
    possible, raison = mongodb.disponible()
    assert not possible and "docker pull mongo:8.0" in raison and "pymongo absent" in raison
    assert [a[0] for a in vus] == ["info", "image"]
    with pytest.raises(base.BaseIndisponible, match="pymongo"):
        mongodb.essayer({}, {}, {"cas": []})


def test_raisons_lues_dans_les_noms():
    """Exemples d'erreur de la documentation ; pour un doublon, forme connue de mémoire. À constater sur une base."""
    voulu = mongodb.commandes(PLANS["commandes"]())
    details = {"operatorName": "$jsonSchema", "schemaRulesNotSatisfied": [
        {"operatorName": "properties", "propertiesNotSatisfied": [{"propertyName": "remise", "details": [
            {"operatorName": "allOf", "schemasNotSatisfied": [{"index": 0, "description": "ck_commande_remise", "details": [{"operatorName": "maximum"}]}]}]},
            {"propertyName": "nom_client", "details": [{"operatorName": "maxLength", "specifiedAs": {"maxLength": 100}, "reason": "…"}]}]},
        {"operatorName": "required", "specifiedAs": {"required": ["phone"]}, "missingProperties": ["phone"]}]}
    assert mongodb.raisons(121, {"errInfo": {"details": details}}, voulu) == {("nom", "ck_commande_remise"), ("longueur", "nom_client"), ("obligation", "phone")}
    assert mongodb.raisons(11000, {"keyPattern": {"numero_commande": 1}}, voulu) == {("nom", "uq_commande_numero_commande")}
    assert mongodb.raisons(11000, {"keyPattern": {"_id": 1}}, voulu) == {("cle", "id")} and mongodb.raisons(50, {}, voulu) == set()


class Refus(Exception):
    def __init__(self, code, **details):
        super().__init__("refusé")
        self.code, self.details = code, details


class FausseCollection:
    """Ce que la documentation dit d'un validateur et d'un index unique ou partiel. Rien de plus : ce n'est pas MongoDB."""

    def __init__(self, commande):
        self.options, self.indexes, self.docs = {k: v for k, v in commande.items() if k != "create"}, [], {}

    @staticmethod
    def valeurs(d, chemin):
        ici = [d]
        for nom in chemin.split("."):
            ici = [y for x in ici for y in (x if isinstance(x, list) else [x])]
            ici = [x[nom] for x in ici if isinstance(x, dict) and nom in x]
        return [y for x in ici for y in (x if isinstance(x, list) and x else [x])]

    def entrees(self, d, i):
        tests = {"$exists": lambda l, x: bool(l) is x, "$type": lambda l, x: any(alias(y) == x for y in l), "$in": lambda l, x: any(y in x for y in l)}
        for chemin, voulu in i.get("partialFilterExpression", {}).items():
            l = self.valeurs(d, chemin)
            if not all(tests[op](l, x) for op, x in voulu.items()) if isinstance(voulu, dict) else voulu not in l:
                return set()
        return {repr(x) for x in product(*(self.valeurs(d, p) or [None] for p in i["key"]))}

    def ecrire(self, d):
        clauses = self.options["validator"].get("$and", [self.options["validator"]])
        faux = [{"operatorName": "$jsonSchema", "schemaRulesNotSatisfied": x} for c in clauses if "$jsonSchema" in c and (x := defauts(c["$jsonSchema"], d))]
        faux = faux or [{"operatorName": "$expr", "specifiedAs": c} for c in clauses if "$expr" in c and not expr(c["$expr"], {"": d})]
        if faux:
            raise Refus(121, errInfo={"details": {"operatorName": "$and", "clausesNotSatisfied": [{"index": 0, "details": x} for x in faux]}})
        for i in self.indexes:
            if any(self.entrees(d, i) & self.entrees(x, i) for k, x in self.docs.items() if k != d["_id"]):
                raise Refus(11000, keyPattern=i["key"])
        self.docs[d["_id"]] = d

    def insert_one(self, d):
        if d["_id"] in self.docs:
            raise Refus(11000, keyPattern={"_id": 1})
        self.ecrire(d)

    def update_one(self, filtre, m):
        if (d := self.docs.get(filtre["_id"])) is None:
            return SimpleNamespace(matched_count=0)
        self.ecrire({k: v for k, v in d.items() if k not in m.get("$unset", {})} | m.get("$set", {}))
        return SimpleNamespace(matched_count=1)

    def delete_one(self, filtre):
        return SimpleNamespace(deleted_count=int(self.docs.pop(filtre["_id"], None) is not None))

    def list_indexes(self):
        return [{"name": "_id_", "key": {"_id": 1}}, *self.indexes]


class FausseBase(dict):
    def __init__(self, nom):
        self.name = nom

    def command(self, c):
        if "create" in c:
            self[c["create"]] = FausseCollection(c)
        else:
            self[c["createIndexes"]].indexes = c["indexes"]

    def list_collections(self):
        return [{"name": n, "options": x.options} for n, x in self.items()]


@pytest.fixture
def faux_pilote(monkeypatch):
    """`essayer` joué en entier, avec un pilote, un conteneur et un mongosh de théâtre."""
    bases, jetees = {}, []

    class Client:
        def __init__(self, *a, **k):
            pass

        def __getitem__(self, nom):
            return bases.setdefault(nom, FausseBase(nom))

        def drop_database(self, nom):
            jetees.append(nom)

        def close(self):
            pass
    json_util = SimpleNamespace(JSONOptions=lambda **k: None, loads=lambda x, json_options: lu(json.loads(x)))
    bson = SimpleNamespace(Decimal128=Decimal, Int64=Long, ObjectId=str, json_util=json_util)
    monkeypatch.setitem(sys.modules, "bson", bson)
    monkeypatch.setitem(sys.modules, "pymongo", SimpleNamespace(MongoClient=Client, errors=SimpleNamespace(PyMongoError=Refus)))
    monkeypatch.setattr(mongodb.conteneur, "demarrer", lambda *a, **k: mongodb.conteneur.Conteneur("sddm-mongodb", 1, "x"))

    def mongosh(args, input, **k):
        base = bases.setdefault(args[-1], FausseBase(args[-1]))
        deja = bool(base)
        for x in [] if deja else mongodb.decouper(input.decode()):
            base.command(lu(json.loads(x)))
        return subprocess.CompletedProcess(args, int(deja), b"", b"")
    monkeypatch.setattr(mongodb, "subprocess", SimpleNamespace(run=mongosh, CompletedProcess=subprocess.CompletedProcess))
    return SimpleNamespace(bases=bases, jetees=jetees)


# CAS-002, 003 et 005 du dépôt reposent sur le sous-type annoncé, qui n'a pas de champ ici : le document qu'ils donnent n'enfreint rien.
SOUS_TYPES = {**CAS_SOUS_TYPES, "cas": [c for c in CAS_SOUS_TYPES["cas"] if c["id"] not in ("CAS-002", "CAS-003", "CAS-005")] + [
    cas(20, "SPE-001", CLIENT, pose("ENT-003", "e", SPE_001="zoe", ATT_003="maths"))]}


def test_une_liste_obligatoire_absente_est_un_minimum_enfreint(faux_pilote):
    mpd = PLANS["commandes"]()
    client, commande = ({"inserer": f"ENT-{i:03}", "alias": n, "valeurs": v} for i, n, v in (
        (1, "c", {"ATT-001": "1", "ATT-002": "Zoé", "ATT-003": "z@x", "ATT-004": "ici"}), (2, "k", {"ATT-014": "K", "ATT-015": "2026-01-01", "REL-001": "c"})))
    vide = {"id": "CAS-001", "phrase": "vide", "attendu": "refuse", "justifie_par": ["RG-003"], "viole": {"nature": "obligation", "element": "REL-002"},
            "etapes": [commande]}
    essai = mongodb.essayer(mongodb.fichiers(mpd), mpd, {"preparation": [client], "cas": [vide]})
    assert essai.cas["CAS-001"] == ("refuse", "code 121 : obligation lignes") and essai.problemes == []


@pytest.mark.parametrize("nom, exemples", [("prets", CAS_PRETS), ("un niveau", SOUS_TYPES)])
def test_essayer_avec_un_faux_pilote(faux_pilote, nom, exemples):
    mpd = PLANS[nom]()
    essai = mongodb.essayer(mongodb.fichiers(mpd), mpd, exemples)
    assert essai.controler(exemples) == [] and essai.support == "base"
    n = essai.nombres()
    assert n["accepte"] and n["refuse"] and n["application"], essai.cas
    assert set(faux_pilote.jetees) == set(faux_pilote.bases)


def test_un_refus_sans_le_nom_de_la_regle_est_vu(faux_pilote):
    mpd = PLANS["prets"]()
    f = mongodb.fichiers(mpd)
    mou = {k: v.replace('"description": "ck_pret_reference_format",', '') for k, v in f.items()}
    assert mou != f and mongodb.essayer(mou, mpd, CAS_PRETS).cas["CAS-007"][0] == "echec"


def test_de_bout_en_bout_non_teste(p, monkeypatch):  # noqa: F811
    # Le module que le moteur chargera : un test du contrat le retire de la mémoire.
    monkeypatch.setattr(dialectes_documents.charger("mongodb"), "disponible", lambda: (False, "essai : docker pull mongo:8.0"))
    r = genere(p)
    assert (r["verdict"], r["problemes"], r["fichiers"]) == ("non_teste", [], ["schema.mongodb.js"]) and r["raison"] == "essai : docker pull mongo:8.0"
    assert commun.charger(p, "mpd-documents")["garanties"]["obligation"] == "base" and "NON TESTÉ" in pilote.statut(p)["message"]
    assert "bypassDocumentValidation" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
