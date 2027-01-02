"""Le parcours complet, étape par étape, sur un mini-projet : un auteur écrit des livres."""
import copy
import json

import pytest

from moteur import commun, controles, projet as pilote, relectures

SRC = [{"type": "source", "ref": "SRC-001", "citation": "Un auteur écrit des livres"}]


def donnee(i, nom, concept):
    return {"id": f"ATT-{i:03}", "nom": nom, "definition": nom, "concept": concept, "type": "texte",
            "obligatoire": True, "defaut": None, "calculee": False, "figee": False,
            "donnee_personnelle": False, "sources": SRC}


def question(i, serie, sujet, **k):
    return {"id": f"Q-{i:03}", "serie": serie, "sujet": sujet, "question": "?", "bloquante": False,
            "statut": "repondue", "reponse": "oui", "auteur": "test", "date": "2026-01-01",
            "concerne": ["CPT-001", "CPT-002"], "sans_effet": "test", **k}


DICO = {"concepts": [{"id": f"CPT-00{i}", "nom": n, "definition": n, "synonymes": [], "sources": SRC}
                     for i, n in ((1, "auteur"), (2, "livre"))],
        "donnees": [donnee(1, "nom", "CPT-001"), donnee(2, "isbn", "CPT-002"), {**donnee(3, "pages", "CPT-002"), "type": "entier"}], "ignores": [],
        "liens": [{"id": "LIE-001", "sources": SRC, "cotes": [
            {"concept": "CPT-001", "verbe": "écrit", "min": 0, "max": "n", "sources": SRC},
            {"concept": "CPT-002", "verbe": "est écrit par", "min": 1, "max": "1", "sources": SRC}]}]}
REGLES = {"regles": [{"id": "RG-001", "enonce": "Un auteur écrit des livres", "compris": "Un livre a un seul auteur", "destination": None, "sources": SRC}]}
METIER = [question(i, "metier", s) for i, s in enumerate(controles.SUJETS_METIER, 1)]
TECHNIQUE = [question(i, "technique", s) for i, s in enumerate(controles.SUJETS_TECHNIQUES, 50)]
MCD = {"entites": [
    {"id": "ENT-001", "nom": "AUTEUR", "definition": "a", "identifiant": {"nature": "technique", "attributs": []},
     "attributs": ["ATT-001"], "sources": SRC, "concept": "CPT-001"},
    {"id": "ENT-002", "nom": "LIVRE", "definition": "l", "identifiant": {"nature": "metier", "attributs": ["ATT-002"]},
     "attributs": ["ATT-002", "ATT-003"], "sources": SRC}],
    "contraintes": [{"id": "CTR-001", "justifie_par": ["RG-001"], "type": "intervalle", "attribut": "ATT-003", "min": 1, "max": None}],
    "associations": [{"id": "REL-001", "nom": "ECRIRE", "attributs": [], "liens": ["LIE-001"], "phrases": ["a", "b"], "sources": SRC,
                      "pattes": [{"entite": "ENT-001", "min": 0, "max": "n", "sources": SRC},
                                 {"entite": "ENT-002", "min": 1, "max": "1", "sources": SRC}]}]}

EXEMPLES = {"preparation": [{"inserer": "ENT-001", "alias": "a", "valeurs": {"ATT-001": "Hugo"}}],
            "cas": [{"id": f"CAS-00{i}", "phrase": ph, "attendu": att, "justifie_par": ["RG-001"], "etapes": [
                {"inserer": "ENT-002", "alias": "l", "valeurs": {"ATT-002": "I1", "ATT-003": n, "REL-001": "a"}}]}
                    for i, ph, att, n in ((1, "Un livre de 10 pages passe", "accepte", 10),
                                          (2, "Un livre sans page est refusé", "refuse", 0))]}
DECISIONS = {"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}, "nommage": "snake_case",
             "moteur": {"nom": "sqlserver", "saisi": None, "version": "2019"}, "suppressions": [], "index": [], "exports": ["html", "drawio"],
             "choix_par_defaut": []}


@pytest.fixture
def p(tmp_path, monkeypatch):
    monkeypatch.setattr(commun, "RACINE", tmp_path)
    d = tmp_path / "projets" / "livres"
    (d / "entrees" / "regles").mkdir(parents=True)
    (d / "modele").mkdir()
    (d / "entrees" / "regles" / "r.md").write_text("Un auteur\nécrit  des livres.", encoding="utf-8")
    return d


