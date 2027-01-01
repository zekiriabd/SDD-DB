"""Limites documentées de chaque base : le plan les refuse ou les signale, et la relecture les retrouve sans lui."""
import copy

import pytest

from moteur import coherence_documents, documents, limites_documents
from test_contraintes import att, ctr, ent, rel
from test_documents import MONGO, construire, decisions, ix, lec, lien, lue, moteur, refus

pytestmark = pytest.mark.usefixtures("sans_traducteur", "noms_courts")


def large(n, nom="dynamodb", lectures=(), index=(), contraintes=(), cle=None, **types):
    """Une collection de n champs texte de 20 caractères ; d2={"type": …} en change un."""
    dico = {"donnees": [att(i, f"d{i}") | types.get(f"d{i}", {}) for i in range(1, n + 1)]}
    mcd = {"entites": [ent(1, "Xyz", *(f"ATT-{i:03}" for i in range(1, n + 1)), ident=["ATT-001"] if cle else [])], "associations": [],
           "contraintes": list(contraintes)}
    k = {"cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-001": "metier"}}} if cle else {}
    return mcd, dico, decisions(index=list(index), moteur=moteur(nom), **k), lectures, "cle_valeur" if nom == "dynamodb" else "document"


def refuse(*a, **k):
    mcd, dico, dec, _, famille = large(*a, **k)
    return " | ".join(documents.defauts(dico, {"regles": []}, mcd, {"lectures": []}, dec, famille, []))


def atts(*n):
    return [f"ATT-{i:03}" for i in n]


def relu(cas, mpd):
    mcd, dico, dec, lectures, famille = cas
    return " | ".join(coherence_documents.fidelite(mcd, dico, mpd, dec, {"lectures": list(lectures)}, famille))


OUI_NON = {"type": "booleen", "longueur": None}


def test_dynamodb_refuse_un_oui_non_en_cle():
    for place in (("ATT-001", "ATT-002"), ("ATT-002",)):
        assert "DynamoDB n'accepte pas de oui/non en clé (d2)" in refuse(3, index=[ix(*place)], d2=OUI_NON)
    assert "DynamoDB n'accepte pas de oui/non en clé" in refuse(3, cle=True, d1=OUI_NON)
    assert construire(*large(3, "mongodb", index=[ix("ATT-001", "ATT-002")], d2=OUI_NON))


def test_dynamodb_ne_propose_pas_un_oui_non_en_cle():
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-002", "=", True), ("ATT-001", "=", "a")], [("ATT-003", "croissant")])]
    mcd, dico, dec, _, famille = large(3, lectures=l, d2=OUI_NON)
    x, = documents.propositions(dico, {"regles": []}, mcd, {"lectures": l}, [], dec, famille)["index"]
    assert x["attributs"] == ["ATT-001", "ATT-003"]
    # Un tri qui commence par un oui/non ne se rend pas : la suite n'entre pas dans l'index.
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")], [("ATT-002", "croissant"), ("ATT-003", "croissant")])]
    x, = documents.propositions(dico, {"regles": []}, mcd, {"lectures": l}, [], dec, famille)["index"]
    assert x["attributs"] == ["ATT-001"]


@pytest.mark.parametrize("n, partition", [(1, 1), (2, 1), (5, 1), (6, 2), (8, 4)])
def test_dynamodb_partage_un_index_entre_partition_et_tri(n, partition):
    cas = large(10, index=[ix(*atts(*range(1, n + 1)))])
    mpd = construire(*cas)
    cles = mpd["collections"][0]["index"][0]["cles"]
    assert (len(cles["partition"]), len(cles["tri"])) == (partition, n - partition)
    cles["partition"], cles["tri"] = [*cles["partition"], *cles["tri"]][:1] * 2, []
    assert "partition et tri ne suivent pas l'ordre" in relu(cas, mpd)


def test_dynamodb_refuse_plus_de_huit_champs():
    assert "10 champs, DynamoDB en accepte 8 par index, 4 de partition et 4 de tri" in refuse(10, index=[ix(*atts(*range(1, 11)))])
    cas = large(10, index=[ix(*atts(*range(1, 9)))])
    mpd = construire(*cas)
    mpd["collections"][0]["index"][0]["champs"].append({"chemin": "d9", "sens": "croissant"})
    assert "9 champs, la base en accepte 8" in relu(cas, mpd)


