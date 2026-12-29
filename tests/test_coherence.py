"""Blocages : compréhension, contradictions, conversion infidèle, impact d'une modification."""
import copy
import json
from pathlib import Path

import pytest

from moteur import coherence, commun, controles, mld, projet as pilote
from test_parcours import (DICO, EXEMPLES, MCD, METIER, REGLES, approuver, cadrer, ecrire, etape, extraire, p,  # noqa: F401
                           poser_mcd, question)

EX = Path(__file__).parent / "exemple"
X = {n: json.loads((EX / f"{n}.json").read_text(encoding="utf-8")) for n in ("mcd", "dictionnaire", "regles")}


def pret(p):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []})


def test_regle_sans_reformulation_bloque(p):  # noqa: F811
    pret(p)
    r = copy.deepcopy(REGLES)
    del r["regles"][0]["compris"]
    ecrire(p, "regles", r)
    assert etape(p) == "extraire"


@pytest.mark.parametrize("k", [{"statut": "hypothese", "bloquante": False}, {"statut": "repondue", "bloquante": False},
                               {"statut": "non_applicable", "bloquante": True, "justification": "x"}])
def test_contradiction_jamais_contournee(p, k):  # noqa: F811
    pret(p)
    extraire(p, [*METIER, question(40, "metier", "contradiction", **k)])
    assert etape(p) == "extraire"
    assert any("contradiction" in x for x in pilote.statut(p)["problemes"])


def test_contradiction_ouverte_bloque_puis_reponse_debloque(p):  # noqa: F811
    pret(p)
    extraire(p, [*METIER, question(40, "metier", "contradiction", statut="ouverte", bloquante=True)])
    assert etape(p) == "questionner-metier"
    extraire(p, [*METIER, question(40, "metier", "contradiction", bloquante=True)])
    assert etape(p) == "valider-dictionnaire"


@pytest.mark.parametrize("nature, suite, bloque", [
    ("oubli", None, True), ("oubli", {"action": "corrige"}, True), ("oubli", {"action": "corrige", "explication": "ajouté"}, False),
    ("oubli", {"action": "question", "question": "Q-999"}, True), ("contradiction", {"action": "rejete", "explication": "non"}, True),
    ("contradiction", {"action": "question", "question": "Q-001"}, True), ("contradiction", {"action": "question", "question": "Q-040"}, False)])
def test_remarque_du_relecteur_a_une_suite(p, nature, suite, bloque):  # noqa: F811
    pret(p)
    extraire(p, [*METIER, question(40, "metier", "contradiction", bloquante=True)])
    ecrire(p, "relecture", {"remarques": [{"id": "REM-001", "nature": nature, "element": "e", "constat": "c", "source": None,
                                           **({"suite": suite} if suite else {})}]})
    assert (etape(p) == "questionner-metier") == bloque


def c(type_, **k):
    return {"id": "CTR-900", "justifie_par": ["RG-001"], "type": type_, **k}


CYCLE = {"attribut": "ATT-012", "initiales": ["brouillon"], "transitions": [["brouillon", "validé"]]}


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


def test_contradiction_du_modele_arrete_le_parcours(p):  # noqa: F811
    pret(p), approuver(p)
    m = copy.deepcopy(MCD)
    m["contraintes"].append({"id": "CTR-002", "justifie_par": ["RG-001"], "type": "intervalle", "attribut": "ATT-003", "min": None, "max": 0})
    poser_mcd(p, m), approuver(p)
    s = pilote.statut(p)
    assert s["etape"] == "trancher-contradiction" and "BLOQUÉ" in s["message"], "même approuvé, un modèle contradictoire ne passe pas"
    ecrire(p, "mcd", MCD)
    ecrire(p, "exemples", {**EXEMPLES, "cas": EXEMPLES["cas"] + [{**EXEMPLES["cas"][0], "id": "CAS-009", "attendu": "refuse"}]})
    assert "même scénario" in " ".join(pilote.statut(p)["problemes"])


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


