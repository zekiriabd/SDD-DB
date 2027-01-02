"""Blocages : compréhension, contradictions, conversion infidèle, impact d'une modification."""
import copy
import json
from pathlib import Path

import pytest

from moteur import coherence, controles, mld
from test_parcours import EXEMPLES, p  # noqa: F401

EX = Path(__file__).parent / "exemple"
X = {n: json.loads((EX / f"{n}.json").read_text(encoding="utf-8")) for n in ("mcd", "dictionnaire", "regles")}


def c(type_, **k):
    return {"id": "CTR-900", "justifie_par": ["RG-001"], "type": type_, **k}


@pytest.mark.parametrize("ajout, attendu", [
    ([c("intervalle", attribut="ATT-013", min=30, max=None)], "aucune valeur possible"),
    ([c("intervalle", attribut="ATT-013", min=20, max=None, min_exclu=True)], "aucune valeur possible"),
    ([c("valeurs", attribut="ATT-031", valeurs=["brouillon"])], "listes de valeurs différentes"),
    ([c("verrou", attribut="ATT-031", valeurs=["perdu"], cible="ENT-004")], "ne peut pas valoir perdu"),
    ([c("valeurs", attribut="ATT-012", valeurs=["brouillon", "validé", "rendu", "annulé", "perdu"])], "jamais atteindre perdu"),
    ([c("valeurs", attribut="ATT-012", valeurs=["brouillon", "validé"])], "ne peut pas valoir annulé, rendu"),
])
def test_modele_qui_se_contredit(ajout, attendu):
    assert coherence.contradictions(X["mcd"], X["dictionnaire"]) == []
    m = copy.deepcopy(X["mcd"])
    m["contraintes"] += ajout
    assert any(attendu in x for x in coherence.contradictions(m, X["dictionnaire"])), coherence.contradictions(m, X["dictionnaire"])


def test_defaut_et_identifiant_contradictoires():
    d = copy.deepcopy(X["dictionnaire"])
    att = {a["id"]: a for a in d["donnees"]}
    att["ATT-013"]["defaut"], att["ATT-012"]["defaut"], att["ATT-001"]["obligatoire"] = 50, "rendu", False
    pb = " ".join(coherence.contradictions(X["mcd"], d))
    assert "refusée par les limites" in pb and "n'est pas un état de départ" in pb and "n'est pas obligatoire" in pb


# --- conversion ----------------------------------------------------------------
def convertir(strategie="bigint_auto"):
    # Copie : un test qui abîme le schéma ne doit pas abîmer aussi le modèle d'origine.
    return copy.deepcopy(mld.construire(X["dictionnaire"], X["regles"], X["mcd"],
                                        {**controles.ESSAI, "cle_primaire": {"strategie": strategie, "exceptions": {}}}))


def tab(m, origine):
    return next(t for t in m["tables"] if t["origine"] == origine)


@pytest.mark.parametrize("strategie", ["int_auto", "bigint_auto", "uuid", "mixte"])
def test_conversion_fidele(strategie):
    assert coherence.fidelite(X["mcd"], X["dictionnaire"], convertir(strategie)) == []


def _inverser(m):
    a, b = tab(m, "ENT-001"), tab(m, "ENT-002")
    f = next(f for f in b["cles_etrangeres"] if f["origine"] == "REL-002")
    b["cles_etrangeres"].remove(f)
    a["colonnes"].append({**next(c for c in b["colonnes"] if c["nom"] in f["colonnes"]), "nom": "pret_id"})
    a["cles_etrangeres"].append({**f, "colonnes": ["pret_id"], "table": b["nom"]})


@pytest.mark.parametrize("casse, attendu", [
    (lambda m: tab(m, "ENT-002")["colonnes"].pop(1), "attendu une seule fois"),
    (lambda m: next(c for c in tab(m, "ENT-001")["colonnes"] if c["origine"] == "ATT-001").update(nullable=True), "obligatoire dans le modèle"),
    (lambda m: next(c for c in tab(m, "ENT-002")["colonnes"] if c["origine"] == "REL-002").update(nullable=True), "ne respecte pas les cardinalités"),
    (_inverser, "ne respecte pas les cardinalités"),
    (lambda m: tab(m, "ENT-004").update(uniques=[]), "ne respecte pas les cardinalités"),
    (lambda m: tab(m, "ENT-002")["cles_etrangeres"].clear(), "une seule clé étrangère"),
    (lambda m: tab(m, "REL-003")["cle_primaire"]["colonnes"].pop(), "clé primaire"),
    (lambda m: tab(m, "ENT-003")["checks"].clear(), "contrainte absente"),
    (lambda m: tab(m, "ENT-004")["verrous"].clear(), "contrainte absente"),
    (lambda m: tab(m, "ENT-002")["transitions"][0]["transitions"].pop(), "contrainte absente"),
    (lambda m: tab(m, "ENT-001").update(uniques=[]), "n'est pas unique"),
    (lambda m: m["tables"].remove(tab(m, "ENT-005")), "aucune table"),
])
def test_conversion_infidele_detectee(casse, attendu):
    m = convertir()
    casse(m)
    pb = coherence.fidelite(X["mcd"], X["dictionnaire"], m)
    assert any(attendu in x for x in pb), pb


# --- impact ----------------------------------------------------------------------
# --- réponses approuvées ----------------------------------------------------------
def test_impact_voit_les_parties_sans_identifiant(p):  # noqa: F811
    """`preparation` des cas, et le détail d'une liste d'objets, jamais coupé."""
    from test_parcours import EXEMPLES
    a = {"cas": EXEMPLES["cas"], "preparation": EXEMPLES["preparation"]}
    b = copy.deepcopy(a)
    b["preparation"][0]["valeurs"]["ATT-001"] = "Zola"
    (ligne,) = coherence.differences([a], [b], [])
    assert ligne.startswith("preparation modifié") and "Zola" in ligne
    r = {"id": "REL-001", "nom": "ÉCRIRE", "pattes": [{"entite": "ENT-001", "min": 0, "max": "n"}, {"entite": "ENT-002", "min": 1, "max": "1", "role": "œuvre"}]}
    n = copy.deepcopy(r)
    n["pattes"][1].update(min=0, max="n")
    (ligne,) = coherence.differences([r], [n], [])
    assert "ENT-002" in ligne and "min (1 -> 0)" in ligne and "max (1 -> n)" in ligne and "..." not in ligne, ligne