def test_dynamodb_exige_toute_la_partition():
    """Six champs, donc deux de partition : en chercher un seul ne suffit pas."""
    index = [ix(*atts(*range(1, 7)))]
    un, deux = lec(1, "ENT-001", ["ATT-007"], [("ATT-001", "=", "a")]), lec(2, "ENT-001", ["ATT-007"], [("ATT-001", "=", "a"), ("ATT-002", "=", "b")])
    cas = large(7, lectures=[un, deux], index=index)
    mpd = construire(*cas)
    assert [lue(mpd, f"LEC-00{n}")["acces"] for n in (1, 2)] == ["parcours", "index"]
    faux = copy.deepcopy(mpd)
    lue(faux)["acces"], lue(faux)["par"] = "index", "ix_xyz_d1_d2_d3_d4_d5_d6"
    assert "LEC-001 : l'index annoncé" in relu(cas, faux)
    assert construire(*large(7, lectures=[un], index=[*index, ix("ATT-001")])), "l'index court n'est pas en double"


@pytest.mark.parametrize("egaux, tris", [(9, 0), (3, 6), (8, 2), (1, 5), (5, 4)])
def test_dynamodb_un_index_propose_tient_dans_les_limites(egaux, tris):
    l = [lec(1, "ENT-001", ["ATT-012"], [(a, "=", "x") for a in atts(*range(1, egaux + 1))], [(a, "croissant") for a in atts(*range(egaux + 1, egaux + tris + 1))])]
    mcd, dico, dec, _, famille = large(12, lectures=l)
    for x in documents.propositions(dico, {"regles": []}, mcd, {"lectures": l}, [], dec, famille)["index"]:
        assert lue(construire(mcd, dico, {**dec, "index": [ix(*x["attributs"])]}, l, famille))["acces"] == "index"


def test_dynamodb_longueur_d_un_champ_d_index():
    assert "d2, champ de tri, jusqu'à 1 025 caractères, et DynamoDB y accepte 1 024 octets" in refuse(3, index=[ix("ATT-001", "ATT-002")], d2={"longueur": 1025})
    assert "champ de partition, jusqu'à 2 049" in refuse(3, index=[ix("ATT-001")], d1={"longueur": 2049})
    for change, dit in (({"longueur": 300}, "peut prendre 1 200 octets"), ({"longueur": None}, "de longueur non décidée")):
        cas = large(3, index=[ix("ATT-001", "ATT-002")], d2=change)
        mpd = construire(*cas)
        assert any(dit in a for a in mpd["avertissements"])
        mpd["avertissements"] = [a for a in mpd["avertissements"] if dit not in a]
        assert "longueur de d2 : passé sous silence" in relu(cas, mpd)


def test_dynamodb_dit_le_texte_vide_et_le_nom_trop_court(monkeypatch):
    cas = large(3, index=[ix("ATT-001")])
    mpd = construire(*cas)
    assert any("DynamoDB refuse un texte vide dans une clé ou un index (d1)" in h for h in mpd["hors_base"])
    monkeypatch.setitem(limites_documents.LIMITES["dynamodb"], "nom_min", 3)
    monkeypatch.setitem(coherence_documents.BORNES["dynamodb"], "nom", 3)
    assert construire(*cas)
    mcd = {**cas[0], "entites": [{**cas[0]["entites"][0], "nom": "Un"}]}
    assert "un : DynamoDB refuse un nom de table de moins de 3 caractères" in refus(mcd, cas[1], famille="cle_valeur", moteur=moteur("dynamodb"))


def test_mongodb_32_champs_et_34_chiffres():
    assert "33 champs, MongoDB en accepte 32" in refuse(33, "mongodb", index=[ix(*atts(*range(1, 34)))])
    assert "unicité sur 33 champs" in refuse(33, "mongodb", contraintes=[ctr(1, "unique", attributs=atts(*range(1, 34)))])
    assert construire(*large(33, "mongodb", index=[ix(*atts(*range(1, 33)))]))
    long_ = {"type": "decimal", "longueur": None, "precision": 35, "echelle": 2}
    assert "35 chiffres, un décimal MongoDB en garde 34" in refuse(2, "mongodb", d2=long_)