def test_conversion_infidele_bloque_la_livraison(p, monkeypatch):  # noqa: F811
    from moteur import generation
    from test_parcours import DECISIONS, TECHNIQUE
    pret(p), poser_mcd(p), approuver(p)
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE}), ecrire(p, "decisions", DECISIONS)
    vrai = mld.construire

    def fausse(*a):
        m = vrai(*a)
        m["tables"][1]["cles_etrangeres"].clear()
        return m
    with monkeypatch.context() as m:
        m.setattr(mld, "construire", fausse)
        r = generation.generer(p)
    assert r["verdict"] == "echec" and r["problemes"][0].startswith("conversion")
    assert pilote.statut(p)["type"] == "fin" and "EN ÉCHEC" in pilote.statut(p)["message"]
    assert not list((p / "sortie").glob("schema.*.sql"))


# --- impact ----------------------------------------------------------------------
def test_impact_dit_ce_qui_change_et_ce_que_cela_touche(p):  # noqa: F811
    pret(p), poser_mcd(p)
    v = commun.contenus(p)
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(x), "contenu": x} for k, x in v.items()})
    assert coherence.impact(p) == {} and commun.a_approuver(p) == []
    d = copy.deepcopy(DICO)
    d["donnees"][2]["obligatoire"] = False
    ecrire(p, "dictionnaire", d)
    (ligne,) = coherence.impact(p)["dictionnaire"]
    assert "ATT-003 pages modifié : obligatoire (true -> false)" in ligne
    assert "ENT-002" in ligne and "CTR-001" in ligne and "CAS-001" in ligne


# --- réponses approuvées ----------------------------------------------------------
def approuver_avec_contenu(p):  # noqa: F811
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(x), "contenu": x} for k, x in commun.contenus(p).items()})


def test_reponse_changee_apres_validation_demande_une_nouvelle_validation(p):  # noqa: F811
    pret(p)
    d = copy.deepcopy(DICO)
    d["donnees"][0]["sources"] = [{"type": "question", "ref": "Q-040"}]
    qs = [*METIER, question(40, "metier", "contradiction", bloquante=True, reponse="le client")]
    ecrire(p, "dictionnaire", d), ecrire(p, "questions", {"questions": qs})
    approuver_avec_contenu(p)
    assert etape(p) == "proposer-mcd" and coherence.impact(p) == {}
    ecrire(p, "questions", {"questions": [*METIER, {**qs[-1], "reponse": "le fournisseur"}]})
    assert etape(p) == "valider-dictionnaire", "une réponse inversée après coup se revalide"
    (ligne,) = coherence.impact(p)["dictionnaire"]
    assert "Q-040" in ligne and "reponse (le client -> le fournisseur)" in ligne and "touche ATT-001" in ligne


def test_question_ajoutee_ou_retiree_apres_validation(p):  # noqa: F811
    pret(p), approuver_avec_contenu(p)
    extraire(p, [*METIER, question(41, "metier", "autre")])
    assert etape(p) == "valider-dictionnaire" and "Q-041 ? ajouté" in coherence.impact(p)["dictionnaire"][0]
    approuver_avec_contenu(p)
    assert etape(p) == "proposer-mcd"
    extraire(p, METIER)
    assert etape(p) == "valider-dictionnaire", "retirer une question approuvée ne passe pas inaperçu"
    assert "Q-041 ? supprimé" in coherence.impact(p)["dictionnaire"][0]


def test_reponse_technique_changee_perime_le_resultat(p):  # noqa: F811
    from moteur import generation
    from test_parcours import DECISIONS, TECHNIQUE
    pret(p), poser_mcd(p), approuver(p)
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p), approuver(p)
    assert etape(p) == "fin"
    ecrire(p, "questions", {"questions": METIER + [{**TECHNIQUE[0], "reponse": "non"}, *TECHNIQUE[1:]]})
    assert etape(p) == "generer", "le schéma approuvé reposait sur l'ancienne réponse"
    generation.generer(p)
    assert etape(p) == "valider-mpd"


def test_validation_montre_les_reponses(p, capsys):  # noqa: F811
    from moteur import approuver as validation
    pret(p)
    extraire(p, [*METIER[1:], question(1, "metier", "identification", question="Qui identifie un livre ?", reponse="son ISBN")])
    validation.presenter(p, "dictionnaire")
    vu = capsys.readouterr().out
    assert "Qui identifie un livre ?" in vu and "son ISBN" in vu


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
