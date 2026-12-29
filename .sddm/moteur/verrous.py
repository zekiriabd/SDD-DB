"""Ce qu'un script d'évolution bloque sur une base en service : signalements VERROU. Ils informent, ils n'arrêtent rien.

Le script reste tel quel. Une variante plus douce demande souvent un autre découpage, hors de la transaction : on la cite,
on ne l'écrit pas. Aucune durée n'est annoncée : l'outil ne connaît pas la taille des tables, seulement si elle compte.

Sources, lues en décembre 2026. « Essai » : mesuré par tests/test_verrous.py ou à la main sur une base jetable.

PostgreSQL 18 (essai : pg_locks, fichiers réécrits, lectures de table)
  PG1 https://www.postgresql.org/docs/18/sql-altertable.html        ACCESS EXCLUSIVE sauf mention contraire ; clé étrangère : SHARE ROW
      EXCLUSIVE sur les deux tables ; réécriture si le type change ou si le défaut est volatil ; NOT VALID puis VALIDATE
  PG2 https://www.postgresql.org/docs/18/explicit-locking.html      ce que chaque niveau bloque ; verrou gardé jusqu'à la fin de la transaction
  PG3 https://www.postgresql.org/docs/18/sql-createindex.html       écritures bloquées, pas les lectures ; CONCURRENTLY refusé dans une transaction
SQL Server (essai : sys.dm_tran_locks, sur LocalDB, moteur Express 2019)
  MS1 https://learn.microsoft.com/sql/t-sql/statements/alter-table-transact-sql     Sch-M ; colonne NOT NULL à valeur constante, en ligne en
      Enterprise ; ALTER COLUMN avec ONLINE
  MS2 https://learn.microsoft.com/sql/t-sql/statements/create-index-transact-sql    S hors ligne : lecture permise, écriture non ; ONLINE
  MS3 https://learn.microsoft.com/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide   Sch-M bloque tout ; 5 000
      verrous puis toute la table ; READ_COMMITTED_SNAPSHOT ; verrous gardés jusqu'à la fin
  MS4 https://learn.microsoft.com/sql/sql-server/editions-and-components-of-sql-server-2022    index et changements en ligne : Enterprise seulement
MySQL 8.4 (essai : ALGORITHM= et LOCK= refusés ou acceptés, et deux connexions)
  MY1 https://dev.mysql.com/doc/refman/8.4/en/innodb-online-ddl-operations.html     INSTANT, INPLACE ou COPY, opération par opération
  MY2 https://dev.mysql.com/doc/refman/8.4/en/alter-table.html                      COPY : lectures permises, écritures non ; choix par défaut
  MY3 https://dev.mysql.com/doc/refman/8.4/en/innodb-online-ddl-performance.html    verrou exclusif bref, qui attend les transactions ouvertes
      et fait attendre les suivantes
  MY4 https://dev.mysql.com/doc/refman/8.4/en/innodb-locks-set.html                 lignes verrouillées par UPDATE et par INSERT ... SELECT
  MY5 https://dev.mysql.com/doc/refman/8.4/en/innodb-online-ddl-limitations.html    LOCK=NONE exclu avec ON DELETE CASCADE ou SET NULL
  La documentation ne dit rien de l'algorithme d'un CHECK, d'un index sur expression ni d'un défaut calculé : COPY, par essai seulement.
  Autre silence, vu par essai en 8.4.13 : tant qu'un CHECK de la table lit une date, une heure ou un BLOB, renommer ou modifier n'importe
  laquelle de ses colonnes recopie la table.
Oracle 19c (documentation seulement : aucun essai)
  OR1 https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/Automatic-Locks-in-DDL-Operations.html    verrou exclusif pour la
      plupart des DDL, sans bloquer les lectures
  OR2 https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/Automatic-and-Manual-Locking-Mechanisms-During-SQL-Operations.html
      liste des DDL non bloquants
  OR3 https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/ALTER-TABLE.html     défaut gardé en métadonnée ; DROP COLUMN réécrit
      chaque ligne ; SET UNUSED ONLINE ; une réduction de taille relit les lignes
  OR4 https://docs.oracle.com/en/database/oracle/oracle-database/19/refrn/DDL_LOCK_TIMEOUT.html    0 par défaut : n'attend pas, échoue
  OR5 https://docs.oracle.com/en/database/oracle/oracle-database/19/admin/managing-schema-objects.html    ENABLE NOVALIDATE puis VALIDATE
  OR6 https://docs.oracle.com/en/database/oracle/oracle-database/19/cncpt/data-concurrency-and-consistency.html     un écrivain ne bloque pas un lecteur
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from moteur.migration import Plan

NOM = r"(?:\[[^\]]+\]|\"[^\"]+\"|`[^`]+`)"       # comme dans migration.py, qui importe ce module
FONCTIONNEL = re.compile(r"\bKEY\b[^(]*\((?:\(|.*,\s*\()", re.S)      # MySQL : une expression, à n'importe quel rang de la clé
QN = rf"{NOM}(?:\.{NOM})*"

# Ce qui est bloqué
TOUT = "lectures et écritures bloquées"
ECRITURES = "écritures bloquées, lectures possibles"
INSTANT = "lectures et écritures possibles, sauf pendant la bascule, où tout attend"
AUCUN = "lectures et écritures possibles, mais l'opération attend la fin des transactions en cours"
LIGNES = "écritures bloquées sur les lignes touchées, lectures possibles"
LIGNES_TABLE = ("lignes touchées bloquées en lecture et en écriture, puis toute la table au-delà d'environ 5 000 verrous "
                "(avec READ_COMMITTED_SNAPSHOT, les lectures passent)")
SOURCE = "les écritures sur les lignes lues peuvent attendre pendant la copie"
INCONNU = "effet sur la table non précisé par la documentation"

# Durée
SELON = "la durée dépend du nombre de lignes"
COURTE = "la durée ne dépend pas du nombre de lignes"
JOURNAL = "avec la journalisation supplémentaire (réplication), Oracle bloque quand même les écritures"       # OR2
NON_DITE = "la documentation ne dit pas si la durée dépend du nombre de lignes"


@dataclass(frozen=True)
class Effet:
    bloque: str
    duree: str
    conseil: str = ""


@dataclass(frozen=True)
class Operation:
    """Une instruction du script. `tables` : tables déjà en service, par leur nom d'avant la migration."""
    genre: str
    tables: tuple[str, ...]
    cible: str                      # ce que l'utilisateur lit
    a: dict | None = None           # colonne avant et après
    b: dict | None = None
    defaut: str | None = None       # valeur par défaut d'une colonne ajoutée, telle qu'écrite
    fonctionnel: bool = False       # index sur une expression
    vide: bool = False              # clé étrangère d'une table neuve et sans ligne
    recopie: bool = False           # MySQL : un contrôle de la table empêche de changer une colonne sur place


