"""Le questionnaire est complet par concept, ordonné, et chaque réponse a un effet connu."""
import copy

import pytest

from moteur import controles
from test_parcours import DICO, MCD, METIER, cadrer, ecrire, extraire, p, poser_mcd, question  # noqa: F401


def reste(p, qs, dico=DICO):  # noqa: F811
    cadrer(p), extraire(p, qs), ecrire(p, "dictionnaire", dico)
    assert controles.extraction(p) == [], controles.extraction(p)
    return controles.questionnaire(p, "metier")


# --- sujets exigés par concept ---------------------------------------------------------
@pytest.mark.parametrize("sujet", ["identification", "cycle_de_vie", "suppression", "historisation"])
def test_sujet_exige_pour_chaque_concept(p, sujet):  # noqa: F811
    qs = [{**q, "concerne": ["CPT-001"]} if q["sujet"] == sujet else q for q in METIER]
    (pb,) = reste(p, qs)
    assert sujet in pb and "CPT-002 (livre)" in pb and "CPT-001" not in pb


def test_sujet_par_concept_non_applicable(p):  # noqa: F811
    qs = [{**q, "concerne": ["CPT-001"]} if q["sujet"] == "cycle_de_vie" else q for q in METIER]
    qs.append(question(30, "metier", "cycle_de_vie", concerne=["CPT-002"], statut="non_applicable", justification="un livre imprimé garde le même état toute sa vie"))
    assert reste(p, qs) == []


def test_sujet_transverse_exige_une_fois(p):  # noqa: F811
    assert reste(p, [{k: v for k, v in q.items() if k != "concerne"} if q["sujet"] == "droits" else q for q in METIER]) == []


# --- chaque réponse a un effet -----------------------------------------------------------
def test_reponse_reliee_a_un_element(p):  # noqa: F811
    q = question(30, "metier", "formats", sans_effet=None)
    (pb,) = reste(p, [*METIER, q])
    assert "Q-030" in pb and "aucun élément" in pb
    d = copy.deepcopy(DICO)
    d["donnees"][0]["sources"] = [{"type": "question", "ref": "Q-030"}]
    assert reste(p, [*METIER, q], d) == []


def test_reponse_de_cardinalite_exigee_avec_le_modele(p):  # noqa: F811
    q = question(30, "metier", "cardinalite", sans_effet=None)
    assert reste(p, [*METIER, q]) == [], "le modèle n'existe pas encore"
    poser_mcd(p)
    assert any("Q-030" in x for x in controles.mcd(p))
    m = copy.deepcopy(MCD)
    m["associations"][0]["sources"] = [{"type": "question", "ref": "Q-030"}]
    poser_mcd(p, m)
    assert controles.mcd(p) == []


# --- ordre et dépendances ----------------------------------------------------------------
def ouverte(i, sujet, **k):
    return question(i, "metier", sujet, statut="ouverte", bloquante=True, question=f"q{i}", **k)


def test_ordre_impose(p):  # noqa: F811
    pb = reste(p, [*METIER, ouverte(30, "formats"), ouverte(31, "cardinalite"), ouverte(32, "identification"),
                   ouverte(33, "perimetre"), ouverte(34, "contradiction")])
    assert [x[:5] for x in pb] == ["Q-034", "Q-033", "Q-032", "Q-031", "Q-030"]


def test_question_dependante_attend(p):  # noqa: F811
    pb = reste(p, [*METIER, ouverte(30, "perimetre", depend_de=["Q-031"]), ouverte(31, "formats")])
    assert pb[0].startswith("Q-031") and pb[1] == "Q-030 attend la réponse à Q-031, ne la pose pas encore"
    pb = reste(p, [*METIER, ouverte(30, "perimetre", depend_de=["Q-001"])])
    assert pb[0].startswith("Q-030 ouverte")


@pytest.mark.parametrize("a, b, attendu", [(["Q-099"], [], "question inconnue Q-099"), (["Q-030"], [], "boucle"),
                                          (["Q-031"], ["Q-030"], "boucle")])
