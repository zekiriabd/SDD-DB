"""Phrases de cas du testeur isolé : demandées en mode complet, scellées, et toutes suivies d'un cas."""
import copy
import json

import pytest

from moteur import approuver as approuver_, commun, controles, phrases, projet as pilote, relectures
from test_parcours import EXEMPLES, MCD, METIER, REGLES, approuver, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401
from test_relectures import ecrire_approbations, noter

ACCEPTE = {"id": "PHR-001", "phrase": "Un livre de 10 pages est accepté", "attendu": "accepte", "justifie_par": ["RG-001"]}
REFUSE = {"id": "PHR-002", "phrase": "Un livre sans page est refusé", "attendu": "refuse", "justifie_par": ["RG-001"]}


def poser(p, *liste, sans=()):  # noqa: F811
    ecrire(p, "phrases", {"phrases": list(liste), "sans_phrase": list(sans)})


@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)

    def lancer(mode="complet"):
        cadrer(p, mode), extraire(p), ecrire(p, "relecture", {"remarques": []}), approuver(p)
        return p
    return lancer


def sceller():
    return pilote.main(["sceller", "livres"])


def test_etape_demandee_en_mode_complet_avant_le_modele(pret):
    p = pret()  # noqa: F811
    s = pilote.statut(p)
    assert (s["etape"], s["type"], s["nom"]) == ("ecrire-phrases", "agent", "testeur") and "sceller livres" in s["message"]
    assert sceller() == 1, "rien à sceller sans phrases.json"
    poser(p, ACCEPTE, REFUSE)
    assert pilote.statut(p)["etape"] == "ecrire-phrases" and sceller() == 0
    assert pilote.statut(p)["etape"] == "proposer-mcd"


def test_jamais_demandee_en_mode_rapide_ni_sur_un_modele_deja_fait(pret):
    p = pret("rapide")  # noqa: F811
    assert pilote.statut(p)["etape"] == "proposer-mcd"
    poser(p, REFUSE)
    assert pilote.statut(p)["etape"] == "ecrire-phrases", "écrites quand même, elles se scellent et se contrôlent"
    (p / "modele" / "phrases.json").unlink()
    cadrer(p), poser_mcd(p)
    assert phrases.a_ecrire(p) == [], "un ancien projet garde son parcours"


def test_regle_sans_phrase_ni_raison(pret):
    p = pret()  # noqa: F811
    poser(p)
    assert "RG-001 : aucune phrase" in pilote.statut(p)["problemes"][0] and sceller() == 1
    poser(p, sans=[{"regle": "RG-001", "raison": "définition"}])
    assert sceller() == 0
    regles = copy.deepcopy(REGLES)
    regles["regles"].append({**regles["regles"][0], "id": "RG-002"})
    ecrire(p, "regles", regles), ecrire_approbations(p)
    s = pilote.statut(p)
    assert s["etape"] == "ecrire-phrases" and "RG-002" in s["problemes"][0], "une règle nouvelle relance le testeur"


def test_reponse_sans_phrase(pret):
    """Facultatif : une réponse écartée se déclare avec sa raison, jamais une réponse inconnue, jamais deux cibles."""
    p = pret()  # noqa: F811
    for sans, attendu in (({"question": "Q-099"}, "réponse inconnue Q-099"), ({"question": "Q-001", "regle": "RG-001"}, "phrases.json"), ({}, "phrases.json")):
        poser(p, ACCEPTE, sans=[{**sans, "raison": "liste à lire"}])
        assert attendu in pilote.statut(p)["problemes"][0] and sceller() == 1
    poser(p, ACCEPTE, sans=[{"question": "Q-001", "raison": "liste à lire"}])
    assert sceller() == 0 and pilote.statut(p)["etape"] == "proposer-mcd"


def test_justification_inconnue(pret):
    p = pret()  # noqa: F811
    poser(p, {**ACCEPTE, "justifie_par": ["RG-001", "Q-099"]})
    assert "Q-099" in pilote.statut(p)["problemes"][0] and sceller() == 1


@pytest.mark.parametrize("apres", [[ACCEPTE], [ACCEPTE, {**REFUSE, "phrase": "Un livre est refusé"}]])
def test_phrase_retiree_ou_adoucie(pret, apres):
    p = pret()  # noqa: F811
    poser(p, ACCEPTE, REFUSE), sceller(), poser(p, *apres)
    s = pilote.statut(p)
    assert s["etape"] == "retablir-phrases" and "PHR-002" in s["problemes"][0] and sceller() == 1


def test_une_relecture_garde_les_phrases_scellees(pret):
    p = pret()  # noqa: F811
    poser(p, REFUSE), sceller(), noter(p)
    relectures.sceller(p, "reponses")
    assert commun.charger(p, "sceaux")["phrases"] == [REFUSE]


def avec_modele(p, traduit=None, **k):  # noqa: F811
    poser(p, ACCEPTE, REFUSE), relectures.sceller(p, "phrases"), poser_mcd(p)
    x = copy.deepcopy(EXEMPLES)
    for cas, t in zip(x["cas"], traduit or [None, None]):
        if t:
            cas["traduit"] = t
    ecrire(p, "exemples", {**x, **k})
    return controles.mcd(p)


def test_phrase_sans_cas_signalee(pret):
    pb = avec_modele(pret(), [["PHR-001"], None])
    assert len(pb) == 1 and pb[0].startswith("PHR-002") and "Un livre sans page est refusé" in pb[0]


