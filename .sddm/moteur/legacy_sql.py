"""Lecture prudente d'un script SQL déposé : ce qui crée la structure, et rien d'autre.

Liste blanche : une instruction dont la forme n'est pas prévue ici est refusée, jamais devinée. Le moteur ne joue
que les instructions acceptées, réécrites sans leurs commentaires. Un refus ne recopie pas de valeur du script.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

REMEDES = {
    "sqlserver": "dans SSMS, « Générer des scripts », option « Schéma uniquement », en ne cochant que les tables, sans "
                 "« Script DROP » ni autorisations",
    "postgresql": "pg_dump --schema-only --no-owner --no-privileges, tables seulement (option -t)",
    "mysql": "mysqldump --no-data --skip-add-drop-table --skip-triggers, sans --databases",
    "oracle": "DBMS_METADATA.GET_DDL sur les tables, sans propriétaire ni clauses de stockage"}

_CHAINE = r"[nN]?'(?:[^']|'')*'"
_MOT = r"\d+\.\d+|[\w$#@]+"
_JETONS = {
    "sqlserver": rf"(?P<vide>\s+|--[^\n]*)|(?P<bloc>/\*)|(?P<chaine>{_CHAINE})|(?P<cite>\[(?:[^\]]|\]\])*\]|\"(?:[^\"]|\"\")*\")",
    "postgresql": r"(?P<vide>\s+|--[^\n]*|(?m:^)\\(?:un)?restrict\b[^\n]*)|(?P<bloc>/\*)|(?P<chaine>[eE]'(?:[^'\\]|\\.|'')*'|'(?:[^']|'')*')"
                  r"|(?P<dollar>\$(?:[^\W\d]\w*)?\$)|(?P<cite>\"(?:[^\"]|\"\")*\")",
    # /*!40101 … */ n'est pas un commentaire pour MySQL : son contenu est lu, et contrôlé, comme le reste.
    "mysql": r"(?P<vide>\s+|--(?=\s|\Z)[^\n]*|\#[^\n]*|/\*!\d*|\*/|/\*(?!!).*?\*/)|(?P<bloc>/\*)"
             r"|(?P<chaine>'(?:[^'\\]|\\.|'')*'|\"(?:[^\"\\]|\\.|\"\")*\")|(?P<cite>`(?:[^`]|``)*`)",
    "oracle": rf"(?P<vide>\s+|--[^\n]*|/\*.*?\*/)|(?P<bloc>/\*)|(?P<chaine>[nN]?[qQ]'\[.*?\]'|[nN]?[qQ]'\(.*?\)'|[nN]?[qQ]'\{{.*?\}}'|{_CHAINE})"
              r"|(?P<cite>\"[^\"]*\")"}
JETONS = {k: re.compile(rf"{v}|(?P<mot>{_MOT})|(?P<signe>.)", re.S) for k, v in _JETONS.items()}
IMBRIQUES = ("sqlserver", "postgresql")     # moteurs où /* */ s'imbrique
_SQLPLUS = re.compile(r"[ \t]*(SET(?!\s+(ROLE|TRANSACTION|CONSTRAINTS?)\b)|SHOW|WHENEVER|PROMPT|REM|REMARK|DEFINE|UNDEFINE|EXIT|QUIT)\b[^\n]*", re.I)

# --- formes acceptées : § nom cité ou composé, () groupe entre parenthèses, ' texte --------------------
_N = r"(?:§|[\w$#@]+)"
_STOCKAGE = (r"(?: (?:SEGMENT CREATION (?:IMMEDIATE|DEFERRED)|(?:PCTFREE|PCTUSED|INITRANS|MAXTRANS) \d+|NOCOMPRESS|COMPRESS|LOGGING"
             rf"|NOLOGGING|NOCACHE|CACHE|NOPARALLEL|MONITORING|STORAGE \(\)|TABLESPACE {_N}|COMPUTE STATISTICS|REVERSE))*")
_OPTION_MYSQL = (rf"(?: ,)?(?: DEFAULT)? (?:ENGINE(?: =)? (?:INNODB|MYISAM)|(?:CHARSET|CHARACTER SET|COLLATE)(?: =)? (?:{_N}|')|COMMENT(?: =)? '"
                 r"|ROW_FORMAT(?: =)? \w+|(?:AUTO_INCREMENT|KEY_BLOCK_SIZE|STATS_PERSISTENT|STATS_AUTO_RECALC|STATS_SAMPLE_PAGES|CHECKSUM"
                 r"|MAX_ROWS|MIN_ROWS|AVG_ROW_LENGTH|PACK_KEYS|DELAY_KEY_WRITE)(?: =)? \w+)")
FORMES = {
    "sqlserver": [
        ("table", rf"CREATE TABLE {_N} \(\)(?: (?:ON|TEXTIMAGE_ON) {_N}(?: \(\))?| WITH \(\))*"),
        ("index", rf"CREATE (?:UNIQUE )?(?:(?:NON)?CLUSTERED )?INDEX {_N} ON {_N} \(\)(?: INCLUDE \(\))?(?: WHERE .+?)?(?: WITH \(\))?(?: ON {_N}(?: \(\))?)?"),
        ("alter", rf"ALTER TABLE {_N} (?:WITH (?:NO)?CHECK )?ADD .+"),
        ("alter", rf"ALTER TABLE {_N} (?:NO)?CHECK CONSTRAINT {_N}"),
        ("autre", rf"CREATE SCHEMA {_N}(?: AUTHORIZATION {_N})?"),
        ("autre", rf"CREATE TYPE {_N} FROM {_N}(?: \(\))?(?: NOT)?(?: NULL)?"),
        ("autre", rf"CREATE SEQUENCE {_N}(?: .+)?")],
    "postgresql": [
        ("table", rf"CREATE (?:UNLOGGED )?TABLE (?:IF NOT EXISTS )?{_N} \(\)(?: INHERITS \(\)| PARTITION BY (?:RANGE|LIST|HASH) \(\)| WITH \(\)| WITHOUT OIDS)*"),
        ("index", rf"CREATE (?:UNIQUE )?INDEX (?:IF NOT EXISTS )?{_N} ON (?:ONLY )?{_N}(?: USING \w+)? \(\)(?: INCLUDE \(\))?(?: NULLS (?:NOT )?DISTINCT)?(?: WITH \(\))?(?: WHERE .+)?"),
        ("autre", rf"CREATE SCHEMA (?:IF NOT EXISTS )?{_N}(?: AUTHORIZATION {_N})?"),
        ("autre", rf"CREATE TYPE {_N} AS (?:ENUM )?\(\)"),
        ("autre", rf"CREATE DOMAIN {_N} .+"),
        ("autre", rf"CREATE SEQUENCE (?:IF NOT EXISTS )?{_N}(?: .+)?"),
        ("autre", rf"ALTER SEQUENCE {_N} OWNED BY {_N}")],
    "mysql": [
        ("table", rf"CREATE TABLE (?:IF NOT EXISTS )?{_N} \(\)(?:{_OPTION_MYSQL})*"),
        ("index", rf"CREATE (?:UNIQUE |FULLTEXT |SPATIAL )?INDEX {_N}(?: USING \w+)? ON {_N} \(\)(?: USING \w+)?(?: COMMENT ')?")],
    "oracle": [
        ("table", rf"CREATE TABLE {_N} \(\){_STOCKAGE}"),
        ("index", rf"CREATE (?:UNIQUE |BITMAP )?INDEX {_N} ON {_N} \(\){_STOCKAGE}"),
        ("alter", rf"ALTER TABLE {_N} (?:ADD|MODIFY) .+"),
        ("autre", rf"CREATE SEQUENCE {_N}(?: .+)?")]}
# ALTER TABLE se lit action par action là où une virgule peut en ajouter une autre.
ACTIONS = {
    "postgresql": (rf"ALTER TABLE (?:IF EXISTS )?(?:ONLY )?{_N} ",
                   rf"ADD (?!GENERATED).+|ALTER (?:COLUMN )?{_N} (?:SET DEFAULT .+|SET NOT NULL|SET STORAGE \w+|SET STATISTICS \d+"
                   r"|ADD GENERATED (?:ALWAYS|BY DEFAULT) AS IDENTITY(?: \(\))?)"),
    "mysql": (rf"ALTER TABLE {_N} ", r"ADD (?!PARTITION).+|MODIFY .+|AUTO_INCREMENT(?: =)? \d+")}
# Réglages de session et descriptions que tout outil d'export écrit : jamais joués, mais annoncés.
IGNOREES = {
    "sqlserver": rf"SET .+|USE {_N}|(?:EXEC|EXECUTE) SP_ADDEXTENDEDPROPERTY .+",
    "postgresql": r"SET .+|SELECT PG_CATALOG\.SET_CONFIG \(\)|BEGIN(?: TRANSACTION)?|START TRANSACTION|COMMIT|COMMENT ON .+",
    "mysql": rf"SET .+|USE {_N}|BEGIN|START TRANSACTION|COMMIT",
    "oracle": r"COMMENT ON .+"}

DONNEES = {"INSERT", "UPDATE", "DELETE", "MERGE", "COPY", "LOAD", "REPLACE", "BULK", "UPSERT"}
# Jamais admis, même entre parenthèses.
PARTOUT = {"SELECT", "INSERT", "EXEC", "EXECUTE", "MERGE", "OPENROWSET", "OPENQUERY", "OPENDATASOURCE"}
# T-SQL enchaîne des instructions sans « ; » : ces mots en commencent une, sauf dans « ON DELETE SET NULL ».
DEBUTS_TSQL = {"CREATE", "ALTER", "DROP", "INSERT", "UPDATE", "DELETE", "MERGE", "SELECT", "EXEC", "EXECUTE", "TRUNCATE", "SET", "USE",
               "GRANT", "DENY", "REVOKE", "DECLARE", "BEGIN", "COMMIT", "ROLLBACK", "SAVE", "IF", "WHILE", "PRINT", "RAISERROR", "THROW",
               "BACKUP", "RESTORE", "BULK", "DBCC", "SHUTDOWN", "KILL", "RECONFIGURE", "WAITFOR", "ENABLE", "DISABLE", "CHECKPOINT", "REVERT",
               "OPEN", "CLOSE", "FETCH", "DEALLOCATE", "GOTO", "RETURN", "ADD", "RECEIVE", "SEND", "WRITETEXT", "UPDATETEXT", "READTEXT"}


class ScriptRefuse(ValueError):
    """Raison à montrer telle quelle à l'utilisateur."""


