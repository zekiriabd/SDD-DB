"""Le script dit-il exactement le schéma validé ? Lecture du texte, sans serveur ni bibliothèque. Sans IA.

Pour une base SQL, chaque CREATE TABLE, ALTER TABLE, CREATE INDEX, VIEW et TRIGGER est lu, dans n'importe quel dialecte : tables, colonnes, obligation, famille du type,
clés, unicités, suppression en cascade. Les contrôles s'évaluent sur des valeurs d'essai (`conditions`) ; les règles se retrouvent par leur numéro. Pour une base NoSQL,
ou un modèle fait de tables traduit en documents, chaque nom est cherché dans le texte : c'est plus faible, et le rapport le dit.
Ce qu'une base ne sait pas tenir s'écrit dans le script : `NON GARANTI : <nom> : <raison>`.
"""
from __future__ import annotations

import re
import unicodedata

from moteur import conditions, neutre
from moteur.commun import ErreurProjet

EVENEMENTS = {"transitions": {"insert", "update"}, "verrous": {"update", "delete"}, "maximums": {"insert", "update"}}        # ce que chaque trigger doit surveiller
TEXTES = r"n?(var)?char2?|character|(tiny|medium|long)?text|ntext|string|n?clob"
# Le premier mot du type écrit, tel que les fiches des bases le donnent.
FAMILLES = {
    "texte": TEXTES + r"|citext|enum|set", "entier": r"int|integer|int4|int64|mediumint|bigint|serial|bigserial|number|numeric|decimal",
    "grand_entier": r"bigint|int|integer|int8|int64|bigserial|number|numeric|decimal", "decimal": r"decimal|dec|numeric|number|bignumeric|bigdecimal",
    "booleen": r"bool|boolean|bit|tinyint|smallint|int|integer|number|n?char", "date": r"date", "date_heure": r"timestamp\w*|datetime\w*",
    "date_heure_fuseau": r"timestamp\w*|datetime\w*", "heure": r"time|interval|" + TEXTES,
    "uuid": r"uuid|uniqueidentifier|raw|(var)?binary|" + TEXTES, "binaire": r"(var)?binary|bit|bytea|bytes|varbyte|raw|image|(tiny|medium|long)?blob",
    "flottant": r"float\w*|double|real|number|binary_double|binary_float", "json": r"jsonb?|variant|object|super|" + TEXTES}
ANTISLASH = ("mysql", "mariadb", "bigquery", "databricks", "snowflake")        # \' y est une apostrophe
SANS_CASSE = ("mysql", "mariadb", "sqlserver")      # leur comparaison habituelle confond a et A
SANS_INDEX_PARTIEL = ("mariadb",)       # ni filtre, ni expression dans un index : des triggers au nom de l'unicité
CASSE = "SENSIBLE À LA CASSE"
REFUSE = re.compile(r"\b(throw|raiserror|raise|signal|raise_application_error|rollback)\b", re.I)       # comment un trigger refuse
NON_GARANTI = re.compile(r"NON GARANTI\s*:\s*(\S[^\n]*)")
IMBRIQUE = re.compile(r"IMBRIQU[ÉE]\s*:\s*(\S[^\n]*)")
NOM = r'(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w$#]+)'
CHEMIN = rf"{NOM}(?:\s*\.\s*{NOM})*"


# --- lecture d'un texte SQL ---------------------------------------------------------------------------
def _propre(x: str) -> str:
    return re.split(r"\s*\.\s*", x.strip())[-1].strip('"`[] ').lower() if not re.fullmatch(r'`[^`]*`', x.strip()) else x.strip("`").split(".")[-1].lower()


def avoues(texte: str, motif: re.Pattern = NON_GARANTI) -> set[str]:
    """Les noms que ces lignes déclarent, avant la raison : `NON GARANTI : uq_a, uq_b : la base ne sait pas`."""
    return {x.lower() for m in motif.finditer(texte) for x in re.findall(r"[\w-]+", re.split(r"\s:|:\s|\(", m[1])[0])}


def _nettoyer(sql: str, base: str | None = None) -> str:
    """Sans commentaire, et chaque texte entre apostrophes, `''` pour une apostrophe : `l\\'eau` et `"l'eau"` s'écrivent ainsi ensuite."""
    corps = r"(?:''|\\.|[^'\\])*" if base in ANTISLASH else r"(?:''|\\'(?=\w)|[^'])*"

    def un(m: re.Match) -> str:
        x = m[0]
        if x[0] == "'":
            return "'" + x[1:-1].replace("\\'", "''") + "'"
        if x[0] == '"':     # un nom, ou un texte s'il contient ce qu'aucun nom ne contient
            return "'" + x[1:-1].replace("'", "''") + "'" if re.search(r"[',;()]", x) else x
        return x if x[0] == "`" else " "
    return re.sub(rf"'{corps}'|\"[^\"]*\"|`[^`]*`|--[^\n]*|/\*.*?\*/|(?m:^[ \t]*#(?!\w)[^\n]*)", un, sql, flags=re.S)


def _fin(texte: str, debut: int) -> int:
    """Position de la parenthèse qui ferme celle de `debut`."""
    n, i = 0, debut
    while i < len(texte):
        if texte[i] == "'":
            i = texte.find("'", i + 1)
            if i < 0:
                break
        n += (texte[i] == "(") - (texte[i] == ")")
        if not n:
            return i
        i += 1
    raise ErreurProjet(f"parenthèse jamais fermée après « {texte[max(0, debut - 60):debut].strip()} »")


def _decouper(texte: str) -> list[str]:
    out, n, debut, i = [], 0, 0, 0
    while i < len(texte):
        c = texte[i]
        if c == "'":
            i = max(texte.find("'", i + 1), i)
        n += (c in "(<") - (c in ")>") if c in "()" else 0
        if c == "," and not n:
            out.append(texte[debut:i])
            debut = i + 1
        i += 1
    return [x.strip() for x in [*out, texte[debut:]] if x.strip()]


