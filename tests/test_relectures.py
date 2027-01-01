"""Trois relectures isolées : chacune couvre ce qui existe, et ne se contourne pas."""
import copy
import json

import pytest

from moteur import coherence, commun, projet as pilote, relectures
from test_parcours import DICO, EXEMPLES, MCD, METIER, SRC, approuver, cadrer, ecrire, extraire, p, poser_mcd, question  # noqa: F401


def etape(p):  # noqa: F811
    return pilote.statut(p)["etape"]


def remarque(i, phase, **k):
    return {"id": f"REM-{i:03}", "phase": phase, "nature": "oubli", "element": "e", "constat": "c", "source": None, **k}


def noter(p, *remarques):  # noqa: F811
    """Écrit relecture.json sans sceller ni compte rendu."""
    c = (commun.charger(p, "relecture") or {}).get("comptes_rendus", [])
    (p / "modele" / "relecture.json").write_text(json.dumps({"remarques": list(remarques), "comptes_rendus": c}), encoding="utf-8")


def relire(p, phase, *remarques, relus=None):  # noqa: F811
    """Tient lieu du relecteur : ses remarques, puis ce qu'il a lu."""
    x = commun.charger(p, "relecture") or {"remarques": []}
    ids = {s["chemin"]: s["id"] for s in commun.charger(p, "cadrage")["sources"]}
    lus = [ids.get(i, i) for i in relectures.vu(p, phase)] if relus is None else relus
    (p / "modele" / "relecture.json").write_text(json.dumps({
        "remarques": x["remarques"] + list(remarques), "comptes_rendus": x.get("comptes_rendus", []) + [{"phase": phase, "relus": lus}]}),
        encoding="utf-8")


@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    cadrer(p), extraire(p)
    return p


def sceller():
    return pilote.main(["sceller", "livres"])


def test_les_trois_relectures_dans_l_ordre(pret):
    assert etape(pret) == "relire" and sceller() == 1, "rien à sceller tant que relecture.json manque"
    noter(pret)
    assert etape(pret) == "relire" and sceller() == 1, "un fichier vide ne prouve pas que le relecteur est passé"
    relire(pret, "extraction")
    assert sceller() == 0 and etape(pret) == "relire-reponses" and sceller() == 1
    relire(pret, "reponses", relus=["Q-001"])
    assert sceller() == 1, "tout n'a pas été relu"
    relire(pret, "reponses")
    assert sceller() == 0
    assert etape(pret) == "valider-dictionnaire" and sceller() == 1
    ecrire_approbations(pret)
    poser_mcd(pret)
    assert etape(pret) == "relire-modele" and sceller() == 1
    relire(pret, "modele")
    assert sceller() == 0 and etape(pret) == "valider-mcd"


def ecrire_approbations(p):  # noqa: F811
    ecrire(p, "approbations", {k: {"sha256": v} for k, v in commun.empreintes(p).items()})


def test_reponse_changee_se_relit(pret):
    ecrire(pret, "relecture", {"remarques": []}), relectures.sceller(pret, "reponses")
    assert etape(pret) == "valider-dictionnaire"
    ecrire(pret, "questions", {"questions": [{**METIER[0], "reponse": "non"}, *METIER[1:], question(40, "metier", "autre")]})
    s = pilote.statut(pret)
    assert s["etape"] == "relire-reponses" and "Q-001, Q-040" in s["problemes"][0] and "Q-002" not in s["problemes"][0]


SUITE = {"suite": {"action": "corrige", "explication": "fait"}}


@pytest.mark.parametrize("phase, traiter, apres", [("reponses", "questionner-metier", "valider-dictionnaire"),
                                                   ("modele", "suivre-relecture", "questionner-technique")])