QUOI = {"index": "création d'index", "unique": "nouvelle unicité", "fk": "ajout d'une clé étrangère", "check": "ajout d'un contrôle, vérifié sur les lignes présentes",
        "colonne": "ajout de colonne", "calcul": "ajout d'une colonne calculée par la base", "type": "changement de type",
        "obligatoire": "colonne rendue obligatoire", "facultative": "colonne rendue facultative", "definition": "changement de valeur par défaut ou de définition",
        "renommage": "renommage", "retrait": "suppression de contrainte, d'index ou de trigger", "retrait_colonne": "suppression de colonne",
        "retrait_calcul": "suppression d'une colonne calculée", "retrait_table": "suppression de table", "trigger": "création de trigger", "commentaire": "commentaire",
        "copie": "mise à jour de masse", "a_remplir": "mise à jour que vous écrirez (REMPLIR)", "source": "lecture pour recopier des liens",
        "inconnue": "instruction non analysée"}


# --- lecture des instructions ----------------------------------------------------------
class Lecture:
    """Suit les renommages : le script change les noms en route, le signalement garde ceux de la base en service."""

    def __init__(self, plan: Plan) -> None:
        q = plan.d.citer
        self.plan, self.q = plan, q
        self.tables: dict[str, str | None] = {q(t["nom"]): t["nom"] for t in plan.ancien["tables"]}      # None : table neuve
        self.cles = {q(t["cle_primaire"]["nom"]): t["nom"] for t in plan.ancien["tables"]}
        self.unites = {n: (u.genre, self.table(u.table)) for n, u in plan.sa.unites.items()}
        self.fks = {n: (self.table(u.table), self._visee(u.texte)) for n, u in plan.sa.unites.items() if u.genre == "fk"}
        self.calculs = {(t["nom"], q(c["nom"])) for t in plan.ancien["tables"] for c in t["colonnes"] if c.get("calcul")}
        self.colonnes = {(p.a["nom"], q(b["nom"])): (a, b) for p in plan.paires for a, b in p.colonnes}
        self.colonnes |= {(p.a["nom"], q(c["nom"])): ({**c, "nullable": True, "defaut": None}, c) for p in plan.paires for c in p.ajoutees}
        self.remplies: set[str] = set()
        anciennes = {t["nom"]: {q(c["nom"]): c for c in t["colonnes"]} for t in plan.ancien["tables"]}
        # MySQL : retirer un index posé sur une expression recopie la table (essai : seul ALGORITHM=COPY est accepté).
        self.fonctionnels = {n for n, u in plan.sa.unites.items() if plan.d.NOM == "mysql" and u.genre in ("unique", "index") and FONCTIONNEL.search(u.texte)}
        self.genants = {n: self.table(u.table) for n, u in plan.sa.unites.items()
                        if u.genre == "check" and self._empeche(u.texte, anciennes[self.table(u.table)])}

    def _empeche(self, controle: str, colonnes: dict[str, dict]) -> bool:
        lues = (colonnes[n] for n in re.findall(NOM, controle.partition(" CHECK ")[2]) if n in colonnes)
        return self.plan.d.NOM == "mysql" and any(re.match("date|time|.*blob", self.plan.e.physique(c), re.I) for c in lues)

    def table(self, cite: str) -> str | None:
        return self.tables.get(re.findall(NOM, cite)[-1])

    def _visee(self, texte: str) -> str | None:
        return self.table(re.search(rf"REFERENCES ({QN})", texte)[1])

    def _op(self, genre: str, *tables: str | None, colonne: str = "", cible: str = "", **k) -> list[Operation]:
        en_service = tuple(dict.fromkeys(t for t in tables if t))
        if not en_service:
            return []
        return [Operation(genre, en_service, cible or en_service[0] + (f".{colonne[1:-1]}" if colonne else ""), **k)]

    def lire(self, sql: str) -> list[Operation]:
        if sql.startswith("--"):
            if not sql.startswith("-- REMPLIR ici"):
                return []
            if m := re.search(rf"^-- UPDATE ({QN}) SET", sql, re.M):
                return self._op("a_remplir", self.table(m[1]))
            m = re.search(rf"^-- INSERT INTO ({QN}) .* FROM ({QN})", sql, re.M)
            self.remplies.add(re.findall(NOM, m[1])[-1])
            return self._op("source", self.table(m[2]))
        if m := re.match(rf"CREATE TABLE ({QN})", sql):
            self.tables[re.findall(NOM, m[1])[-1]] = None
            return []
        if m := re.search(rf"^CREATE (?:OR REPLACE )?TRIGGER {QN}.*?\bON ({QN})", sql, re.S | re.M):
            return self._op("trigger", self.table(m[1]))
        if re.match(r"(CREATE (OR REPLACE )?(FUNCTION|PROCEDURE|COLLATION)|DROP (FUNCTION|PROCEDURE|COLLATION))\b", sql):
            return []
        if "sp_rename" in sql or re.match(rf"ALTER INDEX {QN} RENAME|RENAME TABLE", sql):
            return self._renommage(sql)
        if "extendedproperty" in sql:
            m = re.search(r"N'TABLE', N'([^']*)'", sql)
            return self._op("commentaire", self.tables.get(self.q(m[1]))) if m else []
        if sql.startswith("COMMENT ON CONSTRAINT"):
            return []
        if m := re.match(rf"COMMENT ON (TABLE|COLUMN) ({QN})", sql):
            return self._op("commentaire", self.tables.get(re.findall(NOM, m[2])[-1 if m[1] == "TABLE" else -2]))
        if m := re.match(rf"CREATE (UNIQUE )?INDEX {NOM} ON ({QN})", sql):
            return self._op("index", self.table(m[2]))
        if m := re.match(rf"DROP (?:INDEX|TRIGGER) ({QN})", sql):
            return self._op("retrait", self.unites[re.findall(NOM, m[1])[-1]][1])
        if m := re.match(rf"DROP TABLE ({QN})", sql):
            return self._op("retrait_table", self.table(m[1]))
        if m := re.match(rf"UPDATE ({QN}) SET", sql):
            return self._op("copie", self.table(m[1]))
        if m := re.match(rf"INSERT INTO ({QN}) .* FROM ({QN})", sql, re.S):
            self.remplies.add(re.findall(NOM, m[1])[-1])
            return self._op("source", self.table(m[2]))
        if m := re.match(rf"ALTER TABLE ({QN}) (.*)", sql, re.S):
            return self._structure(m[1], self.table(m[1]), m[2])
        return self._inconnue()

    def _inconnue(self) -> list[Operation]:
        return [Operation("inconnue", ("base entière",), "base entière")]

    def _renommage(self, sql: str) -> list[Operation]:
        if m := re.match(rf"RENAME TABLE ({QN}) TO ({NOM})", sql):
            return self._table_renommee(m[1], m[2])
        if m := re.match(rf"ALTER INDEX ({NOM}) RENAME TO ({NOM})", sql):       # Oracle : l'index suit sa clé, déjà renommée
            return self._op("renommage", self.cles.get(m[2]) or self.cles.get(m[1]))
        quoi, neuf, genre = (x.replace("''", "'") for x in re.search(r"sp_rename N'((?:[^']|'')*)', N'((?:[^']|'')*)', N'(\w+)'", sql).groups())
        noms = re.findall(NOM, quoi)
        if genre == "COLUMN":
            return self._op("renommage", self.tables.get(noms[-2]))
        return self._table_renommee(quoi, self.q(neuf)) if noms[-1] in self.tables else self._cle_renommee(noms[-1], self.q(neuf))

    def _table_renommee(self, cite: str, neuf: str) -> list[Operation]:
        t = self.tables[neuf] = self.tables.pop(re.findall(NOM, cite)[-1])
        return self._op("renommage", t)

    def _cle_renommee(self, a: str, b: str) -> list[Operation]:
        t = self.cles[b] = self.cles.pop(a)
        return self._op("renommage", t)

    def _structure(self, cite: str, t: str | None, suite: str) -> list[Operation]:
        if m := re.match(rf"RENAME TO ({NOM})", suite):
            return self._table_renommee(cite, m[1])
        if m := re.match(rf"RENAME CONSTRAINT ({NOM}) TO ({NOM})", suite):
            return self._cle_renommee(m[1], m[2])
        if m := re.match(rf"RENAME COLUMN ({NOM})", suite):
            return self._op("renommage", t, colonne=m[1], recopie=t in self.genants.values())
        if suite.startswith("COMMENT="):
            return self._op("commentaire", t)
        if m := re.match(rf"DROP COLUMN ({NOM})", suite):
            return self._op("retrait_calcul" if (t, m[1]) in self.calculs else "retrait_colonne", t, colonne=m[1])
        if m := re.match(rf"DROP (?:CONSTRAINT|FOREIGN KEY|CHECK|INDEX) ({NOM})", suite):
            self.genants.pop(m[1], None)
            if m[1] in self.fks:        # la table visée est verrouillée aussi
                return self._op("retrait", *self.fks.pop(m[1]))
            # SQL Server verrouille aussi les tables qui visent celle dont on retire l'unicité (essai).
            visent = [x for x, y in self.fks.values() if y == t] if self.plan.d.NOM == "sqlserver" and self.unites.get(m[1], ("",))[0] == "unique" else []
            return self._op("retrait", t, *visent, fonctionnel=m[1] in self.fonctionnels)
        if m := re.match(rf"ADD (UNIQUE )?KEY {NOM} \(", suite):
            return self._op("unique" if m[1] else "index", t, fonctionnel=bool(FONCTIONNEL.search(suite)))
        if m := re.match(rf"ADD CONSTRAINT ({NOM})\s+(FOREIGN KEY|UNIQUE|CHECK|DEFAULT)\b", suite):
            if m[2] == "CHECK" and self._empeche(suite, {c: b for (x, c), (_, b) in self.colonnes.items() if x == t}):
                self.genants[m[1]] = t
            if m[2] != "FOREIGN KEY":
                return self._op({"UNIQUE": "unique", "CHECK": "check", "DEFAULT": "definition"}[m[2]], t)
            visee, vide = self._visee(suite), t is None and re.findall(NOM, cite)[-1] not in self.remplies
            self.fks[m[1]] = t, visee
            nom = t or f"nouvelle table {re.findall(NOM, cite)[-1][1:-1]}"
            return self._op("fk", t, visee, cible=f"{nom} vers {visee}" if visee else "", vide=vide)
        if m := re.match(rf"ADD (?:COLUMN )?\(?({NOM}) (.*)", suite, re.S):
            c = self.colonnes[t, m[1]][1]
            return self._op("calcul" if c.get("calcul") else "colonne", t, colonne=m[1], b=c, defaut=self.plan.e.defaut(suite.rstrip(")") if suite.startswith("ADD (") else suite, c))
        if m := re.match(rf"(?:ALTER|MODIFY)(?: COLUMN)? \(?({NOM})", suite):
            return self._modification(t, m[1], suite)
        return self._inconnue()

    def _modification(self, t: str | None, col: str, suite: str) -> list[Operation]:
        a, b = self.colonnes[t, col]
        if self.plan.d.NOM == "postgresql":     # une instruction par changement
            genre = "type" if re.match(rf"ALTER COLUMN {NOM} TYPE", suite) else "obligatoire" if suite.endswith(" SET NOT NULL") else \
                "facultative" if suite.endswith(" DROP NOT NULL") else "definition"
        else:
            genre = "type" if self.plan.e.physique(a) != self.plan.e.physique(b) else "definition" if a["nullable"] == b["nullable"] else \
                "facultative" if b["nullable"] else "obligatoire"
        return self._op(genre, t, colonne=col, a=a, b=b, recopie=t in self.genants.values())


