"""Le script écrit par l'agent dit-il exactement le schéma validé ? Lecture du texte, sans serveur ni bibliothèque. Sans IA.

Pour une base SQL, chaque CREATE TABLE, ALTER TABLE, CREATE INDEX, VIEW et TRIGGER est lu, dans n'importe quel dialecte : tables, colonnes, obligation, famille du type,
clés, unicités, contrôles, suppression en cascade. Les règles se retrouvent par leur nom. Pour une base NoSQL, ou un modèle fait de tables traduit
en documents, chaque nom est cherché dans le texte : c'est plus faible, et le rapport le dit.
Ce qu'une base ne sait pas tenir s'écrit dans le script : `NON GARANTI : <nom> : <raison>`.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from moteur import bases, neutre, versions
from moteur.commun import DOCUMENTS, ErreurProjet, charger, empreinte, famille, sha_fichier

ANNONCE = "Conforme au schéma validé. Non exécuté."
FAMILLES = {
    "texte": r"char|text|string|clob|enum|citext", "entier": r"int|number|numeric|serial|identity", "grand_entier": r"int|number|numeric|serial|identity",
    "decimal": r"dec|num|money", "booleen": r"bool|bit|tinyint|number|int|char", "date": r"date", "date_heure": r"time|date", "date_heure_fuseau": r"time",
    "heure": r"time|interval|char", "uuid": r"uuid|uniqueidentifier|raw|binary|char|string|text", "binaire": r"bin|blob|bytea|bytes|raw|image",
    "flottant": r"float|double|real|number", "json": r"json|variant|text|char|clob|super|string"}
NON_GARANTI = re.compile(r"NON GARANTI\s*:\s*([\w-]+)\s*:\s*(\S.*)")
NOM = r'(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w$#]+)'
CHEMIN = rf"{NOM}(?:\s*\.\s*{NOM})*"


# --- lecture d'un texte SQL ---------------------------------------------------------------------------
def _propre(x: str) -> str:
    return re.split(r"\s*\.\s*", x.strip())[-1].strip('"`[] ').lower() if not re.fullmatch(r'`[^`]*`', x.strip()) else x.strip("`").split(".")[-1].lower()


def _nettoyer(sql: str) -> str:
    """Sans commentaire ; les textes gardent leur contenu, pour chercher les valeurs."""
    return re.sub(r"('(?:[^']|'')*')|--[^\n]*|/\*.*?\*/", lambda m: m[1] or " ", sql, flags=re.S)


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


def _contrainte(t: dict, x: str) -> bool:
    """Une contrainte de table, dans un CREATE ou un ALTER. Faux si c'est une colonne."""
    m = re.match(rf"\s*(?:CONSTRAINT\s+({NOM})\s+)?(PRIMARY\s+KEY|FOREIGN\s+KEY|UNIQUE|CHECK)\b", x, re.I)
    if not m:
        return False
    genre, p = m[2].upper().split()[0], x.find("(", m.end())
    if p < 0:
        return False
    dedans, suite, nom = x[p + 1:_fin(x, p)], x[_fin(x, p) + 1:], _propre(m[1]) if m[1] else None
    if genre == "PRIMARY":
        t["pk"] = _cols(dedans)
    elif genre == "UNIQUE":
        t["uniques"].append((nom, _cols(dedans)))
    elif genre == "CHECK":
        t["checks"].append((nom, dedans))
    elif r := re.search(rf"REFERENCES\s+({CHEMIN})\s*(\()?", suite, re.I):
        cibles = _cols(suite[r.end():_fin(suite, r.end() - 1)]) if r[2] else []
        t["fks"].append((_cols(dedans), _propre(r[1]), cibles, _suppression(suite)))
    return True


