"""Script d'évolution entre deux schémas physiques approuvés. Déterministe, sans IA.

Les éléments se suivent par `origine` : un renommage garde les données. Le SQL vient des scripts complets que le
dialecte écrit pour les deux schémas : on les lit instruction par instruction et on ne garde que ce qui diffère.
Une instruction ou un champ que ce module ne connaît pas et qui change est refusé, jamais ignoré.

Avant de toucher à la base, le script arrête tout dans trois cas, chacun dans son bloc numéroté :
- ACCORD : des données seraient perdues. L'utilisateur retire le bloc s'il l'accepte ;
- REMPLIR : une nouvelle colonne obligatoire n'a pas de valeur pour les lignes présentes ;
- CONTROLE : des lignes présentes ne respectent pas une nouvelle règle. Il faut les corriger.

Il dit aussi, sans s'arrêter pour cela, ce que chaque opération bloque sur une base en service : VERROU, voir `verrous.py`.

Il vérifie d'abord l'état de départ, et laisse à la fin un repère dans la base : joué deux fois, ou sur une autre version, il
s'arrête sans rien changer. Un lien qui change de place est recopié avant que l'ancienne place disparaisse, en tout dernier.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

from moteur import calcul, catalogue, dialectes, mld, verrous, versions
from moteur.commun import ErreurProjet, a_approuver, charger, contenus, empreinte
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

NOM = r"(?:\[[^\]]+\]|\"[^\"]+\"|`[^`]+`)"
QN = rf"{NOM}(?:\.{NOM})*"
CHAMPS_TABLE = {"nom", "origine", "commentaire", "colonnes", "cle_primaire", "uniques", "cles_etrangeres", "checks",
                "index", "transitions", "verrous", "maximums"}
CHAMPS_COLONNE = {"nom", "origine", "type", "nullable", "auto", "defaut", "commentaire", "numero_fourni", "calcul"}
CHAMPS_TYPE = ("base", "longueur", "precision", "echelle")
CHAMPS_MPD = {"type", "tables", "avertissements", "hors_base"}


# --- lecture d'un script complet -----------------------------------------------
@dataclass
class Unite:
    """Contrainte, index, clé étrangère ou trigger. `interne` : écrit dans le CREATE TABLE."""
    genre: str
    nom: str
    table: str
    texte: str
    interne: bool = False


@dataclass
class TableLue:
    cite: str
    creation: str
    colonnes: dict[str, str]
    cle: str
    suite: str


@dataclass
class Script:
    tables: dict[str, TableLue] = field(default_factory=dict)
    unites: dict[str, Unite] = field(default_factory=dict)
    commentaires: dict[tuple[str, str | None], str] = field(default_factory=dict)
    fonctions: dict[str, str] = field(default_factory=dict)
    classements: dict[str, str] = field(default_factory=dict)
    autres: list[str] = field(default_factory=list)


def _decouper(d: ModuleType, script: str) -> list[str]:
    if d.NOM != "sqlserver":
        return d.decouper(script)
    out = []
    for lot in re.split(r"\nGO\n", script.removeprefix("\ufeff")):
        out += [lot] if lot.strip().startswith("CREATE TRIGGER") else re.split(r";\n(?=(?:ALTER|CREATE|EXEC) )", lot)
    return out


def lire_script(d: ModuleType, mpd: dict) -> Script:
    s, noms = Script(), {d.citer(t["nom"]): t for t in mpd["tables"]}
    for brut in _decouper(d, d.generer(mpd)):
        sql = re.sub(r"\A(?:\s*--[^\n]*(?:\n|\Z))+", "", brut).strip()
        sql = sql if re.match(r"CREATE (OR REPLACE )?(TRIGGER|FUNCTION)", sql) else sql.rstrip(";").rstrip()
        if not sql or re.match(r"(SET|BEGIN|COMMIT|SHOW|WHENEVER)\b", sql):
            continue
        if m := re.match(rf"CREATE TABLE ({QN}) \(\n(\s+)", sql):
            t = noms[re.findall(NOM, m[1])[-1]]
            _lire_table(d, s, t, m[1], sql, m[2], m.end())
        elif m := re.match(rf"CREATE (?:UNIQUE )?INDEX ({NOM}) ON ({QN})\s", sql):
            s.unites[m[1]] = Unite("index", m[1], m[2], sql)
        elif m := re.match(rf"ALTER TABLE ({QN}) ADD CONSTRAINT ({NOM})\s+(FOREIGN KEY|UNIQUE|CHECK)\b", sql):
            s.unites[m[2]] = Unite({"FOREIGN KEY": "fk", "UNIQUE": "unique", "CHECK": "check"}[m[3]], m[2], m[1], sql)
        elif m := re.match(rf"CREATE (?:OR REPLACE )?TRIGGER ({QN})\s", sql):
            nom = re.findall(NOM, m[1])[-1]
            debut = s.fonctions.pop(nom, None)      # PostgreSQL : fonction et trigger de même nom
            s.unites[nom] = Unite("trigger", nom, re.search(rf"\bON ({QN})", sql)[1], f"{debut}\n{sql}" if debut else sql)
        elif m := re.match(rf"CREATE FUNCTION ({NOM})\(\)", sql):
            s.fonctions[m[1]] = sql
        elif m := re.match(r"CREATE COLLATION (\w+)\s", sql):
            s.classements[m[1]] = sql
        elif m := re.match(rf"COMMENT ON (TABLE|COLUMN) ({QN}) IS ", sql):
            parties = re.findall(NOM, m[2])
            s.commentaires[(parties[-1], None) if m[1] == "TABLE" else (parties[-2], parties[-1])] = sql
        elif m := re.search(r"\AEXEC sys\.sp_addextendedproperty .*N'TABLE', N'([^']*)'(?:, N'COLUMN', N'([^']*)')?\Z", sql, re.S):
            s.commentaires[d.citer(m[1]), d.citer(m[2]) if m[2] else None] = sql
        else:
            s.autres.append(sql)
    return s


def _lire_table(d: ModuleType, s: Script, t: dict, cite: str, sql: str, marge: str, debut: int) -> None:
    fin = sql.rindex("\n)")
    corps, sep = sql[debut:fin], f",\n{marge}"
    places, ou = [], 0
    for c in t["colonnes"]:
        marque = d.citer(c["nom"]) + " "
        ou = 0 if not places else corps.index(sep + marque, ou) + len(sep)
        places.append(ou)
    morceaux = re.split(rf",\n{marge}(?=(?:CONSTRAINT|PRIMARY KEY|UNIQUE KEY|KEY) )", corps[places[-1]:])
    bornes = [*places, places[-1] + len(morceaux[0]) + len(sep)]
    colonnes = {c["nom"]: corps[a:b - len(sep)] for c, a, b in zip(t["colonnes"], bornes, bornes[1:])}
    cle = ""
    for x in morceaux[1:]:
        if x.startswith("PRIMARY KEY") or re.match(rf"CONSTRAINT {NOM} PRIMARY KEY", x):
            cle = x
        elif m := re.match(rf"(CONSTRAINT|UNIQUE KEY|KEY) ({NOM}) (UNIQUE|CHECK)?", x):
            genre = "index" if m[1] != "CONSTRAINT" else {"UNIQUE": "unique", "CHECK": "check"}.get(m[3], "autre")
            s.unites[m[2]] = Unite(genre, m[2], cite, f"ALTER TABLE {cite} ADD {x}", True)
        else:
            raise ErreurProjet(f"{t['nom']} : partie de table non reconnue : {x[:80]}")
    s.tables[t["nom"]] = TableLue(cite, sql, colonnes, cle, sql[fin + 2:])


# --- appariement ----------------------------------------------------------------
@dataclass
class Paire:
    """Une table présente dans les deux schémas, et ses colonnes appariées."""
    a: dict
    b: dict
    colonnes: list[tuple[dict, dict]] = field(default_factory=list)
    retirees: list[dict] = field(default_factory=list)
    ajoutees: list[dict] = field(default_factory=list)


def _cle_colonne(mpd: dict, t: dict, c: dict) -> tuple:
    if c["origine"] is None:
        return ("cle",) if c["nom"] in t["cle_primaire"]["colonnes"] else ("technique", c["nom"].replace("_", "").lower())
    if c["origine"].startswith("decision:"):        # une décision donne plusieurs colonnes : date et auteur
        return "decision", c["origine"], c["nom"].replace("_", "").lower()
    for f in t["cles_etrangeres"]:
        if c["nom"] in f["colonnes"] and f["origine"] == c["origine"]:
            cible = next(x["origine"] for x in mpd["tables"] if x["nom"] == f["table"])
            return "lien", c["origine"], cible, f.get("patte")
    return "donnee", c["origine"]


def _apparier(ancien: dict, nouveau: dict, refus: list[str]) -> tuple[list[Paire], list[dict], list[dict]]:
    par = []
    for m in (ancien, nouveau):
        par.append({t["origine"]: t for t in m["tables"]})
        if len(par[-1]) != len(m["tables"]):
            raise ErreurProjet("migration impossible : deux tables viennent du même élément")
    a, b = par
    paires = []
    for o in (o for o in b if o in a):
        p = Paire(a[o], b[o])
        cols = [{}, {}]
        for i, (m, t) in enumerate(((ancien, p.a), (nouveau, p.b))):
            for c in t["colonnes"]:
                k = _cle_colonne(m, t, c)
                if k in cols[i]:
                    refus.append(f"{t['nom']}.{c['nom']} : impossible à suivre, une autre colonne a la même origine")
                cols[i][k] = c
        ca, cb = cols
        _roles(p, ca, cb, refus)
        p.colonnes = [(ca[k], cb[k]) for k in cb if k in ca]
        p.retirees = [c for k, c in ca.items() if k not in cb]
        p.ajoutees = [c for k, c in cb.items() if k not in ca]
        paires.append(p)
    return paires, [t for o, t in a.items() if o not in b], [t for o, t in b.items() if o not in a]


def _roles(p: Paire, ca: dict, cb: dict, refus: list[str]) -> None:
    """Un rôle renommé garde sa colonne, sauf si l'on ne peut pas distinguer renommage et inversion du lien."""
    seuls_a, seuls_b = ([k for k in x if k[0] == "lien" and k not in y] for x, y in ((ca, cb), (cb, ca)))
    for rel, cible in dict.fromkeys(k[1:3] for k in seuls_a):
        x, y = ([k for k in s if k[1:3] == (rel, cible)] for s in (seuls_a, seuls_b))
        if not y:
            continue
        meme_lien = [k for k in cb if k[0] == "lien" and k[1:3] == (rel, cible)]
        sur = cible != p.b["origine"] and len(meme_lien) == 1 or p.b["origine"] == rel and len(x) == len(y) == 1
        if not sur or len(x) != 1 or len(y) != 1:
            refus.append(f"{p.b['nom']} : le rôle de {rel} change ({' et '.join(str(k[3]) for k in x)} -> "
                         f"{' et '.join(str(k[3]) for k in y)}), rien ne dit si le lien est renommé ou inversé ; garde l'ancien "
                         "rôle, ou crée une autre association si le sens change")
        cb[x[0]] = cb.pop(y[0])


COLONNES = {"colonne", "colonnes", "gauche", "droite", "obligatoires", "vides"}


def _expression(x: Any, col: Callable[[str], str], cle: str = "") -> Any:
    """Contrôle, condition ou calcul, une fois ses colonnes renommées. Les valeurs et les modèles restent tels quels."""
    if isinstance(x, dict):
        return {k: _expression(v, col, k) for k, v in x.items()}
    if isinstance(x, list):
        return [_expression(v, col, cle) for v in x]
    return col(x) if isinstance(x, str) and cle in COLONNES else x


def _lues(x: Any) -> list[str]:
    vues: list[str] = []
    _expression(x, lambda c: vues.append(c) or c)
    return list(dict.fromkeys(vues))


