"""Traducteur MySQL (8.0.16 et plus, InnoDB). Contrat : voir base.py.

Choix propres à ce moteur :
- collation utf8mb4_0900_as_cs partout, sauf classement insensible décidé : celle par défaut confond « validé » et « valide » ;
- UUID en BINARY(16), UUID_TO_BIN(…, 1) : compact et croissant. Lecture : BIN_TO_UUID(colonne, 1) ;
- ce que le type ne garantit pas (booléen 0/1, heure sous 24 h, longueur d'un TEXT) devient un CHECK
  technique « ct_ », que `lire` rattache au type de la colonne ;
- une cascade ne déclenche pas les triggers de la table fille : un trigger « tr_<table>_cascade » sur la table
  mère contrôle les verrous des lignes qui seraient emportées. `noms_triggers` ne reçoit qu'une table et ne
  peut pas l'annoncer : `lire` recalcule s'il est nécessaire et ne signale que l'absent ou le superflu ;
- pas d'index filtré : une unicité sous condition porte sur « CASE WHEN condition THEN colonne END », vide hors condition,
  et plusieurs vides coexistent ;
- les triggers lisent les lignes liées avec FOR SHARE : une validation en cours dans une autre transaction
  est attendue, pas ignorée.
"""
from __future__ import annotations

import hashlib
import re
import secrets
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from moteur import calcul
from moteur.dialectes.base import AUCUNE_LIGNE, couvert_par_une_unicite, empreinte, expression_reguliere, flottant, insensible, instant, sans_effet
from moteur.dialectes import conteneur
from moteur.dialectes.base import BaseIndisponible, condition, obligation, presence
from moteur.dialectes.interrogation import interroger

NOM = "mysql"
LIBELLE = "MySQL"
IMAGE = "mysql:8.4"

COLLATION = "utf8mb4_0900_as_cs"
CLASSEMENTS = {"insensible_casse": "utf8mb4_0900_as_ci", "insensible_casse_accents": "utf8mb4_0900_ai_ci"}
TEXTE = {"type": {"base": "texte"}}     # colonne dont on ne sait rien de plus
ACTIONS = {"interdire": "RESTRICT", "cascade": "CASCADE", "annuler": "SET NULL"}
MODE = ("ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,"
        "NO_ENGINE_SUBSTITUTION")
MAX_NOM = 64
MAX_CLE = 3072          # octets d'une clé d'index InnoDB
MAX_VARCHAR = 768       # au-delà, une colonne utf8mb4 ne tient plus dans un index : TEXT
MAX_MESSAGE = 128       # MESSAGE_TEXT
SIMPLES = {"entier": "int", "grand_entier": "bigint", "booleen": "tinyint(1)", "date": "date",
           "date_heure": "datetime(6)", "heure": "time(6)", "uuid": "binary(16)",
           # TIMESTAMP suivrait le fuseau de la session et s'arrête en 2038 : l'instant s'écrit en UTC.
           "flottant": "double", "json": "json", "date_heure_fuseau": "datetime(6)"}


# --- noms et valeurs -----------------------------------------------------
def nom_physique(nom: str) -> str:
    if len(nom) <= MAX_NOM:
        return nom
    return f"{nom[:MAX_NOM - 9]}_{hashlib.sha256(nom.encode()).hexdigest()[:8]}"


def citer(nom: str) -> str:
    return "`" + nom_physique(nom).replace("`", "``") + "`"


def _texte(v: str) -> str:
    return "'" + v.replace("\\", "\\\\").replace("'", "''") + "'"


def litteral(valeur, base: str) -> str:
    if valeur is None:
        return "NULL"
    if base == "booleen":
        v = {"true": True, "vrai": True, "1": True, "false": False, "faux": False, "0": False}.get(str(valeur).lower())
        return _texte(str(valeur)) if v is None else str(v).upper()
    if base in ("entier", "grand_entier", "decimal"):
        try:
            d = Decimal(str(int(valeur) if isinstance(valeur, bool) else valeur))
            if d.is_finite():
                return format(d, "f")   # jamais d'exposant : ce serait un DOUBLE, donc inexact
        except InvalidOperation:
            pass
    if base == "flottant":
        return flottant(valeur)
    if base == "date_heure_fuseau":
        return _texte(instant(valeur).astimezone(timezone.utc).replace(tzinfo=None).isoformat(" "))
    if base == "uuid":
        return f"UUID_TO_BIN({_texte(str(valeur))}, 1)"
    if base == "binaire":
        return "X'" + (valeur if isinstance(valeur, bytes) else str(valeur).encode()).hex() + "'"
    if base == "date_heure":
        try:    # MySQL refuse le « Z » : tout instant avec fuseau est ramené en UTC
            d = datetime.fromisoformat(str(valeur))
            valeur = (d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d).isoformat(" ")
        except ValueError:
            pass
    return _texte(str(valeur))


