"""Base existante : script contrôlé avant toute exécution, joué sur une base jetable, rendu en brouillon."""
import copy
import json
from contextlib import nullcontext

import pytest

from moteur import commun, controles, conversion, dialectes, legacy, legacy_sql, projet as pilote
from moteur.dialectes.base import BaseIndisponible
from test_conversion_documents import classer, deposer
from test_harness import hook
from test_parcours import DICO, ecrire, etape, p  # noqa: F401

SQL = {
    "sqlserver": """USE [Vente]
GO
/****** Object:  Table [dbo].[Client] ******/
SET ANSI_NULLS ON
GO
CREATE TABLE [dbo].[Client](
	[Id] [int] IDENTITY(1,1) NOT NULL,
	[Email] [nvarchar](100) NOT NULL, -- l'adresse
 CONSTRAINT [PK_Client] PRIMARY KEY CLUSTERED ([Id] ASC) WITH (PAD_INDEX = OFF) ON [PRIMARY]
) ON [PRIMARY]
GO
CREATE TABLE [dbo].[Commande]([Numero] [varchar](10) NOT NULL PRIMARY KEY, [ClientId] [int] NOT NULL, [ParrainId] [int] NULL, [Montant] [decimal](10, 2) NULL)
CREATE TABLE [dbo].[Fiche]([ClientId] [int] NOT NULL UNIQUE, [Notes] [xml] NULL)
GO
ALTER TABLE [dbo].[Commande]  WITH CHECK ADD  CONSTRAINT [FK1] FOREIGN KEY([ClientId]) REFERENCES [dbo].[Client] ([Id])
ALTER TABLE [dbo].[Commande]  WITH CHECK ADD  CONSTRAINT [FK2] FOREIGN KEY([ParrainId]) REFERENCES [dbo].[Client] ([Id])
ALTER TABLE [dbo].[Fiche]  WITH CHECK ADD  CONSTRAINT [FK3] FOREIGN KEY([ClientId]) REFERENCES [dbo].[Client] ([Id]) ON DELETE CASCADE
GO
""",
    "postgresql": """SET client_encoding = 'UTF8';
SELECT pg_catalog.set_config('search_path', '', false);
CREATE TABLE public.client (id integer NOT NULL, email character varying(100) NOT NULL);
CREATE SEQUENCE public.client_id_seq AS integer START WITH 1;
ALTER TABLE ONLY public.client ALTER COLUMN id SET DEFAULT nextval('public.client_id_seq'::regclass);
CREATE TABLE public.commande (numero character varying(10) PRIMARY KEY, clientid integer NOT NULL, parrainid integer, montant numeric(10,2));
CREATE TABLE public.fiche (clientid integer NOT NULL, notes jsonb);
ALTER TABLE ONLY public.client ADD CONSTRAINT client_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.fiche ADD CONSTRAINT fiche_u UNIQUE (clientid);
ALTER TABLE ONLY public.commande ADD CONSTRAINT fk1 FOREIGN KEY (clientid) REFERENCES public.client(id);
ALTER TABLE ONLY public.commande ADD CONSTRAINT fk2 FOREIGN KEY (parrainid) REFERENCES public.client(id);
ALTER TABLE ONLY public.fiche ADD CONSTRAINT fk3 FOREIGN KEY (clientid) REFERENCES public.client(id) ON DELETE CASCADE;
COMMENT ON TABLE public.client IS 'Les clients';
""",
    "mysql": """/*!40101 SET NAMES utf8mb4 */;
CREATE TABLE `commande` (`numero` varchar(10) NOT NULL, `clientid` int NOT NULL, `parrainid` int DEFAULT NULL, `montant` decimal(10,2) DEFAULT NULL,
  PRIMARY KEY (`numero`), KEY `k` (`clientid`),
  CONSTRAINT `fk1` FOREIGN KEY (`clientid`) REFERENCES `client` (`id`), CONSTRAINT `fk2` FOREIGN KEY (`parrainid`) REFERENCES `client` (`id`)) ENGINE=InnoDB;
CREATE TABLE `client` (`id` int NOT NULL AUTO_INCREMENT, `email` varchar(100) NOT NULL, PRIMARY KEY (`id`)) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4;
CREATE TABLE `fiche` (`clientid` int NOT NULL, `notes` json, UNIQUE KEY `u` (`clientid`),
  CONSTRAINT `fk3` FOREIGN KEY (`clientid`) REFERENCES `client` (`id`) ON DELETE CASCADE) ENGINE=InnoDB;
""",
    "oracle": """SET DEFINE OFF
CREATE TABLE "CLIENT" ("ID" NUMBER(10,0) GENERATED ALWAYS AS IDENTITY, "EMAIL" VARCHAR2(100 CHAR) NOT NULL, CONSTRAINT "PK1" PRIMARY KEY ("ID"));
CREATE TABLE "COMMANDE" ("NUMERO" VARCHAR2(10 CHAR), "CLIENTID" NUMBER(10,0) NOT NULL, "PARRAINID" NUMBER(10,0), "MONTANT" NUMBER(10,2), CONSTRAINT "PK2" PRIMARY KEY ("NUMERO"));
CREATE TABLE "FICHE" ("CLIENTID" NUMBER(10,0) NOT NULL, "NOTES" XMLTYPE, CONSTRAINT "U3" UNIQUE ("CLIENTID"));
ALTER TABLE "COMMANDE" ADD CONSTRAINT "FK1" FOREIGN KEY ("CLIENTID") REFERENCES "CLIENT" ("ID");
ALTER TABLE "COMMANDE" ADD CONSTRAINT "FK2" FOREIGN KEY ("PARRAINID") REFERENCES "CLIENT" ("ID");
ALTER TABLE "FICHE" ADD CONSTRAINT "FK3" FOREIGN KEY ("CLIENTID") REFERENCES "CLIENT" ("ID") ON DELETE CASCADE
/
"""}
T = "CREATE TABLE t (a int);\n"


