"""Traducteur Oracle Database, 19c et plus. Contrat : voir base.py.

Choix propres à Oracle :
- booléen : NUMBER(1) contrôlé ; heure : INTERVAL contrôlé entre 0 et 24 h, car Oracle n'a pas de type TIME.
  Ces contrôles s'appellent DOM_<table>_<colonne>. `lire` les rend dans le type, pas dans les checks.
- une chaîne vide est NULL ; une colonne DATE garde aussi une heure.
- VARCHAR2(n CHAR) reste limité à 4000 octets quand MAX_STRING_SIZE vaut STANDARD.
- un classement insensible passe par NLSSORT dans un index unique : COLLATE sur une colonne exige
  MAX_STRING_SIZE=EXTENDED, rarement activé.
- pas de verrou de lecture partagé : un trigger prend FOR UPDATE sur les lignes liées avant de les compter. Deux
  transactions qui touchent les lignes d'un même parent passent donc l'une après l'autre.
- SYS_GUID() est unique, mais son ordre dans le temps n'est pas garanti.
"""
from __future__ import annotations

import re
import secrets
import sys
import time
import uuid
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from datetime import time as heure
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from moteur import calcul
from moteur.dialectes.base import AUCUNE_LIGNE, empreinte, expression_reguliere, flottant, insensible, instant, sans_effet
from moteur.dialectes import conteneur
from moteur.dialectes.base import BaseIndisponible, condition, obligation, presence
from moteur.dialectes.interrogation import interroger

ENTETE_TESTS, DEBUT_CAS, FIN_CAS = "SET DEFINE OFF", "", "ROLLBACK;"
NOM, LIBELLE = "oracle", "Oracle Database"
IMAGE = "container-registry.oracle.com/database/free:latest-lite"
SERVICE = "FREEPDB1"
PILOTES = Path(__file__).resolve().parents[2] / "pilotes"

CONTROLE = " contrôlé"      # suffixe du type quand le contrôle DOM_ est présent
DOMAINES = {
    "booleen": "{c} IN (0, 1)",
    "json": "{c} IS JSON",
    "heure": "{c} >= INTERVAL '0' DAY AND {c} < INTERVAL '1' DAY",
}
ACTIONS = {"interdire": "", "cascade": " ON DELETE CASCADE", "annuler": " ON DELETE SET NULL"}
BOOLEENS = {"true": 1, "vrai": 1, "oui": 1, "1": 1, "false": 0, "faux": 0, "non": 0, "0": 0}


# --- noms, types, littéraux ---------------------------------------------
def nom_physique(nom: str) -> str:
    return nom.upper()


def citer(nom: str) -> str:
    return '"' + nom_physique(nom).replace('"', "") + '"'


def _type(c: dict) -> str:
    t = c["type"]
    n = int(t["longueur"] or 0)
    match t["base"]:
        case "texte":
            return f"VARCHAR2({n or 255} CHAR)" if n <= 4000 else "CLOB"
        case "binaire":
            return f"RAW({n})" if 0 < n <= 2000 else "BLOB"
        case "decimal":
            return f"NUMBER({int(t['precision'] or 18)},{int(t['echelle'] or 0)})"
        case base:
            return {"entier": "NUMBER(10,0)", "grand_entier": "NUMBER(19,0)", "booleen": "NUMBER(1,0)",
                    "date": "DATE", "date_heure": "TIMESTAMP(6)", "heure": "INTERVAL DAY(1) TO SECOND(0)",
                    "uuid": "RAW(16)", "flottant": "BINARY_DOUBLE", "json": "CLOB",
                    # LOCAL : le seul type avec fuseau qui accepte une clé ou une unicité.
                    "date_heure_fuseau": "TIMESTAMP(6) WITH LOCAL TIME ZONE"}[base]


type_affiche = _type


def _domaine(c: dict) -> str | None:
    """Contrôle DOM_ qui complète le type : booléen, heure, et longueur d'un texte devenu CLOB."""
    q = citer(c["nom"])
    if c["type"]["base"] in DOMAINES:
        return DOMAINES[c["type"]["base"]].format(c=q)
    if c["type"]["base"] == "texte" and _type(c) == "CLOB":
        return f"LENGTH({q}) <= {int(c['type']['longueur'])}"
    return None


def type_catalogue(colonne: dict) -> str:
    return _type(colonne) + (CONTROLE if _domaine(colonne) else "")


def _texte(v: str) -> str:
    """Aucun saut de ligne dans un littéral : SQL*Plus pourrait y voir une fin d'instruction."""
    if v == "":
        return "NULL"
    morceaux = []
    for x in re.split(r"([\r\n])", v):
        if x in ("\r", "\n"):
            morceaux.append(f"CHR({ord(x)})")
        else:
            morceaux += ["'" + x[i:i + 1000].replace("'", "''") + "'" for i in range(0, len(x), 1000)]
    if len(v.encode()) > 4000:      # limite d'un VARCHAR2 en SQL
        morceaux = [f"TO_CLOB({m})" for m in morceaux]
    return "\n || ".join(morceaux)


