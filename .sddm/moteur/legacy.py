"""Base existante -> brouillon de dictionnaire, de liens et de questions. Sans IA, sans modèle, sans donnée.

Le script déposé est contrôlé (`legacy_sql`), joué sur une base jetable du même moteur, puis relu dans le catalogue.
Une base existante prouve l'ancien fonctionnement, pas le besoin : tout ce qui en sort est une question.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path

from moteur import alertes, conversion, dialectes, legacy_sql
from moteur.commun import ErreurProjet, charger, sha_fichier
from moteur.dialectes.base import BaseIndisponible
from moteur.legacy_sql import Analyse, Extrait, ScriptRefuse

SCHEMA_PAR_DEFAUT = {"sqlserver": "dbo", "postgresql": "public", "mysql": "", "oracle": ""}


# --- types du catalogue -> types neutres ---------------------------------------------------------------
TYPES = {
    "sqlserver": ((r"bit", "booleen"), (r"(big|small|tiny)?int", "entier"), (r"decimal|numeric", "decimal"),
                  (r"money", "decimal", 19, 4), (r"smallmoney", "decimal", 10, 4), (r"float|real", "decimal"), (r"date", "date"),
                  (r"(small)?datetime2?|datetimeoffset", "date_heure"), (r"time", "heure"), (r"n?(var)?char|n?text", "texte"),
                  (r"uniqueidentifier", "uuid"), (r"(var)?binary|image", "binaire")),
    "postgresql": ((r"boolean", "booleen"), (r"smallint|integer|bigint", "entier"), (r"numeric", "decimal"),
                   (r"real|double precision", "decimal"), (r"date", "date"), (r"timestamp.*", "date_heure"), (r"time.*", "heure"),
                   (r"character varying|character|text", "texte"), (r"uuid", "uuid"), (r"bytea", "binaire")),
    "mysql": ((r"(tiny|small|medium|big)?int|year", "entier"), (r"decimal", "decimal"), (r"float|double", "decimal"), (r"date", "date"),
              (r"datetime|timestamp", "date_heure"), (r"time", "heure"), (r"(var)?char|(tiny|medium|long)?text", "texte"),
              (r"(var)?binary|(tiny|medium|long)?blob", "binaire")),
    "oracle": ((r"NUMBER|FLOAT|BINARY_(FLOAT|DOUBLE)", "decimal"), (r"DATE|TIMESTAMP.*", "date_heure"),
               (r"N?VARCHAR2|N?CHAR|N?CLOB", "texte"), (r"RAW|BLOB", "binaire"))}


def type_neutre(moteur: str, catalogue: str) -> dict:
    """{"type", "longueur", "precision", "echelle", "valeurs"} ; type à None si rien ne lui correspond."""
    vide = {"type": None, "longueur": None, "precision": None, "echelle": None, "valeurs": []}
    t = re.split(r" (?:CHECK|COLLATE) ", catalogue)[0].strip()
    if moteur == "mysql":
        if m := re.fullmatch(r"enum\((.*)\)", t, re.S):
            return {**vide, "type": "texte", "valeurs": [x.replace("''", "'") for x in re.findall(r"'((?:[^']|'')*)'", m[1])]}
        if t in ("tinyint(1)", "bit(1)"):
            return {**vide, "type": "booleen"}
        t = re.sub(r" (unsigned|zerofill)", "", t)
    m = re.fullmatch(r"([^(]+?)\s*(?:\(([^)]*)\))?(\s+with(?:out)? time zone)?", t)
    if m is None:
        return vide
    nombres = [int(x) for x in re.findall(r"-?\d+", m[2] or "")]
    for motif, neutre, *fixes in TYPES[moteur]:
        if not re.fullmatch(motif, m[1], re.I):
            continue
        out = {**vide, "type": neutre}
        if neutre == "texte" and nombres:
            out["longueur"] = nombres[0]
        elif neutre == "decimal" and (nombres := nombres or fixes) and m[1].upper() != "FLOAT":
            out["precision"], out["echelle"] = nombres[0], nombres[1] if len(nombres) > 1 else 0
            if out["echelle"] == 0 and moteur == "oracle":      # Oracle n'a pas de type entier : NUMBER(10,0) en tient lieu
                return {**vide, "type": "entier"}
            if out["echelle"] < 0 or not 1 <= out["precision"] <= 38:
                return {**vide, "type": neutre}
        return out
    return vide


# --- exécution sur une base jetable -----------------------------------------------------------------------
def _nom(a: Analyse, parts: tuple[str, ...]) -> str:
    """Nom tel que `lire` le rend, en minuscules."""
    schema = parts[0].casefold() if len(parts) > 1 else SCHEMA_PAR_DEFAUT[a.moteur]
    seul = a.moteur == "postgresql" or schema == SCHEMA_PAR_DEFAUT[a.moteur]    # PostgreSQL : un seul schéma lu à la fois
    return parts[-1].casefold() if seul or not schema else f"{schema}.{parts[-1].casefold()}"


def _schema_postgresql(a: Analyse) -> str | None:
    """Schéma à lire s'il n'est pas `public` ; plusieurs schémas donneraient une lecture incomplète."""
    if a.moteur != "postgresql":
        return None
    schemas = {i.table[0] if len(i.table) > 1 else "public" for i in a.gardees if i.genre == "table"}
    if len(schemas) > 1:
        raise ScriptRefuse(f"les tables sont dans plusieurs schémas ({', '.join(sorted(schemas))}) : dépose un script par schéma")
    s = schemas.pop()
    return None if s == "public" else s


def lire(a: Analyse, ouvrir: Callable[[], AbstractContextManager] | None = None) -> dict:
    """Structure lue dans le catalogue, après exécution des seules instructions acceptées."""
    d = dialectes.charger(a.moteur)
    schema = _schema_postgresql(a)
    instructions = [i.sql for i in a.gardees]
    if a.moteur == "sqlserver":
        script = "\nGO\n".join(instructions) + "\nGO\n"
    elif a.moteur == "oracle":
        script = "\n/\n".join(instructions) + "\n/\n"
    else:
        script = ";\n".join(instructions) + ";\n"
    with (ouvrir or d.base_jetable)() as base:
        if a.moteur == "sqlserver":
            from moteur.sqlserver.connexion import decouper_lots as decouper
        else:
            decouper = d.decouper
        # Le client qui joue le script doit y voir exactement les instructions contrôlées.
        if len(decouper(script)) != len(instructions):
            raise ScriptRefuse("le découpage du script est ambigu, rien n'a été exécuté : simplifie les textes et les commentaires")
        # mysqldump range les tables par nom : une clé peut viser une table créée plus loin.
        avant = "SET FOREIGN_KEY_CHECKS = 0;\n" if a.moteur == "mysql" else ""
        if erreurs := base.executer(avant + script):
            raise ScriptRefuse(f"la base {d.LIBELLE} refuse le script : {' ; '.join(str(e)[:300] for e in erreurs[:3])}")
        if schema and (erreurs := base.executer(f"SET search_path TO {d.citer(schema)};")):
            raise ScriptRefuse(f"schéma {schema} illisible : {erreurs[0]}")
        lu = base.lire()
    voulues = {_nom(a, i.table) for i in a.gardees if i.genre == "table"}
    if ecart := voulues ^ {t.casefold() for t in lu}:
        raise ScriptRefuse(f"tables créées et tables relues diffèrent : {', '.join(sorted(ecart))}")
    return lu


# --- brouillon --------------------------------------------------------------------------------------------
class Brouillon:
    """Un seul brouillon pour toutes les bases déposées : ses identifiants se suivent."""

    def __init__(self) -> None:
        self.concepts, self.donnees, self.liens, self.ignores, self.questions = [], [], [], [], []
        self.a_lire: list[str] = []

    def dictionnaire(self) -> dict:
        return {"concepts": self.concepts, "donnees": self.donnees, "ignores": self.ignores, "liens": self.liens}

    def _question(self, sujet: str, texte: str, concerne: list[str], **k) -> None:
        self.questions.append({"id": f"Q-{len(self.questions) + 1:03}", "serie": "metier", "sujet": sujet, "question": texte,
                               "bloquante": True, "statut": "ouverte", "origine": "extraction", "concerne": concerne, **k})

    def ajouter(self, ref: str, a: Analyse, lu: dict) -> None:
        entetes: dict[str, Extrait] = {}
        morceaux: dict[str, list[Extrait]] = {t.casefold(): [] for t in lu}
        for i in a.gardees:
            if i.genre == "autre" or (nom := _nom(a, i.table)) not in morceaux:
                continue
            tete, parts = legacy_sql.extraits(a.script, i)
            if i.genre == "table":
                entetes[nom] = tete
            morceaux[nom] += parts

        def cite(*extraits: Extrait) -> list[dict]:
            return [{"type": "source", "ref": ref, "citation": x} for x in dict.fromkeys(e.texte for e in extraits)]

        def colonne(table: str, col: str) -> Extrait:
            return next((e for e in morceaux[table.casefold()] if e.colonne == col.casefold()), entetes[table.casefold()])

        def preuve(table: str, mots: set[str], noms: list[str]) -> Extrait:
            """Morceau du script qui porte la clé ou l'unicité ; à défaut, l'en-tête de la table."""
            voulus = {n.casefold() for n in noms}
            return next((e for e in morceaux[table.casefold()] if mots & e.mots and voulus <= e.noms), entetes[table.casefold()])

        cpt = {}
        for table in lu:
            cpt[table] = f"CPT-{len(self.concepts) + 1:03}"
            self.concepts.append({"id": cpt[table], "nom": table, "definition": f"À définir avec l'utilisateur : table {table} de la base existante",
                                  "synonymes": [], "sources": cite(entetes[table.casefold()])})
        simples: dict[str, list[str]] = {}
        for table in lu:
            simples.setdefault(table.casefold(), []).append(table)
            if a.moteur == "sqlserver" and "." in table:        # le catalogue ne rend pas le schéma de la table visée
                simples.setdefault(table.split(".", 1)[1].casefold(), []).append(table)
        liens_de: dict[str, list[str]] = {t: [] for t in lu}
        for table, t in lu.items():
            for cols, cible, _, action in t["fks"]:
                visees = simples.get(cible.casefold(), [])
                if len(visees) != 1:
                    raise ScriptRefuse(f"{table} : table visée « {cible} » {'introuvable' if not visees else 'présente dans plusieurs schémas'}")
                self._lien(cpt, table, t, visees[0], cols, liens_de, cite, colonne, preuve, sum("UNIQUE" in e.mots for e in morceaux[table.casefold()]))
                if action not in ("interdire",):
                    self.a_lire.append(f"{ref}, {table} : supprimer « {visees[0]} » agit aussi sur « {table} » ({action}) ; à faire confirmer (suppression)")
        for table, t in lu.items():
            self._table(ref, a, table, t, cpt[table], liens_de[table], cite, colonne, morceaux[table.casefold()])
        # Une question sur un lien n'a de sens que si ses deux tables sont gardées.
        reprises = {q["concerne"][0]: q["id"] for q in self.questions if q["sujet"] == "reprise_existant"}
        cotes = {l["id"]: list(dict.fromkeys(c["concept"] for c in l["cotes"])) for l in self.liens}
        for q in self.questions:
            if q["sujet"] == "cardinalite":
                q["depend_de"] = [reprises[c] for c in cotes[q["concerne"][0]]]
        for mot, lus, quoi in (("REFERENCES", sum(len(t["fks"]) for t in lu.values()), "clés étrangères"),
                               ("PRIMARY", sum(bool(t["pk"]) for t in lu.values()), "clés primaires")):
            if (ecrits := sum(j.mot == mot and (mot != "PRIMARY" or s.mot == "KEY") for i in a.gardees for j, s in zip(i.jetons, i.jetons[1:]))) > lus:
                self.a_lire.append(f"{ref} : {ecrits} {quoi} écrites dans le script, {lus} relues dans la base ; relis le script, le brouillon est incomplet")
        if a.ignorees:
            self.a_lire.append(f"{ref} : instructions non jouées : {', '.join(a.ignorees)}")

    def _lien(self, cpt, table, t, cible, cols, liens_de, cite, colonne, preuve, uniques_ecrites) -> None:
        lie = f"LIE-{len(self.liens) + 1:03}"
        cle = preuve(table, {"REFERENCES"}, cols)
        facultatif = any(t["colonnes"][c][1] for c in cols)
        unicites = [u for u in [t["pk"], *t["uniques"]] if u and set(u) <= set(cols)]
        # Unicité partielle, sur une expression ou non relue : le maximum n'est pas prouvé, ni « 1 » ni « n ».
        douteux = uniques_ecrites > len(t["uniques"]) + bool(t["pk"]) or any(
            any(x not in t["colonnes"] for x in u) and any(c in x for x in u for c in cols) for u in t["uniques"])
        maximum = "1" if unicites else None if douteux else "n"
        preuve_max = [preuve(table, {"UNIQUE", "PRIMARY"}, unicites[0])] if unicites else []
        self.liens.append({"id": lie, "sources": cite(cle), "cotes": [
            {"concept": cpt[table], "verbe": "référence", "min": 0 if facultatif else 1, "max": "1",
             "sources": cite(*(colonne(table, c) for c in cols), cle)},
            {"concept": cpt[cible], "verbe": "est référencé par", "min": None, "max": maximum,
             "sources": cite(cle, *preuve_max) if maximum else []}]})
        liens_de[table].append(lie)
        par = f" par {', '.join(cols)}"
        if maximum is None:
            self._question("cardinalite", f"Un élément « {cible} » peut-il être lié{par} à plusieurs éléments « {table} » ? "
                           "L'unicité posée dans la base actuelle est partielle.", [lie], choix=["Un seul", "Plusieurs"],
                           enjeu="fixe le maximum du lien")
        self._question("cardinalite", f"La base actuelle ne dit pas si un élément « {cible} » a toujours au moins un élément « {table} » "
                       f"lié{par}. Peut-il exister sans aucun ?", [lie], choix=["Oui, il peut exister sans", "Non, il en a toujours au moins un"],
                       enjeu="fixe le minimum du lien, côté référencé")

    def _table(self, ref, a, table, t, cpt, liens, cite, colonne, morceaux) -> None:
        etrangeres = {c: l for l, (cols, *_) in zip(liens, t["fks"]) for c in cols}
        ids, inconnus, defauts = [], [], []
        for col, (type_, nullable, auto) in t["colonnes"].items():
            extrait = colonne(table, col)
            siens = [extrait, *(e for e in morceaux if e.colonne is None and col.casefold() in e.noms)]
            genere = auto or any({"SERIAL", "BIGSERIAL", "SMALLSERIAL", "NEXTVAL"} & e.mots for e in siens)
            if not genere and any(re.search(r"\bdefault\b(?!\s+null\b)", e.texte, re.I) for e in siens if "DEFAULT" in e.mots):
                defauts.append(col)
            if col in etrangeres:
                self.ignores.append({"element": f"{table}.{col}", "source": ref, "raison": f"clé étrangère, portée par le lien {etrangeres[col]}"})
                continue
            if genere and t["pk"] == [col]:
                self.ignores.append({"element": f"{table}.{col}", "source": ref, "raison": "numéro technique généré par la base"})
                continue
            neutre = type_neutre(a.moteur, type_)
            calculee = bool(re.match(r"(\[[^\]]+\]|\"[^\"]+\"|`[^`]+`|\S+)\s+as\b", extrait.texte, re.I) if a.moteur == "sqlserver"
                            else re.search(r"\bas\s*\(", extrait.texte, re.I))
            valeurs = neutre.pop("valeurs")
            att = f"ATT-{len(self.donnees) + 1:03}"
            ids.append(att)
            self.donnees.append({"id": att, "nom": col, "definition": f"À définir avec l'utilisateur : colonne {col} de la table {table}",
                                 "concept": cpt, **neutre, "obligatoire": not nullable, "defaut": None,
                                 **({"valeurs": valeurs} if valeurs else {}),
                                 "calculee": calculee, "figee": False, "donnee_personnelle": False, "sources": cite(extrait)})
            if neutre["type"] is None:
                inconnus.append((att, col, type_))
        cles = [f"clé primaire : {', '.join(t['pk'])}" + (" (numéro généré)" if any(t["colonnes"][c][2] for c in t["pk"]) else "")
                if t["pk"] else "aucune clé primaire"]
        cles += [f"unique : {', '.join(u)}" for u in t["uniques"]]
        texte = f"Table « {table} » de la base existante : la garder, la changer ou l'abandonner ?"
        if len(liens) > 1 and not ids:
            texte += " Elle ne fait que relier d'autres tables."
        self._question("reprise_existant", texte, [cpt, ref, *liens], choix=["Garder", "Changer", "Abandonner"],
                       raison=f"{len(t['colonnes'])} colonnes ; {' ; '.join(cles)}", enjeu="décide si ce concept entre dans la nouvelle base")
        if not t["pk"] and not t["uniques"]:
            self._question("identification", f"Rien, dans la base existante, ne distingue deux éléments « {table} ». Qu'est-ce qui rend chacun unique ?",
                           [cpt], enjeu="fixe l'identifiant")
        if inconnus:
            self._question("formats", f"Table « {table} » : que contiennent {', '.join(f'{c} ({x})' for _, c, x in inconnus)} ? "
                           "Ce type n'a pas d'équivalent neutre.", [cpt, *(i for i, _, _ in inconnus)], enjeu="fixe le type de la donnée")
        if noms := " ; ".join(f"{k} : {', '.join(v)}" for k, v in (("défauts", defauts), ("contrôles", t["checks"])) if v):
            self.a_lire.append(f"{ref}, {table} : {noms} ; à lire dans le script, puis à faire confirmer comme règle")

    def rendre(self) -> dict:
        if self.donnees:
            self._question("donnees_personnelles", "Quelles données de la base existante décrivent une personne ? Le brouillon répond « non » "
                           "partout, faute de preuve.", [c["id"] for c in self.concepts], enjeu="conservation et protection de ces données")
        return {"avertissement": "Brouillon produit par le moteur : il décrit l'ancien fonctionnement, pas le besoin. Rien n'est acquis "
                                 "avant la réponse de l'utilisateur.",
                "a_lire": self.a_lire, "dictionnaire": self.dictionnaire(), "questions": self.questions}


def brouillon(scripts: list[tuple[str, str, str]], ouvrir=None) -> dict:
    """`scripts` : (identifiant de la source, moteur, texte)."""
    b = Brouillon()
    for ref, moteur, texte in scripts:
        a = legacy_sql.analyser(texte, moteur)
        b.ajouter(ref, a, lire(a, ouvrir))
    return b.rendre()


# --- projet : dossier brouillon/, réservé au moteur ---------------------------------------------------------
def _bases(sources: list[dict]) -> list[dict]:
    return [s for s in sources if s["nature"] == "base-legacy"]


def declarations(sources: list[dict]) -> list[str]:
    """Une base existante se dépose en script, et l'utilisateur dit de quel moteur il vient."""
    pb = [f"{s['chemin']} : `moteur` ne concerne qu'une base existante" for s in sources if s["nature"] != "base-legacy" and "moteur" in s]
    for s in _bases(sources):
        if not s["chemin"].lower().endswith(".sql"):
            pb.append(f"{s['chemin']} : une base existante se dépose en script .sql, structure seule, sans données")
        elif "moteur" not in s:
            pb.append(f"{s['chemin']} : demande quel moteur a produit ce script, puis note-le dans `moteur` ({', '.join(dialectes.RELATIONNELS)})")
    return pb