# --- ce que chaque base bloque ------------------------------------------------------------
def _agrandit(o: Operation) -> bool:
    """Même famille de type, et toute valeur déjà présente tient sans être touchée."""
    x, y = o.a["type"], o.b["type"]
    if x["base"] != y["base"]:
        return False
    if x["base"] == "decimal":
        return int(x["echelle"] or 0) == int(y["echelle"] or 0) and int(x["precision"] or 18) <= int(y["precision"] or 18)
    return not y["longueur"] or bool(x["longueur"]) and x["longueur"] <= y["longueur"]


def _uuid(o: Operation) -> bool:
    """Une valeur différente par ligne : la base doit écrire chaque ligne."""
    return "uuid" in str((o.b["defaut"] or {}).get("fonction"))


def _postgresql(o: Operation, physique: Callable) -> Effet | None:
    valider = "variante plus douce : règle posée « NOT VALID », puis vérifiée par VALIDATE CONSTRAINT dans une autre transaction"
    match o.genre:
        case "index":           # PG3
            return Effet(ECRITURES, SELON, "variante plus douce : index créé avec CONCURRENTLY, à part, car refusé dans une transaction")
        case "unique":          # PG1 ; niveau relevé par essai
            return Effet(TOUT, SELON, "variante plus douce : index unique créé avec CONCURRENTLY, à part, puis rattaché à la contrainte (USING INDEX)")
        case "fk":              # PG1 : les deux tables
            return Effet(ECRITURES, COURTE if o.vide else SELON, "" if o.vide else valider)
        case "check":
            return Effet(TOUT, SELON, valider)
        case "obligatoire":     # PG1 : lecture évitée si un contrôle déjà vérifié prouve l'absence de vide
            return Effet(TOUT, SELON, "variante plus douce : un contrôle « IS NOT NULL » posé « NOT VALID », puis vérifié à part, évite cette lecture")
        case "type" if not _agrandit(o):
            return Effet(TOUT, SELON, "table et index réécrits, jusqu'au double de place sur le disque")
        case "calcul":
            return Effet(TOUT, SELON, "table et index réécrits, jusqu'au double de place sur le disque")
        case "colonne" if o.defaut and _uuid(o):
            return Effet(TOUT, SELON, "table et index réécrits : la valeur diffère à chaque ligne")
        case "copie" | "a_remplir":
            return Effet(LIGNES, SELON)
        case "trigger":         # PG2 : SHARE ROW EXCLUSIVE
            return Effet(ECRITURES, COURTE)
        case "commentaire" | "source":      # PG2 : ne gêne ni lecture ni écriture
            return None
    return Effet(TOUT, COURTE)


