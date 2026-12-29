"""Dépendances déclarées : fermeture, clés candidates, et questions sur le modèle. Rien n'est jamais déduit des noms."""
import copy
import itertools
import random

import pytest

from moteur import alertes, controles, dependances
from test_parcours import DICO, METIER, SRC, cadrer, donnee, ecrire, extraire, p, question  # noqa: F401


def f(*liste):
    """« ab>c » : a et b suffisent à connaître c."""
    return [tuple(frozenset(c) for c in x.split(">")) for x in liste]


def test_fermeture():
    d = f("a>b", "b>c", "cd>e")
    assert dependances.fermeture("a", d) == set("abc")
    assert dependances.fermeture("ad", d) == set("abcde")
    assert dependances.fermeture("e", d) == {"e"} and dependances.fermeture("", d) == set()


@pytest.mark.parametrize("atts, d, cles", [
    ("abc", ["a>bc"], ["a"]), ("abc", ["a>b", "b>c", "c>a"], ["a", "b", "c"]), ("abcd", ["ab>cd", "d>a"], ["ab", "bd"]),
    ("ab", [], ["ab"])])
def test_cles_candidates(atts, d, cles):
    assert dependances.cles_candidates(frozenset(atts), f(*d)) == [frozenset(c) for c in cles]


def test_cles_candidates_comme_par_enumeration():
    """Le résultat est celui d'une recherche exhaustive sur tous les sous-ensembles."""
    alea = random.Random(7)
    for _ in range(300):
        atts = "abcdef"[:alea.randint(2, 6)]
        d = [(frozenset(alea.sample(atts, alea.randint(1, 2))), frozenset(alea.sample(atts, alea.randint(1, 2))))
             for _ in range(alea.randint(0, 6))]
        couvre = [frozenset(c) for n in range(len(atts) + 1) for c in itertools.combinations(atts, n)
                  if dependances.fermeture(c, d) >= set(atts)]
        attendu = {c for c in couvre if not any(x < c for x in couvre)}
        assert set(dependances.cles_candidates(frozenset(atts), d)) == attendu, (atts, d)


# --- sur un modèle ------------------------------------------------------------------------------------
def modele(entites, associations, deps, uniques=(), **marques):
    """entites : {nom: (nature, identifiant, données)} ; associations : [(nom, [(entité, min, max)], données)]."""
    noms, ids = {}, {e: f"ENT-{i:03}" for i, e in enumerate(entites, 1)}

    def att(liste):
        return [noms.setdefault(x, f"ATT-{len(noms) + 1:03}") for x in liste]
    ents = [{"id": ids[e], "nom": e, "attributs": att(ident + autres), "identifiant": {"nature": nature, "attributs": att(ident)}}
            for e, (nature, ident, autres) in entites.items()]
    rels = [{"id": f"REL-{i:03}", "nom": n, "attributs": att(a), "pattes": [{"entite": ids[e], "min": mi, "max": ma} for e, mi, ma in pa]}
            for i, (n, pa, a) in enumerate(associations, 1)]
    d = [{"id": f"DEP-{i:03}", "determinant": [noms[x] for x in g], "determine": [noms[x] for x in dr], "sources": SRC}
         for i, (g, dr) in enumerate(deps, 1)]
    m = {"entites": ents, "associations": rels, "contraintes": [
        {"id": f"CTR-{i:03}", "type": "unique", "attributs": [noms[x] for x in u], "justifie_par": ["RG-001"]} for i, u in enumerate(uniques, 1)]}
    donnees = [{**donnee(int(i[4:]), n, "CPT-001"), **marques.get(n, {})} for n, i in noms.items()]
    vus = alertes.alertes(m, {"donnees": donnees, "dependances": d})
    par_id = {i: n for n, i in noms.items()} | {i: n for n, i in ids.items()}
    return {f"{c.split(':')[0]} {par_id[c.split(':')[1]]}": t for c, t in vus.items()}


PRODUIT = {"PRODUIT": ("metier", ["sku"], ["rayon", "etage", "prix"])}


def test_dependance_transitive():
    a = modele(PRODUIT, [], [(["rayon"], ["etage"])])
    assert set(a) == {"TRANSITIVE etage"} and "DEP-001" in a["TRANSITIVE etage"] and a["TRANSITIVE etage"].endswith("?")
    assert modele(PRODUIT, [], []) == {}
    assert modele(PRODUIT, [], [(["rayon"], ["etage"])], etage={"figee": True}) == {}, "une copie figée est voulue"


def test_dependance_en_chaine_et_reciproque():
    e = {"PRODUIT": ("metier", ["sku"], ["a1x", "b1x", "c1x"])}
    assert set(modele(e, [], [(["a1x"], ["b1x"]), (["b1x"], ["c1x"])])) == {"TRANSITIVE b1x", "TRANSITIVE c1x"}
    t = {"PRODUIT": ("technique", [], ["rayon", "etage", "prix"])}
    assert len(modele(t, [], [(["rayon"], ["etage"]), (["etage"], ["rayon"])])) == 1, "une seule question pour une même paire"