def test_mongodb_refuse_un_nom_tout_en_chiffres(monkeypatch):
    """JavaScript rangerait « 2024 » avant les autres champs d'un index."""
    from moteur.dialectes_documents import mongodb
    cas = large(2, "mongodb", index=[ix("ATT-001", "ATT-002")], d2={"nom": "2024"})
    pb = " | ".join(documents.defauts(cas[1], {"regles": []}, cas[0], {"lectures": []}, cas[2], cas[4], []))
    assert "xyz.2024 : un nom de champ fait seulement de chiffres" in pb and "« annee_2024 »" in pb
    assert construire(*large(2, d2={"nom": "2024"})), "DynamoDB n'est pas concerné"
    monkeypatch.setattr(limites_documents, "_mongodb", lambda c: None)
    mpd = documents.construire(cas[1], {"regles": []}, cas[0], {"lectures": []}, cas[2], cas[4])
    assert "xyz.2024 : nom de champ fait seulement de chiffres" in relu(cas, mpd)
    with pytest.raises(ValueError, match="nom fait seulement de chiffres"):
        mongodb.fichiers(mpd)


def test_firestore_refuse_les_decimaux_des_les_decisions():
    """Toutes les données d'un coup, avec ce qui sera à revalider ; une donnée hors du modèle ne compte pas."""
    prix = {"type": "decimal", "longueur": None, "precision": 10, "echelle": 2}
    dit = refuse(3, "firestore", d1=prix, d3=prix)
    assert "pour d1 (ATT-001), d3 (ATT-003)." in dit and "d2" not in dit and " | " not in dit
    for attendu in ("plus petite unité", "MongoDB et DynamoDB gardent", "puis le modèle et les cas concrets, seront à relire et à valider de nouveau"):
        assert attendu in dit, attendu
    assert refuse(3, "firestore") == refuse(3, "mongodb", d1=prix) == refuse(3, d1=prix) == ""
    mcd, dico, dec, _, famille = large(2, "firestore")
    dico["donnees"].append(att(9, "total") | prix)
    assert documents.defauts(dico, {"regles": []}, mcd, {"lectures": []}, dec, famille, []) == []


def test_dynamodb_compte_une_requete_par_valeur():
    def plan(valeurs, *index, donnee="ATT-001"):
        l = {**lec(1, "ENT-001", ["ATT-003"]), "filtre": [{"donnee": donnee, "operateur": "parmi", "valeurs": valeurs}]}
        return large(3, lectures=[l], index=index, cle=donnee == "ATT-001" and not index)
    for cas, n in ((plan(["a", "b", "c"], ix("ATT-001")), 3), (plan(["a", "b"]), 2), (plan(["a", "a"], ix("ATT-001")), 1), (plan(["a", "b"]  , ix("ATT-001", "ATT-002"), donnee="ATT-002"), 1)):
        mpd = construire(*cas)
        l = lue(mpd)
        assert l["requetes"] == n and (n == 1 or "Une requête par valeur" in l["remarque"])
        l["requetes"] = n + 1
        assert f"{n + 1} requête(s) annoncée(s), {n} avec" in relu(cas, mpd)


def test_mongodb_une_unicite_ne_suit_qu_une_liste():
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 4)]}
    mcd = {"entites": [ent(1, "X", "ATT-001"), ent(2, "Y", "ATT-002"), ent(3, "Z", "ATT-003")],
           "associations": [rel(1, "VOIR", ("ENT-001", "0,n"), ("ENT-002", "0,n")), rel(2, "LIRE", ("ENT-001", "0,n"), ("ENT-003", "0,n"))],
           "contraintes": [ctr(1, "unique", attributs=["REL-001/ENT-002", "REL-002/ENT-003"])]}
    liens = [lien(f"REL-00{n}", "referencer", dans="ENT-001", max=5) for n in (1, 2)]
    assert "unicité sur deux listes (y_id, z_id)" in refus(mcd, dico, *liens)



def niveaux(monkeypatch, table, *a, liste=False, **k):
    """Garantie de l'unicité CTR-001, et la relecture qui la retrouve."""
    from moteur import dialectes
    monkeypatch.setattr(dialectes, "garanties", lambda nom: table)
    if liste:
        dico = {"donnees": [att(1, "nom x"), att(2, "code", obligatoire=k["plein"]), att(3, "etat")]}
        mcd = {"entites": [ent(1, "X", "ATT-001"), ent(2, "Y", "ATT-002", "ATT-003")],
               "associations": [rel(1, "LIER", ("ENT-001", "0,n"), ("ENT-002", "1,1"))], "contraintes": [ctr(1, "unique", attributs=["ATT-002"], **k["si"])]}
        dec, lectures, famille = decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=5)), (), "document"
    else:
        mcd, dico, dec, lectures, famille = large(*a, **k)
    mpd = documents.construire(dico, {"regles": []}, mcd, {"lectures": []}, dec, famille)
    assert coherence_documents.fidelite(mcd, dico, mpd, dec, {"lectures": []}, famille, table) == []
    u, = mpd["collections"][0]["uniques"]
    return u["garantie"], next((h for h in mpd["hors_base"] if h.startswith(f"{u['nom']} (")), "")