@dataclass(frozen=True)
class Jeton:
    genre: str      # mot, cite, chaine, signe
    texte: str
    debut: int
    fin: int

    @property
    def mot(self) -> str:
        return self.texte.upper() if self.genre == "mot" else ""


@dataclass
class Instruction:
    jetons: list[Jeton]
    sql: str = ""
    genre: str = ""                 # table, index, alter, autre
    table: tuple[str, ...] = ()     # nom composé, tel qu'écrit et sans délimiteur


@dataclass
class Analyse:
    moteur: str
    script: str
    gardees: list[Instruction] = field(default_factory=list)
    ignorees: list[str] = field(default_factory=list)      # réglages non joués, par genre


def nu(j: Jeton) -> str:
    """Nom sans ses délimiteurs."""
    if j.genre != "cite":
        return j.texte
    f = j.texte[-1]
    return j.texte[1:-1].replace(f + f, f)


def _ligne(script: str, i: int) -> int:
    return script.count("\n", 0, i) + 1


def jetons(script: str, moteur: str) -> list[Jeton]:
    out, i, motif = [], 0, JETONS[moteur]
    while i < len(script):
        debut_ligne = i == 0 or script[i - 1] == "\n"
        if moteur == "oracle" and debut_ligne and (not out or out[-1].texte in (";", "\n/")):
            if m := _SQLPLUS.match(script, i):
                i = m.end()
                continue
        if moteur == "oracle" and debut_ligne and (m := re.compile(r"[ \t]*/[ \t]*(?=\r?\n|\Z)").match(script, i)):
            out.append(Jeton("signe", "\n/", i, m.end()))       # « / » seul : fin d'instruction
            i = m.end()
            continue
        m = motif.match(script, i)
        debut, i, genre = i, m.end(), m.lastgroup
        if genre == "bloc":
            niveau = 1 if moteur in IMBRIQUES else 0
            while niveau and (n := re.compile(r"/\*|\*/").search(script, i)):
                niveau, i = niveau + (1 if n[0] == "/*" else -1), n.end()
            if niveau or moteur not in IMBRIQUES:
                raise ScriptRefuse(f"ligne {_ligne(script, debut)} : commentaire jamais fermé")
        elif genre == "dollar":
            fin = script.find(m[0], i)
            if fin < 0:
                raise ScriptRefuse(f"ligne {_ligne(script, debut)} : texte jamais fermé")
            i = fin + len(m[0])
            out.append(Jeton("chaine", script[debut:i], debut, i))
        elif genre == "signe" and m[0] in "'\"`[" and not (moteur == "postgresql" and m[0] == "["):
            raise ScriptRefuse(f"ligne {_ligne(script, debut)} : texte ou nom jamais fermé")
        elif genre != "vide":
            out.append(Jeton(genre, m[0], debut, i))
    return out


