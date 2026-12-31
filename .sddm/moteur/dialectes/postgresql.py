"""Traducteur PostgreSQL (14 et plus). Contrat : voir base.py."""
from __future__ import annotations

import datetime as dt
import re
import secrets
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

from moteur import calcul
from moteur.dialectes.base import AUCUNE_LIGNE, couvert_par_une_unicite, empreinte, expression_reguliere, flottant, insensible, instant, sans_effet
from moteur.dialectes import conteneur
from moteur.dialectes.base import BaseIndisponible, condition, obligation, presence
from moteur.dialectes.interrogation import interroger

NOM, LIBELLE = "postgresql", "PostgreSQL"
IMAGE = "postgres:18-alpine"
FONCTION_UUID = "sddm_uuid_v7"
ENTETE_TESTS, DEBUT_CAS, FIN_CAS = "SET client_encoding = 'UTF8';", "BEGIN;", "ROLLBACK;"

TYPES = {"entier": "integer", "grand_entier": "bigint", "booleen": "boolean", "date": "date",
         # Le type neutre ne dit rien du fuseau : la valeur écrite est la valeur relue, quelle que soit la session.
         "date_heure": "timestamp without time zone", "heure": "time without time zone",
         "uuid": "uuid", "binaire": "bytea", "flottant": "double precision", "json": "jsonb",
         "date_heure_fuseau": "timestamp with time zone"}
# Niveau 2 : la casse ne compte plus ; niveau 1 : les accents non plus.
CLASSEMENTS = {"insensible_casse": "und-u-ks-level2", "insensible_casse_accents": "und-u-ks-level1"}
ISO = {"date": dt.date, "date_heure": dt.datetime, "heure": dt.time}
BOOLEENS = {"true": "TRUE", "vrai": "TRUE", "oui": "TRUE", "1": "TRUE",
            "false": "FALSE", "faux": "FALSE", "non": "FALSE", "0": "FALSE"}


# --- noms, types, valeurs ---------------------------------------------------
def nom_physique(nom: str) -> str:
    """Un nom cité garde sa casse ; PostgreSQL le coupe à 63 octets."""
    return nom.encode()[:63].decode(errors="ignore")


def citer(nom: str) -> str:
    return '"' + nom.replace('"', '""') + '"'


def _liste(noms: Iterable[str]) -> str:
    return ", ".join(map(citer, noms))


def _texte(v: object) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def _classement(c: dict) -> str:
    """Le classement « sensible » est celui de toute base PostgreSQL : rien à écrire."""
    return f" COLLATE sddm_{c['type']['classement']}" if insensible(c) else ""


def type_catalogue(colonne: dict) -> str:
    return type_affiche(colonne) + _classement(colonne) + (" BY DEFAULT" if colonne.get("numero_fourni") else "")


def type_affiche(colonne: dict) -> str:
    t = colonne["type"]
    if t["base"] == "texte":
        return f"character varying({int(t['longueur'])})" if t["longueur"] else "text"
    if t["base"] == "decimal":
        return f"numeric({int(t['precision'])},{int(t['echelle'] or 0)})" if t["precision"] else "numeric"
    return TYPES[t["base"]]


def litteral(valeur, base: str) -> str:
    """Une valeur qui ne convient pas au type est transmise telle quelle : c'est la base qui la refuse."""
    if valeur is None:
        return "NULL"
    if base == "booleen":
        return BOOLEENS.get(str(valeur).lower(), _texte(valeur))
    if base in ("entier", "grand_entier", "decimal"):
        try:
            n = Decimal(str(valeur))
        except InvalidOperation:
            return _texte(valeur)
        return f"{n:f}" if n.is_finite() else _texte(valeur)
    if base == "flottant":
        return flottant(valeur)
    if base == "date_heure_fuseau":
        return _texte(instant(valeur).isoformat())
    if base == "date_heure":
        try:
            d = dt.datetime.fromisoformat(str(valeur))
        except ValueError:
            return _texte(valeur)
        # Sans cela, PostgreSQL ignorerait en silence le décalage horaire écrit dans la valeur.
        return _texte(d.astimezone(dt.timezone.utc).replace(tzinfo=None)) if d.tzinfo else _texte(valeur)
    if base == "binaire":
        s = str(valeur)
        return _texte("\\x" + (s[2:] if re.fullmatch(r"(0x|\\x)([0-9a-fA-F]{2})*", s) else s.encode().hex()))
    if base == "texte" and isinstance(valeur, bool):
        return _texte(str(valeur).lower())
    return _texte(valeur)