def test_une_remarque_se_scelle_puis_se_traite(pret, phase, traiter, apres):
    ecrire(pret, "relecture", {"remarques": []})
    if phase == "modele":
        relectures.sceller(pret, "reponses"), ecrire_approbations(pret), poser_mcd(pret)
    relire(pret, phase, remarque(1, phase, nature="contradiction"))
    assert etape(pret) == f"relire-{'reponses' if phase == 'reponses' else 'modele'}" and sceller() == 0, "jamais traitée avant le sceau"
    assert etape(pret) == traiter
    noter(pret)
    assert etape(pret) == "retablir-relecture", "une contradiction ne disparaît pas"
    noter(pret, remarque(1, phase, nature="contradiction", suite={"action": "question", "question": "Q-040"}))
    ecrire(pret, "questions", {"questions": [*METIER, question(40, "metier", "contradiction", bloquante=True)]})
    if phase == "modele":
        relectures.sceller(pret, "reponses"), ecrire_approbations(pret)
    else:
        relire(pret, phase), sceller()
    assert etape(pret) == apres


def test_modele_relu_si_sa_structure_change(pret):
    ecrire(pret, "relecture", {"remarques": []}), ecrire_approbations(pret), poser_mcd(pret)
    relectures.sceller(pret, "modele")
    assert etape(pret) == "valider-mcd"
    m = copy.deepcopy(MCD)
    m["associations"][0]["phrases"] = ["autre", "phrase"]
    poser_mcd(pret, m)
    assert etape(pret) == "valider-mcd", "une reformulation ne relance pas la relecture"
    m["contraintes"][0]["min"] = 2
    poser_mcd(pret, m)
    s = pilote.statut(pret)
    assert s["etape"] == "relire-modele" and "CTR-001" in s["problemes"][0] and "ENT-001" not in s["problemes"][0]


def test_preuve_ou_cas_change_se_relit(pret):
    ecrire(pret, "relecture", {"remarques": []}), ecrire_approbations(pret), poser_mcd(pret), relectures.sceller(pret, "modele")
    m = copy.deepcopy(MCD)
    m["associations"][0]["pattes"][0]["sources"] = [{"type": "regle", "ref": "RG-001"}]
    poser_mcd(pret, m)
    assert etape(pret) == "relire-modele"
    poser_mcd(pret)
    x = commun.charger(pret, "exemples")
    x["cas"][0]["phrase"], x["cas"][0]["etapes"][0]["valeurs"]["ATT-003"] = "Un livre de 11 pages passe", 11
    ecrire(pret, "exemples", x)
    assert "CAS-001" in pilote.statut(pret)["problemes"][0]


@pytest.mark.parametrize("apres", [[], [remarque(1, "extraction", constat="adouci")]])
def test_remarque_retiree_ou_adoucie(pret, apres):
    ecrire(pret, "relecture", {"remarques": [remarque(1, "extraction")]})
    noter(pret, *apres)
    s = pilote.statut(pret)
    assert s["etape"] == "retablir-relecture" and "REM-001" in s["problemes"][0] and sceller() == 1


def test_source_modifiee_reprise_relue_et_revalidee(pret):
    ecrire(pret, "relecture", {"remarques": []}), approuver(pret), poser_mcd(pret), approuver(pret)
    assert etape(pret) == "questionner-technique"
    f = pret / "entrees" / "regles" / "r.md"
    f.write_text(f.read_text(encoding="utf-8") + " Un livre peut être retiré.", encoding="utf-8")
    assert etape(pret) == "cadrer"
    cadrer(pret)                                    # l'empreinte est rafraîchie, rien d'autre
    s = pilote.statut(pret)
    assert s["etape"] == "reprendre-source" and "ATT-001" in s["problemes"][0] and "ENT-001" in s["problemes"][0]
    assert "LIE-001" in s["problemes"][0] and "REL-001" in s["problemes"][0]
    assert sceller() == 1, "rien n'a été relu"
    relire(pret, "extraction")
    assert sceller() == 0 and etape(pret) == "valider-dictionnaire"
    assert "dictionnaire" in commun.a_approuver(pret), "l'utilisateur valide de nouveau"


def test_remarque_d_une_autre_phase_refusee(pret):
    noter(pret, remarque(1, "modele"))
    assert etape(pret) == "relire" and sceller() == 1


# --- défauts trouvés par un projet réel de 71 questions -------------------------------------------------
@pytest.fixture
def relu(pret):
    """Extraction et réponses relues, dictionnaire à valider."""
    ecrire(pret, "relecture", {"remarques": []}), relectures.sceller(pret, "reponses")
    assert etape(pret) == "valider-dictionnaire"
    return pret


