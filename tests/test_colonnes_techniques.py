"""Réponses techniques : chacune produit une colonne, une ligne « à traiter dans l'application », ou un refus clair."""
import copy

import pytest

from moteur import coherence, controles, exemples, generation, mld
from moteur.dialectes.base import attendu, ecarts
from test_decisions import controler
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import DECISIONS, DICO, EXEMPLES, MCD, REGLES, p  # noqa: F401

TOUT = {"creation": {"tables": "toutes", "auteur": True}, "modification": {"tables": "toutes", "auteur": True},
        "suppression_logique": {"tables": ["ENT-002"], "auteur": True}, "version": {"tables": "toutes"},
        "societe": {"tables": ["ENT-001", "REL-003"]}}


def techniques(mpd):
    return {t["origine"]: [c["nom"] for c in t["colonnes"] if (c["origine"] or "").startswith("decision:")] for t in mpd["tables"]}


def fidele(mpd, **decisions):
    return coherence.fidelite(lire("mcd"), lire("dictionnaire"), mpd, {**lire("decisions"), **decisions})


def test_colonnes_ajoutees_selon_leur_portee():
    mpd = schema_neutre(colonnes_techniques=TOUT)
    assert controles.schema("mpd-relationnel", mpd) == [] and fidele(mpd, colonnes_techniques=TOUT) == []
    commun = ["cree_le", "cree_par", "modifie_le", "modifie_par"]
    assert techniques(mpd) == {
        "ENT-001": commun + ["version", "societe"], "ENT-002": commun + ["supprime_le", "supprime_par", "version"],
        "ENT-003": commun + ["version"], "ENT-004": commun + ["version"], "ENT-005": commun + ["version"],
        "REL-003": commun + ["version", "societe"]}
    pascal = techniques(schema_neutre(colonnes_techniques={"creation": {"tables": ["ENT-001"]}}, nommage="PascalCase"))
    assert pascal["ENT-001"] == ["CreeLe"] and pascal["ENT-002"] == []


def test_ce_que_la_base_ne_fait_pas_est_dit():
    hors = "\n".join(schema_neutre(colonnes_techniques=TOUT)["hors_base"])
    for mot in ("cree_par", "modifie_le", "supprime_le", "version", "societe", "toutes sociétés confondues"):
        assert mot in hors


@pytest.mark.parametrize("casse", [
    lambda t: t["colonnes"].remove(next(c for c in t["colonnes"] if c["nom"] == "version")),
    lambda t: next(c for c in t["colonnes"] if c["nom"] == "version").update(nullable=True),
    lambda t: next(c for c in t["colonnes"] if c["nom"] == "cree_le").update(defaut=None),
    lambda t: next(c for c in t["colonnes"] if c["nom"] == "cree_le").update(origine="decision:inconnue")])
def test_fidelite_compare_aux_decisions(casse):
    mpd = schema_neutre(colonnes_techniques=TOUT)
    casse(mpd["tables"][0])
    assert any("technique" in x for x in fidele(mpd, colonnes_techniques=TOUT))


def test_colonne_technique_sans_decision_refusee():
    assert any("technique" in x for x in fidele(schema_neutre(colonnes_techniques=TOUT)))


@pytest.mark.parametrize("decisions, attendu", [
    ({"colonnes_techniques": {"version": {"tables": ["ENT-009"]}}}, "ENT-009 ne donne pas de table"),
    ({"colonnes_techniques": {"version": {"tables": ["REL-001"]}}}, "REL-001 ne donne pas de table"),
    ({"donnees_personnelles": [{"attribut": "ATT-099", "conservation": "1 an"}]}, "ATT-099"),
    ({"donnees_personnelles": [{"attribut": "ATT-001", "conservation": "1 an"}]}, "pas une donnée personnelle"),
])
def test_decision_fausse_refusee(p, decisions, attendu):  # noqa: F811
    pb = controler(p, **decisions)
    assert any(attendu in x for x in pb), pb
    with pytest.raises(ValueError):
        mld.construire(DICO, REGLES, MCD, {**DECISIONS, **decisions})


def test_nom_deja_pris_par_une_donnee():
    dico = copy.deepcopy(DICO)
    dico["donnees"][0]["nom"] = "version"
    with pytest.raises(ValueError, match="version.*portée"):
        mld.construire(dico, REGLES, MCD, {**DECISIONS, "colonnes_techniques": {"version": {"tables": "toutes"}}})


def test_donnees_personnelles_inventoriees():
    dico = copy.deepcopy(DICO)
    for a in dico["donnees"][:2]:
        a["donnee_personnelle"] = True
    dec = {**DECISIONS, "donnees_personnelles": [{"attribut": "ATT-001", "conservation": "3 ans après le dernier livre"}]}
    mpd = mld.construire(dico, REGLES, MCD, dec)
    assert any("auteur.nom" in x and "3 ans après" in x for x in mpd["hors_base"])
    assert any("livre.isbn" in x and "conservation" in x for x in mpd["avertissements"])


def test_notes_reprises_dans_le_rapport(p):  # noqa: F811
    from test_parcours import METIER, TECHNIQUE, ecrire
    notes = {"transactions": "Une commande et ses lignes\nsont créées ensemble"}
    assert controler(p, notes=notes, moteur={"nom": "autre", "saisi": "MariaDB", "version": None}) == []
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE}), ecrire(p, "exemples", EXEMPLES)
    generation.generer(p)
    assert "- transactions : Une commande et ses lignes sont créées ensemble" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")


def test_sur_une_vraie_base(d, base):  # noqa: F811
    mpd, x = schema_neutre(colonnes_techniques=TOUT), lire("exemples")
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    cas = exemples.instructions(d, mpd, x)
    assert exemples.jouer(base, cas) == []
    # Un prêt validé peut encore passer à « rendu » : la trace de cette modification suit. Le reste demeure figé.
    prep = next(c for c in cas if c["phrase"].startswith("Un prêt validé peut être rendu"))["sql"]
    maj, ou = prep[-1].split(" WHERE ")
    q = d.citer
    assert base.jouer(prep[:-1] + [f"{maj}, {q('modifie_par')} = 'x', {q('version')} = 2 WHERE {ou}"]) is None
    assert base.jouer(prep[:-1] + [f"{maj}, {q('supprime_par')} = 'x' WHERE {ou}"])[0] == len(prep) - 1
