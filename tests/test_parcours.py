"""Le parcours complet, étape par étape, sur un mini-projet : un auteur écrit des livres."""
import copy
import json

import pytest

from moteur import commun, controles, generation, projet as pilote, relectures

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


def test_parcours_complet(p):
    assert etape(p) == "cadrer"
    cadrer(p)
    assert etape(p) == "extraire"
    extraire(p, [])
    assert etape(p) == "relire"
    ecrire(p, "relecture", {"remarques": []})
    assert etape(p) == "questionner-metier"
    extraire(p)
    assert etape(p) == "valider-dictionnaire"
    approuver(p)
    assert etape(p) == "proposer-mcd"
    poser_mcd(p)
    assert etape(p) == "valider-mcd"
    approuver(p)
    assert etape(p) == "questionner-technique"
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    assert etape(p) == "questionner-technique"
    ecrire(p, "decisions", DECISIONS)
    assert etape(p) == "generer"
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "mongodb", "saisi": None, "version": None}})
    assert etape(p) == "questionner-technique"
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    r = generation.generer(p)
    assert etape(p) == "valider-mpd", "le schéma physique attend une validation humaine"
    assert "NON TESTÉ" in pilote.statut(p)["message"]
    approuver(p)
    assert etape(p) == "fin"
    assert r["verdict"] == "non_teste" and "MariaDB" in r["raison"]
    assert "Non testé" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert "NON TESTÉ" in pilote.statut(p)["message"]
    ecrire(p, "decisions", {**DECISIONS, "nommage": "PascalCase"})
    assert etape(p) == "generer", "un modèle modifié périme le résultat"


def test_regle_sans_cas_refuse(p):
    cadrer(p), extraire(p), poser_mcd(p)
    assert controles.mcd(p) == []
    ecrire(p, "exemples", {**EXEMPLES, "cas": EXEMPLES["cas"][:1]})
    assert any("aucun cas refusé" in x for x in controles.mcd(p))
    ecrire(p, "mcd", {**MCD, "contraintes": []})
    assert any("aucune contrainte" in x for x in controles.mcd(p))


def test_mode_rapide_une_seule_validation(p):
    cadrer(p, "rapide"), extraire(p), ecrire(p, "relecture", {"remarques": []})
    assert etape(p) == "proposer-mcd"
    poser_mcd(p)
    assert etape(p) == "valider-mcd"
    assert commun.a_approuver(p) == ["dictionnaire", "mcd"]


def test_modifier_apres_validation_annule_la_validation(p):
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), approuver(p)
    d = copy.deepcopy(DICO)
    d["donnees"][0]["obligatoire"] = False
    ecrire(p, "dictionnaire", d)
    assert etape(p) == "valider-dictionnaire"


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


def test_sujet_oublie_et_question_ouverte(p):
    qs = [q for q in METIER if q["sujet"] != "acces_simultanes"]
    qs[0] = question(1, "metier", "identification", statut="ouverte", bloquante=True)
    cadrer(p), extraire(p, qs)
    pb = " ".join(controles.questionnaire(p, "metier"))
    assert "acces_simultanes" in pb and "Q-001 ouverte (bloquante)" in pb
    assert [x[:5] for x in controles.questions_bloquantes(p)] == ["Q-001"] and controles.questions_en_attente(p) == []


def test_seules_les_bloquantes_arretent_la_serie(p):
    libre = question(30, "metier", "autre", statut="ouverte", question="Une couleur ?")
    cadrer(p), extraire(p, [*METIER, libre]), ecrire(p, "relecture", {"remarques": []})
    assert controles.questionnaire(p, "metier") == [] and etape(p) == "valider-dictionnaire"
    assert controles.questions_en_attente(p) == ["Q-030 ouverte : Une couleur ?"]
    poser_mcd(p), approuver(p)
    ecrire(p, "questions", {"questions": [*METIER, libre, *TECHNIQUE]}), ecrire(p, "decisions", DECISIONS)
    s = pilote.statut(p)
    assert s["etape"] == "questionner-reste" and "Q-030" in s["problemes"][0], "mais aucune ne reste ouverte à la génération"
    ecrire(p, "questions", {"questions": [*METIER, {**libre, "statut": "repondue"}, *TECHNIQUE]})
    assert etape(p) == "valider-dictionnaire", "la réponse tardive se valide comme les autres"
    approuver(p)
    assert etape(p) == "generer"