def litteral(valeur: Any, base: str) -> str:
    if valeur is None:
        return "NULL"
    if base in ("texte", "json"):
        return _texte(str(valeur))
    if base == "flottant":
        return f"{flottant(valeur)}D"
    if base == "date_heure_fuseau":
        return f"TIMESTAMP '{instant(valeur).isoformat(sep=' ', timespec='microseconds')}'"
    v = str(valeur).strip()
    if base in ("entier", "grand_entier", "decimal"):
        try:
            n = Decimal(v)
        except InvalidOperation as exc:
            raise ValueError(f"{v} n'est pas un nombre") from exc
        if not n.is_finite() or (base != "decimal" and n != n.to_integral_value()):
            raise ValueError(f"{v} n'est pas une valeur de type {base}")
        return format(n if base == "decimal" else n.to_integral_value(), "f")
    if base == "booleen":
        if v.lower() not in BOOLEENS:
            raise ValueError(f"{v} n'est pas un booléen")
        return str(BOOLEENS[v.lower()])
    if base == "date":
        return f"DATE '{date.fromisoformat(v).isoformat()}'"
    if base == "date_heure":
        d = datetime.fromisoformat(v)
        if d.tzinfo:
            raise ValueError(f"{v} : la colonne ne garde pas le fuseau horaire")
        return f"TIMESTAMP '{d.isoformat(sep=' ')}'"
    if base == "heure":
        h = heure.fromisoformat(v)
        if h.tzinfo or h.microsecond:
            raise ValueError(f"{v} : heure attendue au format HH:MM:SS")
        return f"INTERVAL '0 {h:%H:%M:%S}' DAY TO SECOND"
    if base == "uuid":
        return f"HEXTORAW('{uuid.UUID(v).hex.upper()}')"
    if base == "binaire":
        return f"HEXTORAW('{(valeur if isinstance(valeur, bytes) else bytes.fromhex(v)).hex().upper()}')"
    raise ValueError(f"type neutre inconnu : {base}")


def noms_triggers(table: dict) -> list[str]:
    return [x["nom"] for x in table["transitions"] + table["verrous"] + table.get("maximums", [])]


# --- contrôles avant génération -----------------------------------------
def _controler(mpd: dict) -> None:
    """Refuse ce qu'Oracle rejetterait avec un message obscur."""
    # Contraintes, index et triggers ont chacun un espace de noms commun à tout le schéma.
    espaces: dict[str, list[str]] = defaultdict(list)
    lob, cles = set(), set()
    for t in mpd["tables"]:
        n = t["nom"]
        espaces["table"].append(n)
        for c in t["colonnes"]:
            if nom_physique(c["nom"]) == "ROWID":
                raise ValueError(f"{n}.{c['nom']} : Oracle interdit ce nom de colonne")
            if _type(c) in ("CLOB", "BLOB"):
                lob.add((n, c["nom"]))
            if _domaine(c):
                espaces["contrainte"].append(_nom_domaine(t, c))
        groupes = [t["cle_primaire"], *t["uniques"], *t["index"]]
        cles |= {(n, c) for g in groupes for c in g["colonnes"]}
        espaces["index"] += [g["nom"] for g in groupes]
        espaces["contrainte"] += [k["nom"] for k in [t["cle_primaire"], *t["uniques"], *t["cles_etrangeres"], *t["checks"]]]
        espaces["trigger"] += noms_triggers(t)
        for k in t["checks"]:
            cles |= {(n, k["expression"][x]) for x in ("colonne", "gauche", "droite") if x in k["expression"]}
            for m in k["expression"].get("modeles", []):
                if len(_regle(m)) > 512:
                    raise ValueError(f"{n}.{k['expression']['colonne']} : la forme « {m} » est trop longue pour Oracle")
        conditions = [k["expression"]["si"] for k in t["checks"] if "si" in k["expression"]] + [
            x["condition"] for x in t["uniques"] + t.get("maximums", []) if x.get("condition")]
        cles |= {(n, c["colonne"]) for c in conditions if "valeurs" in c}
        cles |= {(n, x["colonne"]) for x in t["transitions"]}
        cles |= {(i["table"], i["colonne"]) for x in t["transitions"] for i in x["interdit_si"]}
        cles |= {(v["condition"]["table"], v["condition"]["colonne"]) for v in t["verrous"]}
    if x := sorted(lob & cles):
        raise ValueError(f"{'.'.join(x[0])} : un CLOB ou un BLOB ne peut pas porter de clé, d'index ou de contrôle ; "
                         "réduis sa longueur")
    for genre, noms in espaces.items():
        if x := sorted(k for k, nb in Counter(map(nom_physique, noms)).items() if nb > 1):
            raise ValueError(f"nom de {genre} en double dans le schéma Oracle : {x[0]}")


# --- tables, contraintes, index -----------------------------------------
def _nom_domaine(t: dict, c: dict) -> str:
    return f"DOM_{t['nom']}_{c['nom']}"


def _cols(noms: list[str]) -> str:
    return ", ".join(map(citer, noms))


def _base(t: dict, colonne: str) -> str:
    return next(c["type"]["base"] for c in t["colonnes"] if c["nom"] == colonne)


