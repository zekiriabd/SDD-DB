"""SQL Server 2019 et plus. Contrat : voir base.py."""
from __future__ import annotations

import datetime as dt
import re
import struct
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

from moteur import calcul
from moteur.commun import ErreurProjet
from moteur.dialectes.base import BaseIndisponible, condition, empreinte, flottant, instant, jetons, obligation, presence
from moteur.dialectes.interrogation import interroger

ENTETE_TESTS = "\ufeffSET NOCOUNT ON;\nSET QUOTED_IDENTIFIER ON;\nGO"
DEBUT_CAS, FIN_CAS = "BEGIN TRANSACTION;\nGO", "GO\nIF @@TRANCOUNT > 0 ROLLBACK;\nGO"
NOM, LIBELLE = "sqlserver", "SQL Server"

# Comparaison exacte, quel que soit le classement de la base : « VALIDÉ » n'est pas « validé ».
EXACT = "COLLATE Latin1_General_100_BIN2"
CLASSEMENTS = {"sensible": "Latin1_General_100_CS_AS_SC", "insensible_casse": "Latin1_General_100_CI_AS_SC",
               "insensible_casse_accents": "Latin1_General_100_CI_AI_SC"}
ACTIONS = {"interdire": "NO ACTION", "cascade": "CASCADE", "annuler": "SET NULL"}
TYPES = {"entier": "int", "grand_entier": "bigint", "booleen": "bit", "date": "date", "date_heure": "datetime2(7)",
         "heure": "time(7)", "uuid": "uniqueidentifier", "flottant": "float", "json": "nvarchar(max)",
         "date_heure_fuseau": "datetimeoffset(7)"}
BOOLEENS = {"true": "1", "vrai": "1", "oui": "1", "false": "0", "faux": "0", "non": "0"}
# SQL Server ne vérifie un DEFAULT qu'à la première insertion : on le vérifie ici.
DEFAUTS = {"entier": int, "grand_entier": int, "decimal": Decimal, "date": dt.date.fromisoformat,
           "date_heure": dt.datetime.fromisoformat, "heure": dt.time.fromisoformat, "uuid": uuid.UUID,
           "flottant": flottant, "date_heure_fuseau": instant,
           "booleen": lambda v: BOOLEENS.get(v.lower()) or Decimal(v)}

# Le BOM fait lire le fichier en UTF-8 par sqlcmd et SSMS ; sans lui, sqlcmd abîme les accents.
ENTETE = """\ufeff-- SQL Server 2019 et plus, sur une base vide : sqlcmd -b -I -i <ce fichier>
-- Options exigées par les index filtrés.
SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;
SET NUMERIC_ROUNDABORT OFF;
SET NOCOUNT ON;"""


# --- noms, types, valeurs -------------------------------------------------
def nom_physique(nom: str) -> str:
    return nom


def citer(nom: str) -> str:
    return "[" + nom.replace("]", "]]") + "]"


def noms_triggers(table: dict) -> list[str]:
    return [x["nom"] for x in table["transitions"] + table["verrous"] + table.get("maximums", [])]


def _physique(colonne: dict) -> str:
    t = colonne["type"]
    if t["base"] == "decimal":
        return f"decimal({int(t['precision'] or 18)},{int(t['echelle'] or 0)})"
    if t["base"] in ("texte", "binaire"):
        sorte, limite = ("nvarchar", 4000) if t["base"] == "texte" else ("varbinary", 8000)
        n = int(t["longueur"] or 0)
        return f"{sorte}({n if 0 < n <= limite else 'max'})"
    return TYPES[t["base"]]


def _classement(c: dict) -> str:
    choix = c["type"].get("classement")
    return f" COLLATE {CLASSEMENTS[choix]}" if choix else ""


def _controle(c: dict) -> str | None:
    """CHECK qui contrôle un JSON, ou garde la longueur d'un texte trop long pour NVARCHAR(n), écrit comme le
    catalogue le rend.

    Longueur comptée comme NVARCHAR(n) le compte : en paires d'octets, donc DATALENGTH (LEN ignore les espaces de fin).
    """
    if c["type"]["base"] == "json":
        return f"(isjson({citer(c['nom'])})=(1))"
    n = int(c["type"]["longueur"] or 0)
    if c["type"]["base"] == "texte" and n > 4000:
        return f"(datalength({citer(c['nom'])})<=({2 * n}))"
    return None