def _lots(script: str, js: list[Jeton], moteur: str) -> list[list[Jeton]]:
    """Une liste de jetons par instruction."""
    lots, courant, niveau = [], [], 0

    def clore() -> None:
        nonlocal courant, niveau
        if courant:
            lots.append(courant)
        courant, niveau = [], 0
    for j in js:
        if j.texte == "\n/" or (j.texte == ";" and j.genre == "signe"):
            clore()
            continue
        if moteur == "sqlserver":
            if j.mot == "GO" and script[script.rfind("\n", 0, j.debut) + 1:(script.find("\n", j.fin) + 1 or len(script) + 1) - 1].strip().upper() == "GO":
                clore()
                continue
            avant = courant[-1].mot if courant else ""
            suite = avant == "ON" or (j.mot == "SET" and avant in ("DELETE", "UPDATE")) or (
                j.mot == "ADD" and courant[0].mot == "ALTER" if courant else False)
            if courant and niveau == 0 and j.mot in DEBUTS_TSQL and not suite:
                clore()
        if j.genre == "signe":
            niveau = max(0, niveau + {"(": 1, ")": -1}.get(j.texte, 0))
        courant.append(j)
    clore()
    return lots


def _forme(js: list[Jeton]) -> tuple[str, list[tuple[str, ...]]]:
    """Squelette de l'instruction, et ses noms cités ou composés dans l'ordre."""
    out, noms, niveau, i = [], [], 0, 0
    while i < len(js):
        j = js[i]
        if j.genre == "signe" and j.texte in "()":
            if niveau == 0 and j.texte == "(":
                out.append("()")
            niveau += 1 if j.texte == "(" else -1
            if niveau < 0:
                return "PARENTHESE EN TROP", []
        elif niveau:
            pass
        elif j.genre in ("mot", "cite"):
            parts = [nu(j)]
            while i + 2 < len(js) and js[i + 1].texte == "." and js[i + 2].genre in ("mot", "cite"):
                parts.append(nu(js[i + 2]))
                i += 2
            simple = ".".join(parts).upper()
            if len(parts) == 1 and j.genre == "mot" or simple == "PG_CATALOG.SET_CONFIG":
                out.append(simple)
            elif simple in ("SYS.SP_ADDEXTENDEDPROPERTY", "SP_ADDEXTENDEDPROPERTY"):
                out.append("SP_ADDEXTENDEDPROPERTY")
            else:
                out.append("§")
            noms.append(tuple(parts))
        else:
            out.append("'" if j.genre == "chaine" else j.texte)
        i += 1
    return (" ".join(out) if niveau == 0 else "PARENTHESE JAMAIS FERMEE"), noms