# --- types ---------------------------------------------------------------
def _physique(c: dict) -> str:
    t = c["type"]
    base, n = t["base"], t["longueur"] and int(t["longueur"])
    if base == "decimal":
        return f"decimal({int(t['precision'] or 18)},{int(t['echelle'] or 0)})"
    if base not in ("texte", "binaire"):
        return SIMPLES[base]
    genre, court, limite, octets = (("text", "varchar", MAX_VARCHAR, 4) if base == "texte"
                                    else ("blob", "varbinary", MAX_CLE, 1))
    if n and n <= limite:
        return f"{court}({n})"
    taille = n * octets if n else 2 ** 32
    return ("" if taille < 2 ** 16 else "medium" if taille < 2 ** 24 else "long") + genre


def _controle(c: dict) -> str | None:
    """CHECK qui complète le type, écrit exactement comme le catalogue le rend."""
    q, base, n = citer(c["nom"]), c["type"]["base"], c["type"]["longueur"]
    if base == "booleen":
        return f"({q} in (0,1))"
    if base == "heure":     # TIME accepte sinon de -838 h à 838 h
        return f"(({q} >= TIME'00:00:00') and ({q} < TIME'24:00:00'))"
    if n and _physique(c).endswith(("text", "blob")):
        return f"({'char_length' if base == 'texte' else 'length'}({q}) <= {int(n)})"
    return None


type_affiche = _physique


def _classement(c: dict) -> str:
    return f" COLLATE {CLASSEMENTS[c['type']['classement']]}" if insensible(c) else ""


def _exact(expr: str, c: dict) -> str:
    """Valeur comparée à la lettre près, même si le classement de la colonne confond majuscules ou accents."""
    return f"{expr} COLLATE {COLLATION}" if insensible(c) else expr


def type_catalogue(colonne: dict) -> str:
    k = _controle(colonne)
    return _physique(colonne) + _classement(colonne) + (f" CHECK {k}" if k else "")


def _octets(c: dict) -> int:
    """Place d'une colonne dans une clé d'index ; un TEXT ou un BLOB n'y tient jamais entier."""
    p = _physique(c)
    if p.endswith(("text", "blob")):
        return MAX_CLE + 1
    n = re.fullmatch(r"(varchar|varbinary)\((\d+)\)", p)
    return int(n[2]) * (4 if n[1] == "varchar" else 1) if n else 32


# Un vrai UUID version 4, rangé comme UUID_TO_BIN(…, 1) : il se lit, comme la clé, par BIN_TO_UUID(…, 1).
UUID_ALEATOIRE = ("UNHEX(CONCAT('4', RIGHT(HEX(RANDOM_BYTES(2)), 3), HEX(RANDOM_BYTES(6)), HEX(8 + (ORD(RANDOM_BYTES(1)) & 3)), "
                  "RIGHT(HEX(RANDOM_BYTES(2)), 3), HEX(RANDOM_BYTES(6))))")


# --- tables --------------------------------------------------------------
def _colonne(c: dict) -> str:
    genere = [f"GENERATED ALWAYS AS ({calcul.sql(c, citer, lambda p: f'DECIMAL({p},0)')}) STORED"] if c.get("calcul") else []
    out = [citer(c["nom"]), _physique(c).upper() + _classement(c), *genere, "NULL" if c["nullable"] else "NOT NULL"]
    if c["auto"]:
        out.append("AUTO_INCREMENT")
    elif c["defaut"]:
        if "fonction" in c["defaut"]:
            out.append({"uuid": "DEFAULT (UUID_TO_BIN(UUID(), 1))", "uuid_aleatoire": f"DEFAULT ({UUID_ALEATOIRE})",
                        "maintenant": "DEFAULT (UTC_TIMESTAMP(6))",
                        "aujourd_hui": "DEFAULT (CURRENT_DATE)"}[c["defaut"]["fonction"]])
        else:
            v = litteral(c["defaut"]["valeur"], c["type"]["base"])
            # TEXT, BLOB et appel de fonction : seulement sous forme d'expression
            expression = c["type"]["base"] == "uuid" or _physique(c).endswith(("text", "blob"))
            out.append(f"DEFAULT ({v})" if expression else f"DEFAULT {v}")
    if c["commentaire"]:
        out.append(f"COMMENT {_texte(c['commentaire'][:1024])}")
    return " ".join(out)