def _colonne(t: dict, x: str) -> None:
    m = re.match(rf"\s*({NOM})\s*(.*)", x, re.S)
    nom, reste = _propre(m[1]), m[2]
    sans = re.sub(r"'(?:[^']|'')*'", "''", reste)
    type_ = re.match(r"(?:GENERATED\b.*|AS\b.*|[\w\s]+?(?=\bCONSTRAINT\b|\bNOT\b|\bNULL\b|\bDEFAULT\b|\bPRIMARY\b|\bUNIQUE\b|\bCHECK\b|\bREFERENCES\b|\bCOLLATE\b|\bGENERATED\b|\bIDENTITY\b|"
                     r"\bAUTO_INCREMENT\b|\bAUTOINCREMENT\b|\bCOMMENT\b|\bOPTIONS\b|\(|$))(\s*\([^)]*\))?", sans, re.I | re.S)
    calculee = bool(re.match(r"\s*AS\b", sans, re.I) or re.search(r"\bGENERATED\s+ALWAYS\s+AS\s*\(|\bAS\s*\(", sans, re.I))
    t["colonnes"][nom] = {"type": (type_[0] if type_ else sans).strip().lower(), "obligatoire": bool(re.search(r"\bNOT\s+NULL\b|\bPRIMARY\s+KEY\b", sans, re.I)),
                          "sql": reste, "calculee": calculee}
    if re.search(r"\bPRIMARY\s+KEY\b", sans, re.I):
        t["pk"] = [nom]
    if u := re.search(rf"(?:CONSTRAINT\s+({NOM})\s+)?\bUNIQUE\b", sans, re.I):
        t["uniques"].append((_propre(u[1]) if u[1] else None, [nom]))
    if r := re.search(rf"\bREFERENCES\s+({CHEMIN})\s*(\(([^)]*)\))?", sans, re.I):
        t["fks"].append(([nom], _propre(r[1]), _cols(r[3]) if r[3] else [], _suppression(sans)))
    for k in re.finditer(rf"(?:CONSTRAINT\s+({NOM})\s+)?\bCHECK\s*\(", reste, re.I):
        t["checks"].append((_propre(k[1]) if k[1] else None, reste[k.end():_fin(reste, k.end() - 1)]))


def lire_sql(sql: str) -> dict:
    s = _nettoyer(sql)
    out: dict = {"tables": {}, "index": [], "vues": set(), "objets": set()}
    corps = []
    for m in re.finditer(rf"\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:(?:GLOBAL|LOCAL|TEMP|TEMPORARY|TRANSIENT)\s+)*TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?({CHEMIN})\s*\(", s, re.I):
        t = {"colonnes": {}, "pk": [], "uniques": [], "fks": [], "checks": []}
        nom = _propre(m[1])
        if nom in out["tables"]:
            raise ErreurProjet(f"la table {nom} est créée deux fois")
        corps.append((m.start(), _fin(s, m.end() - 1)))
        for x in _decouper(s[m.end():corps[-1][1]]):
            if not _contrainte(t, x) and not re.match(r"\s*(INDEX|KEY|PERIOD)\b", x, re.I):
                _colonne(t, x)
        out["tables"][nom] = t
    out["reste"] = "".join(s[a:b] for a, b in zip([0, *(x[1] for x in corps)], [*(x[0] for x in corps), len(s)])).lower()     # le code, hors des tables
    for m in re.finditer(rf"\bALTER\s+TABLE\s+(?:ONLY\s+|IF\s+EXISTS\s+)*({CHEMIN})\s+(?:WITH\s+\w+\s+)?ADD\s+\(?\s*((?:CONSTRAINT|PRIMARY|FOREIGN|UNIQUE|CHECK)\b[^;]*)", s, re.I):
        if t := out["tables"].get(_propre(m[1])):
            for x in re.split(r",\s*ADD\s+(?=CONSTRAINT|PRIMARY|FOREIGN|UNIQUE|CHECK)", m[2], flags=re.I):
                _contrainte(t, x)
    for m in re.finditer(rf"\bCREATE\s+(UNIQUE\s+)?(?:(?:NONCLUSTERED|CLUSTERED|BITMAP)\s+)*INDEX\s+(?:CONCURRENTLY\s+)?(?:IF\s+NOT\s+EXISTS\s+)?({NOM})\s+ON\s+({CHEMIN})\s*(?:USING\s+\w+\s*)?\(", s, re.I):
        fin = _fin(s, m.end() - 1)
        out["index"].append((_propre(m[2]), _propre(m[3]), _cols(s[m.end():fin]), bool(m[1]), re.split(r";|\n\s*GO\b", s[fin + 1:], maxsplit=1, flags=re.I)[0]))
    for m in re.finditer(rf"\bCREATE\s+(?:OR\s+(?:REPLACE|ALTER)\s+)?(?:\w+\s+)*?(VIEW|TRIGGER|FUNCTION|PROCEDURE)\s+(?:IF\s+NOT\s+EXISTS\s+)?({CHEMIN})", s, re.I):
        out["vues" if m[1].upper() == "VIEW" else "objets"].add(_propre(m[2]))
    return out


