"""Même exemple, mêmes cas, pour chaque base relationnelle."""
import json
from pathlib import Path

import pytest

from moteur import dialectes, exemples, mld
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

EXEMPLE = Path(__file__).parent / "exemple"


def lire(nom):
    return json.loads((EXEMPLE / f"{nom}.json").read_text(encoding="utf-8"))


def schema_neutre(**decisions):
    return mld.construire(lire("dictionnaire"), lire("regles"), lire("mcd"), {**lire("decisions"), **decisions})


@pytest.fixture(params=dialectes.RELATIONNELS)
def d(request):
    return dialectes.charger(request.param)


@pytest.fixture
def base(d):
    try:
        contexte = d.base_jetable()
        b = contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    try:
        yield b
    finally:
        contexte.__exit__(None, None, None)


def test_script_deterministe(d):
    assert d.generer(schema_neutre()) == d.generer(schema_neutre())


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"},
                                       {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}],
                         ids=["defaut", "pascal", "uuid"])
def test_structure_et_cas(d, base, decisions):
    mpd = schema_neutre(**decisions)
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    assert exemples.jouer(base, exemples.instructions(d, mpd, lire("exemples"))) == []


def test_cas_sans_effet_signale(d, base):
    mpd, x = schema_neutre(), lire("exemples")
    assert base.executer(d.generer(mpd)) == []
    (cas,) = [c for c in exemples.instructions(d, mpd, x) if c["phrase"].startswith("Un brouillon se supprime")]
    cas["sql"][-1] = cas["sql"][-1].replace("'P1'", "'ABSENT'")
    for voulu in ("accepte", "refuse"):
        assert "aucune ligne" in exemples.jouer(base, [{**cas, "attendu": voulu}])[0]


def test_parent_qui_change_de_cle(d, base):
    mpd, x = schema_neutre(), lire("exemples")
    x["cas"] = [{"id": "CAS-900", "phrase": "Un livre change d'isbn, son exemplaire est modifié", "attendu": "accepte",
                 "etapes": [{"inserer": "ENT-005", "alias": "e", "valeurs": {"REL-005": "l1", "ATT-050": 1}},
                            {"modifier": "l1", "valeurs": {"ATT-020": "NEUF"}},
                            {"modifier": "e", "valeurs": {"ATT-050": 2}}]}]
    assert base.executer(d.generer(mpd)) == []
    assert exemples.jouer(base, exemples.instructions(d, mpd, x)) == []


def test_noms_uniques_dans_le_schema():
    mcd = lire("mcd")
    mcd["entites"][0]["nom"], mcd["entites"][2]["nom"] = "a_b", "a"
    dico = lire("dictionnaire")
    noms = {"ATT-001": "c", "ATT-020": "b_c"}
    for a in dico["donnees"]:
        a["nom"] = noms.get(a["id"], a["nom"])
    mpd = mld.construire(dico, lire("regles"), mcd, lire("decisions"))
    tous = [o["nom"] for t in mpd["tables"] for k in ("uniques", "cles_etrangeres", "checks", "index") for o in t[k]]
    assert "uq_a_b_c" in tous and "uq_a_b_c_2" in tous and len(tous) == len(set(tous))


def test_erreur_de_script_signalee(base):
    assert base.executer("CREATE TABLE ceci n est pas du SQL;")