def _cle(t: dict, noms: list[str], unique: bool, si: str | None = None) -> str:
    """Colonnes d'un index. Trop long : empreinte SHA2 pour une unicité (exacte), préfixe pour un index simple."""
    cols = {c["nom"]: c for c in t["colonnes"]}
    tailles = {n: _octets(cols[n]) for n in noms}
    parties = {n: citer(n) for n in noms}
    longs = [n for n in sorted(noms, key=lambda n: -tailles[n]) if tailles[n] > 256]
    if unique:
        for n in longs:
            if sum(tailles.values()) <= MAX_CLE:
                break
            if insensible(cols[n]):
                raise ValueError(f"{t['nom']}.{n} : trop long pour une unicité insensible à la casse dans MySQL, réduis la longueur")
            tailles[n], parties[n] = 256, f"(SHA2({citer(n)}, 256))"
    elif sum(tailles.values()) > MAX_CLE:
        part = (MAX_CLE - sum(v for n, v in tailles.items() if n not in longs)) // len(longs)
        for n in longs:
            if tailles[n] > part:
                parties[n] = f"{citer(n)}({part // (4 if cols[n]['type']['base'] == 'texte' else 1)})"
    return ", ".join(f"(CASE WHEN {si} THEN {parties[n]} END)" if si else parties[n] for n in noms)


def index_utiles(t: dict) -> list[dict]:
    """Une clé UNIQUE sert déjà d'index à la clé étrangère, même quand elle admet plusieurs NULL."""
    return [i for i in t["index"] if not couvert_par_une_unicite(t, i)]


def _quand(t: dict, c: dict, prefixe: str = "") -> str:
    """Condition du schéma neutre, sur la ligne courante ou sur celle de `prefixe`."""
    q = prefixe + citer(c["colonne"])
    return condition(c, q, lambda v: _dans(q, v, next(x for x in t["colonnes"] if x["nom"] == c["colonne"])))


def predicat(t: dict, u: dict) -> str:
    return _quand(t, u["condition"])


def _expression(t: dict, e: dict) -> str:
    if e["type"] == "condition":
        return obligation(e, _quand(t, e["si"]), citer)
    if e["type"] == "presence":
        return presence(e, citer)
    if e["type"] == "format":       # c : casse exacte ; n : « . » vaut aussi un saut de ligne ; \\z : vraie fin du texte
        return " OR ".join(f"REGEXP_LIKE({citer(e['colonne'])}, {_texte('^(?:' + expression_reguliere(m) + ')' + chr(92) + 'z')}, 'cn')"
                           for m in e["modeles"])
    if e["type"] == "exclut":
        return " AND ".join(f"LOCATE({_texte(x.lower())}, LOWER({citer(e['colonne'])})) = 0" for x in e["textes"])
    if e["type"] == "comparaison":
        return f"{citer(e['gauche'])} {e['operateur']} {citer(e['droite'])}"
    q = citer(e["colonne"])
    if e["type"] == "valeurs":
        return _dans(q, e["valeurs"], next(c for c in t["colonnes"] if c["nom"] == e["colonne"]))
    bornes, base = [], next(c["type"]["base"] for c in t["colonnes"] if c["nom"] == e["colonne"])

    def borne(v) -> str:
        return litteral(v, base if isinstance(v, str) else "decimal")
    if e["min"] is not None:
        bornes.append(f"{q} {'>' if e['min_exclu'] else '>='} {borne(e['min'])}")
    if e["max"] is not None:
        bornes.append(f"{q} {'<' if e['max_exclu'] else '<='} {borne(e['max'])}")
    return " AND ".join(bornes) or "TRUE"


def _table(t: dict) -> str:
    lignes = [_colonne(c) for c in t["colonnes"]]
    lignes.append(f"PRIMARY KEY ({', '.join(map(citer, t['cle_primaire']['colonnes']))})")
    lignes += [f"UNIQUE KEY {citer(u['nom'])} ({_cle(t, u['colonnes'], True, predicat(t, u) if u.get('condition') else None)})" for u in t["uniques"]]
    lignes += [f"KEY {citer(i['nom'])} ({_cle(t, i['colonnes'], False)})" for i in index_utiles(t)]
    lignes += [f"CONSTRAINT {citer(k['nom'])} CHECK ({_expression(t, k['expression'])})" for k in t["checks"]]
    lignes += [f"CONSTRAINT {citer('ct_' + t['nom'] + '__' + c['nom'])} CHECK {_controle(c)}"
               for c in t["colonnes"] if _controle(c)]
    return (f"CREATE TABLE {citer(t['nom'])} (\n    " + ",\n    ".join(lignes)
            + f"\n) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE {COLLATION}"
            + f" COMMENT={_texte(t['commentaire'][:2048])};")


def _cle_etrangere(t: dict, f: dict) -> str:
    return (f"ALTER TABLE {citer(t['nom'])} ADD CONSTRAINT {citer(f['nom'])} "
            f"FOREIGN KEY ({', '.join(map(citer, f['colonnes']))}) "
            f"REFERENCES {citer(f['table'])} ({', '.join(map(citer, f['colonnes_cibles']))}) "
            f"ON DELETE {ACTIONS[f['suppression']]};")