def changer(p, nom, liste, i, **k):  # noqa: F811
    x = commun.charger(p, nom)
    x[liste] = [{**e, **k} if e["id"] == i else e for e in x[liste]]
    ecrire(p, nom, x)


@pytest.mark.parametrize("nom, liste, i, k", [
    ("questions", "questions", "Q-001", {"raison": "autre raison"}), ("questions", "questions", "Q-001", {"sans_effet": "autre"}),
    ("regles", "regles", "RG-001", {"compris": "Un livre a deux auteurs"}), ("dictionnaire", "donnees", "ATT-003", {"obligatoire": False}),
    ("dictionnaire", "concepts", "CPT-001", {"definition": "autre"}), ("dictionnaire", "liens", "LIE-001", {"cotes": DICO["liens"][0]["cotes"][::-1]}),
    ("dictionnaire", "dependances", "DEP-001", {"determine": ["ATT-001"]})])
def test_tout_ce_qui_change_apres_la_relecture_se_relit(relu, nom, liste, i, k):
    ecrire(relu, "dictionnaire", {**DICO, "dependances": [{"id": "DEP-001", "determinant": ["ATT-002"], "determine": ["ATT-003"], "sources": SRC}]})
    relectures.sceller(relu, "reponses")
    changer(relu, nom, liste, i, **k)
    assert "relecture-ajout.json" in relectures.compte_rendu(relu, "reponses", {"remarques": []}), "le message nomme le fichier du relecteur"
    s = pilote.statut(relu)
    assert s["etape"] == "relire-reponses" and s["problemes"] == [f"à relire : {i}"] and "tant que « sceller »" in s["message"]
    relire(relu, "reponses", relus=["Q-002"])
    assert sceller() == 1, "le compte rendu doit citer ce qui a changé"
    relire(relu, "reponses", relus=[i])
    assert sceller() == 0 and etape(relu) == "valider-dictionnaire"


def test_donnee_retiree_se_signale_et_destination_ne_relance_rien(relu):
    changer(relu, "regles", "regles", "RG-001", destination=["check"], explication="x")
    assert etape(relu) == "valider-dictionnaire", "la destination se relit avec le modèle"
    d = commun.charger(relu, "dictionnaire")
    ecrire(relu, "dictionnaire", {**d, "donnees": d["donnees"][:2]})
    assert pilote.statut(relu)["problemes"] == ["à relire : aucun élément ; retirés depuis, à vérifier : ATT-003"]
    relire(relu, "reponses", relus=[])
    assert sceller() == 0 and etape(relu) == "valider-dictionnaire"


def test_ancien_sceau_ne_redemande_rien(relu):
    """Un sceau écrit par la version d'avant : seules les réponses, sous leur ancienne forme."""
    s = commun.charger(relu, "sceaux")
    del s["formes"], s["connus"]
    s["vu"]["reponses"] = {q["id"]: commun.empreinte([q["question"], q["statut"], q.get("reponse"), q.get("justification")]) for q in METIER}
    ecrire(relu, "sceaux", s)
    assert etape(relu) == "valider-dictionnaire" and relectures.changes(relu, "reponses") == []
    changer(relu, "questions", "questions", "Q-001", reponse="non")
    assert pilote.statut(relu)["problemes"] == ["à relire : Q-001"]
    relire(relu, "reponses", relus=["Q-001"])
    assert sceller() == 0
    changer(relu, "regles", "regles", "RG-001", compris="autre")
    assert pilote.statut(relu)["problemes"] == ["à relire : RG-001"], "le nouveau sceau couvre tout"