class FausseBase:
    """Rend une structure donnée, sans rien exécuter."""
    def __init__(self, lu):
        self.lu, self.joue = lu, []

    def executer(self, script):
        self.joue.append(script)
        return []

    def lire(self):
        return self.lu


def table(colonnes, **k):
    return {"colonnes": colonnes, "pk": [], "uniques": [], "fks": [], "checks": [], "index": [], "triggers": [], **k}


def interdit():
    raise AssertionError("aucune base ne doit s'ouvrir")


def jouer(moteur, script):
    try:
        return legacy.brouillon([("SRC-001", moteur, script)])
    except BaseIndisponible as exc:
        pytest.skip(str(exc))


# --- un script .sql est un texte vérifiable -----------------------------------------------------
@pytest.mark.parametrize("codage", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "cp1252"])
def test_citation_d_un_script_quel_que_soit_l_encodage(p, codage):  # noqa: F811
    deposer(p, "documents/base.sql").write_bytes("CREATE TABLE Prêt (\r\n  Durée int NOT NULL\r\n)".encode(codage))
    classer(p)
    sources = commun.charger(p, "cadrage")["sources"]
    conversion.convertir_projet(p, sources)
    assert conversion.reste_a_convertir(p, sources) == [] and conversion.refus(p) == []
    ref = next(s["id"] for s in sources if s["chemin"].endswith(".sql"))
    x = {"id": "ATT-001", "sources": [{"type": "source", "ref": ref, "citation": "Durée int NOT NULL"}]}
    assert controles._sources(p, [x], *controles._references(p)) == []
    x["sources"][0]["citation"] = "Durée int NULL"
    assert "introuvable" in controles._sources(p, [x], *controles._references(p))[0]


# --- refus avant toute exécution ------------------------------------------------------------------
@pytest.mark.parametrize("moteur, suite, attendu", [
    ("sqlserver", "INSERT INTO t VALUES ('Dupont', 12)", "données"),
    ("sqlserver", "CREATE TABLE u(b int) INSERT u SELECT 1", "données"),
    ("sqlserver", "SHUTDOWN", "SHUTDOWN"), ("sqlserver", "EXEC xp_cmdshell 'dir'", "xp_cmdshell"),
    ("sqlserver", "CREATE TABLE master.dbo.u (a int)", "autre base"), ("sqlserver", "CREATE TABLE master..u (a int)", "autre base"),
    ("sqlserver", "CREATE TRIGGER g ON t AFTER INSERT AS PRINT 1", "TRIGGER"), ("sqlserver", "DROP DATABASE x", "DROP"),
    ("sqlserver", "ALTER TABLE t DROP COLUMN a", "ALTER TABLE"), ("sqlserver", "EXEC sp_addextendedproperty 'a','b' DROP TABLE t", "DROP"),
    ("postgresql", "COPY t FROM stdin;", "données"), ("postgresql", "CREATE TABLE u AS SELECT 1;", "CREATE TABLE u"),
    ("postgresql", "CREATE TABLE u AS TABLE t;", "CREATE TABLE u"), ("postgresql", "DO $$ BEGIN DELETE FROM t; END $$;", "DO"),
    ("postgresql", "ALTER TABLE t ADD b int, DROP COLUMN a;", "ALTER TABLE"), ("postgresql", "SELECT pg_catalog.set_config('role', 'x', false);", "SELECT"),
    ("postgresql", "CREATE EXTENSION dblink;", "EXTENSION"), ("postgresql", "DELETE FROM t;", "données"),
    ("mysql", "/*!50000 INSERT INTO t VALUES (1) */;", "données"), ("mysql", "CREATE TABLE autre.u (a int);", "autre base"),
    ("mysql", "CREATE TABLE u (a int) ENGINE=FEDERATED CONNECTION='mysql://serveur/base';", "CREATE TABLE u"),
    ("mysql", "DROP TABLE IF EXISTS t;", "DROP"), ("mysql", "LOAD DATA INFILE 'x' INTO TABLE t;", "données"),
    ("oracle", "INSERT INTO t VALUES (1);", "données"), ("oracle", "BEGIN NULL; END;\n/\n", "BEGIN"),
    ("oracle", "CREATE DATABASE LINK l CONNECT TO x IDENTIFIED BY y;", "CREATE DATABASE")])