def _ecrit(c: dict) -> str:
    """Le même contrôle, tel qu'on l'écrit dans le script."""
    if c["type"]["base"] == "json":
        return f"ISJSON({citer(c['nom'])}) = 1"
    return f"DATALENGTH({citer(c['nom'])}) <= {2 * int(c['type']['longueur'])}"


def _nom_controle(t: dict, c: dict) -> str:
    return f"ct_{t['nom']}__{c['nom']}"


type_affiche = _physique


def type_catalogue(colonne: dict) -> str:
    k = _controle(colonne)
    return _physique(colonne) + _classement(colonne) + (f" CHECK {k}" if k else "")


def litteral(valeur, base: str) -> str:
    if valeur is None:
        return "NULL"
    if base == "booleen" and str(valeur).lower() in BOOLEENS:
        return BOOLEENS[str(valeur).lower()]
    if base == "flottant":
        return flottant(valeur)
    if base == "date_heure_fuseau":
        return f"N'{instant(valeur).isoformat()}'"
    if isinstance(valeur, bool):
        valeur = str(valeur).lower() if base == "texte" else int(valeur)
    if isinstance(valeur, (int, float)) and base in ("entier", "grand_entier", "decimal", "booleen"):
        return format(Decimal(str(valeur)), "f")
    if base == "binaire":
        v = str(valeur)
        return v if re.fullmatch(r"0x([0-9A-Fa-f]{2})*", v) else "0x" + v.encode().hex().upper()
    # sqlcmd interprète $(x) même dans une chaîne, et GO ou « :r » en début de ligne.
    morceaux = []
    for m in re.split(r"(\r|\n|\$(?=\())", str(valeur)):
        if m in ("\r", "\n"):
            morceaux.append(f"NCHAR({ord(m)})")
        elif m:
            morceaux.append("N'" + m.replace("'", "''") + "'")
    return morceaux[0] if len(morceaux) == 1 else f"({' + '.join(morceaux)})" if morceaux else "N''"


def _chaine(texte: str) -> str:
    """Un seul littéral, sur une ligne : EXEC et THROW n'acceptent pas d'expression."""
    texte = " ".join(texte.split()).replace("$(", "$ (")
    return "N'" + texte[:2000].replace("'", "''") + "'"


def _schema(t: dict) -> str:
    return t.get("schema") or "dbo"


def _table(t: dict, autre: str | None = None) -> str:
    """La table, ou une autre du même schéma."""
    return f"{citer(_schema(t))}.{citer(autre or t['nom'])}"


def table_catalogue(t: dict) -> str:
    return t["nom"] if _schema(t).lower() == "dbo" else f"{_schema(t)}.{t['nom']}"


def _liste(colonnes: list[str]) -> str:
    return ", ".join(map(citer, colonnes))


# --- tables ---------------------------------------------------------------
def _colonne(t: dict, c: dict) -> str:
    if c.get("calcul"):
        return (f"{citer(c['nom'])} AS CAST({calcul.sql(c, citer, lambda p: f'DECIMAL({p},0)')} AS {_physique(c).upper()}) PERSISTED"
                + ("" if c["nullable"] else " NOT NULL"))
    sql = f"{citer(c['nom'])} {_physique(c).upper()}{_classement(c)}{' IDENTITY(1,1)' if c['auto'] else ''}"
    sql += " NULL" if c["nullable"] else " NOT NULL"
    if c["defaut"] is None:
        return sql
    if "fonction" in c["defaut"]:
        maintenant = "SYSDATETIMEOFFSET()" if c["type"]["base"] == "date_heure_fuseau" else "SYSUTCDATETIME()"
        valeur = {"uuid": "NEWSEQUENTIALID()", "uuid_aleatoire": "NEWID()", "maintenant": maintenant,
                  "aujourd_hui": "CAST(GETDATE() AS DATE)"}[c["defaut"]["fonction"]]
    else:
        v, base = c["defaut"]["valeur"], c["type"]["base"]
        try:
            DEFAUTS.get(base, str)(str(int(v) if isinstance(v, bool) else v))
        except (ValueError, ArithmeticError) as exc:
            raise ErreurProjet(f"{t['nom']}.{c['nom']} : valeur par défaut invalide pour le type {base} : {v}") from exc
        valeur = litteral(v, base)
    # Double tiret bas : (a_b, c) et (a, b_c) ne doivent pas donner le même nom.
    return f"{sql} CONSTRAINT {citer('df_' + t['nom'] + '__' + c['nom'])} DEFAULT {valeur}"


