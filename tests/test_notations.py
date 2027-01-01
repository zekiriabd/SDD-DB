"""Merise et UML : même modèle, et chaque cardinalité du bon côté."""
import copy
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from moteur import commun, dessin, mld, notation, projet as pilote
from test_parcours import DICO, MCD, SRC, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd  # noqa: F401

EX = Path(__file__).parent / "exemple"
X_MCD, X_DICO = (json.loads((EX / f"{n}.json").read_text(encoding="utf-8")) for n in ("mcd", "dictionnaire"))
AUTEUR, LIVRE = "ENT-001", "ENT-002"      # un auteur : 0 à plusieurs livres ; un livre : exactement 1 auteur


def pres_de(svg, element):
    return [t.text for t in ET.fromstring(svg).iter("{http://www.w3.org/2000/svg}text") if t.get("data-pres") == element]


def test_merise_ecrit_le_nombre_du_cote_de_l_entite():
    svg = dessin.conceptuel("x", MCD, DICO, "merise")
    assert pres_de(svg, AUTEUR) == ["0,n"] and pres_de(svg, LIVRE) == ["1,1"]


def test_uml_ecrit_le_nombre_a_l_oppose():
    svg = dessin.conceptuel("x", MCD, DICO, "uml")
    assert pres_de(svg, AUTEUR) == ["1"] and pres_de(svg, LIVRE) == ["0..*"]


@pytest.mark.parametrize("methode", notation.METHODES)
def test_le_nombre_est_dessine_contre_sa_boite(methode):
    boites, _ = dessin.boites_conceptuelles(X_MCD, X_DICO, methode)
    svg = ET.fromstring(dessin.conceptuel("x", X_MCD, X_DICO, methode))
    textes = [t for t in svg.iter("{http://www.w3.org/2000/svg}text") if t.get("data-pres")]
    assert textes
    for t in textes:
        b, x = boites[t.get("data-pres")], float(t.get("x"))
        assert min(abs(x - b["x"]), abs(x - b["x"] - b["l"])) < 8
        assert b["y"] - 8 <= float(t.get("y")) <= b["y"] + b["h"]


@pytest.mark.parametrize("a", [(0, "1"), (1, "1"), (0, "n"), (1, "n")])
@pytest.mark.parametrize("b", [(0, "1"), (1, "1"), (0, "n"), (1, "n")])
def test_les_seize_combinaisons(a, b):
    m = copy.deepcopy(MCD)
    for patte, (mini, maxi) in zip(m["associations"][0]["pattes"], (a, b)):
        patte.update(min=mini, max=maxi)
    ecrit = {(0, "1"): "0..1", (1, "1"): "1", (0, "n"): "0..*", (1, "n"): "1..*"}
    uml, merise = (dessin.conceptuel("x", m, DICO, k) for k in ("uml", "merise"))
    assert (pres_de(uml, AUTEUR), pres_de(uml, LIVRE)) == ([ecrit[b]], [ecrit[a]])
    assert (pres_de(merise, AUTEUR), pres_de(merise, LIVRE)) == ([f"{a[0]},{a[1]}"], [f"{b[0]},{b[1]}"])


def test_association_reflexive_roles_et_nombres():
    t = next(t for t in notation.graphe(X_MCD, X_DICO, "uml")["traits"] if t["nom"] == "PARRAINER")
    # Un filleul a 0 ou 1 parrain ; un parrain a 0 à plusieurs filleuls.
    assert {t["bout_de"], t["bout_vers"]} == {"0..1 (parrain)", "0..* (filleul)"}


def test_association_porteuse_de_donnees_en_uml():
    traits = {t["de"]: t for t in notation.graphe(X_MCD, X_DICO, "uml")["traits"] if t["vers"] == "REL-003"}
    # Un prêt : 1 à plusieurs lignes ; un livre : 0 à plusieurs.
    assert (traits["ENT-002"]["bout_de"], traits["ENT-002"]["bout_vers"]) == ("1", "1..*")
    assert (traits["ENT-003"]["bout_de"], traits["ENT-003"]["bout_vers"]) == ("1", "0..*")


