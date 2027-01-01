"""Traducteur DynamoDB : forme des tables et des lectures contre les règles publiées par AWS, honnêteté des garanties, essai sur un faux émulateur.

Aucun vrai DynamoDB n'est joué ici : l'émulateur officiel n'est pas installé.
"""
import copy
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from moteur import documents
from moteur.cas_documents import Cas, Operation, Vise
from moteur.dialectes.base import BaseIndisponible
from moteur.dialectes_documents import base, dynamodb
from test_contraintes import att, ctr, ent, rel
from test_contrat_documents import dynamo
from test_documents import commandes, decisions, ix, lec, lien, lue, moteur
from test_limites_documents import atts, large
from test_parcours import EXEMPLES, p  # noqa: F401

EXPRESSIONS = ("KeyConditionExpression", "FilterExpression", "ConditionExpression", "UpdateExpression", "ProjectionExpression")


# --- contrôleur local : une règle par ligne, d'après la documentation -----------------------------------
def defauts_table(t):
    """https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_CreateTable.html (membres, KeySchema, 20 index, BillingMode)
    …/APIReference/API_AttributeDefinition.html (S, N, B) ; …/developerguide/Constraints.html (noms de 3 à 255 caractères)
    …/developerguide/GSI.DesignPattern.MultiAttributeKeys.html (1 à 4 HASH, puis 0 à 4 RANGE)"""
    pb = []

    def membres(ou, x, exiges, permis=()):
        pb.extend(f"{ou} : {k} manque" for k in exiges if k not in x)
        pb.extend(f"{ou} : {k} inconnu" for k in x if k not in (*exiges, *permis))

    def nom(n):
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,255}", n):
            pb.append(f"nom {n} refusé")

    def cles(ou, schema, tri_max, partition_max):
        for k in schema:
            membres(ou, k, ("AttributeName", "KeyType"))
        genres, noms = [k["KeyType"] for k in schema], [k["AttributeName"] for k in schema]
        h, r = genres.count("HASH"), genres.count("RANGE")
        if genres != ["HASH"] * h + ["RANGE"] * r or not 1 <= h <= partition_max or r > tri_max:
            pb.append(f"{ou} : KeySchema {genres}")
        if len(set(noms)) < len(noms):
            pb.append(f"{ou} : champ de clé en double")
        return noms

    membres("table", t, ("TableName", "AttributeDefinitions", "KeySchema", "BillingMode"), ("GlobalSecondaryIndexes",))
    nom(t["TableName"])
    if t["BillingMode"] != "PAY_PER_REQUEST":       # PROVISIONED exigerait ProvisionedThroughput
        pb.append("BillingMode")
    employes, index = cles("table", t["KeySchema"], 1, 1), t.get("GlobalSecondaryIndexes", [])
    if "GlobalSecondaryIndexes" in t and not 1 <= len(index) <= 20 or len({i["IndexName"] for i in index}) < len(index):
        pb.append("nombre ou noms d'index")
    for i in index:
        membres("index", i, ("IndexName", "KeySchema", "Projection"))
        nom(i["IndexName"])
        employes += cles(i["IndexName"], i["KeySchema"], 4, 4)
        if i.get("Projection") not in ({"ProjectionType": "ALL"}, {"ProjectionType": "KEYS_ONLY"}):
            pb.append("Projection")
    for a in t["AttributeDefinitions"]:
        membres("champ", a, ("AttributeName", "AttributeType"))
        if a["AttributeType"] not in ("S", "N", "B") or not 1 <= len(a["AttributeName"].encode()) <= 255:
            pb.append(f"champ {a}")
    definis = [a["AttributeName"] for a in t["AttributeDefinitions"]]
    if sorted(definis) != sorted(set(employes)):
        pb.append(f"AttributeDefinitions {definis}, clés {sorted(set(employes))}")
    return pb