# --- comparaison ---------------------------------------------------------------------------------------
def _type_convient(voulu: dict, ecrit: str) -> str | None:
    if not re.search(FAMILLES[voulu["base"]], ecrit):
        return f"type {ecrit or 'absent'}, {voulu['base']} attendu"
    n = re.search(r"\(\s*(\d+)(?:\s*(?:char|byte))?\s*(?:,\s*(\d+))?\s*\)", ecrit)
    if voulu["base"] == "texte" and voulu.get("longueur") and n and int(n[1]) != voulu["longueur"]:
        return f"longueur {n[1]}, {voulu['longueur']} attendue"
    if voulu["base"] == "decimal" and voulu.get("precision") and n and (int(n[1]), int(n[2] or 0)) != (voulu["precision"], voulu["echelle"] or 0):
        return f"précision {n[1]},{n[2] or 0}, {voulu['precision']},{voulu['echelle'] or 0} attendue"
    return None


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


def comparer_sql(mpd: dict, sql: str) -> list[str]:
    lu, avoues, pb = lire_sql(sql), {m[1].lower() for m in NON_GARANTI.finditer(sql)}, []
    voulues = {t["nom"].lower(): t for t in mpd["tables"]}
    pb += [f"table oubliée : {t['nom']}" for n, t in voulues.items() if n not in lu["tables"]]
    pb += [f"table ajoutée ou renommée : {n}" for n in lu["tables"] if n not in voulues]
    texte = _nettoyer(sql).lower()

    def nomme(nom: str) -> bool:
        return re.search(rf"(?<![\w$]){re.escape(nom.lower())}(?![\w$])", texte) is not None or nom.lower() in avoues
    for n, t in voulues.items():
        if (e := lu["tables"].get(n)) is None:
            continue
        cols = {c["nom"].lower(): c for c in t["colonnes"]}
        pb += [f"{t['nom']} : colonne oubliée, {c['nom']}" for k, c in cols.items() if k not in e["colonnes"]]
        pb += [f"{t['nom']} : colonne ajoutée ou renommée, {k}" for k in e["colonnes"] if k not in cols]
        pk = [x.lower() for x in t["cle_primaire"]["colonnes"]]
        for k, c in cols.items():
            if (x := e["colonnes"].get(k)) is None:
                continue
            if c.get("calcul") and not x["calculee"] and k not in avoues:
                pb.append(f"{t['nom']}.{c['nom']} : n'est pas calculée par la base")
            if not c.get("calcul") and not x["calculee"]:
                if x["obligatoire"] == c["nullable"] and k not in pk:
                    pb.append(f"{t['nom']}.{c['nom']} : {'obligatoire' if x['obligatoire'] else 'facultative'} dans le script, l'inverse dans le schéma")
                if dit := _type_convient(c["type"], x["type"]):
                    pb.append(f"{t['nom']}.{c['nom']} : {dit}")
                if c["defaut"] and not re.search(r"\bdefault\b", x["sql"], re.I) and not re.search(rf"\bdefault\b[^;]*\bfor\s+\W?{re.escape(k)}\b", texte):
                    pb.append(f"{t['nom']}.{c['nom']} : valeur par défaut oubliée")
        if e["pk"] != pk and t["cle_primaire"]["nom"].lower() not in avoues:
            pb.append(f"{t['nom']} : clé primaire ({', '.join(e['pk']) or 'absente'}), ({', '.join(pk)}) attendue")
        fks = {(tuple(f["colonnes"]), f["table"].lower(), f["suppression"]): f for f in t["cles_etrangeres"]}
        fks = {(tuple(x.lower() for x in a), b, s): f for (a, b, s), f in fks.items()}
        lues = {(tuple(a), b, s): c for a, b, c, s in e["fks"]}
        sans_cascade = {(a, b) for (a, b, _), f in fks.items() if f["nom"].lower() in avoues}       # déclarée, mais la base ne sait pas propager
        pb += [f"{t['nom']} : clé étrangère oubliée ou différente, {f['nom']} ({', '.join(f['colonnes'])}) vers {f['table']}, suppression {f['suppression']}"
               for k, f in fks.items() if (k not in lues or lues[k] and lues[k] != [x.lower() for x in f["colonnes_cibles"]]) and f["nom"].lower() not in avoues]
        pb += [f"{t['nom']} : clé étrangère en trop, ({', '.join(a)}) vers {b}, suppression {s}" for a, b, s in lues if (a, b, s) not in fks and (a, b) not in sans_cascade]
        uniques = [(a, sorted(b)) for a, b in e["uniques"]] + [(a, sorted(c)) for a, b, c, u, _ in lu["index"] if u and b == n]
        for u in t["uniques"]:
            trouve = any(b == sorted(x.lower() for x in u["colonnes"]) or a == u["nom"].lower() for a, b in uniques)
            if not trouve and not (u.get("condition") and nomme(u["nom"])) and u["nom"].lower() not in avoues:
                pb.append(f"{t['nom']} : unicité oubliée, {u['nom']} ({', '.join(u['colonnes'])})")
        permis = [sorted(x.lower() for x in u["colonnes"]) for u in t["uniques"]] + [sorted(pk)]
        noms = {u["nom"].lower() for u in t["uniques"]}
        pb += [f"{t['nom']} : unicité en trop, ({', '.join(b)})" for a, b in uniques if b not in permis and a not in noms]
        for k in t["checks"]:
            corps = next((c for a, c in e["checks"] if a == k["nom"].lower()), None)
            if corps is None:
                if not nomme(k["nom"]):
                    pb.append(f"{t['nom']} : contrôle oublié, {k['nom']}")
                continue
            absents = [x for x in _colonnes_de(k["expression"]) if x.lower() not in corps.lower()] + [
                x for x in _valeurs(k["expression"]) if x.lower().replace("'", "''") not in corps.lower()]
            if absents:
                pb.append(f"{t['nom']} : contrôle {k['nom']} différent, il ne parle pas de {', '.join(absents)}")
        noms = {k["nom"].lower() for k in t["checks"]}
        booleens = {c for c, x in cols.items() if x["type"]["base"] in ("booleen", "json")}      # une base sans ce type l'imite par un contrôle
        pb += [f"{t['nom']} : contrôle en trop, {a or c[:60]}" for a, c in e["checks"] if a not in noms and not any(b in c.lower() for b in booleens)]
        for i in t["index"]:
            if not any(b == n and c == [x.lower() for x in i["colonnes"]] for _, b, c, _, _ in lu["index"]) and i["nom"].lower() not in avoues:
                pb.append(f"{t['nom']} : index oublié, {i['nom']} ({', '.join(i['colonnes'])})")
        for genre, cle in (("cycle de vie", "transitions"), ("verrou", "verrous"), ("maximum", "maximums")):
            for x in t.get(cle, []):
                if not nomme(x["nom"]):
                    pb.append(f"{t['nom']} : {genre} oublié, {x['nom']}")
                elif x["nom"].lower() not in avoues and (vides := [v for v in _mots_du_controle(x) if v.lower() not in lu["reste"]]):
                    pb.append(f"{t['nom']} : {genre} {x['nom']} vide ou incomplet, son code ne parle pas de {', '.join(vides)}")
    pb += [f"vue oubliée : {v['nom']}" for v in mpd.get("vues", []) if v["nom"].lower() not in lu["vues"] and v["nom"].lower() not in avoues]
    return pb + _regles(mpd, sql)


