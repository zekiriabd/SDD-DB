"""Trois relectures isolées : chacune couvre ce qui existe, et ne se contourne pas."""

import pytest

from moteur import commun, projet as pilote, relectures
from test_parcours import cadrer, ecrire, extraire, p, question  # noqa: F401


@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    cadrer(p), extraire(p)
    return p


# --- défauts trouvés par un projet réel de 71 questions -------------------------------------------------
def changer(p, nom, liste, i, **k):  # noqa: F811
    x = commun.charger(p, nom)
    x[liste] = [{**e, **k} if e["id"] == i else e for e in x[liste]]
    ecrire(p, nom, x)


def test_gravite_facultative_et_controlee():
    r = {"nature": "oubli", "element": "e", "constat": "c", "source": None}
    from moteur import controles
    for g, ok in (("bloquant", True), ("a_preciser", True), ("grave", False)):
        assert (controles.schema("relecture", {"remarques": [{**r, "id": "REM-001", "gravite": g}]}) == []) is ok


# --- relecture du lot précédent --------------------------------------------------------------------------
def test_la_raison_d_une_reponse_technique_ne_perime_pas_le_schema(pret):
    """Un projet généré avant que la raison soit approuvée garde son résultat."""
    from moteur import generation
    questions = [question(50, "technique", "moteur", raison="r")]
    ecrire(pret, "questions", {"questions": questions})
    avant = generation.empreinte_entrees(pret)
    assert avant == commun.empreinte([commun.charger(pret, n) for n in generation.ENTREES] + [
        [{k: q.get(k) for k in ("id", "question", "statut", "reponse", "justification", "bloquante", "sans_effet")} for q in questions]])
    changer(pret, "questions", "questions", "Q-050", raison="autre")
    assert generation.empreinte_entrees(pret) == avant