def test_refuse_sans_rien_executer(moteur, suite, attendu):
    with pytest.raises(legacy_sql.ScriptRefuse) as exc:
        legacy.brouillon([("SRC-001", moteur, T + suite)], interdit)
    message = str(exc.value)
    assert attendu in message and "ligne 2" in message and "rien n'a été exécuté" in message
    assert "Dupont" not in message and "Exporte la structure seule" in message, "un refus ne recopie aucune donnée"


@pytest.mark.parametrize("moteur, script", [
    ("postgresql", "CREATE TABLE t (a text DEFAULT 'INSERT INTO x; DROP TABLE t');"), ("mysql", "CREATE TABLE t (a int COMMENT 'l\\'INSERT; ici');"),
    ("sqlserver", "CREATE TABLE t ([insert] int) -- DROP TABLE t\n/* /* EXEC x */ DELETE */"),
    ("oracle", "REM l'ancienne base\nCREATE TABLE t (a VARCHAR2(20) DEFAULT 'EXECUTE');")])
def test_mots_interdits_dans_un_texte_ou_un_nom(moteur, script):
    assert len(legacy_sql.analyser(script, moteur).gardees) == 1


@pytest.mark.parametrize("script", ["CREATE TABLE t (a int", "CREATE TABLE t (a int); /* x", "CREATE TABLE t (a text DEFAULT 'x);", "SET a = 1;", ""])
def test_script_tronque_ou_vide(script):
    with pytest.raises(legacy_sql.ScriptRefuse):
        legacy.brouillon([("SRC-001", "postgresql", script)], interdit)


# --- brouillon sur chaque moteur réel -----------------------------------------------------------------
@pytest.mark.parametrize("moteur", dialectes.RELATIONNELS)
def test_brouillon_sur_une_base_jetable(moteur):
    b = jouer(moteur, SQL[moteur])
    d = b["dictionnaire"]
    nom = {c["id"]: c["nom"].lower() for c in d["concepts"]}
    assert sorted(nom.values()) == ["client", "commande", "fiche"]
    donnees = {(nom[a["concept"]], a["nom"].lower()): a for a in d["donnees"]}
    assert set(donnees) == {("client", "email"), ("commande", "numero"), ("commande", "montant"), ("fiche", "notes")}
    assert donnees["client", "email"]["longueur"] == 100 and donnees["client", "email"]["obligatoire"]
    assert (donnees["commande", "montant"]["precision"], donnees["commande", "montant"]["echelle"]) == (10, 2)
    assert donnees["fiche", "notes"]["type"] is None, "un type sans équivalent ne se devine pas"
    vus = sorted((nom[e["concept"]], e["min"], e["max"], nom[r["concept"]], r["min"], r["max"]) for e, r in (l["cotes"] for l in d["liens"]))
    assert vus == [("commande", 0, "1", "client", None, "n"), ("commande", 1, "1", "client", None, "n"), ("fiche", 1, "1", "client", None, "1")]
    assert {q["sujet"] for q in b["questions"]} == {"cardinalite", "reprise_existant", "formats", "donnees_personnelles"}
    assert any("cascade" in x for x in b["a_lire"])
    assert controles.schema("dictionnaire", d) == [] and controles.schema("questions", {"questions": b["questions"]}) == []