def defauts_requete(r, tables):
    """…/APIReference/API_Query.html, API_GetItem.html, API_Scan.html ; mots réservés : …/developerguide/ReservedWords.html, évités en échappant tout."""
    x, pb = r["parametres"], []
    t = tables[x["TableName"]]
    types = {a["AttributeName"]: a["AttributeType"] for a in t["AttributeDefinitions"]}
    if r["operation"] == "GetItem":
        voulu = {k["AttributeName"]: types[k["AttributeName"]] for k in t["KeySchema"]}
        return [] if set(x) == {"TableName", "Key"} and {k: next(iter(v)) for k, v in x["Key"].items()} == voulu else [f"GetItem {x}"]
    if r["operation"] == "Scan":
        pb += [f"Scan {x}"] * (not set(x) <= {"TableName", "FilterExpression", "ExpressionAttributeNames", "ExpressionAttributeValues"})
    for e in (x[k] for k in EXPRESSIONS if k in x):
        if nus := [m for m in re.findall(r"(?<![#:\w])[A-Za-z_]\w*", e) if m not in ("AND", "OR", "IN", "BETWEEN", "contains", "attribute_exists", "attribute_not_exists")]:
            pb.append(f"noms non échappés : {nus}")
    tout, noms, valeurs = " ".join(x[k] for k in EXPRESSIONS if k in x), x.get("ExpressionAttributeNames", {}), x.get("ExpressionAttributeValues", {})
    if set(re.findall(r"#\w+", tout)) != set(noms) or set(re.findall(r":\w+", tout)) != set(valeurs) or "ExpressionAttributeNames" in x and not noms or (
            "ExpressionAttributeValues" in x and not valeurs) or len(set(noms.values())) < len(noms):
        pb.append("sigle inutile ou absent, que la base refuse")
    pb += [f"valeur {v}" for v in valeurs.values() if len(v) != 1 or next(iter(v)) not in ("S", "N", "B", "BOOL")]
    if r["operation"] == "Scan":
        return pb
    i = next(i for i in t["GlobalSecondaryIndexes"] if i["IndexName"] == x["IndexName"])
    egales = re.match(r"#\w+ = :\w+(?: AND #\w+ = :\w+)*", x["KeyConditionExpression"])
    if egales is None:
        return [*pb, "KeyConditionExpression"]
    egales = egales[0]
    egaux, fin = re.findall(r"(#\w+) = (:\w+)", egales), x["KeyConditionExpression"][len(egales):]
    borne = re.fullmatch(r" AND (#\w+) (?:(?:<|<=|>|>=) (:\w+)|BETWEEN (:\w+) AND (:\w+))", fin)
    if fin and not borne:
        pb.append("KeyConditionExpression : une comparaison, en dernier")
    partition, tri = ([k["AttributeName"] for k in i["KeySchema"] if k["KeyType"] == q] for q in ("HASH", "RANGE"))
    employes = [noms[a] for a, _ in egaux] + ([noms[borne[1]]] if borne else [])
    if len(egaux) < len(partition) or employes != [*partition, *tri][:len(employes)]:
        pb.append("la partition entière est exigée, par égalité, puis le tri dans l'ordre")
    pb += [f"type de {a}" for a, b in [*egaux, *([(borne[1], v) for v in borne.groups()[1:] if v] if borne else [])] if set(valeurs[b]) != {types[noms[a]]}]
    if {noms[a] for a in re.findall(r"#\w+", x.get("FilterExpression", ""))} & {*partition, *tri}:
        pb.append("FilterExpression sur un champ de la clé employée")
    return pb + ["ConsistentRead refusé sur un index global"] * bool(x.get("ConsistentRead"))


def plan(mcd, dico, dec, lectures=(), famille="cle_valeur"):
    return documents.construire(dico, {"regles": []}, mcd, {"lectures": list(lectures)}, {**dec, "moteur": moteur("dynamodb")}, famille)


def rendre(mpd):
    """(tables, lectures), une fois contrôlées."""
    rendu = dynamodb.fichiers(mpd)
    assert base.mal_nommes("dynamodb", list(rendu)) == []
    tables = {t["TableName"]: t for f, x in rendu.items() if f.startswith("schema.dynamodb/") for t in [json.loads(x)]}
    assert list(rendu) == [*(f"schema.dynamodb/{c['nom']}.json" for c in mpd["collections"]), "lectures.dynamodb.json"]
    lectures = json.loads(rendu["lectures.dynamodb.json"])
    assert [x for t in tables.values() for x in defauts_table(t)] == [] and list(lectures) == [l["id"] for l in mpd["lectures"]]
    assert [x for l in lectures.values() for r in (*l["avant"], l, *l["ensuite"]) for x in defauts_requete(r, tables)] == []
    return tables, lectures


@pytest.fixture
def exemple():
    return plan(*commandes())