def sql(script: str, js: list[Jeton]) -> str:
    """L'instruction sans ses commentaires, retours à la ligne gardés."""
    out, avant = [], None
    for j in js:
        if avant is not None and j.debut > avant:
            out.append("\n" if "\n" in script[avant:j.debut] else " ")
        out.append(j.texte)
        avant = j.fin
    return "".join(out)


def decouper(js: list[Jeton]) -> list[list[Jeton]]:
    """Morceaux séparés par une virgule hors parenthèses."""
    out, niveau = [[]], 0
    for j in js:
        if j.genre == "signe":
            niveau += {"(": 1, ")": -1}.get(j.texte, 0)
            if j.texte == "," and niveau == 0:
                out.append([])
                continue
        out[-1].append(j)
    return [x for x in out if x]


def _hors_base(js: list[Jeton], moteur: str) -> bool:
    """Un nom qui désigne une autre base du serveur : base.table en MySQL, base.schéma.table en SQL Server."""
    points = [k for k, j in enumerate(js) if j.texte == "." and j.genre == "signe"]
    if moteur == "mysql":
        return bool(points)
    return moteur == "sqlserver" and any(k + 1 in points or k + 2 in points for k in points)


def _classer(js: list[Jeton], moteur: str) -> tuple[str, list[tuple[str, ...]]]:
    """Genre de l'instruction : table, index, alter, autre, ignoree ; vide si elle est refusée."""
    forme, noms = _forme(js)
    if re.fullmatch(IGNOREES[moteur], forme, re.S) and (
            "SET_CONFIG" not in forme or len(js) > 5 and js[5].texte == "'search_path'"):
        return "ignoree", noms
    if {j.mot for j in js} & PARTOUT or _hors_base(js, moteur):
        return "", noms
    for genre, motif in FORMES[moteur]:
        if re.fullmatch(motif, forme, re.S):
            return genre, noms
    if moteur in ACTIONS:
        tete, action = ACTIONS[moteur]
        if m := re.match(tete, forme):
            morceaux = decouper(js)
            formes = [forme[m.end():].split(" , ")[0]] + [_forme(x)[0] for x in morceaux[1:]]
            if all(re.fullmatch(action, f, re.S) for f in formes):
                return "alter", noms
    return "", noms