def test_hypothese_permise_puis_reconfirmee_avant_la_generation(p):
    h = question(30, "metier", "autre", statut="hypothese", bloquante=True, question="TVA ?", reponse="20 %", raison="taux imprimé sur la facture")
    cadrer(p), extraire(p, [*METIER, h]), ecrire(p, "relecture", {"remarques": []})
    assert controles.extraction(p) == [] and etape(p) == "valider-dictionnaire"
    poser_mcd(p), approuver(p)
    ecrire(p, "questions", {"questions": [*METIER, h, *TECHNIQUE]}), ecrire(p, "decisions", DECISIONS)
    s = pilote.statut(p)
    assert s["etape"] == "questionner-reste" and "Q-030 hypothèse à confirmer : TVA ? -> 20 %" in s["problemes"]


@pytest.mark.parametrize("bloquante, suite", [(True, "questionner-metier"), (False, "valider-dictionnaire")])
def test_question_differee_a_une_personne(p, bloquante, suite):
    q = question(30, "metier", "autre", statut="differee", bloquante=bloquante, question="Quel taux ?", reponse=None)
    cadrer(p), extraire(p, [*METIER, q]), ecrire(p, "relecture", {"remarques": []})
    assert any("attend_de" in x for x in controles.extraction(p)), "on sait qui doit répondre"
    extraire(p, [*METIER, {**q, "attend_de": "la comptabilité"}])
    assert etape(p) == suite
    assert "la comptabilité" in " ".join(controles.questionnaire(p, "metier") + controles.questions_en_attente(p))


def test_validation_montre_ce_qui_n_est_pas_tranche(p, capsys):
    from moteur import approuver as validation
    cadrer(p), extraire(p, [*METIER, question(30, "metier", "autre", statut="ouverte", question="Une couleur ?"),
                            question(31, "metier", "autre", statut="differee", attend_de="le DBA", question="Un index ?")])
    validation.presenter(p, "dictionnaire")
    vu = capsys.readouterr().out
    assert "Une couleur ?" in vu and "le DBA" in vu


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


def test_mcd_fourni_transcrit_avec_ses_erreurs(p):
    """Transcrit dès l'extraction, un modèle faux ne saute aucune étape, et chaque erreur est montrée."""
    from moteur import alertes
    m, d = copy.deepcopy(MCD), copy.deepcopy(DICO)
    d["donnees"] += [donnee(4, "isbn", "CPT-001"), donnee(5, "telephones", "CPT-001")]
    m["entites"][0]["attributs"] += ["ATT-004", "ATT-005"]                 # clé étrangère dessinée, liste
    m["entites"].append({"id": "ENT-003", "nom": "VILLE", "definition": "v", "sources": SRC,
                         "identifiant": {"nature": "metier", "attributs": []}, "attributs": []})
    cadrer(p), extraire(p, []), ecrire(p, "dictionnaire", d), ecrire(p, "mcd", m)
    assert etape(p) == "relire"
    ecrire(p, "relecture", {"remarques": []})
    assert etape(p) == "questionner-metier"
    extraire(p), ecrire(p, "dictionnaire", d)
    assert etape(p) == "valider-dictionnaire"
    approuver(p)
    s = pilote.statut(p)
    vus = " ".join(s["problemes"])
    assert s["etape"] == "proposer-mcd" and "identifiant métier vide" in vus and "isolée" in vus
    assert {"RENVOI:ATT-004", "LISTE:ATT-005"} <= set(alertes.alertes(m, d))
    m["entites"].pop()
    poser_mcd(p, m)
    s = pilote.statut(p)
    assert s["etape"] == "confirmer-modele" and len(s["problemes"]) == 2, "une approbation ne remplace pas la réponse"


def test_consignes_pour_un_modele_fourni():
    texte = (commun.SCHEMAS.parent / "skills/extraire/SKILL.md").read_text(encoding="utf-8")
    assert "## Un modèle fourni à corriger" in texte


def test_avertissements_montres_avant_la_generation(p, monkeypatch, capsys):
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    cadrer(p), extraire(p, METIER + TECHNIQUE), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p), approuver(p)
    ecrire(p, "decisions", DECISIONS)
    pilote.main(["statut", "livres"])
    r = json.loads(capsys.readouterr().out)
    assert r["etape"] == "generer" and any("longueur non précisée" in x for x in r["avertissements"])