# --- tables -------------------------------------------------------------------------------------------
def test_les_tables_de_l_exemple(exemple):
    avant = copy.deepcopy(exemple)
    tables, _ = rendre(exemple)
    assert tables["commande"] == {
        "TableName": "commande", "BillingMode": "PAY_PER_REQUEST", "KeySchema": [{"AttributeName": "id", "KeyType": "HASH"}],
        "AttributeDefinitions": [{"AttributeName": n, "AttributeType": "S"} for n in ("id", "client_id", "date_commande")],
        "GlobalSecondaryIndexes": [{"IndexName": "ix_commande_client_id_date_commande", "Projection": {"ProjectionType": "ALL"}, "KeySchema": [
            {"AttributeName": "client_id", "KeyType": "HASH"}, {"AttributeName": "date_commande", "KeyType": "RANGE"}]}]}
    assert "GlobalSecondaryIndexes" not in tables["client"] and [a["AttributeName"] for a in tables["client"]["AttributeDefinitions"]] == ["id"]
    assert exemple == avant and dynamodb.fichiers(exemple) == dynamodb.fichiers(avant)


@pytest.mark.parametrize("n, partition", [(1, 1), (5, 1), (6, 2), (8, 4)])
def test_une_cle_d_index_a_plusieurs_champs(n, partition):
    mpd = plan(*large(10, index=[ix(*atts(*range(1, n + 1)))]))
    i, = rendre(mpd)[0]["xyz"]["GlobalSecondaryIndexes"]
    assert [(k["AttributeName"], k["KeyType"]) for k in i["KeySchema"]] == [(f"d{k}", "HASH" if k <= partition else "RANGE") for k in range(1, n + 1)]


@pytest.mark.parametrize("type_, lettre", [("entier", "N"), ("grand_entier", "N"), ("decimal", "N"), ("flottant", "N"), ("texte", "S"), ("date", "S"),
                                           ("date_heure", "S"), ("heure", "S")])
def test_type_d_un_champ_de_cle(type_, lettre):
    change = {"type": type_, "longueur": 20 if type_ == "texte" else None, "precision": 10 if type_ == "decimal" else None, "echelle": None}
    for k in ({"index": [ix("ATT-001")]}, {"cle": True}):
        t = rendre(plan(*large(2, d1=change, **k)))[0]["xyz"]
        assert {a["AttributeName"]: a["AttributeType"] for a in t["AttributeDefinitions"]}["id" if "cle" in k else "d1"] == lettre


def test_un_nombre_trop_long_est_refuse():
    cas = {n: {"type": "decimal", "longueur": None, "precision": n, "echelle": 2} for n in (38, 39)}
    assert rendre(plan(*large(2, d2=cas[38])))
    for k, chemin in (({"d2": cas[39]}, "d2"), ({"d1": cas[39], "cle": True}, "id")):
        with pytest.raises(ValueError, match=f"xyz.{chemin} : 39 chiffres, un nombre DynamoDB en garde 38"):
            dynamodb.fichiers(plan(*large(2, **k)))


def _casse(t, quoi):
    i = t["GlobalSecondaryIndexes"][0]
    {"definition en trop": lambda: t["AttributeDefinitions"].append({"AttributeName": "statut", "AttributeType": "S"}),
     "definition absente": lambda: t["AttributeDefinitions"].pop(), "type": lambda: t["AttributeDefinitions"][0].update(AttributeType="BOOL"),
     "ordre": lambda: i["KeySchema"].reverse(), "cinq": lambda: i["KeySchema"].__setitem__(slice(None), [
         {"AttributeName": f"d{n}", "KeyType": "HASH"} for n in range(5)]), "nom": lambda: t.update(TableName="ab"),
     "projection": lambda: i.pop("Projection"), "debit": lambda: t.update(ProvisionedThroughput={}), "vide": lambda: t.update(GlobalSecondaryIndexes=[])}[quoi]()


@pytest.mark.parametrize("quoi", ["definition en trop", "definition absente", "type", "ordre", "cinq", "nom", "projection", "debit", "vide"])
def test_le_controleur_voit_une_table_fausse(exemple, quoi):
    t = rendre(exemple)[0]["commande"]
    _casse(t, quoi)
    assert defauts_table(t)