def _sqlserver(o: Operation, physique: Callable) -> Effet | None:
    en_ligne = "variante plus douce : option ONLINE = ON, en édition Enterprise seulement"
    match o.genre:
        case "index":           # MS2, MS4
            return Effet(ECRITURES, SELON, en_ligne)
        case "unique":
            return Effet(TOUT, SELON, en_ligne)
        case "fk" if o.vide:
            return Effet(TOUT, COURTE)
        case "fk" | "check":    # MS1 : NOCHECK est déconseillé par Microsoft, on ne le propose pas
            return Effet(TOUT, SELON, "la variante sans vérification (NOCHECK) est déconseillée par Microsoft")
        case "obligatoire":
            return Effet(TOUT, SELON, en_ligne)
        case "type" if not (_agrandit(o) and o.a["type"]["base"] != "decimal" and "(max)" not in physique(o.b).lower() and (o.b["nullable"] or not o.a["nullable"])):
            return Effet(TOUT, SELON, en_ligne)     # essai : un décimal agrandi est relu en entier
        case "calcul":
            return Effet(TOUT, SELON)
        case "colonne" if o.defaut and _uuid(o):    # MS1 : jamais en ligne
            return Effet(TOUT, SELON, "vrai dans toutes les éditions : la valeur diffère à chaque ligne")
        case "colonne" if o.defaut:
            return Effet(TOUT, SELON, "sauf en édition Enterprise, où une valeur identique pour toutes les lignes s'ajoute sans les réécrire (grands textes exclus)")
        case "retrait_colonne" | "retrait_calcul":  # essai : aucune réécriture ; MS1 cite pourtant ce cas parmi les opérations longues
            return Effet(TOUT, "la documentation annonce une durée longue sur une grande table")
        case "copie" | "a_remplir":
            return Effet(LIGNES_TABLE, SELON)
        case "source":
            return Effet(SOURCE, SELON)
    return Effet(TOUT, COURTE)