def _registre(projet: Path) -> dict:
    f = projet / "brouillon" / "index.json"
    try:
        r = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        r = {}
    return {"sources": r.get("sources", {}), "brouillon": r.get("brouillon")}


def _fichier(projet: Path) -> Path:
    return projet / "brouillon" / "base-legacy.json"


def reste(projet: Path, sources: list[dict]) -> list[str]:
    r, bases, f = _registre(projet), _bases(sources), _fichier(projet)
    voulu = {s["chemin"]: [s["id"], s["sha256"], s["moteur"]] for s in bases}
    lu = {k: v["vu"] for k, v in r["sources"].items()}
    pb = [f"{k} : brouillon à produire" if k not in lu else f"{k} : brouillon périmé, le script a changé" for k, v in voulu.items() if lu.get(k) != v]
    pb += [f"{k} : brouillon sans script" for k in lu if k not in voulu]
    if not pb and lu and not refus(projet) and not (f.is_file() and sha_fichier(f) == r["brouillon"]):
        pb = [f"{f.relative_to(projet).as_posix()} : brouillon modifié ou supprimé à la main"]
    return pb


def refus(projet: Path) -> list[str]:
    return [f"{k} : {v['refus']}" for k, v in _registre(projet)["sources"].items() if v["refus"]]