def _comparable(c: dict) -> str:
    """Colonne telle que son classement la compare."""
    genre = {"insensible_casse": "BINARY_CI", "insensible_casse_accents": "BINARY_AI"}.get(c["type"].get("classement"))
    return f"NLSSORT({citer(c['nom'])}, 'NLS_SORT={genre}')" if genre else citer(c["nom"])


def _parmi(expr: str, valeurs: list, base: str) -> str:
    # NULL dans la liste rendrait la condition inconnue, donc le CHECK toujours vrai.
    lits = [x for x in (litteral(v, base) for v in valeurs) if x != "NULL"]
    sep = ", " if sum(map(len, lits)) < 1000 else ",\n    "     # SQL*Plus limite la longueur des lignes
    return f"{expr} IN ({sep.join(lits)})" if lits else f"{expr} IS NULL"


def _colonne(c: dict) -> str:
    sql = f"{citer(c['nom'])} {_type(c)}"
    if c.get("calcul"):
        # Le type d'une colonne virtuelle n'arrondit pas : la conversion le fait.
        return (sql + f" GENERATED ALWAYS AS (CAST({calcul.sql(c, citer, lambda p: f'NUMBER({p},0)')} AS {_type(c)})) VIRTUAL"
                + ("" if c["nullable"] else " NOT NULL"))
    if c["auto"]:
        return sql + f" GENERATED {'BY DEFAULT' if c.get('numero_fourni') else 'ALWAYS'} AS IDENTITY"     # NOT NULL implicite
    if c["defaut"]:
        fonctions = {"maintenant": "SYSTIMESTAMP" if c["type"]["base"] == "date_heure_fuseau" else "SYS_EXTRACT_UTC(SYSTIMESTAMP)", "aujourd_hui": "TRUNC(SYSDATE)"}
        sql += " DEFAULT " + (fonctions.get(c["defaut"]["fonction"], "SYS_GUID()") if "fonction" in c["defaut"]
                              else litteral(c["defaut"]["valeur"], c["type"]["base"]))
    return sql + ("" if c["nullable"] else " NOT NULL")


def _quand(t: dict, c: dict, prefixe: str = "") -> str:
    """Condition du schéma neutre, sur la ligne courante ou sur celle de `prefixe`."""
    q = prefixe + citer(c["colonne"])
    return condition(c, q, lambda v: _parmi(q, v, _base(t, c["colonne"])))


def predicat(t: dict, u: dict) -> str:
    return _quand(t, u["condition"])


# Caractères énumérés : l'intervalle [A-Z] dépendrait de la langue de la session.
MAJ = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CLASSES = {"chiffre": "[0123456789]", "majuscule": f"[{MAJ}]", "minuscule": f"[{MAJ.lower()}]", "lettre": f"[{MAJ}{MAJ.lower()}]",
           "alphanumerique": f"[{MAJ}{MAJ.lower()}0123456789]"}


def _regle(modele: str) -> str:
    return f"^{expression_reguliere(modele, CLASSES)}$"


def _check(t: dict, e: dict) -> str:
    if e["type"] == "condition":
        return obligation(e, _quand(t, e["si"]), citer)
    if e["type"] == "presence":
        return presence(e, citer)
    if e["type"] == "format":       # c : casse exacte ; n : « . » vaut aussi un saut de ligne
        return "\n    OR ".join(f"REGEXP_LIKE({citer(e['colonne'])}, {_texte(_regle(m))}, 'cn')" for m in e["modeles"])
    if e["type"] == "exclut":
        return " AND ".join(f"INSTR(LOWER({citer(e['colonne'])}), {_texte(x.lower())}) = 0" for x in e["textes"])
    if e["type"] == "comparaison":
        cols = {c["nom"]: c for c in t["colonnes"]}
        return f"{_comparable(cols[e['gauche']])} {e['operateur']} {_comparable(cols[e['droite']])}"
    c = citer(e["colonne"])
    if e["type"] == "valeurs":
        return _parmi(c, e["valeurs"], _base(t, e["colonne"]))
    bornes = [f"{c} {op}{'' if e[b + '_exclu'] else '='} {litteral(e[b], _base(t, e['colonne']) if isinstance(e[b], str) else 'decimal')}"
              for b, op in (("min", ">"), ("max", "<")) if e[b] is not None]
    return " AND ".join(bornes) or "1 = 1"


def _mode_unique(t: dict, u: dict) -> str:
    if u.get("condition") or u["ignore_nuls"] and len(u["colonnes"]) > 1:
        return "fonction"       # une contrainte refuserait deux lignes (A, NULL)
    if any(insensible(c) for c in t["colonnes"] if c["nom"] in u["colonnes"]):
        return "fonction"
    if any(i["colonnes"] == u["colonnes"] for i in t["index"]):
        return "partage"        # un second index sur la même liste lèverait ORA-01408
    return "table"