def test_ajouts_du_relecteur_numerotes_sans_rien_reecrire(relu):
    noter(relu, remarque(4, "extraction", **SUITE)), relectures.sceller(relu, "extraction")
    changer(relu, "questions", "questions", "Q-001", reponse="non")
    neuve = {k: v for k, v in remarque(0, "x", gravite="bloquant").items() if k not in ("id", "phase")}
    f = relu / "modele" / "relecture-ajout.json"
    ecrire(relu, "relecture-ajout", {"phase": "reponses", "remarques": [{**neuve, "id": "REM-001"}], "relus": ["Q-001"]})
    assert sceller() == 1 and f.exists(), "le numéro est donné par le script"
    ecrire(relu, "relecture-ajout", {"phase": "reponses", "remarques": [neuve, neuve], "relus": ["Q-001"]})
    assert sceller() == 0 and not f.exists()
    r = commun.charger(relu, "relecture")
    assert r["remarques"] == [remarque(4, "extraction", **SUITE), {**neuve, "id": "REM-005", "phase": "reponses"}, {**neuve, "id": "REM-006", "phase": "reponses"}]
    assert r["comptes_rendus"][-1] == {"phase": "reponses", "relus": ["Q-001"]}
    assert pilote.statut(relu)["problemes"][0] == "REM-005 : remarque du relecteur sans suite (oubli, e, bloquant)"


def test_premiere_relecture_par_ajout_seul(pret):
    ecrire(pret, "relecture-ajout", {"phase": "extraction", "remarques": [], "relus": ["SRC-001"]})
    assert sceller() == 0 and etape(pret) == "relire-reponses"
    assert "première relecture : tout" in pilote.statut(pret)["problemes"][0]


def test_gravite_facultative_et_controlee():
    r = {"nature": "oubli", "element": "e", "constat": "c", "source": None}
    from moteur import controles
    for g, ok in (("bloquant", True), ("a_preciser", True), ("grave", False)):
        assert (controles.schema("relecture", {"remarques": [{**r, "id": "REM-001", "gravite": g}]}) == []) is ok


def test_gravite_dans_le_statut(relu):
    noter(relu, remarque(1, "reponses", gravite="a_preciser"), remarque(2, "reponses"), remarque(3, "reponses", gravite="bloquant"))
    relectures.sceller(relu, "reponses")
    assert [(x[:7], x.rsplit("(")[1]) for x in pilote.statut(relu)["problemes"]] == [
        ("REM-003", "oubli, e, bloquant)"), ("REM-001", "oubli, e, à préciser)"), ("REM-002", "oubli, e)")]


@pytest.mark.parametrize("posees, attendu", [("Q-001", None), (["Q-001", "Q-002"], None), (["Q-001", "Q-098", "Q-099"], "question inconnue Q-098, Q-099"),
                                             ([], "relecture.json")])
def test_suite_en_plusieurs_questions(relu, posees, attendu):
    from moteur import dossier
    noter(relu, remarque(1, "extraction", suite={"action": "question", "question": posees})), relectures.sceller(relu, "extraction") if posees else None
    s = pilote.statut(relu)
    assert (attendu in s["problemes"][0]) if attendu else s["etape"] == "valider-dictionnaire", s
    if attendu is None:
        ligne = next(x for x in dossier.texte(relu, None).splitlines() if "question posée" in x)
        assert all(q in ligne for q in ([posees] if isinstance(posees, str) else posees))


def test_une_contradiction_garde_une_question_de_ce_sujet(relu):
    ecrire(relu, "questions", {"questions": [*METIER, question(40, "metier", "contradiction", bloquante=True)]})
    for posees, ok in ((["Q-001", "Q-002"], False), (["Q-001", "Q-040"], True)):
        x = {"remarques": [remarque(1, "reponses", nature="contradiction", suite={"action": "question", "question": posees})]}
        (relu / "modele" / "relecture.json").write_text(json.dumps(x), encoding="utf-8")
        assert (coherence.relecture_traitee(relu) == []) is ok