def _cols(texte: str) -> list[str]:
    return [_propre(re.match(rf"\s*(?:\w+\s*\(\s*)?({NOM})", x)[1]) for x in _decouper(texte) if re.match(rf"\s*(?:\w+\s*\(\s*)?({NOM})", x)]


def _suppression(x: str) -> str:
    m = re.search(r"ON\s+DELETE\s+(CASCADE|SET\s+NULL)", x, re.I)
    return "interdire" if not m else "cascade" if m[1].upper() == "CASCADE" else "annuler"


class _Nomme:
    """Une contrainte dont le nom suit le mot UNIQUE KEY au lieu de le précéder."""

    def __init__(self, m: re.Match, nom: str) -> None:
        self.m, self.nom = m, nom

    def __getitem__(self, i: int) -> str:
        return self.nom if i == 1 else self.m[i]

    def end(self) -> int:
        return self.m.end()


def _contrainte(t: dict, x: str) -> bool:
    """Une contrainte de table, dans un CREATE ou un ALTER. Faux si c'est une colonne."""
    m = re.match(rf"\s*(?:CONSTRAINT\s+({NOM})\s+)?(PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CHECK)\b", x, re.I)
    if not m:
        return False
    if nu := re.match(rf"\s*(?:KEY|INDEX)?\s*({NOM})\s*\(", x[m.end():], re.I) if m[2].upper() == "UNIQUE" and not m[1] else None:      # UNIQUE KEY nom (…)
        m = _Nomme(m, nu[1])
    genre, p = m[2].upper().split()[0], x.find("(", m.end())
    if p < 0:
        return False
    dedans, suite, nom = x[p + 1:_fin(x, p)], x[_fin(x, p) + 1:], _propre(m[1]) if m[1] else None
    if genre == "PRIMARY":
        t["pk"] = _cols(dedans)
    elif genre == "UNIQUE":
        t["uniques"].append((nom, _cols(dedans), dedans if "(" in dedans else ""))
    elif genre == "CHECK":
        t["checks"].append((nom, dedans))
    elif r := re.search(rf"REFERENCES\s+({CHEMIN})\s*(\()?", suite, re.I):
        cibles = _cols(suite[r.end():_fin(suite, r.end() - 1)]) if r[2] else []
        t["fks"].append((_cols(dedans), _propre(r[1]), cibles, _suppression(suite), nom))
    return True


def _colonne(t: dict, x: str) -> None:
    m = re.match(rf"\s*({NOM})\s*(.*)", x, re.S)
    nom, reste = _propre(m[1]), m[2]
    sans = re.sub(r"'(?:[^']|'')*'", "''", reste)
    while k := re.search(r"\bCHECK\s*\(", sans, re.I):        # `CHECK (c IS NOT NULL OR …)` ne rend pas la colonne obligatoire
        sans = sans[:k.start()] + " " + sans[_fin(sans, k.end() - 1) + 1:]
    type_ = re.match(r"(?:GENERATED\b.*|AS\b.*|[\w\s]+?(?=\bCONSTRAINT\b|\bNOT\b|\bNULL\b|\bDEFAULT\b|\bPRIMARY\b|\bUNIQUE\b|\bCHECK\b|\bREFERENCES\b|\bCOLLATE\b|\bGENERATED\b|\bIDENTITY\b|"
                     r"\bAUTO_INCREMENT\b|\bAUTOINCREMENT\b|\bCOMMENT\b|\bOPTIONS\b|\(|$))(\s*\([^)]*\)(?:\s*WITH(?:OUT)?\s+(?:LOCAL\s+)?TIME\s+ZONE)?)?", sans, re.I | re.S)
    calculee = bool(re.match(r"\s*AS\b", sans, re.I) or re.search(r"\bGENERATED\s+ALWAYS\s+AS\s*\(|\bAS\s*\(", sans, re.I))
    t["colonnes"][nom] = {"type": (type_[0] if type_ else sans).strip().lower(), "obligatoire": bool(re.search(r"\bNOT\s+NULL\b|\bPRIMARY\s+KEY\b", sans, re.I)),
                          "sql": reste, "calculee": calculee}
    if re.search(r"\bPRIMARY\s+KEY\b", sans, re.I):
        t["pk"] = [nom]
    if u := re.search(rf"(?:CONSTRAINT\s+({NOM})\s+)?\bUNIQUE\b", sans, re.I):
        t["uniques"].append((_propre(u[1]) if u[1] else None, [nom], ""))
    if r := re.search(rf"\bREFERENCES\s+({CHEMIN})\s*(\(([^)]*)\))?", sans, re.I):
        t["fks"].append(([nom], _propre(r[1]), _cols(r[3]) if r[3] else [], _suppression(sans), None))
    for k in re.finditer(rf"(?:CONSTRAINT\s+({NOM})\s+)?\bCHECK\s*\(", reste, re.I):
        t["checks"].append((_propre(k[1]) if k[1] else None, reste[k.end():_fin(reste, k.end() - 1)]))


def _retouches(t: dict, actions: str) -> list[str]:
    """Ce qu'un ALTER TABLE ajoute : ses contraintes vont à la table ; une colonne ajoutée, retirée ou renommée est rendue."""
    out = []
    for x in _decouper(actions):
        ajout = re.sub(r"^ADD\b\s*", "", x, flags=re.I)
        for y in _decouper(ajout[1:_fin(ajout, 0)]) if ajout.startswith("(") else [ajout]:
            if _contrainte(t, y):
                continue
            colonne = ajout != x and not re.match(r"(DEFAULT|INDEX|KEY|GENERATED|FULLTEXT|CONSTRAINT|PARTITION)\b", y, re.I)
            defait = re.match(r"(ALTER\s+COLUMN|MODIFY|CHANGE)\b(?!.*\b(IDENTITY|AUTO_INCREMENT|GENERATED|SET\s+DEFAULT|RESTART)\b)|NOCHECK\s+CONSTRAINT\b|DISABLE\b", y, re.I | re.S)
            if colonne or defait or re.match(r"(DROP|RENAME)\b", y, re.I):
                out.append(" ".join(x.split())[:60])
    return out