def _table(t: dict) -> str:
    lignes = [_colonne(c) for c in t["colonnes"]]
    pk = t["cle_primaire"]
    lignes.append(f"CONSTRAINT {citer(pk['nom'])} PRIMARY KEY ({_cols(pk['colonnes'])})")
    lignes += [f"CONSTRAINT {citer(u['nom'])} UNIQUE ({_cols(u['colonnes'])})"
               for u in t["uniques"] if _mode_unique(t, u) == "table"]
    lignes += [f"CONSTRAINT {citer(_nom_domaine(t, c))} CHECK ({_domaine(c)})" for c in t["colonnes"] if _domaine(c)]
    lignes += [f"CONSTRAINT {citer(k['nom'])} CHECK ({_check(t, k['expression'])})" for k in t["checks"]]
    return f"CREATE TABLE {citer(t['nom'])} (\n  " + ",\n  ".join(lignes) + "\n);"


def _index(t: dict) -> list[str]:
    q = citer(t["nom"])
    out = [f"CREATE INDEX {citer(i['nom'])} ON {q} ({_cols(i['colonnes'])});" for i in t["index"]]
    for u in t["uniques"]:
        mode, cols = _mode_unique(t, u), u["colonnes"]
        if mode == "partage":
            ix = next(i["nom"] for i in t["index"] if i["colonnes"] == cols)
            out.append(f"ALTER TABLE {q} ADD CONSTRAINT {citer(u['nom'])} UNIQUE ({_cols(cols)}) "
                       f"USING INDEX {citer(ix)};")
        elif mode == "fonction":
            # Une ligne dont toutes les expressions sont NULL n'entre pas dans l'index.
            pleine = " AND ".join(([predicat(t, u)] if u.get("condition") else []) + [
                f"{citer(c)} IS NOT NULL" for c in cols if u["ignore_nuls"] or not u.get("condition")])
            exprs = ",\n  ".join(f"CASE WHEN {pleine} THEN {_comparable(c)} END"
                                 if u.get("condition") or len(cols) > 1 and u["ignore_nuls"]
                                 else _comparable(c) for n in cols for c in t["colonnes"] if c["nom"] == n)
            out.append(f"CREATE UNIQUE INDEX {citer(u['nom'])} ON {q} (\n  {exprs}\n);")
    return out


def _cles_etrangeres(t: dict) -> list[str]:
    # Sans ON DELETE, Oracle interdit la suppression du parent : NO ACTION ne s'écrit pas.
    return [f"ALTER TABLE {citer(t['nom'])} ADD CONSTRAINT {citer(f['nom'])}\n"
            f"  FOREIGN KEY ({_cols(f['colonnes'])}) REFERENCES {citer(f['table'])} ({_cols(f['colonnes_cibles'])})"
            f"{ACTIONS[f['suppression']]};" for f in t["cles_etrangeres"]]


def _commentaires(t: dict) -> list[str]:
    def ligne(cible: str, texte: str) -> str:
        court = " ".join(texte.split())[:900].replace("'", "''")
        return f"COMMENT ON {cible} IS '{court}';"
    q = citer(t["nom"])
    return [ligne(f"TABLE {q}", t["commentaire"])] + [
        ligne(f"COLUMN {q}.{citer(c['nom'])}", c["commentaire"]) for c in t["colonnes"] if c["commentaire"]]


# --- triggers -----------------------------------------------------------
def _refus(code: int, t: dict, texte: str, regles: list[str]) -> str:
    message = f"{t['nom']} : {texte}" + (f" ({', '.join(regles)})" if regles else "")
    return f"RAISE_APPLICATION_ERROR({code}, {_texte(message)});"


def _change(t: dict, colonne: str) -> str:
    """Vrai si la valeur change ; NULL compte comme une valeur."""
    a, n = f":OLD.{citer(colonne)}", f":NEW.{citer(colonne)}"
    lob = _type(next(c for c in t["colonnes"] if c["nom"] == colonne)) in ("CLOB", "BLOB")
    differe = f"DBMS_LOB.COMPARE({a}, {n}) <> 0" if lob else f"{a} <> {n}"
    return f"({differe} OR ({a} IS NULL AND {n} IS NOT NULL) OR ({a} IS NOT NULL AND {n} IS NULL))"


def _fige(t: dict, v: dict) -> str:
    cols = [c["nom"] for c in t["colonnes"] if c["nom"] not in v["colonnes_libres"]]
    return "\n    OR ".join(_change(t, c) for c in cols) or "FALSE"


def _verrouiller(table: str, condition: str, marge: str) -> str:
    """Attend la fin d'une transaction qui change ces lignes ; le COUNT qui suit lit alors leur état validé."""
    return (f"{marge}FOR r IN (SELECT 1 AS n FROM {citer(table)} x\n{marge}  WHERE {condition} FOR UPDATE) LOOP\n"
            f"{marge}  NULL;\n{marge}END LOOP;\n")