def _traduire(mpd: dict, tables: dict[str, str], colonnes: dict[str, dict[str, str]]) -> dict:
    """Le même schéma, avec d'autres noms de tables et de colonnes. Les noms de contraintes ne changent pas."""
    m = copy.deepcopy(mpd)

    def col(t: str, c: str) -> str:
        return colonnes.get(t, {}).get(c, c)

    for t in m["tables"]:
        n = t["nom"]

        def ici(c: str, n: str = n) -> str:
            return col(n, c)
        t["nom"] = tables.get(n, n)
        for c in t["colonnes"]:
            c["nom"] = ici(c["nom"])
            if c.get("calcul"):
                c["calcul"] = _expression(c["calcul"], ici)
        for x in [t["cle_primaire"], *t["uniques"], *t["index"], *t["cles_etrangeres"]]:
            x["colonnes"] = [ici(c) for c in x["colonnes"]]
        for x in t["uniques"] + t.get("maximums", []):
            if x.get("condition"):
                x["condition"] = _expression(x["condition"], ici)
        for f in t["cles_etrangeres"]:
            f["colonnes_cibles"] = [col(f["table"], c) for c in f["colonnes_cibles"]]
            f["table"] = tables.get(f["table"], f["table"])
        for x in t.get("maximums", []):
            x.update(colonne=ici(x["colonne"]), cible=col(x["table"], x["cible"]), table=tables.get(x["table"], x["table"]))
        for k in t["checks"]:
            k["expression"] = _expression(k["expression"], ici)
        lectures = [(x, n) for x in t["transitions"]] + [(i, i["table"]) for x in t["transitions"] for i in x["interdit_si"]]
        lectures += [(v["condition"], v["condition"]["table"]) for v in t["verrous"]]
        for x, autre in lectures:
            x["colonne"] = col(autre, x["colonne"])
            if "liens" in x:
                x["liens"] = [[ici(p), col(autre, q)] for p, q in x["liens"]]
                x["table"] = tables.get(autre, autre)
        for v in t["verrous"]:
            v["colonnes_libres"] = [ici(c) for c in v["colonnes_libres"]]
    return m


# --- écriture, base par base ------------------------------------------------------
def _une_ligne(texte: str) -> str:
    return " ".join(str(texte).split()).replace("$(", "$ (")


class Ecriture:
    """PostgreSQL ; les autres bases ne redéfinissent que ce qui change."""
    ENTETE = ["Tout passe, ou rien : le script tient dans une transaction."]
    TRANSACTION = True

    def __init__(self, d: ModuleType, schema: str | None = None) -> None:
        self.d, self.q, self.schema = d, d.citer, schema

    def chaine(self, x: str) -> str:
        return "'" + _une_ligne(x).replace("'", "''") + "'"

    def retirer(self, u: Unite) -> list[str]:
        if u.genre == "trigger":
            return [f"DROP TRIGGER {u.nom} ON {u.table}", f"DROP FUNCTION {u.nom}()"]
        return [f"DROP INDEX {u.nom}" if u.genre == "index" else f"ALTER TABLE {u.table} DROP CONSTRAINT {u.nom}"]

    def renommer_table(self, t: str, a: str, b: str) -> str:
        return f"ALTER TABLE {t} RENAME TO {self.q(b)}"

    def renommer_colonne(self, t: str, a: str, b: str) -> str:
        return f"ALTER TABLE {t} RENAME COLUMN {self.q(a)} TO {self.q(b)}"

    def renommer_cle(self, t: str, a: str, b: str) -> list[str]:
        return [f"ALTER TABLE {t} RENAME CONSTRAINT {self.q(a)} TO {self.q(b)}"]

    def retirer_colonne(self, t: str, c: str) -> str:
        return f"ALTER TABLE {t} DROP COLUMN {self.q(c)}"

    def ajouter_colonne(self, t: str, fragment: str) -> str:
        return f"ALTER TABLE {t} ADD COLUMN {fragment}"

    def liberer(self, t: str, ancien: str, neuf: str | None) -> list[str]:
        """Ce qui empêcherait de modifier ou de retirer la colonne."""
        return []

    def physique(self, c: dict) -> str:
        return getattr(self.d, "type_affiche", self.d.type_catalogue)(c)

    def defaut(self, fragment: str, c: dict) -> str | None:
        return fragment.partition(" DEFAULT ")[2] if c["defaut"] else None

    def valeur(self, fragment: str, c: dict) -> str | None:
        """Ce que vaudra une colonne neuve pour les lignes déjà là ; None si ce n'est pas connu d'avance."""
        if c.get("calcul"):
            v = re.search(r" AS (.*) (?:PERSISTED|STORED|VIRTUAL)\b", fragment, re.S)[1]
        else:
            v = "NULL" if c["nullable"] else self.defaut(fragment, c)
        return v and self.typer(v, c)

    def typer(self, v: str, c: dict) -> str:
        return f"CAST({v} AS {self.physique(c)})"

    # --- état de départ
    def colonnes(self) -> str:
        """Lecture (t, c) des tables et colonnes de la base."""
        return ("SELECT table_name::text AS t, column_name::text AS c FROM information_schema.columns "
                "WHERE table_schema = current_schema()")

    def lire_repere(self) -> str:
        """Lecture (r) du repère laissé par la dernière migration."""
        lu = "obj_description(k.oid, 'pg_constraint')"
        return f"SELECT {lu} AS r FROM pg_constraint k WHERE k.connamespace = current_schema()::regnamespace AND {lu} LIKE 'sddm:%'"

    def poser_repere(self, repere: str, avant: tuple[str, str] | None, apres: tuple[str, str]) -> list[str]:
        """`avant` et `apres` : (table, clé primaire) qui portent l'ancien repère et le nouveau."""
        out = [f"COMMENT ON CONSTRAINT {avant[1]} ON {avant[0]} IS NULL"] if avant and avant != apres else []
        return [*out, f"COMMENT ON CONSTRAINT {apres[1]} ON {apres[0]} IS {self.chaine(repere)}"]

    def modifier_colonne(self, t: str, a: dict, b: dict, avant: str, apres: str) -> list[str]:
        """`avant` et `apres` : la définition complète, avec le nom final. `a` et `b` : la colonne neutre."""
        q, out = f"ALTER TABLE {t} ALTER COLUMN {self.q(b['nom'])}", []
        type_, x, y = self.physique(a) != self.physique(b), self.defaut(avant, a), self.defaut(apres, b)
        if x and (type_ or x != y):
            out.append(f"{q} DROP DEFAULT")
        if type_:
            out.append(f"{q} TYPE {self.physique(b)}")
        if a["nullable"] != b["nullable"]:
            out.append(f"{q} {'DROP' if b['nullable'] else 'SET'} NOT NULL")
        if y and (type_ or x != y):
            out.append(f"{q} SET DEFAULT {y}")
        if bool(a.get("numero_fourni")) != bool(b.get("numero_fourni")):
            out.append(f"{q} SET GENERATED {'BY DEFAULT' if b.get('numero_fourni') else 'ALWAYS'}")
        return out

    def commenter(self, avant: str | None, apres: str | None) -> list[str]:
        """Les deux instructions qui commentent le même élément, avec son nom final."""
        if apres is None:
            return [avant[:avant.index(" IS ")] + " IS ''"]
        return [apres]

    def suite(self, t: str, avant: str, apres: str) -> list[str]:
        raise ErreurProjet(f"{t} : options de table modifiées, non traduites")

    def longueur(self, c: str) -> str:
        return f"char_length({c})"

    def si(self, requete: str, message: str) -> str:
        return (f"DO $sddm$\nBEGIN\n    IF EXISTS ({requete}) THEN\n        RAISE EXCEPTION USING MESSAGE = "
                f"{self.chaine(message)};\n    END IF;\nEND;\n$sddm$;")

    def instruction(self, sql: str) -> str:
        return sql.rstrip(";") + ";"

    def debut(self) -> list[str]:
        return ["SET client_encoding = 'UTF8';\nBEGIN;" + (f"\nSET LOCAL search_path TO {self.q(self.schema)};" if self.schema else "")]

    def fin(self) -> list[str]:
        return ["COMMIT;"]

    def controles(self, blocs: list[str]) -> list[str]:
        return blocs


class EcritureSqlServer(Ecriture):
    ENTETE = ["À lancer avec : sqlcmd -b -I -i <ce fichier>, ou dans SSMS.",
              "Tout passe, ou rien : le script tient dans une transaction, annulée à la première erreur."]
    # Sans -b, sqlcmd continue après une erreur, et toutes n'annulent pas la transaction : c'est donc le script qui l'annule.
    GARDE = "GO\nIF @@ERROR <> 0 OR XACT_STATE() <> 1\nBEGIN\n    IF @@TRANCOUNT > 0 ROLLBACK;\n    SET NOEXEC ON;\nEND;\nGO"

    def chaine(self, x: str) -> str:
        return "N" + super().chaine(x)

    def retirer(self, u: Unite) -> list[str]:
        if u.genre == "trigger":
            return [f"DROP TRIGGER {u.table.rpartition('.')[0]}.{u.nom}"]
        return [f"DROP INDEX {u.nom} ON {u.table}"] if u.genre == "index" else super().retirer(u)

    def _renommer(self, quoi: str, b: str, genre: str) -> str:
        return (f"DECLARE @r INT;\nEXEC @r = sys.sp_rename {self.chaine(quoi)}, {self.chaine(b)}, N'{genre}';\nIF @r <> 0\n"
                f"    THROW 50002, {self.chaine(f'renommage de {quoi} en {b} refusé')}, 1")

    def _nom_schema(self) -> str:
        return self.chaine(self.schema or "dbo")

    def colonnes(self) -> str:
        return f"SELECT TABLE_NAME AS t, COLUMN_NAME AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = {self._nom_schema()}"

    def lire_repere(self) -> str:
        return ("SELECT CAST(value AS NVARCHAR(100)) AS r FROM sys.extended_properties WHERE class = 3 "
                f"AND major_id = SCHEMA_ID({self._nom_schema()}) AND name = N'sddm_repere'")

    def poser_repere(self, repere: str, avant: tuple[str, str] | None, apres: tuple[str, str]) -> list[str]:
        suite = f"N'sddm_repere', {self.chaine(repere)}, N'SCHEMA', {self._nom_schema()}"
        return [f"IF EXISTS ({self.lire_repere()})\n    EXEC sys.sp_updateextendedproperty {suite};\nELSE\n    EXEC sys.sp_addextendedproperty {suite}"]

    def renommer_table(self, t: str, a: str, b: str) -> str:
        return self._renommer(t, b, "OBJECT")

    def renommer_colonne(self, t: str, a: str, b: str) -> str:
        return self._renommer(f"{t}.{self.q(a)}", b, "COLUMN")

    def renommer_cle(self, t: str, a: str, b: str) -> list[str]:
        return [self._renommer(f"{t.rpartition('.')[0]}.{self.q(a)}", b, "OBJECT")]

    def ajouter_colonne(self, t: str, fragment: str) -> str:
        return f"ALTER TABLE {t} ADD {fragment}"

    def liberer(self, t: str, ancien: str, neuf: str | None) -> list[str]:
        base, _, contrainte = ancien.partition(" CONSTRAINT ")
        if not contrainte or neuf is not None and ancien == neuf:
            return []
        return [f"ALTER TABLE {t} DROP CONSTRAINT {re.match(NOM, contrainte)[0]}"]

    def modifier_colonne(self, t: str, a: dict, b: dict, avant: str, apres: str) -> list[str]:
        (x, _, _), (y, _, defaut) = avant.partition(" CONSTRAINT "), apres.partition(" CONSTRAINT ")
        out = [f"ALTER TABLE {t} ALTER COLUMN {y}"] if x != y else []
        return out + ([f"ALTER TABLE {t} ADD CONSTRAINT {defaut} FOR {self.q(b['nom'])}"] if defaut else [])

    def commenter(self, avant: str | None, apres: str | None) -> list[str]:
        if apres is None:
            ou = re.search(r"N'SCHEMA', N'[^']*', N'TABLE', N'[^']*'(?:, N'COLUMN', N'[^']*')?\Z", avant)[0]
            return [f"EXEC sys.sp_dropextendedproperty N'MS_Description', {ou}"]
        return [apres.replace("sp_addextendedproperty", "sp_updateextendedproperty", 1) if avant else apres]

    def longueur(self, c: str) -> str:
        return f"(DATALENGTH({c}) / 2)"

    def si(self, requete: str, message: str) -> str:
        return f"IF EXISTS ({requete})\n    THROW 50001, {self.chaine(message)}, 1;\n{self.GARDE}"

    def instruction(self, sql: str) -> str:
        return f"{sql.rstrip(';')};\n{self.GARDE}"

    def debut(self) -> list[str]:
        return ["SET ANSI_NULLS, ANSI_PADDING, ANSI_WARNINGS, ARITHABORT, CONCAT_NULL_YIELDS_NULL, QUOTED_IDENTIFIER ON;\n"
                "SET NUMERIC_ROUNDABORT OFF;\nSET NOCOUNT ON;\nSET XACT_ABORT ON;\nGO\nBEGIN TRANSACTION;\nGO"]

    def fin(self) -> list[str]:
        return ["COMMIT;\nGO\nSET NOEXEC OFF;\nGO"]