def test_dependance_d_une_partie_de_l_identifiant():
    e = {"NOTE": ("metier", ["eleve", "matiere"], ["classe", "valeur"])}
    assert set(modele(e, [], [(["eleve"], ["classe"]), (["eleve", "matiere"], ["valeur"])])) == {"TRANSITIVE classe"}


def test_dependances_deja_respectees():
    assert modele(PRODUIT, [], [(["sku"], ["rayon", "prix"])]) == {}
    assert modele(PRODUIT, [], [(["prix"], ["sku", "rayon", "etage"])], [["prix"]]) == {}, "une donnée unique identifie aussi"
    e = {"SALLE": ("metier", ["sku"], ["rue", "ville", "bureau"])}
    d = [(["rue", "ville"], ["bureau", "sku"]), (["bureau"], ["ville"])]
    assert modele(e, [], d, [["rue", "ville"]]) == {}, "ville fait partie d'une clé candidate : 3FN respectée"


def test_autre_identifiant_non_garanti():
    t = {"PRODUIT": ("technique", [], ["sku", "rayon", "prix"])}
    d = [(["sku"], ["rayon", "prix"])]
    a = modele(t, [], d)
    assert set(a) == {"CLE PRODUIT"} and "sku" in a["CLE PRODUIT"]
    assert modele(t, [], d, [["sku"]]) == {}
    assert set(modele(PRODUIT, [], [(["prix"], ["sku"])])) == {"CLE PRODUIT"}
    trop = {"NOTE": ("metier", ["eleve", "matiere"], ["valeur"])}
    a = modele(trop, [], [(["eleve"], ["matiere", "valeur"])])
    assert set(a) == {"CLE NOTE"} and "suffit" in a["CLE NOTE"]


DEUX = {"COMMANDE": ("metier", ["cmd"], ["jour"]), "ARTICLE": ("metier", ["sku"], ["prix"])}
NN = [("COMMANDE", 0, "n"), ("ARTICLE", 0, "n")]


def test_donnee_d_association_qui_ne_depend_que_d_une_patte():
    a = modele(DEUX, [("LIGNE", NN, ["remise", "quantite"])], [(["cmd"], ["remise"]), (["cmd", "sku"], ["quantite"])])
    assert set(a) == {"TRANSITIVE remise"} and "COMMANDE" in a["TRANSITIVE remise"]


def test_donnee_rangee_dans_la_mauvaise_entite():
    lien = [("CLASSER", [("ARTICLE", 1, "1"), ("RAYON", 0, "n")], [])]
    e = {"ARTICLE": ("metier", ["sku"], ["etage", "prix"]), "RAYON": ("metier", ["rayon"], ["chef"])}
    a = modele(e, lien, [(["rayon"], ["etage"])])
    assert set(a) == {"TRANSITIVE etage"} and "RAYON" in a["TRANSITIVE etage"]
    assert modele(e, lien, [(["sku"], ["rayon", "chef"])]) == {}, "l'association porte déjà cette dépendance"


def test_donnee_calculee_ou_absente_du_modele():
    assert modele(PRODUIT, [], [(["prix"], ["etage"])], prix={"calculee": True}) == {}


# --- déclaration ------------------------------------------------------------------------------------------
def probleme(p, **k):  # noqa: F811
    dep = {"id": "DEP-001", "determinant": ["ATT-002"], "determine": ["ATT-003"], "sources": SRC, **k}
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", {**copy.deepcopy(DICO), "dependances": [dep]})
    return " ".join(controles.extraction(p))


def test_declaration_controlee(p):  # noqa: F811
    assert probleme(p) == ""
    assert "ATT-009" in probleme(p, determinant=["ATT-009"])
    assert "déjà" in probleme(p, determine=["ATT-002"])
    assert "citation introuvable" in probleme(p, sources=[{"type": "source", "ref": "SRC-001", "citation": "inventé"}])
    assert "dictionnaire.json" in probleme(p, sources=[]) and "dictionnaire.json" in probleme(p, determine=[])


def test_la_reponse_est_reportee_dans_la_dependance(p):  # noqa: F811
    q = question(30, "metier", "autre", sans_effet=None)
    dep = {"id": "DEP-001", "determinant": ["ATT-002"], "determine": ["ATT-003"], "sources": [{"type": "question", "ref": "Q-030"}]}
    cadrer(p), extraire(p, [*METIER, q])
    assert controles.questionnaire(p, "metier")
    ecrire(p, "dictionnaire", {**DICO, "dependances": [dep]})
    assert controles.extraction(p) == [] and controles.questionnaire(p, "metier") == []


def test_dependances_montrees_a_la_validation(p, capsys):  # noqa: F811
    from moteur import approuver as validation
    assert probleme(p) == ""
    validation.presenter(p, "dictionnaire")
    assert "DEP-001 connaître isbn suffit à connaître pages" in capsys.readouterr().out
