"""Un script écrit par l'IA est-il sans danger ? Contrôlé avant toute livraison et avant toute exécution. Sans IA, sans serveur.

L'IA lit des documents qu'elle n'a pas écrits : une phrase piégée, ou une simple erreur, peut glisser un ordre dangereux dans son script. Ce module ne cherche
pas le mal, il **n'accepte que ce qu'il connaît** : chaque ordre doit être d'un genre attendu, et certains mots sont refusés partout, corps des triggers compris.
Un texte qui se lirait de deux façons selon la base (`\\'`, commentaire exécutable, texte sur plusieurs lignes) est refusé lui aussi : c'est par là qu'un ordre se cache.

Trois modes : `ajout`, vues et règles posées sur les tables du moteur ; `entier`, script complet d'une base que le moteur n'écrit pas ; `evolution`.
Limite, à dire : ceci juge ce que le script a le droit de faire, pas si une règle est juste.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

GUILLEMET_TEXTE = ("mysql", "mariadb", "bigquery", "databricks")        # "x" y est un texte, pas un nom
ECHAPPE = ("bigquery", "databricks", "snowflake")       # \' y est la seule façon, ou la façon habituelle, d'écrire une apostrophe
DOLLARS = ("postgresql", "redshift", "snowflake")
CROCHETS = ("sqlserver", "sqlite")
DELIMITEURS = ("mysql", "mariadb")
# Caractères qui se lisent autrement qu'ils ne s'exécutent : invisibles, sens d'écriture, contrôle.
INVISIBLES = re.compile("[\u200b-\u200f\u202a-\u202e\u2028\u2029\u2060-\u2064\u2066-\u206f\ufeff\u00ad\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

ECRITURES = {"insert", "update", "delete", "merge", "truncate"}
# Refusés dès qu'ils commencent un ordre, où que ce soit : un ordre ne commence jamais après « ( », « , », « . » ou un opérateur.
ORDRES = {
    "grant": "donne des droits", "revoke": "retire des droits", "deny": "retire des droits", "exec": "lance une commande construite ou une procédure",
    "execute": "lance une commande construite ou une procédure", "call": "lance une procédure", "do": "lance du code", "prepare": "prépare une commande construite",
    "copy": "lit ou écrit un fichier", "load": "lit un fichier", "unload": "écrit un fichier", "export": "écrit un fichier", "bulk": "lit un fichier", "backup": "écrit un fichier",
    "restore": "remplace une base", "attach": "ouvre une autre base", "detach": "ferme une base", "use": "change de base", "kill": "coupe une connexion",
    "shutdown": "arrête le serveur", "reconfigure": "change le serveur", "dbcc": "agit sur le serveur", "waitfor": "bloque le serveur", "handler": "lit une table sans contrôle",
    "install": "installe un module", "uninstall": "retire un module", "purge": "efface définitivement", "flashback": "ramène d'anciennes données", "reassign": "change un propriétaire",
    "listen": "écoute un canal", "notify": "envoie un message", "setuser": "change d'utilisateur", "revert": "change d'utilisateur", "disable": "coupe une protection",
    "enable": "change une protection", "host": "lance une commande du système", "spool": "écrit un fichier", "source": "lance un autre fichier", "system": "lance une commande du système",
    "connect": "change de connexion", "start": "lance un autre fichier"}
# Fonctions et modules refusés partout : ils sortent de la base, attendent, ou exécutent un texte.
OUTILS = re.compile(r"xp_\w+|sp_\w+|dbms_\w+|utl_\w+|owa_\w+|pg_(?!typeof$|trigger_depth$|advisory_xact_lock$|catalog$)\w+|lo_(import|export|unlink|put|from_bytea)|dblink\w*|"
                    r"postgres_fdw|openrowset|opendatasource|openquery|openxml|load_file|load_extension|outfile|dumpfile|infile|sys_(exec|eval)|httpuritype|extproc|set_config|"
                    r"query_to_xml\w*|database_to_xml\w*|get_lock|autonomous_transaction|impersonate|authid|javascript|external_query|remote_query|fn_get_audit_file|fn_xe_\w+|"
                    r"system\$\w+|result_scan|http_\w+|ai_\w+|ml_\w+", re.I)
AVEC_PARENTHESE = {"sleep", "benchmark"}
OUTILS_PERMIS = {"sp_addextendedproperty"}
OUTILS_EVOLUTION = OUTILS_PERMIS | {"sp_rename", "sp_updateextendedproperty", "sp_dropextendedproperty"}
CREE = {"ajout": {"view", "trigger", "function", "index"}, "entier": {"view", "trigger", "function", "index", "table", "sequence", "type", "schema", "keyspace"},
        "evolution": {"view", "trigger", "function", "index", "table", "sequence", "type", "schema", "procedure"}}
MODIFIEURS = {"or", "replace", "alter", "unique", "clustered", "nonclustered", "bitmap", "force", "noforce", "editionable", "noneditionable", "materialized", "recursive",
              "constraint", "algorithm", "merge", "undefined", "temptable", "sql", "security", "invoker", "=", "transient", "temporary", "temp", "local", "global", "secure",
              "columnstore", "spatial", "fulltext", "hybrid", "dynamic", "live"}
REGLAGES = {"nocount", "xact_abort", "quoted_identifier", "ansi_nulls", "ansi_padding", "ansi_warnings", "arithabort", "concat_null_yields_null", "numeric_roundabort", "names",
            "client_encoding", "sql_mode", "define", "sqlblanklines", "echo", "feedback", "time_zone", "transaction", "noexec", "lock_timeout", "statement_timeout"}
RETIRABLES = {"constraint", "index", "trigger", "view", "function", "procedure", "foreign", "primary", "key", "default", "not", "identity", "expression", "check", "unique",
              "materialized", "sequence"}
AVANT_NOM = {"(", ",", ".", "=", "<", ">", "+", "-", "*", "/", "|", "%", "@"}


class Douteux(Exception):
    """Le texte peut se lire de deux façons : rien de ce qui suit n'est sûr."""