# --- lectures ------------------------------------------------------------------------------------------
def test_les_lectures_de_l_exemple(exemple):
    _, l = rendre(exemple)
    assert [l[f"LEC-00{n}"]["operation"] for n in range(1, 5)] == ["Scan", "Query", "Scan", "Scan"]
    q = l["LEC-002"]
    assert q["parametres"]["ScanIndexForward"] is False and q["parametres"]["ExpressionAttributeNames"] == {"#p1": "client_id"}
    assert q["parametres"]["ExpressionAttributeValues"] == {":p1": {"S": "<id de client>"}} and q["ensuite"] == []
    avant, = q["avant"]
    assert (avant["operation"], avant["par"], avant["parametres"]["FilterExpression"], avant["valeurs_d_exemple"]) == ("Scan", "client_id", "#n1 = :v1", {":v1": "1"})
    assert q["a_completer"] == ["une requête par document trouvé dans client"]
    assert any("toute la table commande est lue, et facturée" in x for x in l["LEC-001"]["a_completer"])


def test_un_mot_reserve_est_echappe():
    """« status » et « name » sont réservés : …/developerguide/ReservedWords.html."""
    l = [lec(1, "ENT-001", ["ATT-002"], [("ATT-001", "=", "a")])]
    mcd, dico, dec, _, famille = large(2, index=[ix("ATT-001")], d1={"nom": "status"}, d2={"nom": "name"})
    mpd = plan(mcd, dico, dec, l, famille)
    tables, lectures = rendre(mpd)
    x = lectures["LEC-001"]["parametres"]
    assert (x["KeyConditionExpression"], x["ExpressionAttributeNames"]) == ("#p1 = :p1", {"#p1": "status"}) and "ScanIndexForward" not in x
    x["KeyConditionExpression"] = "status = :p1"
    assert defauts_requete(lectures["LEC-001"], tables)


def test_toute_la_partition_et_son_type():
    l = [lec(1, "ENT-001", ["ATT-007"], [("ATT-001", "=", "a"), ("ATT-002", "=", 3)])]
    cas = large(7, lectures=l, index=[ix(*atts(*range(1, 7)))], d2={"type": "entier", "longueur": None})
    x = rendre(plan(*cas))[1]["LEC-001"]["parametres"]
    assert x["KeyConditionExpression"] == "#p1 = :p1 AND #p2 = :p2" and x["ExpressionAttributeValues"] == {":p1": {"S": "<d1>"}, ":p2": {"N": "<d2>"}}


def filtree(filtre, tri=(), index=(), **k):
    return rendre(plan(*large(6, lectures=[lec(1, "ENT-001", ["ATT-003"], filtre, tri)], index=index, **k)))[1]["LEC-001"]


def test_le_filtre_va_dans_la_cle_ou_dans_filterexpression():
    """Partition, puis tri dans l'ordre, une comparaison en dernier ; aucun champ de la clé dans FilterExpression."""
    index = [ix("ATT-001", "ATT-002", "ATT-003")]
    l = filtree([("ATT-001", "=", "a"), ("ATT-002", ">=", "b"), ("ATT-002", "<=", "d"), ("ATT-004", "<>", "x"), ("ATT-005", "vide", None)], index=index)
    x = l["parametres"]
    assert x["KeyConditionExpression"] == "#p1 = :p1 AND #t1 BETWEEN :t1 AND :t2" and l["a_completer"] == []
    assert x["FilterExpression"] == "(attribute_not_exists(#n1) OR #n1 <> :v1) AND attribute_not_exists(#n2)"
    assert l["valeurs_d_exemple"] == {":p1": "a", ":t1": "b", ":t2": "d", ":v1": "x"}
    # Le deuxième champ de tri n'est pas cherché : le troisième ne sert ni de clé, ni de filtre.
    l = filtree([("ATT-001", "=", "a"), ("ATT-003", "=", "c")], index=index)
    assert l["parametres"]["KeyConditionExpression"] == "#p1 = :p1" and "FilterExpression" not in l["parametres"]
    assert l["a_completer"] == ["à vérifier par l'application sur ce qui est lu, la requête ne pouvant pas le dire : d3 = c"]


def test_plusieurs_valeurs_et_le_tri_a_l_application():
    parmi = lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "parmi", "a")], [("ATT-002", "decroissant")])
    parmi["filtre"][0]["valeurs"] = [parmi["filtre"][0].pop("valeur"), "b"]
    l = rendre(plan(*large(3, lectures=[parmi], index=[ix("ATT-001", "ATT-002")])))[1]["LEC-001"]
    assert "ScanIndexForward" not in l["parametres"]
    assert l["a_completer"] == ["une requête par valeur : d1 parmi a, b", "à ranger par l'application, après la lecture : xyz.d2 décroissant"]
    l = rendre(plan(*large(3, lectures=[parmi])))[1]["LEC-001"]
    assert (l["operation"], l["parametres"]["FilterExpression"]) == ("Scan", "#n1 IN (:v1, :v2)")


