"""Lot 6.3 : ce que la migration annonce comme bloqué est ce que la base verrouille vraiment, instruction par instruction."""
import json
import re
import threading
import time

import pytest

from moteur import dialectes, migration, verrous
from moteur.dialectes.base import AUCUNE_LIGNE, BaseIndisponible
from test_migration import CAS, aller, base, d, donnee, plan, schema  # noqa: F401
from test_migration import obligatoire as _obligatoire

BASES_ESSAYEES = [m for m in dialectes.RELATIONNELS if m != "oracle"]


def types(x):
    """Chaque famille de changement de type, avec et sans réécriture."""
    x["att"]["ATT-023"]["type"] = "grand_entier"
    x["att"]["ATT-011"]["type"] = "date_heure"
    x["att"]["ATT-002"]["longueur"], x["att"]["ATT-021"]["longueur"] = 101, 60
    x["att"]["ATT-022"]["precision"] = 13
    x["att"]["ATT-003"]["obligatoire"] = True


def uuid_genere(x):
    donnee(x, "ATT-095", "jeton", "ENT-003", type="uuid", longueur=None, obligatoire=True, defaut={"fonction": "uuid_aleatoire"})


ESSAIS = {**CAS, "types": types, "uuid": uuid_genere}


def ouvrir(moteur):
    contexte = dialectes.charger(moteur).base_jetable()
    try:
        return contexte, contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))


@pytest.fixture
def pg():
    contexte, b = ouvrir("postgresql")
    yield b
    contexte.__exit__(None, None, None)


@pytest.fixture
def ms():
    contexte, b = ouvrir("sqlserver")
    yield b
    contexte.__exit__(None, None, None)


@pytest.fixture
def my():
    contexte, b = ouvrir("mysql")
    yield b
    contexte.__exit__(None, None, None)


def prevu(p):
    """{instruction: [(tables, effet)]} ; une même instruction écrite deux fois a le même effet."""
    out = {}
    for sql, o, e in verrous.juger(p):
        out.setdefault(sql, []).append((o, e))
    return out


def preparer(p, b):
    """L'ancien schéma avec une ligne par table, quand c'est possible."""
    assert b.executer(p.d.generer(p.ancien)) == []
    lignes, *_ = migration.remplir(p)
    assert b.executer("".join(f"{x};\n" for x in lignes)) == []


def cas_pour(moteur):
    return [c for c in ESSAIS if not (moteur == "mysql" and c == "uuid")]


# --- PostgreSQL : pg_locks -------------------------------------------------------------------------
NIVEAUX_PG = {"AccessExclusiveLock": verrous.TOUT, "ShareLock": verrous.ECRITURES, "ShareRowExclusiveLock": verrous.ECRITURES, "RowExclusiveLock": verrous.LIGNES}
FORCE = [verrous.TOUT, verrous.ECRITURES, verrous.LIGNES_TABLE, verrous.LIGNES]


def plus_fort(niveaux):
    return min(niveaux, key=FORCE.index)