class EcritureMysql(Ecriture):
    ENTETE = ["À lancer avec : mysql ma_base < <ce fichier>, sans --force. Il s'arrête à la première erreur.",
              "MySQL valide chaque instruction de structure aussitôt : en cas d'erreur après les contrôles, la base reste "
              "à moitié modifiée. SAUVEGARDEZ-LA d'abord, et arrêtez l'application.",
              "S'il s'arrête sur un contrôle, il ne laisse que la procédure sddm_controle, sans effet : le lancement suivant la remplace."]
    TRANSACTION = False

    def chaine(self, x: str) -> str:
        return "'" + _une_ligne(x).replace("\\", "\\\\").replace("'", "''") + "'"

    def retirer(self, u: Unite) -> list[str]:
        if u.genre == "trigger":
            return [f"DROP TRIGGER {u.nom}"]
        return [f"ALTER TABLE {u.table} DROP {({'fk': 'FOREIGN KEY', 'check': 'CHECK'}).get(u.genre, 'INDEX')} {u.nom}"]

    def renommer_table(self, t: str, a: str, b: str) -> str:
        return f"RENAME TABLE {t} TO {self.q(b)}"

    def renommer_cle(self, t: str, a: str, b: str) -> list[str]:
        return []       # la clé primaire n'a pas de nom dans MySQL

    def defaut(self, fragment: str, c: dict) -> str | None:
        v = super().defaut(fragment, c)
        return v and re.sub(r" COMMENT '(?:[^'\\]|\\.|'')*'\Z", "", v)

    def typer(self, v: str, c: dict) -> str:
        return v

    def colonnes(self) -> str:
        return "SELECT TABLE_NAME AS t, COLUMN_NAME AS c FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE()"

    def lire_repere(self) -> str:
        return ("SELECT ROUTINE_COMMENT AS r FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA = DATABASE() "
                "AND ROUTINE_NAME = 'sddm_repere'")

    def poser_repere(self, repere: str, avant: tuple[str, str] | None, apres: tuple[str, str]) -> list[str]:
        return ["DROP PROCEDURE IF EXISTS sddm_repere", f"CREATE PROCEDURE sddm_repere() COMMENT {self.chaine(repere)} SELECT {self.chaine(repere)}"]

    def modifier_colonne(self, t: str, a: dict, b: dict, avant: str, apres: str) -> list[str]:
        return [f"ALTER TABLE {t} MODIFY COLUMN {apres}"] if avant != apres else []

    def suite(self, t: str, avant: str, apres: str) -> list[str]:
        (x, _, _), (y, _, commentaire) = avant.partition(" COMMENT="), apres.partition(" COMMENT=")
        return [f"ALTER TABLE {t} COMMENT={commentaire}"] if x == y else super().suite(t, avant, apres)

    def si(self, requete: str, message: str) -> str:
        court = message if len(message) <= 128 else message[:127] + "…"
        return (f"    IF EXISTS ({requete}) THEN\n        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = {self.chaine(court)};\n"
                "    END IF;")

    def instruction(self, sql: str) -> str:
        return f"DELIMITER $$\n{sql}$$\nDELIMITER ;" if sql.startswith("CREATE TRIGGER") else super().instruction(sql)

    def debut(self) -> list[str]:
        return [f"SET NAMES utf8mb4 COLLATE {self.d.COLLATION};\nSET SESSION sql_mode = '{self.d.MODE}';"]

    def fin(self) -> list[str]:
        return []

    def controles(self, blocs: list[str]) -> list[str]:
        if not blocs:
            return []
        return ["DROP PROCEDURE IF EXISTS sddm_controle;\nDELIMITER $$\nCREATE PROCEDURE sddm_controle()\nBEGIN", *blocs,
                "END$$\nDELIMITER ;\nCALL sddm_controle();\nDROP PROCEDURE sddm_controle;"]


class EcritureOracle(Ecriture):
    ENTETE = ["À lancer dans SQL*Plus ou SQLcl, fichier en UTF-8 (NLS_LANG=.AL32UTF8).",
              "Oracle valide chaque instruction de structure aussitôt : en cas d'erreur après les contrôles, la base reste "
              "à moitié modifiée. SAUVEGARDEZ-LA d'abord, et arrêtez l'application."]
    TRANSACTION = False

    def retirer(self, u: Unite) -> list[str]:
        return [f"DROP TRIGGER {u.nom}"] if u.genre == "trigger" else super().retirer(u)

    def renommer_cle(self, t: str, a: str, b: str) -> list[str]:
        return [*super().renommer_cle(t, a, b), f"ALTER INDEX {self.q(a)} RENAME TO {self.q(b)}"]

    def ajouter_colonne(self, t: str, fragment: str) -> str:
        return f"ALTER TABLE {t} ADD ({fragment})"

    def defaut(self, fragment: str, c: dict) -> str | None:
        v = super().defaut(fragment, c)
        return v and v.removesuffix(" NOT NULL")

    def colonnes(self) -> str:
        return "SELECT TABLE_NAME AS t, COLUMN_NAME AS c FROM USER_TAB_COLUMNS"

    def lire_repere(self) -> str:
        return "SELECT REGEXP_SUBSTR(TEXT, 'sddm:[0-9a-f]+') AS r FROM USER_SOURCE WHERE NAME = 'SDDM_REPERE' AND TEXT LIKE '%sddm:%'"

    def poser_repere(self, repere: str, avant: tuple[str, str] | None, apres: tuple[str, str]) -> list[str]:
        return [f"CREATE OR REPLACE PROCEDURE SDDM_REPERE AS BEGIN NULL; /* {repere} */ END;"]

    def modifier_colonne(self, t: str, a: dict, b: dict, avant: str, apres: str) -> list[str]:
        x, y = (self.defaut(f, c) or "NULL" for f, c in ((avant, a), (apres, b)))
        parties = [self.physique(b)] if self.physique(a) != self.physique(b) else []
        parties += [f"DEFAULT {y}"] if x != y else []
        if bool(a.get("numero_fourni")) != bool(b.get("numero_fourni")):
            parties.append(f"GENERATED {'BY DEFAULT' if b.get('numero_fourni') else 'ALWAYS'} AS IDENTITY")
        parties += [("" if b["nullable"] else "NOT ") + "NULL"] if a["nullable"] != b["nullable"] else []
        return [f"ALTER TABLE {t} MODIFY ({self.q(b['nom'])} {' '.join(parties)})"] if parties else []

    def longueur(self, c: str) -> str:
        return f"LENGTH({c})"

    def si(self, requete: str, message: str) -> str:
        return (f"DECLARE\n  v_n PLS_INTEGER;\nBEGIN\n  SELECT COUNT(*) INTO v_n FROM ({requete});\n  IF v_n > 0 THEN\n"
                f"    RAISE_APPLICATION_ERROR(-20003, {self.chaine(message)});\n  END IF;\nEND;\n/")

    def instruction(self, sql: str) -> str:
        return f"{sql}\n/\nSHOW ERRORS" if re.match(r"CREATE OR REPLACE (TRIGGER|PROCEDURE)", sql) else super().instruction(sql)

    def debut(self) -> list[str]:
        return ["SET DEFINE OFF\nSET SQLBLANKLINES ON\nWHENEVER SQLERROR EXIT FAILURE ROLLBACK"]

    def fin(self) -> list[str]:
        return []


ECRITURES = {"sqlserver": EcritureSqlServer, "postgresql": Ecriture, "mysql": EcritureMysql, "oracle": EcritureOracle}


@dataclass
class Reprise:
    """Un lien qui change de place : une colonne devient une table, l'inverse, ou la colonne passe de l'autre côté."""
    rel: str
    a: dict                 # table qui portait le lien
    b: dict                 # table qui le porte maintenant
    ca: dict[str, str]      # entité -> colonne, dans a
    cb: dict[str, str]
    neuve: bool             # b est une table créée pour ce lien
    copies: list[tuple[str, str]] = field(default_factory=list)     # (colonne de a, colonne de b)
    manquent: list[str] = field(default_factory=list)               # colonnes obligatoires que rien ne remplit


def _lien(mpd: dict, rel: str) -> tuple[dict, dict[str, str], bool] | None:
    """(table, {entité: colonne}, le lien a sa propre table) ; None si on ne peut pas nommer les deux côtés sans ambiguïté."""
    par = {t["nom"]: t["origine"] for t in mpd["tables"]}
    trouves = [(t, f) for t in mpd["tables"] for f in t["cles_etrangeres"] if f["origine"] == rel]
    tables = {t["origine"]: t for t, _ in trouves}
    if len(tables) != 1:
        return None
    (origine, t), = tables.items()
    cols = {par[f["table"]]: f["colonnes"][0] for _, f in trouves}
    if origine != rel:
        cols = {origine: t["cle_primaire"]["colonnes"][0], **cols}
    return (t, cols, origine == rel) if len(cols) == 2 and len(trouves) == (2 if origine == rel else 1) else None


def _trouver_reprises(ancien: dict, nouveau: dict) -> tuple[list[Reprise], list[str]]:
    """Liens à recopier, et liens déplacés que l'on ne sait pas recopier."""
    out, perdus = [], []
    porte = [{f["origine"]: t["origine"] for t in m["tables"] for f in t["cles_etrangeres"] if f["origine"].startswith("REL-")} for m in (ancien, nouveau)]
    for rel in sorted(porte[0].keys() & porte[1].keys()):
        if porte[0][rel] == porte[1][rel]:
            continue
        x, y = _lien(ancien, rel), _lien(nouveau, rel)
        if x is None or y is None or x[1].keys() != y[1].keys():
            perdus.append(rel)
            continue
        r = Reprise(rel, x[0], y[0], x[1], y[1], y[2])
        if r.neuve:
            r.copies = [(r.ca[e], c) for e, c in r.cb.items()]
            vieilles = {c["origine"]: c for c in r.a["colonnes"] if (c["origine"] or "").startswith("ATT-")}
            for c in r.b["colonnes"]:
                v = vieilles.get(c["origine"])
                if c["nom"] in r.cb.values() or c.get("calcul"):
                    continue
                if v and _type(v) == _type(c) and (c["nullable"] or not v["nullable"]):
                    r.copies.append((v["nom"], c["nom"]))
                elif not c["nullable"] and c["defaut"] is None:
                    r.manquent.append(c["nom"])
        else:
            autre, = r.cb.keys() - {r.b["origine"]}
            r.copies = [(r.ca[autre], r.cb[autre])]
        out.append(r)
    return out, perdus


def _net(x: dict) -> dict:
    return {k: v for k, v in x.items() if k not in ("nom", "justifie_par")}


def repere(mpd: dict) -> str:
    """Marque d'une structure : ce que la base contient, sans l'ordre, les commentaires ni les justifications.

    L'élément du modèle derrière chaque nom en fait partie : deux colonnes pareilles qui échangent leurs noms sont un changement."""
    def net(x: Any) -> Any:
        if isinstance(x, dict):
            return {k: net(v) for k, v in x.items() if k not in ("origine", "patte", "commentaire", "justifie_par") and v not in (None, [])}
        return [net(v) for v in x] if isinstance(x, list) else x
    tables = []
    for x in mpd["tables"]:
        t = net(x)
        t["colonnes"] = [{**c, "element": [k for k in _cle_colonne(mpd, x, y)[:3] if k]} for c, y in zip(t["colonnes"], x["colonnes"])]
        t["element"] = x["origine"]
        tables.append({k: sorted(v, key=lambda o: o["nom"]) if isinstance(v, list) else v for k, v in t.items()})
    return "sddm:" + empreinte(sorted(tables, key=lambda t: t["nom"]))[:16]


