"""Noms qui obligeront à citer : annoncés, jamais bloqués."""
import copy

import pytest

from moteur import mld
from moteur.dialectes.reserves import bases_reservant
from test_dialectes import schema_neutre
from test_parcours import DECISIONS, DICO, MCD, REGLES

TOUTES = ["SQL Server", "PostgreSQL", "MySQL", "Oracle"]


def moteur(nom):
    return {"moteur": {"nom": nom, "saisi": None, "version": None}}


@pytest.mark.parametrize("nom, bases", [("order", TOUTES), ("Group", TOUTES), ("user", ["SQL Server", "PostgreSQL", "Oracle"]),
                                        ("date", ["Oracle"]), ("rank", ["MySQL"]), ("client", []), ("version", [])])
def test_bases_reservant(nom, bases):
    assert bases_reservant(nom) == bases


def test_table_et_colonne_annoncees_sans_blocage():
    mcd, dico = copy.deepcopy(MCD), copy.deepcopy(DICO)
    mcd["entites"][0]["nom"], dico["donnees"][0]["nom"] = "Order", "rank"
    mpd = mld.construire(dico, REGLES, mcd, DECISIONS)
    reserves = [a for a in mpd["avertissements"] if "mot réservé" in a]
    assert len(reserves) == 2 and reserves[0].startswith("table order") and "order.rank" in reserves[1] and "MySQL" in reserves[1]
    assert not any("mot réservé" in a for a in mld.construire(DICO, REGLES, MCD, DECISIONS)["avertissements"])


@pytest.mark.parametrize("nom, prevenu", [("postgresql", True), ("oracle", True), ("sqlserver", False), ("mysql", False)])
def test_pascal_deconseille(nom, prevenu):
    def avertis(nommage):
        return any("PascalCase" in a for a in schema_neutre(nommage=nommage, **moteur(nom))["avertissements"])
    assert avertis("PascalCase") == prevenu and not avertis("snake_case")