@dataclass(frozen=True)
class Jeton:
    genre: str      # mot, nom (entre guillemets), texte, signe, fin (d'un ordre), ouvre et ferme (un corps entre dollars)
    v: str
    ligne: int


# --- lecture ------------------------------------------------------------------------------------------
def jetons(sql: str, base: str) -> list[Jeton]:
    """Découpe comme la base, au plus strict : ce qui dépend d'un réglage du serveur ou du client est refusé."""
    out: list[Jeton] = []
    i, n, delim, sql = 0, 1, ";", sql.replace("\r\n", "\n").removeprefix("\ufeff")
    corps: list[str] = []       # dollars ouverts

    def refuser(quoi: str) -> None:
        raise Douteux(f"ligne {n} : {quoi}")
    while i < len(sql):
        c, debut_ligne = sql[i], not sql[sql.rfind("\n", 0, i) + 1:i].strip()
        if c == "\n":
            n, i = n + 1, i + 1
            continue
        if c.isspace():
            i += 1
            continue
        ligne = sql[i:(k if (k := sql.find("\n", i)) >= 0 else len(sql))]
        if debut_ligne and not corps:
            nue = ligne.strip()
            if base == "sqlserver" and re.fullmatch(r"go(\s+\d+)?", nue, re.I):
                if nue.lower() != "go":
                    refuser("« GO n » rejoue un lot : écris « GO »")
                out.append(Jeton("fin", "go", n))
                i += len(ligne)
                continue
            if base == "oracle" and nue == "/":
                out.append(Jeton("fin", "/", n))
                i += len(ligne)
                continue
            if base == "oracle" and re.fullmatch(r"show\s+errors?;?", nue, re.I):     # affiche, ne change rien
                i += len(ligne)
                continue
            if base in DELIMITEURS and (m := re.match(r"delimiter[ \t]+(\S+)[ \t]*$", ligne, re.I)):
                if m[1] not in (";", "//", "$$", ";;", "|", "||"):
                    refuser(f"délimiteur {m[1]} : écris DELIMITER //")
                delim, i = m[1], i + len(ligne)
                continue
            if nue[0] in "!@#:" and not (nue[0] == "#" and base in ("mysql", "mariadb", "bigquery")) and not (nue[0] == "@" and base == "sqlserver"):
                refuser(f"« {nue[:40]} » est une commande de l'outil qui lance le script")
        if delim != ";" and sql.startswith(delim, i) and not corps:
            out.append(Jeton("fin", delim, n))
            i += len(delim)
        elif sql.startswith("--", i):
            if base in DELIMITEURS and i + 2 < len(sql) and not sql[i + 2].isspace():
                refuser("« -- » sans espace n'est pas un commentaire pour cette base")
            i += len(ligne)
        elif c == "#" and base in ("mysql", "mariadb", "bigquery"):
            i += len(ligne)
        elif sql.startswith("/*", i):
            if re.match(r"/\*\s*(!|M!)", sql[i:i + 8], re.I):
                refuser("commentaire que la base exécute (/*! … */)")
            fin = sql.find("*/", i + 2)
            if fin < 0 or "/*" in sql[i + 2:fin]:
                refuser("commentaire jamais fermé, ou placé dans un autre")
            n, i = n + sql.count("\n", i, fin), fin + 2
        elif c in "'\"`" or c == "[" and base in CROCHETS:
            i, valeur = _entre(sql, i, base, refuser)
            avant = out[-1] if out else None
            if c == "'" and avant and avant.genre == "mot" and avant.v in ("e", "q", "nq", "r", "b", "rb", "u") and sql[i - len(valeur) - 3:i - len(valeur) - 2].isalpha():
                refuser(f"texte écrit {avant.v.upper()}'…' : écris '…'")
            out.append(Jeton("texte" if c == "'" or c == '"' and base in GUILLEMET_TEXTE else "nom", valeur.lower() if c != "'" else valeur, n))
        elif c == "$" and base in DOLLARS and (m := re.match(r"\$([^\W\d]\w*)?\$", sql[i:])) and not (i and re.match(r"[\w$]", sql[i - 1])):
            if corps and corps[-1] == m[0]:
                corps.pop()
                out.append(Jeton("ferme", m[0], n))
            elif corps:
                refuser("un corps entre dollars dans un autre")
            else:
                if sql.find(m[0], i + len(m[0])) < 0:
                    refuser(f"{m[0]} jamais fermé")
                corps.append(m[0])
                out.append(Jeton("ouvre", m[0], n))
            i += len(m[0])
        elif m := re.match(r"[\w$#]+", sql[i:]):
            mot = m[0].split(delim)[0] if delim != ";" else m[0]        # END$$ : le client coupe là, même collé au mot
            out.append(Jeton("mot", mot.lower(), n))
            i += len(mot)
        elif c == "\\":
            refuser("« \\ » hors d'un texte lance une commande de l'outil qui joue le script")
        else:
            out.append(Jeton("fin" if c == ";" and delim == ";" and not corps else "signe", c, n))
            i += 1
    return out