# --- plan --------------------------------------------------------------------------
class Plan:
    def __init__(self, d: ModuleType, ancien: dict, nouveau: dict) -> None:
        self.d, self.ancien, self.nouveau = d, ancien, nouveau
        self.e = ECRITURES[d.NOM](d, next((t["schema"] for t in nouveau["tables"] if t.get("schema")), None))
        self.changements: list[str] = []
        self.infos: list[str] = []
        self.ordres: list[str] = []
        self.blocs: list[tuple[str, str, str]] = []     # (ACCORD, REMPLIR ou CONTROLE, phrase, requête)
        self.etapes: list[str] = []
        self.a_remplir: set[str] = set()                # tables, par leur ancien nom
        refus: list[str] = []
        self.paires, self.retirees, self.creees = _apparier(ancien, nouveau, refus)
        self._champs_inconnus(refus)
        for p in self.paires:
            self._cle_primaire(p, refus)
            for a, b in p.colonnes:
                self._conversion(p, a, b, refus)
        if refus:
            raise ErreurProjet("migration non traduite : " + " ; ".join(refus))
        self.reprises, self.liens_perdus = _trouver_reprises(ancien, nouveau)
        self._scripts()
        self._risques()
        self._operations()
        self.verrous = [f"VERROU {i} : {x}" for i, x in enumerate(verrous.signaler(self), 1)]

    # --- refus ---------------------------------------------------------------
    def _champs_inconnus(self, refus: list[str]) -> None:
        def verifier(ou: str, a: dict, b: dict, connus) -> None:
            for k in sorted((a.keys() | b.keys()) - set(connus)):
                if (a.get(k) or None) != (b.get(k) or None):
                    refus.append(f"{ou} : le changement de « {k} » n'est pas encore pris en charge")
        verifier("schéma", self.ancien, self.nouveau, CHAMPS_MPD)
        ou = [next((t["schema"] for t in m["tables"] if t.get("schema")), None) for m in (self.ancien, self.nouveau)]
        if self.ancien["tables"] and self.nouveau["tables"] and ou[0] != ou[1]:
            refus.append(f"les tables changent de schéma ({ou[0] or 'celui de la base'} -> {ou[1] or 'celui de la base'}), ce qui n'est pas pris en charge")
        classements = set()
        for p in self.paires:
            verifier(p.b["nom"], p.a, p.b, CHAMPS_TABLE | {"schema"})
            for a, b in p.colonnes:
                ici = f"{p.b['nom']}.{b['nom']}"
                verifier(ici, a, b, CHAMPS_COLONNE)
                verifier(ici, a["type"], b["type"], (*CHAMPS_TYPE, "classement"))
                if a["type"]["base"] == b["type"]["base"] and a["type"].get("classement") != b["type"].get("classement"):
                    classements.add((a["type"].get("classement"), b["type"].get("classement")))
                if a["auto"] != b["auto"]:
                    refus.append(f"{ici} : passer d'un numéro automatique à une valeur fournie, ou l'inverse, n'est pas pris en charge")
                if bool(a.get("calcul")) != bool(b.get("calcul")):
                    refus.append(f"{ici} : passer d'une donnée saisie à une donnée calculée par la base, ou l'inverse, n'est pas pris en charge ; "
                                 "crée une autre donnée")
            for c in p.ajoutees:
                if self.d.NOM == "mysql" and "uuid" in str((c["defaut"] or {}).get("fonction")):
                    refus.append(f"{p.b['nom']}.{c['nom']} : MySQL refuse d'ajouter à une table existante une colonne dont la valeur par défaut est un "
                                 "UUID généré (erreur 1674) ; garde la clé simple pour cette table, ou reprends ses lignes dans une base neuve")
        refus += [f"le classement des textes change ({a or 'habituel'} -> {b or 'habituel'}), ce qui n'est pas pris en charge : des valeurs "
                  "aujourd'hui différentes pourraient devenir égales" for a, b in sorted(classements, key=str)]

    def _cle_primaire(self, p: Paire, refus: list[str]) -> None:
        noms = {a["nom"]: b["nom"] for a, b in p.colonnes}
        if [noms.get(c) for c in p.a["cle_primaire"]["colonnes"]] != p.b["cle_primaire"]["colonnes"]:
            refus.append(f"{p.b['nom']} : la clé primaire change de colonnes, ce qui n'est pas pris en charge")
        for a, b in p.colonnes:
            if b["origine"] is None and b["nom"] in p.b["cle_primaire"]["colonnes"] and _type(a) != _type(b):
                refus.append(f"{p.b['nom']}.{b['nom']} : la clé primaire change de type ({a['type']['base']} -> "
                             f"{b['type']['base']}), ce qui n'est pas pris en charge")

    def _conversion(self, p: Paire, a: dict, b: dict, refus: list[str]) -> None:
        """Type changé : sans risque, contrôlé avant, ou refusé."""
        x, y = a["type"], b["type"]
        if _type(a) == _type(b):
            return
        ici, q, t = f"{p.b['nom']}.{b['nom']}", self.d.citer(a["nom"]), p.a
        genres = [re.match(r"[\w ]+", self.e.physique(c))[0].strip() for c in (a, b)]
        oracle, trajet = self.d.NOM == "oracle", (x["base"], y["base"])

        def non(pourquoi: str) -> None:
            refus.append(f"{ici} : passage de {_type_dit(x)} à {_type_dit(y)} non pris en charge, {pourquoi}")

        def controler(condition: str, quoi: str) -> None:
            self.bloc("CONTROLE", f"{t['nom']}.{a['nom']} : {quoi}", t, f"{q} IS NOT NULL AND {condition}")

        if trajet in (("texte", "texte"), ("binaire", "binaire")):
            if oracle and genres[0] != genres[1]:
                return non(f"Oracle ne transforme pas {genres[0]} en {genres[1]}")
            if not y["longueur"] or x["longueur"] and x["longueur"] <= y["longueur"]:
                return
            if trajet[0] == "binaire":
                return non("un contenu binaire ne se raccourcit pas")
            return controler(f"{self.e.longueur(q)} > {int(y['longueur'])}", f"des textes dépassent {int(y['longueur'])} caractères")
        if trajet == ("entier", "grand_entier") or trajet == ("date", "date_heure"):
            return
        if trajet == ("grand_entier", "entier") and not oracle:
            return controler(f"({q} > 2147483647 OR {q} < -2147483648)", "des nombres dépassent 32 bits")
        if y["base"] == "decimal" and x["base"] in ("entier", "grand_entier", "decimal"):
            ea, eb = int(x["echelle"] or 0), int(y["echelle"] or 0)
            ia = {"entier": 10, "grand_entier": 19}.get(x["base"]) or int(x["precision"] or 18) - ea
            ib = int(y["precision"] or 18) - eb
            if oracle and (ib < ia or eb < ea):
                return non("Oracle ne réduit un nombre que dans une colonne vide")
            if ib < ia:
                controler(f"ABS({q}) >= {10 ** ib}", f"des nombres ont plus de {ib} chiffres avant la virgule")
            if eb < ea:
                controler(f"{q} <> ROUND({q}, {eb})", f"des nombres ont plus de {eb} décimales et seraient arrondis")
            return
        non("aucune conversion sûre n'est connue")

    # --- lecture des deux schémas ------------------------------------------------
    def _scripts(self) -> None:
        """L'ancien, l'ancien avec les noms du nouveau, le nouveau, et le nouveau avec les noms de l'ancien."""
        self.noms = {p.a["nom"]: p.b["nom"] for p in self.paires}
        self.cols = {p.a["nom"]: {a["nom"]: b["nom"] for a, b in p.colonnes} for p in self.paires}
        aller = {**self.noms, **{t["nom"]: f"sddm_retire_{i}" for i, t in enumerate(self.retirees)}}
        aller_cols = {p.a["nom"]: {**self.cols[p.a["nom"]], **{c["nom"]: f"sddm_retire_{i}" for i, c in enumerate(p.retirees)}}
                      for p in self.paires}
        retour = {**{b: a for a, b in self.noms.items()}, **{t["nom"]: f"sddm_neuf_{i}" for i, t in enumerate(self.creees)}}
        retour_cols = {p.b["nom"]: {**{b["nom"]: a["nom"] for a, b in p.colonnes},
                                    **{c["nom"]: f"sddm_neuf_{i}" for i, c in enumerate(p.ajoutees)}} for p in self.paires}
        # Une colonne ajoutée se crée d'abord vide si aucune valeur n'est due aux lignes présentes, ou s'il en manque une.
        prov = copy.deepcopy(self.nouveau)
        for p in self.paires:
            t = next(t for t in prov["tables"] if t["nom"] == p.b["nom"])
            for c in t["colonnes"]:
                if any(c["nom"] == x["nom"] for x in p.ajoutees) and not c.get("calcul") and (c["nullable"] or c["defaut"] is None):
                    c["nullable"], c["defaut"] = True, None
        self.trad = _traduire(self.ancien, aller, aller_cols)
        self.inverse = _traduire(self.nouveau, retour, retour_cols)
        try:
            self.sa, self.st, self.sb, self.sr, self.sp = (lire_script(self.d, m) for m in (
                self.ancien, self.trad, self.nouveau, self.inverse, prov))
        except (KeyError, StopIteration, ValueError, TypeError, AttributeError) as exc:
            raise ErreurProjet(f"migration non traduite : un élément du schéma n'est pas reconnu ({exc})") from exc
        if self.sa.autres != self.sb.autres:
            x = next(iter([y for y in self.sa.autres + self.sb.autres if y not in self.sa.autres or y not in self.sb.autres]), "ordre")
            raise ErreurProjet(f"migration non traduite : instruction non reconnue : {_une_ligne(x)[:100]}")
        self._place_des_retraits()
        self.recalculees = {p.a["nom"]: self._recalculees(p) for p in self.paires}

    def _place_des_retraits(self) -> None:
        """Ce qui disparaît reste jusqu'à la fin. Il ne change de nom que si le nouveau schéma veut le sien."""
        pris = {t["nom"].lower() for t in self.nouveau["tables"]}
        self.reste_t = {t["nom"]: f"sddm_retire_{i}" if t["nom"].lower() in pris else t["nom"] for i, t in enumerate(self.retirees)}
        self.reste_c = {}
        for p in self.paires:
            ici = {c["nom"].lower() for c in p.b["colonnes"]}
            self.reste_c[p.a["nom"]] = {c["nom"]: f"sddm_retire_{i}" if c["nom"].lower() in ici else c["nom"] for i, c in enumerate(p.retirees)}

    def _recalculees(self, p: Paire) -> list[tuple[dict, dict]]:
        """Colonnes calculées à refaire : la base ne change ni la formule, ni une donnée qu'elle lit. Rien n'est perdu."""
        change = {a["nom"] for a, b in p.colonnes if a["nom"] != b["nom"] or a["nullable"] != b["nullable"] or _type(a) != _type(b)}
        vieux = {c["nom"]: c for t in self.trad["tables"] if t["origine"] == p.a["origine"] for c in t["colonnes"]}
        return [(a, b) for a, b in p.colonnes if a.get("calcul") and (
            a["nom"] in change or change & set(calcul.donnees(a["calcul"])) or vieux[b["nom"]]["calcul"] != b["calcul"])]

    # --- ce qui peut perdre des données ou échouer ---------------------------------
    def bloc(self, genre: str, phrase: str, t: dict, condition: str | None, requete: str | None = None) -> None:
        # Le nom complet de la table n'est connu qu'une fois les scripts lus : il est posé à l'écriture.
        self.blocs.append((genre, phrase, requete or f"SELECT 1 AS n FROM \0{t['nom']}\0" + (f" WHERE {condition}" if condition else "")))

    def _requete(self, r: str) -> str:
        return re.sub("\0(.+?)\0", lambda m: self.sa.tables[m[1]].cite, r)

    def _risques(self) -> None:
        q = self.d.citer
        ailleurs = {c["origine"]: t["nom"] for t in self.nouveau["tables"] for c in t["colonnes"] if re.match("ATT-|REL-", c["origine"] or "")}
        for t in self.creees:
            ailleurs.setdefault(t["origine"], t["nom"])
        repris = {r.rel: r for r in self.reprises}

        def suite(origine: str | None, quoi: str) -> str:
            return f" ; {origine} est maintenant dans {ailleurs[origine]}, {quoi} ne sont pas reprises sauf si vous l'écrivez à l'endroit indiqué plus bas" \
                if origine in ailleurs else ""
        for t in self.retirees:
            self.changements.append(f"table {t['nom']} supprimée")
            r = repris.get(t["origine"])
            if r is None:
                self.bloc("ACCORD", f"la table {t['nom']} et toutes ses lignes seront supprimées{suite(t['origine'], 'ses lignes')}", t, None)
            elif perdues := [c["nom"] for c in t["colonnes"] if c["nom"] not in r.ca.values() and not c.get("calcul")]:
                self.bloc("ACCORD", f"la table {t['nom']} sera supprimée : ses liens sont repris dans {r.b['nom']}, mais pas les valeurs de "
                                    f"{', '.join(perdues)}", t, None)
        self.changements += [f"table {t['nom']} créée" for t in self.creees]
        for p in self.paires:
            a, b = p.a, p.b
            if a["nom"] != b["nom"]:
                self.changements.append(f"table {a['nom']} renommée en {b['nom']}")
            for c in p.retirees:
                self.changements.append(f"colonne {a['nom']}.{c['nom']} supprimée")
                r = repris.get(c["origine"])
                if c.get("calcul") or r and not r.manquent:
                    continue        # calculée ou recopiée : rien n'est perdu
                self.bloc("ACCORD", f"les valeurs de {a['nom']}.{c['nom']} seront supprimées" + (
                    f" ; elles ne sont reprises dans {r.b['nom']} que par l'instruction à écrire" if r else suite(c["origine"], "ses valeurs")),
                    a, f"{q(c['nom'])} IS NOT NULL")
            for c in p.ajoutees:
                self._ajoutee(p, c, any(not r.neuve and r.b is b and c["nom"] == r.copies[0][1] for r in self.reprises))
            for x, y in p.colonnes:
                self._changee(p, x, y)
            self._nouvelles_regles(p)
            self._regles_d_etat(p)
            self._ordre(p)
        for r in self.reprises:
            self._reprendre(r)

    def _ajoutee(self, p: Paire, c: dict, reprise: bool) -> None:
        ici = f"{p.b['nom']}.{c['nom']}"
        self.changements.append(f"colonne {ici} ajoutée" + (", calculée par la base" if c.get("calcul") else ""))
        if c["auto"]:
            raise ErreurProjet(f"migration non traduite : {ici}, numéro automatique ajouté à une table existante")
        if c.get("calcul") or reprise:
            return
        if not c["nullable"] and c["defaut"] is None:
            self.a_remplir.add(p.a["nom"])
            self.bloc("REMPLIR", f"{ici} est obligatoire et sans valeur pour les lignes de {p.a['nom']}", p.a, None)
        elif c["defaut"] is not None:
            self.infos.append(f"{ici} : les lignes déjà présentes " + (
                "restent vides, la valeur par défaut ne joue que pour les suivantes" if c["nullable"] else "reçoivent la valeur par défaut"))

    def _changee(self, p: Paire, x: dict, y: dict) -> None:
        q, a, ici = self.d.citer, p.a, f"{p.b['nom']}.{y['nom']}"
        if x["nom"] != y["nom"]:
            self.changements.append(f"colonne {a['nom']}.{x['nom']} renommée en {ici}")
        if _type(x) != _type(y):
            self.changements.append(f"{ici} : {_type_dit(x['type'])} devient {_type_dit(y['type'])}")
        if x["nullable"] != y["nullable"]:
            self.changements.append(f"{ici} devient {'facultative' if y['nullable'] else 'obligatoire'}")
            if not y["nullable"]:
                self.bloc("CONTROLE", f"{a['nom']}.{x['nom']} devient obligatoire, mais des lignes sont vides", a, f"{q(x['nom'])} IS NULL")
        if x["defaut"] != y["defaut"]:
            self.changements.append(f"{ici} : la valeur par défaut change, pour les prochaines lignes seulement")
        if bool(x.get("numero_fourni")) != bool(y.get("numero_fourni")) and self.d.NOM in ("postgresql", "oracle"):
            self.changements.append(f"{ici} : le numéro automatique " + ("peut aussi être fourni" if y.get("numero_fourni") else "ne peut plus être fourni"))
        if (x, y) in self.recalculees[a["nom"]]:
            self.changements.append(f"{ici} est recalculée par la base : {calcul.lisible(y['calcul'])}")

    def _reprendre(self, r: Reprise) -> None:
        """Ce qui empêcherait de recopier les liens, jugé sur l'ancienne place."""
        q, a, b = self.d.citer, r.a, r.b
        table = f"\0{a['nom']}\0"
        seules = [k["colonnes"] for k in [a["cle_primaire"], *a["uniques"]] if not k.get("condition")]
        cles = [k for k in [b["cle_primaire"], *b["uniques"]] if not k.get("condition")]
        vers = {c: v for v, c in r.copies}
        remplies = " AND ".join(f"{q(c)} IS NOT NULL" for c in r.ca.values())

        def plusieurs(col: str, n: int, phrase: str) -> None:
            if [col] not in seules or n > 1:
                self.bloc("CONTROLE", phrase, a, None, f"SELECT 1 AS n FROM {table} WHERE {remplies} GROUP BY {q(col)} HAVING COUNT(*) > {n}")
        if r.neuve:
            if r.manquent:
                self.a_remplir.add(a["nom"])
                self.bloc("REMPLIR", f"{b['nom']} reçoit les liens de {a['nom']}, mais rien ne donne {', '.join(r.manquent)}", a, remplies)
        else:
            sienne, (vient, col) = r.ca[b["origine"]], r.copies[0]
            plusieurs(sienne, 1, f"plusieurs liens de {a['nom']} pour une même ligne de {b['nom']}, alors que {b['nom']}.{col} n'en garde qu'un")
            c = next(c for c in b["colonnes"] if c["nom"] == col)
            p = next(p for p in self.paires if p.b is b)
            if not c["nullable"]:
                self.a_remplir.add(p.a["nom"])
                cle = q(p.a["cle_primaire"]["colonnes"][0])
                self.bloc("REMPLIR", f"{b['nom']}.{col} est obligatoire, mais des lignes de {p.a['nom']} n'ont aucun lien", a, None,
                          f"SELECT 1 AS n FROM \0{p.a['nom']}\0 z WHERE NOT EXISTS (SELECT 1 FROM {table} o WHERE o.{q(sienne)} = z.{cle})")
        for k in cles:
            if len(k["colonnes"]) == 1 and k["colonnes"][0] in vers:
                plusieurs(vers[k["colonnes"][0]], 1, f"{b['nom']} : {k['colonnes'][0]} doit être unique, mais des liens de {a['nom']} sont en double")
        for m in b.get("maximums", []) if r.neuve else []:
            if m.get("condition") or m["colonne"] not in vers:
                self.infos.append(f"{b['nom']} : au plus {m['max']} lignes par {m['colonne']}, non vérifié pour les liens recopiés")
            else:
                plusieurs(vers[m["colonne"]], m["max"], f"{b['nom']} : plus de {m['max']} liens pour un même {m['colonne']}")
        self.infos.append(f"les liens de {a['nom']} sont recopiés dans {b['nom']} avant la suppression de l'ancienne place" if not r.manquent else
                          f"les liens de {a['nom']} sont encore lisibles à l'endroit où remplir {b['nom']}")

    def _source(self, p: Paire, neuves: set[str]) -> str | None:
        """L'ancienne table, avec les colonnes neuves telles que les lignes présentes les recevront. None : pas connu d'avance."""
        if not neuves:
            return f"\0{p.a['nom']}\0"
        champs = []
        reprises = {c for r in self.reprises if r.b is p.b for _, c in r.copies}
        lue = self.sr.tables[p.a["nom"]].colonnes
        for i, c in enumerate(p.ajoutees):
            if c["nom"] in neuves:
                v = None if c["nom"] in reprises else self.e.valeur(lue[f"sddm_neuf_{i}"], c)
                if v is None or c.get("calcul") and "sddm_neuf_" in v:
                    return None
                champs.append(f"{v} AS {self.d.citer(f'sddm_neuf_{i}')}")
        return f"(SELECT z.*, {', '.join(champs)} FROM \0{p.a['nom']}\0 z) x"

    def _nouvelles_regles(self, p: Paire) -> None:
        d, a, b, q = self.d, p.a, p.b, self.d.citer
        trad, inv = (next(t for t in m["tables"] if t["origine"] == b["origine"]) for m in (self.trad, self.inverse))
        neuves = {c["nom"]: c for c in p.ajoutees}
        vers = {y["nom"]: x["nom"] for x, y in p.colonnes} | {c["nom"]: f"sddm_neuf_{i}" for i, c in enumerate(p.ajoutees)}
        refaites = {y["nom"] for x, y in self.recalculees[a["nom"]] if next(c for c in trad["colonnes"] if c["nom"] == y["nom"])["calcul"] != y["calcul"]}
        tenues = [(set(u["colonnes"]), u.get("condition")) for u in [trad["cle_primaire"], *trad["uniques"]]]
        for u, ur in zip(b["uniques"], inv["uniques"]):
            cols, si = set(u["colonnes"]), u.get("condition")
            if any(x <= cols and c in (None, si) for x, c in tenues):
                continue
            quoi = f"{b['nom']} : {', '.join(u['colonnes'])} doit être unique" + (f" {self._quand(si)}" if si else "")
            self.changements.append(f"nouvelle unicité {quoi}")
            ajout = [neuves[c] for c in u["colonnes"] if c in neuves]
            if any(c["nom"] == y for r in self.reprises if r.b is b for _, y in r.copies for c in ajout) and len(cols) == 1:
                continue        # jugée sur l'ancienne place du lien
            if any(c["nullable"] and not c.get("calcul") or "uuid" in str((c["defaut"] or {}).get("fonction")) for c in ajout) and not any(
                    c["nom"] == y for r in self.reprises if r.b is b for _, y in r.copies for c in ajout):
                continue        # vide ou différente sur chaque ligne présente : aucun doublon possible
            source = self._source(p, neuves.keys() & (cols | set(_lues(si or {}))))
            if source is None:
                self.infos.append(f"{quoi} : les valeurs à remplir doivent être différentes")
                continue
            cites = [q(vers[c]) for c in u["colonnes"]]
            ou = [f"{c} IS NOT NULL" for c in cites] + ([f"({d.predicat(inv, {**ur, 'colonnes': []})})"] if si else [])
            self.bloc("CONTROLE", f"{quoi}, mais des lignes sont en double", a, None,
                      f"SELECT 1 AS n FROM {source} WHERE {' AND '.join(ou)} GROUP BY {', '.join(cites)} HAVING COUNT(*) > 1")
        connues = [k["expression"] for k in trad["checks"] if not refaites & set(_lues(k["expression"]))]
        for k in b["checks"]:
            if k["expression"] in connues:
                continue
            lues = set(_lues(k["expression"]))
            if k["expression"] not in [x["expression"] for x in trad["checks"]]:
                self.changements.append(f"nouveau contrôle {k['nom']} sur {b['nom']}")
            if len(lues) == 1 and lues <= neuves.keys() and not neuves[min(lues)].get("calcul") and k["expression"]["type"] in ("valeurs", "intervalle", "format"):
                continue        # ne porte que sur une colonne neuve : vide, ou remplie par un défaut déjà vérifié
            source = self._source(p, lues & neuves.keys()) if not lues & refaites else None
            if source is None:
                self.infos.append(f"{k['nom']} : dépend d'une valeur à venir, vérifié seulement quand la base pose la règle")
                continue
            texte = self.sr.unites[q(k["nom"])].texte.partition(" CHECK ")[2]
            self.bloc("CONTROLE", f"{b['nom']} : des lignes ne respectent pas {k['nom']}", a, None, f"SELECT 1 AS n FROM {source} WHERE NOT {texte}")
        for m, mr in zip(b.get("maximums", []), inv.get("maximums", [])):
            vieux = [x["max"] for x in trad.get("maximums", []) if x["colonne"] == m["colonne"] and x.get("condition") in (None, m.get("condition"))]
            if vieux and min(vieux) <= m["max"]:
                continue
            quoi = f"{b['nom']} : au plus {m['max']} lignes par {m['colonne']}" + (f" {self._quand(m['condition'])}" if m.get("condition") else "")
            self.changements.append(f"nouveau maximum, {quoi}")
            source = self._source(p, neuves.keys() & {m["colonne"], *_lues(m.get("condition") or {})})
            if source is None:
                self.infos.append(f"{quoi} : non vérifié pour les lignes déjà présentes")
                continue
            ou = [f"{q(mr['colonne'])} IS NOT NULL"] + ([f"({d.predicat(inv, {**mr, 'colonnes': []})})"] if m.get("condition") else [])
            self.bloc("CONTROLE", f"{quoi}, mais des lignes le dépassent", a, None,
                      f"SELECT 1 AS n FROM {source} WHERE {' AND '.join(ou)} GROUP BY {q(mr['colonne'])} HAVING COUNT(*) > {int(m['max'])}")
        noms = {tuple(f["colonnes"]): f for f in trad["cles_etrangeres"]}
        for f in b["cles_etrangeres"]:
            v = noms.get(tuple(f["colonnes"]))
            if v and v["suppression"] != f["suppression"]:
                self.changements.append(f"{b['nom']}.{', '.join(f['colonnes'])} : la suppression côté {f['table']} passe de "
                                        f"« {v['suppression']} » à « {f['suppression']} »")

    @staticmethod
    def _quand(si: dict) -> str:
        return f"quand {si['colonne']} " + (f"vaut {' ou '.join(map(str, si['valeurs']))}" if "valeurs" in si else "est vide" if si["vide"] else "est rempli")

    def _regles_d_etat(self, p: Paire) -> None:
        """Cycles de vie et verrous : ils ne jugent pas les lignes présentes, mais leur changement se dit."""
        trad, b = next(t for t in self.trad["tables"] if t["origine"] == p.b["origine"]), p.b
        x, y = ({r["colonne"]: _net(r) for r in t["transitions"]} for t in (trad, b))
        for col in sorted(x.keys() | y.keys()):
            if x.get(col) != y.get(col):
                self.changements.append(f"cycle de vie de {b['nom']}.{col} {'ajouté' if col not in x else 'retiré' if col not in y else 'modifié'}")
        x, y = ([_net(v) for v in t["verrous"]] for t in (trad, b))
        sujets = {(v["condition"]["table"], v["condition"]["colonne"]) for v in x + y}
        for table, col in sorted(sujets):
            vx, vy = ([v for v in z if (v["condition"]["table"], v["condition"]["colonne"]) == (table, col)] for z in (x, y))
            if vx != vy:
                self.changements.append(f"verrou de {b['nom']} par {table}.{col} {'ajouté' if not vx else 'retiré' if not vy else 'modifié'}")

    def _ordre(self, p: Paire) -> None:
        """La base ajoute une colonne à la fin de la table, et n'en change jamais l'ordre."""
        refaites = [b["nom"] for _, b in self.recalculees[p.a["nom"]]]
        gardees = {a["nom"]: b["nom"] for a, b in p.colonnes if b["nom"] not in refaites}
        gardees = [gardees[c["nom"]] for c in p.a["colonnes"] if c["nom"] in gardees]
        ajoutees = [c["nom"] for c in p.ajoutees if not c.get("calcul")] + refaites + [c["nom"] for c in p.ajoutees if c.get("calcul")]
        modele = [c["nom"] for c in p.b["colonnes"]]
        if gardees + ajoutees != modele and ajoutees:
            self.infos.append(f"{p.b['nom']} : {', '.join(ajoutees)}, en fin de table et non à la place prévue par le modèle ; sans effet pour une "
                              "application qui nomme ses colonnes")
        if [c for c in modele if c in gardees] != gardees:
            self.ordres.append(f"{p.b['nom']} : l'ordre des colonnes change dans le modèle, pas dans la base")
            self.infos.append(self.ordres[-1] + " ; sans effet pour une application qui nomme ses colonnes")

    # --- opérations ------------------------------------------------------------------
    def _operations(self) -> None:
        d, e, sa, sb, st = self.d, self.e, self.sa, self.sb, self.st
        garder = self._gardees()
        neuves = {sb.tables[t["nom"]].cite for t in self.creees}
        out = self.etapes
        otees = [u for n, u in sa.unites.items() if n not in garder]
        for genre in ("trigger", "fk", "unique", "check", "index"):
            for u in otees:
                if u.genre == genre:
                    out += e.retirer(u)
        for p in self.paires:
            x, y, t = sa.tables[p.a["nom"]], sb.tables[p.b["nom"]], sa.tables[p.a["nom"]].cite
            out += [e.retirer_colonne(t, c["nom"]) for c in p.retirees if c.get("calcul")]
            out += [e.retirer_colonne(t, a["nom"]) for a, _ in self.recalculees[p.a["nom"]]]
            for c in p.retirees:
                out += e.liberer(t, x.colonnes[c["nom"]], None)
            for a, b in p.colonnes:
                out += e.liberer(t, x.colonnes[a["nom"]], y.colonnes[b["nom"]])
        for t in self.retirees:
            if self.reste_t[t["nom"]] != t["nom"]:
                for c in t["colonnes"]:
                    out += e.liberer(sa.tables[t["nom"]].cite, sa.tables[t["nom"]].colonnes[c["nom"]], None)
        self._renommages(out)
        out += [sql for n, sql in sb.classements.items() if n not in sa.classements]
        out += [sql for n, sql in sb.fonctions.items() if n not in sa.fonctions]
        out += [sb.tables[t["nom"]].creation for t in self.creees]
        for p in self.paires:
            t, prov = sb.tables[p.b["nom"]].cite, self.sp.tables[p.b["nom"]].colonnes
            out += [e.ajouter_colonne(t, prov[c["nom"]]) for c in p.ajoutees if not c.get("calcul")]
        self._remplir_les_places(out)
        for p in self.paires:
            self._colonnes_definitives(p, out)
        for n, u in sb.unites.items():
            if n not in garder and not (u.interne and u.table in neuves):
                out.append(u.texte)
        refaites = {(d.citer(p.b["nom"]), d.citer(b["nom"])) for p in self.paires for _, b in self.recalculees[p.a["nom"]]}
        for k in {**st.commentaires, **sb.commentaires}:
            if any((x or "").strip("[]\"`").lower().startswith("sddm_retire_") for x in k):
                continue
            avant = None if k in refaites else st.commentaires.get(k)
            if avant != sb.commentaires.get(k):
                out += e.commenter(avant, sb.commentaires.get(k))
        for p in self.paires:
            t = sb.tables[p.b["nom"]].cite
            out += [e.retirer_colonne(t, self.reste_c[p.a["nom"]][c["nom"]]) for c in p.retirees if not c.get("calcul")]
        out += [f"DROP TABLE {self._cite(self.reste_t[t['nom']])}" for t in self.retirees]
        out += [f"DROP FUNCTION {n}()" for n in sa.fonctions if n not in sb.fonctions]
        out += [f"DROP COLLATION {n}" for n in sa.classements if n not in sb.classements]
        for n in sa.fonctions.keys() & sb.fonctions.keys():
            if sa.fonctions[n] != sb.fonctions[n]:
                raise ErreurProjet(f"migration non traduite : la fonction {n} change")
        for t in (x for x in self.ancien["tables"] if x["nom"] in self.noms):
            for k in ("checks", "uniques", "maximums"):
                for o in t.get(k, []):
                    self._garantie_retiree(t, k, o)
        if out:
            self._poser_repere(out)

    def _colonnes_definitives(self, p: Paire, out: list[str]) -> None:
        """Une fois les valeurs en place : obligations, types, défauts, puis les colonnes que la base calcule."""
        e = self.e
        t, prov, fin = self.sb.tables[p.b["nom"]].cite, self.sp.tables[p.b["nom"]].colonnes, self.sb.tables[p.b["nom"]]
        refaites = [b["nom"] for _, b in self.recalculees[p.a["nom"]]]
        for c in p.ajoutees:
            if not c.get("calcul") and (c["nullable"] or c["defaut"] is None):
                out += e.modifier_colonne(t, {**c, "nullable": True, "defaut": None}, c, prov[c["nom"]], fin.colonnes[c["nom"]])
        for a, b in p.colonnes:
            avant, apres = self.st.tables[p.b["nom"]].colonnes[b["nom"]], fin.colonnes[b["nom"]]
            brut = self.sa.tables[p.a["nom"]].colonnes[a["nom"]]
            if b["nom"] in refaites:
                continue
            if avant != apres and all(a.get(k) == b.get(k) for k in ("type", "nullable", "defaut", "commentaire", "numero_fourni")):
                raise ErreurProjet(f"migration non traduite : {p.b['nom']}.{b['nom']} change sans raison connue")
            # SQL Server : le nom du défaut suit celui de la table, il est recréé même si le reste est identique.
            if avant != apres or e.liberer(t, brut, apres):
                out += e.modifier_colonne(t, a, b, avant, apres)
        out += [e.ajouter_colonne(t, fin.colonnes[n]) for n in [*refaites, *(c["nom"] for c in p.ajoutees if c.get("calcul"))]]
        if self.st.tables[p.b["nom"]].suite != fin.suite:
            out += e.suite(t, self.st.tables[p.b["nom"]].suite, fin.suite)

    def _remplir_les_places(self, out: list[str]) -> None:
        """Tout existe à cet endroit : la nouvelle place, encore sans règle, et l'ancienne, pas encore supprimée."""
        q, sb = self.d.citer, self.sb
        for r in self.reprises:
            a, b = r.a, r.b
            de = self._cite(self.reste_t.get(a["nom"]) or self.noms[a["nom"]])
            noms = {**{c["nom"]: c["nom"] for c in a["colonnes"]}, **self.cols.get(a["nom"], {}), **self.reste_c.get(a["nom"], {})}
            vers = sb.tables[b["nom"]].cite
            if r.neuve:
                cols = [c for _, c in r.copies] + r.manquent
                lus = [q(noms[c]) for c, _ in r.copies] + ["..."] * len(r.manquent)
                ou = " AND ".join(f"{q(noms[c])} IS NOT NULL" for c in r.ca.values())
                sql = f"INSERT INTO {vers} ({', '.join(map(q, cols))}) SELECT {', '.join(lus)} FROM {de} WHERE {ou}"
                out.append(sql if not r.manquent else f"-- REMPLIR ici {b['nom']}, avant que l'ancienne place disparaisse :\n-- {sql};")
            else:
                (vient, col), cle = r.copies[0], b["cle_primaire"]["colonnes"][0]
                out.append(f"UPDATE {vers} SET {q(col)} = (SELECT o.{q(noms[vient])} FROM {de} o WHERE o.{q(noms[r.ca[b['origine']]])} = {vers}.{q(cle)})")
        places = {c["origine"]: (t["nom"], c["nom"]) for t in self.nouveau["tables"] for c in t["colonnes"] if (c["origine"] or "").startswith("ATT-")}
        for nom, retirees, reste in [(self.noms[p.a["nom"]], p.retirees, self.reste_c[p.a["nom"]]) for p in self.paires] + [
                (self.reste_t[t["nom"]], t["colonnes"], {}) for t in self.retirees]:
            for c in retirees:
                if c["origine"] in places and not any(c["nom"] == x for r in self.reprises if r.neuve for x, _ in r.copies):
                    out.append(f"-- Reprise possible ici, l'ancienne place existe encore : {nom}.{reste.get(c['nom'], c['nom'])} "
                               f"({c['origine']}) vers {'.'.join(places[c['origine']])}.")
                elif c["origine"] in self.liens_perdus:
                    out.append(f"-- Reprise possible ici, l'ancienne place existe encore : {nom}.{reste.get(c['nom'], c['nom'])} ({c['origine']}).")
        copiees = {(r.b["nom"], c) for r in self.reprises for _, c in r.copies}
        for p in self.paires:
            for c in p.ajoutees:
                if not c["nullable"] and c["defaut"] is None and not c.get("calcul"):
                    quoi = "là où aucun lien n'a été recopié, " if (p.b["nom"], c["nom"]) in copiees else ""
                    out.append(f"-- REMPLIR ici {p.b['nom']}.{c['nom']}, {quoi}avant qu'elle devienne obligatoire :\n"
                               f"-- UPDATE {sb.tables[p.b['nom']].cite} SET {q(c['nom'])} = ... WHERE {q(c['nom'])} IS NULL;")

    def _garantie_retiree(self, t: dict, k: str, o: dict) -> None:
        """Une règle qui n'existe plus se dit, même si aucune donnée n'est perdue."""
        p = next(p for p in self.paires if p.a is t)
        x = next(x for y in self.trad["tables"] if y["origine"] == t["origine"] for x in y[k] if x["nom"] == o["nom"])
        si = x.get("condition")
        if k == "uniques":
            if not any(set(u["colonnes"]) <= set(x["colonnes"]) and u.get("condition") in (None, si) for u in [p.b["cle_primaire"], *p.b["uniques"]]):
                self.changements.append(f"{t['nom']} : {', '.join(o['colonnes'])} n'est plus unique" + (f" {self._quand(o['condition'])}" if si else ""))
        elif k == "maximums":
            suite = [m["max"] for m in p.b.get("maximums", []) if m["colonne"] == x["colonne"] and m.get("condition") in (None, si)]
            if not suite:
                self.changements.append(f"{t['nom']} : plus de nombre maximum de lignes par {o['colonne']}")
            elif min(suite) > x["max"]:
                self.changements.append(f"{t['nom']} : le nombre maximum de lignes par {o['colonne']} passe de {x['max']} à {min(suite)}")
        elif x["expression"] not in [y["expression"] for y in p.b["checks"]]:
            self.changements.append(f"contrôle {o['nom']} retiré de {t['nom']}")

    def _gardees(self) -> set[str]:
        """Contraintes, index et triggers laissés en place : identiques, sur des colonnes qui ne bougent pas."""
        d, sa, sb, st = self.d, self.sa, self.sb, self.st
        touchees, renommees, remplies = {}, set(), set()
        for p in self.paires:
            cite = sa.tables[p.a["nom"]].cite
            touchees[cite] = [d.citer(a["nom"]) for a, b in p.colonnes if d.citer(a["nom"]) != d.citer(b["nom"])
                              or a["nullable"] != b["nullable"] or self.e.physique(a) != self.e.physique(b)
                              or (a, b) in self.recalculees[p.a["nom"]]]
            if cite != sb.tables[p.b["nom"]].cite:
                renommees.add(cite)
            if p.a["nom"] in self.a_remplir or any(r.b is p.b for r in self.reprises):
                remplies.add(cite)
        declares = {d.citer(o["nom"]) for t in self.ancien["tables"] for k in ("uniques", "cles_etrangeres", "checks", "index",
                                                                              "transitions", "verrous", "maximums") for o in t.get(k, [])}
        out = set()
        for n, u in sa.unites.items():
            v, w = st.unites.get(n), sb.unites.get(n)
            if w is None or v is None or u.table not in touchees or u.genre != w.genre:
                continue
            if u.genre == "trigger":        # son texte cite des noms que la base ne renomme pas
                ok = u.texte == w.texte and u.table not in renommees | remplies
            else:
                ok = v.texte == w.texte and not any(c in u.texte for c in touchees[u.table]) and (n in declares or u.table not in renommees)
            if ok:
                out.add(n)
        while True:
            otees = [u for n, u in sa.unites.items() if n not in out]
            # Une contrainte adossée à un index retiré, et une clé étrangère dont l'index part, suivent.
            suivent = {n for n in out for u in otees if u.genre in ("index", "unique") and u.table == sa.unites[n].table and (
                u.nom in sa.unites[n].texte or sa.unites[n].genre == "fk" and any(
                    c in u.texte for c in re.findall(NOM, re.search(r"FOREIGN KEY \((.*?)\)", sa.unites[n].texte)[1])))}
            if not suivent:
                return out
            out -= suivent

    def _cite(self, nom: str) -> str:
        """Même schéma, autre table."""
        modele = next(iter(self.sa.tables.values())).cite
        return modele[:len(modele) - len(re.findall(NOM, modele)[-1])] + self.d.citer(nom)

    def _renommages(self, out: list[str]) -> None:
        """Un nom se libère avant d'être repris : A devient B après que B est devenu C. Un échange passe par un nom provisoire."""
        e, sb = self.e, self.sb

        def jouer(paires: list[tuple[str, str]], faire) -> None:
            reste, n = [(a, b) for a, b in paires if self.d.citer(a) != self.d.citer(b)], 0
            while reste:
                pris = [a.lower() for a, _ in reste]
                i = next((i for i, (a, b) in enumerate(reste) if b.lower() not in pris or b.lower() == a.lower()), None)
                if i is None:
                    (a, b), i = reste.pop(0), None
                    out.extend(faire(a, f"sddm_tmp_{n}"))
                    reste.append((f"sddm_tmp_{n}", b))
                    n += 1
                else:
                    out.extend(faire(*reste.pop(i)))

        jouer([*self.noms.items(), *self.reste_t.items()], lambda a, b: [e.renommer_table(self._cite(a), a, b)])
        for p in self.paires:
            t = sb.tables[p.b["nom"]].cite
            faites = {a["nom"] for a, _ in self.recalculees[p.a["nom"]]} | {c["nom"] for c in p.retirees if c.get("calcul")}
            noms = [(a, b) for a, b in {**self.cols[p.a["nom"]], **self.reste_c[p.a["nom"]]}.items() if a not in faites]
            jouer(noms, lambda a, b, t=t: [e.renommer_colonne(t, a, b)])
        cles = {p.a["cle_primaire"]["nom"]: (sb.tables[p.b["nom"]].cite, p.b["cle_primaire"]["nom"]) for p in self.paires}
        pris = {o["nom"].lower() for t in self.nouveau["tables"] for o in [t, t["cle_primaire"], *(
            o for k in ("uniques", "cles_etrangeres", "checks", "index", "transitions", "verrous", "maximums") for o in t.get(k, []))]}
        for i, t in enumerate(self.retirees):
            nom = t["cle_primaire"]["nom"]
            cles[nom] = self._cite(self.reste_t[t["nom"]]), f"sddm_retire_pk_{i}" if nom.lower() in pris else nom
        tables = {a: t for a, (t, _) in cles.items()}

        def cle(a: str, b: str) -> list[str]:
            tables[b] = tables[a]
            return e.renommer_cle(tables[a], a, b)
        jouer([(a, b) for a, (_, b) in cles.items()], cle)

    # --- état de départ --------------------------------------------------------------
    def _poser_repere(self, out: list[str]) -> None:
        """La marque du nouveau schéma, lue au prochain départ. Elle ne change rien à la structure."""
        def place(m: dict) -> dict:
            return min(m["tables"], key=lambda t: t["nom"])
        if not self.nouveau["tables"]:
            return
        n, a = place(self.nouveau), place(self.ancien) if self.ancien["tables"] else None
        cite = self.d.citer
        avant = None
        if a and a["nom"] in self.noms:
            b = next(p.b for p in self.paires if p.a is a)
            avant = self.sb.tables[b["nom"]].cite, cite(b["cle_primaire"]["nom"])
        out += self.e.poser_repere(repere(self.nouveau), avant, (self.sb.tables[n["nom"]].cite, cite(n["cle_primaire"]["nom"])))

    def _depart(self) -> list[tuple[str, str]]:
        """(phrase, requête) : la requête rend une ligne si la base n'est pas celle que ce script attend."""
        e, n = self.e, self.d.nom_physique

        def places(m: dict) -> dict[tuple[str, str], tuple[str, str]]:
            return {(n(t["nom"]).lower(), n(c["nom"]).lower()): (n(t["nom"]), n(c["nom"])) for t in m["tables"] for c in t["colonnes"]}
        a, b = places(self.ancien), places(self.nouveau)
        cles = {(n(t["nom"]).lower(), n(t["cle_primaire"]["colonnes"][0]).lower()) for t in self.ancien["tables"]}

        def compte(lieux: list[tuple[str, str]], n_: int) -> str:
            tables: dict[str, list[str]] = {}
            for t, c in lieux:
                tables.setdefault(t, []).append(c)
            ou = " OR ".join(f"(k.t = {e.chaine(t)} AND k.c IN ({', '.join(map(e.chaine, l))}))" for t, l in tables.items())
            return f"SELECT 1 AS n FROM (SELECT COUNT(*) AS n FROM ({e.colonnes()}) k WHERE {ou}) z WHERE z.n <> {n_}"
        avant, apres = repere(self.ancien), repere(self.nouveau)
        out = []
        if avant != apres:
            out.append(("ce script a déjà été joué sur cette base, rien n'est à refaire", f"SELECT 1 AS n FROM ({e.lire_repere()}) z WHERE z.r = {e.chaine(apres)}"))
        out.append(("la base est à une autre version que celle dont ce script part", f"SELECT 1 AS n FROM ({e.lire_repere()}) z WHERE z.r <> {e.chaine(avant)}"))
        if present := [x for k, x in sorted(a.items()) if k in cles or k not in b]:
            out.append(("il manque des tables ou des colonnes de l'ancien schéma : script déjà joué, ou autre version", compte(present, len(present))))
        if neuf := [x for k, x in sorted(b.items()) if k not in a]:
            out.append(("des tables ou des colonnes du nouveau schéma existent déjà : script déjà joué, ou autre version", compte(neuf, 0)))
        return out

    # --- texte -------------------------------------------------------------------------
    def ecrire(self, titre: str, notes: list[str] | None = None) -> str:
        e = self.e
        compte: dict[str, int] = {}
        blocs, dits = [f"-- État de départ\n{e.si(requete, f'DEPART : {phrase}')}" for phrase, requete in self._depart()], []
        for genre, phrase, requete in self.blocs:
            n = compte[genre] = compte.get(genre, 0) + 1
            blocs.append(f"-- >>> {genre} {n} : {_une_ligne(phrase)}\n{e.si(self._requete(requete), f'{genre} {n} : {phrase}')}\n"
                         f"-- <<< {genre} {n}")
            dits.append(f"  {genre} {n} : {phrase}")
        L = [f"Script d'évolution {self.d.LIBELLE} : {titre}", *(notes or []), *e.ENTETE, "", "Ce qui change :"]
        L += [f"  - {x}" for x in self.changements] or ["  - rien de visible, seulement des noms internes ou des commentaires"]
        L += [f"  À savoir : {x}" for x in self.infos]
        L += ["", "Le script vérifie d'abord que la base est bien dans l'état de départ (DEPART) : sinon il s'arrête, sans rien changer."]
        if dits:
            L += ["Avant toute modification, le script s'arrête si des lignes présentes posent problème :", *dits,
                  "ACCORD : pour accepter la perte, retirez le bloc de ce numéro dans une copie de ce fichier.",
                  "REMPLIR : écrivez l'UPDATE à l'endroit indiqué plus bas, puis retirez le bloc.",
                  "CONTROLE : corrigez les lignes ; la base refuserait de toute façon la règle."]
        if self.verrous:
            L += ["Sur une base en service, ce que le script bloque pendant qu'il tourne (VERROU, il ne s'arrête pas pour cela) :", *(f"  {x}" for x in self.verrous)]
        tete = "\n".join(f"-- {_une_ligne(x) if not x.startswith(' ') else '  ' + _une_ligne(x)}".rstrip() for x in L)
        corps = [x if x.startswith("--") else e.instruction(x) for x in self.etapes]
        return ("\ufeff" if self.d.NOM == "sqlserver" else "") + "\n\n".join(
            [tete, *e.debut(), *e.controles(blocs), *corps, *e.fin()]) + "\n"

    def signalements(self) -> list[str]:
        compte: dict[str, int] = {}
        out = []
        for genre, phrase, _ in self.blocs:
            compte[genre] = compte.get(genre, 0) + 1
            out.append(f"{genre} {compte[genre]} : {phrase}")
        return out + self.verrous + [f"À savoir : {x}" for x in self.infos]


