"""Champs facultatifs du dictionnaire : format, exemple, unité, formule, moment où la valeur est figée."""
import copy

import pytest

from moteur import approuver as validation, commun, controles, dossier
from test_parcours import DICO, cadrer, ecrire, extraire, p  # noqa: F401

ENRICHI = copy.deepcopy(DICO)
ENRICHI["donnees"][1].update(longueur=13, format="13 chiffres", exemple="9780000000002")
ENRICHI["donnees"][2].update(calculee=True, formule="somme des chapitres", unite="pages", figee=True, fige_quand="à la parution")
MOTS = ("13 caractères au plus", "13 chiffres", "9780000000002", "somme des chapitres", "unité : pages", "à la parution")


def preparer(p, dico):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", dico)


def test_champs_facultatifs(p):  # noqa: F811
    for dico in (DICO, ENRICHI):
        preparer(p, dico)
        assert controles.extraction(p) == []
    vides = copy.deepcopy(DICO)
    vides["donnees"][0].update(dict.fromkeys(("format", "exemple", "unite", "formule", "fige_quand")))
    preparer(p, vides)
    assert controles.extraction(p) == []


def test_montres_a_la_validation_et_dans_le_dossier(p, capsys):  # noqa: F811
    preparer(p, ENRICHI)
    validation.presenter(p, "dictionnaire")
    vu, ecrit = capsys.readouterr().out, dossier.texte(p, None)
    for mot in MOTS:
        assert mot in vu and mot in ecrit, mot


def test_approuves_avec_le_dictionnaire(p):  # noqa: F811
    preparer(p, DICO)
    avant = commun.empreintes(p)["dictionnaire"]
    preparer(p, ENRICHI)
    assert commun.empreintes(p)["dictionnaire"] != avant


@pytest.mark.parametrize("champ, attendu", [({"formule": "a + b"}, "formule"), ({"fige_quand": "à la vente"}, "figée")])
def test_champ_qui_contredit_la_donnee(p, champ, attendu):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0].update(champ)
    preparer(p, d)
    (pb,) = controles.extraction(p)
    assert "ATT-001 (nom)" in pb and attendu in pb
