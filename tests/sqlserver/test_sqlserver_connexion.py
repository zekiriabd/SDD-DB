import pytest

from moteur.sqlserver import connexion as cx
from moteur.sqlserver.connexion import (
    base_jetable, connecter, decouper_lots, executer_script)
from moteur.sqlserver.lecture import lire_structure


@pytest.fixture
def base():
    with base_jetable() as nom:
        yield nom


def _existe(nom):
    connexion = cx._ouvrir("master")
    try:
        return connexion.execute("SELECT DB_ID(?)", nom).fetchval() is not None
    finally:
        connexion.close()


def _tables(base):
    return [t["nom"] for t in lire_structure(base)["tables"]]


# Instance

def test_connexion_sur_l_instance_du_projet(base):
    connexion = connecter(base)
    try:
        locale, courante = connexion.execute(
            "SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int), DB_NAME()").fetchone()
    finally:
        connexion.close()
    assert cx.INSTANCE == r"(localdb)\SddModelisation"
    assert (locale, courante) == (1, base)


@pytest.mark.parametrize("nom", [
    "master",
    "MaBase",
    r"localhost\MSSQLSERVER",
    r"(localdb)\MSSQLLocalDB",
    "jetable_" + "0" * 32 + r";SERVER=(localdb)\MSSQLLocalDB",
    "jetable_" + "0" * 32 + "\n",
])
def test_autre_instance_ou_base_refusee_sans_connexion(nom, monkeypatch):
    def interdit(*args, **kwargs):
        pytest.fail("aucune connexion ne doit être tentée")
    monkeypatch.setattr(cx.pyodbc, "connect", interdit)
    for fonction in (connecter, lire_structure, lambda n: executer_script(n, "SELECT 1")):
        with pytest.raises(ValueError):
            fonction(nom)


# Cycle de vie de la base

def test_base_unique_puis_supprimee():
    with base_jetable() as a, base_jetable() as b:
        assert a != b
        assert a.startswith("jetable_") and b.startswith("jetable_")
        assert _existe(a) and _existe(b)
    assert not _existe(a) and not _existe(b)


def test_base_supprimee_apres_erreur_malgre_une_connexion_ouverte():
    with pytest.raises(RuntimeError, match="panne"):
        with base_jetable() as nom:
            ouverte = connecter(nom)
            ouverte.execute("CREATE TABLE T (Id int)")
            raise RuntimeError("panne")
    assert not _existe(nom)
    ouverte.close()


def test_base_supprimee_apres_erreur_sql():
    with base_jetable() as nom:
        assert executer_script(nom, "CREATE TABLE T (Id inconnu)")
    assert not _existe(nom)


# Séparateur GO

def test_go_separe_les_lots():
    script = "SELECT 1\r\nGO\r\n\r\n  go  \r\nSELECT 2\r\nGO"
    assert [(n, t.strip()) for n, t in decouper_lots(script)] == [
        (1, "SELECT 1"), (5, "SELECT 2")]


@pytest.mark.parametrize("lot", [
    "SELECT 'a\nGO\nb'",
    "SELECT 'l''été\nGO\n'",
    'SELECT 1 AS "a\nGO\nb"',
    "SELECT 1 AS [a]]\nGO\nb]",
    "/* a\nGO\n*/ SELECT 1",
    "/* a /* imbriqué */\nGO\n*/ SELECT 1",
    "SELECT 1 -- GO\nAS GO1",
])
def test_go_ignore_dans_chaine_identifiant_ou_commentaire(lot):
    assert decouper_lots(lot + "\nGO\nSELECT 2") == [
        (1, lot), (lot.count("\n") + 3, "SELECT 2")]


@pytest.mark.parametrize("lot", [
    "SELECT 1 -- l'apostrophe",
    "SELECT 1 /* l'apostrophe */",
    "SELECT '/*', '--', '['",
    "SELECT 5*/*c*/3",
])
def test_go_reconnu_apres_un_faux_delimiteur(lot):
    assert [t for _, t in decouper_lots(lot + "\nGO\nSELECT 2")] == [lot, "SELECT 2"]


def test_go_dans_une_chaine_sur_la_vraie_base(base):
    script = ("CREATE TABLE T (Texte varchar(20) DEFAULT 'a\nGO\nb')\n"
              "/*\nGO\n*/\nGO\nCREATE VIEW V AS SELECT Texte FROM T")
    assert executer_script(base, script) == []
    colonne = lire_structure(base)["tables"][0]["colonnes"][0]
    assert colonne["defaut"]["definition"] == "('a\nGO\nb')"


# Erreurs SQL

def test_erreurs_rendues_et_lots_suivants_executes(base):
    erreurs = executer_script(base, (
        "CREATE TABLE A (Id int)\nGO\n"
        "CREATE TABLE A (Id int)\nGO\n"
        "CREATE TABLE B (Id inconnu)\nGO\n"
        "CREATE TABLE C (Id int)"))
    assert [(e["lot"], e["ligne"], e["sqlstate"]) for e in erreurs] == [
        (2, 3, "42S01"), (3, 5, "42000")]
    assert "2714" in erreurs[0]["message"]
    assert "inconnu" in erreurs[1]["message"]
    assert _tables(base) == ["A", "C"]


def test_erreur_tardive_dans_un_lot_rendue(base):
    script = ("CREATE TABLE A (Id int); INSERT A VALUES (1); SELECT * FROM A; "
              "PRINT 'x'; SELECT 1/0;")
    erreurs = executer_script(base, script)
    assert len(erreurs) == 1 and "8134" in erreurs[0]["message"]


def test_transaction_laissee_ouverte_signalee_et_annulee(base):
    erreurs = executer_script(base, "BEGIN TRAN\nGO\nCREATE TABLE A (Id int)")
    assert len(erreurs) == 1 and "transaction" in erreurs[0]["message"]
    assert _tables(base) == []


def test_changement_de_base_arrete_le_script(base):
    erreurs = executer_script(base, "USE tempdb\nGO\nCREATE TABLE dbo.A (Id int)")
    assert len(erreurs) == 1 and "USE" in erreurs[0]["message"]
    connexion = cx._ouvrir("tempdb")
    try:
        assert connexion.execute("SELECT OBJECT_ID('dbo.A')").fetchval() is None
    finally:
        connexion.close()


def test_noexec_ne_fuit_pas_hors_du_script(base):
    assert executer_script(base, "SET NOEXEC ON\nGO\nCREATE TABLE A (Id int)") == []
    assert executer_script(base, "CREATE TABLE B (Id int)") == []
    assert _tables(base) == ["B"]
