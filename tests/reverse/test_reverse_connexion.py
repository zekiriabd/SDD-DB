"""Chaîne de connexion et ouverture de session, avec de faux pilotes : aucune base, aucun réseau. Porté de SDD_Pro."""
import sys
import types
from types import SimpleNamespace

import pytest

from sdd_reverse import db_introspect as dbi
from sdd_reverse.conn_string import ConnStringError, DbConfig, parse_connection_string as analyser
from sdd_reverse.dialects import get_dialect
from sdd_reverse_scripts.reverse_proc_introspect import refuser_secret

MDP = "s3cret"


# --- mot de passe en argument --------------------------------------------------------------------
@pytest.mark.parametrize("chaine", [
    "Server=h;Database=d;User ID=u;Password=Fake2002.;", "Server=h;Database=d;Uid=u;Pwd=x;", "postgresql://u:secret@h:5432/db",
    "jdbc:sqlserver://h;databaseName=d;user=u;password=x", "jdbc:postgresql://h/db?user=u&password=x", "scott/tiger@db:1521/ORCL",
    "host=h dbname=d user=u password=x"])
def test_mot_de_passe_en_argument_refuse(chaine):
    with pytest.raises(ConnStringError) as exc:
        refuser_secret(chaine)
    assert "~/.sddm/connexions.env" in str(exc.value) and "Fake2002" not in str(exc.value)


@pytest.mark.parametrize("chaine", ["Server=h;Database=d;Trusted_Connection=yes;", "postgresql://h:5432/db", "mysql://u@h/b", "db:1521/ORCL"])
def test_chaine_sans_mot_de_passe_acceptee(chaine):
    assert refuser_secret(chaine) == chaine


# --- formats reconnus ----------------------------------------------------------------------------
@pytest.mark.parametrize("chaine, attendu", [
    ("Server=tcp:h,1433;Initial Catalog=d;User Id=u;Password=p", ("sqlserver", "h", "1433", "d", "u", "p")),
    (r"Server=(localdb)\Essai;Database=d;Trusted_Connection=yes", ("sqlserver", r"(localdb)\Essai", "", "d", "", "")),
    ("Driver={ODBC Driver 18 for SQL Server};Server=h;Database=d;Uid=u;Pwd=p", ("sqlserver", "h", "", "d", "u", "p")),
    ("jdbc:postgresql://h:5432/d?user=u&password=p", ("postgresql", "h", "5432", "d", "u", "p")),
    ("jdbc:sqlserver://h:1433;databaseName=d;user=u;password=p", ("sqlserver", "h", "1433", "d", "u", "p")),
    ("jdbc:oracle:thin:@h:1521/d", ("oracle", "h", "1521", "d", "", "")), ("u/p@h:1521/d", ("oracle", "h", "1521", "d", "u", "p")),
    ("u/p@//h:1521/d", ("oracle", "h", "1521", "d", "u", "p")),
    ("postgresql://u:p%40%2F@h:5433/d", ("postgresql", "h", "5433", "d", "u", "p@/")), ("mariadb://u:p@h/d", ("mysql", "h", "", "d", "u", "p")),
    ("host=h port=5432 dbname=d user=u password='p q'", ("postgresql", "h", "5432", "d", "u", "p q")),
    ('Data Source=h;Initial Catalog=d;User Id=u;Password="p;q=1"', ("sqlserver", "h", "", "d", "u", "p;q=1"))])
def test_formats(chaine, attendu):
    c = analyser(chaine).to_db_config()
    assert (c.db_type, c.host, c.port, c.name, c.user, c.password) == attendu
    if c.password:
        assert c.password not in c.masked().split("password=")[1] and "***" in c.masked() and repr(c.password) not in repr(c)


@pytest.mark.parametrize("chaine, dit", [
    ("", "ERREUR"), ("n'importe quoi", "ERREUR"), (f"Server=h;User Id=u;Password={MDP}", "database"), (f"Server=h;Database=d;Uid=u;Pwd={MDP}", "--type"),
    (f"mysql://u:{MDP}/x@h/b", "%2F"), (f"postgresql://u:{MDP}#x@h/b", "%23"), (f"mysql://u:12/{MDP}@h/b", "%2F")])
def test_chaine_refusee_sans_citer_le_mot_de_passe(chaine, dit):
    with pytest.raises(ConnStringError) as exc:
        analyser(chaine)
    assert (dit == "ERREUR" or dit in str(exc.value)) and MDP not in str(exc.value)


def test_moteur_donne_a_part_et_configuration_incomplete():
    assert analyser("Server=h;Database=d", db_type_hint="mysql").db_type == "mysql"
    with pytest.raises(ConnStringError):
        DbConfig(db_type="mysql", host="h").require_complete()