def test_element_abandonne_garde_sa_trace(relu):
    d = commun.charger(relu, "dictionnaire")
    changer(relu, "questions", "questions", "Q-001", concerne=["CPT-001", "CPT-002", "ATT-003"])
    ecrire(relu, "dictionnaire", {**d, "donnees": d["donnees"][:2]})
    assert "concerne un élément inconnu ATT-003 ; s'il a été abandonné" in pilote.statut(relu)["problemes"][0]
    for i, attendu in (("ATT-003", None), ("ATT-002", "toujours présent"), ("ATT-099", "ajoute-le à la `raison`")):
        changer(relu, "questions", "questions", "Q-001", concerne=["CPT-001", "CPT-002"], concernait=[{"id": i, "raison": "abandonné"}])
        s = pilote.statut(relu)
        assert (attendu in s["problemes"][0]) if attendu else s["etape"] == "relire-reponses", s
    from moteur import dossier
    changer(relu, "questions", "questions", "Q-001", concernait=[{"id": "ATT-003", "raison": "plus utile"}])
    assert "portait aussi sur ATT-003, abandonné : plus utile" in dossier.texte(relu, None)


def test_element_abandonne_reconnu_dans_un_ancien_projet(relu):
    """Sans la liste du sceau, l'ancienne validation prouve que l'élément a existé."""
    ecrire(relu, "approbations", {k: {"sha256": commun.empreinte(v), "contenu": v} for k, v in commun.contenus(relu).items()})
    s = commun.charger(relu, "sceaux")
    del s["connus"]
    s["vu"]["reponses"] = {k: v for k, v in s["vu"]["reponses"].items() if k.startswith("Q-")}
    ecrire(relu, "sceaux", {**s, "remarques": [remarque(1, "extraction", element="il manque ATT-099")]})
    assert "ATT-003" in relectures.ayant_existe(relu) and "ATT-099" not in relectures.ayant_existe(relu), "une remarque ne prouve rien"
    (relu / "versions").mkdir(), (relu / "modele" / "approbations.json").rename(relu / "versions" / "0001.json")
    assert "ATT-003" in relectures.ayant_existe(relu), "une version archivée le prouve aussi"
    (relu / "versions" / "0001.json").unlink()
    assert "ATT-003" not in relectures.ayant_existe(relu)
    d = commun.charger(relu, "dictionnaire")
    ecrire(relu, "relecture", {"remarques": [remarque(1, "extraction", element="il manque ATT-099", **SUITE)]})
    ecrire(relu, "sceaux", {**commun.charger(relu, "sceaux"), "connus": []})
    changer(relu, "questions", "questions", "Q-001", concerne=["CPT-001", "CPT-002", "ATT-003"]), ecrire(relu, "dictionnaire", {**d, "donnees": d["donnees"][:2]})
    (pb,) = pilote.statut(relu)["problemes"]
    assert "ajoute-le à la `raison`" in pb and "concernait" not in pb, "sans trace, le message ne mène pas à un refus"
    ecrire(relu, "sceaux", {**commun.charger(relu, "sceaux"), "connus": ["ATT-003"]})
    assert "déplace-le dans `concernait`" in pilote.statut(relu)["problemes"][0], "la liste du sceau suffit"


def test_statut_court_pendant_les_questions_metier(pret, capsys):
    ouverte = {"statut": "ouverte", "bloquante": True}
    qs = [question(100 + n, "metier", s, **ouverte) for n, s in enumerate(["cardinalite", "contradiction"] * 6)]
    ecrire(pret, "questions", {"questions": [*METIER, *qs, question(200, "metier", "autre", statut="ouverte")]})
    ecrire(pret, "relecture", {"remarques": [remarque(n, "extraction") for n in range(1, 8)]})
    assert len(pilote.statut(pret)["problemes"]) == 19, "le détail reste complet pour le contrôle"
    capsys.readouterr(), pilote.main(["statut", "livres"])
    s = json.loads(capsys.readouterr().out)
    assert s["prochain_lot"]["sujet"] == "contradiction" and [x[:5] for x in s["prochain_lot"]["questions"]] == ["Q-101"], "toujours seule"
    assert s["reste"] == {"a_poser": 11, "non_bloquantes": 1} and len(s["problemes"]) == 5 and "encore 3" in s["problemes"][-1]
    assert "questions_bloquantes" not in s and "questions_en_attente" not in s
    pilote.main(["controler", "livres"])
    assert len(json.loads(capsys.readouterr().out)["problemes"]) == 19
    qs = [question(100 + n, "metier", s, **ouverte) for n, s in enumerate(["cardinalite", "calcul"] * 3)]
    ecrire(pret, "questions", {"questions": [*METIER, *qs]})
    pilote.main(["statut", "livres"])
    lot = json.loads(capsys.readouterr().out)["prochain_lot"]
    assert lot["sujet"] == "cardinalite" and [x[:5] for x in lot["questions"]] == ["Q-100", "Q-102", "Q-104"], "un seul sujet"
    ecrire(pret, "questions", {"questions": [*METIER, *(question(100 + n, "metier", "calcul", change="historique", **ouverte) for n in range(5))]})
    pilote.main(["statut", "livres"])
    assert len(json.loads(capsys.readouterr().out)["prochain_lot"]["questions"]) == 4, "quatre au plus"
    ecrire(pret, "questions", {"questions": [*METIER, question(99, "metier", "cardinalite", **ouverte), *(question(100 + n, "metier", "calcul", statut="ouverte") for n in range(5))]})
    pilote.main(["statut", "livres"])
    s = json.loads(capsys.readouterr().out)
    assert len(s["prochain_lot"]["questions"]) == 1 and len(s["a_passer_en_hypothese"]) == 5, "un détail ne se demande pas un par un"