def _exact(alias: str, c: dict) -> str:
    col = (alias + "." if alias else "") + citer(c["nom"])
    return f"{col} {EXACT}" if c["type"]["base"] in ("texte", "json") else col


def _parmi(alias: str, c: dict, valeurs: list) -> str:
    return f"{_exact(alias, c)} IN ({', '.join(litteral(v, c['type']['base']) for v in valeurs)})"


def _quand(cols: dict[str, dict], c: dict, alias: str = "") -> str:
    """Condition du schéma neutre, sur la ligne de `alias`."""
    return condition(c, (alias + "." if alias else "") + citer(c["colonne"]), lambda v: _parmi(alias, cols[c["colonne"]], v))


def predicat(t: dict, u: dict) -> str:
    """Un index filtré n'accepte aucun COLLATE : la comparaison suit le classement de la colonne, dont les valeurs
    sont limitées par une liste fermée."""
    c, cols = u["condition"], _colonnes(t)
    base = cols[c["colonne"]]["type"]["base"]
    pleines = [f"{citer(x)} IS NOT NULL" for x in u["colonnes"] if cols[x]["nullable"]]
    return " AND ".join([*pleines, condition(c, citer(c["colonne"]), lambda v: f"{citer(c['colonne'])} IN ({', '.join(litteral(x, base) for x in v)})")])


LIKE = {"chiffre": "[0-9]", "majuscule": "[A-Z]", "minuscule": "[a-z]", "lettre": "[A-Za-z]", "alphanumerique": "[A-Za-z0-9]"}


def _comme(modele: str) -> str:
    """Modèle de LIKE : SQL Server 2019 n'a pas d'expressions régulières."""
    return "".join((f"[{x}]" if x in "[%_" else x) if not genre else "_%" if genre == "texte" else LIKE[genre] * x
                   for genre, x in jetons(modele))


def _check(cols: dict[str, dict], e: dict) -> str:
    if e["type"] == "condition":
        return obligation(e, _quand(cols, e["si"]), citer)
    if e["type"] == "presence":
        return presence(e, citer)
    if e["type"] == "format":
        return " OR ".join(f"{_exact('', cols[e['colonne']])} LIKE {litteral(_comme(m), 'texte')}" for m in e["modeles"])
    if e["type"] == "exclut":
        return " AND ".join(f"CHARINDEX({litteral(x, 'texte')}, {citer(e['colonne'])} COLLATE Latin1_General_100_CI_AS) = 0" for x in e["textes"])
    if e["type"] == "valeurs":
        return _parmi("", cols[e["colonne"]], e["valeurs"])
    if e["type"] == "comparaison":
        return f"{citer(e['gauche'])} {e['operateur']} {citer(e['droite'])}"
    c = cols[e["colonne"]]
    bornes = [f"{citer(c['nom'])} {signe}{'' if e[b + '_exclu'] else '='} {litteral(e[b], c['type']['base'])}"
              for b, signe in (("min", ">"), ("max", "<")) if e[b] is not None]
    return " AND ".join(bornes) or "1 = 1"


def _creer_table(t: dict) -> str:
    cols = _colonnes(t)
    lignes = [_colonne(t, c) for c in t["colonnes"]]
    lignes.append(f"CONSTRAINT {citer(t['cle_primaire']['nom'])} PRIMARY KEY ({_liste(t['cle_primaire']['colonnes'])})")
    lignes += [f"CONSTRAINT {citer(u['nom'])} UNIQUE ({_liste(u['colonnes'])})"
               for u in t["uniques"] if not u["ignore_nuls"] and not u.get("condition")]
    lignes += [f"CONSTRAINT {citer(k['nom'])} CHECK ({_check(cols, k['expression'])})" for k in t["checks"]]
    lignes += [f"CONSTRAINT {citer(_nom_controle(t, c))} CHECK ({_ecrit(c)})"
               for c in t["colonnes"] if _controle(c)]
    return f"CREATE TABLE {_table(t)} (\n    " + ",\n    ".join(lignes) + "\n);"