def ecrire(p, nom, contenu):
    (p / "modele" / f"{nom}.json").write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")
    if nom == "relecture":
        relectures.sceller(p, "extraction")


def cadrer(p, mode="complet"):
    ecrire(p, "cadrage", {"objectif": "o", "hors_perimetre": None, "methode": "merise", "type_base": "relationnelle", "moteur_evoque": None,
                          "mode": mode, "anonymisation_confirmee": True,
                          "sources": [{"id": "SRC-001", **controles.fichiers_entrees(p)[0]}]})


def extraire(p, questions=METIER):
    ecrire(p, "dictionnaire", DICO), ecrire(p, "regles", REGLES), ecrire(p, "questions", {"questions": questions})


def approuver(p):
    """Tient lieu des relectures en attente et de l'utilisateur."""
    for phase, fichier in (("reponses", "questions"), ("modele", "mcd")):
        if commun.charger(p, "relecture") and commun.charger(p, fichier):
            relectures.sceller(p, phase)
    ecrire(p, "approbations", {k: {"sha256": v} for k, v in commun.empreintes(p).items()})


def poser_mcd(p, mcd=MCD):
    r = copy.deepcopy(REGLES)
    r["regles"][0]["destination"] = ["cle_etrangere", "check"]
    ecrire(p, "exemples", EXEMPLES)
    ecrire(p, "mcd", mcd), ecrire(p, "regles", r)


def etape(p):
    """Étape en cours, les relectures des réponses et du modèle étant faites sans remarque (voir test_relectures.py)."""
    e = pilote.statut(p)["etape"]
    if e == "ecrire-phrases":
        ecrire(p, "phrases", {"phrases": [], "sans_phrase": [{"regle": r["id"], "raison": "test"} for r in commun.charger(p, "regles")["regles"]]})
        relectures.sceller(p, "phrases")
        e = pilote.statut(p)["etape"]
    if e in ("relire-reponses", "relire-modele"):
        relectures.sceller(p, pilote.A_SCELLER[e])
        e = pilote.statut(p)["etape"]
    return e


def test_regle_sans_cas_refuse(p):
    cadrer(p), extraire(p), poser_mcd(p)
    assert controles.mcd(p) == []
    ecrire(p, "exemples", {**EXEMPLES, "cas": EXEMPLES["cas"][:1]})
    assert any("aucun cas refusé" in x for x in controles.mcd(p))
    ecrire(p, "mcd", {**MCD, "contraintes": []})
    assert any("aucune contrainte" in x for x in controles.mcd(p))


def test_source_modifiee_ou_ajoutee(p):
    cadrer(p)
    (p / "entrees" / "regles" / "r.md").write_text("autre", encoding="utf-8")
    (p / "entrees" / "regles" / "s.md").write_text("autre", encoding="utf-8")
    pb = " ".join(controles.cadrage(p))
    assert "modifiée" in pb and "non inventoriée" in pb


def test_citation_inventee_refusee(p):
    cadrer(p)
    extraire(p)
    r = copy.deepcopy(REGLES)
    r["regles"][0]["sources"] = [{"type": "source", "ref": "SRC-001", "citation": "Un auteur est unique"}]
    ecrire(p, "regles", r)
    assert any("citation introuvable" in x for x in controles.extraction(p))


@pytest.mark.parametrize("casse, attendu", [
    (lambda m: m["associations"].clear(), "isolée"),
    (lambda m: m["entites"][0]["attributs"].clear(), "non placée"),
    (lambda m: m["entites"][0]["attributs"].append("ATT-002"), "placé 2 fois"),
    (lambda m: m["entites"][1]["identifiant"]["attributs"].clear(), "identifiant métier vide"),
    (lambda m: m["entites"][1].update(nom="auteur"), "nom en double"),
    (lambda m: m["associations"][0]["pattes"][0].pop("min"), "min"),
    (lambda m: m["associations"][0]["pattes"][0].update(entite="ENT-009"), "entité inconnue"),
])
def test_mcd_faux_refuse(p, casse, attendu):
    m = copy.deepcopy(MCD)
    casse(m)
    cadrer(p), extraire(p), poser_mcd(p, m)
    assert any(attendu in x for x in controles.mcd(p)), controles.mcd(p)


def test_nom_de_projet_hors_dossier():
    with pytest.raises(commun.ErreurProjet):
        commun.dossier_projet("../ailleurs")