def test_association_a_trois():
    m = copy.deepcopy(MCD)
    m["entites"].append({**m["entites"][0], "id": "ENT-003", "nom": "EDITEUR", "attributs": []})
    r = m["associations"][0]
    r["pattes"] = [{"entite": "ENT-001", "min": 0, "max": "n"}, {"entite": "ENT-002", "min": 1, "max": "n"}, {"entite": "ENT-003", "min": 0, "max": "1"}]
    traits = {t["de"]: (t["bout_de"], t["bout_vers"]) for t in notation.graphe(m, DICO, "uml")["traits"]}
    assert traits == {"ENT-001": ("1", "0..*"), "ENT-002": ("1", "1..*"), "ENT-003": ("1", "0..1")}


def test_la_lecture_et_le_sql_disent_la_meme_chose():
    assert notation.lecture(MCD) == ["ECRIRE : pour 1 AUTEUR, 0 à plusieurs LIVRE", "ECRIRE : pour 1 LIVRE, exactement 1 AUTEUR"]
    from moteur.controles import ESSAI
    livre = next(t for t in mld.construire(DICO, {"regles": []}, MCD, ESSAI)["tables"] if t["origine"] == LIVRE)
    assert [f["table"] for f in livre["cles_etrangeres"]] == ["auteur"]


@pytest.mark.parametrize("methode", notation.METHODES)
def test_identifiant_toujours_montre(methode):
    for n in notation.graphe(X_MCD, X_DICO, methode)["noeuds"]:
        if n["forme"] in ("entite", "classe"):
            assert any(cle for _, cle in n["lignes"]), n["nom"]


@pytest.mark.parametrize("methode", notation.METHODES)
def test_identifiant_exige_dans_les_deux_methodes(p, methode):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    pilote.changer_methode(p, methode)
    m = copy.deepcopy(MCD)
    del m["entites"][0]["identifiant"]
    ecrire(p, "mcd", m)
    assert any("identifiant" in x for x in pilote.controles.mcd(p))


def test_changer_de_methode_ne_touche_a_rien(p):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p), approuver(p)
    avant, fichiers = etape(p), {f.name: f.read_bytes() for f in (p / "modele").glob("*.json") if f.name != "cadrage.json"}
    for choix in ("uml", "merise", "uml"):
        pilote.changer_methode(p, choix)
        assert commun.a_approuver(p) == [] and etape(p) == avant
        assert pilote.dessiner(p, choix)["fichier"].endswith(f"mcd.{choix}.svg")
    assert fichiers == {f.name: f.read_bytes() for f in (p / "modele").glob("*.json") if f.name != "cadrage.json"}


def test_methode_obligatoire_au_cadrage(p):  # noqa: F811
    cadrer(p)
    c = commun.charger(p, "cadrage")
    del c["methode"]
    ecrire(p, "cadrage", c)
    assert pilote.statut(p)["etape"] == "preparer" and "methode" in pilote.statut(p)["problemes"][0]


def test_textes_dangereux_echappes():
    m = copy.deepcopy(MCD)
    m["entites"][0]["nom"] = '<script>alert("x")</script> & Cie'
    for k in notation.METHODES:
        svg = dessin.conceptuel("x", m, DICO, k)
        ET.fromstring(svg)
        assert not re.search(r"<script", svg)


# --- phrases générées à partir du verbe de chaque sens ---------------------------------------------
def avec_verbes(m, *verbes, phrases=None):
    m = copy.deepcopy(m)
    r = m["associations"][0]
    del r["phrases"]
    if phrases:
        r["phrases"] = phrases
    for patte, v in zip(r["pattes"], verbes):
        if v is not None:
            patte["verbe"] = v
    return m


