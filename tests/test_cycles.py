"""Un modèle dont aucune première ligne ne peut être enregistrée est refusé, avec le lien à revoir."""
import copy

import pytest

from moteur import controles, mld
from test_parcours import DICO, MCD, SRC, cadrer, extraire, p, poser_mcd  # noqa: F401


def patte(entite, mini, maxi, role=None):
    return {"entite": entite, "min": mini, "max": maxi, "sources": SRC, **({"role": role} if role else {})}


def cycles(p, *liens, relatifs=()):  # noqa: F811
    """Le modèle d'essai, plus EDITEUR, avec les liens donnés à la place d'ECRIRE."""
    m = copy.deepcopy(MCD)
    m["entites"].append({**copy.deepcopy(m["entites"][0]), "id": "ENT-003", "nom": "EDITEUR", "attributs": [],
                         "isolement_justifie": "essai"})
    for e in m["entites"]:
        e["isolement_justifie"] = "essai"
    for enfant, parent in relatifs:
        m["entites"][enfant - 1]["identifiant"] = {"nature": "relatif", "attributs": [], "relatif_a": [f"ENT-00{parent}"]}
    m["associations"] = [{**copy.deepcopy(MCD["associations"][0]), "id": f"REL-00{i}", "nom": f"LIEN{i}", "pattes": list(x)}
                         for i, x in enumerate(liens, 1)]
    cadrer(p), extraire(p), poser_mcd(p, m)
    return [x for x in controles.mcd(p) if "première ligne" in x]


A, B, C = "ENT-001", "ENT-002", "ENT-003"


def exige(enfant, parent, mini=1, max_parent="n", min_parent=0):
    return patte(enfant, mini, "1"), patte(parent, min_parent, max_parent)


def test_trois_liens_obligatoires_en_boucle(p):  # noqa: F811
    (pb,) = cycles(p, exige(A, B), exige(B, C), exige(C, A))
    assert "AUTEUR exige LIVRE (LIEN1)" in pb and "LIVRE exige EDITEUR (LIEN2)" in pb and "EDITEUR exige AUTEUR (LIEN3)" in pb
    assert "minimum" in pb


def test_boucle_a_deux_et_sur_soi_meme(p):  # noqa: F811
    assert len(cycles(p, exige(A, B), exige(B, A))) == 1
    (pb,) = cycles(p, (patte(A, 1, "1", "eleve"), patte(A, 0, "n", "maitre")))
    assert "AUTEUR exige AUTEUR" in pb


def test_identifiants_relatifs_en_boucle(p):  # noqa: F811
    (pb,) = cycles(p, exige(A, B), exige(B, A), relatifs=((1, 2), (2, 1)))
    assert "identifiant" in pb


def test_deux_boucles_separees_et_branche_voisine(p):  # noqa: F811
    (pb,) = cycles(p, exige(A, B), exige(B, A), exige(C, A))
    assert "EDITEUR" not in pb, "EDITEUR dépend de la boucle sans en faire partie"
    assert len(cycles(p, exige(A, B), exige(B, A), (patte(C, 1, "1", "x"), patte(C, 0, "n", "y")))) == 2


@pytest.mark.parametrize("liens", [
    (exige(A, B), exige(B, C), exige(C, A, mini=0)),
    (exige(A, B), exige(B, C), exige(A, C)),
    # Une paire obligatoire des deux côtés ne donne qu'une clé étrangère.
    (exige(A, B, max_parent="1", min_parent=1),),
    ((patte(A, 0, "1", "filleul"), patte(A, 0, "n", "parrain")),),
    # Un minimum de 1 côté n n'est pas garanti par la base : il ne bloque pas l'enregistrement.
    (exige(A, B, min_parent=1), (patte(B, 1, "n"), patte(A, 1, "n"))),
])
def test_modele_remplissable(p, liens):  # noqa: F811
    assert cycles(p, *liens) == []


def test_un_un_facultatif_des_deux_cotes():
    m = copy.deepcopy(MCD)
    a, b = m["associations"][0]["pattes"]
    a.update(min=0, max="1"), b.update(min=0, max="1")
    (vu,) = [x for x in mld.construire(DICO, {"regles": []}, m, controles.ESSAI)["avertissements"] if "1-1" in x]
    assert "vide" in vu and "entité à part" in vu
    b["min"] = 1
    (vu,) = [x for x in mld.construire(DICO, {"regles": []}, m, controles.ESSAI)["avertissements"] if "1-1" in x]
    assert "entité à part" not in vu