def _mysql(o: Operation, physique: Callable) -> Effet | None:
    copie = Effet(ECRITURES, SELON, "la table est recopiée")
    en_ligne = Effet(INSTANT, SELON, "la documentation excepte les tables liées par une suppression en cascade ou qui vide le lien : leurs écritures peuvent attendre")
    if o.recopie:
        return Effet(ECRITURES, SELON, "la table est recopiée, car un de ses contrôles lit une date, une heure ou un grand contenu binaire")
    match o.genre:
        case "index" | "unique":
            return copie if o.fonctionnel else en_ligne
        case "check":
            return copie
        case "retrait" if o.fonctionnel:
            return copie
        case "colonne" | "retrait_colonne" if not (o.defaut or "").startswith("("):      # essai : TOTAL_ROW_VERSIONS s'arrête à 64
            return Effet(INSTANT, COURTE, "sauf si la table a déjà reçu 64 ajouts ou retraits de colonne sur place : elle est alors recopiée")
        case "fk":              # essai : les écritures de la table visée attendent aussi
            return Effet(ECRITURES, COURTE) if o.vide else Effet(ECRITURES, SELON, "la table est recopiée ; la variante sans copie coupe "
                                                                 "foreign_key_checks, et les lignes présentes ne sont alors plus vérifiées")
        case "calcul":
            return copie
        case "colonne" if (o.defaut or "").startswith("("):
            return copie
        case "retrait_calcul" | "obligatoire" | "facultative":
            return en_ligne
        case "type":
            if not (_agrandit(o) and _taille_prefixe(physique(o.a)) == _taille_prefixe(physique(o.b)) != 0):
                return copie
            return Effet(INSTANT, COURTE) if o.a["nullable"] == o.b["nullable"] else en_ligne
        case "copie" | "a_remplir":
            return Effet(LIGNES, SELON)
        case "source":
            return Effet(SOURCE, SELON)
    return Effet(INSTANT, COURTE)