def _table_visee(js: list[Jeton], genre: str) -> tuple[str, ...]:
    """Nom qui suit TABLE, ou ON pour un index."""
    k = next(i for i, j in enumerate(js) if j.mot == ("ON" if genre == "index" else "TABLE")) + 1
    while js[k].mot in ("IF", "NOT", "EXISTS", "ONLY"):
        k += 1
    nom = [nu(js[k])]
    while k + 2 < len(js) and js[k + 1].texte == ".":
        nom.append(nu(js[k + 2]))
        k += 2
    return tuple(nom)


def analyser(script: str, moteur: str) -> Analyse:
    """Lève ScriptRefuse, avec chaque ligne en cause, avant toute exécution."""
    script = script.removeprefix("\ufeff")
    a, refus, donnees = Analyse(moteur, script), [], False
    ignorees: dict[str, int] = {}
    for js in _lots(script, jetons(script, moteur), moteur):
        genre, _ = _classer(js, moteur)
        # Jamais les valeurs : seulement les premiers mots et noms.
        fin = next((k for k, j in enumerate(js) if j.genre == "chaine" or j.texte == "(" or j.mot == "VALUES"), len(js))
        debut = " ".join(j.texte for j in js[:min(fin, 6)])[:80].replace(" . ", ".")
        if genre == "ignoree":
            cle = "description" if js[0].mot in ("COMMENT", "EXEC", "EXECUTE") else js[0].mot
            ignorees[cle] = ignorees.get(cle, 0) + 1
        elif not genre:
            est_donnee = js[0].mot in DONNEES
            donnees |= est_donnee
            autre_base = "un nom désigne une autre base ; " if _hors_base(js, moteur) else ""
            refus.append(f"ligne {_ligne(script, js[0].debut)}, {autre_base}« {debut} » : "
                         + ("ce sont des données" if est_donnee else "autre chose que la création d'une table, d'une clé, d'une contrainte ou d'un index"))
        else:
            a.gardees.append(Instruction(js, sql(script, js), genre, _table_visee(js, genre) if genre != "autre" else ()))
    if refus:
        reste = f" ; et {len(refus) - 5} autre(s)" if len(refus) > 5 else ""
        raise ScriptRefuse("script refusé, rien n'a été exécuté : " + " ; ".join(refus[:5]) + reste
                           + (". Retire les données du dossier d'entrée" if donnees else "")
                           + f". Exporte la structure seule : {REMEDES[moteur]}")
    if not any(i.genre == "table" for i in a.gardees):
        raise ScriptRefuse("script refusé : aucune création de table trouvée")
    a.ignorees = [f"{k} ({n})" for k, n in sorted(ignorees.items())]
    return a


# --- extraits exacts du script, pour citer --------------------------------------------------------------
@dataclass
class Extrait:
    texte: str
    mots: set[str]
    noms: set[str]                  # noms en minuscules
    colonne: str | None = None      # nom de la colonne définie, en minuscules


HORS_COLONNE = {"CONSTRAINT", "PRIMARY", "UNIQUE", "FOREIGN", "CHECK", "INDEX", "KEY", "FULLTEXT", "SPATIAL", "EXCLUDE", "LIKE", "PERIOD", "SUPPLEMENTAL"}


def _extrait(script: str, js: list[Jeton], colonne: str | None = None) -> Extrait:
    return Extrait(script[js[0].debut:js[-1].fin], {j.mot for j in js if j.mot},
                   {nu(j).casefold() for j in js if j.genre in ("mot", "cite")}, colonne)


def extraits(script: str, i: Instruction) -> tuple[Extrait, list[Extrait]]:
    """(en-tête, morceaux) : une définition de colonne ou de contrainte par morceau."""
    if i.genre != "table":
        return _extrait(script, i.jetons), [_extrait(script, x) for x in decouper(i.jetons)]
    ouvre = next(k for k, j in enumerate(i.jetons) if j.texte == "(" and j.genre == "signe")
    niveau, ferme = 0, len(i.jetons) - 1
    for k in range(ouvre, len(i.jetons)):
        if i.jetons[k].genre == "signe":
            niveau += {"(": 1, ")": -1}.get(i.jetons[k].texte, 0)
        if niveau == 0:
            ferme = k
            break
    return _extrait(script, i.jetons[:ouvre]), [
        _extrait(script, x, None if x[0].mot in HORS_COLONNE else nu(x[0]).casefold()) for x in decouper(i.jetons[ouvre + 1:ferme])]