@pytest.mark.parametrize("cas", cas_pour("postgresql"))
def test_postgresql_verrouille_ce_qui_est_annonce(pg, cas):
    p = plan(dialectes.charger("postgresql"), ESSAIS[cas])
    preparer(p, pg)
    c, attendus = pg.cx.cursor(), prevu(p)
    noms = {t["nom"]: t["nom"] for t in p.ancien["tables"]}
    c.execute("SELECT oid, relname FROM pg_class WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace")
    noms = {oid: nom for oid, nom in c.fetchall() if nom in noms}

    def etat():
        c.execute("SELECT c.oid, pg_relation_filenode(c.oid), COALESCE(s.seq_scan, 0) FROM pg_class c LEFT JOIN pg_stat_xact_user_tables s ON s.relid = c.oid "
                  "WHERE c.oid = ANY(%s)", (list(noms),))
        return {noms[o]: (f, n) for o, f, n in c.fetchall()}
    for sql in p.etapes:
        if sql.startswith("--"):
            continue
        c.execute("BEGIN")
        avant = etat()
        c.execute(sql)
        c.execute("SELECT relation, mode FROM pg_locks WHERE pid = pg_backend_pid() AND relation = ANY(%s)", (list(noms),))
        reels = {}
        for oid, mode in c.fetchall():
            if mode in NIVEAUX_PG:
                reels.setdefault(noms[oid], []).append(NIVEAUX_PG[mode])
        apres = etat()
        c.execute("COMMIT")
        dits = {t: e.bloque for o, e in attendus.get(sql, []) for t in o.tables}
        assert {t: plus_fort(n) for t, n in reels.items()} == dits, sql
        if any("nouvelle table" in o.cible for o, _ in attendus.get(sql, [])):
            continue        # c'est la table neuve qui est lue, l'autre est seulement verrouillée
        parcourue = any(apres[t] != avant[t] for t in apres if t in avant and t in dits)
        assert parcourue == any(e.duree == verrous.SELON for _, e in attendus.get(sql, [])), f"table lue ou réécrite : {parcourue}, {sql}"


def test_postgresql_garde_ses_verrous_jusqu_a_la_fin_et_fait_attendre_les_suivants(pg):
    import psycopg2
    c = pg.cx.cursor()
    c.execute("CREATE TABLE t (id int PRIMARY KEY, i int); INSERT INTO t VALUES (1, 1)")
    autre, tiers = psycopg2.connect(**pg.acces), psycopg2.connect(**pg.acces)
    try:
        for cx in (autre, tiers):
            cx.autocommit = True
            cx.cursor().execute("SET lock_timeout = '300ms'")

        def passe(cx, sql):
            try:
                cx.cursor().execute(sql)
                return True
            except psycopg2.errors.LockNotAvailable:
                return False
        c.execute("BEGIN")
        c.execute("CREATE INDEX x ON t (i)")
        c.execute("SELECT 1")
        assert passe(autre, "SELECT * FROM t") and not passe(autre, "UPDATE t SET i = 2"), "le verrou reste après l'instruction"
        c.execute("ALTER TABLE t ADD COLUMN z int")
        assert not passe(autre, "SELECT * FROM t")
        c.execute("COMMIT")
        # Une transaction ouverte suffit : le DDL attend, et une simple lecture attend derrière lui.
        tiers.autocommit = False
        tiers.cursor().execute("SELECT * FROM t")
        attente = threading.Thread(target=lambda: c.execute("ALTER TABLE t ADD COLUMN y int"))
        attente.start()
        time.sleep(0.5)
        bloquee = not passe(autre, "SELECT * FROM t")
        tiers.rollback()
        attente.join(10)
        assert bloquee and passe(autre, "SELECT * FROM t")
    finally:
        autre.close(), tiers.close()


def test_postgresql_variantes_plus_douces_vraies(pg):
    """Ce que les conseils disent est vrai : refus dans une transaction, et variante qui marche à part."""
    import psycopg2
    c = pg.cx.cursor()
    c.execute("CREATE TABLE t (id int PRIMARY KEY, i int, j int); INSERT INTO t VALUES (1, 1, 1)")
    c.execute("BEGIN")
    with pytest.raises(psycopg2.errors.ActiveSqlTransaction):
        c.execute("CREATE UNIQUE INDEX CONCURRENTLY u ON t (i)")
    c.execute("ROLLBACK")
    c.execute("CREATE UNIQUE INDEX CONCURRENTLY u ON t (i)")
    c.execute("ALTER TABLE t ADD CONSTRAINT u UNIQUE USING INDEX u")

    def lectures(sql):
        def n():
            c.execute("SELECT seq_scan FROM pg_stat_xact_user_tables WHERE relname = 't'")
            return (c.fetchone() or (0,))[0]
        c.execute("BEGIN")
        a = n()
        c.execute(sql)
        z = n()
        c.execute("SELECT mode FROM pg_locks WHERE pid = pg_backend_pid() AND relation = 't'::regclass")
        modes = {m for m, in c.fetchall()}
        c.execute("COMMIT")
        return z - a, modes
    assert lectures("ALTER TABLE t ADD CONSTRAINT ck CHECK (j IS NOT NULL) NOT VALID")[0] == 0
    lues, modes = lectures("ALTER TABLE t VALIDATE CONSTRAINT ck")
    assert lues > 0 and "ShareUpdateExclusiveLock" in modes and not modes & NIVEAUX_PG.keys(), "la vérification à part ne bloque personne"
    assert lectures("ALTER TABLE t ALTER COLUMN j SET NOT NULL")[0] == 0, "le contrôle déjà vérifié évite la lecture"