def test_un_plan_plus_ancien_se_lit_encore(exemple):
    for l in exemple["lectures"]:
        for x in (l, *l["suit"]):
            for k in ("filtre", "tri", "tri_par", "de", "avant"):
                x.pop(k, None)
        for s in l["suit"]:
            del s["acces"], s["par"]
    q = rendre(exemple)[1]["LEC-002"]
    assert q["operation"] == "Query" and q["avant"] == [] and [x["operation"] for x in q["ensuite"]] == ["GetItem"]
    assert q["parametres"]["ExpressionAttributeValues"] == {":p1": {"S": "<client_id>"}} and any("plan plus ancien" in x for x in q["a_completer"])


def test_un_index_partage_se_lit_dans_les_deux_sens():
    l = [lec(n, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")], [("ATT-002", s)]) for n, s in ((1, "croissant"), (2, "decroissant"))]
    lectures = rendre(plan(*large(3, lectures=l, index=[ix("ATT-001", "ATT-002")])))[1]
    assert [lectures[f"LEC-00{n}"]["parametres"]["ScanIndexForward"] for n in (1, 2)] == [True, False]


def relies(index=(), note=True, lectures=()):
    """Un auteur (clé métier), ses livres, chacun avec la référence auteur_id."""
    dico = {"donnees": [att(1, "nom auteur"), att(2, "titre"), att(3, "note", "entier", obligatoire=note)]}
    mcd = {"entites": [ent(1, "Auteur", "ATT-001", ident=["ATT-001"]), ent(2, "Livre", "ATT-002", "ATT-003")],
           "associations": [rel(1, "ECRIRE", ("ENT-001", "0,n"), ("ENT-002", "1,1"))], "contraintes": []}
    dec = decisions(lien("REL-001", "referencer"), index=list(index),
                    cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}})
    return plan(mcd, dico, dec, lectures)


ENVERS = lec(2, "ENT-001", ["ATT-001", "ATT-002"], [("ATT-001", "=", "Hugo")])


def test_un_document_lie_se_lit_par_sa_cle_ou_par_l_index_de_la_reference():
    index = [ix("REL-001", "ATT-003", table="ENT-002")]
    mpd = relies(index, lectures=[ENVERS])
    _, l = rendre(mpd)
    assert l["LEC-002"]["operation"] == "GetItem" and lue(mpd, "LEC-002")["acces"] == "cle"
    suite, = l["LEC-002"]["ensuite"]
    assert (suite["operation"], suite["parametres"]["IndexName"]) == ("Query", "ix_livre_auteur_id_note")
    # Si la note peut manquer, l'index oublie des livres : le plan ne s'en sert pas, les paramètres non plus.
    creux = relies(index, note=False, lectures=[ENVERS])
    assert rendre(creux)[1]["LEC-002"]["ensuite"][0]["operation"] == "Scan"
    assert any("sans note n'est pas dans cet index" in x for x in dynamodb.non_traduits(creux))
    assert not any("n'est pas dans cet index" in x for x in dynamodb.non_traduits(mpd))


# --- ce que la base ne tient pas ------------------------------------------------------------------------
def test_garanties_et_contrat():
    assert base.defauts("dynamodb", dynamodb) == []
    assert set(dynamodb.GARANTIES) == set(base.GARANTIES_CLES)
    assert {k for k, v in dynamodb.GARANTIES.items() if v != "application"} == {"transaction"}, "DynamoDB ne tient que la présence et le type de la clé"


def test_hors_base_et_non_traduits_donnent_le_meme_conseil():
    """Chercher ou compter dans la transaction est impossible : une Query n'y entre pas."""
    mpd = relies()
    dits, reste = "\n".join(mpd["hors_base"]), "\n".join(dynamodb.non_traduits(mpd))
    assert "ConditionCheck" in dits and "ConditionCheck" in reste
    mpd = plan(*commandes())
    dits, reste = "\n".join(mpd["hors_base"]), "\n".join(dynamodb.non_traduits(mpd))
    assert all("attribute_not_exists" in x and "réserv" in x for x in (dits, reste))
    assert "chercher la valeur dans la même transaction" not in dits and "compter les éléments" not in dits