# --- triggers ------------------------------------------------------------
def _refus(si: str, table: str, regle: str, justifie: list[str]) -> str:
    fin = ", ".join(justifie)
    fin = f" ({fin if len(fin) <= 40 else fin[:39] + '…'})" if fin else ""
    debut = f"{table} : {regle}"
    if len(debut) + len(fin) > MAX_MESSAGE:
        debut = debut[:MAX_MESSAGE - len(fin) - 1] + "…"
    return (f"    IF {si} THEN\n"
            f"        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = {_texte(debut + fin)};\n    END IF;")


def _dans(expr: str, valeurs: list[str], c: dict) -> str:
    return f"{_exact(expr, c)} IN ({', '.join(litteral(v, c['type']['base']) for v in valeurs)})"


def _triggers(t: dict, colonnes: dict[tuple[str, str], dict]) -> list[tuple[str, str, str]]:
    """(nom, événement, corps) ; un trigger par événement, MySQL n'en accepte pas plusieurs."""
    out = []

    def existe(table: str, liens: list, versions: tuple[str, ...], colonne: str, valeurs: list[str]) -> str:
        lien = " OR ".join("(" + " AND ".join(f"lie.{citer(b)} = {v}.{citer(a)}" for a, b in liens) + ")"
                           for v in versions)
        return (f"EXISTS (SELECT 1 FROM {citer(table)} AS lie WHERE ({lien}) AND "
                f"{_dans(f'lie.{citer(colonne)}', valeurs, colonnes.get((table, colonne), TEXTE))} FOR SHARE)")

    for r in t["transitions"]:
        c = colonnes.get((t["nom"], r["colonne"]), TEXTE)
        base, ancien, neuf = c["type"]["base"], *(_exact(f"{x}.{citer(r['colonne'])}", c) for x in ("OLD", "NEW"))
        out.append((f"{r['nom']}_ins", "INSERT", _refus(
            "(" + _dans(f"NEW.{citer(r['colonne'])}", r["initiales"], c) + ") IS NOT TRUE", t["nom"],
            f"valeur initiale de {r['colonne']} interdite", r["justifie_par"])))
        permis = " OR ".join(f"({ancien} = {litteral(a, base)} AND {neuf} = {litteral(b, base)})"
                             for a, b in r["transitions"]) or "FALSE"
        corps = [_refus(f"NOT ({neuf} <=> {ancien}) AND ({permis}) IS NOT TRUE", t["nom"],
                        f"changement de {r['colonne']} interdit", r["justifie_par"])]
        for i in r["interdit_si"]:
            corps.append(_refus(
                f"NOT ({neuf} <=> {ancien}) AND {neuf} = {litteral(i['vers'], base)} AND "
                + existe(i["table"], i["liens"], ("NEW",), i["colonne"], i["valeurs"]),
                t["nom"], f"passage à « {i['vers']} » interdit par {i['table']}", r["justifie_par"]))
        out.append((f"{r['nom']}_upd", "UPDATE", "\n".join(corps)))

    for v in t["verrous"]:
        k = v["condition"]
        if k["liens"]:
            def verrou(*versions: str) -> str:
                return existe(k["table"], k["liens"], versions, k["colonne"], k["valeurs"])
            motif = f"par {k['table']}"
            out.append((f"{v['nom']}_ins", "INSERT", _refus(
                verrou("NEW"), t["nom"], f"ajout verrouillé {motif}", v["justifie_par"])))
        else:
            def verrou(*versions: str) -> str:
                return _dans(f"OLD.{citer(k['colonne'])}", k["valeurs"], colonnes.get((k["table"], k["colonne"]), TEXTE))
            motif = f"par {k['colonne']}"
        # Octet par octet pour un texte : la collation ignore certains caractères
        egal = [f"CAST(NEW.{q} AS BINARY) <=> CAST(OLD.{q} AS BINARY)" if c["type"]["base"] == "texte"
                else f"NEW.{q} <=> OLD.{q}"
                for c in t["colonnes"] if c["nom"] not in v["colonnes_libres"] for q in [citer(c["nom"])]]
        if egal:
            out.append((f"{v['nom']}_upd", "UPDATE", _refus(
                "NOT (" + "\n        AND ".join(egal) + f")\n        AND {verrou('OLD', 'NEW')}", t["nom"],
                f"modification verrouillée {motif}", v["justifie_par"])))
        out.append((f"{v['nom']}_del", "DELETE", _refus(
            verrou("OLD"), t["nom"], f"suppression verrouillée {motif}", v["justifie_par"])))

    for m in t.get("maximums", []):
        q, si = citer(m["colonne"]), m.get("condition")
        compte, ancienne, neuve = (f" AND {_quand(t, si, p)}" if si else "" for p in ("x.", "OLD.", "NEW."))
        for suffixe, evenement in (("_ins", "INSERT"), ("_upd", "UPDATE")):
            ajoute = f"NEW.{q} IS NOT NULL{neuve}" + (
                f" AND (OLD.{q} = NEW.{q}{ancienne}) IS NOT TRUE" if evenement == "UPDATE" else "")
            # Après coup, et FOR SHARE : le compte attend une ligne ajoutée au même moment par une autre transaction, et
            # voit celles validées depuis le début de celle-ci. Verrouiller la ligne liée est impossible : MySQL refuse de
            # l'écrire si l'instruction en cours la lit (erreur 1442).
            out.append((m["nom"] + suffixe, f"AFTER {evenement}",
                        f"    DECLARE n INT;\n    IF {ajoute} THEN\n"
                        f"        SELECT COUNT(*) INTO n FROM {citer(t['nom'])} AS x WHERE x.{q} = NEW.{q}{compte} FOR SHARE;\n    END IF;\n"
                        + _refus(f"n > {int(m['max'])}", t["nom"], f"au plus {m['max']} lignes par {m['colonne']}", m["justifie_par"])))
    return out