# --- chaîne donnée au pilote ---------------------------------------------------------------------
def composer(moteur="sqlserver", **k):
    return dbi.compose_connection_string(SimpleNamespace(**{"host": "dbhost", "port": "", "name": "AppDb", "user": "ro", "password": MDP,
                                                           "db_type": moteur, **k}), get_dialect(moteur))


@pytest.mark.parametrize("moteur, champs, morceau", [
    ("sqlserver", {"password": "a;Database=master"}, "PWD={a;Database=master};"), ("sqlserver", {"password": "x}y"}, "PWD={x}}y};"),
    ("sqlserver", {}, "PWD=s3cret;"), ("sqlserver", {}, "SERVER=dbhost;"), ("sqlserver", {"port": "1444"}, "SERVER=dbhost,1444;"),
    ("sqlserver", {"user": ""}, "Trusted_Connection=yes;"), ("postgresql", {"password": "a b'c"}, "password='a b\\'c'"),
    ("postgresql", {}, "port=5432"), ("mysql", {}, "port=3306"), ("oracle", {}, "ro/s3cret@dbhost:1521/AppDb")])
def test_valeurs_protegees_selon_le_pilote(moteur, champs, morceau):
    assert morceau in composer(moteur, **champs)


def test_mysql_refuse_le_point_virgule_sans_le_citer():
    with pytest.raises(dbi.ReverseDbError) as exc:
        composer("mysql", password="a;bcd")
    assert "a;bcd" not in str(exc.value)


@pytest.mark.parametrize("presents, choisi", [
    (["ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"], "18"), (["SQL Server", "ODBC Driver 17 for SQL Server"], "17"), ([], "18")])
def test_pilote_odbc_le_plus_recent(monkeypatch, presents, choisi):
    monkeypatch.setitem(sys.modules, "pyodbc", SimpleNamespace(drivers=lambda: presents))
    assert composer().startswith(f"DRIVER={{ODBC Driver {choisi} for SQL Server}};")


# --- session -------------------------------------------------------------------------------------
class Session:
    """Fausse connexion : le curseur refuse tout si `casse`."""
    def __init__(self, casse=True):
        self.casse, self.trace = casse, []

    def cursor(self):
        return self

    def execute(self, sql, *_):
        self.trace.append(sql)
        if self.casse:
            raise RuntimeError("non pris en charge")

    def rollback(self):
        self.trace.append("rollback")

    def close(self):
        self.trace.append("close")


def test_refus_du_mode_lecture_seule_signale(capsys):
    dbi._harden_session(Session(), "SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
    assert "session pragma refused" in capsys.readouterr().err


def test_lecture_annulee_puis_fermee_meme_en_erreur(monkeypatch, tmp_path):
    s = Session()
    monkeypatch.setattr(dbi, "connect", lambda *_a, **_k: s)
    with pytest.raises(RuntimeError):
        dbi.introspect(DbConfig(db_type="sqlserver", host="h", name="d"), tmp_path, with_schema=False)
    assert s.trace[-2:] == ["rollback", "close"] and len(s.trace) == 3 and not list(tmp_path.iterdir())


@pytest.fixture
def mysql(monkeypatch):
    def poser(connect):
        c = types.ModuleType("mysql.connector")
        c.connect = connect
        p = types.ModuleType("mysql")
        p.connector = c
        monkeypatch.setitem(sys.modules, "mysql", p)
        monkeypatch.setitem(sys.modules, "mysql.connector", c)
    return poser


def test_mysql_cles_inconnues_ecartees_et_synonymes(mysql, capsys):
    vu = {}
    mysql(lambda **k: vu.update(k) or Session(False))
    dbi._connect_mysql("host=h;port=3307;db=App;user=u;password=s3cret;sslmode=require;Encrypt=yes")
    assert vu == {"host": "h", "port": 3307, "user": "u", "password": MDP, "database": "App", "connect_timeout": 10}
    err = capsys.readouterr().err
    assert "sslmode" in err and "Encrypt" in err and MDP not in err


@pytest.mark.parametrize("exc, classe", [
    (TypeError("argument inattendu 'database'"), "[REVERSE_DB_CONNECT_FAILED]"), (RuntimeError("Can't connect to MySQL server on 'h'"), "[REVERSE_DB_UNREACHABLE]"),
    (RuntimeError("(28000) Access denied"), "[REVERSE_DB_AUTH_FAILED]")])
def test_mysql_erreurs_classees(mysql, exc, classe):
    def connect(**_):
        raise exc
    mysql(connect)
    with pytest.raises(dbi.ReverseDbError) as e:
        dbi._connect_mysql(f"host=h;database=App;user=u;password={MDP}")
    assert e.value.error_class == classe and MDP not in str(e.value)
