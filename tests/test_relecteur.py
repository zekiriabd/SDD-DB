"""Le sens : ce que le moteur compare lui-même au texte, ce qu'il confie à un relecteur neuf, et ce qu'il refuse de croire du relecteur."""
import json
import re
import shutil
from pathlib import Path

import pytest

from moteur import alertes, dependances, dossier, hypotheses, legacy, livraison, lot, neutre, projet as pilote, relecture, sens, traduction
from moteur.commun import ErreurProjet, charger

CITATION = "Un adhérent emprunte un exemplaire à une date"


@pytest.fixture
def p(tmp_path):
    p = tmp_path / "projets" / "exemple"
    shutil.copytree(Path(__file__).parent / "donnees" / "exemple", p)
    for d in ("scripts", "sortie"):
        (p / d).mkdir()
    changer(p, "cadrage", lambda c: c.pop("exigence"))      # le cas normal : la relecture est due
    return p


def ecrire(p, nom, contenu):
    (p / "modele" / f"{nom}.json").write_text(json.dumps(contenu, ensure_ascii=False), encoding="utf-8")


def changer(p, nom, f):
    x = charger(p, nom)
    f(x)
    ecrire(p, nom, x)


def lien(m, i):
    return next(r for r in m["associations"] if r["id"] == i)


def remarque(**k):
    return {"element": "REL-002", "defaut": "un emprunt sans adhérent", "source": "SRC-001", "citation": CITATION, "proposition": "minimum 1", **k}


def rendre(p, *l):
    ecrire(p, relecture.FICHIER, {"remarques": list(l)})


def enregistrer(p, **contenu):
    ecrire(p, "lot", contenu)
    return lot.enregistrer(p)


# --- une quantité écrite noir sur blanc ------------------------------------------------------------------
def dire(p, i, n, phrase, **patte):
    def f(m):
        r = lien(m, i)
        r["sources"] = [{"type": "source", "ref": "SRC-001", "citation": phrase}]
        r["pattes"][n] |= patte
    changer(p, "mcd", f)
    return sens.Lecteur(p).cardinalites()


def test_le_modele_juste_ne_declenche_rien(p):
    assert sens.controler(p) == []


@pytest.mark.parametrize("phrase,patte,attendu", [
    ("Un emprunt est fait par un seul adhérent.", {"max": "n"}, "un seul"),
    ("Un emprunt réunit plusieurs adhérents.", {"max": "1"}, "plusieurs"),
    ("Un emprunt est fait par au moins un adhérent.", {"min": 0}, "au moins un")])
def test_une_quantite_ecrite_contredit_le_modele(p, phrase, patte, attendu):
    pb, = dire(p, "REL-002", 1, phrase, **patte)
    assert pb.startswith("LECTURE:REL-002:ENT-004") and f"le texte cité dit {attendu}" in pb


@pytest.mark.parametrize("phrase", ["Un adhérent a un seul emprunt en cours.", "Un adhérent a un seul emprunt par jour.", "Un emprunt est noté une seule fois."])
def test_une_limite_du_moment_ne_contredit_rien(p, phrase):
    assert dire(p, "REL-002", 0, phrase, max="n") == []


def test_la_question_ferme_la_contradiction(p):
    dire(p, "REL-002", 1, "Un emprunt est fait par un seul adhérent.", max="n")
    changer(p, "questions", lambda q: q["questions"].append({**q["questions"][0], "id": "Q-090", "statut": "repondue", "alerte": "LECTURE:REL-002:ENT-004"}))
    assert sens.Lecteur(p).cardinalites() == []


def test_une_preuve_qui_parle_d_autre_chose(p):
    changer(p, "mcd", lambda m: lien(m, "REL-002")["pattes"][1].update(sources=[{"type": "source", "ref": "SRC-001", "citation": "Un livre a un ISBN, un titre et un auteur"}]))
    pb, = sens.Lecteur(p).preuves()
    assert pb.startswith("REL-002") and "ne parle ni de l'un ni de l'autre" in pb
    assert any("ne parle ni" in x for x in pilote._alertes(p))