def noms_triggers(table: dict) -> list[str]:
    return [n for n, _, _ in _triggers(table, {})]


def _verifier_controles(mpd: dict) -> None:
    """Erreur 3823, dite en clair : MySQL refuse un contrôle sur un lien qu'il devrait vider lui-même."""
    for t in mpd["tables"]:
        vides = {c: f for f in t["cles_etrangeres"] if f["suppression"] == "annuler" for c in f["colonnes"]}
        for k in t["checks"]:
            e = k["expression"]
            for c in [*e.get("colonnes", []), *e.get("obligatoires", []), *e.get("vides", [])]:
                if c in vides:
                    raise ValueError(f"{t['nom']}.{c} : MySQL ne sait pas vider ce lien à la suppression de {vides[c]['table']}, car le "
                                     f"contrôle {k['nom']} en dépend. Choisis « interdire »")


def _nom_garde(table: str) -> str:
    return nom_physique(f"tr_{nom_physique(table)}_cascade")


def _gardes(cascades: list[tuple], verrous: dict[str, list]) -> tuple[dict[str, list], set[str]]:
    """Verrous que la suppression d'une ligne mère contournerait par cascade.

    cascades : (fille, colonnes, mère, colonnes cibles) ; verrous : {table: [colonnes lues par le verrou]}.
    Rend {mère: [(chemin de cascades, rang du verrou)]} et les mères dont les cascades bouclent.
    Un verrou lu par la clé étrangère même de la cascade est écarté : la mère, elle, est supprimable.
    """
    out, boucles = defaultdict(list), set()

    def suivre(mere: str, chemin: list[tuple], vues: set[str]) -> None:
        for fk in cascades:
            if fk[2] != (chemin[-1][0] if chemin else mere):
                continue
            for i, cols in enumerate(verrous.get(fk[0], [])):
                if set(cols) != set(fk[1]):
                    out[mere].append((chemin + [fk], i))
            if fk[0] in vues:
                boucles.add(mere)
            else:
                suivre(mere, chemin + [fk], vues | {fk[0]})

    for mere in sorted({fk[2] for fk in cascades}):
        suivre(mere, [], {mere})
    return dict(out), boucles


def _verifier_annuler(mpd: dict) -> None:
    """Vider un lien ne déclenche pas les triggers de la table fille : son verrou serait contourné."""
    for t in mpd["tables"]:
        for f in t["cles_etrangeres"]:
            for v in t["verrous"] if f["suppression"] == "annuler" else []:
                par_le_parent = {a for a, _ in v["condition"]["liens"]} == set(f["colonnes"])
                if not par_le_parent and not set(f["colonnes"]) <= set(v["colonnes_libres"]):
                    raise ValueError(f"{t['nom']} : supprimer {f['table']} viderait le lien d'une ligne verrouillée ; MySQL ne "
                                     "déclenche pas les triggers dans ce cas, le verrou serait contourné. Choisis « interdire »")