def _type(c: dict) -> tuple:
    return tuple(c["type"].get(k) for k in CHAMPS_TYPE)


def _type_dit(t: dict) -> str:
    n = [str(int(t[k])) for k in ("longueur", "precision", "echelle") if t.get(k) is not None]
    return t["base"] + (f"({','.join(n)})" if n else "")


def planifier(moteur: str, ancien: dict, nouveau: dict) -> Plan:
    return Plan(dialectes.charger(moteur), ancien, nouveau)


def sans_blocs(script: str, *genres: str) -> str:
    """Le script une fois ces blocs retirés, comme le ferait l'utilisateur."""
    return re.sub(rf"-- >>> ({'|'.join(genres)}) (\d+) :.*?-- <<< \1 \2\n+", "", script, flags=re.S)


# --- essai sur base jetable ----------------------------------------------------------
SIMPLES = ("texte", "entier", "grand_entier", "decimal", "booleen", "date", "date_heure", "heure", "uuid")


def _schema_d_essai(plan: Plan) -> dict:
    """L'ancien schéma, avec les règles du nouveau : ses lignes sont celles qu'une base déjà corrigée contiendrait."""
    m = copy.deepcopy(plan.ancien)
    tables = {t["nom"]: t for t in m["tables"]}
    for p in plan.paires:
        t, noms = tables[p.a["nom"]], {b["nom"]: a["nom"] for a, b in p.colonnes}
        for a, b in p.colonnes:
            c = next(c for c in t["colonnes"] if c["nom"] == a["nom"])
            c["nullable"] = a["nullable"] and b["nullable"]
            if a["type"]["base"] == b["type"]["base"]:
                for k in ("longueur", "precision", "echelle"):
                    c["type"][k] = min((x for x in (a["type"][k], b["type"][k]) if x is not None), default=None)
        neuf = _traduire({"tables": [p.b]}, {}, {p.b["nom"]: {**{c["nom"]: "\0" for c in p.ajoutees}, **noms}})["tables"][0]
        t["checks"] = t["checks"] + [k for k in neuf["checks"] if "\0" not in _lues(k["expression"]) and k["expression"] not in [
            x["expression"] for x in t["checks"]]]
    return m


