"""Contrôles de type faits avant toute génération : contraintes, précisions, valeurs par défaut."""
import copy

import pytest

from moteur import controles
from test_parcours import DICO, MCD, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401


def dico(**types):
    """DICO où chaque donnée citée par son nom reçoit les champs donnés."""
    d = copy.deepcopy(DICO)
    for a in d["donnees"]:
        a.update(types.get(a["nom"], {}))
    return d


def contrainte(type_, **k):
    return {"id": "CTR-001", "justifie_par": ["RG-001"], "type": type_, **k}


def probleme_mcd(p, d, c):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p, {**MCD, "contraintes": [c]}), ecrire(p, "dictionnaire", d)
    return controles.mcd(p)


BORNE = contrainte("intervalle", attribut="ATT-003", min=0, max=None)


@pytest.mark.parametrize("type_", ["date", "date_heure", "heure", "texte", "booleen", "uuid", "binaire"])
def test_intervalle_reserve_aux_nombres(p, type_):  # noqa: F811
    pb = probleme_mcd(p, dico(pages={"type": type_}), BORNE)
    assert any("CTR-001" in x and "intervalle" in x and type_ in x for x in pb), pb


@pytest.mark.parametrize("type_", ["entier", "decimal"])
def test_intervalle_sur_un_nombre_accepte(p, type_):  # noqa: F811
    assert not any("intervalle" in x for x in probleme_mcd(p, dico(pages={"type": type_}), BORNE))


@pytest.mark.parametrize("gauche, droite, operateur, refuse", [
    ("entier", "decimal", "<=", False), ("date", "date", "<", False), ("texte", "texte", "=", False),
    ("booleen", "booleen", "<>", False), ("uuid", "uuid", "=", False),
    ("texte", "entier", "<=", True), ("date", "date_heure", "<", True), ("date", "texte", "=", True),
    ("booleen", "booleen", "<", True), ("uuid", "uuid", ">=", True), ("binaire", "binaire", ">", True),
])
def test_comparaison_entre_types_compatibles(p, gauche, droite, operateur, refuse):  # noqa: F811
    c = contrainte("comparaison", gauche="ATT-002", operateur=operateur, droite="ATT-003")
    pb = probleme_mcd(p, dico(isbn={"type": gauche}, pages={"type": droite}), c)
    assert any("CTR-001" in x and "compar" in x for x in pb) == refuse, pb


@pytest.mark.parametrize("champs, attendu", [
    ({"precision": 40, "echelle": 2}, "précision"), ({"precision": 0, "echelle": 0}, "précision"),
    ({"precision": 5, "echelle": 6}, "échelle"), ({"precision": None, "echelle": 4}, "précision"),
    ({"precision": 38, "echelle": 30}, None), ({"precision": 38, "echelle": 31}, "30 décimales"), ({"precision": 10, "echelle": None}, None), ({}, None),
])
def test_precision_et_echelle(p, champs, attendu):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", dico(pages={"type": "decimal", **champs}))
    pb = controles.extraction(p)
    assert (any("ATT-003" in x and attendu in x for x in pb) if attendu else pb == []), pb