def _taille_prefixe(physique: str) -> int:
    """MY1 : un VARCHAR s'agrandit sur place s'il garde un ou deux octets de longueur. 0 : ce n'est pas un texte court."""
    m = re.fullmatch(r"(varchar|varbinary)\((\d+)\)", physique, re.I)
    return 0 if not m else 1 if int(m[2]) * (4 if m[1].lower() == "varchar" else 1) <= 255 else 2


def _oracle(o: Operation, physique: Callable) -> Effet | None:
    valider = "variante plus douce : règle posée ENABLE NOVALIDATE, puis vérifiée par une seconde instruction ; " + JOURNAL
    match o.genre:
        case "index":           # OR2 : seule la création ONLINE figure parmi les opérations non bloquantes
            return Effet(ECRITURES, SELON, "variante plus douce, en Enterprise Edition : option ONLINE")
        case "unique":
            return Effet(ECRITURES, SELON, "variante plus douce, en Enterprise Edition : index unique créé d'abord avec ONLINE, puis règle posée dessus")
        case "fk" if o.tables and "nouvelle table" in o.cible:
            return Effet(INCONNU, NON_DITE)
        case "fk" | "check":
            return Effet(ECRITURES, SELON, valider)
        case "colonne" if o.defaut and (_uuid(o) or physique(o.b).upper().endswith("LOB")):     # OR3 : un grand texte met chaque ligne à jour
            return Effet(INCONNU, "la durée peut dépendre du nombre de lignes")
        case "colonne":         # OR2, OR3
            return Effet(AUCUN, COURTE, JOURNAL)
        case "obligatoire":
            return Effet(ECRITURES, SELON)
        case "type" if not _agrandit(o) or o.a["nullable"] and not o.b["nullable"]:
            return Effet(ECRITURES, SELON)
        case "retrait_colonne" | "retrait_calcul":
            return Effet(ECRITURES, SELON, "variante plus douce : colonne marquée inutilisée (SET UNUSED ONLINE), place libérée plus tard ; " + JOURNAL)
        case "retrait":
            return Effet(ECRITURES, NON_DITE, "variante plus douce pour une contrainte ou un index : option ONLINE ; " + JOURNAL)
        case "copie" | "a_remplir":
            return Effet(LIGNES, SELON)
        case "source":          # OR6
            return None
        case "calcul" | "trigger" | "commentaire":
            return Effet(INCONNU, NON_DITE)
    return Effet(ECRITURES, NON_DITE)