def lire_sql(sql: str, base: str | None = None) -> dict:
    s = _nettoyer(sql, base)
    out: dict = {"tables": {}, "index": [], "vues": {}, "objets": set(), "triggers": {}, "retouches": []}
    corps = []
    for m in re.finditer(rf"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:(?:GLOBAL|LOCAL|TEMP|TEMPORARY|TRANSIENT)\s+)*TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?({CHEMIN})\s*\(", s, re.I):
        t = {"colonnes": {}, "pk": [], "uniques": [], "fks": [], "checks": []}
        nom = _propre(m[1])
        if nom in out["tables"]:
            raise ErreurProjet(f"la table {nom} est créée deux fois")
        corps.append((m.start(), _fin(s, m.end() - 1)))
        for x in _decouper(s[m.end():corps[-1][1]]):
            if i := re.match(rf"\s*(?:INDEX|KEY)\s+({NOM})\s*(?:USING\s+\w+\s*)?\(", x, re.I):
                fin = _fin(x, i.end() - 1)
                out["index"].append({"nom": _propre(i[1]), "table": nom, "colonnes": _cols(x[i.end():fin]), "unique": False, "texte": x[i.end():fin], "suite": ""})
            elif not _contrainte(t, x) and not re.match(r"\s*(INDEX|KEY|PERIOD)\b", x, re.I):
                _colonne(t, x)
        t["classement"] = " ".join(re.findall(r"COLLATE\s*=?\s*(\S+)", re.split(r";|\n\s*GO\b", s[corps[-1][1]:], maxsplit=1, flags=re.I)[0], re.I))
        out["tables"][nom] = t
    out["reste"] = "".join(s[a:b] for a, b in zip([0, *(x[1] for x in corps)], [*(x[0] for x in corps), len(s)])).lower()     # le code, hors des tables
    fin_ordre = r"(?=;|\n\s*(?:GO|/)\s*(?:\n|\Z)|\bALTER\s+TABLE\b|\bCREATE\b|\Z)"
    for m in re.finditer(rf"\bALTER\s+TABLE\s+(?:ONLY\s+|IF\s+EXISTS\s+)*({CHEMIN})\s+(?:WITH\s+(?:NO)?CHECK\s+)?(.*?){fin_ordre}", s, re.I | re.S):
        if t := out["tables"].get(_propre(m[1])):
            out["retouches"] += [f"{_propre(m[1])}, {x}" for x in _retouches(t, m[2])]
    for m in re.finditer(rf"\bCREATE\s+(UNIQUE\s+)?(?:(?:NONCLUSTERED|CLUSTERED|BITMAP)\s+)*INDEX\s+(?:CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?({NOM})\s+ON\s+({CHEMIN})\s*(?:USING\s+\w+\s*)?\(", s, re.I):
        fin = _fin(s, m.end() - 1)
        out["index"].append({"nom": _propre(m[2]), "table": _propre(m[3]), "colonnes": _cols(s[m.end():fin]), "unique": bool(m[1]), "texte": s[m.end():fin],
                             "suite": re.split(r";|\n\s*GO\b", s[fin + 1:], maxsplit=1, flags=re.I)[0]})
    for m in re.finditer(rf"\bCREATE\s+(?:OR\s+(?:REPLACE|ALTER)\s+)?(?:\w+\s+)*?(VIEW|TRIGGER|FUNCTION|PROCEDURE)\s+(?:IF\s+NOT\s+EXISTS\s+)?({CHEMIN})", s, re.I):
        genre, suite = m[1].upper(), s[m.end():]
        if genre == "VIEW":         # son texte, jusqu'au prochain objet
            out["vues"][_propre(m[2])] = re.split(r"\bCREATE\s", suite, maxsplit=1, flags=re.I)[0].lower()
        elif genre == "TRIGGER":    # son en-tête : la table et les événements, avant le code
            tete = re.split(r"\b(?:AS|BEGIN|EXECUTE|DECLARE|COMPOUND|WHEN|FOR\s+EACH)\b", re.sub(r"\bWITH\s+(?:ENCRYPTION|EXECUTE\s+AS\s+\S+)", " ", suite[:400], flags=re.I), maxsplit=1, flags=re.I)[0]
            sur = re.search(rf"\bON\s+({CHEMIN})", tete, re.I)
            out["triggers"][_propre(m[2])] = (_propre(sur[1]) if sur else None, {x.lower() for x in re.findall(r"\b(INSERT|UPDATE|DELETE)\b", tete, re.I)},
                                              re.split(r"\bCREATE\s", suite, maxsplit=1, flags=re.I)[0])
        else:
            out["objets"].add(_propre(m[2]))
    out["defaits"] = []         # ce que le script supprime ou coupe après l'avoir créé
    for m in re.finditer(rf"\bDROP\s+(?:TABLE|INDEX|VIEW|TRIGGER)\s+(?:IF\s+EXISTS\s+)?({CHEMIN})|\bDISABLE\s+TRIGGER\b|\bALTER\s+TRIGGER\s+{CHEMIN}\s+DISABLE\b", s, re.I):
        if not m[1] or re.search(rf"\bCREATE\b[^;(]*?(?<![\w$]){re.escape(_propre(m[1]))}(?![\w$])", s[:m.start()], re.I):
            out["defaits"].append(" ".join(m[0].split()))
    out["ecritures"] = [" ".join(m[0].split())[:60] for m in re.finditer(r"^(INSERT|UPDATE|DELETE|TRUNCATE|MERGE)\b[^;\n]*", s, re.I | re.M)]      # en début de ligne : hors d'un trigger
    return out