def test_un_seul_controle_par_element_et_par_transaction():
    """AWS refuse un ConditionCheck et un Update du même élément : le compteur vit donc dans une autre table."""
    mcd, dico, dec, lectures, *reste = commandes()
    mcd["contraintes"].append(ctr(6, "maximum", association="REL-001", max=5))
    mpd = plan(mcd, dico, dec, lectures, *reste)
    dits, non = "\n".join(mpd["hors_base"]), "\n".join(dynamodb.non_traduits(mpd))
    assert "compteur dans l'élément" not in dits + non and "table à part" in dits and "table à part" in non and "le diminue" in non
    assert all("ne vise qu'une fois un même élément" in x for x in (dits, non))


def test_non_traduits_dit_tout(exemple):
    texte = "\n".join(dynamodb.non_traduits(exemple))
    for attendu in ("attribute_not_exists(#id)", "remplace sans erreur", "400 Ko", "ConsistentRead y est refusé", "ISO 8601", "accepte les doublons",
                    "ConditionCheck", "PAY_PER_REQUEST", "LastEvaluatedKey"):
        assert attendu in texte, attendu
    assert not set(dynamodb.non_traduits(exemple)) & set(exemple["hors_base"]) and all("\n" not in x for x in dynamodb.non_traduits(exemple))
    simple = "\n".join(dynamodb.non_traduits(plan(*large(2))))
    for absent in ("ConsistentRead", "ISO 8601", "doublons", "ConditionCheck", "lectures.dynamodb.json", "octet par octet"):
        assert absent not in simple, absent
    assert "octet par octet" in "\n".join(dynamodb.non_traduits(plan(*large(3, index=[ix("ATT-001", "ATT-002")]))))


# --- essai ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("codes, dit", [((1,), "Docker n'est pas démarré"), ((0, 1), "image Docker absente : docker pull amazon/dynamodb-local:3.3.2")])
def test_indisponible_dit_quoi_faire(monkeypatch, codes, dit):
    suite, appels = iter(codes), []

    def docker(*a, delai=60):
        appels.append(a)
        return type("R", (), {"returncode": next(suite)})
    monkeypatch.setattr(dynamodb.conteneur, "_docker", docker)
    possible, raison = dynamodb.disponible()
    assert not possible and dit in raison and "émulateur officiel DynamoDB n'est pas sur cette machine" in raison
    assert not any(x in a for a in appels for x in ("pull", "run"))


def test_docker_absent(monkeypatch):
    def docker(*a, delai=60):
        raise BaseIndisponible("Docker ne répond pas (FileNotFoundError)")
    monkeypatch.setattr(dynamodb.conteneur, "_docker", docker)
    assert dynamodb.disponible()[0] is False and "Docker ne répond pas" in dynamodb.disponible()[1]


def test_livre_non_teste(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dynamodb, "disponible", lambda: (False, "émulateur absent : docker pull x"))
    r = dynamo(p)
    assert (r["verdict"], r["raison"], r["problemes"]) == ("non_teste", "émulateur absent : docker pull x", [])
    assert r["fichiers"] == ["lectures.dynamodb.json", "schema.dynamodb/auteur.json", "schema.dynamodb/livre.json"]
    assert "attribute_not_exists" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")


class Faux:
    """Émulateur imité d'après la documentation : remplace un élément de même clé, ne refuse que les champs de clé mal typés."""
    tables: dict = {}
    sabote = staticmethod(lambda action, corps, reponse: reponse)

    def __init__(self, port):
        self.elements = {}

    def __call__(self, action, corps):
        n = corps.get("TableName")
        if action == "CreateTable":
            assert defauts_table(corps) == [] and n not in self.tables
            self.tables[n], self.elements[n] = copy.deepcopy(corps), {}
            return {}
        t = self.tables[n]
        if action == "DescribeTable":
            return self.sabote(action, corps, {"Table": copy.deepcopy(t)})
        if action == "DeleteTable":
            return self.tables.pop(n)
        if action in ("Query", "GetItem", "Scan"):
            assert "<" not in json.dumps(corps)
            return self.sabote(action, corps, {})
        champs = corps.get("Item") or {**corps["Key"], **{k: v for a, k in corps.get("ExpressionAttributeNames", {}).items()
                                                          for m in re.findall(rf"{a} = (:v\d+)", corps.get("UpdateExpression", "")) for v in [corps["ExpressionAttributeValues"][m]]}}
        if faux := dynamodb._cles_fausses(t, champs):
            raise dynamodb.Refus("ValidationException", f"type mismatch {faux}")
        cle = json.dumps(champs["id"])
        if action == "PutItem":
            self.elements[n][cle] = champs
        elif action == "UpdateItem":
            self.elements[n].setdefault(cle, {}).update(champs)
        return self.sabote(action, corps, {})