def test_une_donnee_rangee_loin_de_son_objet(p):
    def f(m):
        m["entites"][1]["attributs"].remove("ATT-005")
        m["entites"][2]["attributs"].append("ATT-005")
    changer(p, "mcd", f)
    pb, = sens.Lecteur(p).places()
    assert pb.startswith("ATT-005 (titre)") and "EXEMPLAIRE" in pb


def test_une_donnee_sans_dependance_bloque_la_presentation(p):
    def f(d):
        for x in d["dependances"]:
            if "ATT-005" in x["determine"]:
                x["determine"].remove("ATT-005")
    changer(p, "dictionnaire", f)
    assert dependances.orphelines(charger(p, "dictionnaire"), charger(p, "mcd"))
    assert any(x.startswith("ATT-005") for x in pilote._alertes(p))


# --- ce que l'agent a décidé tout seul ---------------------------------------------------------------------
def test_les_choix_de_l_agent_se_disent(p):
    assert sens.choix_discrets(p) == []
    changer(p, "regles", lambda r: r["regles"][4].update(compris="Cinq emprunts par an au plus."))
    changer(p, "questions", lambda q: q["questions"].append({**q["questions"][0], "id": "Q-091", "origine": "utilisateur", "statut": "repondue", "question": "Amendes ?", "reponse": "Non"}))
    a, b = sens.choix_discrets(p)
    assert a.startswith("RG-005 comprise ainsi") and b == "noté comme dit par vous, sans question posée : Amendes ? → Non"


def test_un_document_invoque_est_cite(p):
    q = {"id": "Q-092", "statut": "hypothese", "question": "Archiver ?", "reponse": "Oui", "sources": [], "raison": "Le règlement est clair."}
    assert not any("sources" in x for x in hypotheses.refus([q]))
    assert any("s'appuie sur un document" in x for x in hypotheses.refus([{**q, "raison": "Le document précise que tout se garde."}]))


# --- ce que le moteur donne au relecteur -----------------------------------------------------------------
def test_un_passage_que_rien_ne_reprend_est_donne_au_relecteur(p):
    f = p / "entrees" / "regles" / "regles.md"
    f.write_text(f.read_text(encoding="utf-8") + "- Un adhérent radié perd ses réservations en attente.\n", encoding="utf-8")
    x = relecture.a_fournir(p)
    assert "SRC-001 « Un adhérent radié perd ses réservations en attente. »" in x["passages_que_rien_ne_reprend"]
    assert not any("même adresse mail" in y for y in x["passages_que_rien_ne_reprend"]), "une phrase reprise par une règle n'est pas à relire"
    assert x["modele_en_phrases"] and len(x["regles"]) == 6


# --- quand la relecture se fait --------------------------------------------------------------------------
def test_la_relecture_passe_avant_les_questions_une_seule_fois(p):
    e = pilote.statut(p)
    assert (e["etape"], e["type"]) == ("relire", "agent") and "relecture.md" in e["message"]
    rendre(p)
    assert pilote.statut(p)["etape"] == "decider"


@pytest.mark.parametrize("exigence,validee,due", [("rapide", False, False), ("normale", False, True), ("normale", True, False), ("forte", True, True)])
def test_exigence(p, exigence, validee, due):
    changer(p, "cadrage", lambda c: c.update(exigence=exigence))
    if validee:
        (p / "versions").mkdir()
        (p / "versions" / "0001.json").write_text("{}", encoding="utf-8")
    assert relecture.due(p) is due


def test_un_ancien_parcours_n_en_recoit_pas(p):
    changer(p, "cadrage", lambda c: c.pop("parcours"))
    assert not relecture.due(p)


# --- ce que le moteur croit du relecteur -------------------------------------------------------------------
@pytest.mark.parametrize("contenu", ["pas du json", "[]", '{"remarques": {}}', '{"remarques": ["x"]}', '{"remarques": [{"element": "REL-002"}]}'])
def test_un_fichier_mal_forme_revient_au_relecteur(p, contenu):
    (p / "modele" / f"{relecture.FICHIER}.json").write_text(contenu, encoding="utf-8")
    e = pilote.statut(p)
    assert (e["etape"], e["type"]) == ("relire", "agent") and e["problemes"]


