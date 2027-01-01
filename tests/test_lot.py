"""Enregistrement groupé : tout ou rien, et sans contourner les protections."""
import copy
import json

import pytest

from moteur import commun, controles, lot, projet as pilote, questionnaire
from test_parcours import DECISIONS, DICO, METIER, REGLES, cadrer, ecrire, extraire, p, question  # noqa: F401


@pytest.fixture
def pret(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), ecrire(p, "questions", {"questions": METIER})
    return p


def test_un_lot_change_plusieurs_fichiers_et_rend_le_statut(pret, capsys):
    q, d = METIER[0]["id"], DICO["donnees"][0]
    ecrire(pret, "lot", {"questions": {"questions": [{"id": q, "reponse": "autrement"}, question(90, "metier", "autre", reponse="neuve")]},
                         "dictionnaire": {"donnees": [{"id": d["id"], "longueur": 77}]}})
    avant = copy.deepcopy(commun.charger(pret, "dictionnaire"))
    assert pilote.main(["enregistrer", "livres"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["enregistre"] == {"modifies": [q, d["id"]], "ajoutes": ["Q-090"]} and r["etape"]
    apres = commun.charger(pret, "dictionnaire")
    assert apres["donnees"][0] == {**avant["donnees"][0], "longueur": 77} and apres["donnees"][1:] == avant["donnees"][1:]
    assert not (pret / "modele" / "lot.json").exists()


@pytest.mark.parametrize("contenu, attendu", [
    ({"dictionnaire": {"donnees": [{"id": DICO["donnees"][0]["id"], "longueur": "x"}]}}, "longueur"),
    ({"approbations": {"mcd": [{"id": "x"}]}}, "fichier inconnu"), ({"sceaux": {"vu": [{"id": "x"}]}}, "fichier inconnu"),
    ({"relecture": {"remarques": [{"id": "REM-001", "constat": "x"}]}}, "seule la `suite`"),
    ({"questions": {"questions": [{"statut": "repondue"}]}}, "avec leur id"),
    ({"questions": {"questions": [{"id": "Q-001"}, {"id": "Q-001"}]}}, "deux fois"), ({}, "lot.json"),
    ({"questions": {"questions": [{"id": ["x"]}]}}, "avec leur id"), ({"questions": {"questions": [{"id": "Q-001", "retirer": 5}]}}, "liste de noms"),
    ({"questions": {"questions": [{"id": "Q-001", "retirer": [["x"]]}]}}, "liste de noms"), ({"regles": 5}, "un objet est attendu"),
    ({"questions": {"questions": [{"id": "Q-001", "supprimer": True}]}}, "ne se supprime pas"),
    ({"decisions": {"nommage": "x"}}, "decisions.json")])
def test_un_lot_faux_ne_change_rien(pret, contenu, attendu):
    bon = {"questions": {"questions": [{"id": METIER[0]["id"], "reponse": "ne doit pas passer"}]}}
    ecrire(pret, "lot", {**bon, **contenu} if contenu else {})
    avant = {f.name: f.read_bytes() for f in (pret / "modele").iterdir()}
    with pytest.raises(commun.ErreurProjet, match=attendu):
        lot.enregistrer(pret)
    assert {f.name: f.read_bytes() for f in (pret / "modele").iterdir()} == avant


def test_retirer_un_champ(pret):
    ecrire(pret, "lot", {"questions": {"questions": [{"id": METIER[0]["id"], "enjeu": "x"}]}}), lot.enregistrer(pret)
    ecrire(pret, "lot", {"questions": {"questions": [{"id": METIER[0]["id"], "retirer": ["enjeu"]}]}}), lot.enregistrer(pret)
    q = commun.charger(pret, "questions")["questions"][0]
    assert "enjeu" not in q and "retirer" not in q


def test_un_lot_cree_les_fichiers(p):  # noqa: F811
    cadrer(p)
    contenu = {"dictionnaire": DICO, "regles": REGLES, "questions": {"questions": [{**q, "origine": "utilisateur"} for q in METIER]}}
    ecrire(p, "lot", contenu)
    r = lot.enregistrer(p)
    assert r["crees"] == ["dictionnaire.json", "regles.json", "questions.json"] and r["ajoutes"] > 12, "un compte, pas une longue liste"
    contenu["dictionnaire"] = {**DICO, "dependances": []}
    assert {n: commun.charger(p, n) for n in contenu} == contenu and controles.extraction(p) == []


@pytest.mark.parametrize("contenu, attendu", [
    ({"regles": REGLES, "dictionnaire": {"concepts": DICO["concepts"]}}, "donnees"), ({"regles": REGLES, "questions": {"questions": [{"id": "Q-001"}]}}, "sujet"),
    ({"regles": REGLES, "relecture": {"remarques": []}}, "fichier inconnu")])
def test_creation_refusee_sans_rien_laisser(p, contenu, attendu):  # noqa: F811
    cadrer(p), ecrire(p, "lot", contenu)
    with pytest.raises(commun.ErreurProjet, match=attendu):
        lot.enregistrer(p)
    assert sorted(f.name for f in (p / "modele").iterdir()) == ["cadrage.json", "lot.json"]


def test_decisions_champ_par_champ(pret):
    ecrire(pret, "lot", {"decisions": DECISIONS}), lot.enregistrer(pret)
    ecrire(pret, "lot", {"decisions": {"nommage": "PascalCase"}}), lot.enregistrer(pret)
    assert commun.charger(pret, "decisions") == {**DECISIONS, "nommage": "PascalCase"}


def test_decisions_completees_retirees_ou_remplacees(pret):
    ecrire(pret, "decisions", {**DECISIONS, "notes": {"transactions": "a"}})
    ecrire(pret, "lot", {"decisions": {"notes": {"volumes": "b"}}})
    assert lot.enregistrer(pret) == {"modifies": ["notes"]} and commun.charger(pret, "decisions")["notes"] == {"transactions": "a", "volumes": "b"}
    ecrire(pret, "lot", {"decisions": {"retirer": ["notes"], "notes": {"volumes": "c"}}}), lot.enregistrer(pret)
    assert commun.charger(pret, "decisions")["notes"] == {"volumes": "c"}
    ecrire(pret, "lot", {"decisions": {"retirer": ["notes"]}}), lot.enregistrer(pret)
    assert "notes" not in commun.charger(pret, "decisions")
    ecrire(pret, "lot", {"decisions": {"retirer": "notes"}})
    with pytest.raises(commun.ErreurProjet, match="liste de noms"):
        lot.enregistrer(pret)


def test_hypothese_refusee_puis_posee_ne_tourne_pas_en_boucle(pret):
    h = question(30, "metier", "formats", statut="hypothese", auteur=None, date=None, change="structure", raison="les livres tiennent dans mille pages",
                 sources=[])
    ecrire(pret, "questions", {"questions": [*METIER, h]})
    assert any("Q-030" in x and "retire `sources`" in x for x in controles.questionnaire(pret, "metier"))
    for champs in ({"statut": "ouverte"}, {"statut": "repondue", "reponse": "mille", "auteur": "Awa", "date": "2026-01-02"}):
        ecrire(pret, "lot", {"questions": {"questions": [{"id": "Q-030", **champs}]}}), lot.enregistrer(pret)
    assert "sources" not in commun.charger(pret, "questions")["questions"][-1]
    assert not [x for x in controles.questionnaire(pret, "metier") if "Q-030" in x]


def test_hypothese_du_tableau_ne_devient_pas_une_reponse_a_une_question(pret):
    h = question(30, "metier", "formats", statut="hypothese", auteur=None, date=None, raison="les livres tiennent dans mille pages", sources=[])
    ecrire(pret, "questions", {"questions": [*METIER, h]}), questionnaire.exporter(pret)
    ecrire(pret, "lot", {"questions": {"questions": [{"id": "Q-030", "statut": "repondue", "auteur": "Awa", "date": "2026-01-02",
                                                      "question": h["question"] + " Oui ?", "retirer": ["sources"]}]}})
    with pytest.raises(commun.ErreurProjet, match="Q-030 : hypothèse du tableau"):
        lot.enregistrer(pret)


def test_supprimer_et_ignorer(pret):
    x = {"element": "Télex", "source": "SRC-001", "raison": "abandonné"}
    ecrire(pret, "lot", {"dictionnaire": {"donnees": [{"id": "ATT-003", "supprimer": True}], "ignores": [x]}})
    assert lot.enregistrer(pret)["supprimes"] == ["ATT-003"]
    ecrire(pret, "lot", {"dictionnaire": {"ignores": [{**x, "raison": "vide"}, {**x, "element": "Fax"}]}}), lot.enregistrer(pret)
    d = commun.charger(pret, "dictionnaire")
    assert [a["id"] for a in d["donnees"]] == ["ATT-001", "ATT-002"] and [(i["element"], i["raison"]) for i in d["ignores"]] == [("Télex", "vide"), ("Fax", "abandonné")]


@pytest.mark.parametrize("statut", ["repondue", "hypothese"])
def test_hypothese_jamais_montree_ne_devient_pas_une_reponse(pret, statut):
    h = question(30, "metier", "formats", statut="hypothese", auteur=None, date=None, raison="les livres tiennent dans mille pages", sources=[])
    ecrire(pret, "questions", {"questions": [*METIER, h]})
    accord = {"questions": {"questions": [{"id": "Q-030", "statut": statut, "auteur": "Awa", "date": "2026-01-02"}]}}
    ecrire(pret, "lot", accord)
    with pytest.raises(commun.ErreurProjet, match="Q-030 : hypothèse que l'utilisateur n'a pas vue"):
        lot.enregistrer(pret)
    questionnaire.exporter(pret), lot.enregistrer(pret)
    assert commun.charger(pret, "questions")["questions"][-1]["auteur"] == "Awa"


@pytest.mark.parametrize("schema", sorted(f.name.removesuffix(".schema.json") for f in commun.SCHEMAS.glob("*.schema.json") if not f.name.startswith("cadrage")))     # lui, `preparer` l'écrit
def test_format_court_cite_chaque_champ(schema, capsys):
    assert pilote.main(["format", schema]) == 0
    texte, brut = capsys.readouterr().out, (commun.SCHEMAS / f"{schema}.schema.json").read_text(encoding="utf-8")

    def champs(s):
        if isinstance(s, dict):
            yield from s.get("properties", {}) if isinstance(s.get("properties"), dict) else ()
            for k, v in s.items():
                if k not in lot.TUS.get(schema, ()) and k not in ("if", "then", "else", "not", "allOf"):
                    yield from champs(v)
        elif isinstance(s, list):
            for x in s:
                yield from champs(x)
    # Une source s'écrit « SRC-001 (page 2): citation » : ses champs ne se citent pas. Le reste est tu exprès, dans `lot.TUS`.
    tus = {*lot.TUS.get(schema, ()), "type", "ref", "lieu", "citation"}
    assert {c for c in champs(json.loads(brut)) if c not in texte} <= tus and len(texte) < len(brut)


def test_un_identifiant_suivi_d_un_saut_de_ligne_est_refuse():
    """`$` seul accepterait « RG-001\\n », qui sortirait d'un commentaire dans un script livré."""
    from moteur import controles
    regle = {"regles": [{"id": "RG-001\n", "texte": "x", "source": "SRC-001"}]}
    assert any("does not match" in x or "RG-001" in x for x in controles.schema("regles", regle) if "id" in x)