def noms_triggers(table: dict) -> list[str]:
    return [x["nom"] for x in table["transitions"] + table["verrous"] + table.get("maximums", [])]


# --- tables -----------------------------------------------------------------
def index_utiles(t: dict) -> list[dict]:
    """Une contrainte UNIQUE a déjà son index, même quand elle admet plusieurs NULL : inutile de le doubler."""
    return [i for i in t["index"] if not couvert_par_une_unicite(t, i)]


def _defaut(table: dict, c: dict) -> str:
    if c["auto"]:
        return f" GENERATED {'BY DEFAULT' if c.get('numero_fourni') else 'ALWAYS'} AS IDENTITY"
    if c.get("calcul"):
        return f" GENERATED ALWAYS AS ({calcul.sql(c, citer, lambda p: f'numeric({p},0)')}) STORED"
    if c["defaut"] is None:
        return ""
    if "fonction" in c["defaut"]:
        maintenant = "now()" if c["type"]["base"] == "date_heure_fuseau" else "(now() AT TIME ZONE 'UTC')"
        return " DEFAULT " + {"uuid": f"{citer(FONCTION_UUID)}()", "uuid_aleatoire": "gen_random_uuid()",
                              "maintenant": maintenant,
                              "aujourd_hui": "CURRENT_DATE"}[c["defaut"]["fonction"]]
    v, base = c["defaut"]["valeur"], c["type"]["base"]
    if base in ISO:
        try:
            ISO[base].fromisoformat(str(v))
        except ValueError:
            # 'now' ou 'today' seraient acceptés, mais figés au jour de la création de la table.
            raise ValueError(f"{table['nom']}.{c['nom']} : défaut « {v} » illisible, format ISO attendu") from None
    return f" DEFAULT {litteral(v, base)}"


def _exact(c: dict) -> str:
    """Colonne comparée à la lettre près, même si son classement confond majuscules ou accents."""
    return citer(c["nom"]) + (' COLLATE "C"' if insensible(c) else "")


def _exacte(t: dict, nom: str) -> str:
    return _exact(next(c for c in t["colonnes"] if c["nom"] == nom))


def _quand(t: dict, c: dict, prefixe: str = "") -> str:
    """Condition du schéma neutre, sur la ligne courante ou sur celle de `prefixe`."""
    base = next(x["type"]["base"] for x in t["colonnes"] if x["nom"] == c["colonne"])
    return condition(c, prefixe + citer(c["colonne"]),
                     lambda v: f"{prefixe}{_exacte(t, c['colonne'])} IN ({', '.join(litteral(x, base) for x in v)})")


def predicat(t: dict, u: dict) -> str:
    return _quand(t, u["condition"])


def _condition(table: dict, e: dict) -> str:
    if e["type"] == "condition":
        return obligation(e, _quand(table, e["si"]), citer)
    if e["type"] == "presence":
        return presence(e, citer)
    if e["type"] == "format":       # « $ » est ici la fin du texte, pas celle d'une ligne
        return " OR ".join(f"{citer(e['colonne'])} COLLATE \"C\" ~ {_texte('^' + expression_reguliere(m) + '$')}" for m in e["modeles"])
    if e["type"] == "exclut":
        return " AND ".join(f"POSITION({_texte(x.lower())} IN LOWER({citer(e['colonne'])})) = 0" for x in e["textes"])
    if e["type"] == "comparaison":
        return f"{citer(e['gauche'])} {e['operateur']} {citer(e['droite'])}"
    col = citer(e["colonne"])
    base = next(c["type"]["base"] for c in table["colonnes"] if c["nom"] == e["colonne"])
    if e["type"] == "valeurs":
        return f"{_exacte(table, e['colonne'])} IN ({', '.join(litteral(v, base) for v in e['valeurs'])})"
    bornes = []
    if e["min"] is not None:
        bornes.append(f"{col} {'>' if e['min_exclu'] else '>='} {litteral(e['min'], base)}")
    if e["max"] is not None:
        bornes.append(f"{col} {'<' if e['max_exclu'] else '<='} {litteral(e['max'], base)}")
    return " AND ".join(bornes) or "TRUE"