def test_une_citation_inventee_ne_passe_pas(p):
    rendre(p, remarque(citation="Un adhérent paie une caution"), remarque(source="SRC-099"), remarque(id="n'importe quoi"))
    e = pilote.statut(p)
    assert [r["id"] for r in e["remarques"]] == ["R-3"] and e["type"] == "skill"


def test_chaque_remarque_recoit_une_suite(p):
    rendre(p, remarque(), remarque(defaut="doublon"))
    for suite, attendu in (({"id": "R-9", "suite": "corrigee"}, "remarques connues"), ({"id": "R-1", "suite": "ok"}, "`suite` vaut"),
                           ({"id": "R-1", "suite": "ecartee"}, "sans `raison`"), ({"id": "R-1", "suite": "corrigee"}, "ne change rien au modèle")):
        with pytest.raises(ErreurProjet, match=re.escape(attendu)):
            enregistrer(p, relecture=[suite])
    enregistrer(p, relecture=[{"id": "R-1", "suite": "ecartee", "raison": "Le minimum est déjà 1."}])
    assert [r["id"] for r in pilote.statut(p)["remarques"]] == ["R-2"]
    regle = charger(p, "regles")["regles"][0]
    enregistrer(p, relecture=[{"id": "R-2", "suite": "corrigee"}], regles={"regles": [regle]})
    assert pilote.statut(p)["etape"] == "decider"
    assert relecture.ecartees(p) == ["remarque du relecteur écartée : REL-002, un emprunt sans adhérent (raison : Le minimum est déjà 1.)"]
    assert relecture.ecartees(p)[0] in pilote._presenter(p)["avertissements"]


# --- le tableau déjà montré --------------------------------------------------------------------------------
def test_corriger_une_ligne_ne_refait_pas_valider_les_autres(p):
    """Trois détails vont droit au tableau. En corriger un ne change pas l'accord des deux autres."""
    def f(q):
        q["questions"] = [{**{k: v for k, v in q["questions"][0].items() if k not in ("change", "choix")}, "id": f"Q-00{n}", "sujet": "synonymes", "question": f"Gardez-vous le point {n} ?"} for n in (1, 2, 3)]
    changer(p, "questions", f)
    avant = hypotheses.etape(p)
    assert len(avant["tableau"]) == 3
    une, deux, _ = (x["id"] for x in avant["tableau"])
    enregistrer(p, questions={"questions": [{"id": une, "statut": "repondue", "reponse": "Autre chose", "auteur": "Awa", "date": "2027-01-01"}]})
    apres = hypotheses.etape(p)
    assert len(apres["tableau"]) == 2 and apres["accord"] == avant["accord"] and "deja_montre" in apres
    changer(p, "questions", lambda q: next(x for x in q["questions"] if x["id"] == deux).update(reponse="Changée en silence"))
    neuf = hypotheses.etape(p)
    assert neuf["accord"] != avant["accord"] and "deja_montre" not in neuf, "une ligne changée par l'agent se remontre"


# --- une base existante reprise à moitié -------------------------------------------------------------------
def test_une_colonne_de_l_existant_ne_disparait_pas_sans_bruit(p):
    f = p / "entrees" / "bases-legacy" / "vieux.sql"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("CREATE TABLE livre (livre_id INT PRIMARY KEY, titre VARCHAR(80), retour_prevu DATE, code_rayon VARCHAR(10));", encoding="utf-8")
    changer(p, "cadrage", lambda c: c["sources"].append({"id": "SRC-009", "chemin": "entrees/bases-legacy/vieux.sql", "nature": "base-legacy", "sha256": "0" * 64}))
    changer(p, "dictionnaire", lambda d: d["concepts"][1]["sources"].append({"type": "source", "ref": "SRC-009", "citation": "CREATE TABLE livre (livre_id"}))
    pb, = legacy.tables_oubliees(p)
    assert "code_rayon" in pb and "titre" not in pb and "retour_prevu" not in pb and "livre_id," not in pb
    changer(p, "dictionnaire", lambda d: d["ignores"].append({"source": "SRC-009", "element": "livre.code_rayon", "raison": "Les rayons ont disparu"}))
    assert legacy.tables_oubliees(p) == []


