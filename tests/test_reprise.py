"""Couper le parcours en sessions courtes : une pause au bon moment, une seule fois, et un résumé qui suffit à repartir."""

import pytest

from moteur import commun, lot, projet as pilote
from test_parcours import DICO, cadrer, ecrire, extraire, p, question  # noqa: F401

@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    return p


def test_le_lot_remet_les_citations(pret):
    """Une source de document donnée par sa seule référence, comme dans le résumé."""
    cadrer(pret), extraire(pret)
    avant = next(a for a in DICO["donnees"] if any(s["type"] == "source" for s in a["sources"]))
    citee = next(s for s in avant["sources"] if s["type"] == "source")
    ecrire(pret, "lot", {"dictionnaire": {"donnees": [{"id": avant["id"], "sources": [{"type": "source", "ref": citee["ref"]}, {"type": "question", "ref": "Q-001"}]}]}})
    lot.enregistrer(pret)
    apres = next(a for a in commun.charger(pret, "dictionnaire")["donnees"] if a["id"] == avant["id"])["sources"]
    assert citee in apres and {"type": "question", "ref": "Q-001"} in apres
    ecrire(pret, "lot", {"dictionnaire": {"donnees": [{"id": avant["id"], "sources": [{"type": "source", "ref": "SRC-999"}]}]}})
    with pytest.raises(commun.ErreurProjet):
        lot.enregistrer(pret)


def test_les_citations_d_un_cote_restent_a_leur_cote():
    s = lambda c: {"type": "source", "ref": "SRC-001", "citation": c}      # noqa: E731
    neuf = {"cotes": [{"concept": "CPT-002", "sources": [{"type": "source", "ref": "SRC-001"}]}, {"concept": "CPT-001", "sources": [{"type": "source", "ref": "SRC-001"}]}]}
    lot._citer(neuf, {"cotes": [{"concept": "CPT-001", "sources": [s("un")]}, {"concept": "CPT-002", "sources": [s("deux")]}]})
    assert [x["sources"] for x in neuf["cotes"]] == [[s("deux")], [s("un")]]