def _table(t: dict) -> list[str]:
    nom = citer(t["nom"])
    lignes = [f"{citer(c['nom'])} {type_affiche(c)}{_classement(c)}{'' if c['nullable'] else ' NOT NULL'}{_defaut(t, c)}"
              for c in t["colonnes"]]
    pk = t["cle_primaire"]
    lignes.append(f"CONSTRAINT {citer(pk['nom'])} PRIMARY KEY ({_liste(pk['colonnes'])})")
    # UNIQUE accepte déjà plusieurs NULL : rien de spécial pour `ignore_nuls`.
    lignes += [f"CONSTRAINT {citer(u['nom'])} UNIQUE ({_liste(u['colonnes'])})" for u in t["uniques"] if not u.get("condition")]
    lignes += [f"CONSTRAINT {citer(c['nom'])} CHECK ({_condition(t, c['expression'])})" for c in t["checks"]]
    out = [f"CREATE TABLE {nom} (\n    " + ",\n    ".join(lignes) + "\n);"]
    out += [f"CREATE UNIQUE INDEX {citer(u['nom'])} ON {nom} ({_liste(u['colonnes'])}) WHERE {predicat(t, u)};"
            for u in t["uniques"] if u.get("condition")]
    out += [f"CREATE INDEX {citer(i['nom'])} ON {nom} ({_liste(i['colonnes'])});" for i in index_utiles(t)]
    out.append(f"COMMENT ON TABLE {nom} IS {_texte(t['commentaire'])};")
    out += [f"COMMENT ON COLUMN {nom}.{citer(c['nom'])} IS {_texte(c['commentaire'])};"
            for c in t["colonnes"] if c["commentaire"]]
    return out


def _cle_etrangere(t: dict, f: dict) -> str:
    # NO ACTION refuse comme RESTRICT, mais juge en fin d'instruction, une fois les cascades terminées.
    action = {"cascade": "CASCADE", "annuler": "SET NULL"}.get(f["suppression"], "NO ACTION")
    return (f"ALTER TABLE {citer(t['nom'])} ADD CONSTRAINT {citer(f['nom'])} FOREIGN KEY ({_liste(f['colonnes'])})\n"
            f"    REFERENCES {citer(f['table'])} ({_liste(f['colonnes_cibles'])}) ON DELETE {action};")


# --- triggers ---------------------------------------------------------------
# Tous en AFTER ... FOR EACH ROW : chaque ligne d'une instruction est contrôlée, sur ses valeurs définitives,
# et INSERT ... ON CONFLICT n'est jugé que sur ce qu'il fait vraiment.
def _refus(t: dict, regle: dict, message: str) -> str:
    """`message` est une expression SQL."""
    return (f"RAISE EXCEPTION USING ERRCODE = 'check_violation', TABLE = {_texte(t['nom'])}, "
            f"CONSTRAINT = {_texte(regle['nom'])},\n    MESSAGE = {message};")


def _message(t: dict, regle: dict, texte: str) -> str:
    return _texte(f"{t['nom']} : {texte}" + _justifie(regle))


def _justifie(regle: dict) -> str:
    return f" ({', '.join(regle['justifie_par'])})" if regle["justifie_par"] else ""


def _valeurs(valeurs: Iterable[str]) -> str:
    return ", ".join(map(_texte, valeurs))


def _retrait(bloc: str) -> str:
    return "\n".join("    " + ligne if ligne else ligne for ligne in bloc.split("\n"))


