"""Une base NoSQL, du cadrage à la validation du plan des documents ; et ce qui ne change pas pour les autres projets."""
import json
from pathlib import Path

import pytest

from moteur import approuver as validation, coherence, commun, controles, documents, generation, migration, projet as pilote, versions
from test_dossier import lancer
from test_parcours import (DECISIONS, EXEMPLES, METIER, TECHNIQUE, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd,  # noqa: F401
                           question)
from test_versions import valider  # noqa: F401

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


def test_du_cadrage_a_la_validation(p, monkeypatch, capsys):  # noqa: F811
    cadrer(p), type_base(p, "nosql", "document"), extraire(p), ecrire(p, "relecture", {"remarques": []})
    assert etape(p) == "valider-dictionnaire"
    approuver(p), poser_mcd(p)
    assert etape(p) == "proposer-mcd" and any("aucune lecture" in x for x in controles.mcd(p))
    ecrire(p, "exemples", {**EXEMPLES, "lectures": [LECTURE]})
    assert etape(p) == "valider-mcd"
    approuver(p)
    assert etape(p) == "questionner-technique"
    pb = controles.questionnaire(p, "technique")
    assert [x.rpartition(" : ")[2] for x in pb] == list(controles.SUJETS_NOSQL)

    _, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    lien, = r["propositions"]["liens"]
    assert (lien["regle"], lien["forme"]) == ("P3", "referencer") and r["propositions"]["copies"][0]["donnee"] == "ATT-001"

    ecrire(p, "questions", {"questions": METIER + QUESTIONS}), ecrire(p, "decisions", {**CHOIX, "documents": {}})
    assert etape(p) == "questionner-technique"
    assert any("REL-001 ECRIRE : imbriquer, référencer ou collection à part ?" in x for x in controles.decisions(p))
    ecrire(p, "decisions", CHOIX)
    assert etape(p) == "generer" and controles.decisions(p) == []

    code, r = lancer(p, monkeypatch, capsys, "generer", "livres")
    assert code == 0 and r["verdict"] == "non_teste" and r["raison"].startswith("aucun traducteur pour MongoDB") and r["problemes"] == []
    e = pilote.statut(p)
    assert e["etape"] == "valider-mpd" and "NON TESTÉ" in e["message"] and f"{r['a_programmer']} point(s) à programmer" in e["message"] and r["a_programmer"] > 3 and "mpd.svg" not in e["message"]
    rapport, dossier = ((p / "sortie" / f"{n}.md").read_text(encoding="utf-8") for n in ("rapport", "dossier"))
    assert "Non testé" in rapport and "livre.pages" in rapport and "À programmer dans l'application" in rapport and "auteur_id" in rapport
    for attendu in ("fiches complètes, lues en une fois", "Plan des documents", "Données recopiées", "livre.pages", "par un index (uq_livre_isbn)",
                    "Collection et champ", "Structure fermée"):
        assert attendu in dossier, attendu
    assert "NoSQL non disponible" not in dossier
    approuver(p)
    assert etape(p) == "fin" and "NON TESTÉ" in pilote.statut(p)["message"]
    ecrire(p, "exemples", {**EXEMPLES, "lectures": [{**LECTURE, "phrase": "autre"}]})
    assert generation.resultat(p) is None


def test_l_utilisateur_voit_le_plan_puis_le_valide(p, monkeypatch, capsys, valider):  # noqa: F811
    monkeypatch.setattr(validation.webbrowser, "open", lambda _: pytest.fail("aucun dessin à ouvrir dans ce lot"))
    genere(p)
    validation.presenter(p, "mpd")
    texte = capsys.readouterr().out
    for attendu in ("Plan des documents", commun.empreintes(p)["mpd"][:8], "isbn * (texte", "À programmer dans l'application", "livre.nom recopie auteur.nom",
                    "Aucun traducteur pour MongoDB", "Vos réponses techniques", "Résultat : NON TESTÉ, aucun traducteur pour MongoDB",
                    "LEC-001 Un livre et son auteur : livre, par un index (uq_livre_isbn), 1 requête(s)"):
        assert attendu in texte, attendu
    assert valider() == 0
    derniere = versions.toutes(p)[-1]
    assert list(derniere["elements"]) == ["mpd"] and derniere["elements"]["mpd"]["contenu"][1]["type"] == "documents"
    n = derniere["version"]
    ecrire(p, "decisions", {**CHOIX, "documents": {"liens": PLAN["liens"]}})
    generation.generer(p)
    assert any("champ livre.nom" in x and "supprimé" in x for x in versions.comparer(p, n)["mpd"])
    assert any("champ livre.nom" in x for x in coherence.impact(p)["mpd"])
    r = versions.restaurer(p, n)
    assert commun.charger(p, "decisions") == CHOIX and r["avertissements"] == []
    type_base(p, "relationnelle")
    assert any("type de base" in x for x in versions.restaurer(p, n)["avertissements"])