# --- comparaison ---------------------------------------------------------------------------------------
def _type_convient(voulu: dict, ecrit: str, base: str | None = None) -> str | None:
    genre, mot = voulu["base"], (re.match(r"[a-z_0-9]+", ecrit) or [""])[0]
    if not re.fullmatch(FAMILLES[genre], mot) and not (genre == "date_heure" and base == "oracle" and mot == "date"):
        return f"type {ecrit or 'absent'}, {genre} attendu"
    if genre == "texte" and base == "sqlserver" and mot in ("varchar", "char", "text"):
        return f"type {ecrit}, qui perd les caractères hors de la page de codes du serveur : NVARCHAR attendu"
    if genre in ("date_heure", "date_heure_fuseau") and base == "sqlserver" and mot == "timestamp":
        return "type timestamp, qui est un numéro de version sur SQL Server et non une date : DATETIME2 attendu"
    if genre == "grand_entier" and mot in ("int", "integer") and base not in (None, "sqlite") and not base.startswith("autre"):
        return f"type {ecrit}, trop petit pour un grand_entier"
    if genre == "date_heure_fuseau" and base == "postgresql" and mot == "timestamp" and "with time zone" not in ecrit:
        return f"type {ecrit}, sans le fuseau attendu"
    n = re.search(r"\(\s*(\d+)(?:\s*(?:char|byte))?\s*(?:,\s*(\d+))?\s*\)", ecrit)
    if genre in ("entier", "grand_entier") and mot in ("number", "numeric", "decimal") and n and (int(n[2] or 0) or int(n[1]) < (9 if genre == "entier" else 18)):
        return f"type {ecrit}, qui ne contient pas tout un {genre}"
    if genre == "texte" and voulu.get("longueur") and mot not in ("enum", "set", "citext") and (n is None or int(n[1]) != voulu["longueur"]):
        return f"longueur {n[1] if n else 'absente'}, {voulu['longueur']} attendue"
    if genre == "decimal" and voulu.get("precision") and (n is None or (int(n[1]), int(n[2] or 0)) != (voulu["precision"], voulu["echelle"] or 0)):
        return f"précision {f'{n[1]},{n[2] or 0}' if n else 'absente'}, {voulu['precision']},{voulu['echelle'] or 0} attendue"
    return None


def _colonne_differente(c: dict, x: dict, e: dict, base: str | None) -> list[str]:
    """Type, casse et valeur par défaut d'une colonne ordinaire."""
    pb, k = [], c["nom"].lower()
    dit = _type_convient(c["type"], x["type"], base)
    if dit and "longueur absente" in dit and any(re.search(rf"len(gth)?\s*\(\W*{re.escape(k)}\W*\)\s*<=", y, re.I) for _, y in e["checks"]):
        dit = None
    if dit:
        pb.append(dit)
    if c["type"].get("classement") == "sensible" and base in SANS_CASSE and not re.search(r"\bCOLLATE\s+\S*(bin|_cs)", x["sql"], re.I) and not (
            "collate" not in x["sql"].lower() and re.search(r"bin|_cs", e.get("classement", ""), re.I)):
        pb.append(f"{CASSE} dans le schéma, sans COLLATE dans le script")
    m = re.search(r"(?<!BY )\bDEFAULT\s*\(*\s*(?:[NB]?'((?:[^']|'')*)'|(-?\d+(?:\.\d+)?|TRUE|FALSE)\b)", re.sub(r"\s+", " ", x["sql"]), re.I)
    if m and c["defaut"] and "valeur" in c["defaut"]:
        v, ecrit = c["defaut"]["valeur"], m[1].replace("''", "'") if m[1] is not None else m[2]
        if isinstance(v, bool):
            juste = ecrit.lower() in (("1", "true", "y", "o") if v else ("0", "false", "n"))
        elif isinstance(v, (int, float)):
            juste = re.fullmatch(r"-?\d+(\.\d+)?", ecrit) is not None and float(ecrit) == float(v)
        else:
            juste = conditions.MINUIT.sub("", ecrit) == conditions.MINUIT.sub("", v)
        if not juste:
            pb.append(f"valeur par défaut {ecrit}, {v} attendue")
    elif c["defaut"] and re.search(r"\bDEFAULT\s*\(*\s*NULL\b", x["sql"], re.I):
        pb.append("valeur par défaut vide, le schéma en donne une")
    elif m and c["defaut"]:
        pb.append(f"valeur par défaut fixe ({m[1] if m[1] is not None else m[2]}), « {c['defaut'].get('fonction')} » attendu")
    elif not c["defaut"] and not c["auto"] and re.search(r"(?<!BY )\bDEFAULT\b(?!\s*\(*\s*NULL\b)(?!\s+ON\s+NULL\b)", re.sub(r"\s+", " ", x["sql"]), re.I):
        pb.append("valeur par défaut en trop, le schéma n'en donne pas")
    if not c["auto"] and re.search(r"\b(identity|auto_?increment|(big)?serial)\b", re.sub(r"'(?:[^']|'')*'", "", x["sql"]), re.I):
        pb.append("numérotée automatiquement dans le script, pas dans le schéma")
    return pb


def _numerote(n: str, k: str, x: dict, texte: str) -> bool:
    """La colonne se numérote-t-elle seule : dans sa déclaration, par un ALTER, ou par une séquence ?"""
    return re.search(r"\b(identity|auto_?increment|(big)?serial|nextval)\b|^\s*integer\s+(constraint\s+\S+\s+)?primary\s+key", x["sql"], re.I) is not None or re.search(
        rf"alter\s+table\s+\S*{re.escape(n)}\W[^;]*\b{re.escape(k)}\b[^;]*(identity|auto_increment)|\bnextval\b", texte) is not None


def _valeurs(e: dict) -> list[str]:
    """Ce que le corps d'un contrôle doit contenir pour dire la même chose."""
    v = e.get("valeurs") or e.get("textes") or [e.get("min"), e.get("max")]
    if e["type"] == "condition":
        v = e["si"].get("valeurs", [])
    return [str(x) for x in v if x is not None and not isinstance(x, bool)]