def _si(condition: str, corps: str) -> str:
    return f"IF {condition} THEN\n{_retrait(corps)}\nEND IF;"


def _refus_si_lie(cote: str, autre: dict, liens: list, colonne: str, valeurs: list, refus: str) -> str:
    """Verrouille les lignes liées avant de les lire : une transaction concurrente ne peut plus changer leur état."""
    source = (f"SELECT 1 FROM {citer(autre['nom'])} AS lie WHERE "
              + " AND ".join(f"lie.{citer(b)} = {cote}.{citer(a)}" for a, b in liens))
    return (source.replace("SELECT", "PERFORM", 1) + " FOR SHARE;\n"
            + _si(f"EXISTS ({source} AND lie.{_exacte(autre, colonne)} IN ({_valeurs(valeurs)}))", refus))


def _trigger(t: dict, nom: str, evenements: str, corps: str) -> list[str]:
    # Même nom pour la fonction et pour le trigger. search_path figé : le trigger retrouve ses tables
    # même si l'application travaille avec un autre schéma courant.
    marque = "$sddm$"
    while marque in corps:
        marque = marque[:-1] + "_$"
    return [f"CREATE FUNCTION {citer(nom)}() RETURNS trigger LANGUAGE plpgsql SET search_path FROM CURRENT AS {marque}\n"
            f"BEGIN\n{_retrait(corps)}\n    RETURN NULL;\nEND;\n{marque};",
            f"CREATE TRIGGER {citer(nom)} AFTER {evenements} ON {citer(t['nom'])}\n"
            f"    FOR EACH ROW EXECUTE FUNCTION {citer(nom)}();"]


def _transition(tables: dict[str, dict], t: dict, r: dict) -> list[str]:
    col, exact = citer(r["colonne"]), _exacte(t, r["colonne"])
    ancien, neuf = (f"coalesce({x}.{col}::text, 'NULL')" for x in ("OLD", "NEW"))
    prefixe, fin = f"{t['nom']} : {r['colonne']} ", _justifie(r)
    refus_initial = _refus(t, r, f"{_texte(prefixe + 'ne peut pas commencer à « ')} || {neuf} || {_texte(' »' + fin)}")
    refus_passage = _refus(t, r, f"{_texte(prefixe + 'ne peut pas passer de « ')} || {ancien} || ' » à « ' || {neuf}"
                                 f" || {_texte(' »' + fin)}")
    permis = " OR ".join(f"(OLD.{exact} = {_texte(a)} AND NEW.{exact} = {_texte(b)})" for a, b in r["transitions"])
    controles = [_si(f"({permis or 'FALSE'}) IS NOT TRUE", refus_passage)]
    for i in r["interdit_si"]:
        refus = _refus(t, r, _message(t, r, f"{r['colonne']} ne peut pas passer à « {i['vers']} », "
                                            f"{i['table']}.{i['colonne']} l'interdit"))
        controles.append(_si(f"NEW.{exact} = {_texte(i['vers'])}",
                             _refus_si_lie("NEW", tables[i["table"]], i["liens"], i["colonne"], i["valeurs"], refus)))
    corps = ("IF TG_OP = 'INSERT' THEN\n"
             + _retrait(_si(f"(NEW.{exact} IN ({_valeurs(r['initiales'])})) IS NOT TRUE", refus_initial))
             + f"\nELSIF NEW.{exact} IS DISTINCT FROM OLD.{exact} THEN\n" + _retrait("\n".join(controles)) + "\nEND IF;")
    return _trigger(t, r["nom"], "INSERT OR UPDATE", corps)