def _creer_index(t: dict) -> list[str]:
    cols, out = _colonnes(t), []
    for u in t["uniques"]:
        if u.get("condition"):
            out.append(f"CREATE UNIQUE INDEX {citer(u['nom'])} ON {_table(t)} ({_liste(u['colonnes'])})\n    WHERE {predicat(t, u)};")
        elif u["ignore_nuls"]:
            filtre = " AND ".join(f"{citer(c)} IS NOT NULL" for c in u["colonnes"] if cols[c]["nullable"])
            out.append(f"CREATE UNIQUE INDEX {citer(u['nom'])} ON {_table(t)} ({_liste(u['colonnes'])})"
                       + (f"\n    WHERE {filtre};" if filtre else ";"))
    return out + [f"CREATE INDEX {citer(i['nom'])} ON {_table(t)} ({_liste(i['colonnes'])});" for i in t["index"]]


def _cles_etrangeres(t: dict) -> list[str]:
    return [f"ALTER TABLE {_table(t)} ADD CONSTRAINT {citer(f['nom'])}\n"
            f"    FOREIGN KEY ({_liste(f['colonnes'])}) REFERENCES {_table(t, f['table'])} ({_liste(f['colonnes_cibles'])})"
            f" ON DELETE {ACTIONS[f['suppression']]};" for f in t["cles_etrangeres"]]


def _commentaires(t: dict) -> list[str]:
    debut = "EXEC sys.sp_addextendedproperty N'MS_Description', "
    ou = f", N'SCHEMA', {_chaine(_schema(t))}, N'TABLE', {_chaine(t['nom'])}"
    return [f"{debut}{_chaine(t['commentaire'])}{ou};"] + [
        f"{debut}{_chaine(c['commentaire'])}{ou}, N'COLUMN', {_chaine(c['nom'])};"
        for c in t["colonnes"] if c["commentaire"]]


# --- triggers -------------------------------------------------------------
def _colonnes(t: dict) -> dict[str, dict]:
    return {c["nom"]: c for c in t["colonnes"]}


def _refuser(condition: str, message: str, regles: list[str]) -> str:
    texte = _chaine(message + (" (" + ", ".join(regles) + ")" if regles else ""))
    return f"    IF {condition}\n        THROW 50001, {texte}, 1;"


def _creer_trigger(t: dict, nom: str, evenements: str, corps: list[str]) -> str:
    return (f"CREATE TRIGGER {_table(t, nom)} ON {_table(t)}\nAFTER {evenements} AS\nBEGIN\n"
            "    SET NOCOUNT ON;\n" + "\n".join(corps) + "\nEND;")


def _liee(tables: dict[str, dict], x: dict, alias: str) -> str:
    """Vrai si une ligne liée à `alias` est dans l'un des états de `x`. Le verrou de lecture fait attendre
    une modification concurrente de cette ligne, même si la base lit des versions (RCSI)."""
    liens = " AND ".join(f"l.{citer(b)} = {alias}.{citer(a)}" for a, b in x["liens"])
    return (f"EXISTS (SELECT 1 FROM {_table(tables[x['table']])} AS l WITH (READCOMMITTEDLOCK)\n"
            f"            WHERE {liens} AND {_parmi('l', _colonnes(tables[x['table']])[x['colonne']], x['valeurs'])})")