def _mots_du_controle(x: dict) -> list[str]:
    """Valeurs et nombres que le code d'un trigger doit citer."""
    if "transitions" in x:
        return list(dict.fromkeys([*x["initiales"], *(v for p in x["transitions"] for v in p), *(v for i in x["interdit_si"] for v in i["valeurs"])]))
    return [str(v) for v in x["condition"]["valeurs"]] if "colonnes_libres" in x else [str(x["max"])]


def _colonnes_de(e: dict) -> list[str]:
    return [*(e[k] for k in ("colonne", "gauche", "droite") if k in e), *e.get("colonnes", []), *e.get("obligatoires", []), *e.get("vides", []),
            *([e["si"]["colonne"]] if "si" in e else [])]


def _controle_different(e: dict, corps: str, cols: dict, base: str | None = None, doutes: list[str] | None = None, nom: str = "") -> str | None:
    try:
        return conditions.ecart(e, corps, cols, base)
    except conditions.Illisible:        # une fonction propre à la base : on cherche au moins ses colonnes et ses valeurs
        absents = [x for x in _colonnes_de(e) if x.lower() not in corps.lower()] + [x for x in _valeurs(e) if x.lower().replace("'", "''") not in corps.lower()]
        if not absents and doutes is not None:
            doutes.append(nom)
        return f"il ne parle pas de {', '.join(absents)}" if absents else None


def _imite(corps: str, cols: dict) -> bool:
    """Un contrôle ajouté parce que la base n'a pas le type : 0 ou 1, JSON valide, heure du jour, longueur d'un texte, date sans heure."""
    if any(x["type"]["base"] in ("booleen", "json", "heure") and re.search(rf"(?<!\w){re.escape(c)}(?!\w)", corps, re.I) for c, x in cols.items()):
        return True
    c = re.sub(r"[\"`\[\]]", "", corps).strip().lower()
    c = re.sub(r"^\w+\s+is\s+null\s+or\s+", "", c)
    if m := re.fullmatch(r"(?:char_|character_)?len(?:gth)?\s*\(\s*(\w+)\s*\)\s*<=\s*(\d+)", c):
        return m[1] in cols and cols[m[1]]["type"]["longueur"] == int(m[2])
    m = re.fullmatch(r"(\w+)\s*=\s*trunc\s*\(\s*\1\s*\)", c)
    return m is not None and m[1] in cols and cols[m[1]]["type"]["base"] == "date"


def _unicite(u: dict, n: str, lues: list[dict], cols: dict, base: str | None = None) -> str | None:
    """Ce qui manque ou diffère d'une unicité du schéma, parmi celles que le script déclare sur la table."""
    voulues, ici = sorted(x.lower() for x in u["colonnes"]), f"{n} : unicité {u['nom']} ({', '.join(u['colonnes'])})"
    siennes = [x for x in lues if x["nom"] == u["nom"].lower()] or [x for x in lues if sorted(x["colonnes"]) == voulues]
    if not siennes:
        return f"{n} : unicité oubliée, {u['nom']} ({', '.join(u['colonnes'])})"
    x = siennes[0]
    if re.search(r"\(|\bCASE\b", x["texte"], re.I) and all(re.search(rf"(?<!\w){re.escape(c)}(?!\w)", x["texte"], re.I) for c in voulues):
        manque = [v for v in (u.get("condition") or {}).get("valeurs", []) if str(v).lower().replace("'", "''") not in x["texte"].lower()]
        return f"{ici} ne parle pas de {', '.join(map(str, manque))}" if manque else None         # sur une expression : c'est ainsi que certaines bases font un index partiel
    if sorted(x["colonnes"]) != voulues:
        return f"{ici} porte sur ({', '.join(x['colonnes'])}) dans le script"
    w = re.search(r"\bWHERE\b(.*)", x["suite"], re.I | re.S)
    if w is None:
        if u.get("condition"):
            return f"{ici} ne vaut que pour certaines lignes dans le schéma, et pour toutes dans le script"
        if u["ignore_nuls"] and (base == "sqlserver" or base == "oracle" and len(voulues) > 1):
            return f"{ici} permet plusieurs vides dans le schéma ; dans cette base, sans filtre, un vide en interdit un autre : écris l'index unique de la fiche"
        return None
    try:
        return None if conditions.meme_filtre(u.get("condition"), w[1], voulues, cols) else f"{ici} ne couvre pas les mêmes lignes que dans le schéma"
    except conditions.Illisible:
        return None