def _verrou(tables: dict[str, dict], t: dict, r: dict) -> list[str]:
    c = r["condition"]
    figees = [_exact(x) for x in t["colonnes"] if x["nom"] not in r["colonnes_libres"]]
    anciennes, nouvelles = (", ".join(f"{x}.{f}" for f in figees) for x in ("OLD", "NEW"))
    identique = f"ROW({anciennes})\n    IS NOT DISTINCT FROM ROW({nouvelles})"
    # Rien à contrôler dans une modification qui ne touche que des colonnes libres.
    garde = [_si("TG_OP = 'UPDATE'", _si(identique, "RETURN NULL;"))] if figees else []
    if not c["liens"]:
        refus = _refus(t, r, _message(t, r, f"ligne verrouillée par {c['colonne']}, ni modification ni suppression"))
        corps = garde + [_si(f"OLD.{_exacte(t, c['colonne'])} IN ({_valeurs(c['valeurs'])})", refus)]
        return _trigger(t, r["nom"], "UPDATE OR DELETE" if figees else "DELETE", "\n".join(corps))
    refus = _refus(t, r, _message(t, r, f"ligne verrouillée par {c['table']}.{c['colonne']}"))
    # Suppression en cascade : le parent n'est déjà plus visible ici, donc rien ne la bloque.
    corps = garde + [_si(f"TG_OP <> '{absent}'",
                         _refus_si_lie(cote, tables[c["table"]], c["liens"], c["colonne"], c["valeurs"], refus))
                     for cote, absent in (("OLD", "INSERT"), ("NEW", "DELETE"))]
    return _trigger(t, r["nom"], "INSERT OR UPDATE OR DELETE" if figees else "INSERT OR DELETE", "\n".join(corps))


def _maximum(t: dict, m: dict) -> list[str]:
    """La ligne liée est verrouillée d'abord : les ajouts simultanés passent l'un après l'autre, et le compte qui suit
    voit les lignes déjà validées. NO KEY UPDATE n'attend pas la vérification des clés étrangères."""
    col, si = citer(m["colonne"]), m.get("condition")
    compte, ancienne, neuve = (f" AND {_quand(t, si, p)}" if si else "" for p in ("x.", "OLD.", "NEW."))
    refus = _refus(t, m, _message(t, m, f"au plus {m['max']} lignes par {m['colonne']}"))
    corps = _si(f"NEW.{col} IS NOT NULL{neuve}\n    AND (TG_OP = 'INSERT' OR (OLD.{col} = NEW.{col}{ancienne}) IS NOT TRUE)",
                f"PERFORM 1 FROM {citer(m['table'])} WHERE {citer(m['cible'])} = NEW.{col} FOR NO KEY UPDATE;\n"
                + _si(f"(SELECT count(*) FROM {citer(t['nom'])} AS x WHERE x.{col} = NEW.{col}{compte}) > {int(m['max'])}", refus))
    return _trigger(t, m["nom"], "INSERT OR UPDATE", corps)


# --- script -----------------------------------------------------------------
UUID_V7 = f"""\
-- UUID version 7, ordonné dans le temps (uuidv7() n'existe qu'à partir de PostgreSQL 18).
CREATE FUNCTION {citer(FONCTION_UUID)}() RETURNS uuid LANGUAGE sql VOLATILE AS $sddm$
    SELECT encode(set_bit(set_bit(overlay(uuid_send(gen_random_uuid())
        PLACING substring(int8send(floor(extract(epoch FROM clock_timestamp()) * 1000)::bigint) FROM 3)
        FROM 1 FOR 6), 52, 1), 53, 1), 'hex')::uuid
$sddm$;"""


