"""Choix du moteur : justification, critères et moteurs écartés, facultatifs, montrés dans le dossier."""
import pytest

from moteur import approuver as validation, coherence, commun, dossier, generation
from test_decisions import controler
from test_parcours import DECISIONS, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401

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


def generer(p, **decisions):  # noqa: F811
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}, **decisions})
    generation.generer(p)


INDEX = [{"table": "ENT-002", "attributs": ["ATT-003"], "justification": "liste du matin"}]


def test_argumentaire_et_index_approuves(p, capsys, monkeypatch):  # noqa: F811
    """Ce qui justifie la base et les index est montré avant de valider, et le changer redemande une validation."""
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    m = {**ARGUMENTE, "nom": "autre", "saisi": "Firebird"}
    generer(p, moteur=m, index=INDEX)
    monkeypatch.setattr(validation.webbrowser, "open", lambda *_: True)
    validation.presenter(p, "mpd")
    s = capsys.readouterr().out
    for x in ("Déjà hébergé par l'équipe", "2 millions de lignes par an", "Oracle, écarté : coût des licences", "LIVRE (pages) : liste du matin"):
        assert x in s, x
    for change in ({"moteur": {**m, "justification": "autre raison"}}, {"moteur": {**m, "criteres": {}}}, {"moteur": {**m, "ecartes": []}},
                   {"index": [{**INDEX[0], "justification": "autre raison"}]}):
        generer(p, moteur=m, index=INDEX)
        approuver_avec_contenu(p)
        assert commun.a_approuver(p) == []
        generer(p, **{"moteur": m, "index": INDEX, **change})
        assert commun.a_approuver(p) == ["mpd"], change
        (ligne,) = coherence.impact(p)["mpd"]
        assert ligne.startswith(("choix du moteur", "index ENT-002")) and "modifié" in ligne, ligne


def approuver_avec_contenu(p):  # noqa: F811
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(v), "contenu": v} for k, v in commun.contenus(p).items()})


def test_ancienne_approbation_toujours_valide(p):  # noqa: F811
    """Approuvé avant que ces justifications soient couvertes : rien n'est redemandé tant que rien ne change."""
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    generer(p)
    assert [set(x) for x in commun.contenus(p)["mpd"][4:]] == [{"choix_par_defaut"}], "sans argumentaire, la forme ne change pas"
    generer(p, index=INDEX)
    avant = commun.contenus(p)
    avant["mpd"] = [*avant["mpd"][:4], {"choix_par_defaut": []}]
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(v), "contenu": v} for k, v in avant.items()})
    assert commun.a_approuver(p) == [] and coherence.impact(p) == {}
    generer(p, index=[{**INDEX[0], "attributs": ["ATT-002"]}])
    assert commun.a_approuver(p) == ["mpd"] and "index" in commun.contenus(p)["mpd"][4], "au premier changement, tout est couvert"


def test_le_schema_ne_depend_pas_de_l_argumentation():
    from moteur import mld
    from test_parcours import DICO, MCD, REGLES
    assert mld.construire(DICO, REGLES, MCD, {**DECISIONS, "moteur": ARGUMENTE}) == mld.construire(DICO, REGLES, MCD, DECISIONS)