def _entre(sql: str, i: int, base: str, refuser) -> tuple[int, str]:
    """(position après la fermeture, contenu) d'un texte ou d'un nom entre guillemets."""
    ferme, j = {"[": "]"}.get(sql[i], sql[i]), i + 1
    if sql.startswith(sql[i] * 3, i) and base in ("bigquery", "databricks", "redshift"):
        refuser("texte entre triples guillemets : écris '…'")
    while True:
        if j >= len(sql) or sql[j] == "\n":
            refuser("texte ou nom jamais fermé sur sa ligne")
        if sql[j] == "\\" and ferme in "'\"":
            if base in ECHAPPE or sql[j + 1:j + 2] == "\\":
                j += 2
                continue
            if sql[j + 1:j + 2] == ferme:
                refuser("« \\' » se lit autrement selon la base : double l'apostrophe, ''")
        if sql[j] == ferme:
            if sql[j + 1:j + 2] == ferme:
                j += 2
                continue
            return j + 1, sql[i + 1:j]
        j += 1


def ordres(js: list[Jeton], base: str) -> list[list[Jeton]]:
    """Un ordre par élément. Le code d'un trigger va jusqu'à ce qui le termine vraiment dans cette base."""
    out, ici, n = [], [], 0
    for j in js:
        n += (j.genre == "ouvre") - (j.genre == "ferme")
        if j.genre == "fin" and not n and not (j.v == ";" and _a_un_corps(ici) and _continue(ici, base)):
            if ici:
                out.append(ici)
            ici = []
        else:
            ici.append(j)
    return [*out, ici] if ici else out


def _a_un_corps(ordre: list[Jeton]) -> bool:
    return _genre(ordre) in ("trigger", "function", "procedure") or bool(ordre) and ordre[0].v in ("begin", "declare", "if")


def _continue(ordre: list[Jeton], base: str) -> bool:
    if base in ("sqlserver", "oracle"):     # GO, ou « / » seul sur sa ligne
        return ordre[0].v == "create"
    return base not in (*DELIMITEURS, *DOLLARS) and any(j.v == "begin" for j in ordre) and ordre[-1].v != "end"