def generer(mpd: dict) -> str:
    tables = mpd["tables"]
    par_nom = {t["nom"]: t for t in tables}
    colonnes = [c for t in tables for c in t["colonnes"]]
    entete = ["-- Schéma PostgreSQL (14 et plus). Tout est créé, ou rien : le script tient dans une transaction."]
    if any(c["type"]["base"] == "date_heure" for c in colonnes):
        entete.append("-- Les dates-heures sont sans fuseau : l'application les écrit toujours dans le même fuseau, de préférence UTC.")
    blocs = ["\n".join(entete), "SET client_encoding = 'UTF8';\nBEGIN;"]
    if s := next((t["schema"] for t in tables if t.get("schema")), None):
        # Tout ce qui suit se crée dans ce schéma, et les triggers gardent ce chemin.
        blocs.append((f"CREATE SCHEMA {citer(s)};\n" if s != "public" else "") + f"SET search_path TO {citer(s)};")
    if any(c["defaut"] and c["defaut"].get("fonction") == "uuid" for c in colonnes):
        blocs.append(UUID_V7)
    for choix in sorted({c["type"]["classement"] for c in colonnes if insensible(c)}):
        blocs.append(f"CREATE COLLATION sddm_{choix} (provider = icu, locale = '{CLASSEMENTS[choix]}', deterministic = false);")
    blocs += ["\n".join(_table(t)) for t in tables]
    # Après toutes les tables : deux tables peuvent se référencer l'une l'autre.
    blocs += [_cle_etrangere(t, f) for t in tables for f in t["cles_etrangeres"]]
    blocs += ["\n".join(x) for t in tables
              for x in [_transition(par_nom, t, r) for r in t["transitions"]] + [_verrou(par_nom, t, r) for r in t["verrous"]]
              + [_maximum(t, m) for m in t.get("maximums", [])]]
    return "\n\n".join(blocs + ["COMMIT;"]) + "\n"


# --- base jetable -----------------------------------------------------------
JETON = re.compile(r"""
    (?P<vide>\s+|--[^\n]*)
  | (?P<commentaire>/\*)
  | (?P<chaine>(?<![\w$])[eE]'(?:[^'\\]|\\.|'')*(?:'|\Z) | '[^']*(?:'|\Z) | "[^"]*(?:"|\Z))
  | (?P<dollar>(?<![\w$])\$(?:[^\W\d]\w*)?\$)
  | (?P<autre>[\w$]+|.)
""", re.X | re.S)


def _jetons(script: str) -> Iterator[tuple[str, int]]:
    """Jetons utiles et position de leur fin ; espaces et commentaires sont sautés."""
    i = 0
    while i < len(script):
        m = JETON.match(script, i)
        i = m.end()
        if m["commentaire"]:
            niveau = 1   # les commentaires /* */ s'imbriquent
            while niveau and (n := re.compile(r"/\*|\*/").search(script, i)):
                niveau, i = niveau + (1 if n[0] == "/*" else -1), n.end()
            if niveau:
                i = len(script)
        elif m["dollar"]:
            fin = script.find(m[0], i)
            i = len(script) if fin < 0 else fin + len(m[0])
            yield m[0], i
        elif not m["vide"]:
            yield m[0], i


def decouper(script: str) -> list[str]:
    """Découpe comme psql : `;` ne compte ni dans une chaîne, ni dans un commentaire, ni entre parenthèses."""
    out, debut, parentheses, utile = [], 0, 0, False
    for jeton, fin in _jetons(script):
        if jeton == ";" and parentheses == 0:
            if utile:
                out.append(script[debut:fin].strip())
            debut, utile = fin, False
        else:
            utile = True
            parentheses = max(0, parentheses + {"(": 1, ")": -1}.get(jeton, 0))
    if utile:
        out.append(script[debut:].strip())
    return out


def _premier_mot(instruction: str) -> str:
    return next(_jetons(instruction), ("", 0))[0].upper()


def _erreur(exc: Exception) -> str:
    d = getattr(exc, "diag", None)
    if d is None or not d.message_primary:
        return str(exc).strip()
    return d.message_primary + (f" ({d.message_detail})" if d.message_detail else "")


def _origine(exc: Exception) -> str:
    """Ce que le serveur dit hors de sa phrase : code, table, colonne, contrainte. Lu par `refus.py`."""
    d = getattr(exc, "diag", None)
    if d is None or not d.sqlstate:
        return ""
    champs = (("table", d.table_name), ("colonne", d.column_name), ("contrainte", d.constraint_name))
    return f" [{' ; '.join([d.sqlstate, *(f'{k} {v}' for k, v in champs if v)])}]"