def comparer_sql(mpd: dict, sql: str, base: str | None = None, doutes: list[str] | None = None) -> list[str]:
    """Les écarts. `doutes` reçoit les contrôles que ce lecteur ne sait pas évaluer : seuls leurs colonnes et leurs valeurs ont été cherchées."""
    lu, dits, pb = lire_sql(sql, base), avoues(sql), []
    voulues = {t["nom"].lower(): t for t in mpd["tables"]}
    pb += [f"table oubliée : {t['nom']}" for n, t in voulues.items() if n not in lu["tables"]]
    pb += [f"table ajoutée ou renommée : {n}" for n in lu["tables"] if n not in voulues]
    pb += [f"une table se crée en une fois, sans retouche de ses colonnes ensuite : {x}" for x in lu["retouches"]]
    texte = _nettoyer(sql, base).lower()
    tenues: set[str] = set()        # unicités tenues par des triggers, faute d'index partiel

    def nomme(nom: str) -> bool:
        return re.search(rf"(?<![\w$]){re.escape(nom.lower())}(?![\w$])", texte) is not None or nom.lower() in dits
    for n, t in voulues.items():
        if (e := lu["tables"].get(n)) is None:
            continue
        cols = {c["nom"].lower(): c for c in t["colonnes"]}
        pb += [f"{t['nom']} : colonne oubliée, {c['nom']}" for k, c in cols.items() if k not in e["colonnes"]]
        pb += [f"{t['nom']} : colonne ajoutée ou renommée, {k}" for k in e["colonnes"] if k not in cols]
        pk, nom_pk = [x.lower() for x in t["cle_primaire"]["colonnes"]], t["cle_primaire"]["nom"].lower()
        for k, c in cols.items():
            if (x := e["colonnes"].get(k)) is None:
                continue
            if c.get("calcul") and not x["calculee"] and k not in dits:
                pb.append(f"{t['nom']}.{c['nom']} : n'est pas calculée par la base")
            if not c.get("calcul") and not x["calculee"]:
                if x["obligatoire"] == c["nullable"] and k not in pk:
                    pb.append(f"{t['nom']}.{c['nom']} : {'obligatoire' if x['obligatoire'] else 'facultative'} dans le script, l'inverse dans le schéma")
                pb += [f"{t['nom']}.{c['nom']} : {dit}" for dit in _colonne_differente(c, x, e, base)]
                if c["defaut"] and not re.search(r"\bdefault\b", x["sql"], re.I) and not re.search(rf"\bdefault\b[^;]*\bfor\s+\W?{re.escape(k)}\b", texte):
                    pb.append(f"{t['nom']}.{c['nom']} : valeur par défaut oubliée")
                if c["auto"] and not {k, nom_pk} & dits and not _numerote(n, k, x, texte):
                    pb.append(f"{t['nom']}.{c['nom']} : numéro automatique oublié")
        if e["pk"] != pk and nom_pk not in dits:
            pb.append(f"{t['nom']} : clé primaire ({', '.join(e['pk']) or 'absente'}), ({', '.join(pk)}) attendue")
        fks = {(tuple(x.lower() for x in f["colonnes"]), f["table"].lower(), f["suppression"]): f for f in t["cles_etrangeres"]}
        lues, nommees = {(tuple(a), b, s): c for a, b, c, s, _ in e["fks"]}, {(tuple(a), b, s): x for a, b, _, s, x in e["fks"] if x}
        sans_cascade = {(a, b) for (a, b, _), f in fks.items() if f["nom"].lower() in dits}       # déclarée, mais la base ne sait pas propager
        pb += [f"{t['nom']} : clé étrangère oubliée ou différente, {f['nom']} ({', '.join(f['colonnes'])}) vers {f['table']}, suppression {f['suppression']}"
               for k, f in fks.items() if (k not in lues or lues[k] and lues[k] != [x.lower() for x in f["colonnes_cibles"]]) and f["nom"].lower() not in dits]
        pb += [f"{t['nom']} : clé étrangère en trop, ({', '.join(a)}) vers {b}, suppression {s}" for a, b, s in lues if (a, b, s) not in fks and (a, b) not in sans_cascade]
        pb += [f"{t['nom']} : la clé étrangère {f['nom']} s'appelle {nommees[k]} dans le script" for k, f in fks.items() if nommees.get(k, f["nom"].lower()) != f["nom"].lower()]
        uniques = [{"nom": a, "colonnes": b, "texte": x, "suite": ""} for a, b, x in e["uniques"]] + [i for i in lu["index"] if i["unique"] and i["table"] == n]
        par_trigger = {u["nom"].lower(): u for u in t["uniques"] if base in SANS_INDEX_PARTIEL and u.get("condition") and u["nom"].lower() not in {x["nom"] for x in uniques}}
        for y, u in par_trigger.items():
            siens = [v for x, v in lu["triggers"].items() if (x == y or x.startswith(f"{y}_")) and v[0] == n]
            if siens and (manque := sorted({"insert", "update"} - {x for _, evts, _ in siens for x in evts})):
                pb.append(f"{t['nom']} : unicité {u['nom']}, aucun trigger de ce nom ne se déclenche pour {', '.join(manque)}")
            for v in siens:
                if vides := [str(x) for x in (*u["colonnes"], *u["condition"]["valeurs"]) if str(x).lower().replace("'", "''") not in v[2].lower()]:
                    pb.append(f"{t['nom']} : unicité {u['nom']}, un de ses triggers ne parle pas de {', '.join(vides)}")
            if siens:
                tenues.add(y)
        pb += [dit for u in t["uniques"] if u["nom"].lower() not in dits | tenues and (dit := _unicite(u, t["nom"], uniques, cols, base))]
        permis = [sorted(x.lower() for x in u["colonnes"]) for u in t["uniques"]] + [sorted(pk)]
        noms = {u["nom"].lower() for u in t["uniques"]}
        pb += [f"{t['nom']} : unicité en trop, ({', '.join(u['colonnes'])})" for u in uniques if sorted(u["colonnes"]) not in permis and u["nom"] not in noms]
        for k in t["checks"]:
            corps = next((c for a, c in e["checks"] if a == k["nom"].lower()), None)
            if corps is None:
                if not nomme(k["nom"]):
                    pb.append(f"{t['nom']} : contrôle oublié, {k['nom']}")
            elif dit := _controle_different(k["expression"], corps, cols, base, doutes, k["nom"]):
                pb.append(f"{t['nom']} : contrôle {k['nom']} différent, {dit} ; attendu : {neutre._regle(k['expression'])}")
        noms = {k["nom"].lower() for k in t["checks"]}
        pb += [f"{t['nom']} : contrôle en trop, {a or c[:60]}" for a, c in e["checks"] if a not in noms and not _imite(c, cols) and not _de_regle(a, mpd)]
        for i in t["index"]:
            siens = [x["nom"] for x in lu["index"] if x["table"] == n and x["colonnes"] == [y.lower() for y in i["colonnes"]] and not x["unique"]]
            if i["nom"].lower() in dits or not siens and any(x["colonnes"] == [y.lower() for y in i["colonnes"]] and "(" not in x["texte"] for x in uniques):
                continue        # une unicité sur les mêmes colonnes sert déjà d'index
            if not siens:
                pb.append(f"{t['nom']} : index oublié, {i['nom']} ({', '.join(i['colonnes'])})")
            elif i["nom"].lower() not in siens:
                pb.append(f"{t['nom']} : l'index {i['nom']} s'appelle {siens[0]} dans le script")
        for genre, cle in (("cycle de vie", "transitions"), ("verrou", "verrous"), ("maximum", "maximums")):
            for x in t.get(cle, []):
                if (nom := x["nom"].lower()) in dits:
                    continue
                siens = [v for y, v in lu["triggers"].items() if y == nom or y.startswith(f"{nom}_")]        # un par événement : nom, nom_u, nom_d
                faits = {e for sur, evts, _ in siens if sur == n for e in evts}
                if not siens:
                    pb.append(f"{t['nom']} : {genre} oublié, aucun trigger ne s'appelle {x['nom']}")
                elif manque := sorted(EVENEMENTS[cle] - faits):
                    pb.append(f"{t['nom']} : {genre} {x['nom']}, aucun trigger de ce nom ne se déclenche sur {t['nom']} pour {', '.join(manque)}")
                elif vides := [v for v in _mots_du_controle(x) if not _cite(v, _son_code(siens, lu))]:
                    pb.append(f"{t['nom']} : {genre} {x['nom']} vide ou incomplet, son code ne parle pas de {', '.join(vides)}")
                elif doutes is not None:        # les valeurs y sont ; ce que le code en fait, ce lecteur ne le juge pas
                    doutes.append(x["nom"])
    voulus = [x["nom"].lower() for t in mpd["tables"] for cle in ("transitions", "verrous", "maximums") for x in t.get(cle, [])] + [*tenues]
    pb += [f"trigger en trop, {y} : le schéma ne le demande pas ; celui d'une règle porte son numéro, …_rg006" for y in lu["triggers"]
           if not _de_regle(y, mpd) and not any(y == v or y.startswith(f"{v}_") for v in voulus)]
    pb += [f"trigger {y} : son code ne refuse rien" for y, (_, _, code) in lu["triggers"].items()
           if not REFUSE.search(code) and not (re.search(r"\bEXECUTE\s+(FUNCTION|PROCEDURE)\b", code, re.I) and REFUSE.search(lu["reste"]))]
    pb += [f"vue en trop, {y} : le schéma ne la demande pas" for y in lu["vues"] if y not in {v["nom"].lower() for v in mpd.get("vues", [])} and not _de_regle(y, mpd)]
    pb += [f"le script crée une base vide, il n'écrit aucune donnée : {x}" for x in lu["ecritures"]]
    if m := re.search(r"\bon\s+update\s+(cascade|set\s+(null|default))\b", texte):
        pb.append(f"« {m[0]} » : le schéma ne demande aucune propagation des clés modifiées")
    pb += [f"vue oubliée : {v['nom']}" for v in mpd.get("vues", []) if v["nom"].lower() not in lu["vues"] and v["nom"].lower() not in dits]
    pb += [f"vue {v['nom']} : colonne oubliée, {c['nom']}" for v in mpd.get("vues", []) if (corps := lu["vues"].get(v["nom"].lower())) is not None
           for c in v["colonnes"] if not re.search(rf"(?<![\w$]){re.escape(c['nom'].lower())}(?![\w$])", corps) and c["nom"].lower() not in dits]
    pb += _formules_incompletes(mpd, lu["vues"], dits)
    pb += [f"le script crée, il ne défait rien de ce qu'il vient de créer : {x}" for x in lu["defaits"]]
    pb += [f"règle {r['id']} : son numéro n'est qu'en commentaire ; l'objet qui la tient porte son numéro dans son nom (…_rg{r['id'].split('-')[-1]}), ou écris NON GARANTI"
           for r in mpd.get("regles", []) if re.search(rf"\b{r['id']}\b", sql) and r["id"].lower() not in dits
           and not re.search(rf"rg[-_]?0*{int(r['id'].split('-')[-1])}(?!\d)", re.sub(r"'(?:[^']|'')*'", " ", texte))]
    return pb + _regles(mpd, sql)