# --- SQL Server : sys.dm_tran_locks -----------------------------------------------------------------
def tout_lire(c, sql):
    c.execute(sql)
    while c.nextset():
        pass


@pytest.mark.parametrize("cas", cas_pour("sqlserver"))
def test_sqlserver_verrouille_ce_qui_est_annonce(ms, cas):
    from moteur.sqlserver.connexion import connecter
    p = plan(dialectes.charger("sqlserver"), ESSAIS[cas])
    preparer(p, ms)
    attendus, cx = prevu(p), connecter(ms.nom)
    try:
        c = cx.cursor()
        connus = {t["nom"] for t in p.ancien["tables"]}
        noms = {i: n for i, n in c.execute("SELECT object_id, name FROM sys.tables").fetchall() if n in connus}
        cx.autocommit = False
        for sql in p.etapes:
            if sql.startswith("--"):
                continue
            tout_lire(c, sql)
            reels = {}
            for i, mode in c.execute("SELECT resource_associated_entity_id, request_mode FROM sys.dm_tran_locks WHERE request_session_id = @@SPID AND "
                                     "resource_type = 'OBJECT' AND resource_subtype = '' AND resource_database_id = DB_ID()").fetchall():
                niveau = {"Sch-M": verrous.TOUT, "S": verrous.ECRITURES, "IX": verrous.LIGNES_TABLE, "X": verrous.LIGNES_TABLE}.get(mode)
                if i in noms and niveau:
                    reels.setdefault(noms[i], []).append(niveau)
            cx.commit()
            dits = {t: e.bloque for o, e in attendus.get(sql, []) for t in o.tables if e.bloque != verrous.SOURCE}
            assert {t: plus_fort(n) for t, n in reels.items()} == dits, sql
    finally:
        cx.close()


def test_sqlserver_relit_ou_reecrit_quand_c_est_annonce(ms):
    """Sur 60 000 lignes, le nombre de pages lues dit si la durée suit la taille de la table."""
    from moteur.sqlserver.connexion import connecter
    p = plan(dialectes.charger("sqlserver"), CAS["tout"], types, uuid_genere)
    preparer(p, ms)
    q = p.d.citer
    cx = connecter(ms.nom)
    try:
        c = cx.cursor()
        cols = "isbn, titre, prix"
        tout_lire(c, f"INSERT INTO {q('livre')} ({cols}) SELECT CONCAT('L', n), REPLICATE('a', 50), 1 FROM (SELECT TOP 60000 ROW_NUMBER() OVER (ORDER BY (SELECT 1)) "
                     "AS n FROM sys.all_columns a CROSS JOIN sys.all_columns b) z")
        compte = "SELECT logical_reads FROM sys.dm_exec_sessions WHERE session_id = @@SPID"
        attendus, vus = prevu(p), set()
        for sql in p.etapes:
            if sql.startswith("--"):
                continue
            c.execute(compte).fetchval()
            avant = c.execute(compte).fetchval()
            tout_lire(c, sql)
            lues = c.execute(compte).fetchval() - avant
            for o, e in attendus.get(sql, []):
                if o.tables == ("livre",) and o.genre in ("type", "colonne", "obligatoire", "facultative", "definition", "retrait_colonne"):
                    vus.add((o.genre, e.duree))
                    assert (lues > 1000) == (e.duree == verrous.SELON), (lues, sql)
        assert {("type", verrous.SELON), ("colonne", verrous.SELON), ("colonne", verrous.COURTE), ("definition", verrous.COURTE)} <= vus
    finally:
        cx.close()


