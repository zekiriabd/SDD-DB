"""Ce qui se demande, ce qui se propose en hypothèse, ce qui s'écarte : le moteur tranche, et rien ne passe en silence."""
import copy
import csv
import json

import pytest

from moteur import approuver as validation, commun, controles, dossier, hypotheses as H, projet as pilote, questionnaire as echange
from test_parcours import DICO, MCD, METIER, SRC, cadrer, ecrire, etape, extraire, p, question  # noqa: F401

RAISON = "les livres du document tiennent dans mille pages"


def hyp(i=30, sujet="formats", **k):
    """Une hypothèse de l'outil : sans auteur."""
    return question(i, "metier", sujet, **{"statut": "hypothese", "question": f"q{i} ?", "reponse": "1000", "raison": RAISON, "sources": [],
                                          "auteur": None, "date": None, "concerne": ["CPT-002"], **k})


def poser(p, *qs, dico=DICO):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, *qs]), ecrire(p, "dictionnaire", dico), ecrire(p, "relecture", {"remarques": []})
    assert controles.extraction(p) == [], controles.extraction(p)
    return " | ".join(controles.questionnaire(p, "metier"))


def sans(sujet, *concepts):
    """METIER, où `sujet` ne couvre plus ces concepts."""
    return [{**q, "concerne": [c for c in q["concerne"] if c not in concepts]} if q["sujet"] == sujet else q for q in METIER]


def ecart(i, sujet, justification, *concepts):
    return question(i, "metier", sujet, statut="non_applicable", reponse=None, auteur=None, date=None, justification=justification, concerne=list(concepts))


# --- le tableau ---------------------------------------------------------------------------
def test_une_hypothese_bloque_tant_qu_elle_n_est_pas_presentee_puis_acceptee(p):  # noqa: F811
    assert "1 hypothèse(s) à présenter" in poser(p, hyp()) and etape(p) == "questionner-metier"
    r = echange.exporter(p)
    assert r["hypotheses"] == ["Q-030"] and r["questions"] == 0
    assert "en attente de l'accord" in " ".join(controles.questionnaire(p, "metier")) and etape(p) == "questionner-metier"
    ecrire(p, "questions", {"questions": [*METIER, {**hyp(), "statut": "repondue", "auteur": "Awa", "date": "2026-01-02"}]})
    assert controles.questionnaire(p, "metier") == [] and etape(p) == "valider-dictionnaire"