@pytest.mark.parametrize("a, b, attendu", [
    ((0, "n"), (1, "1"), ["ECRIRE : chaque AUTEUR écrit 0 à plusieurs LIVRE", "ECRIRE : chaque LIVRE est écrit par exactement 1 AUTEUR"]),
    ((1, "n"), (0, "1"), ["ECRIRE : chaque AUTEUR écrit 1 à plusieurs LIVRE", "ECRIRE : chaque LIVRE est écrit par 0 ou 1 AUTEUR"])])
def test_phrase_generee_suit_la_cardinalite(a, b, attendu):
    m = avec_verbes(MCD, "écrit", "est écrit par")
    for patte, (mini, maxi) in zip(m["associations"][0]["pattes"], (a, b)):
        patte.update(min=mini, max=maxi)
    assert notation.lecture(m) == attendu


def test_phrase_generee_avec_roles_et_a_trois():
    m = avec_verbes(X_MCD, "est parrainé par", "parraine")
    assert notation.lecture(m)[:2] == ["PARRAINER : chaque ADHÉRENT (filleul) est parrainé par 0 ou 1 ADHÉRENT (parrain)",
                                       "PARRAINER : chaque ADHÉRENT (parrain) parraine 0 à plusieurs ADHÉRENT (filleul)"]
    m = avec_verbes(MCD, "utilise", "sert dans", "est concerné par")
    m["entites"].append({**m["entites"][0], "id": "ENT-003", "nom": "EDITEUR"})
    m["associations"][0]["pattes"] = [{"entite": "ENT-001", "min": 0, "max": "n", "verbe": "utilise"},
                                      {"entite": "ENT-002", "min": 1, "max": "1", "verbe": "sert dans"},
                                      {"entite": "ENT-003", "min": 0, "max": "1", "verbe": "connaît"}]
    assert notation.lecture(m) == ["ECRIRE : chaque AUTEUR utilise 0 à plusieurs combinaisons LIVRE + EDITEUR",
                                   "ECRIRE : chaque LIVRE sert dans exactement 1 combinaison AUTEUR + EDITEUR",
                                   "ECRIRE : chaque EDITEUR connaît 0 ou 1 combinaison AUTEUR + LIVRE"]


def test_verbes_a_la_place_des_phrases(p):  # noqa: F811
    cadrer(p), extraire(p)
    for m, attendu in ((avec_verbes(MCD, "écrit", "est écrit par"), None),
                       (MCD, None),
                       (avec_verbes(MCD), "donne le verbe de chaque patte"),
                       (avec_verbes(MCD, "écrit"), "verbe manquant pour LIVRE"),
                       (avec_verbes(MCD, "écrit", phrases=["a", "b"]), "verbe manquant pour LIVRE"),
                       (avec_verbes(MCD, "écrit", "est écrit par", phrases=["a", "b"]), "retire `phrases`"),
                       (avec_verbes(MCD, " ", "est écrit par"), "mcd.json")):
        poser_mcd(p, m)
        pb = pilote.controles.mcd(p)
        assert (pb == []) if attendu is None else any(attendu in x for x in pb), (attendu, pb)


def test_modele_avec_verbes_valide_et_genere(p, capsys, monkeypatch):  # noqa: F811
    """Ni la validation ni le rapport n'attendent des phrases saisies."""
    from moteur import approuver as validation, generation
    from test_parcours import DECISIONS, METIER, TECHNIQUE
    monkeypatch.setattr(validation.webbrowser, "open", lambda _: True)
    cadrer(p), extraire(p, METIER + TECHNIQUE), ecrire(p, "relecture", {"remarques": []})
    poser_mcd(p, avec_verbes(MCD, "écrit", "est écrit par")), approuver(p)
    validation.presenter(p, "mcd")
    assert "chaque LIVRE est écrit par exactement 1 AUTEUR" in capsys.readouterr().out
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p)
    assert "chaque LIVRE est écrit par exactement 1 AUTEUR" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