def _regles(mpd: dict, brut: str) -> list[str]:
    """Une règle écrite en clair se retrouve par son numéro, en commentaire, là où le script la tient."""
    return [f"règle oubliée : {r['id']} ({r['enonce'][:80]}) ; cite son numéro en commentaire là où tu la garantis, ou écris NON GARANTI"
            for r in mpd.get("regles", []) if not re.search(rf"\b{r['id']}\b", brut)]


def noms_attendus(mpd: dict) -> list[str]:
    if mpd["type"] == "relationnel":
        return [x for t in mpd["tables"] for x in (t["nom"], *(c["nom"] for c in t["colonnes"]))]
    from moteur import documents
    return [x for c in mpd["collections"] for x in (c["nom"], *(chemin.split(".")[-1].strip("[]") for chemin, _ in documents.parcourir(c["champs"])))]


def comparer_noms(mpd: dict, texte: str) -> list[str]:
    avoues = {m[1].lower() for m in NON_GARANTI.finditer(texte)}
    # Un élément rangé dans son parent n'a plus besoin de sa référence vers lui : le script le dit, et ne la garde pas pour rien.
    avoues |= {m[1].lower() for m in re.finditer(r"IMBRIQU[ÉE]\s*:\s*(\w+)", texte)}
    pb = [f"nom absent du script : {x}" + (f" ; si l'élément est rangé dans son parent, écris `IMBRIQUÉ : {x}` en commentaire" if x.lower().endswith("id") else "") for x in dict.fromkeys(noms_attendus(mpd))
          if not re.search(rf"(?<!\w){re.escape(x)}(?!\w)", texte, re.I) and x.lower() not in avoues]
    return pb + _regles(mpd, texte)


# --- scripts du projet -----------------------------------------------------------------------------------
def scripts(projet: Path, base: str) -> list[Path]:
    nom = bases.fichier(base)
    return sorted(f for f in (projet / "scripts").glob(f"{nom}.*") if f.is_file() and not f.name.startswith(f"{nom}.evolution."))