def test_toutes_les_phrases_traduites(pret):
    p = pret()  # noqa: F811
    assert avec_modele(p, [["PHR-001"], ["PHR-002"]]) == []
    assert pilote.statut(p)["etape"] == "relire-modele"


def test_traduction_qui_change_le_sens(pret):
    pb = " ".join(avec_modele(pret(), [["PHR-002"], ["PHR-001", "PHR-009"]]))
    assert "CAS-001 : attend « accepte », mais PHR-002" in pb and "phrase inconnue PHR-009" in pb


def test_phrase_hors_de_portee_devient_une_question(pret):
    p = pret()  # noqa: F811
    assert avec_modele(p, [["PHR-001"], None], non_traduites=[{"phrase": "PHR-002", "question": METIER[0]["id"]}]) == []
    assert "question inconnue" in " ".join(avec_modele(p, [["PHR-001"], None], non_traduites=[{"phrase": "PHR-002", "question": "Q-999"}]))


def test_regle_laissee_a_l_application(pret):
    p = pret()  # noqa: F811
    avec_modele(p)
    r = commun.charger(p, "regles")
    r["regles"][0]["destination"] = ["application"]
    ecrire(p, "regles", r)
    assert len(phrases.sans_cas(p)) == 2, "une contrainte porte encore la règle : la base en tient une partie"
    assert any("RG-001 : laissée à la seule application, mais CTR-001 la porte" in x for x in controles.mcd(p))
    ecrire(p, "mcd", {**MCD, "contraintes": []})
    assert phrases.sans_cas(p) == [] and not any("seule application" in x for x in controles.mcd(p))


@pytest.mark.parametrize("explication, citees, contrainte, dispensee", [
    ("l'application compare", ["RG-001", "Q-001"], "RG-002", True), (None, ["RG-001", "Q-001"], "RG-002", False),
    ("x", ["Q-001"], "RG-002", False), ("x", ["RG-001", "Q-001"], "Q-001", False), ("x", ["RG-001", "RG-002", "Q-001"], "RG-003", False),
    ("x", ["RG-001", "Q-001"], "RG-001", False)],
    ids=["dispensee", "sans explication", "reponse seule", "reponse tenue par une contrainte", "une regle dans la base", "regle portee par une contrainte"])
def test_phrase_laissee_a_l_application_qui_cite_une_reponse(pret, capsys, monkeypatch, explication, citees, contrainte, dispensee):
    p = pret()  # noqa: F811
    r = {**REGLES["regles"][0], "destination": ["application"], "explication": explication}
    ecrire(p, "exemples", EXEMPLES)
    m = copy.deepcopy(MCD)
    m["contraintes"][0]["justifie_par"] = [contrainte]
    ecrire(p, "mcd", m), ecrire(p, "regles", {"regles": [r, {**r, "id": "RG-002", "destination": ["check"]}]})
    poser(p, {**REFUSE, "justifie_par": citees})
    assert (phrases.sans_cas(p) == []) is dispensee
    assert [x[:7] for x in phrases.laissees(p)] == (["PHR-002"] if dispensee else []), "dispensée, elle reste montrée"
    assert any("PHR-002 laissée" in x for x in controles.avertissements(p)) is dispensee
    monkeypatch.setattr(approuver_.webbrowser, "open", lambda *_: True), monkeypatch.setattr(approuver_, "dessiner", lambda *_: None)
    approuver_.presenter(p, "mcd")
    assert ("sans essai" in capsys.readouterr().out) is dispensee, "l'utilisateur la voit avant de valider"


@pytest.mark.parametrize("ou", ["entites", "associations", "patte", "specialisations", "cas", None])
def test_reponse_qui_fonde_le_modele_pas_de_dispense(pret, capsys, ou):
    p, q = pret(), [{"type": "question", "ref": "Q-001"}]  # noqa: F811
    m, x = copy.deepcopy({**MCD, "contraintes": [], "specialisations": []}), copy.deepcopy(EXEMPLES)
    if ou == "patte":
        m["associations"][0]["pattes"][1]["sources"] = q
    elif ou == "specialisations":
        m[ou] = [{"id": "SPE-001", "parent": "ENT-001", "enfants": ["ENT-002"], "sources": q}]
    elif ou == "cas":
        x["cas"][1]["justifie_par"] = ["RG-001", "Q-001"]
    elif ou:
        m[ou][0]["sources"] = q
    ecrire(p, "mcd", m), ecrire(p, "exemples", x)
    ecrire(p, "regles", {"regles": [{**REGLES["regles"][0], "destination": ["application"], "explication": "x"}]})
    poser(p, {**REFUSE, "justifie_par": ["RG-001", "Q-001"]})
    assert (phrases.sans_cas(p) == []) is (ou is None)
    if ou is None:
        from moteur import dossier
        relectures.sceller(p, "phrases"), capsys.readouterr(), pilote.main(["statut", "livres"])
        assert "PHR-002" in json.loads(capsys.readouterr().out)["phrases_sans_essai"][0]
        assert "PHR-002" in dossier.texte(p, None)


def test_le_testeur_ne_doit_pas_lire_le_modele():
    texte = (commun.SCHEMAS.parent / "agents/testeur.md").read_text(encoding="utf-8")
    interdits = texte.split("**N'ouvre jamais**")[1].split("\n")[0]
    assert all(f in interdits for f in ("mcd.json", "exemples.json", "relecture-ajout.json", "sortie/")) and "Bash" not in texte