def test_controler_montre_le_modele_pendant_la_relecture(relu, capsys):
    ecrire_approbations(relu), poser_mcd(relu)
    m = copy.deepcopy(MCD)
    m["entites"][1]["attributs"].remove("ATT-003")
    ecrire(relu, "mcd", m)
    ecrire(relu, "questions", {"questions": [*METIER, question(40, "metier", "autre")]})
    for bon in (False, True):
        ecrire(relu, "mcd", MCD if bon else m)
        capsys.readouterr(), pilote.main(["controler", "livres"])
        s = json.loads(capsys.readouterr().out)
        assert s["etape"] == "relire-reponses" and s["problemes"] == ["à relire : Q-040"], "le retour à la relecture reste voulu"
        assert s["problemes_du_modele"] == [] if bon else any("ATT-003" in x for x in s["problemes_du_modele"])
    ecrire(relu, "mcd", m), ecrire(relu, "questions", {"questions": [*METIER, question(40, "metier", "autre", statut="ouverte", bloquante=True)]})
    capsys.readouterr(), pilote.main(["controler", "livres"])
    s = json.loads(capsys.readouterr().out)
    assert s["etape"] == "questionner-metier" and any("ATT-003" in x for x in s["problemes_du_modele"]), "aux autres étapes aussi"
    (relu / "modele" / "mcd.json").unlink()
    capsys.readouterr(), pilote.main(["controler", "livres"])
    assert "problemes_du_modele" not in json.loads(capsys.readouterr().out)


def test_consignes_des_agents():
    r, t, m, x = ((commun.SCHEMAS.parent / f).read_text(encoding="utf-8") for f in (
        "agents/relecteur.md", "agents/testeur.md", "commands/modeliser.md", "skills/extraire/SKILL.md"))
    assert all(k in r for k in ("## Deuxième passage", "relecture-ajout.json", "`element` : **un**", "séparé par des virgules", "tant que l'agent principal n'a pas lancé `sceller`"))
    assert "Ouvre aussi les sources" in r.split("## Phase `reponses`")[1].split("##")[0]
    assert "**État de départ**" in t and "un calcul" in t and '"question": "Q-014"' in t
    y, z = ((commun.SCHEMAS.parent / f"skills/{f}/SKILL.md").read_text(encoding="utf-8") for f in ("proposer-mcd", "questionner"))
    assert "`phrases_sans_essai`" in y and "deux entiers ou décimaux, sinon" in y and "`phrases_sans_essai`" in m
    assert "**contradiction** se pose toujours seule" in z and "la `suite` mal écrite" in z and '"phase": "reponses"' in r
    assert "problemes" in m and "`obligatoire: null`" in x


# --- relecture du lot précédent --------------------------------------------------------------------------
NEUVE = {"nature": "contradiction", "gravite": "bloquant", "element": "Q-001", "constat": "Q-001 dit non, RG-001 dit oui", "source": "Q-001, RG-001"}


