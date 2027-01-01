import json

import pytest

from moteur.sqlserver.connexion import base_jetable, executer_script
from moteur.sqlserver.lecture import lire_structure

SCRIPT = """
CREATE SCHEMA ventes
GO
CREATE TYPE dbo.CodeCourt FROM nvarchar(12) NOT NULL
GO
CREATE TABLE ventes.Commande (
    Annee smallint NOT NULL,
    Numero int NOT NULL,
    Client nvarchar(80) NOT NULL,
    Email varchar(120) NULL,
    Montant decimal(12, 3) NOT NULL CONSTRAINT DF_Commande_Montant DEFAULT 0,
    Creation datetime2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    Code char(4) NOT NULL,
    CONSTRAINT PK_Commande PRIMARY KEY CLUSTERED (Numero DESC, Annee),
    CONSTRAINT UQ_Commande_Code UNIQUE (Code, Annee),
    CONSTRAINT CK_Commande_Montant CHECK (Montant >= 0),
    CHECK (Annee > 2000)
)
GO
CREATE TABLE ventes.Ligne (
    Id bigint IDENTITY(100, 5) PRIMARY KEY,
    CommandeNumero int NULL,
    CommandeAnnee smallint NULL,
    ParentId bigint NULL REFERENCES ventes.Ligne (Id),
    Prix decimal(9, 2) NOT NULL,
    Quantite int NOT NULL,
    Total AS (Prix * Quantite) PERSISTED,
    Deux AS (Quantite * 2),
    CONSTRAINT FK_Ligne_Commande FOREIGN KEY (CommandeNumero, CommandeAnnee)
        REFERENCES ventes.Commande (Numero, Annee)
        ON DELETE CASCADE ON UPDATE SET NULL
)
GO
CREATE UNIQUE INDEX UX_Commande_Email ON ventes.Commande (Email)
    WHERE Email IS NOT NULL
CREATE INDEX IX_Commande_Client ON ventes.Commande (Client, Creation DESC)
    INCLUDE (Montant, Email)
GO
CREATE TRIGGER ventes.TR_Commande ON ventes.Commande AFTER UPDATE, INSERT AS RETURN
GO
CREATE TRIGGER ventes.TR_Commande_Inactif ON ventes.Commande AFTER DELETE AS RETURN
GO
DISABLE TRIGGER ventes.TR_Commande_Inactif ON ventes.Commande
GO
CREATE TRIGGER ventes.TR_Ligne ON ventes.Ligne INSTEAD OF INSERT AS RETURN
GO
CREATE TABLE dbo.Types (
    A nvarchar(max), B varbinary(max), C varchar(max), D nchar(7), E binary(16),
    F time(2), G datetimeoffset(5), H datetime2, I numeric(20, 6), J float, K real,
    L xml, M geography, N uniqueidentifier, O rowversion, P datetime, Q bit,
    R smalldatetime, S money, T date, U dbo.CodeCourt, V sysname, W ntext
)
GO
CREATE TABLE dbo.SansIndex (Id int)
GO
ALTER TABLE ventes.Ligne NOCHECK CONSTRAINT FK_Ligne_Commande
GO
CREATE VIEW dbo.UneVue AS SELECT Id FROM dbo.SansIndex
"""


def _construire(script):
    with base_jetable() as base:
        assert executer_script(base, script) == []
        return lire_structure(base)


@pytest.fixture(scope="module")
def structure():
    return _construire(SCRIPT)


@pytest.fixture(scope="module")
def tables(structure):
    return {f"{t['schema']}.{t['nom']}": t for t in structure["tables"]}


@pytest.fixture(scope="module")
def commande(tables):
    return tables["ventes.Commande"]


@pytest.fixture(scope="module")
def ligne(tables):
    return tables["ventes.Ligne"]


def _colonnes(table):
    return {c["nom"]: c for c in table["colonnes"]}


def test_tables_triees_sans_les_vues(tables):
    assert list(tables) == ["dbo.SansIndex", "dbo.Types", "ventes.Commande", "ventes.Ligne"]


def test_types_avec_longueur_et_precision(tables):
    assert [c["type"] for c in tables["dbo.Types"]["colonnes"]] == [
        "nvarchar(max)", "varbinary(max)", "varchar(max)", "nchar(7)", "binary(16)",
        "time(2)", "datetimeoffset(5)", "datetime2(7)", "numeric(20,6)", "float", "real",
        "xml", "geography", "uniqueidentifier", "timestamp", "datetime", "bit",
        "smalldatetime", "money", "date", "nvarchar(12)", "nvarchar(128)", "ntext"]
    assert _colonnes(tables["dbo.Types"])["U"]["type_alias"] == "dbo.CodeCourt"


