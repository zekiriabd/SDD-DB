"""Décision `schema` : toutes les tables dans un schéma nommé, sur les bases où cela a un sens."""
import copy

import pytest

from moteur import coherence, controles, dialectes, exemples
from moteur.dialectes.base import attendu, ecarts
from test_decisions import controler
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import p  # noqa: F401


def moteur(nom):
    return {"moteur": {"nom": nom, "saisi": None, "version": None}}


def test_schema_porte_par_chaque_table():
    mpd = schema_neutre(schema="ventes")
    assert controles.schema("mpd-relationnel", mpd) == [] and {t["schema"] for t in mpd["tables"]} == {"ventes"}
    assert not any("schema" in t for t in schema_neutre()["tables"])

    def f(m, **k):
        return coherence.fidelite(lire("mcd"), lire("dictionnaire"), m, {**lire("decisions"), **k})
    assert f(mpd, schema="ventes") == [] and any("schéma" in x for x in f(mpd))
    faux = copy.deepcopy(mpd)
    del faux["tables"][0]["schema"]
    assert any("schéma" in x for x in f(faux, schema="ventes"))


@pytest.mark.parametrize("nom, schema, attendu_", [
    ("sqlserver", "ventes", None), ("postgresql", "ventes", None), ("mysql", "ventes", "base de données"),
    ("oracle", "ventes", "utilisateur"), ("postgresql", "pg_ventes", "réservé"), ("sqlserver", "sys", "réservé"),
    ("sqlserver", "a]; DROP", "does not match")])
def test_decision_controlee(p, nom, schema, attendu_):  # noqa: F811
    pb = controler(p, schema=schema, **moteur(nom))
    assert any(attendu_ in x for x in pb) if attendu_ else pb == [], pb


@pytest.mark.parametrize("nom, habituel", [("sqlserver", "dbo"), ("postgresql", "public")])
def test_schema_cree_sauf_s_il_existe_deja(nom, habituel):
    t = dialectes.charger(nom)
    assert "CREATE SCHEMA" in t.generer(schema_neutre(schema="ventes")) and "[dbo]" not in t.generer(schema_neutre(schema="ventes"))
    assert "CREATE SCHEMA" not in t.generer(schema_neutre(schema=habituel)) and "CREATE SCHEMA" not in t.generer(schema_neutre())


def test_sur_une_vraie_base(d, base):  # noqa: F811
    if d.NOM in ("mysql", "oracle"):
        return      # décision refusée, voir plus haut
    mpd = schema_neutre(schema="ventes", classement="insensible_casse")
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    if d.NOM == "postgresql":       # les cas nomment leur schéma : ils se rejouent dans une session neuve
        with base.cx.cursor() as cur:
            cur.execute("SET search_path TO public")
    assert exemples.jouer(base, exemples.instructions(d, mpd, lire("exemples"))) == []
