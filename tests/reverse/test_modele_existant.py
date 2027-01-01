"""Le modèle d'une base existante : ce que le catalogue impose, et ce qu'il laisse voir de suspect."""
import xml.etree.ElementTree as ET

import modele_existant as me
import pytest

from sdd_reverse import db_schema_live as dsl


def base(tables, cles=None, liens=(), index=(), checks=(), sans=()):
    """tables : {nom: "Id:int Nom:varchar?"}, « ? » pour une colonne qui peut être vide. Clé : la première colonne, sauf `cles`."""
    col, pk = [], []
    for t, texte in tables.items():
        champs = [c.partition(":") for c in texte.split()]
        for i, (n, _, ty) in enumerate(champs, 1):
            col.append(("dbo", t, n, i, ty.rstrip("?"), None, None, None, int(ty.endswith("?")), None, 0, 0, None))
        for i, c in enumerate((cles or {}).get(t, [champs[0][0]]), 1):
            pk.append(("dbo", t, f"PK_{t}", c, i))
    lignes = {"columns": col, "primary_keys": pk, "foreign_keys": [(n, "dbo", a, c, "dbo", b, d) for n, a, c, b, d in liens],
              "indexes": [("dbo", t, n, c, u, 0, i) for n, t, cs, u in index for i, c in enumerate(cs, 1)], "checks": [("dbo", *c) for c in checks]}
    return dsl.build_live_schema({k: v for k, v in lignes.items() if k not in sans}, [], project="V", database="V", db_type="sqlserver")


def lus(schema):
    """{association: {entité: (min, max)}}"""
    m = me.construire(schema)["mcd"]
    noms = {x["id"]: x["nom"] for x in m["entites"]}
    return {r["nom"]: {noms[p["entite"]]: (p["min"], p["max"]) for p in r["pattes"]} for r in m["associations"]}


VENTES = {"Client": "Id:int Nom:varchar", "Commande": "Id:int ClientId:int LivreurId:int?", "Livreur": "Id:int"}
LIENS = [("F1", "Commande", "ClientId", "Client", "Id"), ("F2", "Commande", "LivreurId", "Livreur", "Id")]


def test_une_cle_etrangere_donne_ses_cardinalites():
    assert lus(base(VENTES, liens=LIENS)) == {"ClientId": {"Commande": (1, "1"), "Client": (0, "n")}, "LivreurId": {"Commande": (0, "1"), "Livreur": (0, "n")}}
    m = me.construire(base(VENTES, liens=LIENS))
    assert [d["nom"] for d in m["dico"]["donnees"]] == ["Id", "Nom", "Id", "Id"], "une clé étrangère se lit dans l'association, pas dans l'entité"


@pytest.mark.parametrize("index, attendu", [([("U", "Commande", ["ClientId"], 1)], "1"), ([("U", "Commande", ["ClientId"], 0)], "n"), ([("U", "Commande", ["ClientId", "LivreurId"], 1)], "n")])
def test_un_index_unique_sur_le_lien_donne_un_pour_un(index, attendu):
    assert lus(base(VENTES, liens=LIENS, index=index))["ClientId"]["Client"] == (0, attendu)


def test_une_table_de_jonction_devient_une_association_et_garde_ses_donnees():
    t = {"Commande": "Id:int", "Produit": "Code:varchar", "Ligne": "CommandeId:int ProduitCode:varchar Qte:int"}
    liens = [("F1", "Ligne", "CommandeId", "Commande", "Id"), ("F2", "Ligne", "ProduitCode", "Produit", "Code")]
    s = base(t, {"Ligne": ["CommandeId", "ProduitCode"]}, liens)
    m = me.construire(s)
    assert lus(s) == {"Ligne": {"Commande": (0, "n"), "Produit": (0, "n")}} and m["jonctions"] == ["Ligne"]
    assert [d["nom"] for d in m["dico"]["donnees"] if d["id"] in m["mcd"]["associations"][0]["attributs"]] == ["Qte"]
    # Un numéro de plus dans la clé, ou une table qui la cite : c'est une entité.
    assert me.construire(base({**t, "Ligne": t["Ligne"] + " Rang:int"}, {"Ligne": ["CommandeId", "ProduitCode", "Rang"]}, liens))["jonctions"] == []
    assert me.construire(base({**t, "Retour": "Id:int C:int P:varchar"}, {"Ligne": ["CommandeId", "ProduitCode"]},
                              [*liens, ("F3", "Retour", "C", "Ligne", "CommandeId"), ("F3", "Retour", "P", "Ligne", "ProduitCode")]))["jonctions"] == []


def test_cle_de_plusieurs_colonnes_un_seul_lien():
    s = base({"Vol": "Ligne:int Jour:date", "Billet": "Id:int Ligne:int Jour:date?"}, {"Vol": ["Ligne", "Jour"]},
             [("F", "Billet", "Ligne", "Vol", "Ligne"), ("F", "Billet", "Jour", "Vol", "Jour")])
    assert lus(s) == {"Ligne, Jour": {"Billet": (0, "1"), "Vol": (0, "n")}}, "une colonne vide suffit à rendre le lien facultatif"