def _transitions(tables: dict[str, dict], t: dict, x: dict) -> str:
    cols, cle = _colonnes(t), t["cle_primaire"]["colonnes"]
    c = cols[x["colonne"]]
    avant, apres, base = _exact("d", c), _exact("i", c), c["type"]["base"]
    meme_cle = " AND ".join(f"d.{citer(k)} = i.{citer(k)}" for k in cle)
    change = f"EXISTS (SELECT {apres} EXCEPT SELECT {avant})"      # EXCEPT : NULL est égal à NULL
    permises = " OR ".join(f"({avant} = {litteral(a, base)} AND {apres} = {litteral(b, base)})"
                           for a, b in x["transitions"])
    refus = [(f"NOT EXISTS (SELECT 1 WHERE {permises})" if permises else "1 = 1",
              f"{t['nom']} : passage de {c['nom']} non permis")]
    refus += [(f"{apres} = {litteral(n['vers'], base)} AND {_liee(tables, n, 'i')}",
               f"{t['nom']} : passage de {c['nom']} à « {n['vers']} » interdit par {n['table']}") for n in x["interdit_si"]]
    corps = [_refuser(f"NOT EXISTS (SELECT 1 FROM deleted) AND EXISTS (\n        SELECT 1 FROM inserted AS i\n"
                      f"        WHERE {_exact('i', c)} IS NULL OR NOT {_parmi('i', c, x['initiales'])})",
                      f"{t['nom']} : {c['nom']} initial non permis", x["justifie_par"])]
    corps += [_refuser(f"EXISTS (\n        SELECT 1 FROM inserted AS i JOIN deleted AS d ON {meme_cle}\n"
                       f"        WHERE {change} AND {si})", message, x["justifie_par"]) for si, message in refus]
    if not any(cols[k]["auto"] for k in cle):
        # Clé modifiée : l'ancienne ligne n'est plus identifiable, il faut une ancienne ligne compatible.
        interdit = "\n              OR ".join(si for si, _ in refus)
        corps += ["    -- Lignes dont la clé change dans la même instruction.",
                  _refuser(f"EXISTS (SELECT 1 FROM deleted) AND ({' OR '.join(f'UPDATE({citer(k)})' for k in cle)}) AND EXISTS (\n"
                           f"        SELECT 1 FROM inserted AS i\n"
                           f"        WHERE NOT EXISTS (SELECT 1 FROM deleted AS d WHERE {meme_cle})\n"
                           f"          AND NOT EXISTS (SELECT 1 FROM deleted AS d\n"
                           f"            WHERE NOT EXISTS (SELECT 1 FROM inserted AS i WHERE {meme_cle})\n"
                           f"              AND NOT ({change} AND ({interdit}))))", refus[0][1], x["justifie_par"])]
    return _creer_trigger(t, x["nom"], "INSERT, UPDATE", corps)


def _verrou(tables: dict[str, dict], t: dict, v: dict) -> str:
    """Refuse toute ligne verrouillée de `deleted` sans jumelle dans `inserted`, et l'inverse si le verrou vient
    d'une ligne liée. La clé fait partie de la comparaison ; EXCEPT traite NULL comme une valeur.

    Lors d'une cascade, le parent est déjà supprimé quand ce trigger s'exécute : rien n'est verrouillé."""
    x = v["condition"]
    compare = []
    for c in t["colonnes"]:
        if c["nom"] not in v["colonnes_libres"]:
            compare.append(_exact("x", c))
            if c["type"]["base"] in ("texte", "json", "binaire"):    # « a » = « a  » et 0x01 = 0x0100 sans la longueur
                compare.append(f"DATALENGTH(x.{citer(c['nom'])})")
    selection = ", ".join(compare) or "1"
    etat = _liee(tables, x, "x") if x["liens"] else _parmi("x", _colonnes(t)[x["colonne"]], x["valeurs"])

    def modifiees(a: str, b: str) -> str:
        return (f"EXISTS (\n        SELECT {selection}\n        FROM {a} AS x\n        WHERE {etat}\n"
                f"        EXCEPT\n        SELECT {selection}\n        FROM {b} AS x)")

    condition = modifiees("deleted", "inserted")
    message = f"{t['nom']} : ligne verrouillée par {x['colonne']}"
    if x["liens"]:
        condition += " OR " + modifiees("inserted", "deleted")
        message += f" de {x['table']}"
    return _creer_trigger(t, v["nom"], f"{'INSERT, ' if x['liens'] else ''}UPDATE, DELETE",
                          [_refuser(condition, message, v["justifie_par"])])