# --- MySQL : ALGORITHM= et LOCK= -----------------------------------------------------------------------
@pytest.mark.parametrize("cas", cas_pour("mysql"))
def test_mysql_emploie_l_algorithme_annonce(my, cas):
    """La base refuse la variante plus douce que celle annoncée, et accepte celle-ci."""
    comparer_mysql(my, plan(dialectes.charger("mysql"), ESSAIS[cas]))


def test_mysql_retirer_un_index_sur_expression_recopie_la_table(my):
    """Une unicité sous condition est un index sur expression : MySQL refuse de la retirer sur place."""
    p = migration.planifier("mysql", schema(ESSAIS["conditions"]), schema())
    retraits = [e for _, o, e in verrous.juger(p) if o.genre == "retrait" and o.fonctionnel]
    assert retraits and {e.bloque for e in retraits} == {verrous.ECRITURES}
    comparer_mysql(my, p)


@pytest.mark.parametrize("ajout", [True, False])
def test_mysql_expression_en_second_dans_la_cle(my, ajout):
    """Un texte long passe par son empreinte, à son rang dans la clé : la table est recopiée aussi."""
    sans = schema()
    livre = next(t for t in sans["tables"] if t["nom"] == "livre")
    next(c for c in livre["colonnes"] if c["nom"] == "titre")["type"]["longueur"] = 1000
    avec = json.loads(json.dumps(sans))
    next(t for t in avec["tables"] if t["nom"] == "livre")["uniques"].append(
        {"nom": "uq_livre_isbn_titre", "colonnes": ["isbn", "titre"], "ignore_nuls": False, "justifie_par": ["ENT-003"]})
    p = migration.planifier("mysql", *((sans, avec) if ajout else (avec, sans)))
    touches = [e for _, o, e in verrous.juger(p) if o.fonctionnel]
    assert touches and {e.bloque for e in touches} == {verrous.ECRITURES}
    comparer_mysql(my, p)


def comparer_mysql(my, p):
    preparer(p, my)
    attendus, vus = prevu(p), 0

    def refuse(sql, mode):
        e = my._jouer(f"{sql}, {mode}")
        assert e and re.match("184[56] ", e), f"{mode} accepté ou autre erreur : {e} : {sql}"
    for sql in p.etapes:
        if sql.startswith("--"):
            continue
        suite = attendus.get(sql, [])
        if not sql.startswith("ALTER TABLE") or not suite:
            assert my._jouer(sql) in (None, AUCUNE_LIGNE), sql
            continue
        (_, e), vus = suite[0], vus + 1
        if e.bloque == verrous.ECRITURES:
            refuse(sql, "ALGORITHM=INPLACE")
            assert my._jouer(f"{sql}, ALGORITHM=COPY, LOCK=NONE"), "une copie n'accepte pas les écritures"
            assert my._jouer(f"{sql}, ALGORITHM=COPY, LOCK=SHARED") is None, sql
        elif e.duree == verrous.SELON:
            refuse(sql, "ALGORITHM=INSTANT")
            assert my._jouer(f"{sql}, ALGORITHM=INPLACE, LOCK=NONE") is None, sql
        else:
            assert my._jouer(f"{sql}, ALGORITHM=INSTANT") is None or my._jouer(f"{sql}, ALGORITHM=INPLACE, LOCK=NONE") is None, sql
    assert vus