def test_changer_de_type_garde_le_modele_valide(p, monkeypatch, capsys):  # noqa: F811
    genere(p), approuver(p)
    code, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "relationnelle")
    assert code == 0 and "famille" not in commun.charger(p, "cadrage") and r["modele"] == "inchangé"
    assert r["seront_supprimes"] == ["modele/mpd-documents.json"] and "pas été validé" not in r["attention"] and "a_completer" not in r
    assert etape(p) == "questionner-technique" and set(commun.a_approuver(p)) <= {"mpd"}
    assert any("réservé à une base NoSQL" in x for x in controles.decisions(p))
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    ecrire(p, "decisions", {**DECISIONS, "exports": [], "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p)
    assert not (p / "modele" / "mpd-documents.json").exists() and (p / "sortie" / "mpd.svg").is_file()
    code, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "nosql", "document")
    assert code == 0 and commun.famille(p) == "document"
    assert {"modele/mpd-relationnel.json", "sortie/mpd.svg"} <= set(r["seront_supprimes"]) and "pas été validé" in r["attention"]
    ecrire(p, "questions", {"questions": METIER + QUESTIONS}), ecrire(p, "decisions", CHOIX)
    generation.generer(p)
    assert not (p / "modele" / "mpd-relationnel.json").exists() and not (p / "sortie" / "mpd.svg").exists()


def test_changer_de_famille_annonce_ce_qui_sera_perdu(p, monkeypatch, capsys):  # noqa: F811
    """Une famille sans génération n'efface rien ; une autre famille réécrit le plan, le rapport et le résultat."""
    genere(p)
    for famille in ("recherche", "autre"):
        _, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "nosql", famille)
        assert "seront_supprimes" not in r and "seront_remplaces" not in r
    _, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "nosql", "cle_valeur")
    assert r["seront_remplaces"] == ["modele/mpd-documents.json", "sortie/rapport.md", "sortie/resultat.json"] and "seront_supprimes" not in r
    assert "remplace ces fichiers" in r["attention"]


@pytest.mark.parametrize("options", [("nosql",), ("nosql", "graphe"), ("relationnelle", "document"), ()])
def test_type_de_base_mal_demande(p, monkeypatch, capsys, options):  # noqa: F811
    cadrer(p)
    avant = commun.charger(p, "cadrage")
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    assert pilote.main(["type-base", "livres", *options]) == 1 and commun.charger(p, "cadrage") == avant
    assert "document, cle_valeur, recherche, autre" in capsys.readouterr().err


def test_migration_refusee(p):  # noqa: F811
    genere(p), approuver(p)
    with pytest.raises(commun.ErreurProjet, match="pas de script d'évolution pour un projet NoSQL"):
        migration.migrer(p)


@pytest.mark.parametrize("famille, message", [(None, "type-base livres nosql document"), ("recherche", "famille « recherche »"), ("autre", "famille « autre »")])
def test_familles_sans_schema(p, monkeypatch, capsys, famille, message):  # noqa: F811
    moteur = {"nom": "autre", "saisi": "Neo4j", "version": None}
    nosql(p, famille, {**DECISIONS, "exports": [], "moteur": moteur}, TECHNIQUE), etape(p), approuver(p), etape(p), approuver(p)
    e = pilote.statut(p)
    assert e["etape"] == "fin" and "Génération NoSQL non disponible" in e["message"] and message in e["message"]
    assert lancer(p, monkeypatch, capsys, "generer", "livres")[0] == 1


@pytest.mark.parametrize("change, message", [
    ({"moteur": {"nom": "dynamodb", "saisi": None, "version": None}}, "n'est pas une base de la famille « document »"),
    ({"moteur": {"nom": "postgresql", "saisi": None, "version": None}}, "ne correspond pas au type de base"),
    ({"exports": ["dbml"]}, "pas encore disponible pour une base NoSQL"),
    ({"index_ecartes": [{"lecture": "LEC-001", "justification": "peu de lignes"}]}, "index_ecartes : réservé à une base relationnelle"),
    ({"recherche": {"moteur": {"nom": "elasticsearch", "saisi": None, "version": None}}}, "n'est pas encore pris en charge"),
    ({"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}}, "un numéro automatique n'existe pas")])
def test_decision_impossible_en_nosql(p, change, message):  # noqa: F811
    nosql(p, decisions={**CHOIX, **change})
    assert any(message in x for x in controles.decisions(p))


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


def test_sujet_nosql_dans_la_mauvaise_serie(p):  # noqa: F811
    nosql(p, questions=[question(90, "metier", "imbrication")])
    assert any("Q-090" in x and "série technique" in x for x in controles.extraction(p))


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