def _cite(v: str, code: str) -> bool:
    """« 8 » n'est pas dans « 80 », ni dans le message « 8 vélos au plus » : un message ne contrôle rien. Un état se cherche tel quel."""
    if not re.fullmatch(r"-?\d+([.,]\d+)?", v):
        return v.lower().replace("'", "''") in code
    muet = re.sub(r"'((?:[^']|'')*)'", lambda m: m[0] if m[1].isdigit() else "''", code)
    return re.search(rf"(?<![\d.,]){re.escape(v)}(?!\d|[.,]\d)", muet) is not None


def _son_code(siens: list[tuple], lu: dict) -> str:
    """Le code des triggers eux-mêmes. Quand ils appellent une fonction, le code hors des tables : elle y est."""
    code = "\n".join(x for _, _, x in siens).lower()
    return lu["reste"] if re.search(r"\bexecute\s+(function|procedure)\b|\bcall\b", code) else code


def _formules_incompletes(mpd: dict, vues: dict[str, str], dits: set[str]) -> list[str]:
    """« Prix des vélos plus dégâts » : la vue qui ne lit pas la table des dégâts ne fait pas ce calcul. Lire `velo_loue` suffit pour « vélos »."""
    def mots(x: str) -> list[str]:
        return [re.sub(r"(?<=\w{3})[sx]$", "", m) for m in re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower())]
    tout, pb = " ".join(vues.values()), []      # une vue peut en lire une autre
    lues = [set(mots(t["nom"])) for t in mpd["tables"] if re.search(rf"(?<![\w$]){re.escape(t['nom'].lower())}(?![\w$])", tout)]
    for v in mpd.get("vues", []):
        if v["nom"].lower() not in vues or v["nom"].lower() in dits:
            continue
        for c in v["colonnes"]:
            formule = mots(c["formule"])
            absentes = [t["nom"] for t in mpd["tables"] if t["nom"] != v["table"] and (m := mots(t["nom"])) and len("".join(m)) > 3
                        and any(formule[i:i + len(m)] == m for i in range(len(formule))) and not any(set(m) <= x for x in lues)]
            if absentes and c["nom"].lower() not in dits:
                pb.append(f"vue {v['nom']} : {c['nom']} se calcule avec {', '.join(absentes)} (« {c['formule'][:120]} »), et la vue ne lit pas {'cette table' if len(absentes) == 1 else 'ces tables'}")
    return pb