# --- le script livré ---------------------------------------------------------------------------------------
def test_un_nombre_ne_se_cache_pas_dans_un_autre():
    assert livraison._cite("8", "if n >= 8 then") and not livraison._cite("8", "if n >= 80 then") and not livraison._cite("8", "n > 1.8")
    assert not livraison._cite("8", "if n > 80 then raise 'pas plus de 8 vélos, c''est la règle'"), "le message ne contrôle rien"
    assert livraison._cite("8", "code = '8'") and livraison._cite("Rendu", "'rendu'")


def test_un_seuil_change_dans_un_trigger_se_voit(p):
    changer(p, "questions", lambda q: [x.update(statut="repondue") for x in q["questions"]])
    mpd = traduction.plan(p, "postgresql")
    sql = traduction.ecrire(mpd, "postgresql")["postgresql.sql"]
    doutes = []
    assert livraison.comparer_sql(mpd, sql, "postgresql", doutes) == []
    nom = next(x["nom"] for t in mpd["tables"] for x in t.get("maximums", []))
    faux = re.sub(r"(?<![\w.])5(?![\w.])", "50", sql)
    assert faux != sql and any(nom in x and "ne parle pas de 5" in x for x in livraison.comparer_sql(mpd, faux, "postgresql"))


def test_une_vue_lit_les_tables_de_sa_formule():
    mpd = {"tables": [{"nom": "contrat"}, {"nom": "velo"}, {"nom": "velo_loue"}, {"nom": "degat"}], "vues": [{"nom": "v_contrat", "table": "contrat", "colonnes": [{"nom": "total", "formule": "prix des vélos plus dégâts"}]}]}
    pb, = livraison._formules_incompletes(mpd, {"v_contrat": "select l.prix as total from contrat c join velo_loue l on true"}, set())
    assert "se calcule avec degat" in pb
    assert livraison._formules_incompletes(mpd, {"v_contrat": "select l.prix + d.cout as total from velo_loue l join degat d on true"}, set()) == [], "`velo_loue` porte le prix des vélos"


# --- divers --------------------------------------------------------------------------------------------------
def test_deux_liens_qui_portent_un_role_ne_posent_pas_de_question():
    def m(**role):
        ents = [{"id": f"ENT-00{i}", "nom": n, "identifiant": {"nature": "metier", "attributs": [f"ATT-00{i}"]}, "attributs": [f"ATT-00{i}"]} for i, n in ((1, "CONTRAT"), (2, "POINT"))]
        rels = [{"id": f"REL-00{i}", "nom": n, "attributs": [], "pattes": [{"entite": "ENT-001", "min": 1, "max": "1"}, {"entite": "ENT-002", "min": 0, "max": "n", **({"role": n} if role else {})}]}
                for i, n in ((1, "départ"), (2, "retour"))]
        dico = {"donnees": [{"id": f"ATT-00{i}", "nom": f"code {i}", "type": "texte", "calculee": False, "figee": False, "concept": "CPT-001"} for i in (1, 2)]}
        return [x for x in alertes.alertes({"entites": ents, "associations": rels, "contraintes": []}, dico) if x.startswith("CHEMINS")]
    assert m() and not m(role=True)


def test_le_dossier_nomme_la_base_choisie(p):
    assert "PostgreSQL" in dossier.texte(p, None) and "choisie au départ" in dossier.texte(p, None)


def test_une_regle_sans_contrainte_reste_confiee_au_script(p):
    """Une règle « check » que l'agent n'a pas écrite en contrainte n'est pas perdue : le script doit la tenir, ou dire qu'il ne la garantit pas."""
    changer(p, "mcd", lambda m: m.update(contraintes=[c for c in m["contraintes"] if "RG-003" not in c["justifie_par"]]))
    assert neutre.calculer(p) == []
    mpd = traduction.plan(p, "postgresql")
    assert [r["id"] for r in mpd["regles"]] == ["RG-003"]
    sql = traduction.ecrire(mpd, "postgresql")["postgresql.sql"]
    muet = "\n".join(l for l in sql.splitlines() if "RG-003" not in l)
    assert any("RG-003" in x for x in livraison.comparer_sql(mpd, muet, "postgresql"))
