"""Les liens sont inventoriés et prouvés avant le modèle, puis retrouvés dedans."""
import copy

import pytest

from moteur import controles, liens
from test_parcours import DICO, MCD, METIER, SRC, cadrer, ecrire, extraire, p, poser_mcd, question  # noqa: F401


def dico(**cote):
    d = copy.deepcopy(DICO)
    d["liens"][0]["cotes"][1].update(cote)
    return d


def extraction(p, d, qs=METIER):  # noqa: F811
    cadrer(p), extraire(p, qs), ecrire(p, "dictionnaire", d)
    return controles.extraction(p)


def test_inventaire_obligatoire(p):  # noqa: F811
    (pb,) = extraction(p, {k: v for k, v in DICO.items() if k != "liens"})
    assert "`liens` manque" in pb
    assert liens.inventaire({"concepts": DICO["concepts"][:1]}, []) == [], "un seul concept : rien à relier"


@pytest.mark.parametrize("trou", [{"min": None}, {"max": None}, {"sources": []}])
def test_nombre_non_prouve_devient_une_question(p, trou):  # noqa: F811
    (pb,) = extraction(p, dico(**trou))
    assert "LIE-001, côté CPT-002" in pb and "cardinalite" in pb
    q = question(40, "metier", "cardinalite", concerne=["LIE-001"])
    assert extraction(p, dico(**trou), [*METIER, q]) == []
    (pb,) = controles.questionnaire(p, "metier")
    assert "lien à établir, LIE-001" in pb and "livre" in pb, "une réponse non reportée ne suffit pas"


def test_source_et_concept_verifies(p):  # noqa: F811
    faux = [{**SRC[0], "citation": "inventé"}]
    (pb,) = extraction(p, dico(sources=faux))
    assert "LIE-001, côté CPT-002" in pb and "introuvable" in pb
    assert any("concept inconnu CPT-009" in x for x in extraction(p, dico(concept="CPT-009")))


def modele(p, m):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p, m)
    return controles.mcd(p)


def test_lien_valide_retrouve_dans_le_modele(p):  # noqa: F811
    assert modele(p, MCD) == []
    m = copy.deepcopy(MCD)
    del m["associations"][0]["liens"]
    assert any("LIE-001 : lien validé absent" in x for x in modele(p, m))
    m["entites"][0]["liens"] = ["LIE-001"]
    assert any("cite LIE-001 sur l'association" in x for x in modele(p, m)), "l'entité est l'un des deux concepts, pas le lien"
    m["associations"][0]["liens"] = ["LIE-001", "LIE-009"]
    assert any("lien inconnu LIE-009" in x for x in modele(p, m))


def test_association_sans_lien_valide(p):  # noqa: F811
    m = copy.deepcopy(MCD)
    m["associations"].append({**copy.deepcopy(m["associations"][0]), "id": "REL-002", "nom": "RELIRE"})
    del m["associations"][1]["liens"]
    assert any("REL-002 RELIRE : aucun lien validé" in x for x in modele(p, m))


def test_nombres_impossibles_a_comparer(p):  # noqa: F811
    m = copy.deepcopy(MCD)
    del m["entites"][0]["concept"]
    m["entites"][0]["attributs"], m["entites"][1]["attributs"] = [], ["ATT-001", "ATT-002", "ATT-003"]
    assert any("REL-001 : nombres impossibles à comparer" in x for x in modele(p, m))


def _patte(e, mi, ma):
    return {"entite": e, "min": mi, "max": ma, "sources": SRC}


def test_lien_d_un_concept_a_lui_meme():
    d = {**DICO, "liens": [{"id": "LIE-001", "sources": SRC, "cotes": [
        {"concept": "CPT-001", "verbe": v, "min": 0, "max": m, "sources": SRC} for v, m in (("parraine", "n"), ("est parrainé par", "1"))]}]}
    m = {"entites": [{"id": "ENT-001", "attributs": [], "concept": "CPT-001"}], "associations": [
        {"id": "REL-001", "nom": "PARRAINER", "liens": ["LIE-001"], "pattes": [_patte("ENT-001", 0, "1"), _patte("ENT-001", 0, "n")]}]}
    assert liens.places(m, d) == []
    m["associations"][0]["pattes"][0]["max"] = "n"
    assert any("nombres différents" in x for x in liens.places(m, d))


def test_lien_devenu_entite():
    m = {"entites": [{"id": "ENT-001", "attributs": [], "concept": "CPT-001"}, {"id": "ENT-002", "attributs": [], "concept": "CPT-002"},
                     {"id": "ENT-003", "attributs": [], "liens": ["LIE-001"]}],
         "associations": [{"id": "REL-001", "nom": "A", "pattes": [_patte("ENT-001", 0, "n"), _patte("ENT-003", 1, "1")]},
                          {"id": "REL-002", "nom": "B", "pattes": [_patte("ENT-002", 1, "1"), _patte("ENT-003", 1, "1")]}]}
    assert liens.places(m, DICO) == []
    m["associations"][1]["pattes"][0]["max"] = "n"
    assert any("ENT-003, patte ENT-002 : 1,n contredit" in x for x in liens.places(m, DICO))
    del m["associations"][1]
    assert any("n'est reliée à aucune entité du concept CPT-002" in x for x in liens.places(m, DICO))


def test_nombre_du_modele_contredit_le_lien_valide(p):  # noqa: F811
    m = copy.deepcopy(MCD)
    m["associations"][0]["pattes"].reverse()
    assert modele(p, m) == [], "l'ordre des pattes ne compte pas"
    m["associations"][0]["pattes"][0]["min"] = 0
    assert any("ENT-002 : 0,1 contredit le lien validé LIE-001 (1,1)" in x for x in modele(p, m))


def test_phrases():
    assert liens.phrases(DICO, DICO["liens"][0]) == [
        "un élément « auteur » écrit zéro, un ou plusieurs « livre »", "un élément « livre » est écrit par exactement un « auteur »"]