def _registre(projet: Path) -> dict:
    f = projet / "sortie" / "scripts.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def _etat(projet: Path, base: str) -> dict:
    return {"schema": empreinte(neutre.schema(projet)), "fichiers": {f.name: sha_fichier(f) for f in scripts(projet, base)}}


def reste(projet: Path) -> list[str]:
    """Bases dont le script manque, a changé, ou traduit un schéma d'avant."""
    fiches = _registre(projet)
    return [b for b in charger(projet, "cadrage")["bases"] if {k: (fiches.get(b) or {}).get(k) for k in ("schema", "fichiers")} != _etat(projet, b)
            or not all((projet / "sortie" / f).is_file() for f in fiches[b]["fichiers"])]


def ecarts(projet: Path, base: str) -> tuple[list[str], str]:
    mpd, textes = neutre.schema(projet), [f.read_text(encoding="utf-8-sig") for f in scripts(projet, base)]
    if not textes:
        raise ErreurProjet(f"écris d'abord projets/{projet.name}/scripts/{bases.fichier(base)}.sql, ou avec l'extension de cette base")
    tout = "\n".join(textes)
    if bases.est_sql(base) and mpd["type"] == "relationnel":
        return comparer_sql(mpd, tout), "structure lue dans le texte"
    return comparer_noms(mpd, tout), "noms cherchés dans le texte, un contrôle plus faible"


def livrer(projet: Path, base: str) -> dict:
    """Compare, puis copie le script dans sortie/. Un écart se corrige par l'agent : ce que l'utilisateur a validé n'a pas changé."""
    if base not in charger(projet, "cadrage").get("bases", []):
        raise ErreurProjet(f"{base} n'est pas une base choisie pour ce projet : {', '.join(charger(projet, 'cadrage').get('bases', []))}")
    pb, comment = ecarts(projet, base)
    if pb:
        return {"conforme": False, "ecarts": pb[:40], **({"autres": len(pb) - 40} if len(pb) > 40 else {}), "a_faire": "corrige le script, jamais le schéma, puis relance"}
    (projet / "sortie").mkdir(exist_ok=True)
    fiches, bruts = _registre(projet), []
    for f in scripts(projet, base):
        bruts.append(f.read_text(encoding="utf-8-sig"))
        (projet / "sortie" / f.name).write_bytes(f.read_bytes())
    non = [f"{m[1]} : {m[2].strip().rstrip('*/').strip()}" for m in NON_GARANTI.finditer("\n".join(bruts))]
    if x := bases.NON_APPLIQUE.get(base):
        non.insert(0, f"{', '.join(x)} : {bases.nom(base)} les déclare sans les appliquer ; à contrôler au chargement")
    fiches[base] = {**_etat(projet, base), "controle": comment, "non_garanti": non, "date": date.today().isoformat()}
    versions.deposer(projet / "sortie" / "scripts.json", {b: x for b, x in fiches.items() if b in charger(projet, "cadrage")["bases"]})
    return {"conforme": True, "annonce": ANNONCE, "controle": comment, "fichiers": [f"projets/{projet.name}/sortie/{f}" for f in fiches[base]["fichiers"]], "non_garanti": non}


def rapport(projet: Path) -> Path:
    """Une page : les scripts, ce que chaque base ne tient pas, ce qui reste à l'application."""
    mpd, fiches = neutre.schema(projet), _registre(projet)
    L = [f"# Rapport : {projet.name}", "", f"**{ANNONCE}** Essayez chaque script sur une base vide avant la mise en service.", "Le contrôle lit le texte : tables, colonnes, clés et contraintes sont comparées ; pour un trigger, il vérifie sa présence et les valeurs qu'il cite, pas sa logique.",
         "", "| Base | Script | Contrôle |", "|---|---|---|"]
    L += [f"| {bases.nom(b)} | {', '.join(f'[{f}]({f})' for f in x['fichiers'])} | {x['controle']} |" for b, x in fiches.items()]
    for b, x in fiches.items():
        if x["non_garanti"]:
            L += ["", f"## Ce que {bases.nom(b)} ne garantit pas", "", *(f"- {y}" for y in x["non_garanti"])]
    for titre, cle in (("Laissé à l'application", "hors_base"), ("À savoir", "avertissements")):
        if mpd.get(cle):
            L += ["", f"## {titre}", "", *(f"- {' '.join(y.split())}" for y in mpd[cle])]
    L += ["", "Détails : [dossier de conception](dossier.md)" + (", [matrice des dépendances](dependances.md)" if (projet / "sortie" / "dependances.md").is_file() else "")
          + (", [schéma physique](mpd.svg)" if famille(projet) not in DOCUMENTS else "") + "."]
    f = projet / "sortie" / "rapport.md"
    f.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    return f