def test_mysql_controle_sur_une_date_force_la_recopie(d):  # noqa: F811
    """exemplaire garde un contrôle sur une heure : renommer une autre colonne y recopie tout, pas dans adherent."""
    def renommees(x):
        x["att"]["ATT-053"]["nom"], x["att"]["ATT-002"]["nom"] = "rayonnage", "patronyme"
    effets = {o.cible: e.bloque for _, o, e in verrous.juger(plan(d, renommees)) if o.genre == "renommage"}
    if d.NOM == "mysql":
        assert effets == {"exemplaire.order": verrous.ECRITURES, "adherent.nom": verrous.INSTANT}
    else:
        assert len(set(effets.values())) == 1


def test_mysql_cle_etrangere_bloque_aussi_la_table_visee(my):
    """Deux connexions : pendant la copie, on lit les deux tables, on n'écrit dans aucune."""
    import pymysql
    k = my._cnx
    mdp = k.password if isinstance(k.password, str) else k.password.decode("latin1")
    base_, = my._lignes("SELECT DATABASE()")[0]

    def connexion():
        return pymysql.connect(host="127.0.0.1", port=k.port, user="root", password=mdp, database=base_, autocommit=True)
    for sql in ("SET SESSION cte_max_recursion_depth = 200000", "CREATE TABLE p (id INT PRIMARY KEY, n INT)", "CREATE TABLE t (id INT PRIMARY KEY, pid INT, v VARCHAR(200), KEY (pid))",
                "INSERT INTO p WITH RECURSIVE g AS (SELECT 1 AS n UNION ALL SELECT n + 1 FROM g WHERE n < 100000) SELECT n, n FROM g",
                "INSERT INTO t SELECT id, id, REPEAT('a', 150) FROM p"):
        assert my._jouer(sql) is None
    fini = threading.Event()

    def ajouter():
        with connexion() as cx, cx.cursor() as c:
            c.execute("ALTER TABLE t ADD CONSTRAINT f FOREIGN KEY (pid) REFERENCES p (id)")
            fini.set()
    fil = threading.Thread(target=ajouter)
    fil.start()
    try:
        with connexion() as cx, cx.cursor() as c:
            while not fini.is_set() and not any("ADD CONSTRAINT" in str(x[7]) and "copy" in str(x[6]) for x in my._lignes("SHOW FULL PROCESSLIST")):
                time.sleep(0.02)
            assert not fini.is_set(), "copie trop rapide pour être observée"
            c.execute("SELECT n FROM t JOIN p ON p.id = t.pid WHERE t.id = 5")
            assert not fini.is_set(), "la lecture n'a pas attendu"
            c.execute("SET SESSION lock_wait_timeout = 1, innodb_lock_wait_timeout = 1")
            for sql in ("UPDATE t SET v = 'b' WHERE id = 5", "UPDATE p SET n = 0 WHERE id = 5"):
                debut = time.monotonic()
                try:
                    c.execute(sql)
                    assert fini.is_set(), f"écriture passée pendant la copie : {sql}"
                except pymysql.err.OperationalError as exc:
                    assert exc.args[0] == 1205 and time.monotonic() - debut > 0.5
    finally:
        fil.join(60)


# --- le script et les signalements ---------------------------------------------------------------------
@pytest.mark.parametrize("cas", ESSAIS)
def test_script_identique_hors_signalements(d, cas, monkeypatch):  # noqa: F811
    if d.NOM == "mysql" and cas == "uuid":
        return      # refusé par la migration
    change = aller(ESSAIS[cas], d.NOM)
    if d.NOM == "oracle" and cas == "types":
        change = CAS["elargir"]
    p = plan(d, change)
    lignes = [x for x in p.signalements() if x.startswith("VERROU ")]
    assert lignes == p.verrous and [int(x.split()[1]) for x in lignes] == list(range(1, len(lignes) + 1))
    assert not any("non analysée" in x for x in lignes), lignes
    script = p.ecrire("x")
    assert all(f"--   {x}" in script for x in lignes)
    monkeypatch.setattr(verrous, "signaler", lambda _: [])
    nu = plan(d, change)
    assert nu.ecrire("x") == "\n".join(x for x in script.split("\n") if not x.startswith("--   VERROU ") and "(VERROU, " not in x)
    assert nu.signalements() == [x for x in p.signalements() if x not in lignes], "rien d'autre ne change, et aucun arrêt n'est ajouté"