def test_mongodb_unicites_a_part(monkeypatch):
    """Ce qu'aucun essai n'a montré reste à programmer, avec sa raison."""
    table = {"unique": "base", "unique_si": "base", "cle_tableau": "base"}
    for vide, attendu in ((False, "base"), (True, "application")):
        c = [ctr(1, "unique", attributs=["ATT-001"], si={"attribut": "ATT-002", "vide": vide})]
        garantie, dit = niveaux(monkeypatch, table, 3, "mongodb", contraintes=c, d2={"obligatoire": False})
        assert garantie == attendu and ("n'a pas été essayé sur une vraie base" in dit) == vide
    c = [ctr(1, "unique", attributs=["ATT-001"], si={"attribut": "ATT-002", "vide": True})]
    assert niveaux(monkeypatch, {**table, "unique_si_vide": "base"}, 3, "mongodb", contraintes=c, d2={"obligatoire": False}) == ("base", "")
    assert niveaux(monkeypatch, table, liste=True, plein=True, si={}) == ("base", "")
    garantie, dit = niveaux(monkeypatch, table, liste=True, plein=False, si={})
    assert garantie == "application" and "prend un champ absent pour une valeur" in dit
    garantie, dit = niveaux(monkeypatch, table, liste=True, plein=True, si={"si": {"attribut": "ATT-003", "valeurs": ["a"]}})
    assert garantie == "application" and "porte sur le document entier" in dit


def test_firestore_index_composites(monkeypatch):
    assert "101 champs, Firestore en accepte 100" in refuse(101, "firestore", index=[ix(*atts(*range(1, 102)))])
    index = [ix("ATT-001", "ATT-002"), ix("ATT-002", "ATT-003")]
    monkeypatch.setitem(limites_documents.LIMITES["firestore"], "composites", 1)
    assert any("2 index composites : Firestore en accepte 1 par base sans compte" in a for a in construire(*large(3, "firestore", index=index))["avertissements"])
    monkeypatch.setitem(limites_documents.LIMITES["firestore"], "composites_max", 1)
    assert "2 index composites, Firestore en accepte 1 par base" in refuse(3, "firestore", index=index)


def test_firestore_textes_longs_decimaux_et_entrees():
    cas = large(8, "firestore", index=[ix(*atts(*range(1, 8)))], **{f"d{n}": {"longueur": 400} for n in range(1, 8)},
                d8={"type": "decimal", "longueur": None, "precision": 10, "echelle": 2})
    mpd = construire(*cas)
    for dit in ("Firestore n'indexe que le début", "limite d'une entrée d'index", "Firestore n'a pas de nombre décimal exact pour d8"):
        assert any(dit in a for a in mpd["avertissements"]), dit
    mpd["avertissements"] = [a for a in mpd["avertissements"] if "décimal exact" not in a]
    assert "d8 : pas de décimal exact : passé sous silence" in relu(cas, mpd)
    dico = {"donnees": [att(1, "a", "booleen", longueur=None), att(2, "b", "booleen", longueur=None)]}
    mcd = {"entites": [ent(1, "X", "ATT-001"), ent(2, "Y", "ATT-002")], "associations": [rel(1, "VOIR", ("ENT-001", "0,n"), ("ENT-002", "0,n"))], "contraintes": []}
    for maxi, trop in ((20_000, False), (45_000, True)):
        dec = lien("REL-001", "imbriquer", dans="ENT-001", max=maxi)
        dit = refus({**mcd, "associations": [rel(1, "VOIR", ("ENT-001", "0,n"), ("ENT-002", "1,1"))]}, dico, dec, moteur=moteur("firestore"))
        # Une liste d'objets de cette longueur dépasse d'abord la taille d'un document, sauf si ses éléments sont minuscules.
        assert ("entrées d'index" in dit) == trop, dit


def test_la_version_visee_est_dans_le_plan():
    cas = large(2, "mongodb")
    mpd = construire(*cas)
    assert mpd["version"] == MONGO["version"]
    assert relu(cas, {k: v for k, v in mpd.items() if k != "version"}) == "", "un plan plus ancien reste lisible"
    assert "différente de la décision" in relu(cas, {**mpd, "version": "3.6"})