BASES = {"postgresql": _postgresql, "sqlserver": _sqlserver, "mysql": _mysql, "oracle": _oracle}


def juger(plan: Plan) -> list[tuple[str, Operation, Effet]]:
    """(instruction, opération, effet), dans l'ordre du script. Une table neuve ne gêne personne : elle n'y est pas."""
    lecture, base, out = Lecture(plan), BASES[plan.d.NOM], []
    for sql in plan.etapes:
        for o in lecture.lire(sql):
            effet = Effet("effet inconnu", "durée inconnue", "à essayer sur une copie") if o.genre == "inconnue" else base(o, plan.e.physique)
            if effet:
                out.append((sql, o, effet))
    return out


# --- phrases ----------------------------------------------------------------------------------
ESSAI = "L'outil ne connaît pas la taille de vos tables et n'annonce aucune durée : mesurez-la sur une copie de la base"
FIN = {
    "transaction": "tout le script tient dans une transaction : chaque verrou reste posé jusqu'à la dernière instruction, et les attentes s'additionnent",
    "mysql": "chaque instruction se valide seule et libère ses verrous, mais elle attend d'abord la fin des transactions ouvertes sur la table ; pendant "
             "cette attente, les nouvelles requêtes sur la table attendent aussi",
    "oracle": "chaque instruction de structure se valide seule ; par défaut (DDL_LOCK_TIMEOUT = 0), celle qui trouve une transaction ouverte sur la table "
              "échoue au lieu d'attendre, et le script s'arrête au milieu. Ces lignes viennent de la documentation d'Oracle 19c, sans essai",
}