def reprendre(projet: Path, sources: list[dict], ouvrir=None) -> dict:
    """Refait tout le brouillon. Un seul script refusé, et aucun brouillon n'est écrit : il serait incomplet."""
    b, fiches, f = Brouillon(), {}, _fichier(projet)
    bases = _bases(sources)
    if not bases and not f.parent.is_dir():
        return {"brouillon": None, "refus": [], "message": "aucun script dans entrees/bases-legacy"}
    for s in bases:
        raison = None
        try:
            a = legacy_sql.analyser(conversion.texte_brut(projet / s["chemin"]), s["moteur"])
            b.ajouter(s["id"], a, lire(a, ouvrir))
        except ScriptRefuse as exc:
            raison = str(exc)
        except BaseIndisponible as exc:
            raison = (f"base {s['moteur']} jetable indisponible : {exc}. Rends-la disponible et relance, ou range le script dans "
                      "entrees/documents : il sera lu comme un texte, sans brouillon")
        except Exception as exc:  # noqa: BLE001 : une base inattendue ne doit ni passer en silence, ni arrêter le parcours
            raison = f"lecture de la base impossible ({type(exc).__name__} : {str(exc)[:200]})"
        fiches[s["chemin"]] = {"vu": [s["id"], s["sha256"], s["moteur"]], "refus": raison}
    f.parent.mkdir(exist_ok=True)
    f.unlink(missing_ok=True)
    ecrit = bool(bases) and not any(x["refus"] for x in fiches.values())
    if ecrit:
        f.write_text(json.dumps(b.rendre(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (f.parent / "index.json").write_text(json.dumps({"sources": fiches, "brouillon": sha_fichier(f) if ecrit else None},
                                                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"brouillon": f.relative_to(projet).as_posix() if ecrit else None, "refus": refus(projet),
            **({"concepts": len(b.concepts), "donnees": len(b.donnees), "liens": len(b.liens), "questions": len(b.questions),
                "a_lire": b.a_lire} if ecrit else {})}


def tables_oubliees(projet: Path) -> list[str]:
    """Parcours unique : chaque table d'un script SQL déposé est citée par un élément du modèle, ou écartée dans `ignores`."""
    from moteur import livraison
    d, m, pb = charger(projet, "dictionnaire"), charger(projet, "mcd"), []
    for s in charger(projet, "cadrage")["sources"]:
        if not s["chemin"].lower().endswith(".sql"):
            continue
        try:
            tables = livraison.lire_sql(conversion.texte_brut(projet / s["chemin"]))["tables"]
        except (ErreurProjet, OSError, IndexError, AttributeError):
            continue            # un SQL que ce lecteur ne comprend pas : l'agent l'a lu, lui
        dits = [x.get("citation", "") for l in (*d.values(), *m.values()) if isinstance(l, list) for e in l if isinstance(e, dict) for x in e.get("sources") or [] if x.get("ref") == s["id"]]
        dits += [i["element"] for i in d["ignores"] if i["source"] == s["id"]]
        pb += [f"table {t} de {s['id']} : aucun élément du modèle ne la cite ; modélise-la, ou écris dans `ignores` pourquoi elle n'est pas reprise"
               for t in tables if not any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", x, re.I) for x in dits)]
        pb += _colonnes_oubliees(s["id"], tables, dits, [x["nom"] for x in [*d["donnees"], *d["concepts"]]])
    return pb


def _colonnes_oubliees(source: str, tables: dict, dits: list[str], noms: list[str]) -> list[str]:
    """Une table reprise à moitié : la colonne que personne ne nomme disparaîtrait sans bruit. Les clés techniques ne comptent pas."""
    def mots(x: str) -> set[str]:
        return {re.sub(r"(?<=\w{3})(es|e|s|x)$", "", m) for m in re.findall(r"[a-z0-9]+", alertes._simple(x).replace("_", " "))}      # « prevu », « prévue »
    connus, pb = [mots(x) for x in noms], []
    for t, x in tables.items():
        if any(re.fullmatch(rf"\W*{re.escape(t)}\W*(\(.*\))?\W*", y, re.I | re.S) for y in dits):
            continue        # la table entière est écartée, ou citée en bloc
        cles = {c for f in x["fks"] for c in f[0]} | ({x["pk"][0]} if len(x["pk"]) == 1 and re.fullmatch(r"id|\w*_id|id_\w*", x["pk"][0], re.I) else set())
        absentes = [c for c in x["colonnes"] if c not in cles and not any(re.search(rf"(?<!\w){re.escape(c)}(?!\w)", y, re.I) for y in dits)
                    and not any(mots(c) <= k for k in connus)]
        if absentes:
            pb.append(f"{source}, table {t} : colonnes que rien ne reprend, {', '.join(absentes)} ; ajoute chaque donnée encore utile, ou écris « {t}.{absentes[0]} » dans `ignores` avec la raison")
    return pb


def oublis(projet: Path, dico: dict) -> list[str]:
    """Une table du brouillon ne disparaît pas sans raison : elle est citée par un élément, ou ignorée explicitement."""
    f = _fichier(projet)
    if not f.is_file():
        return []
    try:
        tables = json.loads(f.read_text(encoding="utf-8"))["dictionnaire"]["concepts"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError):
        return []           # brouillon altéré : `reste` le signale
    pb = []
    for t in tables:
        ref, nom = t["sources"][0]["ref"], t["nom"].split(".")[-1]
        textes = [s["citation"] for e in dico["concepts"] for s in e["sources"] if s.get("ref") == ref and "citation" in s]
        textes += [i["element"] for i in dico["ignores"] if i["source"] == ref]
        # Une colonne ignorée (« Client.Id ») ne dit rien de la table elle-même.
        if not any(re.search(rf"(?<!\w){re.escape(nom)}(?![\w.])", x, re.I) for x in textes):
            pb.append(f"table {t['nom']} de {ref} : ni concept qui la cite, ni entrée dans `ignores`")
    return pb