def _de_regle(nom: str | None, mpd: dict) -> bool:
    """`tr_velo_rg006` : cet objet tient une règle écrite en clair."""
    return any(re.search(rf"rg[-_]?0*{int(r['id'].split('-')[-1])}(?!\d)", nom or "", re.I) for r in mpd.get("regles", []))


def _regles(mpd: dict, brut: str) -> list[str]:
    """Une règle écrite en clair se retrouve par son numéro, en commentaire, là où le script la tient."""
    return [f"règle oubliée : {r['id']} ({r['enonce'][:80]}) ; cite son numéro en commentaire là où tu la garantis, ou écris NON GARANTI"
            for r in mpd.get("regles", []) if not re.search(rf"\b{r['id']}\b", brut)]


# --- NoSQL ------------------------------------------------------------------------------------------------
def noms_attendus(mpd: dict) -> list[str]:
    if mpd["type"] == "relationnel":
        return [x for t in mpd["tables"] for x in (t["nom"], *(c["nom"] for c in t["colonnes"]))]
    from moteur import documents
    return [x for c in mpd["collections"] for x in (c["nom"], *(chemin.split(".")[-1].strip("[]") for chemin, _ in documents.parcourir(c["champs"])))]


def _code(texte: str) -> str:
    """Un script NoSQL sans ses commentaires : y citer un nom ne crée rien."""
    return re.sub(r"(\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*')|(?<![:\w])//[^\n]*|/\*.*?\*/", lambda m: m[1] or " ", texte, flags=re.S)


def _present(nom: str, texte: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(nom)}(?!\w)", texte, re.I) is not None


def comparer_noms(mpd: dict, texte: str, base: str | None = None) -> list[str]:
    # Un élément rangé dans son parent n'a plus besoin de sa référence vers lui : le script le dit, et ne la garde pas pour rien.
    dits, code = avoues(texte) | avoues(texte, IMBRIQUE), _code(texte)
    pb = [f"nom absent du script : {x} ; si l'élément est rangé dans son parent, écris `IMBRIQUÉ : {x}` en commentaire"
          for x in dict.fromkeys(noms_attendus(mpd)) if not _present(x, code) and x.lower() not in dits]
    return pb + (_garanties(mpd, texte, code, base) if mpd["type"] == "relationnel" else _promesses(mpd, texte, code)) + _regles(mpd, texte)


def _promesses(mpd: dict, texte: str, code: str) -> list[str]:
    """Un plan de documents écrit par l'agent : chaque unicité, contrôle et index y est nommé, ou déclaré perdu."""
    dits = avoues(texte)
    pb = [f"{c['nom']} : index oublié, {x['nom']}" for c in mpd["collections"] for x in c.get("index", []) if not _present(x["nom"], code) and x["nom"].lower() not in dits]
    return pb + [f"{c['nom']} : {genre} oublié, {x['nom']} ; tiens-le et cite son nom en commentaire, ou écris NON GARANTI"
                 for c in mpd["collections"] for genre, cle in (("unicité", "uniques"), ("contrôle", "regles")) for x in c[cle] if not _present(x["nom"], texte)]


def _garanties(mpd: dict, texte: str, code: str, base: str | None) -> list[str]:
    """Des tables traduites en documents : chaque garantie est tenue, ou déclarée perdue. Les références, jamais vérifiées, vont d'office au rapport."""
    pb, dits, sinon = [], avoues(texte), "tiens-le et cite son nom en commentaire, ou écris NON GARANTI"
    for t in mpd["tables"]:
        for u in t["uniques"]:
            if u["nom"].lower() in dits:
                continue
            if (i := re.search(rf"(?<!\w){re.escape(u['nom'])}(?!\w)", code, re.I)) is None:
                pb.append(f"{t['nom']} : unicité oubliée, {u['nom']} ({', '.join(u['colonnes'])}) ; crée l'index, ou écris NON GARANTI")
            elif base == "mongodb":
                autour = code[max(0, i.start() - 300):i.start()].split("createIndex")[-1] + code[i.start():i.start() + 300].split("createIndex")[0]
                if not re.search(r"unique[\"']?\s*:\s*true", autour):
                    pb.append(f"{t['nom']} : l'index {u['nom']} n'est pas unique")
        pb += [f"{t['nom']} : contrôle oublié, {k['nom']} ({neutre._regle(k['expression'])}) ; {sinon}"
               for k in t["checks"] if not _present(k["nom"], texte) and not _tenu(k["expression"], code)]
        pb += [f"{t['nom']} : {genre} oublié, {x['nom']} ; {sinon}" for genre, cle in (("cycle de vie", "transitions"), ("verrou", "verrous"), ("maximum", "maximums"))
               for x in t.get(cle, []) if not _present(x["nom"], texte)]
    return pb


def _tenu(e: dict, code: str) -> bool:
    """Une liste de valeurs ou des bornes, retrouvées dans la description du champ."""
    champs = [m[1] for m in re.finditer(rf"(?<!\w){re.escape(e['colonne'])}[\"']?\s*:\s*\{{([^{{}}]*)\}}", code, re.I)] if "colonne" in e else []
    if e["type"] == "valeurs":
        return any("enum" in x and all(re.search(rf"(?<!\w){re.escape(str(v))}(?!\w)", x.replace("\\'", "'")) for v in e["valeurs"]) for x in champs)
    if e["type"] == "intervalle":
        return any(all(v is None or re.search(rf"{mot}[\"']?\s*:\s*[^,\d-]*{re.escape(str(v))}(?![\d.]*[1-9])", x, re.I) for v, mot in ((e["min"], "minimum"), (e["max"], "maximum")))
                   for x in champs)
    return False