def test_un_seul_tableau_avec_raison_source_et_fiche(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][1]["sources"] = [*SRC, {"type": "question", "ref": "Q-031"}]
    poser(p, hyp(), hyp(31, sources=SRC), dico=d)
    echange.exporter(p)
    t = (p / "sortie" / "questionnaire.md").read_text(encoding="utf-8")
    assert t.count("| Ligne |") == 1 and "aucune source" in t and "« Un auteur écrit des livres »" in t and RAISON in t
    assert "Q-031 / ATT-002" in t and "obligatoire" in t and "Aucune question n'attend" not in t
    lignes = list(csv.DictReader((p / "sortie" / "questionnaire.csv").read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert "proposée par l'outil" in lignes[0]["État"] and RAISON in lignes[0]["Choix conseillé"]


def test_correction_ligne_par_ligne_visible_partout(p, capsys):  # noqa: F811
    poser(p, hyp(), hyp(31))
    echange.exporter(p)
    f = p / "sortie" / "questionnaire.csv"
    lignes = list(csv.DictReader(f.read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    for x, r in zip(lignes, ("ok", "2000")):
        x["Réponse"] = r
    with (p.parent / "r.csv").open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, lignes[0], delimiter=";")
        w.writeheader(), w.writerows(lignes)
    echange.importer_reponses(p, p.parent / "r.csv", "Awa")
    assert controles.questionnaire(p, "metier") == []
    validation.presenter(p, "dictionnaire")
    t = capsys.readouterr().out
    assert "Hypothèses de l'outil" in t and "l'outil proposait : 1000" in t and "aucune source" in t
    s = dossier.texte(p, None)
    assert "l'outil proposait « 1000 »" in s and "hypothèse de l'outil, acceptée" in s


@pytest.mark.parametrize("change", [{"question": "autre ?"}, {"reponse": "9"}, {"raison": "le document cite trois livres épais"}, {"sources": SRC}])
def test_ligne_changee_apres_presentation_se_represente(p, change):  # noqa: F811
    poser(p, hyp())
    echange.exporter(p)
    assert "à présenter" in poser(p, hyp(**change))


def test_acceptee_sans_avoir_ete_presentee(p):  # noqa: F811
    assert "sans avoir été présentée" in poser(p, hyp(statut="repondue", auteur="Awa", date="2026-01-02"))


def test_je_ne_sais_pas_reste_une_hypothese_de_l_utilisateur(p):  # noqa: F811
    assert poser(p, question(30, "metier", "autre", statut="hypothese", bloquante=True, reponse="20 %", raison="taux imprimé sur la facture")) == ""


@pytest.mark.parametrize("change, attendu", [({"raison": "choix conseillé par défaut"}, "sans vraie raison"), ({"raison": None}, "sans vraie raison")])
def test_hypothese_sans_raison(p, change, attendu):  # noqa: F811
    assert attendu in poser(p, hyp(**change))


def test_hypothese_sans_sources_ecrites(p):  # noqa: F811
    q = hyp()
    del q["sources"]
    assert "sans `sources`" in poser(p, q)


# --- ce qui n'entre jamais dans le tableau ------------------------------------------------------
@pytest.mark.parametrize("change, attendu", [
    ({"question": "RG-001 dit « 10 » et SRC-001 dit « 15 » : lequel ?"}, "face à face"),
    ({"raison": "SRC-001 contredit la règle écrite des livres"}, "contradiction"),
    ({"alerte": "LISTE:ATT-001"}, "piège"), ({"sujet": "cardinalite"}, "change le modèle"), ({"concerne": ["LIE-001"]}, "change le modèle"),
    ({"change": "structure"}, "la structure"), ({"change": "regle"}, "ce que la base refuse"),
    ({"sujet": "historisation"}, "aucun document"), ({"sujet": "cycle_de_vie"}, "aucun document")])
def test_refuse_en_hypothese_et_a_l_export(p, change, attendu):  # noqa: F811
    pb = poser(p, hyp(**change))
    assert "Q-030 : ne peut pas être une hypothèse" in pb and attendu in pb
    with pytest.raises(commun.ErreurProjet, match="Q-030"):
        echange.exporter(p)


def test_contradiction_refusee_des_l_extraction(p):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, hyp(sujet="contradiction", bloquante=True)])
    assert any("contradiction est bloquante" in x for x in controles.extraction(p))


def test_contradiction_vue_par_le_relecteur(p):  # noqa: F811
    poser(p, hyp())
    ecrire(p, "relecture", {"remarques": [{"id": "REM-001", "phase": "extraction", "nature": "contradiction", "element": "ATT-003", "constat": "x", "source": None,
                                           "suite": {"action": "question", "question": "Q-030"}}]})
    assert "le relecteur y voit une contradiction" in " ".join(controles.questionnaire(p, "metier"))


def test_sujet_structurant_permis_si_un_document_le_dit(p):  # noqa: F811
    assert "ne peut pas" not in poser(p, hyp(sujet="cycle_de_vie", sources=SRC))


def test_hypothese_ne_fonde_rien_a_elle_seule(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][2]["sources"] = [{"type": "question", "ref": "Q-030"}, {"type": "question", "ref": "Q-031"}]
    pb = poser(p, hyp(), hyp(31), dico=d)
    assert pb.count("rien d'autre ne justifie ATT-003") == 2, "deux hypothèses ne se prouvent pas l'une l'autre"


def test_hypothese_n_ecarte_pas_un_element_vu(p):  # noqa: F811
    d = {**DICO, "ignores": [{"element": "Télex", "source": "SRC-001", "raison": "abandonné, voir Q-030"}]}
    assert "elle écarte « Télex »" in poser(p, hyp(), dico=d)


# --- ordre ------------------------------------------------------------------------------------------
def test_ce_qui_change_le_modele_d_abord_meme_non_bloquant(p):  # noqa: F811
    ouverte = {"statut": "ouverte", "reponse": None, "auteur": None, "date": None}
    poser(p, question(30, "metier", "formats", **ouverte), question(33, "metier", "formats", bloquante=True, **ouverte), question(31, "metier", "autre", change="structure", **ouverte),
          question(32, "metier", "contradiction", bloquante=True, **ouverte))
    assert [x[:5] for x in controles.questionnaire(p, "metier")] == ["Q-032", "Q-031", "Q-033"]
    r = controles.resume(p)
    assert r["prochain_lot"]["sujet"] == "contradiction" and r["a_passer_en_hypothese"] == ["Q-030"] and r["reste"]["a_poser"] == 2, "une question bloquante n'est jamais rangée d'office"


# --- sujets écartés ----------------------------------------------------------------------------------
def ecarter(p, sujet, justification, *concepts, dico=DICO):  # noqa: F811
    cadrer(p), extraire(p, [*(sans(sujet, *concepts) if concepts else [q for q in METIER if q["sujet"] != sujet]), ecart(30, sujet, justification, *concepts)])
    ecrire(p, "dictionnaire", dico), ecrire(p, "relecture", {"remarques": []})
    return " | ".join(controles.questionnaire(p, "metier"))


def test_sujet_ecarte_couvre_le_concept_et_se_voit(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    assert ecarter(p, "cycle_de_vie", "un livre publié ne passe par aucune étape ensuite", "CPT-002") == ""
    assert etape(p) == "valider-dictionnaire"
    capsys.readouterr(), pilote.main(["statut", "livres"])
    assert json.loads(capsys.readouterr().out)["sujets_ecartes"] == ["Q-030 cycle_de_vie (livre) : un livre publié ne passe par aucune étape ensuite"]
    validation.presenter(p, "dictionnaire")
    assert "Sujets écartés par l'outil" in capsys.readouterr().out and "Sujets écartés par l'outil" in dossier.texte(p, None)


@pytest.mark.parametrize("raison", ["sans objet", "non applicable", "pas de cycle de vie pour ce livre", "aucun besoin ici"])
def test_raison_passe_partout_refusee(p, raison):  # noqa: F811
    assert "sans vraie raison" in ecarter(p, "cycle_de_vie", raison, "CPT-002")


@pytest.mark.parametrize("sujet, nom, attendu", [
    ("historisation", "date fin", "ATT-003 (date fin) existe"), ("historisation", "Prix de vente", "existe"), ("cycle_de_vie", "État", "existe"),
    ("suppression", "pages", "relié à un autre élément"), ("identification", "pages", "a un identifiant")])
def test_sujet_qui_a_un_objet(p, sujet, nom, attendu):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][2]["nom"] = nom
    pb = ecarter(p, sujet, "les livres imprimés ne bougent plus ensuite", "CPT-002", dico=d)
    assert "ne s'écarte pas pour CPT-002" in pb and attendu in pb


def test_sujet_global_se_juge_sur_tout_le_projet(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0]["nom"] = "stock"
    cadrer(p), extraire(p, [*(q for q in METIER if q["sujet"] != "acces_simultanes"), ecart(30, "acces_simultanes", "un livre papier garde une seule couverture", "CPT-002")])
    ecrire(p, "dictionnaire", d)
    assert "ATT-001 (stock) existe" in " ".join(controles.questionnaire(p, "metier")), "nommer un autre concept n'y change rien"


def test_meme_raison_pour_deux_sujets(p):  # noqa: F811
    r = "un auteur mort écrit rarement des romans"
    cadrer(p), extraire(p, [*(q for q in METIER if q["sujet"] not in ("droits", "acces_simultanes")), ecart(30, "droits", r), ecart(31, "acces_simultanes", r)])
    assert "même raison que Q-030" in " ".join(controles.questionnaire(p, "metier"))


def test_seul_un_sujet_obligatoire_s_ecarte(p):  # noqa: F811
    assert "seul un sujet obligatoire" in poser(p, ecart(30, "calcul", "les pages imprimées se comptent toutes", "CPT-002"))


def test_validation_ancienne_inchangee(p):  # noqa: F811
    poser(p)
    assert "sources" not in commun.contenus(p)["dictionnaire"][2][0]
    assert H.Contexte(p).presentees == {}


def test_serie_technique_meme_regle(p):  # noqa: F811
    poser(p)
    tech = lambda i, s, **k: {**hyp(i, s, **k), "serie": "technique", "concerne": []}  # noqa: E731
    ecrire(p, "questions", {"questions": [*METIER, tech(40, "moteur"), tech(41, "nommage", raison="le guide de la bibliothèque écrit les noms en minuscules")]})
    pb = " | ".join(controles.questionnaire(p, "technique"))
    assert "Q-040 : ne peut pas être une hypothèse" in pb and "Q-041 : ne peut pas" not in pb and "hypothèse(s) à présenter" in pb


def test_une_donnee_fixee_deux_fois_ne_se_montre_qu_une_fois(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][1]["sources"] = [*SRC, *({"type": "question", "ref": i} for i in ("Q-030", "Q-031"))]
    poser(p, hyp(), hyp(31), ecart(32, "droits", "un seul libraire tient la boutique"), dico=d)
    echange.exporter(p)
    t = (p / "sortie" / "questionnaire.md").read_text(encoding="utf-8")
    assert t.count("/ ATT-002") == 1 and "voir Q-030, Q-031" in t
    assert f"{len(METIER)} questions ont déjà" in t, "un sujet écarté n'est pas une question répondue"


# --- relecture du 29/12/2026 : ce qui ne passe plus pour une réponse ------------------------------------
AWA = {"auteur": "Awa", "date": "2026-01-02"}


@pytest.mark.parametrize("change", [
    {"change": "structure"}, {"question": "RG-001 dit « 10 » et SRC-001 dit « 15 » : lequel ?"}, {"raison": "SRC-001 contredit la règle écrite des livres"},
    {"sujet": "cardinalite", "concerne": ["LIE-001"]}, {"sujet": "historisation"}, {"raison": None}, {"alerte": "LISTE:ATT-001"}, {}])
def test_un_auteur_ne_leve_aucun_refus(p, change):  # noqa: F811
    assert "Q-030 : " in poser(p, hyp(**{**AWA, **change})) and etape(p) == "questionner-metier"


def test_un_auteur_ne_leve_aucun_refus_d_ecart(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][2]["nom"] = "État"
    cadrer(p), extraire(p, [*sans("cycle_de_vie", "CPT-002"), {**ecart(30, "cycle_de_vie", "sans objet", "CPT-002"), **AWA}]), ecrire(p, "dictionnaire", d)
    pb = " | ".join(controles.questionnaire(p, "metier"))
    assert "sans vraie raison" in pb and "ATT-003 (État) existe" in pb and "enregistre sa réponse en `repondue`" in pb, "un ancien projet sait quoi faire"


def test_une_hypothese_presentee_garde_ses_sources(p):  # noqa: F811
    poser(p, hyp()), echange.exporter(p)
    q = {k: v for k, v in hyp(statut="repondue", **AWA).items() if k != "sources"}
    assert "remets ses `sources`" in poser(p, q)
    assert poser(p, {**q, "question": "Combien de pages au plus ?"}) == "", "posée autrement, la réponse est la sienne"


def _csv(p, reponse, **change):  # noqa: F811
    """Le fichier exporté, relu puis enregistré ailleurs avec une réponse à Q-030."""
    with (p / "sortie" / "questionnaire.csv").open(encoding="utf-8-sig", newline="") as h:
        lignes = [{**x, "Réponse": reponse, **change} for x in csv.DictReader(h, delimiter=";")]
    f = p.parent / "r.csv"
    with f.open("w", encoding="utf-8-sig", newline="") as h:
        w = csv.DictWriter(h, lignes[0], delimiter=";")
        w.writeheader(), w.writerows(lignes)
    return f


@pytest.mark.parametrize("reexport", [False, True])
def test_un_ok_ne_vaut_que_pour_la_valeur_lue(p, reexport):  # noqa: F811
    poser(p, hyp()), echange.exporter(p)
    f = _csv(p, "ok")
    ecrire(p, "questions", {"questions": [*METIER, hyp(reponse="9")]})
    if reexport:        # présentée depuis, mais pas dans le fichier rempli
        echange.exporter(p)
    avant = (p / "modele" / "questions.json").read_bytes()
    with pytest.raises(commun.ErreurProjet, match="Q-030 a changé depuis l'export"):
        echange.importer_reponses(p, f, "Awa")
    assert (p / "modele" / "questions.json").read_bytes() == avant


def test_un_ok_porte_aussi_sur_la_fiche(p):  # noqa: F811
    poser(p, hyp()), echange.exporter(p)
    f = _csv(p, "ok")
    assert "ATT-003 pages" in f.read_text(encoding="utf-8-sig")
    d = copy.deepcopy(DICO)
    d["donnees"][2]["obligatoire"] = False
    ecrire(p, "dictionnaire", d)
    with pytest.raises(commun.ErreurProjet, match="a changé depuis l'export"):
        echange.importer_reponses(p, f, "Awa")
    ecrire(p, "dictionnaire", DICO), echange.importer_reponses(p, f, "Awa")
    assert controles.questionnaire(p, "metier") == []


@pytest.mark.parametrize("change, attendu", [({"sujet": "sous_types"}, "change le modèle"), ({"sujet": "historisation"}, "aucun document"),
                                             ({"question": "RG-001 dit « 10 » et SRC-001 dit « 15 » : lequel ?"}, "face à face")])
def test_a_poser_arrete_la_serie_meme_non_bloquante(p, change, attendu):  # noqa: F811
    q = question(30, "metier", **{"sujet": "autre", "statut": "ouverte", "reponse": None, "auteur": None, "date": None, **change})
    assert attendu in poser(p, q) and controles.resume(p)["prochain_lot"]["questions"][0].startswith("Q-030")


@pytest.mark.parametrize("sujet", ["moteur", "cle_primaire"])
def test_un_choix_technique_ne_s_ecarte_pas(p, sujet):  # noqa: F811
    poser(p)
    q = {**ecart(80, sujet, "la bibliothèque municipale héberge déjà SQL Server"), "serie": "technique"}
    ecrire(p, "questions", {"questions": [*METIER, q]})
    assert f"le sujet « {sujet} » ne s'écarte pas" in " ".join(controles.questionnaire(p, "technique"))


@pytest.mark.parametrize("texte", ["SRC-001 annonce 10 pages au plus, RG-001 en annonce 15 : on retient 15 ?",
                                   "La règle dit « 10 pages », le bon dit « 15 pages » : on retient 15 ?",
                                   "Deux passages ne disent pas la même chose du nombre de pages : on garde le plus grand ?",
                                   "Un livre a dix pages au plus, or le catalogue en montre un de quinze : on garde quinze ?",
                                   "Dix pages au plus alors que le catalogue en montre quinze : on garde quinze ?"])
def test_contradiction_quelle_que_soit_la_tournure(p, texte):  # noqa: F811
    assert "Q-030 : ne peut pas être une hypothèse" in poser(p, hyp(question=texte))


def test_hypothese_ne_cree_pas_seule_une_regle(p):  # noqa: F811
    cree = {"id": "RG-002", "enonce": "Un livre ne dépasse pas 1000 pages", "compris": "La base refuse 1001 pages", "destination": None,
            "sources": [{"type": "question", "ref": "Q-030"}]}
    poser(p, hyp()), ecrire(p, "regles", {"regles": [*commun.charger(p, "regles")["regles"], cree]})
    assert "rien d'autre ne justifie RG-002" in " ".join(controles.questionnaire(p, "metier"))


@pytest.mark.parametrize("ou", ["entites", "contraintes"])
def test_hypothese_ne_cree_rien_seule_dans_le_modele(p, ou):  # noqa: F811
    m = copy.deepcopy(MCD)
    m[ou][0].update({"sources": [{"type": "question", "ref": "Q-030"}]} if ou == "entites" else {"justifie_par": ["Q-030"]})
    poser(p, hyp()), ecrire(p, "mcd", m)
    assert f"rien d'autre ne justifie {m[ou][0]['id']}" in " ".join(controles.questionnaire(p, "metier"))


def test_fiche_changee_apres_l_accord(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][1]["sources"] = [*SRC, {"type": "question", "ref": "Q-030"}]
    poser(p, hyp(), dico=d), echange.exporter(p)
    accord = hyp(statut="repondue", **AWA)
    assert poser(p, accord, dico=d) == ""
    assert "ses sources ont changé" in poser(p, {**accord, "sources": SRC}, dico=d)
    d["donnees"][1].update(type="entier", obligatoire=False)
    assert "ATT-002 (isbn) : changé depuis l'accord" in poser(p, accord, dico=d)
    assert poser(p, {**accord, "reponse": "D'accord, sauf ATT-002 : entier, facultatif"}, dico=d) == "", "corrigée par l'utilisateur"
    d["donnees"][1]["sources"].append({"type": "question", "ref": "Q-031"})
    assert poser(p, accord, question(31, "metier", "autre"), dico=d) == "", "une réponse plus récente la change"


def test_tableau_montre_valeurs_et_donnees_sans_question(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][1].update(sources=[*SRC, {"type": "question", "ref": "Q-030"}], valeurs=["Aa", "Bb"])
    d["donnees"][2]["defaut"] = 5
    poser(p, hyp(), dico=d), echange.exporter(p)
    t = (p / "sortie" / "questionnaire.md").read_text(encoding="utf-8")
    assert "valeurs : Aa / Bb" in t and "Q-030 / ATT-003" in t and "par défaut 5" in t


def test_question_d_un_lien_abandonne(p):  # noqa: F811
    q = ecart(30, "cardinalite", "la table des emprunts de l'ancienne base est abandonnée")
    assert "ne s'écarte pas" in poser(p, {**q, "concerne": ["LIE-001"]})
    assert poser(p, q) != ""
    d = {**DICO, "liens": []}
    cadrer(p), extraire(p, [*METIER, {**q, "concernait": [{"id": "LIE-001", "raison": "table abandonnée"}]}]), ecrire(p, "dictionnaire", d)
    assert "Q-030" not in " ".join(controles.questionnaire(p, "metier"))


def test_reprise_dite_par_l_utilisateur_seulement(p):  # noqa: F811
    assert "ne peut pas être une hypothèse" in poser(p, hyp(sujet="reprise_existant", sources=SRC))


def test_le_lot_montre_choix_et_conseil(p):  # noqa: F811
    poser(p, question(30, "metier", "cardinalite", statut="ouverte", question="Combien ?", choix=["Un", "Deux"], recommandation="Un", raison="vu"))
    assert controles.resume(p)["prochain_lot"]["questions"] == ["Q-030 ouverte : Combien ? | choix : Un / Deux | conseillé : Un (vu)"]