def test_colonne_complete_dans_l_ordre_de_la_table(commande):
    assert [c["nom"] for c in commande["colonnes"]] == [
        "Annee", "Numero", "Client", "Email", "Montant", "Creation", "Code"]
    assert commande["colonnes"][4] == {
        "nom": "Montant", "type": "decimal(12,3)", "type_alias": None, "null": False,
        "defaut": {"nom": "DF_Commande_Montant", "definition": "((0))"},
        "identity": None, "calculee": None}
    assert _colonnes(commande)["Email"]["null"] is True
    assert _colonnes(commande)["Creation"]["defaut"] == {
        "nom": None, "definition": "(sysutcdatetime())"}


def test_identity_et_colonnes_calculees(ligne):
    colonnes = _colonnes(ligne)
    assert colonnes["Id"]["identity"] == {"depart": 100, "increment": 5}
    assert colonnes["Total"]["calculee"] == {
        "definition": "([Prix]*[Quantite])", "persistee": True}
    assert colonnes["Deux"]["calculee"] == {
        "definition": "([Quantite]*(2))", "persistee": False}


def test_cle_primaire(commande, ligne, tables):
    assert commande["cle_primaire"] == {
        "nom": "PK_Commande", "type": "CLUSTERED",
        "colonnes": [{"nom": "Numero", "sens": "DESC"}, {"nom": "Annee", "sens": "ASC"}]}
    assert ligne["cle_primaire"]["nom"] is None    # nom généré par SQL Server
    assert tables["dbo.SansIndex"]["cle_primaire"] is None


def test_cles_etrangeres_composites_et_actions(ligne):
    assert ligne["cles_etrangeres"] == [
        {"nom": None, "colonnes": ["ParentId"],
         "schema_cible": "ventes", "table_cible": "Ligne", "colonnes_cibles": ["Id"],
         "on_delete": "NO ACTION", "on_update": "NO ACTION", "active": True},
        {"nom": "FK_Ligne_Commande", "colonnes": ["CommandeNumero", "CommandeAnnee"],
         "schema_cible": "ventes", "table_cible": "Commande",
         "colonnes_cibles": ["Numero", "Annee"],
         "on_delete": "CASCADE", "on_update": "SET NULL", "active": False}]


def test_contrainte_unique_distincte_des_index(commande):
    assert commande["uniques"] == [{
        "nom": "UQ_Commande_Code", "type": "NONCLUSTERED",
        "colonnes": [{"nom": "Code", "sens": "ASC"}, {"nom": "Annee", "sens": "ASC"}]}]


def test_index_filtre_inclusions_et_sens(commande):
    assert commande["index"] == [
        {"nom": "IX_Commande_Client", "type": "NONCLUSTERED",
         "colonnes": [{"nom": "Client", "sens": "ASC"}, {"nom": "Creation", "sens": "DESC"}],
         "unique": False, "filtre": None, "incluses": ["Email", "Montant"], "actif": True},
        {"nom": "UX_Commande_Email", "type": "NONCLUSTERED",
         "colonnes": [{"nom": "Email", "sens": "ASC"}],
         "unique": True, "filtre": "([Email] IS NOT NULL)", "incluses": [], "actif": True}]


def test_checks(commande):
    assert commande["checks"] == [
        {"nom": None, "definition": "([Annee]>(2000))", "active": True},
        {"nom": "CK_Commande_Montant", "definition": "([Montant]>=(0))", "active": True}]


def test_triggers(commande, ligne):
    assert commande["triggers"] == [
        {"nom": "TR_Commande", "evenements": ["INSERT", "UPDATE"],
         "instead_of": False, "actif": True},
        {"nom": "TR_Commande_Inactif", "evenements": ["DELETE"],
         "instead_of": False, "actif": False}]
    assert ligne["triggers"] == [
        {"nom": "TR_Ligne", "evenements": ["INSERT"], "instead_of": True, "actif": True}]


def test_json_identique_pour_deux_bases_de_meme_structure(structure):
    autre = _construire("CREATE TABLE dbo.Provisoire (Id int)\nGO\n" + SCRIPT
                        + "\nGO\nDROP TABLE dbo.Provisoire")
    assert json.dumps(autre) == json.dumps(structure)


def test_base_vide():
    assert _construire("") == {"tables": []}