def remplir(plan: Plan) -> tuple[list[str], list[str], list[str]]:
    """Une ligne valide par table de l'ancien schéma : (insertions, relectures avec les nouveaux noms, tables sans ligne)."""
    from moteur.preuves import Impossible, Lien, Scene
    d, a = plan.d, _schema_d_essai(plan)
    s, sans = Scene(d, a), []
    exclues = set(plan.a_remplir)
    while plus := {t["nom"] for t in a["tables"] if t["nom"] not in exclues and any(
            f["table"] in exclues and not c["nullable"] for f in t["cles_etrangeres"] for c in t["colonnes"] if c["nom"] in f["colonnes"])}:
        exclues |= plus
    for t in a["tables"]:
        if t["nom"] in exclues:
            sans.append(f"{t['nom']} : une colonne obligatoire reste à remplir")
        elif not s.lignes[t["nom"]]:
            n = len(s.sql)
            try:
                s.creer(t["nom"], {})
            except (Impossible, ValueError) as exc:
                del s.sql[n:]
                sans.append(f"{t['nom']} : {exc}")
    relire = []
    for p in plan.paires:
        cols = {x["nom"]: y for x, y in p.colonnes if x["type"]["base"] in SIMPLES and not x["auto"]
                and not x.get("calcul") and not (d.NOM == "oracle" and plan.e.physique(x) == "CLOB")}
        for ligne in s.lignes[p.a["nom"]]:
            vals = {cols[c]["nom"]: d.litteral(v, cols[c]["type"]["base"]) for c, v in ligne.items() if c in cols and not isinstance(v, Lien)}
            if vals:
                c0 = d.citer(next(iter(vals)))
                relire.append(f"UPDATE {plan.sb.tables[p.b['nom']].cite} SET {c0} = {c0} WHERE " + " AND ".join(
                    f"{d.citer(c)} IS NULL" if v == "NULL" else f"{d.citer(c)} = {v}" for c, v in vals.items()))
            else:
                sans.append(f"{p.a['nom']} : aucune valeur à relire")
    return s.sql, relire, sans