def _triggers_cascade(mpd: dict, colonnes: dict) -> list[tuple[str, str, str, str]]:
    tables = {t["nom"]: t for t in mpd["tables"]}
    cascades = [(t["nom"], f["colonnes"], f["table"], f["colonnes_cibles"])
                for t in mpd["tables"] for f in t["cles_etrangeres"] if f["suppression"] == "cascade"]
    verrous = {t["nom"]: [[a for a, _ in v["condition"]["liens"]] or [v["condition"]["colonne"]]
                          for v in t["verrous"]] for t in mpd["tables"]}
    gardes, boucles = _gardes(cascades, verrous)
    out = []
    for mere, trouves in gardes.items():
        if mere in boucles:
            raise ValueError(f"{mere} : cascades en boucle vers une table verrouillée ; MySQL ne déclenche pas les "
                             "triggers en cascade, le verrou serait contourné. Choisis « interdire »")
        corps = []
        for chemin, i in trouves:
            fille = chemin[-1][0]
            v = tables[fille]["verrous"][i]
            k = v["condition"]
            de, ou = "", ""
            for n, (enfant, cols, _, cibles) in enumerate(chemin, 1):
                lien = " AND ".join(f"c{n}.{citer(a)} = {f'c{n - 1}' if n > 1 else 'OLD'}.{citer(b)}"
                                    for a, b in zip(cols, cibles))
                if n == 1:
                    de, ou = f"{citer(enfant)} AS c1", lien
                else:
                    de += f" JOIN {citer(enfant)} AS c{n} ON {lien}"
            source = f"c{len(chemin)}"
            if k["liens"]:
                de += f" JOIN {citer(k['table'])} AS lie ON " + " AND ".join(
                    f"lie.{citer(b)} = {source}.{citer(a)}" for a, b in k["liens"])
                # La ligne liée est elle-même supprimée par ce chemin : elle ne verrouille plus rien
                for n, etape in enumerate([mere] + [c[0] for c in chemin[:-1]]):
                    if etape == k["table"]:
                        ou += " AND NOT (" + " AND ".join(
                            f"lie.{citer(b)} <=> {f'c{n}' if n else 'OLD'}.{citer(b)}" for _, b in k["liens"]) + ")"
                source = "lie"
            cond = _dans(f"{source}.{citer(k['colonne'])}", k["valeurs"],
                         colonnes.get((k["table"], k["colonne"]), TEXTE))
            corps.append(_refus(f"EXISTS (SELECT 1 FROM {de}\n        WHERE {ou} AND {cond} FOR SHARE)", mere,
                                f"suppression interdite, {fille} est verrouillée", v["justifie_par"]))
        out.append((_nom_garde(mere), "DELETE", mere, "\n".join(corps)))
    return out


# --- script --------------------------------------------------------------
def generer(mpd: dict) -> str:
    colonnes = {(t["nom"], c["nom"]): c for t in mpd["tables"] for c in t["colonnes"]}
    _verifier_annuler(mpd), _verifier_controles(mpd)
    out = ["-- Script MySQL 8.0.16 et plus, à jouer dans une base vide : mysql ma_base < script.sql",
           "-- UUID : lire avec BIN_TO_UUID(colonne, 1), écrire avec UUID_TO_BIN('…', 1).",
           f"SET NAMES utf8mb4 COLLATE {COLLATION};", f"SET SESSION sql_mode = '{MODE}';", "", "-- Tables"]
    out += [_table(t) + "\n" for t in mpd["tables"]]
    out.append("-- Clés étrangères")
    out += [_cle_etrangere(t, f) for t in mpd["tables"] for f in t["cles_etrangeres"]]
    triggers = [(n, e, t["nom"], c) for t in mpd["tables"] for n, e, c in _triggers(t, colonnes)]
    triggers += _triggers_cascade(mpd, colonnes)
    if triggers:
        out += ["", "-- Règles", "DELIMITER $$"]
        out += [f"CREATE TRIGGER {citer(n)} {e if e.startswith('AFTER') else f'BEFORE {e}'} ON {citer(t)} FOR EACH ROW\nBEGIN\n{corps}\nEND$$\n"
                for n, e, t, corps in triggers]
        out.append("DELIMITER ;")
    return "\n".join(out) + "\n"


# --- base jetable --------------------------------------------------------
_JETON = re.compile(r"""(?P<commentaire>--(?=\s|\Z)[^\n]*|\#[^\n]*|/\*(?![!+]).*?(?:\*/|\Z))"""
                    r"""|'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`[^`]*`""", re.S)
_DELIMITER = re.compile(r"[ \t]*delimiter[ \t]+(\S+)[^\n]*", re.I)


def decouper(script: str) -> list[str]:
    """Découpe comme le client mysql : DELIMITER, commentaires, chaînes et noms cités."""
    out, tampon, delim, i = [], "", ";", 0
    while i < len(script):
        vide = not tampon.strip()
        if vide and (i == 0 or script[i - 1] == "\n") and (m := _DELIMITER.match(script, i)):
            delim, tampon, i = m[1], "", m.end()
        elif script.startswith(delim, i):
            if not vide:
                out.append(tampon.strip())
            tampon, i = "", i + len(delim)
        elif m := _JETON.match(script, i):
            tampon += " " if m["commentaire"] else m[0]
            i = m.end()
        else:
            tampon, i = tampon + script[i], i + 1
    return out + ([tampon.strip()] if tampon.strip() else [])


def table_lue(nom: str) -> str:
    """Erreur 1093 : MySQL interdit de lire, en sous-requête, la table qu'on écrit. Passe par une table dérivée."""
    return f"(SELECT * FROM {citer(nom)}) AS {citer(nom)}"