def test_deux_liens_vers_la_meme_table_et_un_lien_vers_soi():
    s = base({"Agent": "Id:int ChefId:int?", "Contrat": "Id:int DepartId:int RetourId:int?"}, liens=[
        ("F1", "Contrat", "DepartId", "Agent", "Id"), ("F2", "Contrat", "RetourId", "Agent", "Id"), ("F3", "Agent", "ChefId", "Agent", "Id")])
    r = {x["nom"]: [p.get("role") for p in x["pattes"]] for x in me.construire(s)["mcd"]["associations"]}
    assert r == {"DepartId": [None, "DepartId"], "RetourId": [None, "RetourId"], "ChefId": ["porte le lien", "désigné"]}


def test_ce_que_le_catalogue_laisse_voir():
    c = me.construire(base({**VENTES, "Facture": "Id:int Client_Id:int Code:int", "Journal": "Texte:varchar"}, {"Journal": []}, LIENS, [("I", "Commande", ["ClientId"], 0)]))["constats"]
    assert c == {"Tables sans clé primaire": ["Journal"], "Liens probables, sans clé étrangère": ["Facture.Client_Id → Client"],
                 "Tables sans aucun lien": ["Facture", "Journal"], "Clés étrangères sans index": ["Commande (LivreurId)"]}


def test_un_catalogue_illisible_n_accuse_personne():
    m = me.construire(base(VENTES, sans=("primary_keys", "foreign_keys", "indexes")))
    assert m["constats"] == {} and m["manque"] == {"primary_keys", "foreign_keys", "indexes"}


def test_type_different_ou_nom_ambigu_pas_de_lien_suppose():
    assert "Liens probables, sans clé étrangère" not in me.construire(base({"Client": "Id:int", "Facture": "Id:int ClientId:varchar"}))["constats"]
    assert "Liens probables, sans clé étrangère" not in me.construire(base({"Client": "Id:int", "T_Client": "Id:int", "Facture": "Id:int ClientId:int"}))["constats"]


def test_une_table_sans_cle_ne_recoit_pas_d_identifiant(tmp_path):
    s = base({"Journal": "Texte:varchar", "Client": "Id:int", "Passeport": "ClientId:int Num:varchar"}, {"Journal": []}, [("F", "Passeport", "ClientId", "Client", "Id")])
    me.ecrire(tmp_path, "V", s)
    d = (tmp_path / "modele-existant.svg").read_text(encoding="utf-8")
    assert "identifiant technique" not in d and "aucun identifiant" in d and "identifiant hérité" in d
    t = (tmp_path / me.FICHE).read_text(encoding="utf-8")
    assert "| Journal | aucun |" in t and "| Passeport | sans donnée propre, avec l'entité liée |" in t and "3 entités, 1 association." in t


def test_homonymes_de_deux_schemas():
    s = base({"Client": "Id:int"})
    s["entities"].append({**s["entities"][0], "schema": "ventes", "qualifiedName": "ventes.Client"})
    assert [x["nom"] for x in me.construire(s)["mcd"]["entites"]] == ["dbo.Client", "ventes.Client"]


def test_grande_base_en_plusieurs_dessins_sans_rien_perdre(tmp_path):
    n = 95
    s = base({f"T{i}": "Id:int ParentId:int?" for i in range(n)} | {"Seule": "Id:int"}, liens=[(f"F{i}", f"T{i}", "ParentId", f"T{i // 3}", "Id") for i in range(1, n)])
    r = me.ecrire(tmp_path, "Grande", s)
    assert len(r["dessins"]) >= 4 and all((tmp_path / f).is_file() for f in r["dessins"])
    groupes = me.groupes(me.construire(s)["mcd"])
    assert all(len(g) <= me.PAR_DESSIN for g in groupes) and len({i for g in groupes for i in g}) == sum(map(len, groupes)) == n
    t = (tmp_path / me.FICHE).read_text(encoding="utf-8")
    assert "Liens entre deux dessins" in t and "| Seule |" in t and t.count("pour 1 T") == 2 * (n - 1)
    me.ecrire(tmp_path, "Grande", base(VENTES, liens=LIENS))
    assert [f.name for f in tmp_path.glob("*.svg")] == ["modele-existant.svg"], "les dessins d'avant ne restent pas"


def test_un_nom_de_table_piege_ne_casse_ni_le_dessin_ni_la_fiche(tmp_path):
    me.ecrire(tmp_path, "V", base({"<b>&|x": "Id:int"}, checks=[("<b>&|x", "CK", "a < 1 | b")]))
    ET.parse(tmp_path / "modele-existant.svg")
    assert "&lt;b>&\\|x" in (tmp_path / me.FICHE).read_text(encoding="utf-8")


# --- après une lecture ----------------------------------------------------------------------------------------
def test_la_lecture_rend_le_modele(tmp_path):
    p, avertir = tmp_path / "Ventes", []
    p.mkdir()
    assert me.lien(p) is None and me.rendre(p, None, avertir) is None
    r = me.rendre(p, base(VENTES, liens=LIENS), avertir)
    assert r == {"fiche": "projets/Ventes/modele-existant.md", "dessins": ["modele-existant.svg"], "entites": 3, "associations": 2, "a_regarder": {"Clés étrangères sans index": 2}}
    assert me.lien(p) == r["fiche"] and avertir == []
    assert me.rendre(p, base({}), avertir) is None


def test_un_dessin_rate_ne_perd_pas_la_lecture(tmp_path, monkeypatch):
    avertir = []
    monkeypatch.setattr(me, "ecrire", lambda *_: 1 / 0)
    assert me.rendre(tmp_path, base(VENTES), avertir) is None and "modèle conceptuel non dessiné, ZeroDivisionError" in avertir[0]