def _transition(t: dict, x: dict) -> str:
    col, base, q = citer(x["colonne"]), _base(t, x["colonne"]), citer(t["nom"])
    tete = f"CREATE OR REPLACE TRIGGER {citer(x['nom'])}\n"
    evt = f"INSERT OR UPDATE OF {col} ON {q}\n"
    permis = "\n    OR ".join(f"(:OLD.{col} = {litteral(a, base)} AND :NEW.{col} = {litteral(b, base)})"
                              for a, b in x["transitions"]) or "FALSE"
    # Les tests positifs avec NULL sont inconnus : ils tombent dans la branche de refus.
    controle = f"""  IF INSERTING THEN
    IF {_parmi(f':NEW.{col}', x['initiales'], base)} THEN
      NULL;
    ELSE
      {_refus(-20001, t, f"valeur initiale de {x['colonne']} interdite", x['justifie_par'])}
    END IF;
  ELSIF {permis} THEN
    NULL;
  ELSIF {_change(t, x['colonne'])} THEN
    {_refus(-20001, t, f"transition de {x['colonne']} interdite", x['justifie_par'])}
  END IF;
"""
    if not x["interdit_si"]:
        return f"{tete}AFTER {evt}FOR EACH ROW\nBEGIN\n{controle}END;"
    # Trigger composé : l'autre table se lit après l'instruction, donc jamais « en mutation ».
    decl, collecte, verif = "", "", ""
    for k, i in enumerate(x["interdit_si"], 1):
        champs = ", ".join(f"c{m} {q}.{citer(a)}%TYPE" for m, (a, _) in enumerate(i["liens"], 1))
        decl += (f"  TYPE r_ligne_{k} IS RECORD ({champs});\n"
                 f"  TYPE t_lignes_{k} IS TABLE OF r_ligne_{k} INDEX BY PLS_INTEGER;\n  v_lignes_{k} t_lignes_{k};\n")
        remplir = "\n".join(f"    v_lignes_{k}(v_n).c{m} := :NEW.{citer(a)};" for m, (a, _) in enumerate(i["liens"], 1))
        collecte += (f"  IF UPDATING AND :NEW.{col} = {litteral(i['vers'], base)} AND {_change(t, x['colonne'])} THEN\n"
                     f"    v_n := v_lignes_{k}.COUNT + 1;\n{remplir}\n  END IF;\n")
        liens = " AND ".join(f"x.{citer(b)} = v_lignes_{k}(i).c{m}" for m, (_, b) in enumerate(i["liens"], 1))
        etat = _parmi(f"x.{citer(i['colonne'])}", i["valeurs"], i["base"])
        refus = _refus(-20001, t, f"passage de {x['colonne']} à {i['vers']} interdit par {i['table']}", x["justifie_par"])
        verif += f"""  FOR i IN 1 .. v_lignes_{k}.COUNT LOOP
{_verrouiller(i['table'], liens, '    ')}    SELECT COUNT(*) INTO v_n FROM {citer(i['table'])} x
    WHERE {liens} AND {etat};
    IF v_n > 0 THEN
      {refus}
    END IF;
  END LOOP;
"""
    return (f"{tete}FOR {evt}COMPOUND TRIGGER\n{decl}  v_n PLS_INTEGER;\n"
            f"AFTER EACH ROW IS\nBEGIN\n{controle}{collecte}END AFTER EACH ROW;\n"
            f"AFTER STATEMENT IS\nBEGIN\n{verif}END AFTER STATEMENT;\nEND;")


def _verrou(t: dict, v: dict) -> str:
    c = v["condition"]
    tete, q = f"CREATE OR REPLACE TRIGGER {citer(v['nom'])}\n", citer(t["nom"])
    if not c["liens"]:
        return f"""{tete}AFTER UPDATE OR DELETE ON {q}
FOR EACH ROW
BEGIN
  IF {_parmi(f":OLD.{citer(c['colonne'])}", c['valeurs'], c['base'])} AND (DELETING
    OR {_fige(t, v)}) THEN
    {_refus(-20002, t, f"ligne verrouillée par {c['colonne']}", v['justifie_par'])}
  END IF;
END;"""
    ligne = " OR ".join("(" + " AND ".join(f"x.{citer(b)} = :{p}.{citer(a)}" for a, b in c["liens"]) + ")"
                        for p in ("OLD", "NEW"))
    # Lien vidé parce que le parent est supprimé : le parent a la décision, comme pour une cascade.
    vides = [f"NOT (:OLD.{citer(a)} IS NOT NULL AND :NEW.{citer(a)} IS NULL)" for f in t["cles_etrangeres"]
             if f["suppression"] == "annuler" and f["table"] == c["table"] for a in f["colonnes"] if a in {x for x, _ in c["liens"]}]
    propre = " AND ".join(["NOT DELETING", *vides])
    return f"""{tete}AFTER INSERT OR UPDATE OR DELETE ON {q}
FOR EACH ROW
DECLARE
  v_n PLS_INTEGER;
  e_mutation EXCEPTION;
  PRAGMA EXCEPTION_INIT(e_mutation, -4091);
BEGIN
  IF NOT UPDATING
    OR {_fige(t, v)} THEN
{_verrouiller(c['table'], f'({ligne})', '    ')}    SELECT COUNT(*) INTO v_n FROM {citer(c['table'])} x
    WHERE ({ligne}) AND {_parmi(f"x.{citer(c['colonne'])}", c['valeurs'], c['base'])};
    IF v_n > 0 THEN
      {_refus(-20002, t, f"ligne verrouillée par {c['table']}.{c['colonne']}", v['justifie_par'])}
    END IF;
  END IF;
EXCEPTION
  WHEN e_mutation THEN
    -- Suppression en cascade depuis la table liée : son propre verrou a la décision
    IF {propre} THEN
      RAISE;
    END IF;
END;"""