COMPARE = ("tables, colonnes, types, valeurs par défaut, commentaires, clés, index, texte des contrôles et corps des triggers ; l'ordre des "
           "colonnes n'est pas comparé")
COMPARE_PEU = "tables, colonnes, types, clés, index, noms des contrôles et des triggers ; ni leur texte, ni les valeurs par défaut"


def essayer(plan: Plan, script: str) -> dict:
    """Ancien schéma + migration = nouveau schéma, sur base vide puis avec des lignes qui doivent survivre.

    « Égal » se juge deux fois : la structure face au schéma neutre, puis le catalogue en détail face à une base créée neuve."""
    d, r = plan.d, {"verdict": "non_teste", "raison": None, "problemes": [], "compare": None, "lignes_suivies": 0, "tables_sans_ligne": []}
    depart = d.generer(plan.ancien)
    try:
        with d.base_jetable() as base:
            if e := base.executer(d.generer(plan.nouveau)):
                return {**r, "verdict": "echec", "problemes": [f"nouveau schéma : {x}" for x in e]}
            neuve = catalogue.photo(d, base)
        r["compare"] = COMPARE if neuve is not None else COMPARE_PEU
        for avec_lignes in (False, True):
            joue = sans_blocs(script, "ACCORD") if avec_lignes else script
            with d.base_jetable() as base:
                if e := base.executer(depart):
                    r["problemes"] += [f"ancien schéma : {x}" for x in e]
                    break
                relire = []
                if avec_lignes:
                    lignes, relire, r["tables_sans_ligne"] = remplir(plan)
                    if lignes and (e := base.executer("".join(f"{x};\n" for x in lignes))):
                        r["problemes"] += [f"lignes d'essai : {x}" for x in e]
                        break
                ou = "avec des lignes : " if avec_lignes else ""
                pb = [f"{ou}exécution : {x}" for x in base.executer(joue)]
                if pb and avec_lignes and "CONTROLE " in pb[0]:
                    # Le script fait son travail : ce sont les lignes d'essai qui ne conviennent pas. Rien n'est prouvé avec elles.
                    r["tables_sans_ligne"] = [f"toutes : lignes d'essai refusées par {re.search(r'CONTROLE [0-9]+', pb[0])[0]}"]
                    break
                pb = pb or [f"{ou}structure : {x}" for x in ecarts(attendu(d, plan.nouveau), base.lire())]
                if neuve is not None:
                    pb = pb or [f"{ou}détail : {x}" for x in ecarts(neuve, catalogue.photo(d, base))]
                pb = pb or [f"ligne perdue ou changée : {x} ({e[1]})" for x in relire if (e := base.jouer([x]))]
                r["problemes"] += pb
                r["lignes_suivies"] = len(relire)
                if pb:
                    break
        r["verdict"] = "echec" if r["problemes"] else "teste"
    except BaseIndisponible as exc:
        r["raison"] = str(exc)
    return r