def _genre(ordre: list[Jeton]) -> str | None:
    """Ce qu'un CREATE crée : le premier mot qui n'est pas un modifieur."""
    return next((j.v for j in ordre[1:] if j.v not in MODIFIEURS), None) if ordre and ordre[0].v == "create" else None


def _nom(js: list[Jeton]) -> str:
    """Le dernier morceau d'un nom, schéma retiré, au début de `js`."""
    while js and js[0].genre == "mot" and js[0].v in ("if", "not", "exists", "only", "concurrently"):
        js = js[1:]
    x = js[0].v if js else ""
    while len(js) > 2 and js[1].v == ".":
        js = js[2:]
        x = js[0].v
    return x


def objets(liste: list[list[Jeton]]) -> list[tuple[str, str, list[Jeton]]]:
    """(genre, nom, ordre) de ce que le script crée."""
    out = []
    for o in liste:
        if g := _genre(o):
            out.append((g, _nom(o[next(i for i, j in enumerate(o) if i and j.v == g) + 1:]), o))
    return out


# --- jugement -------------------------------------------------------------------------------------------
def controler(sql: str, base: str, mode: str = "ajout", moteur: str = "", permis: set[str] | None = None) -> list[str]:
    """Ce qui est refusé, une phrase par ligne ; vide si le script peut être joué.

    `moteur` : le script que le moteur a écrit ; rien n'y touche. `permis` : tables et colonnes dont l'utilisateur a accepté la perte (évolution).
    """
    if m := INVISIBLES.search(sql.removeprefix("\ufeff")):
        return [f"ligne {sql.count(chr(10), 0, m.start()) + 1} : caractère invisible U+{ord(m[0]):04X} ; ce qui se lit n'est pas ce qui s'exécute"]
    if base == "sqlserver" and "$(" in sql:
        return ["« $( » est remplacé par sqlcmd, même dans un texte : écris « $ ( »"]
    try:
        js = jetons(sql, base)
        liste = ordres(js, base)
    except Douteux as exc:
        return [f"{exc} ; écris-le sans ambiguïté"]
    crees = objets(liste)
    pb = [x for o in liste for x in _ordre(o, base, mode, permis or set(), {n for _, n, _ in crees})]
    vus: set[tuple[str, str]] = set()
    for g, nom, o in crees:
        if (g, nom) in vus:
            pb.append(f"ligne {o[0].ligne} : {nom} est créé deux fois ; le second remplacerait le premier")
        vus.add((g, nom))
    if moteur:
        pb += _du_moteur(crees, moteur, base, mode)
    return list(dict.fromkeys(pb + _avales(crees) + _mal_coupe(js, base)))


def _mal_coupe(js: list[Jeton], base: str) -> list[str]:
    """Un script qui ne se joue pas comme il se lit : la base prendrait deux ordres pour un, et celui d'après disparaîtrait dans le premier."""
    if js and js[-1].genre != "fin" and base in (*DELIMITEURS, *DOLLARS, "oracle"):
        return [f"ligne {js[-1].ligne} : le dernier ordre n'est pas terminé"]
    return [f"ligne {j.ligne} : écris « GO » juste avant ce CREATE" for i, j in enumerate(js if base == "sqlserver" else [])
            if i and j == Jeton("mot", "create", j.ligne) and js[i - 1].v != "go" and _genre(js[i:i + 5]) in ("view", "trigger", "function", "procedure")]