def _maximum(t: dict, m: dict) -> str:
    """Trigger composé : la table se compte après l'instruction, donc jamais « en mutation »."""
    q, col, si = citer(t["nom"]), citer(m["colonne"]), m.get("condition")
    compte, ancienne, neuve = (f" AND {_quand(t, si, p)}" if si else "" for p in ("x.", ":OLD.", ":NEW."))
    refus = _refus(-20001, t, f"au plus {m['max']} lignes par {m['colonne']}", m["justifie_par"])
    return f"""CREATE OR REPLACE TRIGGER {citer(m['nom'])}
FOR INSERT OR UPDATE ON {q}
COMPOUND TRIGGER
  TYPE t_liens IS TABLE OF {q}.{col}%TYPE INDEX BY PLS_INTEGER;
  v_liens t_liens;
  v_n PLS_INTEGER;
AFTER EACH ROW IS
BEGIN
  IF :NEW.{col} IS NOT NULL{neuve} THEN
    IF UPDATING AND :OLD.{col} = :NEW.{col}{ancienne} THEN
      NULL;
    ELSE
      v_liens(v_liens.COUNT + 1) := :NEW.{col};
    END IF;
  END IF;
END AFTER EACH ROW;
AFTER STATEMENT IS
BEGIN
  FOR i IN 1 .. v_liens.COUNT LOOP
{_verrouiller(m['table'], f"x.{citer(m['cible'])} = v_liens(i)", '    ')}    SELECT COUNT(*) INTO v_n FROM {q} x WHERE x.{col} = v_liens(i){compte};
    IF v_n > {int(m['max'])} THEN
      {refus}
    END IF;
  END LOOP;
END AFTER STATEMENT;
END;"""


def _triggers(t: dict, tables: dict[str, dict]) -> list[str]:
    # Ajoute le type neutre de la colonne lue dans l'autre table.
    def typer(x: dict) -> dict:
        return {**x, "base": _base(tables[x["table"]], x["colonne"])}
    out = [_transition(t, {**x, "interdit_si": [typer(i) for i in x["interdit_si"]]}) for x in t["transitions"]]
    out += [_verrou(t, {**v, "condition": typer(v["condition"])}) for v in t["verrous"]]
    out += [_maximum(t, m) for m in t.get("maximums", [])]
    return [f"{x}\n/\nSHOW ERRORS" for x in out]


def generer(mpd: dict) -> str:
    _controler(mpd)
    tables = {t["nom"]: t for t in mpd["tables"]}
    parties = [
        "-- Script généré pour Oracle Database 19c et plus, à lancer dans SQL*Plus ou SQLcl\n"
        "-- Fichier en UTF-8 : avec SQL*Plus, définir d'abord NLS_LANG=.AL32UTF8\n"
        "SET DEFINE OFF\nSET SQLBLANKLINES ON\nWHENEVER SQLERROR EXIT FAILURE ROLLBACK"]
    for titre, f in (("Tables", lambda t: [_table(t)]), ("Index et unicités", _index),
                     ("Clés étrangères", _cles_etrangeres), ("Triggers", lambda t: _triggers(t, tables)),
                     ("Commentaires", _commentaires)):
        blocs = [b for t in mpd["tables"] for b in f(t)]
        if blocs:
            parties += [f"-- {titre}", *blocs]
    return "\n\n".join(parties) + "\n"


# --- découpage et exécution ---------------------------------------------
_PLSQL = re.compile(r"\s*(DECLARE|BEGIN|CREATE\s+(OR\s+REPLACE\s+)?((NON)?EDITIONABLE\s+)?"
                    r"(TRIGGER|FUNCTION|PROCEDURE|PACKAGE|TYPE))\b", re.I)
_COMMANDE = re.compile(r"\s*(SET(?!\s+(ROLE|TRANSACTION|CONSTRAINTS?)\b)|SHOW|WHENEVER|PROMPT|REM|REMARK|SPOOL|"
                       r"DEFINE|UNDEFINE|COLUMN|EXIT|QUIT)\b", re.I)


def decouper(script: str) -> list[str]:
    """Découpe comme SQL*Plus : « ; » en fin de ligne pour le SQL, « / » seul pour le PL/SQL.

    Comme lui, ne regarde pas si le « ; » est dans un texte. Un « / » isolé rejoue la dernière
    instruction. Les commandes SQL*Plus sont ignorées ; les lignes vides suivent SQLBLANKLINES ON.
    """
    out: list[str] = []
    tampon: list[str] = []
    commentaire = False
    for ligne in re.split(r"\r?\n", script):
        nue = ligne.strip()
        if nue == "/":
            if tampon:
                out.append("\n".join(tampon))
                tampon = []
            elif out:
                out.append(out[-1])
            continue
        if not tampon:
            if commentaire or nue.startswith("/*"):
                commentaire = "*/" not in nue
                continue
            if not nue or nue.startswith("--") or _COMMANDE.match(ligne):
                continue
        tampon.append(ligne)
        if nue.endswith(";") and not _PLSQL.match("\n".join(tampon)):
            out.append("\n".join(tampon).rstrip()[:-1])
            tampon = []
    if any(x.strip() for x in tampon):
        raise ValueError(f"instruction sans fin (« ; » ou « / ») : {tampon[0].strip()[:80]}")
    return out