def test_postgresql_un_schema_autre_que_public():
    b = jouer("postgresql", "CREATE SCHEMA v; CREATE TABLE v.client (id serial PRIMARY KEY, nom text);")
    assert [c["nom"] for c in b["dictionnaire"]["concepts"]] == ["client"]
    with pytest.raises(legacy_sql.ScriptRefuse, match="plusieurs schémas"):
        legacy.brouillon([("SRC-001", "postgresql", "CREATE TABLE a (x int); CREATE SCHEMA v; CREATE TABLE v.b (x int);")], interdit)


def test_script_refuse_par_la_base():
    with pytest.raises(legacy_sql.ScriptRefuse, match="refuse le script"):
        jouer("postgresql", "CREATE TABLE t (a type_inconnu);")


def test_mysql_cle_etrangere_ignoree_par_le_moteur_signalee():
    b = jouer("mysql", "CREATE TABLE a (id int PRIMARY KEY) ENGINE=InnoDB; CREATE TABLE b (a_id int, FOREIGN KEY (a_id) REFERENCES a (id)) ENGINE=MyISAM;")
    assert b["dictionnaire"]["liens"] == [] and any("1 clés étrangères écrites" in x and "0 relues" in x for x in b["a_lire"])


# --- cas limites, sans base ----------------------------------------------------------------------------
def test_unicite_partielle_ne_prouve_rien():
    script = "CREATE TABLE a (id int PRIMARY KEY); CREATE TABLE b (a_id int REFERENCES a, actif boolean); CREATE UNIQUE INDEX u ON b (a_id) WHERE (actif);"
    lu = {"a": table({"id": ["integer", False, False]}, pk=["id"]),
          "b": table({"a_id": ["integer", True, False], "actif": ["boolean", True, False]}, uniques=[["a_id", "WHERE actif"]],
                     fks=[[["a_id"], "a", ["id"], "interdire"]])}
    b = legacy.brouillon([("SRC-001", "postgresql", script)], lambda: nullcontext(FausseBase(lu)))
    cote = b["dictionnaire"]["liens"][0]["cotes"][1]
    assert (cote["min"], cote["max"], cote["sources"]) == (None, None, [])
    assert any("à plusieurs" in q["question"] for q in b["questions"])


def test_table_non_relue_refusee():
    with pytest.raises(legacy_sql.ScriptRefuse, match="diffèrent : b"):
        legacy.brouillon([("SRC-001", "postgresql", "CREATE TABLE a (x int); CREATE TABLE b (x int);")],
                         lambda: nullcontext(FausseBase({"a": table({"x": ["integer", True, False]})})))


def test_seules_les_instructions_controlees_sont_jouees():
    base = FausseBase({"t": table({"a": ["integer", True, False]})})
    legacy.brouillon([("SRC-001", "postgresql", "SET ROLE x; BEGIN; CREATE TABLE t (a int /* secret */); COMMENT ON TABLE t IS 'x'; COMMIT;")], lambda: nullcontext(base))
    assert base.joue == ["CREATE TABLE t (a int );\n"]


@pytest.mark.parametrize("moteur, catalogue, neutre", [
    ("sqlserver", "nvarchar(max)", ("texte", None)), ("sqlserver", "money", ("decimal", None)), ("sqlserver", "datetimeoffset(7)", ("date_heure", None)),
    ("sqlserver", "geography", (None, None)), ("postgresql", "time without time zone", ("heure", None)), ("postgresql", "numeric", ("decimal", None)),
    ("mysql", "tinyint(1)", ("booleen", None)), ("mysql", "int unsigned", ("entier", None)), ("mysql", "varchar(20) COLLATE latin1_bin", ("texte", 20)),
    ("oracle", "NUMBER(10,0)", ("entier", None)), ("oracle", "VARCHAR2(20 CHAR)", ("texte", 20)), ("oracle", "NUMBER", ("decimal", None))])
def test_types_du_catalogue(moteur, catalogue, neutre):
    t = legacy.type_neutre(moteur, catalogue)
    assert (t["type"], t["longueur"]) == neutre


# --- dans le parcours ------------------------------------------------------------------------------------
@pytest.fixture
def base_deposee(p, monkeypatch):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    deposer(p, "bases-legacy/vente.sql").write_text(SQL["postgresql"], encoding="utf-16")
    classer(p)
    return p


def declarer(p, moteur="postgresql"):  # noqa: F811
    c = commun.charger(p, "cadrage")
    for s in c["sources"]:
        if s["nature"] == "base-legacy":
            s["moteur"] = moteur
    ecrire(p, "cadrage", c)