LECTURE = {
    "colonnes": """
        SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod)
               || CASE WHEN a.attcollation <> y.typcollation THEN ' COLLATE ' || l.collname ELSE '' END
               || CASE a.attidentity WHEN 'd' THEN ' BY DEFAULT' ELSE '' END, NOT a.attnotnull, a.attidentity <> '',
               CASE WHEN a.attgenerated <> '' THEN pg_get_expr(g.adbin, g.adrelid) END
        FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
        JOIN pg_type y ON y.oid = a.atttypid LEFT JOIN pg_collation l ON l.oid = a.attcollation
        LEFT JOIN pg_attrdef g ON g.adrelid = a.attrelid AND g.adnum = a.attnum
        WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind IN ('r', 'p')
        ORDER BY c.relname, a.attnum""",
    # Une expression est rendue telle quelle : elle apparaîtra comme un écart. Une clause WHERE, par son empreinte.
    "index": """
        SELECT c.relname, i.indisprimary, i.indisunique,
               ARRAY(SELECT coalesce(a.attname::text, pg_get_indexdef(i.indexrelid, k::int, true))
                     FROM generate_series(1, i.indnkeyatts) AS k
                     LEFT JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = i.indkey[k - 1] AND a.attnum > 0
                     ORDER BY k),
               pg_get_expr(i.indpred, i.indrelid)
        FROM pg_index i JOIN pg_class c ON c.oid = i.indrelid
        WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind IN ('r', 'p')""",
    "contraintes": """
        SELECT c.relname, k.contype::text, k.conname, f.relname, k.confdeltype::text,
               ARRAY(SELECT a.attname::text FROM unnest(k.conkey) WITH ORDINALITY AS x(n, o)
                     JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = x.n ORDER BY x.o),
               ARRAY(SELECT a.attname::text FROM unnest(k.confkey) WITH ORDINALITY AS x(n, o)
                     JOIN pg_attribute a ON a.attrelid = k.confrelid AND a.attnum = x.n ORDER BY x.o)
        FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid LEFT JOIN pg_class f ON f.oid = k.confrelid
        WHERE c.relnamespace = current_schema()::regnamespace AND k.contype IN ('c', 'f')""",
    # Un trigger désactivé ne protège rien : il compte comme absent.
    "triggers": """
        SELECT c.relname, g.tgname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid
        WHERE c.relnamespace = current_schema()::regnamespace AND NOT g.tgisinternal AND g.tgenabled <> 'D'""",
}
ACTIONS = {"a": "interdire", "r": "interdire", "c": "cascade", "n": "annuler", "d": "set default"}