def _pilote():
    if str(PILOTES) not in sys.path:
        sys.path.append(str(PILOTES))
    try:
        import oracledb
    except ImportError as exc:
        livres = sorted({f"{m[1]}.{m[2]}" for f in (PILOTES / "oracledb").glob("*.pyd") if (m := re.search(r"cp(\d)(\d+)-", f.name))})
        ici = f"{sys.version_info[0]}.{sys.version_info[1]}"
        raise BaseIndisponible(f"le pilote Oracle livré est fait pour Python {', '.join(livres)}, et celui-ci est en {ici} ; installe le paquet oracledb"
                               if livres and ici not in livres else f"pilote oracledb introuvable : {exc}") from exc
    return oracledb


# Colonne d'un index sur expression : CASE d'une unicité à valeurs vides, NLSSORT d'un classement insensible.
_COLONNE_CASE = re.compile(r"""(?:THEN\s+(?:NLSSORT\()?|^\s*NLSSORT\()"([^"]+)"(?:\s*,\s*'nls_sort[^)]*\))?"""
                           r"""(?:\s+(?:ELSE\s+NULL\s+)?END)?\s*$""", re.I)


class Base:
    def __init__(self, connexion, ouvrir=None) -> None:
        self.cx, self.ouvrir = connexion, ouvrir    # ouvrir() : une seconde session sur la même base
        self.erreur = _pilote().Error

    def _lignes(self, sql: str) -> list[tuple]:
        with self.cx.cursor() as cur:
            return cur.execute(sql).fetchall()

    def executer(self, script: str) -> list[str]:
        """Joue tout le script et rend toutes les erreurs, sans s'arrêter à la première."""
        try:
            instructions = decouper(script)
        except ValueError as exc:
            return [str(exc)]
        erreurs = []
        with self.cx.cursor() as cur:
            for sql in instructions:
                try:
                    cur.execute(sql)
                except self.erreur as exc:
                    erreurs.append(f"{sql.strip().splitlines()[0][:100]} -> {exc}")
        self.cx.commit()        # SQL*Plus valide en sortant
        # Un trigger mal compilé est créé sans exception : seul le catalogue le dit.
        return erreurs + [f"{genre} {nom}, ligne {ligne} : {texte.strip()}" for genre, nom, ligne, texte in self._lignes(
            "SELECT type, name, line, text FROM user_errors WHERE attribute = 'ERROR' ORDER BY name, type, sequence")]

    def jouer(self, instructions: list[str]) -> tuple[int, str] | None:
        try:
            with self.cx.cursor() as cur:
                for i, sql in enumerate(instructions):
                    try:
                        cur.execute(sql)
                    except self.erreur as exc:
                        return i, str(exc)
                    if sans_effet(sql, cur.rowcount):
                        return i, AUCUNE_LIGNE
            return None
        finally:
            self.cx.rollback()

    def interroger(self, preparation: list[str], select: str) -> tuple[list[tuple] | None, str | None]:
        return interroger(self.cx, self.erreur, preparation, select)

    def lire(self) -> dict:
        out = {t: {"colonnes": {}, "pk": [], "uniques": [], "fks": [], "checks": [], "index": [], "triggers": []}
               for (t,) in self._lignes("SELECT table_name FROM user_tables ORDER BY table_name")}
        cols: dict[str, list[str]] = defaultdict(list)       # contrainte -> colonnes dans l'ordre
        for nom, col in self._lignes("SELECT constraint_name, column_name FROM user_cons_columns "
                                     "ORDER BY constraint_name, position, column_name"):
            cols[nom].append(col)
        contraintes = self._lignes(
            "SELECT constraint_name, constraint_type, table_name, r_constraint_name, delete_rule, index_name "
            "FROM user_constraints WHERE status = 'ENABLED' AND generated = 'USER NAME' ORDER BY constraint_name")
        table_de = {nom: t for nom, _, t, *_ in contraintes}
        controles, adosses = set(), set()
        for nom, genre, t, cible, regle, index in contraintes:
            if genre == "P":
                out[t]["pk"] = cols[nom]
            elif genre == "U":
                out[t]["uniques"].append(cols[nom])
            elif genre == "R":
                out[t]["fks"].append([cols[nom], table_de.get(cible, cible), cols[cible],
                                      {"CASCADE": "cascade", "NO ACTION": "interdire", "SET NULL": "annuler"}.get(regle, regle)])
            elif genre == "C" and nom.startswith("DOM_"):
                controles.add((t, cols[nom][0]))
            elif genre == "C":
                out[t]["checks"].append(nom)
            if genre in "PU":
                adosses.add(index)
        for t, col, type_, prec, ech, n, unite, octets, nul, auto in self._lignes(
                "SELECT c.table_name, c.column_name, c.data_type, c.data_precision, c.data_scale, c.char_length, "
                "c.char_used, c.data_length, c.nullable, c.identity_column FROM user_tab_columns c "
                "JOIN user_tables t ON t.table_name = c.table_name ORDER BY c.table_name, c.column_id"):
            if type_ == "NUMBER" and prec is not None:
                type_ = f"NUMBER({prec},{ech})"
            elif type_ == "VARCHAR2":
                type_ = f"VARCHAR2({n} {'CHAR' if unite == 'C' else 'BYTE'})"
            elif type_ == "RAW":
                type_ = f"RAW({octets})"
            out[t]["colonnes"][col] = [type_ + (CONTROLE if (t, col) in controles else ""), nul == "Y", auto == "YES"]
        for t, col, expr in self._lignes("SELECT table_name, column_name, data_default FROM user_tab_cols "
                                         "WHERE virtual_column = 'YES' AND hidden_column = 'NO'"):
            if t in out:
                out[t]["colonnes"][col][0] += calcul.relire(expr, list(out[t]["colonnes"]))
        exprs = {(i, p): e for i, p, e in self._lignes(
            "SELECT index_name, column_position, column_expression FROM user_ind_expressions")}
        index: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        conditions: dict[str, list[str]] = {}
        for t, nom, unicite, pos, col in self._lignes(
                "SELECT i.table_name, i.index_name, i.uniqueness, c.column_position, c.column_name "
                "FROM user_indexes i JOIN user_ind_columns c ON c.index_name = i.index_name "
                "ORDER BY i.index_name, c.column_position"):
            if (e := exprs.get((nom, pos))) is not None:
                m = _COLONNE_CASE.search(e)
                si = re.search(r"CASE\s+WHEN\s+(.*?)\s+THEN", e, re.S | re.I)
                # Sans les « IS NOT NULL » que le script ajoute lui-même, reste la condition de l'unicité.
                if si and (reste := re.sub(r'[(]*"[^"]+"\s+IS\s+NOT\s+NULL[)]*(\s+AND\s+)?', "", si[1], flags=re.I).strip()):
                    conditions[nom] = empreinte(reste, list(out[t]["colonnes"]))
                col = m.group(1) if m else e        # une expression inconnue reste visible comme écart
            index[t, nom, unicite].append(col)
        for (t, nom, unicite), liste in index.items():
            liste = liste + conditions.get(nom, [])
            if unicite == "NONUNIQUE":
                out[t]["index"].append(liste)
            elif nom not in adosses:
                out[t]["uniques"].append(liste)
        for t, nom in self._lignes("SELECT table_name, trigger_name FROM user_triggers WHERE status = 'ENABLED'"):
            if t in out:
                out[t]["triggers"].append(nom)
        for t in out.values():
            for k in ("uniques", "fks", "checks", "index", "triggers"):
                t[k].sort()
        return out


