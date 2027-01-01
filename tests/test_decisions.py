"""Décisions techniques : chacune désigne un élément qui existe dans le modèle, sinon elle est refusée en clair."""
import pytest

from moteur import controles, mld
from test_parcours import DECISIONS, DICO, MCD, REGLES, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401


def index(table, *attributs):
    return {"index": [{"table": table, "attributs": list(attributs), "justification": "recherche"}]}


def controler(p, **decisions):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, **decisions})
    return controles.decisions(p)


def test_decisions_coherentes_acceptees(p):  # noqa: F811
    assert controler(p) == []
    assert controler(p, **index("ENT-002", "ATT-003", "REL-001"),
                     suppressions=[{"association": "REL-001", "action": "cascade"}],
                     cle_primaire={"strategie": "bigint_auto", "exceptions": {"ENT-001": "uuid"}}) == []


@pytest.mark.parametrize("decisions, attendu", [
    (index("ENT-009", "ATT-001"), "ENT-009 ne donne pas de table"),
    (index("REL-001", "ATT-001"), "REL-001 ne donne pas de table"),
    (index("ENT-002", "ATT-001"), "ATT-001 est une colonne de auteur"),      # le cas de l'audit : attribut d'une autre table
    (index("ENT-002", "ATT-099"), "ATT-099 ne correspond à aucune colonne"),
    (index("ENT-001", "REL-001"), "REL-001 est une colonne de livre"),
    ({"suppressions": [{"association": "REL-009", "action": "cascade"}]}, "association inconnue REL-009"),
    ({"suppressions": [{"association": "REL-001", "patte": "ENT-002", "action": "cascade"}]}, "aucune clé étrangère"),
    ({"cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-009": "mixte"}}}, "entité inconnue ENT-009"),
])
def test_decision_qui_ne_designe_rien_refusee(p, decisions, attendu):  # noqa: F811
    pb = controler(p, **decisions)
    assert any(attendu in x for x in pb), pb
    # Le moteur ne construit pas non plus un schéma à partir d'une telle décision : ni colonne inventée, ni KeyError.
    with pytest.raises(ValueError):
        mld.construire(DICO, REGLES, MCD, {**DECISIONS, **decisions})


def test_un_message_par_decision_fausse(p):  # noqa: F811
    pb = controler(p, index=index("ENT-009", "ATT-001")["index"] + index("ENT-002", "ATT-001")["index"],
                   suppressions=[{"association": "REL-009", "action": "cascade"}])
    assert len(pb) == 3, pb