def test_du_script_au_brouillon_puis_a_l_extraction(base_deposee):
    p = base_deposee  # noqa: F811
    assert etape(p) == "cadrer" and "quel moteur" in pilote.statut(p)["problemes"][0]
    declarer(p)
    assert pilote.main(["convertir", "livres"]) == 0
    s = pilote.statut(p)
    assert s["etape"] == "reprendre-base" and s["etape"] in pilote.ANALYSE and s["message"].endswith("reprendre-base livres")
    assert pilote.main(["reprendre-base", "livres"]) == 0
    if any("indisponible" in x for x in legacy.refus(p)):
        pytest.skip("postgresql indisponible")
    f = p / "brouillon" / "base-legacy.json"
    assert etape(p) == "extraire" and not (p / "modele" / "mcd.json").exists() and not (p / "modele" / "dictionnaire.json").exists()
    b = json.loads(f.read_text(encoding="utf-8"))
    # Repris tel quel, le brouillon passe les contrôles de l'extraction : citations, liens, questions.
    regle = next(x["id"] for x in commun.charger(p, "cadrage")["sources"] if x["nature"] == "regle")
    d = b["dictionnaire"]
    d["ignores"].append({"element": "règle", "source": regle, "raison": "test"})
    ecrire(p, "dictionnaire", d), ecrire(p, "questions", {"questions": b["questions"]}), ecrire(p, "regles", {"regles": []})
    assert controles.extraction(p) == []
    # La reprise se demande, et une table ne disparaît pas en silence.
    ecrire(p, "questions", {"questions": [q for q in b["questions"] if q["sujet"] != "reprise_existant"]})
    assert "sujet obligatoire non abordé : reprise_existant" in controles.questionnaire(p, "metier")
    sans = copy.deepcopy(d)
    parti = next(c for c in sans["concepts"] if c["nom"] == "fiche")
    sans["concepts"].remove(parti)
    assert any("table fiche" in x for x in legacy.oublis(p, sans))
    sans["ignores"].append({"element": "table fiche", "source": parti["sources"][0]["ref"], "raison": "abandonnée"})
    assert legacy.oublis(p, sans) == []
    f.write_text("{}", encoding="utf-8")
    assert etape(p) == "reprendre-base" and "à la main" in pilote.statut(p)["problemes"][0]


def test_script_avec_donnees_arrete_le_parcours(base_deposee, monkeypatch):
    p = base_deposee  # noqa: F811
    (p / "entrees/bases-legacy/vente.sql").write_text(T + "INSERT INTO t VALUES (1);", encoding="utf-8")
    classer(p), declarer(p)
    monkeypatch.setattr(dialectes.charger("postgresql"), "base_jetable", interdit)
    pilote.main(["convertir", "livres"]), pilote.main(["reprendre-base", "livres"])
    s = pilote.statut(p)
    assert s["etape"] == "cadrer" and "données" in s["problemes"][0] and not (p / "brouillon/base-legacy.json").exists()


def test_base_indisponible_dite_avec_le_remede(base_deposee, monkeypatch):
    p = base_deposee  # noqa: F811

    def absente():
        raise BaseIndisponible("Docker n'est pas démarré")
    declarer(p), pilote.main(["convertir", "livres"])
    monkeypatch.setattr(dialectes.charger("postgresql"), "base_jetable", absente)
    pilote.main(["reprendre-base", "livres"])
    s = pilote.statut(p)
    assert s["etape"] == "cadrer" and "Docker" in s["problemes"][0] and "entrees/documents" in s["problemes"][0]


def test_autre_fichier_qu_un_script_refuse(p):  # noqa: F811
    deposer(p, "bases-legacy/vente.bak").write_bytes(b"x")
    classer(p)
    assert "script .sql" in pilote.statut(p)["problemes"][0]


def test_anciens_projets_inchanges(p):  # noqa: F811
    classer(p)
    assert legacy.reste(p, commun.charger(p, "cadrage")["sources"]) == [] and legacy.oublis(p, DICO) == []
    assert not (p / "brouillon").exists()


def test_le_brouillon_est_reserve_au_moteur():
    assert hook({"file_path": "projets/x/brouillon/base-legacy.json"}) == 2
    assert hook({"command": "echo {} > projets/x/brouillon/base-legacy.json"}) == 2
    assert hook({"command": "python .sddm/moteur/projet.py reprendre-base x"}) == 0
