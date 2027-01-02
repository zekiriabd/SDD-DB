"""Choix du moteur : justification, critères et moteurs écartés, facultatifs, montrés dans le dossier."""
import pytest

from moteur import dossier
from test_decisions import controler
from test_parcours import DECISIONS, p  # noqa: F401

ARGUMENTE = {"nom": "postgresql", "saisi": None, "version": "17", "justification": "Déjà hébergé par l'équipe",
             "criteres": {"volumes": "2 millions de lignes par an", "competences": "équipe formée | certifiée"},
             "ecartes": [{"nom": "Oracle", "raison": "coût des licences"}, {"nom": "MariaDB", "raison": "non hébergé"}]}


def test_ancienne_decision_acceptee(p):  # noqa: F811
    assert controler(p) == []
    assert "Pourquoi cette base" not in dossier.texte(p, None)


def test_choix_argumente_montre_dans_le_dossier(p):  # noqa: F811
    assert controler(p, moteur=ARGUMENTE) == []
    t = dossier.texte(p, None)
    for x in ("Pourquoi cette base", "Déjà hébergé par l'équipe", "Volumes", "2 millions de lignes par an", "équipe formée \\| certifiée",
              "Oracle", "coût des licences"):
        assert x in t, x


@pytest.mark.parametrize("change, attendu", [
    ({"ecartes": [{"nom": "PostgreSQL", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"ecartes": [{"nom": "Postgres", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"ecartes": [{"nom": "PostgreSQL 15", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"nom": "sqlserver", "ecartes": [{"nom": "MS SQL Server", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"nom": "sqlserver", "ecartes": [{"nom": "SQL Server 2022 Express", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"nom": "sqlserver", "ecartes": [{"nom": "MSSQL", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"nom": "mysql", "ecartes": [{"nom": "MySQL 8.0", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"nom": "oracle", "ecartes": [{"nom": "Oracle Database 19c", "raison": "x"}]}, "à la fois choisi et écarté"),
    ({"ecartes": [{"nom": "Oracle 19c", "raison": "x"}, {"nom": "Oracle", "raison": "y"}]}, "écarté deux fois"),
    ({"nom": "autre", "saisi": "MariaDB 11"}, "à la fois choisi et écarté"),
    ({"nom": "autre", "saisi": "MariaDB"}, "à la fois choisi et écarté"),
    ({"ecartes": [{"nom": "Oracle", "raison": "x"}, {"nom": "oracle", "raison": "y"}]}, "écarté deux fois"),
    ({"ecartes": [{"nom": "Oracle"}]}, "raison"), ({"criteres": {"couleur": "bleu"}}, "couleur")])
def test_choix_incoherent_refuse(p, change, attendu):  # noqa: F811
    pb = controler(p, moteur={**ARGUMENTE, **change})
    assert len(pb) == 1 and attendu in pb[0], pb


def test_moteurs_voisins_acceptes(p):  # noqa: F811
    voisins = [{"nom": n, "raison": "x"} for n in ("MariaDB", "Aurora PostgreSQL", "SQLite", "Azure SQL", "MySQL")]
    assert controler(p, moteur={**ARGUMENTE, "ecartes": voisins}) == []


def test_le_schema_ne_depend_pas_de_l_argumentation():
    from moteur import mld
    from test_parcours import DICO, MCD, REGLES
    assert mld.construire(DICO, REGLES, MCD, {**DECISIONS, "moteur": ARGUMENTE}) == mld.construire(DICO, REGLES, MCD, DECISIONS)
