"""Ce que l'analyseur tire d'un corps SQL : tables, erreurs, appels, confiance. Porté de SDD_Pro."""
import pytest

from sdd_reverse.sql_body_analyzer import analyze_routine, complexity_reasons, confidence_signal, object_leaf, proc_complexity, raise_lines

INSERER = """\
CREATE PROCEDURE dbo.usp_Contact_Insert
    @Name nvarchar(100),
    @Email nvarchar(200),
    @ContactId int OUTPUT
AS
BEGIN
    IF EXISTS (SELECT 1 FROM Contacts WHERE Email = @Email)
        RAISERROR('Duplicate email', 16, 1);
    BEGIN TRAN;
    INSERT INTO Contacts (Name, Email) VALUES (@Name, @Email);
    SET @ContactId = SCOPE_IDENTITY();
    COMMIT;
END
"""
DYNAMIQUE = """\
CREATE PROCEDURE dbo.usp_Dyn @filtre nvarchar(max) AS
BEGIN
  DECLARE @sql NVARCHAR(MAX) = 'INSERT INTO dbo.AuditSecret(x) VALUES(1)' + @filtre;
  EXEC sp_executesql @sql;
  SELECT * FROM dbo.VraieTable;
END"""
LISTE = "CREATE PROCEDURE dbo.usp_List AS\nBEGIN\n  SELECT Id, Name FROM Contacts ORDER BY Name;\nEND\n"


def feuilles(noms):
    """Noms courts en minuscules : « dbo.X » compte encore comme X présent."""
    return {object_leaf(n).lower() for n in noms}


def appels(corps, nom="dbo.appelant"):
    s = analyze_routine(nom, corps)
    return set(s["calls"]) | set(s["callsInferred"])


def test_insertion_gardee():
    s = analyze_routine("dbo.usp_Contact_Insert", INSERER)
    assert s["tablesWritten"] == ["Contacts"] and s["branches"] >= 1 and s["raises"] == ["RAISERROR"] and s["hasTransaction"] and not s["dynamicSql"]
    assert {p["name"]: p["output"] for p in s["params"]} == {"@Name": False, "@Email": False, "@ContactId": True}
    assert confidence_signal(s, "high") == "high" and confidence_signal(analyze_routine("x", ""), "high") == "low"


def test_sql_dynamique_jamais_pris_pour_du_sql_ecrit():
    s = analyze_routine("dbo.usp_Dyn", DYNAMIQUE)
    assert "auditsecret" not in feuilles(s["tablesWritten"]) and s["tablesRead"] == ["dbo.VraieTable"]
    assert s["dynamicSql"] and confidence_signal(s, "high") == "medium" and s["calls"] == []      # sp_executesql est au moteur


@pytest.mark.parametrize("corps, ecrites", [
    ("IF 1=0 RAISERROR('DELETE FROM Users is forbidden', 16, 1);\nUPDATE dbo.Compte SET solde = 0;", ["dbo.Compte"]),
    ("PRINT 'it''s a test with UPDATE Foo inside';\nDELETE FROM dbo.Tampon;", ["dbo.Tampon"]),
    ("-- INSERT INTO dbo.Vieux(a) VALUES (1)\n/* DELETE FROM dbo.Mort */ INSERT INTO dbo.T(a) VALUES (1);", ["dbo.T"])])
def test_textes_et_commentaires_ignores(corps, ecrites):
    assert analyze_routine("dbo.x", f"CREATE PROCEDURE dbo.x AS\nBEGIN\n{corps}\nEND")["tablesWritten"] == ecrites


@pytest.mark.parametrize("sql, lues, ecrites", [
    ("INSERT INTO ventes.Orders(id) SELECT id FROM dbo.Orders", ["dbo.Orders"], ["ventes.Orders"]),      # deux schémas, deux tables
    ("SELECT * FROM Contacts", ["Contacts"], []),                                                       # aucun « dbo. » inventé
    ("SELECT * FROM Liee.dbo.Orders", ["Liee.dbo.Orders"], []),
    ("SELECT * FROM [dbo] . [Orders]", ["dbo.Orders"], []),
    ("SELECT * FROM dbo.Orders o JOIN DBO.ORDERS p ON p.id = o.id", ["dbo.Orders"], []),
    ("SELECT * FROM dbo.Clients c JOIN dbo.Regions r ON r.id = c.rid", ["dbo.Clients", "dbo.Regions"], []),
    ("INSERT INTO dbo.Suivi(id) SELECT id FROM inserted", [], ["dbo.Suivi"])])                          # pseudo-table de trigger
def test_noms_de_tables(sql, lues, ecrites):
    s = analyze_routine("x", f"CREATE PROC x AS {sql}")
    assert (s["tablesRead"], s["tablesWritten"]) == (lues, ecrites)


# --- erreurs levées ------------------------------------------------------------------------------
@pytest.mark.parametrize("niveau", ["NOTICE", "INFO", "LOG", "DEBUG", "WARNING", "notice"])
def test_message_postgresql_n_est_pas_une_erreur(niveau):
    corps = f"BEGIN\n  RAISE {niveau} 'ligne %', 1;\nEND"
    assert analyze_routine("f", corps)["raises"] == [] and raise_lines(corps) == []


@pytest.mark.parametrize("ordre", ["RAISE EXCEPTION 'non'", "RAISE 'non'", "RAISE", "THROW 50001, 'non', 1", "RAISERROR('non', 16, 1)",
                                   "SIGNAL SQLSTATE '45000'", "RAISE_APPLICATION_ERROR(-20001, 'non')", "raise notes_invalides"])