@pytest.fixture
def faux(monkeypatch):
    monkeypatch.setattr(Faux, "tables", {})
    monkeypatch.setattr(dynamodb, "Client", Faux)
    demarre = {}
    monkeypatch.setattr(dynamodb.conteneur, "demarrer", lambda *a, **k: demarre.update(k, args=a) or type("C", (), {"port": 1}))
    Faux.demarre = demarre
    return Faux


UN = Operation("inserer", "commande", "u1", document={"client_id": "c1", "date_commande": "2026-01-02", "remise": 5})


def cas(i, prevu, *ops, vise=(), preparation=()):
    return Cas(f"CAS-{i:03}", "x", "accepte" if prevu == "accepte" else "refuse", prevu, "" if prevu == "accepte" else "raison",
               tuple(vise), list(preparation), list(ops))


def essayer(monkeypatch, mpd, *liste):
    monkeypatch.setattr(dynamodb.cas_documents, "traduire", lambda m, e, g: list(liste))
    e = dynamodb.essayer(dynamodb.fichiers(mpd), mpd, {"cas": [{"id": c.id, "attendu": c.attendu} for c in liste]})
    return e, e.controler({"cas": [{"id": c.id, "attendu": c.attendu} for c in liste]})


def test_essai_complet(faux, monkeypatch, exemple):
    vise = Vise("type", "", "commande", "date_commande", "application")
    e, pb = essayer(
        monkeypatch, exemple, cas(1, "accepte", UN, Operation("modifier", "commande", "u1", poser={"remise": 7}, retirer=["statut_commande"]),
                                  Operation("supprimer", "commande", "u1")),
        cas(2, "application", UN, preparation=[UN]), cas(3, "sans_objet"), cas(4, "non_joue"),
        cas(5, "application", Operation("inserer", "commande", "u2", document={"client_id": "c1", "date_commande": 12}), vise=[vise]))
    assert pb == [] and e.support == "emulateur" and faux.tables == {}
    assert [e.cas[f"CAS-00{n}"][0] for n in range(1, 6)] == ["accepte", "application", "sans_objet", "non_joue", "refuse"]
    assert "-disableTelemetry" in faux.demarre["commande"] and faux.demarre["args"][1] == dynamodb.IMAGE
    assert any("pas sur le service" in x for x in e.non_verifies)


def test_essai_de_bout_en_bout(faux, p, monkeypatch):  # noqa: F811
    """Du projet au verdict, avec les cas traduits par cas_documents : le livre de 0 page passe, la base ne tient pas la plage."""
    monkeypatch.setattr(dynamodb, "disponible", lambda: (True, ""))
    monkeypatch.setitem(EXEMPLES["cas"][1], "viole", {"nature": "contrainte", "element": "CTR-001"})
    r = dynamo(p)
    assert (r["verdict"], r["problemes"], r["support"]) == ("teste", [], "emulateur"), r
    assert r["cas"]["accepte"] == r["cas"]["application"] == 1 and "émulateur officiel de DynamoDB" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")


def test_un_refus_pour_une_autre_raison_est_un_echec(faux, monkeypatch, exemple):
    faux_type = Operation("inserer", "commande", "u2", document={"client_id": "c1", "date_commande": 12})
    autre = Vise("intervalle", "ck_commande_remise", "commande", "remise", "application")
    e, pb = essayer(monkeypatch, exemple, cas(1, "application", faux_type, vise=[autre]), cas(2, "accepte", faux_type), cas(3, "refuse", UN))
    assert {x for x, _ in e.cas.values()} == {"echec"} and len(pb) == 3 and faux.tables == {}


