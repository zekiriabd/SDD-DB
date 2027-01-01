"""Rien de supposé en silence : raison d'une réponse corrigée, forme tirée d'un exemple, lecture que rien ne demande, tableau incomplet."""
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from moteur import controles, dossier, hypotheses, lot, neutre, projet as pilote, suppositions
from moteur.commun import ErreurProjet, charger

ENTETE = "categorie;duree;saison;prix;valable_du\n"
TARIFS = ENTETE + "".join(f"{l};01/01/2026\n" for l in ("VTT;journée;basse;22,00", "VTT;journée;haute;28,00", "VTT;semaine;haute;140,00", "ELE;journée;haute;49,00"))


@pytest.fixture
def p(tmp_path):
    p = tmp_path / "projets" / "exemple"
    shutil.copytree(Path(__file__).parent / "donnees" / "exemple", p)
    for d in ("scripts", "sortie"):
        (p / d).mkdir()
    return p


def ecrire(p, nom, contenu):
    (p / "modele" / f"{nom}.json").write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def changer(p, nom, f):
    x = charger(p, nom)
    f(x)
    ecrire(p, nom, x)


def enregistrer(p, **contenu):
    ecrire(p, "lot", contenu)
    return lot.enregistrer(p)


def source(p, chemin, texte, i="SRC-002"):
    f = p / chemin
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texte, encoding="utf-8")
    changer(p, "cadrage", lambda c: c["sources"].append({"id": i, "chemin": chemin, "nature": "document", "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}))


# --- la raison suit la réponse ----------------------------------------------------------------------------
REPONSE = {"id": "Q-001", "statut": "repondue", "reponse": "Non, on les efface au retour", "auteur": "Awa", "date": "2027-01-01"}


def test_une_reponse_corrigee_perd_la_raison_de_l_ancienne(p):
    hypotheses.etape(p)
    enregistrer(p, questions={"questions": [REPONSE]})
    q = charger(p, "questions")["questions"][0]
    assert q["raison"] == "Choisi par l'utilisateur, au lieu de « Oui, tous »."
    d = dossier.texte(p, None)
    assert "donc d'autres sont terminés" not in d and "au lieu de « Oui, tous »" in d


def test_une_reponse_acceptee_garde_sa_raison(p):
    hypotheses.etape(p)
    enregistrer(p, questions={"questions": [{**REPONSE, "reponse": "Oui, tous"}]})
    assert "emprunts en cours" in charger(p, "questions")["questions"][0]["raison"]


def test_la_raison_de_l_utilisateur_est_gardee_puis_remplacee_avec_sa_reponse(p):
    hypotheses.etape(p)
    enregistrer(p, questions={"questions": [{**REPONSE, "raison": "La loi l'impose"}]})
    assert charger(p, "questions")["questions"][0]["raison"] == "La loi l'impose"
    enregistrer(p, questions={"questions": [{"id": "Q-001", "reponse": "Oui, tous"}]})
    assert charger(p, "questions")["questions"][0]["raison"] == f"Choisi par l'utilisateur, au lieu de « {REPONSE['reponse']} »."


def test_un_projet_deja_valide_n_affiche_plus_la_raison_perimee(p):
    """Son fichier est scellé : il ne change pas, seul l'affichage est juste."""
    hypotheses.etape(p)
    changer(p, "questions", lambda q: q["questions"][0].update(REPONSE, sources=[]))
    avant = (p / "modele" / "questions.json").read_bytes()
    assert "donc d'autres sont terminés" in avant.decode("utf-8")
    d = dossier.texte(p, None)
    assert "donc d'autres sont terminés" not in d and "au lieu de « Oui, tous »" in d and (p / "modele" / "questions.json").read_bytes() == avant


# --- une forme tirée d'un exemple ---------------------------------------------------------------------------
def forme(p, justifie, modele="EX-{chiffre:4}"):
    changer(p, "mcd", lambda m: m["contraintes"].append({"id": "CTR-090", "type": "format", "attribut": "ATT-003", "modeles": [modele], "justifie_par": [justifie]}))
    return [x for x in suppositions.controler(p) if "CTR-090" in x]


def test_un_exemple_ne_fait_pas_une_regle_de_forme(p):
    pb, = forme(p, "RG-001")
    assert "un exemple ne suffit pas" in pb and "`formats`" in pb
    assert pb in pilote._alertes(p), "le modèle ne se présente pas tant que la forme n'est ni dite ni supposée"


def test_une_forme_dite_ou_supposee_passe(p):
    assert forme(p, "Q-001") == []


@pytest.mark.parametrize("enonce, modele, passe", [
    ("Le code fait quatre chiffres.", "{chiffre:4}", True), ("Un code commence par EX.", "EX-{chiffre:4}", True), ("On garde un fichier PDF.", "{texte}.pdf", True),
    ("Le code est unique (exemple : EX-0231).", "EX-{chiffre:4}", False), ("La location commence à 9 heures.", "EX-{chiffre:4}", False)])
def test_ce_qui_dit_une_forme(p, enonce, modele, passe):
    changer(p, "regles", lambda r: r["regles"][0].update(enonce=enonce, sources=[]))
    assert (forme(p, charger(p, "regles")["regles"][0]["id"], modele) == []) is passe


# --- un tableau auquel il manque des lignes --------------------------------------------------------------------
def test_tarifs_manquants_signales_avant_et_apres_le_brouillon(p):
    source(p, "entrees/documents/tarifs.csv", TARIFS)
    sources = charger(p, "cadrage")["sources"]
    x, = suppositions.croisements(p, sources)
    assert (x["axes"], x["lignes"], x["possibles"]) == (["categorie", "duree", "saison"], 4, 8) and "ELE / semaine / basse" in x["manquent"] and len(x["manquent"]) == 4
    assert "4 lignes categorie × duree × saison sur 8" in suppositions.a_verifier(p, sources)[0]
    assert any("SRC-002" in e and "`incoherence`" in e for e in suppositions.controler(p))
    changer(p, "questions", lambda q: q["questions"].append({"id": "Q-002", "serie": "metier", "bloquante": False, "statut": "hypothese", "sujet": "incoherence", "question": "Manque-t-il des prix ?",
                                                             "reponse": "Oui", "raison": "r", "sources": [{"type": "source", "ref": "SRC-002", "citation": "VTT"}]}))
    assert controles.schema("questions", charger(p, "questions")) == [] and suppositions.controler(p) == []


@pytest.mark.parametrize("texte", [
    "numero;categorie;etat\nV1;VTT;loué\nV2;VTT;libre\nV3;ELE;loué\nV4;ROU;libre\n",                                         # une liste d'objets
    ENTETE + "".join(f"{c};{d};{s};{i}{n},00;01/01/2026\n" for i, c in enumerate(("A", "B"), 1) for n, d in enumerate(("j", "s")) for s in ("b", "h")),      # complet
    "a;b\n1;2\n", "", "un texte sans colonne\net une autre ligne\n", "a;b;c\nx;y;z\nx;y\nu;v;w\nx;v;z\nu;y;z\n"])
def test_pas_de_fausse_alerte(p, texte):
    source(p, "entrees/documents/x.csv", texte)
    assert suppositions.croisements(p, charger(p, "cadrage")["sources"]) == []


def test_le_libelle_d_un_code_n_est_pas_un_axe(p):
    source(p, "entrees/documents/x.csv", "code;libelle;saison;prix\nV;Vélo;b;1\nV;Vélo;h;2\nE;Élec;h;3\nR;Route;b;4\n")
    x, = suppositions.croisements(p, charger(p, "cadrage")["sources"])
    assert x["axes"] == ["code", "saison"] and x["manquent"] == ["E / b", "R / h"]


# --- une lecture que rien ne demande -----------------------------------------------------------------------------
@pytest.fixture
def nosql(p):
    changer(p, "cadrage", lambda c: (c.update(bases=["mongodb"], type_base="nosql", famille="document")))
    return p


def lecture(p, **k):
    ecrire(p, "exemples", {"preparation": [], "cas": [], "lectures": [{"id": "LEC-001", "phrase": "x", "depuis": "ENT-001", "donnees": ["ATT-001"], **k}]})
    assert controles.schema("exemples", charger(p, "exemples")) == []
    return suppositions.controler(p)


def test_une_lecture_cite_son_passage_ou_s_avoue_supposee(nosql):
    texte = (nosql / "entrees/regles/regles.md").read_text(encoding="utf-8")
    passage = next(l for l in texte.splitlines() if len(l) > 30).strip("-# ")
    assert "rien ne prouve" in lecture(nosql, source="SRC-001")[0]
    assert "introuvable" in lecture(nosql, source="SRC-001", citation="une phrase absente")[0]
    assert lecture(nosql, source="SRC-001", citation=passage) == lecture(nosql, source="Q-001") == lecture(nosql, source="RG-001") == []


def test_une_base_sql_n_est_pas_concernee(p):
    assert lecture(p, source="SRC-001") == []


def test_la_citation_s_ecrit_avec_la_source(nosql):
    enregistrer(nosql, exemples={"lectures": [{"id": "LEC-001", "phrase": "x", "depuis": "ENT-001", "donnees": ["ATT-001"], "source": "SRC-001: un passage"}]})
    l = charger(nosql, "exemples")["lectures"][0]
    assert (l["source"], l["citation"]) == ("SRC-001", "un passage")


# --- avant de valider, et après --------------------------------------------------------------------------------------
def test_aucun_desaccord_releve_se_dit(p):
    assert suppositions.rien_releve(p) == []
    for i in (2, 3):
        source(p, f"entrees/documents/{i}.txt", "texte", f"SRC-00{i}")
    assert "entre les 3 documents" in suppositions.rien_releve(p)[0]


def test_un_modele_valide_est_signale_sans_etre_defait(p):
    """La validation tient : les points s'ajoutent à la fin, et aucun fichier ne change."""
    forme(p, "RG-001")
    avant = {f.name: f.read_bytes() for f in (p / "modele").iterdir()}
    assert any("CTR-090" in x for x in pilote._rappels(p))
    assert {f.name: f.read_bytes() for f in (p / "modele").iterdir()} == avant


def test_lot_refuse_une_question_mal_formee_avec_son_message(p):
    with pytest.raises(ErreurProjet, match="statut"):
        enregistrer(p, questions={"questions": [{"id": "Q-001", "statut": "inconnu"}]})


# --- un lien que personne n'a dit facultatif ---------------------------------------------------------------------
def patte(p, lien, entite, **k):
    changer(p, "mcd", lambda m: next(x for r in m["associations"] if r["id"] == lien for x in r["pattes"] if x["entite"] == entite).update(k))


def cite(texte):
    return {"sources": [{"type": "source", "ref": "SRC-001", "citation": texte}]}


@pytest.mark.parametrize("texte, signale", [
    ("Une location est faite par un seul client", True), ("Un client peut avoir plusieurs locations", True), ("Un client ne peut pas louer deux fois", True),
    ("Un client peut n'avoir aucune location", False), ("Le client est facultatif", False), ("Un modèle sans vélo reste au catalogue", False), ("0 à 5 prêts", False)])
def test_un_minimum_zero_se_prouve(p, texte, signale):
    patte(p, "REL-002", "ENT-001", **cite(texte))
    assert bool(suppositions.controler(p)) is signale


def test_les_minimums_zero_font_une_seule_demande_qu_une_question_ferme(p):
    for lien, e in (("REL-001", "ENT-002"), ("REL-002", "ENT-001")):
        patte(p, lien, e, sources=[{"type": "regle", "ref": "RG-006"}])
    dit, = suppositions.controler(p)
    assert "LIVRE sans POSSEDER (REL-001), ADHERENT sans EMPRUNTER (REL-002)" in dit
    for lien, e in (("REL-001", "ENT-002"), ("REL-002", "ENT-001")):
        patte(p, lien, e, sources=[{"type": "regle", "ref": "RG-006"}, {"type": "question", "ref": "Q-009"}])
    q = {**charger(p, "questions")["questions"][0], "id": "Q-009"}

    def avec(**k):
        changer(p, "questions", lambda x: x.update(questions=[{**q, **k}]))
        return suppositions.controler(p)
    assert avec(sujet="cardinalite", question="Un adhérent existe-t-il avant son premier emprunt ?") == []
    assert avec(sujet="autre", question="Un adhérent sans emprunt reste-t-il au fichier ?") == []
    assert len(avec(sujet="autre", question="Un emprunt peut-il être fait par deux adhérents ?")) == 1


def test_une_regle_ne_prouve_un_lien_facultatif_que_par_ce_qu_elle_cite(p):
    """Le « peut » de l'agent dans son énoncé, ou une question sur autre chose, ne sont pas des preuves."""
    patte(p, "REL-002", "ENT-001", sources=[{"type": "regle", "ref": "RG-006"}])

    def avec(enonce, *sources):
        changer(p, "regles", lambda r: next(x for x in r["regles"] if x["id"] == "RG-006").update(enonce=enonce, sources=list(sources)))
        return len(suppositions.controler(p))
    assert avec("Un adhérent peut emprunter", *cite("Chaque emprunt a un adhérent")["sources"]) == 1
    assert avec("Un adhérent emprunte", *cite("Un adhérent peut emprunter")["sources"]) == 0
    assert avec("Un emprunt a un adhérent", {"type": "question", "ref": "Q-001"}) == 1


# --- « au moins un » ------------------------------------------------------------------------------------------------
def au_moins_un(p, bases, *destination):
    """Un livre a au moins un exemplaire."""
    changer(p, "cadrage", lambda c: c.update(bases=bases))
    patte(p, "REL-001", "ENT-002", min=1, sources=[{"type": "regle", "ref": "RG-006"}])
    changer(p, "regles", lambda r: next(x for x in r["regles"] if x["id"] == "RG-006").update(destination=list(destination), explication="au moins un exemplaire"))
    return [x for x in neutre.non_tenues(p) if "au moins un" in x], [x for x in neutre.construire(p)[0]["hors_base"] if x.startswith("POSSEDER")]


def test_au_moins_un_ne_s_oublie_pas_avec_postgresql(p):
    oublie, hors = au_moins_un(p, ["postgresql"], "cardinalite")
    assert "REL-001 POSSEDER côté LIVRE (RG-006)" in oublie[0] and len(hors) == 1


def test_au_moins_un_tenu_par_un_trigger_ne_se_dit_plus_non_garanti(p):
    assert au_moins_un(p, ["postgresql"], "cardinalite", "trigger") == ([], [])
    assert "RG-006" in [r["id"] for r in neutre.construire(p)[0]["regles"]]


def test_au_moins_un_avec_une_autre_base_le_dit_pour_elle(p):
    oublie, (hors,) = au_moins_un(p, ["postgresql", "sqlserver"], "cardinalite", "trigger")
    assert not oublie and "pas par SQL Server" in hors


@pytest.mark.parametrize("bases, destination", [(["sqlserver"], ("cardinalite",)), (["postgresql"], ("cardinalite", "application"))])
def test_au_moins_un_laisse_a_l_application_se_dit(p, bases, destination):
    oublie, hors = au_moins_un(p, bases, *destination)
    assert not oublie and "n'est pas garanti par la base" in hors[0]


def test_ce_que_la_base_ne_garantit_pas_se_dit_avant_l_accord(p):
    assert "laisse_a_l_application" not in pilote._presenter(p)
    au_moins_un(p, ["sqlserver"], "cardinalite")
    assert neutre.calculer(p) == []
    dit, = pilote._presenter(p)["laisse_a_l_application"]
    assert "minimum de 1 côté livre" in dit.lower()
    assert "### Laissé à l'application" in dossier.texte(p, None)


# --- un prix appliqué ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("question, reponse, refuse", [
    ("Faut-il garder le tarif appliqué à chaque location ?", "Non, le tarif du jour suffit", True), ("Le prix de vente est-il conservé sur la ligne ?", "non", True),
    ("Faut-il garder le tarif appliqué à chaque location ?", "Oui, sur la location", False), ("Un client peut-il avoir deux tarifs ?", "Non", False),
    ("Faut-il garder l'ancienne adresse ?", "Non", False)])
def test_ne_pas_conseiller_de_perdre_un_prix(question, reponse, refuse):
    q = {"id": "Q-009", "sujet": "historisation", "question": question, "reponse": reponse, "raison": "x", "statut": "hypothese", "bloquante": False}
    assert any("figee" in x for x in hypotheses.refus([q])) is refuse
    assert hypotheses.refus([{**q, "statut": "repondue"}]) == []        # l'utilisateur, lui, peut dire non