class Base:
    def __init__(self, acces: dict) -> None:
        import psycopg2
        self.acces, self._erreurs = acces, psycopg2.Error
        self.cx = psycopg2.connect(**acces)
        self.cx.autocommit = True   # les transactions sont celles du script

    def executer(self, script: str) -> list[str]:
        """Dans une transaction, un point de reprise par instruction évite que la première erreur masque les autres ;
        la transaction en échec est ensuite annulée, comme le ferait psql."""
        erreurs, echec = [], False
        with self.cx.cursor() as cur:
            for sql in decouper(script):
                mot = _premier_mot(sql)
                dans = self.cx.info.transaction_status != 0
                if mot in ("COMMIT", "END") and dans and echec:
                    sql = "ROLLBACK"
                rate = False
                protege = dans and mot not in ("COMMIT", "END", "ROLLBACK", "ABORT")
                try:
                    if protege:
                        cur.execute("SAVEPOINT sddm_reprise")
                    cur.execute(sql)
                    if protege:
                        cur.execute("RELEASE SAVEPOINT sddm_reprise")
                except self._erreurs as exc:
                    rate = True
                    erreurs.append(f"{_erreur(exc)} [{' '.join(sql.split())[:80]}]")
                    if self.cx.closed:
                        return erreurs
                    if protege:
                        cur.execute("ROLLBACK TO SAVEPOINT sddm_reprise")
                echec = self.cx.info.transaction_status != 0 and (echec or rate)
            if self.cx.info.transaction_status != 0:
                cur.execute("ROLLBACK")
                erreurs.append("transaction jamais validée : COMMIT manquant")
        return erreurs

    def jouer(self, instructions: list[str]) -> tuple[int, str] | None:
        with self.cx.cursor() as cur:
            cur.execute("BEGIN")
            try:
                for i, sql in enumerate(instructions):
                    for partie in decouper(sql):
                        # Une instruction de transaction rendrait l'annulation finale inopérante.
                        if (mot := _premier_mot(partie)) in ("BEGIN", "START", "COMMIT", "END", "ROLLBACK", "ABORT",
                                                             "PREPARE"):
                            return i, f"{mot} interdit dans un cas de test"
                        try:
                            cur.execute(partie)
                        except self._erreurs as exc:
                            return i, _erreur(exc) + _origine(exc)
                        if sans_effet(partie, cur.rowcount):
                            return i, AUCUNE_LIGNE
                return None
            finally:
                if not self.cx.closed:
                    cur.execute("ROLLBACK")

    def interroger(self, preparation: list[str], select: str) -> tuple[list[tuple] | None, str | None]:
        return interroger(self.cx, self._erreurs, preparation, select, debut="BEGIN")

    def lire(self) -> dict:
        with self.cx.cursor() as cur:
            def lignes(quoi: str) -> list[tuple]:
                cur.execute(LECTURE[quoi])
                return cur.fetchall()

            out: dict[str, dict] = {}
            calculs = []
            for table, nom, type_, nullable, auto, expr in lignes("colonnes"):
                t = out.setdefault(table, {"colonnes": {}, "pk": [], "uniques": [], "fks": [], "checks": [],
                                           "index": [], "triggers": []})
                t["colonnes"][nom] = [type_, nullable, auto]
                calculs += [(t["colonnes"], nom, expr)] if expr else []
            for cols, nom, expr in calculs:
                cols[nom][0] += calcul.relire(expr, list(cols))
            for table, primaire, unique, cols, predicat_ in lignes("index"):
                cols = cols + (empreinte(predicat_, list(out[table]["colonnes"])) if predicat_ else [])
                if primaire:
                    out[table]["pk"] = cols
                else:
                    out[table]["uniques" if unique else "index"].append(cols)
            for table, genre, nom, cible, action, cols, cibles in lignes("contraintes"):
                if genre == "c":
                    out[table]["checks"].append(nom)
                else:
                    out[table]["fks"].append([cols, cible, cibles, ACTIONS[action]])
            for table, nom in lignes("triggers"):
                out[table]["triggers"].append(nom)
        for t in out.values():
            for k in ("uniques", "fks", "checks", "index", "triggers"):
                t[k].sort()
        return out

    def fermer(self) -> None:
        self.cx.close()


@contextmanager
def base_jetable() -> Iterator[Base]:
    try:
        import psycopg2
    except ImportError as exc:
        raise BaseIndisponible("pilote psycopg2 absent") from exc

    def acces(c: conteneur.Conteneur, base: str) -> dict:
        return {"host": "127.0.0.1", "port": c.port, "user": "postgres", "password": c.mot_de_passe, "dbname": base,
                "connect_timeout": 5, "client_encoding": "UTF8"}

    # Depuis la version 18, les données sont dans un sous-dossier de /var/lib/postgresql.
    c = conteneur.demarrer(NOM, IMAGE, 5432, "POSTGRES_PASSWORD",
                           lambda c: psycopg2.connect(**acces(c, "postgres")).close(),
                           tmpfs="/var/lib/postgresql:size=512m", commande=("-c", "fsync=off"))
    nom = f"sddm_{secrets.token_hex(8)}"

    def admin(sql: str) -> None:
        cx = psycopg2.connect(**acces(c, "postgres"))
        try:
            cx.autocommit = True
            cx.cursor().execute(sql)
        finally:
            cx.close()

    try:
        admin(f"CREATE DATABASE {citer(nom)}")
    except psycopg2.Error as exc:
        raise BaseIndisponible(f"création de la base de test impossible : {_erreur(exc)}") from exc
    base = None
    try:
        base = Base(acces(c, nom))
        yield base
    finally:
        if base:
            base.fermer()
        admin(f"DROP DATABASE IF EXISTS {citer(nom)} WITH (FORCE)")