ENTETE_TESTS, DEBUT_CAS, FIN_CAS = f"SET NAMES utf8mb4 COLLATE {COLLATION};", "START TRANSACTION;", "ROLLBACK;"


class Base:
    def __init__(self, cnx, pymysql) -> None:
        self._cnx, self._erreur = cnx, pymysql.err.MySQLError

    def _jouer(self, sql: str) -> str | None:
        try:
            with self._cnx.cursor() as cur:
                cur.execute(sql)
                return AUCUNE_LIGNE if sans_effet(sql, cur.rowcount) else None
        except self._erreur as exc:
            code = exc.args[0] if exc.args else 0
            # Connexion perdue ou verrou expiré : ce n'est pas un refus de la base, ne pas le confondre
            if not isinstance(code, int) or code == 0 or 2000 <= code < 3000 or code in (1205, 1213):
                raise
            return f"{code} : {exc.args[1]}"

    def executer(self, script: str) -> list[str]:
        """S'arrête à la première erreur, comme le client."""
        for sql in decouper(script):
            if (e := self._jouer(sql)) and e != AUCUNE_LIGNE:      # un UPDATE sans ligne n'est pas une erreur pour le client
                return [f"{e} [{sql.splitlines()[0][:100]}]"]
        return []

    def jouer(self, instructions: list[str]) -> tuple[int, str] | None:
        self._cnx.begin()
        try:
            for i, sql in enumerate(instructions):
                if e := self._jouer(sql.strip().rstrip(";")):
                    return i, e
            return None
        finally:
            self._cnx.rollback()

    def interroger(self, preparation: list[str], select: str) -> tuple[list[tuple] | None, str | None]:
        return interroger(self._cnx, self._erreur, preparation, select, debut="BEGIN")

    def _lignes(self, sql: str) -> list[tuple]:
        with self._cnx.cursor() as cur:
            cur.execute(sql)
            return list(cur.fetchall())

    def lire(self) -> dict:
        out = {t: {"colonnes": {}, "pk": [], "uniques": [], "fks": [], "checks": [], "index": [], "triggers": []}
               for t, in self._lignes("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() "
                                      "AND TABLE_TYPE = 'BASE TABLE' ORDER BY TABLE_NAME")}
        calculs = []
        for t, c, type_, nul, extra, coll, expr in self._lignes(
                "SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, EXTRA, COLLATION_NAME, GENERATION_EXPRESSION "
                "FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, ORDINAL_POSITION"):
            if t in out:
                type_ = type_ if isinstance(type_, str) else type_.decode()
                type_ += f" COLLATE {coll}" if coll not in (None, COLLATION) else ""
                out[t]["colonnes"][c] = [type_, nul == "YES", "auto_increment" in extra.lower()]
                calculs += [(t, c, expr)] if expr else []
        for t, c, expr in calculs:
            out[t]["colonnes"][c][0] += calcul.relire(expr, list(out[t]["colonnes"]))

        for t, nom, clause, actif in self._lignes(
                "SELECT t.TABLE_NAME, t.CONSTRAINT_NAME, c.CHECK_CLAUSE, t.ENFORCED FROM information_schema.TABLE_CONSTRAINTS t "
                "JOIN information_schema.CHECK_CONSTRAINTS c ON c.CONSTRAINT_SCHEMA = t.CONSTRAINT_SCHEMA "
                "AND c.CONSTRAINT_NAME = t.CONSTRAINT_NAME "
                "WHERE t.TABLE_SCHEMA = DATABASE() AND t.CONSTRAINT_TYPE = 'CHECK' ORDER BY 1, 2"):
            clause = clause.replace("\\'", "'")
            etat = "" if actif == "YES" else " NOT ENFORCED"
            col = next((c for c in out[t]["colonnes"] if citer(c) in clause), None)
            if nom.startswith("ct_") and col:
                out[t]["colonnes"][col][0] += f" CHECK {clause}{etat}"
            else:
                out[t]["checks"].append(nom + etat)

        fks: dict[tuple[str, str], list] = {}
        for t, nom, c, cible, cc, regle in self._lignes(
                "SELECT k.TABLE_NAME, k.CONSTRAINT_NAME, k.COLUMN_NAME, k.REFERENCED_TABLE_NAME, k.REFERENCED_COLUMN_NAME, "
                "r.DELETE_RULE FROM information_schema.KEY_COLUMN_USAGE k "
                "JOIN information_schema.REFERENTIAL_CONSTRAINTS r ON r.CONSTRAINT_SCHEMA = k.CONSTRAINT_SCHEMA "
                "AND r.CONSTRAINT_NAME = k.CONSTRAINT_NAME AND r.TABLE_NAME = k.TABLE_NAME "
                "WHERE k.TABLE_SCHEMA = DATABASE() AND k.REFERENCED_TABLE_NAME IS NOT NULL "
                "ORDER BY k.TABLE_NAME, k.CONSTRAINT_NAME, k.ORDINAL_POSITION"):
            action = {"CASCADE": "cascade", "RESTRICT": "interdire", "NO ACTION": "interdire", "SET NULL": "annuler"}.get(regle, regle)
            f = fks.setdefault((t, nom), [[], cible, [], action])
            f[0].append(c)
            f[2].append(cc)
        for (t, _), f in fks.items():
            out[t]["fks"].append(f)

        index: dict[tuple[str, str, int], list[str]] = {}
        conditions: dict[tuple[str, str], list[str]] = {}
        for t, nom, libre, c, prefixe, expr in self._lignes(
                "SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, COLUMN_NAME, SUB_PART, EXPRESSION FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX"):
            if c is None:   # seule l'empreinte d'une colonne trop longue vaut la colonne elle-même
                expr = re.sub(r"_utf8mb4(?=\\?')", "", expr).replace("\\'", "'")
                sous = re.fullmatch(r"\(?case when (.*) then (.*?) end\)?", expr, re.S)
                si, expr = sous.groups() if sous else (None, expr)
                m = re.fullmatch(r"sha2\(`((?:[^`]|``)+)`,256\)" + (r"|`((?:[^`]|``)+)`" if si else ""), expr)
                c = next(x for x in m.groups() if x).replace("``", "`") if m else expr
                if si:
                    conditions.setdefault((t, nom), empreinte(si, list(out[t]["colonnes"])))
            elif prefixe and not libre:     # une unicité sur un préfixe est plus stricte que voulu
                c = f"{c}({prefixe})"
            index.setdefault((t, nom, libre), []).append(c)
        for (t, nom, libre), cols in index.items():
            cols = cols + conditions.get((t, nom), [])
            if nom == "PRIMARY":
                out[t]["pk"] = cols
            elif not libre:
                out[t]["uniques"].append(cols)
            # Index créé par InnoDB : il porte le nom de la clé étrangère et ses colonnes
            elif (t, nom) not in fks or fks[t, nom][0] != cols:
                out[t]["index"].append(cols)

        verrous = defaultdict(list)
        for t, nom, evenement, corps in self._lignes(
                "SELECT EVENT_OBJECT_TABLE, TRIGGER_NAME, EVENT_MANIPULATION, ACTION_STATEMENT FROM information_schema.TRIGGERS "
                "WHERE TRIGGER_SCHEMA = DATABASE() ORDER BY 1, 2"):
            out[t]["triggers"].append(nom)
            if evenement == "DELETE" and nom != _nom_garde(t):
                verrous[t].append({c.replace("``", "`") for c in re.findall(r"OLD\.`((?:[^`]|``)+)`", corps)})
        gardes, _ = _gardes([(t, f[0], f[1], f[2]) for (t, _), f in fks.items() if f[3] == "cascade"], verrous)
        for mere in gardes:
            noms = out[mere]["triggers"]
            if _nom_garde(mere) in noms:
                noms.remove(_nom_garde(mere))
            else:
                noms.append(f"{_nom_garde(mere)} (absent)")

        for t in out.values():
            for k in ("uniques", "fks", "checks", "index", "triggers"):
                t[k].sort()
        return out