# --- base jetable -------------------------------------------------------
@contextmanager
def base_jetable() -> Iterator[Base]:
    """Un utilisateur-schéma au nom unique, supprimé dans tous les cas."""
    ora = _pilote()

    def ouvrir(c: conteneur.Conteneur, utilisateur: str, mdp: str):
        return ora.connect(user=utilisateur, password=mdp, host="127.0.0.1", port=c.port, service_name=SERVICE,
                           tcp_connect_timeout=5)

    c = conteneur.demarrer(NOM, IMAGE, 1521, "ORACLE_PWD",
                           lambda c: ouvrir(c, "system", c.mot_de_passe).close(), memoire="3g", delai=600)
    schema, mdp = f"SDDM_{uuid.uuid4().hex.upper()}", secrets.token_hex(12) + "Aa1"
    admin = ouvrir(c, "system", c.mot_de_passe)
    try:
        with admin.cursor() as cur:
            cur.execute(f'CREATE USER "{schema}" IDENTIFIED BY "{mdp}"')
            try:
                # CREATE SEQUENCE : exigé par les colonnes IDENTITY.
                cur.execute("GRANT CREATE SESSION, CREATE TABLE, CREATE VIEW, CREATE SEQUENCE, CREATE TRIGGER, "
                            f'UNLIMITED TABLESPACE TO "{schema}"')
                cx = ouvrir(c, schema, mdp)
                try:
                    yield Base(cx, lambda: ouvrir(c, schema, mdp))
                finally:
                    cx.close()
            finally:
                _supprimer(ora, cur, schema)
    finally:
        admin.close()


def _supprimer(ora, cur, schema: str) -> None:
    for essai in range(10):
        try:
            cur.execute(f'DROP USER "{schema}" CASCADE')
            return
        except ora.DatabaseError as exc:
            # ORA-01940 : la session vient d'être fermée, le serveur finit de la libérer.
            if exc.args[0].code != 1940 or essai == 9:
                raise
            time.sleep(0.5)