# --- projet -----------------------------------------------------------------------------
def fichier(projet: Path, moteur: str) -> Path:
    return projet / "sortie" / f"migration.{moteur}.sql"


def oublier(projet: Path) -> None:
    """Un schéma régénéré périme le script d'évolution."""
    for f in (projet / "sortie").glob("migration.*.sql"):
        f.unlink()


def retouche(projet: Path) -> str | None:
    """Le schéma neutre se déduit du modèle : s'il en diffère, quelqu'un l'a changé, ou le moteur n'est plus le même."""
    try:
        refait = mld.construire(*(charger(projet, n) for n in ("dictionnaire", "regles", "mcd", "decisions")))
    except (ValueError, TypeError, KeyError) as exc:
        return f"schéma impossible à construire : {exc}"
    if json.loads(json.dumps(refait)) != charger(projet, "mpd-relationnel"):
        return ("modele/mpd-relationnel.json ne correspond pas au modèle : il a été modifié à la main, ou date d'un autre moteur ; relance "
                "`generer`")
    return None


def migrer(projet: Path, depuis: int | None = None) -> dict:
    from moteur import generation
    if (charger(projet, "cadrage") or {}).get("type_base") == "nosql":
        raise ErreurProjet("pas de script d'évolution pour un projet NoSQL : il compare des tables. Les documents déjà enregistrés se reprennent "
                           "par un programme de l'application")
    oublier(projet)
    resultat, actuel = generation.resultat(projet), contenus(projet).get("mpd")
    if resultat is None or actuel is None:
        raise ErreurProjet("génère d'abord le nouveau schéma : la migration part du schéma physique à jour")
    if resultat["verdict"] == "echec":
        raise ErreurProjet("le nouveau schéma est en échec : aucune migration vers lui")
    moteur, nouveau = actuel[0], actuel[1]
    if pb := retouche(projet):
        raise ErreurProjet(pb)
    if moteur not in dialectes.RELATIONNELS:
        raise ErreurProjet(f"aucun traducteur pour {moteur} : pas de script d'évolution")
    if depuis is not None:
        v = versions.lire(projet, depuis)
        if "mpd" not in v["elements"]:
            raise ErreurProjet(f"la version {depuis} n'a pas validé de schéma physique")
    else:
        candidates = [v for v in versions.toutes(projet) if "mpd" in v["elements"]]
        v = next((v for v in reversed(candidates) if (c := v["elements"]["mpd"].get("contenu")) is None
                  or empreinte(c[:2]) != empreinte([moteur, nouveau])), None)
        if v is None:
            raise ErreurProjet("aucun schéma physique différent n'a été validé avant celui-ci : le script complet suffit")
    contenu = v["elements"]["mpd"].get("contenu")
    if contenu is None:
        raise ErreurProjet(f"version {v['version']} : son contenu n'a pas été archivé, impossible de partir d'elle")
    if contenu[0] != moteur:
        raise ErreurProjet(f"la version {v['version']} était pour {contenu[0]}, le schéma actuel est pour {moteur} : "
                           "passer d'une base à une autre n'est pas une évolution, il faut reprendre les données")
    try:
        plan = planifier(moteur, contenu[1], json.loads(json.dumps(nouveau)))
    except ValueError as exc:
        raise ErreurProjet(f"migration impossible : {exc}") from exc
    r: dict[str, Any] = {"depuis_version": v["version"], "moteur": moteur, "fichier": None, "changements": plan.changements,
                         "signalements": plan.signalements(), "avertissements": []}
    if not plan.etapes:
        return {**r, "verdict": "inutile", "raison": "la structure est la même" + (
            f", à l'ordre des colonnes près, que la base garde ({' ; '.join(plan.ordres)})" if plan.ordres else "")}
    if hashlib.sha256(plan.d.generer(contenu[1]).encode("utf-8")).hexdigest() != contenu[2]:
        r["avertissements"].append(f"le moteur n'écrit plus le script de la version {v['version']} comme à l'époque : compare la base "
                                   "réelle à ce que la migration attend, sur une copie, avant de la lancer")
    vers = "schéma validé" if "mpd" not in a_approuver(projet) else "schéma non encore validé"
    titre = (f"de la version {v['version']} ({v['date'] or 'date inconnue'}) au {vers}, repère {empreinte(actuel)[:8]}")
    r |= essayer(plan, plan.ecrire(titre))
    essai = {"teste": "Testé sur une base jetable : ancien schéma + ce script = nouveau schéma, "
                      + (f"{r['lignes_suivies']} lignes d'essai retrouvées" if r["lignes_suivies"] else "sans ligne d'essai")
                      + f". Comparé : {r['compare']}.",
             "non_teste": f"NON TESTÉ : {r['raison']}"}
    script = plan.ecrire(titre, [essai.get(r["verdict"], "")] + [f"ATTENTION : {x}" for x in r["avertissements"]])
    if r["verdict"] != "echec":
        f = fichier(projet, moteur)
        f.write_text(script, encoding="utf-8", newline="\n")
        r["fichier"] = f.relative_to(projet.parents[1]).as_posix()
    return r