def ajouter(p, *remarques, phase="reponses", relus=()):  # noqa: F811
    ecrire(p, "relecture-ajout", {"phase": phase, "remarques": list(remarques), "relus": list(relus)})
    return p / "modele" / "relecture-ajout.json"


def test_un_ajout_en_attente_arrete_le_parcours(relu, capsys):
    f = ajouter(relu, NEUVE)
    capsys.readouterr(), pilote.main(["statut", "livres"])
    s = json.loads(capsys.readouterr().out)
    assert (s["etape"], s["type"], s["phase"]) == ("enregistrer-relecture", "script", "analyse") and s["message"].endswith("sceller livres")
    assert sceller() == 0 and not f.exists()
    assert etape(relu) == "questionner-metier" and "REM-001" in pilote.statut(relu)["problemes"][0]


def test_un_ajout_garde_sa_phase_a_une_autre_etape(relu):
    ecrire_approbations(relu)
    ajouter(relu, NEUVE, phase="reponses")
    assert sceller() == 0, "même quand l'étape suivante n'est pas une relecture des réponses"
    assert commun.charger(relu, "relecture")["remarques"][0]["phase"] == "reponses"


def test_un_ajout_incomplet_retourne_au_relecteur_sans_rien_ecrire(relu, capsys):
    changer(relu, "questions", "questions", "Q-001", reponse="non"), changer(relu, "questions", "questions", "Q-002", reponse="non")
    avant = commun.charger(relu, "relecture")
    f = ajouter(relu, NEUVE, relus=["Q-001"])
    s = pilote.statut(relu)
    assert (s["etape"], s["type"], s["nom"]) == ("enregistrer-relecture", "agent", "relecteur") and "ne cite pas Q-002" in s["problemes"][0]
    assert sceller() == 1 and f.exists() and commun.charger(relu, "relecture") == avant
    ajouter(relu, NEUVE, relus=["Q-001", "Q-002"])
    assert sceller() == 0 and len(commun.charger(relu, "relecture")["remarques"]) == 1
    ecrire(relu, "relecture-ajout", {"remarques": [], "relus": []})
    assert pilote.statut(relu)["type"] == "agent" and "phase" in pilote.statut(relu)["problemes"][0], "la phase est obligatoire"