def _du_moteur(crees: list, moteur: str, base: str, mode: str) -> list[str]:
    """Rien de ce que le moteur a écrit ne se remplace : un trigger vidé ne protège plus rien, et son nom est toujours là."""
    try:
        siens = {(g, n): [j.v for j in o] for g, n, o in objets(ordres(jetons(moteur, base), base))}
    except Douteux:         # un texte du schéma que ce lecteur refuse : les noms suffisent
        siens = {("", n): [] for _, n, _ in crees if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", moteur, re.I)}
    noms, sans = {n for _, n in siens}, {"or", "replace", "alter"}
    pb = []
    for g, n, o in crees:
        if n not in noms:
            if mode == "ajout" and g in ("function", "index") and not re.search(r"rg[-_]?\d+", n) and n not in {x for k, x, _ in crees if k == "trigger"}:
                pb.append(f"ligne {o[0].ligne} : {n} ne porte pas le numéro de la règle qu'il tient (…_rg006)")
        elif mode == "ajout":
            pb.append(f"ligne {o[0].ligne} : {n} est écrit par le moteur, il ne se remplace pas")
        elif [x for x in siens.get((g, n), []) if x not in sans] != [j.v for j in o if j.v not in sans]:
            pb.append(f"ligne {o[0].ligne} : {n} n'est pas écrit comme dans le script complet ; recopie-le tel quel")
    return pb


def _avales(crees: list) -> list[str]:
    """Un trigger qui fait disparaître l'écriture sans rien dire."""
    vides = {n for g, n, o in crees if g == "function" and any(a.v == "return" and b.v == "null" for a, b in zip(o, o[1:]))}
    out = []
    for g, n, o in crees:
        mots = [j.v for j in o]
        if g == "trigger" and "instead" in mots[:40]:
            out.append(f"ligne {o[0].ligne} : {n}, INSTEAD OF remplace l'écriture demandée ; refuse-la par un message")
        if g == "trigger" and "before" in mots[:12] and any(j.v in vides for j in o[-6:]):
            out.append(f"ligne {o[0].ligne} : {n}, RETURN NULL avant l'écriture l'efface sans rien dire ; refuse-la par un message")
    return out


def _entete(o: list[Jeton], genre: str | None) -> int:
    """Où commence le code. Avant, INSERT ou UPDATE nomment ce que le trigger surveille."""
    if genre != "trigger":
        return 0
    return next((i for i, j in enumerate(o) if i > 3 and j.genre == "mot" and j.v in ("as", "begin", "declare", "execute", "compound", "row", "when", "call", "is")), len(o))


def _ordre(o: list[Jeton], base: str, mode: str, permis: set[str], crees: set[str]) -> list[str]:
    tete, genre, n = o[0], _genre(o), o[0].ligne
    mots = [j.v for j in o]
    if dit := _debut(o, mots, genre, mode, base):
        return [f"ligne {n} : {dit}"]
    pb, code = [], _entete(o, genre)
    corps = genre in ("trigger", "function", "procedure")
    outils = OUTILS_EVOLUTION if mode == "evolution" else OUTILS_PERMIS

    def refuse(j: Jeton, quoi: str) -> None:
        pb.append(f"ligne {j.ligne} : {j.v.upper()} {quoi}")
    for i, j in enumerate(o):
        avant, apres = mots[i - 1] if i else "", mots[i + 1] if i + 1 < len(o) else ""
        if j.genre in ("mot", "nom") and (OUTILS.fullmatch(j.v) and j.v not in outils or j.v in AVEC_PARENTHESE and apres == "("):
            refuse(j, "sort de la base ou la bloque : interdit")
        if j.genre != "mot":
            continue
        ordre = avant not in AVANT_NOM and avant not in ("as", "constraint")
        if j.v in ORDRES and (i or mode != "evolution" or j.v not in ("do", "call")) and ordre and not _permis(j.v, o, i, mode, mots, crees, code, genre, base):
            refuse(j, f"{ORDRES[j.v]} : interdit")
        elif j.v in ECRITURES and i >= code and _ecrit(j.v, avant, apres, mots[i - 2] if i > 1 else "") and ordre:
            if mode != "evolution" or j.v not in ("insert", "update") or genre == "trigger":
                refuse(j, "écrit ou efface des données : interdit ici" if mode == "evolution" else "écrit des données : une règle refuse, elle ne corrige pas")
        elif j.v == "replace" and apres == "into" or j.v == "into" and base == "sqlserver" and avant != "insert":
            refuse(j, "écrit une table : interdit")
        elif j.v == "definer" and (apres == "=" or avant == "security") or j.v == "as" and avant in ("execute", "exec"):
            refuse(j, "s'exécute avec les droits d'un autre : interdit")
        elif j.v == "language" and corps and apres not in ("plpgsql", "sql"):
            refuse(j, f"{apres} : seuls plpgsql et sql sont permis")
        elif j.v == "owner" and apres == "to" or j.v == "external" and apres in ("name", "table", "language", "security", "function"):
            refuse(j, "sort du script d'une base : interdit")
        elif i and ordre and j.v in ("create", "alter", "drop"):
            if corps and i >= code:
                refuse(j, "dans le code d'un trigger ou d'une fonction : interdit")
            elif j.v == "create" and _genre(o[i:]) not in CREE[mode]:
                refuse(j, f"{(_genre(o[i:]) or '?').upper()} : interdit")
            elif j.v == "alter" and tete.v != "alter" and apres not in ("table", "trigger", "view", "function"):
                refuse(j, f"{apres.upper()} : interdit")
        if j.v == "drop" and ordre and not (corps and i >= code) and (dit := _retire(o[i + 1:], mode, permis, crees, mots[:3])):
            refuse(j, dit)
        if j.v in ("commit", "rollback") and corps and i >= code and j.v == "commit":
            refuse(j, "dans le code d'un trigger : interdit")
    return pb


def _ecrit(v: str, avant: str, apres: str, encore: str) -> bool:
    if avant == "on" or v == "update" and (avant in ("for", "key", "of") or apres == "("):      # ON DELETE CASCADE, FOR UPDATE, FOR NO KEY UPDATE, UPDATE(colonne)
        return False
    return not (v in ("insert", "update", "delete") and (avant == "or" or avant in ("before", "after") or apres == "or" and encore in ("before", "after")))


def _permis(v: str, o: list[Jeton], i: int, mode: str, mots: list[str], crees: set[str], code: int, genre: str | None, base: str) -> bool:
    """Les emplois ordinaires d'un mot par ailleurs refusé."""
    suite = mots[i + 1:i + 5]
    if v == "execute":      # PostgreSQL : CREATE TRIGGER … EXECUTE FUNCTION nom(), et seulement une fonction du script
        return genre == "trigger" and suite[:1] in (["function"], ["procedure"]) and _nom(o[i + 2:]) in crees
    if v == "exec":
        return any(x in (OUTILS_EVOLUTION if mode == "evolution" else OUTILS_PERMIS) for x in suite)
    if v == "start":
        return suite[:1] in (["transaction"], ["with"])
    if v == "do":       # WHILE … DO, FOR … DO, ON CONFLICT DO NOTHING
        return i > 0
    if v == "call":
        return mode == "evolution" and _nom(o[i + 1:]) in crees
    if v == "use":
        return suite[:1] in (["index"], ["key"])
    if v in ("source", "system", "host", "connect", "copy", "load", "export", "use", "handler", "backup", "purge", "install", "start"):
        return i > 0 and not (genre in ("trigger", "function", "procedure") and i >= code and mots[i - 1] in (";", "begin", "then", "else", "loop")) and base != "sqlserver"
    if v == "handler":
        return False
    return v in ("enable", "disable") and suite[:1] in (["novalidate"], ["validate"], ["row"]) and v == "enable" and suite[:2] != ["row", "movement"]


def _debut(o: list[Jeton], mots: list[str], genre: str | None, mode: str, base: str) -> str | None:
    """Le premier mot de l'ordre est-il de ceux qu'on attend ?"""
    v, evolue = mots[0], mode == "evolution"
    if o[0].genre != "mot":
        return f"« {v[:40]} » ne commence aucun ordre connu"
    if v == "create":
        if genre not in CREE[mode]:
            return f"CREATE {(genre or '?').upper()} : interdit dans ce script" + (" ; les tables sont écrites par le moteur" if genre == "table" else "")
        return "CREATE CUSTOM INDEX : interdit" if "custom" in mots[:3] else None
    if v == "alter":
        if mots[1:2] != ["table"] and not (evolue and mots[1:2] in (["view"], ["trigger"], ["function"], ["index"], ["sequence"])):
            return f"ALTER {' '.join(mots[1:2]).upper()} : interdit"
        if evolue:
            return "NOCHECK coupe une protection : interdit" if "nocheck" in mots else None
        if "nocheck" in mots or "add" not in mots or mode == "ajout" and not {"check", "unique", "foreign", "primary"} & set(mots):
            return "ALTER TABLE n'ajoute ici que des contraintes" if mode == "ajout" else "ALTER TABLE n'ajoute que des contraintes ou une valeur par défaut"
        return None
    if v == "comment":
        return None if mots[1:2] == ["on"] else "COMMENT ON attendu"
    if v == "set":
        return None if {m.lstrip("@") for m in mots[1:6]} & REGLAGES else f"SET {' '.join(mots[1:3])} : réglage inattendu"
    if v == "exec":
        return None if any(x in (OUTILS_EVOLUTION if evolue else OUTILS_PERMIS) for x in mots[1:5]) else "EXEC lance une commande construite ou une procédure : interdit"
    if v in ("begin", "commit", "start", "whenever", "pragma", "prompt") and mode != "ajout":
        if v == "pragma":
            return None if mots[1:2] == ["foreign_keys"] and mots[-1] in ("on", "1", "true") else "PRAGMA : seul foreign_keys = ON est permis"
        if v == "whenever":
            return None if mots[1:3] in (["sqlerror", "exit"], ["oserror", "exit"]) else "WHENEVER SQLERROR EXIT attendu"
        if evolue or v == "commit" or v == "start" and mots[1:2] == ["transaction"] or v == "begin" and mots[1:2] in ([], ["transaction"], ["tran"], ["work"]) or v == "prompt":
            return None
    if evolue and v in ("drop", "update", "insert", "do", "declare", "if", "call", "select", "with", "end", "lock", "rollback", "throw", "raiserror", "signal", "print", "while", "savepoint"):
        return None
    return f"{v.upper()} : ordre inattendu dans ce script"


def _retire(suite: list[Jeton], mode: str, permis: set[str], crees: set[str], tete: list[str]) -> str | None:
    """Ce qu'un DROP a le droit de retirer : rien, sauf en évolution, et une table ou une colonne seulement si l'utilisateur en a accepté la perte."""
    if mode != "evolution":
        return "retire quelque chose : interdit, ce script ne fait que créer"
    quoi = suite[0].v if suite else ""
    if quoi in RETIRABLES and suite[0].genre == "mot":
        return None
    if quoi in ("table", "column"):
        nom = _nom(suite[1:])
        return None if nom in permis | crees else f"{quoi.upper()} {nom} : la perte de ces données n'est pas dans les changements acceptés"
    if tete[:2] == ["alter", "table"]:      # la forme courte, DROP colonne, ou DROP (a, b)
        noms = [j.v for j in suite[1:next((i for i, j in enumerate(suite) if j.v == ")"), 0)] if j.v != ","] if quoi == "(" else [_nom(suite)]
        perdus = [x for x in noms if x not in permis]
        return f"{', '.join(perdus)} : la perte de ces données n'est pas dans les changements acceptés" if perdus else None
    return f"{quoi.upper()} : interdit"


# --- scripts NoSQL ------------------------------------------------------------------------------------------
APPELS = {"createCollection", "createIndex", "createIndexes", "getCollection", "runCommand", "print", "ISODate", "NumberInt", "NumberLong", "NumberDecimal", "Decimal128"}
JS_REFUSES = {"function", "eval", "Function", "require", "import", "new", "this", "globalThis", "process", "while", "for", "do", "load", "with", "class", "async", "await",
              "constructor", "__proto__", "prototype", "sh", "rs", "fs", "fetch", "$where", "$function", "$accumulator", "$out", "$merge"}
_JS = re.compile(r"(?P<vide>\s+|//[^\n]*|/\*.*?\*/)|(?P<texte>'(?:[^'\\\n]|\\.)*'|\"(?:[^\"\\\n]|\\.)*\")|(?P<mot>[A-Za-z_$][\w$]*)|(?P<nombre>\d[\w.]*)|(?P<signe>=>|.)", re.S)
_REGEX = re.compile(r"/(?![*/])(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")


def controler_js(texte: str) -> list[str]:
    """Un script mongosh ne fait que créer des collections et des index."""
    if m := INVISIBLES.search(texte.removeprefix("\ufeff")):
        return [f"ligne {texte.count(chr(10), 0, m.start()) + 1} : caractère invisible U+{ord(m[0]):04X}"]
    js, i, pb, texte = [], 0, [], texte.removeprefix("\ufeff")
    while i < len(texte):
        if texte[i] == "/" and js and js[-1][1] in "(,:[={" and (r := _REGEX.match(texte, i)):
            js.append(("texte", r[0], i))
            i = r.end()
            continue
        m = _JS.match(texte, i)
        if m.lastgroup != "vide":
            js.append((m.lastgroup, m[0], i))
        i = m.end()
    for k, (genre, v, pos) in enumerate(js):
        n, apres, avant = texte.count("\n", 0, pos) + 1, js[k + 1][1] if k + 1 < len(js) else "", js[k - 1][1] if k else ""
        nu = v.strip("'\"") if genre == "texte" else v
        if nu in JS_REFUSES and (genre == "mot" and apres != ":" or nu.startswith("$")) or v in ("=>", "`", "\\"):
            pb.append(f"ligne {n} : « {nu} » exécute du code : interdit")
        elif genre == "mot" and apres == "(" and v not in APPELS:
            pb.append(f"ligne {n} : {v}() n'est pas une création de collection ou d'index : interdit")
        elif v == "[" and (js[k - 1][0] == "mot" or avant in (")", "]")) and k and not (js[k + 1][0] == "texte" and js[k + 2][1:2] == ("]",) and "\\" not in apres):
            pb.append(f"ligne {n} : accès à un nom calculé : interdit")
        elif v == "runCommand" and not (len(js) > k + 3 and js[k + 2][1] == "{" and js[k + 3][1].strip("'\"") in ("create", "collMod", "createIndexes")):
            pb.append(f"ligne {n} : runCommand ne sert ici qu'à create, collMod ou createIndexes")
        elif nu in ("validationLevel", "validationAction") and k + 2 < len(js) and js[k + 2][1].strip("'\"") not in ("strict", "error"):
            pb.append(f"ligne {n} : {nu} {js[k + 2][1]} coupe les contrôles de la base")
    return list(dict.fromkeys(pb))


def controler_regles(texte: str) -> list[str]:
    """Des règles Firestore n'ouvrent pas la base à tout le monde."""
    pb, code = [], re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), texte, flags=re.S)
    for m in re.finditer(r"\ballow\s+([\w\s,]+?)\s*(?::\s*if\s+(.*?))?;", re.sub(r"//[^\n]*", "", code), re.S):
        cond = re.sub(r"[\s()]", "", m[2] or "true")
        if cond not in ("true", "1==1", "!false"):
            continue
        ecrit = {x.strip() for x in m[1].split(",")} - {"read", "get", "list"}
        ligne = next((x for x in texte.splitlines() if "allow" in x and (m[2] is None or "true" in x) and "RG-" in x), None)
        if ecrit or ligne is None:
            pb.append(f"« allow {m[1]} » sans condition : tout le monde peut {'écrire' if ecrit else 'lire ; cite la règle RG-… qui le demande sur la même ligne'}")
    if re.search(r"match\s+/\{\w+=\*\*\}", code):
        pb.append("« {document=**} » ouvre toutes les collections d'un coup : écris une règle par collection")
    return pb