def test_lignes_des_erreurs(ordre):
    corps = f"BEGIN\n  -- THROW en commentaire\n  /* RAISE\n  */ PRINT 'RAISERROR';\n  {ordre};\nEND"
    assert raise_lines(corps) == [5] and len(analyze_routine("f", corps)["raises"]) == 1


def test_lignes_sans_corps():
    assert raise_lines("") == raise_lines(None) == []


# --- appels --------------------------------------------------------------------------------------
@pytest.mark.parametrize("corps, attendus", [
    ("CREATE PROCEDURE a() BEGIN CALL spB(1,2); END", {"spB"}), ("BEGIN PERFORM fnB(1); END", {"fnB"}),
    ("EXEC dbo.usp_Fils(1);", {"dbo.usp_Fils"}), ("EXECUTE @rc = dbo.usp_X @a;", {"dbo.usp_X"}),
    ("CREATE OR REPLACE PROCEDURE p(x NUMBER) IS BEGIN pkg_util.faire(1); END;", {"pkg_util.faire"}),
    ("CREATE OR REPLACE PROCEDURE p IS v NUMBER; BEGIN v := fn_taux(1); END;", {"fn_taux"}),
    ("CREATE PROCEDURE dbo.x AS BEGIN SELECT dbo.fnTva(Montant) FROM dbo.Orders; END", {"dbo.fnTva"}),
    ("WITH EXECUTE AS OWNER BEGIN EXEC dbo.usp_Y END", {"dbo.usp_Y"}), ("execute as caller; EXEC dbo.usp_Z", {"dbo.usp_Z"})])
def test_nom_de_l_appele_entier(corps, attendus):
    assert appels(corps) == attendus


@pytest.mark.parametrize("corps", [
    "WITH EXECUTE AS 'dbo' AS BEGIN SELECT 1 END", "execute as caller; SELECT 1", "WITH EXECUTE AS OWNER BEGIN SELECT 1 END", "EXEC AS LOGIN = 'sa'",
    "EXEC sp_executesql @sql;", "CREATE PROCEDURE dbo.appelant(@a int) AS BEGIN SELECT 1; END",
    "CREATE PROCEDURE dbo.z(@a int) AS BEGIN IF EXISTS(SELECT 1 FROM dbo.U WHERE Id = CONVERT(varchar(10), @a)) RAISERROR('x', 16, 1); "
    "SELECT ISNULL(MAX(Total), 0) FROM dbo.Orders; END"])
def test_faux_appels(corps):
    assert appels(corps) == set()


@pytest.mark.parametrize("corps", ["EXEC(@sql);", "BEGIN EXECUTE IMMEDIATE 'select 1 from dual'; END;", "BEGIN EXECUTE format('select %I', t); END"])
def test_sql_dynamique_signale_sans_appele(corps):
    assert analyze_routine("p", corps)["dynamicSql"] is True and appels(corps) == set()


# --- lignes, ampleur, fusion ---------------------------------------------------------------------
@pytest.mark.parametrize("corps, n", [("", 0), ("SELECT 1", 1), ("SELECT 1\n", 1), ("a\nb\n", 2), ("a\r\nb\r\n", 2), ("a\nb", 2), ("\n", 1)])
def test_nombre_de_lignes_celui_du_fichier(corps, n):
    """Une ligne de trop, et chaque preuve viserait après la fin du fichier."""
    assert analyze_routine("x", corps)["lineCount"] == n == len(corps.splitlines())


@pytest.mark.parametrize("corps, verdict", [
    (LISTE, "simple"), (INSERER, "complex"), (DYNAMIQUE, "complex"),
    ("CREATE PROCEDURE dbo.etl AS\nBEGIN\n" + "\n".join(f"INSERT INTO dbo.T{i}(id) SELECT id FROM dbo.S{i};" for i in range(40)) + "\nEND", "complex"),
    ("CREATE PROCEDURE dbo.poster AS\nBEGIN\nBEGIN TRAN;\nINSERT INTO dbo.Journal(id) VALUES(1);\nCOMMIT;\nEND", "complex")])
def test_trivial_ou_a_analyser(corps, verdict):
    assert proc_complexity(analyze_routine("x", corps)) == verdict


def test_raisons_dites_et_corps_illisible_sans_ia():
    r = complexity_reasons(analyze_routine("x", INSERER))
    assert any(x.startswith("branches=") for x in r) and "raises=RAISERROR" in r and proc_complexity({"encrypted": True}) == "simple"


def test_fusion_qui_supprime():
    base = "MERGE INTO dbo.P AS c USING #s AS s ON c.Id = s.Id WHEN MATCHED THEN UPDATE SET c.Prix = s.Prix"
    s, sans = (analyze_routine("x", base + fin) for fin in (" WHEN NOT MATCHED BY SOURCE THEN DELETE;", ";"))
    assert s["mergeDeleteBySource"] is True and "MERGE_DELETE" in s["writeKinds"] and sans["mergeDeleteBySource"] is False


def test_output_rendu_a_l_appelant_ou_garde():
    rendu, garde = (analyze_routine("x", f"INSERT INTO dbo.O (U)\nOUTPUT inserted.Id{into}\nVALUES (@U);") for into in ("", " INTO @ids"))
    assert rendu["outputContract"] is True and garde["outputContract"] is False