def test_dependance_impossible(p, a, b, attendu):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, ouverte(30, "autre", depend_de=a), ouverte(31, "autre", depend_de=b)])
    assert any(attendu in x for x in controles.extraction(p)), controles.extraction(p)


def test_concept_inconnu(p):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, ouverte(30, "autre", concerne=["CPT-009"])])
    assert any("CPT-009" in x for x in controles.extraction(p))


# --- fiche de chaque concept ---------------------------------------------------------------
def test_type_et_obligation_decides_avant_la_validation(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][1]["type"], d["donnees"][2]["obligatoire"] = None, None
    (pb,) = reste(p, METIER, d)
    assert "CPT-002 (livre)" in pb and "isbn : type" in pb and "pages : obligatoire ou non" in pb
    for a in d["donnees"][1:]:
        a["calculee"] = True
    assert reste(p, METIER, d) == [], "une donnée calculée n'est pas stockée"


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
@pytest.mark.parametrize("sujet", ["acteurs", "restitutions", "sous_types", "valeurs_multiples", "referentiels", "tracabilite"])
def test_sujet_metier_obligatoire(p, sujet):  # noqa: F811
    assert reste(p, [q for q in METIER if q["sujet"] != sujet]) == [f"sujet obligatoire non abordé : {sujet}"]


def test_reprise_exigee_seulement_avec_un_ecran_legacy(p):  # noqa: F811
    assert reste(p, METIER) == []
    c = controles.charger(p, "cadrage")
    ecrire(p, "cadrage", {**c, "sources": [{**c["sources"][0], "nature": "ecran-legacy"}]})
    assert controles.questionnaire(p, "metier") == ["sujet obligatoire non abordé : reprise_existant"]


@pytest.mark.parametrize("serie, sujet, ok", [("metier", "moteur", False), ("technique", "acteurs", False), ("technique", "reprise_existant", False),
                                              ("technique", "suppression", True), ("metier", "tracabilite", True), ("technique", "autre", True)])
def test_sujet_dans_sa_serie(p, serie, sujet, ok):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, question(90, serie, sujet)])
    pb = controles.extraction(p)
    assert pb == [] if ok else len(pb) == 1 and "Q-090" in pb[0] and "se pose dans la série" in pb[0]


# --- constats de relecture -------------------------------------------------------------------
def test_ce_dont_depend_une_bloquante_se_pose(p):  # noqa: F811
    libre = {**ouverte(31, "autre"), "bloquante": False}
    pb = reste(p, [*METIER, ouverte(30, "autre", depend_de=["Q-031"]), libre])
    assert len(pb) == 2 and "Q-031 ouverte (une question bloquante en dépend)" in pb[0] and "Q-030 attend" in pb[1]


def test_question_ouverte_ne_prouve_ni_patte_ni_lien(p):  # noqa: F811
    libre, preuve = {**ouverte(30, "cardinalite"), "bloquante": False}, [{"type": "question", "ref": "Q-030"}]
    d = copy.deepcopy(DICO)
    d["liens"][0]["cotes"][0]["sources"] = preuve
    assert any("LIE-001" in x for x in reste(p, [*METIER, libre], d))
    m = copy.deepcopy(MCD)
    m["associations"][0]["pattes"][0]["sources"] = preuve
    poser_mcd(p, m)
    assert any("Q-030 n'a pas de réponse" in x for x in controles.mcd(p))


def test_validation_montre_ce_qui_est_sans_effet(p, capsys):  # noqa: F811
    from moteur import approuver
    cadrer(p), extraire(p, [*METIER, question(30, "metier", "autre", sans_effet="écarté par moi"),
                            question(31, "metier", "autre", alerte="VIDE:ENT-999", question="piège")])
    approuver.presenter(p, "dictionnaire")
    t = capsys.readouterr().out
    assert "SANS EFFET sur le modèle : écarté par moi" in t and "à valider plus tard avec le modèle" in t and "piège" in t
