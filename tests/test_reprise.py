"""Couper le parcours en sessions courtes : une pause au bon moment, une seule fois, et un résumé qui suffit à repartir."""
import copy
import json

import pytest

from moteur import commun, lot, projet as pilote, reprise
from test_parcours import DICO, METIER, cadrer, ecrire, extraire, p, poser_mcd, question  # noqa: F401
from test_relectures import relire

def preparer(p, etape="questionner-metier", closes=0, relu=True, modele=False, **pauses):  # noqa: F811
    """La pause que le moteur rendrait à cette étape."""
    cadrer(p), extraire(p, [question(100 + i, "metier", "autre", reponse="oui") for i in range(closes)])
    sceaux = {"remarques": [], "vu": {"extraction": {}} if relu else {}, "hypotheses": {"Q-001": {}}}
    (p / "modele" / "sceaux.json").write_text(json.dumps({**sceaux, **({"pauses": pauses} if pauses else {})}), encoding="utf-8")
    if modele:
        poser_mcd(p)
    return reprise.pause(p, etape)


@pytest.mark.parametrize("cas, dit", [
    ({}, "les questions commencent"), ({"closes": 16, "questions": True}, "16 réponses"), ({"closes": 31, "questions": True, "reponses": 16}, "31 réponses"),
    ({"etape": "proposer-mcd", "questions": True}, "le modèle commence"), ({"etape": "ecrire-phrases", "questions": True}, "le modèle commence")])
def test_pause_proposee(p, cas, dit):  # noqa: F811
    vu = preparer(p, **cas)
    assert dit in vu and "/clear" in vu and "/modeliser livres" in vu and "continue" in vu
    assert reprise.pause(p, cas.get("etape", "questionner-metier")) is None, "dite une seule fois"
    s = commun.charger(p, "sceaux")
    assert s["pauses"]["nombre"] == 1 and s["hypotheses"] == {"Q-001": {}}, "le reste des sceaux est gardé"


@pytest.mark.parametrize("cas", [
    {"closes": 14, "questions": True}, {"closes": 30, "questions": True, "reponses": 16},       # une réponse rouverte puis redonnée compte une fois
    {"relu": False}, {"etape": "relire-reponses", "closes": 20, "questions": True},              # un agent isolé : rien à alléger
    {"etape": "proposer-mcd", "questions": True, "modele": True}])
def test_pas_de_pause_inutile(p, cas):  # noqa: F811
    assert preparer(p, **cas) is None


@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    return p


def agir(capsys, *args):
    capsys.readouterr()
    code = pilote.main([*args, "livres"])
    s = capsys.readouterr()
    return code, s.out if code == 0 else s.err


def test_le_moteur_la_dit_une_fois(pret, capsys):
    """À la première relecture scellée, puis plus rien au statut suivant : une session neuve ne la revoit pas."""
    cadrer(pret), extraire(pret, []), relire(pret, "extraction")
    assert json.loads(agir(capsys, "statut")[1])["etape"] == "relire"
    code, r = agir(capsys, "sceller")
    assert code == 0 and "les questions commencent" in json.loads(r)["pause"]
    s = json.loads(agir(capsys, "statut")[1])
    assert s["etape"] == "questionner-metier" and "pause" not in s


def test_enregistrer_compte_les_reponses(pret, capsys):
    cadrer(pret), extraire(pret, []), relire(pret, "extraction"), agir(capsys, "sceller")
    for debut, attendu in ((100, False), (110, True), (120, False)):
        ecrire(pret, "lot", {"questions": {"questions": [question(debut + i, "metier", "autre", reponse="oui") for i in range(9)]
                                           + [question(debut + 9, "metier", "autre", statut="ouverte", bloquante=True, reponse=None, auteur=None, date=None)]}})
        code, r = agir(capsys, "enregistrer")
        r = json.loads(r)
        assert code == 0 and ("pause" in r, "prochain_lot" in r) == (attendu, not attendu), "rien à poser juste après une pause"


def test_un_fichier_mal_ecrit_se_repare_encore(pret, capsys):
    cadrer(pret), extraire(pret), relire(pret, "extraction"), agir(capsys, "sceller")
    qs = copy.deepcopy(METIER)
    serie = qs[0].pop("serie")
    ecrire(pret, "questions", {"questions": qs})
    code, e = agir(capsys, "reprise")
    assert code == 1 and "statut livres" in json.loads(e)["erreur"] or code == 0
    ecrire(pret, "lot", {"questions": {"questions": [{"id": qs[0]["id"], "serie": serie}]}})
    assert agir(capsys, "enregistrer")[0] == 0 and commun.charger(pret, "questions")["questions"][0]["serie"] == serie


def test_une_question_ouverte_ne_passe_pas_pour_une_reponse(pret):
    cadrer(pret), extraire(pret, [question(90, "metier", "autre", statut="ouverte", reponse=None, auteur=None, date=None, recommandation="bleu", question="long " * 80)])
    t = reprise.resume(pret)
    assert "SANS RÉPONSE de l'utilisateur ; proposé par l'outil : bleu" in t and "long " * 80 in t and "## Réponses" not in t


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


def test_resume_dit_l_essentiel(pret, capsys):
    cadrer(pret), extraire(pret), poser_mcd(pret)
    q = question(90, "metier", "autre", statut="hypothese", auteur=None, date=None, reponse=None, raison="x", sources=[])
    ecrire(pret, "questions", {"questions": [*METIER, q]})
    code, t = agir(capsys, "reprise")
    assert code == 0
    for nom, liste in (("dictionnaire", "concepts"), ("dictionnaire", "donnees"), ("dictionnaire", "liens"), ("regles", "regles"), ("questions", "questions"),
                       ("mcd", "entites"), ("mcd", "associations")):
        for x in (commun.charger(pret, nom) or {}).get(liste, []):
            assert f"\n{x['id']} " in t, (nom, x["id"])
    assert all(x["reponse"] in t for x in METIER if x.get("reponse")) and "Q-090 [autre] (hypothese)" in t and "SANS RÉPONSE" in t
    assert "## Modèle : associations" in t and '"min":' in t and "CTR-" in t, "les nombres et les contraintes, pas seulement les noms"


def test_resume_d_un_projet_vide_ou_enorme(pret, capsys):
    assert agir(capsys, "reprise")[0] == 0
    cadrer(pret), extraire(pret)
    ecrire(pret, "questions", {"questions": [question(100 + i, "metier", "autre", question="pourquoi " * 60, reponse="parce que") for i in range(150)]})
    t = agir(capsys, "reprise")[1]
    assert len(t) < reprise.LONG + 500 and "Q-249 [autre] pourquoi" in t and "→ parce que" in t
    dico = copy.deepcopy(DICO)
    dico["concepts"] = [{**dico["concepts"][0], "id": f"CPT-{i:03}", "definition": "long " * 90} for i in range(100, 200)]
    ecrire(pret, "dictionnaire", dico)
    t = agir(capsys, "reprise")[1]
    assert len(t) < reprise.LONG + 500 and "SUITE À LIRE" in t and "reprise livres 2" in t
    n, pages = 1, t
    while "SUITE À LIRE" in t:
        n += 1
        t = reprise.resume(pret, n)
        pages += t
    assert all(f"\nCPT-{i} " in pages for i in range(100, 200)) and "Q-249" in pages, "rien ne se perd entre deux pages"
    with pytest.raises(commun.ErreurProjet, match="page 99 inconnue"):
        reprise.resume(pret, 99)
