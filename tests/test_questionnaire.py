"""Le questionnaire est complet par concept, ordonné, et chaque réponse a un effet connu."""
import copy

import pytest

from moteur import controles
from test_parcours import MCD, METIER, cadrer, extraire, p, poser_mcd, question  # noqa: F401


# --- sujets exigés par concept ---------------------------------------------------------
# --- chaque réponse a un effet -----------------------------------------------------------
# --- ordre et dépendances ----------------------------------------------------------------
def ouverte(i, sujet, **k):
    return question(i, "metier", sujet, statut="ouverte", bloquante=True, question=f"q{i}", **k)


@pytest.mark.parametrize("a, b, attendu", [(["Q-099"], [], "question inconnue Q-099"), (["Q-030"], [], "boucle"),
                                          (["Q-031"], ["Q-030"], "boucle")])
def test_dependance_impossible(p, a, b, attendu):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, ouverte(30, "autre", depend_de=a), ouverte(31, "autre", depend_de=b)])
    assert any(attendu in x for x in controles.extraction(p)), controles.extraction(p)


def test_concept_inconnu(p):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, ouverte(30, "autre", concerne=["CPT-009"])])
    assert any("CPT-009" in x for x in controles.extraction(p))


# --- fiche de chaque concept ---------------------------------------------------------------
# --- preuve par patte ------------------------------------------------------------------------
def test_chaque_patte_prouvee(p):  # noqa: F811
    cadrer(p), extraire(p)
    for sources, attendu in ((None, "sans preuve"),
                             ([{"type": "question", "ref": "Q-099"}], "source inconnue Q-099"),
                             ([{"type": "source", "ref": "SRC-001", "citation": "inventé"}], "citation introuvable")):
        m = copy.deepcopy(MCD)
        patte = m["associations"][0]["pattes"][1]
        patte.pop("sources")
        if sources is not None:
            patte["sources"] = sources
        poser_mcd(p, m)
        assert any("REL-001" in x and "LIVRE" in x and attendu in x for x in controles.mcd(p)), (sources, controles.mcd(p))


# --- sujets et séries ----------------------------------------------------------------------
# --- constats de relecture -------------------------------------------------------------------