def test_aucune_duree_promise(d):  # noqa: F811
    for cas, change in CAS.items():
        s = " ".join(plan(d, aller(change, d.NOM)).verrous)
        assert not re.search(r"\d+ ?(ms|s|min|h|secondes?|minutes?|heures?)\b|instantané|quelques", s), (cas, s)
        assert "n'annonce aucune durée" in s and "fenêtre de maintenance" in s


def test_conseils_de_chaque_base():
    s = {m: " ".join(plan(dialectes.charger(m), CAS["tout"]).verrous) for m in dialectes.RELATIONNELS}
    assert "CONCURRENTLY" in s["postgresql"] and "NOT VALID" in s["postgresql"] and "refusé dans une transaction" in s["postgresql"]
    assert "ONLINE = ON, en édition Enterprise" in s["sqlserver"]
    assert all("tient dans une transaction" in s[m] and "jusqu'à la dernière instruction" in s[m] for m in ("postgresql", "sqlserver"))
    assert all("se valide seule" in s[m] for m in ("mysql", "oracle"))
    assert "sans essai" in s["oracle"] and "DDL_LOCK_TIMEOUT" in s["oracle"]


def test_les_mots_du_script_ne_changent_pas_pour_autant(d):  # noqa: F811
    """La variante est dite, jamais écrite : elle échouerait dans la transaction du script."""
    p = plan(d, CAS["tout"])
    corps = " ".join(p.etapes)
    assert not re.search(r"CONCURRENTLY|NOT VALID|NOVALIDATE|NOCHECK|ONLINE|ALGORITHM", corps)


def test_table_neuve_seule_ne_gene_personne(d):  # noqa: F811
    def isolee(x):
        import copy
        x["mcd"]["entites"].append({**copy.deepcopy(x["ent"]["ENT-004"]), "id": "ENT-006", "nom": "AUTEUR", "attributs": []})
        x["ent"]["ENT-006"] = x["mcd"]["entites"][-1]
        donnee(x, "ATT-064", "nom", "ENT-006", obligatoire=True)
    p = plan(d, isolee)
    assert p.etapes and p.verrous == [] and "VERROU" not in p.ecrire("x")


def test_noms_de_la_base_en_service(d):  # noqa: F811
    """Le script renomme en route ; l'utilisateur lit le nom que son application emploie aujourd'hui."""
    tables = {t for _, o, _ in verrous.juger(plan(d, CAS["echanger"], CAS["contraindre"] if d.NOM != "oracle" else CAS["cascade"])) for t in o.tables}
    assert tables <= {t["nom"] for t in schema()["tables"]}
    par = {(o.genre, o.tables) for _, o, _ in verrous.juger(plan(d, CAS["pascal"]))}
    assert ("renommage", ("adherent",)) in par and not any(t[0].isupper() for _, ts in par for t in ts)


def test_a_remplir_par_l_utilisateur_est_dit(d):  # noqa: F811
    s = " ".join(plan(d, _obligatoire).verrous)
    assert "mise à jour que vous écrirez (REMPLIR), sur livre" in s and "colonne rendue obligatoire, sur livre" in s


def test_instruction_inconnue_dite(d):  # noqa: F811
    p = plan(d, CAS["elargir"])
    p.etapes = ["VACUUM FULL"]
    ligne, *_ = verrous.signaler(p)
    assert "non analysée" in ligne and "effet inconnu" in ligne