@contextmanager
def base_jetable() -> Iterator[Base]:
    try:
        import pymysql
    except ImportError as exc:
        raise BaseIndisponible("il manque le paquet Python pymysql : python -m pip install pymysql cryptography") from exc

    def ouvrir(c: conteneur.Conteneur, base: str | None = None):
        # TCP : le serveur temporaire de l'initialisation n'écoute que sur son socket
        return pymysql.connect(host="127.0.0.1", port=c.port, user="root", password=c.mot_de_passe, database=base,
                               charset="utf8mb4", autocommit=True,
                               client_flag=pymysql.constants.CLIENT.FOUND_ROWS, connect_timeout=5, read_timeout=60)

    c = conteneur.demarrer(NOM, IMAGE, 3306, "MYSQL_ROOT_PASSWORD", lambda c: ouvrir(c).close(),
                           tmpfs="/var/lib/mysql",
                           commande=("--skip-log-bin", "--innodb-buffer-pool-size=64M", "--performance-schema=OFF"))
    nom = f"sddm_{secrets.token_hex(6)}"

    def admin(sql: str) -> None:
        with ouvrir(c) as cnx, cnx.cursor() as cur:
            cur.execute(sql)

    admin(f"CREATE DATABASE {nom} CHARACTER SET utf8mb4 COLLATE {COLLATION}")
    try:
        with ouvrir(c, nom) as cnx:
            yield Base(cnx, pymysql)
    finally:
        admin(f"DROP DATABASE IF EXISTS {nom}")