def signaler(plan: Plan) -> list[str]:
    """Une ligne par genre d'opération dont la durée compte ; celles qui ont le même effet sans cela sont réunies."""
    groupes: dict[tuple, tuple[dict[str, None], dict[str, None]]] = {}
    jugees = juger(plan)
    for _, o, e in jugees:
        quoi, cibles = groupes.setdefault((e,) if e.duree in (COURTE, NON_DITE) else (e, o.genre), ({}, {}))
        quoi[QUOI[o.genre]] = None
        cibles.update(dict.fromkeys(o.tables if e.duree in (COURTE, NON_DITE) and o.genre != "fk" else [o.cible]))
    if not groupes:
        return []
    ordre = sorted(groupes.items(), key=lambda x: (NON_DITE, COURTE).index(x[0][0].duree) + 1 if x[0][0].duree in (NON_DITE, COURTE) else 0)      # tri stable : ce qui peut durer d'abord
    out = [f"{', '.join(quoi)}, sur {', '.join(cibles)} : {cle[0].bloque} ; {cle[0].duree}" + (f" ; {cle[0].conseil}" if cle[0].conseil else "")
           for cle, (quoi, cibles) in ordre]
    if plan.e.TRANSACTION:
        fermees = list(dict.fromkeys(t for _, o, e in jugees if e.bloque == TOUT for t in o.tables))
        lues = [t for t in dict.fromkeys(t for _, o, e in jugees if e.bloque == ECRITURES for t in o.tables) if t not in fermees]
        fin = FIN["transaction"] + (f" ; ni lecture ni écriture pendant ce temps sur {', '.join(fermees)}" if fermees else "") + (
            f" ; lecture seule sur {', '.join(lues)}" if lues else "")
    else:
        fin = FIN[plan.d.NOM]
    return [*out, f"{fin}. Prévoyez une fenêtre de maintenance, application arrêtée. {ESSAI}"]