@pytest.mark.parametrize("coupe", ["relecture.json", "sceaux.json", "relecture-ajout.json"])
def test_une_coupure_se_relance_sans_doublon(relu, monkeypatch, capsys, coupe):
    """Chaque écriture échoue à son tour, comme quand un autre programme tient le fichier ouvert."""
    from pathlib import Path

    from moteur import versions
    changer(relu, "questions", "questions", "Q-001", reponse="non")
    f, vrai, retirer = ajouter(relu, NEUVE, relus=["Q-001"]), versions.deposer, Path.unlink

    def refuser(quoi, chemin, *a, **k):
        if chemin.name == coupe:
            raise PermissionError("fichier ouvert")
        return quoi(chemin, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(versions, "deposer", lambda *a: refuser(vrai, *a)), m.setattr(Path, "unlink", lambda *a, **k: refuser(retirer, *a, **k))
        capsys.readouterr()
        assert sceller() == 1 and "relance la même commande" in capsys.readouterr().err
    assert f.exists() and etape(relu) == "enregistrer-relecture"
    assert sceller() == 0 and not f.exists()
    r = commun.charger(relu, "relecture")
    assert [x["id"] for x in r["remarques"]] == ["REM-001"] and len(r["comptes_rendus"]) == 1 and relectures.changes(relu, "reponses") == []


def test_une_seconde_relecture_identique_compte(relu):
    """Même liste lue, aucune remarque : c'est un nouveau passage si la réponse a encore changé."""
    for reponse in ("non", "peut-être"):
        changer(relu, "questions", "questions", "Q-001", reponse=reponse)
        ajouter(relu, relus=["Q-001"])
        assert sceller() == 0 and etape(relu) == "valider-dictionnaire"
    assert len(commun.charger(relu, "relecture")["comptes_rendus"]) == 2


def test_suite_mal_ecrite_corrigee_par_l_agent_principal(relu):
    noter(relu, remarque(1, "reponses")), relectures.sceller(relu, "reponses")
    noter(relu, remarque(1, "reponses", suite={"action": "question", "question": []}))
    s = pilote.statut(relu)
    assert (s["etape"], s["type"], s["nom"]) == ("retablir-relecture", "skill", "questionner") and "modele/relecture.json" in s["message"]
    assert "suite" in s["problemes"][0]


def test_destination_changee_se_relit_avec_le_modele(relu):
    ecrire_approbations(relu), poser_mcd(relu), relectures.sceller(relu, "modele")
    ecrire(relu, "phrases", {"phrases": [], "sans_phrase": [{"regle": "RG-001", "raison": "x"}]}), relectures.sceller(relu, "phrases")
    assert etape(relu) == "valider-mcd"
    changer(relu, "regles", "regles", "RG-001", explication="autre")
    s = pilote.statut(relu)
    assert s["etape"] == "relire-modele" and s["problemes"] == ["à relire : RG-001"]
    ajouter(relu, phase="modele", relus=["RG-001"])
    assert sceller() == 0 and etape(relu) == "valider-mcd"
    sceau = commun.charger(relu, "sceaux")
    del sceau["formes"], sceau["vu"]["modele"]["RG-001"]
    ecrire(relu, "sceaux", sceau)
    assert etape(relu) == "valider-mcd", "un ancien sceau ne redemande rien"


def test_la_raison_d_une_reponse_technique_ne_perime_pas_le_schema(pret):
    """Un projet généré avant que la raison soit approuvée garde son résultat."""
    from moteur import generation
    questions = [question(50, "technique", "moteur", raison="r")]
    ecrire(pret, "questions", {"questions": questions})
    avant = generation.empreinte_entrees(pret)
    assert avant == commun.empreinte([commun.charger(pret, n) for n in generation.ENTREES] + [
        [{k: q.get(k) for k in ("id", "question", "statut", "reponse", "justification", "bloquante", "sans_effet")} for q in questions]])
    changer(pret, "questions", "questions", "Q-050", raison="autre")
    assert generation.empreinte_entrees(pret) == avant


def valider(p):  # noqa: F811
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(v), "contenu": v} for k, v in commun.contenus(p).items()})


def test_raison_changee_apres_validation(relu):
    changer(relu, "questions", "questions", "Q-001", raison="d'abord")
    valider(relu)
    assert commun.a_approuver(relu) == []
    changer(relu, "questions", "questions", "Q-001", raison="ensuite")
    assert etape(relu) == "relire-reponses" and commun.a_approuver(relu) == ["dictionnaire"]
    assert coherence.impact(relu) == {"dictionnaire": ["Q-001 ? modifié : raison (d'abord -> ensuite)"]}


def test_ancienne_validation_sans_la_raison(relu, monkeypatch):
    """Validé avant que la raison compte : rien à redemander, et aucune question affichée comme changée à cause d'elle."""
    from moteur import modification, versions
    for q in METIER:
        changer(relu, "questions", "questions", q["id"], raison="r")
    ancien = commun._contenus(relu, raison=False)
    assert "raison" not in ancien["dictionnaire"][2][0]
    ecrire(relu, "approbations", {k: {"sha256": commun.empreinte(v), "contenu": v, "date": "2026-01-01", "auteur": "a"} for k, v in ancien.items()})
    assert commun.a_approuver(relu) == [] and coherence.impact(relu) == {} and versions.comparer(relu, 1) == {}
    changer(relu, "questions", "questions", "Q-001", reponse="non")
    assert commun.a_approuver(relu) == ["dictionnaire"] and versions.comparer(relu, 1) == coherence.impact(relu)
    assert coherence.impact(relu) == {"dictionnaire": ["Q-001 ? modifié : reponse (oui -> non)"]}
    assert list(modification.reels(relu, ancien)) == ["Q-001"]
    formes = [{k: {"sha256": commun.empreinte(v), "contenu": v} for k, v in commun._contenus(relu, raison=r).items()} for r in (False, True)]
    monkeypatch.setattr(versions, "etat", lambda _, n: formes[n - 1])
    assert versions.comparer(relu, 1, 2) == {}, "seule la forme change d'une version à l'autre"