def _maximum(tables: dict[str, dict], t: dict, m: dict) -> str:
    """Compte après coup, une fois la ligne liée verrouillée ; READCOMMITTEDLOCK attend un ajout en cours ailleurs."""
    cols, si, col = _colonnes(t), m.get("condition"), citer(m["colonne"])
    compte, neuve, ancienne = (f" AND {_quand(cols, si, a)}" if si else "" for a in ("x", "i", "d"))
    meme = " AND ".join(f"d.{citer(k)} = i.{citer(k)}" for k in t["cle_primaire"]["colonnes"])
    ajoutees = (f"SELECT i.{col} FROM inserted AS i WHERE i.{col} IS NOT NULL{neuve}\n"
                f"            AND NOT EXISTS (SELECT 1 FROM deleted AS d WHERE {meme} AND d.{col} = i.{col}{ancienne})")
    return _creer_trigger(t, m["nom"], "INSERT, UPDATE", [
        "    DECLARE @n INT;",
        f"    SELECT @n = COUNT(*) FROM {_table(tables[m['table']])} AS p WITH (UPDLOCK, HOLDLOCK) WHERE p.{citer(m['cible'])} IN (\n"
        f"        {ajoutees});",
        _refuser(f"EXISTS (\n        SELECT 1 FROM {_table(t)} AS x WITH (READCOMMITTEDLOCK)\n        WHERE x.{col} IN ({ajoutees}){compte}\n"
                 f"        GROUP BY x.{col} HAVING COUNT(*) > {int(m['max'])})",
                 f"{t['nom']} : au plus {m['max']} lignes par {m['colonne']}", m["justifie_par"])])


# --- script ---------------------------------------------------------------
def _verifier(mpd: dict) -> None:
    """Ce que SQL Server refuse, dit en clair avant d'écrire le script."""
    enfants: dict[str, list[tuple[str, bool]]] = {t["nom"]: [] for t in mpd["tables"]}
    for t in mpd["tables"]:
        cols = _colonnes(t)
        for cles in [t["cle_primaire"], *t["uniques"], *t["index"]]:
            for c in cles["colonnes"]:
                if _physique(cols[c]).endswith("(max)"):
                    raise ErreurProjet(f"{t['nom']}.{c} : trop long pour l'index {cles['nom']} dans SQL Server, "
                                       "réduis sa longueur")
        for f in t["cles_etrangeres"]:
            if f["suppression"] != "interdire":
                enfants[f["table"]].append((t["nom"], f["suppression"] == "cascade"))
    for depart in enfants:
        vus, reste = {depart}, [depart]
        while reste:
            for enfant, supprime in enfants[reste.pop()]:
                if enfant in vus:
                    raise ErreurProjet(f"{depart} : la suppression, en cascade ou par lien vidé, atteint {enfant} par plusieurs chemins, "
                                       "ce que SQL Server refuse ; choisis « interdire » sur l'un d'eux")
                vus.add(enfant)
                if supprime:        # une ligne dont le lien est vidé reste : rien ne se propage après elle
                    reste.append(enfant)


def generer(mpd: dict) -> str:
    _verifier(mpd)
    tables = {t["nom"]: t for t in mpd["tables"]}
    schemas = sorted({_schema(t) for t in mpd["tables"] if _schema(t).lower() != "dbo"})
    lots = [ENTETE] + [f"CREATE SCHEMA {citer(s)};" for s in schemas] + [_creer_table(t) for t in mpd["tables"]]
    # Clés étrangères après toutes les tables : deux tables peuvent se référencer.
    for partie in (_cles_etrangeres, _creer_index, _commentaires):
        if sql := [ligne for t in mpd["tables"] for ligne in partie(t)]:
            lots.append("\n".join(sql))
    for t in mpd["tables"]:
        lots += [_transitions(tables, t, x) for x in t["transitions"]]
        lots += [_verrou(tables, t, v) for v in t["verrous"]]
        lots += [_maximum(tables, t, m) for m in t.get("maximums", [])]
    return "\nGO\n\n".join(lots) + "\nGO\n"


