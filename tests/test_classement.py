"""Classement des textes : la même donnée est un doublon, ou non, de la même façon sur les quatre bases."""
import copy

import pytest

from moteur import coherence, controles, dialectes, exemples
from moteur.dialectes.base import attendu, ecarts
from test_decisions import controler
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import p  # noqa: F401

INSENSIBLES = ("insensible_casse", "insensible_casse_accents")
CLASSEMENTS = ("sensible", *INSENSIBLES)


def textes(mpd):
    return [c for t in mpd["tables"] for c in t["colonnes"] if c["type"]["base"] == "texte"]


def test_sans_decision_rien_n_est_ajoute(d):  # noqa: F811
    assert not any("classement" in c["type"] for c in textes(schema_neutre()))
    assert "COLLATION" not in d.generer(schema_neutre()) and "NLSSORT" not in d.generer(schema_neutre())


@pytest.mark.parametrize("classement", CLASSEMENTS)
def test_classement_porte_par_chaque_texte(classement):
    mpd = schema_neutre(classement=classement)
    assert controles.schema("mpd-relationnel", mpd) == []
    assert {c["type"]["classement"] for c in textes(mpd)} == {classement}
    dec = {**lire("decisions"), "classement": classement}
    assert coherence.fidelite(lire("mcd"), lire("dictionnaire"), mpd, dec) == []
    faux = copy.deepcopy(mpd)
    del textes(faux)[0]["type"]["classement"]
    assert any("classement" in x for x in coherence.fidelite(lire("mcd"), lire("dictionnaire"), faux, dec))
    assert any("classement" in x for x in coherence.fidelite(lire("mcd"), lire("dictionnaire"), mpd, lire("decisions")))


def test_decision_controlee(p):  # noqa: F811
    assert controler(p, classement="insensible_casse") == []
    assert controler(p, classement="n'importe quoi")


def test_limites_de_la_base_annoncees():
    for moteur, mot in (("postgresql", "LIKE"), ("oracle", "unicité")):
        mpd = schema_neutre(classement="insensible_casse", moteur={"nom": moteur, "saisi": None, "version": None})
        assert any(mot in a and "classement" in a for a in mpd["avertissements"])


@pytest.mark.parametrize("nom, voulu", [("sqlserver", "COLLATE Latin1_General_100_CI_AI_SC"), ("mysql", "COLLATE utf8mb4_0900_ai_ci"),
                                        ("postgresql", "deterministic = false"), ("oracle", "NLS_SORT=BINARY_AI")])
def test_classement_traduit(nom, voulu):
    assert voulu in dialectes.charger(nom).generer(schema_neutre(classement="insensible_casse_accents"))


def test_unicite_trop_longue_pour_mysql_refusee():
    mpd = schema_neutre(classement="insensible_casse")
    adherent = next(t for t in mpd["tables"] if t["nom"] == "adherent")
    for c in adherent["colonnes"]:
        if c["nom"] in ("numero", "nom"):
            c["type"]["longueur"] = 700
    next(u for u in adherent["uniques"] if u["colonnes"] == ["numero"])["colonnes"].append("nom")
    with pytest.raises(ValueError, match="réduis la longueur"):
        dialectes.charger("mysql").generer(mpd)


@pytest.mark.parametrize("classement", CLASSEMENTS)
def test_meme_unicite_sur_les_vraies_bases(d, base, classement):  # noqa: F811
    mpd, x = schema_neutre(classement=classement), lire("exemples")
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []

    def adherent(alias, numero):
        return {"inserer": "ENT-001", "alias": alias, "valeurs": {"ATT-001": numero, "ATT-002": "x"}}

    def recu(**v):
        return {"inserer": "ENT-004", "alias": "r", "valeurs": {"ATT-032": 1, "REL-004": "p1", **v}}

    def cas(n, permis, *etapes):
        return {"id": f"CAS-9{n:02}", "phrase": str(n), "attendu": "accepte" if permis else "refuse", "etapes": list(etapes)}
    # Une règle du modèle reste exacte : un état se compare à la lettre, une ligne figée ne change pas même de casse.
    x["cas"] += [cas(1, classement == "sensible", adherent("a", "été"), adherent("b", "ÉTÉ")),
                 cas(2, classement != "insensible_casse_accents", adherent("a", "été"), adherent("b", "ete")),
                 cas(3, False, recu(**{"ATT-031": "VALIDÉ"})), cas(4, False, recu(**{"ATT-031": "valide"})),
                 cas(5, False, recu(**{"ATT-030": "r1", "ATT-031": "validé"}), {"modifier": "r", "valeurs": {"ATT-030": "R1"}}),
                 cas(6, False, {"modifier": "p1", "valeurs": {"ATT-012": "VALIDÉ"}})]
    assert exemples.jouer(base, exemples.instructions(d, mpd, x)) == []


@pytest.mark.parametrize("expression, colonne", [
    ('CASE  WHEN ("A" IS NOT NULL AND "B" IS NOT NULL) THEN "A" END ', "A"), ("""NLSSORT("NOM",'nls_sort=''BINARY_CI''')""", "NOM"),
    ("""CASE  WHEN "B" IS NOT NULL THEN NLSSORT("A",'nls_sort=''BINARY_AI''') END """, "A"),
    ('"A"', None), ('UPPER("A")', None)])       # un index descendant ou inconnu reste un écart
def test_oracle_relit_ses_index_sur_expression(expression, colonne):
    m = dialectes.charger("oracle")._COLONNE_CASE.search(expression)
    assert (m and m[1]) == colonne
