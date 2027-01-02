"""Une base NoSQL, du cadrage à la validation du plan des documents ; et ce qui ne change pas pour les autres projets."""
import json
from pathlib import Path

import pytest

from moteur import approuver as validation, coherence, commun, controles, documents, generation, projet as pilote
from test_dossier import lancer
from test_parcours import (DECISIONS, EXEMPLES, METIER, TECHNIQUE, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd,  # noqa: F401
                           question)

pytestmark = pytest.mark.usefixtures("sans_traducteur")
LECTURE = {"id": "LEC-001", "phrase": "Un livre et son auteur", "depuis": "ENT-002", "donnees": ["ATT-003", "ATT-001"],
           "filtre": [{"donnee": "ATT-002", "operateur": "=", "valeur": "I1"}], "source": "RG-001"}
QUESTIONS = [question(i, "technique", s) for i, s in enumerate(controles.SUJETS_NOSQL, 50)]
PLAN = {"liens": [{"association": "REL-001", "forme": "referencer"}],
        "copies": [{"donnee": "ATT-001", "dans": "ENT-002", "par": "REL-001", "mise_a_jour": "differee", "justification": "LEC-001 affiche l'auteur"}]}
CHOIX = {**DECISIONS, "cle_primaire": {"strategie": "uuid", "exceptions": {}}, "moteur": {"nom": "mongodb", "saisi": None, "version": "8.0"},
         "exports": [], "documents": PLAN}
EXEMPLE = Path(__file__).parent / "exemple"


def type_base(p, type_, famille=None):  # noqa: F811
    c = {k: v for k, v in commun.charger(p, "cadrage").items() if k != "famille"}
    ecrire(p, "cadrage", {**c, "type_base": type_, **({"famille": famille} if famille else {})})


def nosql(p, famille="document", decisions=CHOIX, questions=QUESTIONS):  # noqa: F811
    cadrer(p), type_base(p, "nosql", famille), extraire(p, [*METIER, *questions]), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "exemples", {**EXEMPLES, "lectures": [LECTURE]}), ecrire(p, "decisions", decisions)


def genere(p):  # noqa: F811
    nosql(p), etape(p), approuver(p), etape(p), approuver(p)
    assert etape(p) == "generer"
    return generation.generer(p)


@pytest.mark.parametrize("options", [("nosql",), ("nosql", "graphe"), ("relationnelle", "document"), ()])
def test_type_de_base_mal_demande(p, monkeypatch, capsys, options):  # noqa: F811
    cadrer(p)
    avant = commun.charger(p, "cadrage")
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    assert pilote.main(["type-base", "livres", *options]) == 1 and commun.charger(p, "cadrage") == avant
    assert "document, cle_valeur, recherche, autre" in capsys.readouterr().err


@pytest.mark.parametrize("change", [{"nommage": "camelCase"}, {"documents": PLAN}, {"cle_primaire": {"strategie": "natif", "exceptions": {}}},
                                    {"cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-002": "metier"}}},
                                    {"index": [{"table": "ENT-002", "attributs": ["REL-001/ENT-001"], "justification": "x"}]}])
def test_decision_nosql_refusee_en_relationnel(p, change):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p), ecrire(p, "decisions", {**DECISIONS, **change})
    pb = controles.decisions(p)
    assert len(pb) == 1 and "réservé à une base NoSQL" in pb[0]


def test_famille_refusee_en_relationnel(p):  # noqa: F811
    cadrer(p), type_base(p, "relationnelle", "document")
    assert "seulement pour une base NoSQL" in controles.cadrage(p)[0]


def test_empreintes_relationnelles_inchangees(p):  # noqa: F811
    """La liste approuvée d'avant le NoSQL, écrite ici en clair : la changer périmerait toutes les validations."""
    cadrer(p), extraire(p, [*METIER, *TECHNIQUE]), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "exports": [], "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p)
    technique = [{k: q.get(k) for k in ("id", "question", "statut", "reponse", "justification", "bloquante", "sans_effet")} for q in TECHNIQUE]
    ancien = ["autre", commun.charger(p, "mpd-relationnel"), None, technique, {"choix_par_defaut": []}]
    assert commun.contenus(p)["mpd"] == [*ancien[:3], [{**q, "raison": None} for q in technique], ancien[4]]
    ecrire(p, "approbations", {"mpd": {"sha256": commun.empreinte(ancien)}})
    assert commun.contenus(p)["mpd"] == ancien and "mpd" not in commun.a_approuver(p), "une validation d'avant la raison reste valable"
    assert generation.empreinte_entrees(p) == commun.empreinte(
        [commun.charger(p, n) for n in ("dictionnaire", "regles", "mcd", "exemples", "decisions")] + [technique])


def test_le_jeu_d_exemple_en_documents():
    dico, regles, mcd, exemples, dec = (json.loads((EXEMPLE / f"{n}.json").read_text(encoding="utf-8")) for n in generation.ENTREES)
    conseils = documents.propositions(dico, regles, mcd, exemples, [], None)["liens"]
    liens = [{k: v for k, v in x.items() if k in ("association", "forme", "dans", "max")} | ({"max": 50} if x["a_donner"] else {}) for x in conseils]
    dec = {**dec, "cle_primaire": {"strategie": "uuid", "exceptions": {}}, "moteur": CHOIX["moteur"], "documents": {"liens": liens}}
    assert documents.defauts(dico, regles, mcd, exemples, dec, "document", []) == []
    mpd = documents.construire(dico, regles, mcd, exemples, dec, "document")
    assert controles.schema("mpd-documents", mpd) == [] and coherence.fidelite_documents(mcd, dico, mpd, dec, exemples) == []


def test_passer_au_nosql_sans_lecture_le_dit(p, monkeypatch, capsys):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    code, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "nosql", "document")
    assert code == 0 and "aucune lecture" in r["a_completer"] and "seront_supprimes" not in r
    _, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "relationnelle")
    assert "a_completer" not in r