def test_un_refus_de_cle_exige_le_bon_code_et_la_derniere_operation(faux, monkeypatch, exemple):
    faux_type = Operation("inserer", "commande", "u2", document={"client_id": "c1", "date_commande": 12})
    vise = Vise("type", "", "commande", "date_commande", "application")
    assert essayer(monkeypatch, exemple, cas(1, "application", faux_type, UN, vise=[vise]))[0].cas["CAS-001"][0] == "echec"
    essai = cas(2, "application", faux_type, vise=[vise])
    assert essayer(monkeypatch, exemple, essai)[0].cas["CAS-002"][0] == "refuse"
    refus = dynamodb.Refus
    monkeypatch.setattr(dynamodb, "Refus", type("Refus", (refus,), {"__init__": lambda self, code, m: refus.__init__(self, "ThrottlingException", m)}))
    assert essayer(monkeypatch, exemple, essai)[0].cas["CAS-002"][0] == "echec"


def test_une_structure_relue_differente_est_un_probleme(faux, monkeypatch, exemple):
    def sabote(action, corps, reponse):
        if action == "DescribeTable" and "GlobalSecondaryIndexes" in reponse["Table"]:
            del reponse["Table"]["GlobalSecondaryIndexes"]
        if action == "Query":
            raise dynamodb.Refus("ValidationException", "Query key condition not supported")
        return reponse
    monkeypatch.setattr(faux, "sabote", staticmethod(sabote))
    _, pb = essayer(monkeypatch, exemple)
    assert len(pb) == 2 and "commande : la table relue diffère" in pb[0] and "LEC-002 : Query refusé" in pb[1]


def test_valeurs_ecrites(exemple):
    s, t = dynamodb._simple, lambda b: {"base": b}
    assert (s(t("decimal"), "6.90"), s(t("entier"), 3), s(t("booleen"), True), s(t("date"), "2026-01-02")) == (
        {"N": "6.90"}, {"N": "3"}, {"BOOL": True}, {"S": "2026-01-02"})
    for b, v in (("entier", "abc"), ("decimal", "NaN"), ("entier", True), ("booleen", "oui"), ("texte", 3)):
        with pytest.raises(ValueError):
            s(t(b), v)
    assert dynamodb._attribut([{"n": s(t("entier"), 1), "S": "x"}]) == {"L": [{"M": {"n": {"N": "1"}, "S": {"S": "x"}}}]}


def test_champs_de_cle_que_la_base_refuse(exemple):
    """Type : …/developerguide/GSI.html ; texte vide et longueurs : …/developerguide/Constraints.html."""
    t, bon = rendre(exemple)[0]["commande"], {"id": {"S": "a"}, "client_id": {"S": "é" * 1024}, "date_commande": {"S": "x" * 1024}, "remise": {"S": ""}}
    assert dynamodb._cles_fausses(t, bon) == set() == dynamodb._cles_fausses(t, {"id": {"S": "a"}})
    for champ, v in (("id", {"N": "1"}), ("client_id", {"S": ""}), ("client_id", {"S": "é" * 1025}), ("date_commande", {"S": "x" * 1025}), ("client_id", {"NULL": True})):
        assert dynamodb._cles_fausses(t, {**bon, champ: v}) == {champ}


def test_client_http():
    """En-têtes : …/developerguide/Programming.LowLevelAPI.html ; erreur : …/developerguide/Programming.Errors.html (400, __type)."""
    vus = []

    class Serveur(BaseHTTPRequestHandler):
        def do_POST(self):
            vus.append((self.headers["X-Amz-Target"], self.headers["Content-Type"], self.headers["Authorization"],
                        json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            ok = vus[-1][0].endswith("ListTables")
            corps = json.dumps({"TableNames": []} if ok else {"__type": "com.amazonaws.dynamodb.v20120810#ValidationException", "message": "m"}).encode()
            self.send_response(200 if ok else 400), self.send_header("Content-Length", str(len(corps))), self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a):
            pass

    serveur = HTTPServer(("127.0.0.1", 0), Serveur)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        client = dynamodb.Client(serveur.server_port)
        assert client("ListTables", {}) == {"TableNames": []}
        with pytest.raises(dynamodb.Refus) as exc:
            client("PutItem", {"a": 1})
        assert exc.value.code == "ValidationException"
    finally:
        serveur.shutdown(), serveur.server_close()
    assert vus[1][0] == "DynamoDB_20120810.PutItem" and vus[1][1] == "application/x-amz-json-1.0" and vus[1][3] == {"a": 1}
    assert re.search(r"Credential=[A-Za-z0-9]+/", vus[0][2])