def controler_fichiers(textes: dict[str, str], base: str, mode: str, moteur: str = "") -> list[str]:
    """Ce que l'agent a écrit pour une base, fichier par fichier. Un genre de fichier inconnu est refusé."""
    pb = []
    for nom, texte in textes.items():
        ext = Path(nom).suffix.lower()
        if ext in (".sql", ".cql", ".ddl"):
            dits = controler(texte, base, mode, moteur)
        elif ext == ".js":
            dits = controler_js(texte)
        elif ext == ".rules":
            dits = controler_regles(texte)
        elif ext == ".json":
            try:
                dits = [] if json.loads(texte.removeprefix("\ufeff")) is not None else ["vide"]
            except ValueError as exc:
                dits = [f"JSON illisible : {exc}"]
            dits += ["une ressource qui exécute du code ou donne des droits (Lambda, IAM, Custom::) : interdit"] if re.search(r"AWS::(IAM|Lambda|CloudFormation)::|Custom::|Fn::Transform", texte) else []
        elif ext in (".md", ".txt"):
            dits = []
        else:
            dits = [f"extension {ext or 'absente'} : seuls .sql, .cql, .js, .rules, .json et .md sont livrés"]
        pb += [f"{nom}, {x}" for x in dits]
    return pb


# --- consignes cachées dans les documents ---------------------------------------------------------------------
def consignes(projet: Path, sources: list[dict]) -> list[dict]:
    """Passages des documents qui s'adressent à l'IA, ou que l'œil ne voit pas. Le document reste une donnée : on montre, on n'obéit pas."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reverse"))
    try:
        from sdd_reverse.injection_scan import scan_paths
    finally:
        sys.path.pop(0)
    out = []
    for s in sources:
        chemins = [f for f in (projet / s["chemin"], projet / "markdown" / (s["chemin"].removeprefix("entrees/") + ".md")) if f.is_file()]
        vus = {}
        for f in scan_paths(chemins, base=projet):
            vus.setdefault(f["excerpt"], {"source": s["id"], "fichier": f["file"], "ligne": f["line"], "extrait": f["excerpt"]})
        out += vus.values()
    return out