# --- base de test ---------------------------------------------------------
def _instant_lu(brut: bytes) -> dt.datetime:
    """Un datetimeoffset tel que le pilote ODBC le rend : date, heure, fraction en nanosecondes, décalage."""
    a, mois, j, h, m, s, nano, dh, dm = struct.unpack("<6hI2h", brut)
    return dt.datetime(a, mois, j, h, m, s, nano // 1000, dt.timezone(dt.timedelta(hours=dh, minutes=dm)))


class Base:
    def __init__(self, nom: str) -> None:
        self.nom = nom

    def executer(self, script: str) -> list[str]:
        from moteur.sqlserver.connexion import executer_script
        return [f"ligne {e['ligne']} : {e['message']}" for e in executer_script(self.nom, script.removeprefix("\ufeff"))]

    def jouer(self, instructions: list[str]) -> tuple[int, str] | None:
        from moteur.sqlserver.connexion import jouer
        return jouer(self.nom, instructions)

    def interroger(self, preparation: list[str], select: str) -> tuple[list[tuple] | None, str | None]:
        import pyodbc
        from moteur.sqlserver.connexion import connecter
        cx = connecter(self.nom)
        try:
            cx.autocommit = False
            cx.add_output_converter(-155, _instant_lu)      # datetimeoffset, que pyodbc ne sait pas lire
            return interroger(cx, pyodbc.Error, preparation, select, plusieurs=True)
        finally:
            cx.close()

    def lire(self) -> dict:
        from moteur.sqlserver.lecture import lire_structure
        return {t["nom"] if t["schema"] == "dbo" else f"{t['schema']}.{t['nom']}": _au_contrat(t)
                for t in lire_structure(self.nom)["tables"]}


def _au_contrat(t: dict) -> dict:
    """Un élément inactif ne garantit rien : il est compté absent."""
    def noms(cle: dict) -> list[str]:
        return [c["nom"] for c in cle["colonnes"]]

    uniques, index = [noms(u) for u in t["uniques"]], []
    nullables = {c["nom"] for c in t["colonnes"] if c["null"]}
    for i in t["index"]:
        if not i["actif"]:
            continue
        attendu = " AND ".join(f"{citer(c)} IS NOT NULL" for c in noms(i) if c in nullables) if i["unique"] else ""
        # Un filtre inattendu reste visible dans la comparaison.
        cols = noms(i) + (empreinte(i["filtre"] or "", [c["nom"] for c in t["colonnes"]])
                          if (i["filtre"] or "") != (f"({attendu})" if attendu else "") else [])
        (uniques if i["unique"] else index).append(cols)
    # Un contrôle technique « ct_ » complète le type de sa colonne : il se lit avec lui, pas parmi les règles.
    types, checks = {c["nom"]: c["type"] + (f" COLLATE {c['classement']}" if c.get("classement") else "") for c in t["colonnes"]}, []
    for c in t["colonnes"]:
        if x := c.get("calculee"):
            types[c["nom"]] += calcul.relire(x["definition"], list(types)) + ("" if x["persistee"] else " non gardé")
    for k in t["checks"]:
        col = (k["nom"] or "").removeprefix(f"ct_{t['nom']}__")
        if not k["active"]:
            continue
        if col != k["nom"] and col in types:
            types[col] += f" CHECK {k['definition']}"
        else:
            checks.append(k["nom"] or k["definition"])
    return {
        "colonnes": {c["nom"]: [types[c["nom"]], c["null"], c["identity"] is not None] for c in t["colonnes"]},
        "pk": noms(t["cle_primaire"]) if t["cle_primaire"] else [],
        "uniques": sorted(uniques),
        "fks": sorted([f["colonnes"], f["table_cible"], f["colonnes_cibles"],
                       {v: k for k, v in ACTIONS.items()}.get(f["on_delete"], f["on_delete"])]
                      for f in t["cles_etrangeres"] if f["active"]),
        "checks": sorted(checks),
        "index": sorted(index),
        "triggers": sorted(x["nom"] for x in t["triggers"] if x["actif"]),
    }


@contextmanager
def base_jetable() -> Iterator[Base]:
    try:
        import pyodbc
        from moteur.sqlserver import connexion
    except ImportError as exc:
        raise BaseIndisponible(f"pilote Python absent : {exc}") from exc
    contexte = connexion.base_jetable()
    try:
        nom = contexte.__enter__()
    except (RuntimeError, pyodbc.Error) as exc:
        raise BaseIndisponible(f"{connexion.INSTANCE} ne répond pas : {exc}") from exc
    try:
        yield Base(nom)
    finally:
        contexte.__exit__(None, None, None)
