"""Étape 4 : le script de chaque essai, exécuté dans une base jetable, puis les 25 scénarios. Appels payants. Voir protocole.md.

    python tests/evaluation/grande-mesure/scripts_sql.py <numéro du projet> B-1 C-1 …

Écrit rendus-<n>/<essai>/script/ : schema.sql, tests.json, resultat.json. Seules les bases de base_jetable() sont ouvertes.
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from banc import BASE, PLAFOND_TOTAL, RACINE, appel, demander
from essais import COMMUN, EXPERT, LIMITE, LIRE, OUTILS, nom, outil_c

sys.path.insert(0, str(RACINE / ".sddm"))
from moteur.dialectes import postgresql as pg  # noqa: E402
from moteur.dialectes.base import sans_effet  # noqa: E402

_serveur = threading.Lock()         # un seul démarrage de serveur à la fois
TRADUIRE = """Tu traduis des scénarios métier en SQL, pour éprouver une base PostgreSQL. Tu reçois le script qui crée la base (déjà exécuté, base vide) et 25 scénarios.
Tu ne juges pas la base et tu ne la changes pas : aucun CREATE, ALTER ni DROP, aucun BEGIN ni COMMIT. Chaque scénario se joue seul, dans une base vide, puis s'annule.
Pour chaque scénario, rends :
- `preparation` : les INSERT et UPDATE qui mettent en place ce qui existe déjà. Remplis toutes les colonnes obligatoires et respecte tous les contrôles du script : la préparation doit passer.
- `action` : ce que le scénario tente d'écrire, et rien d'autre.
- `temoin`, seulement pour un scénario à refuser : la même écriture que l'action, avec le moins de différences possible, mais qui respecte la règle. Elle doit passer, à partir de la même préparation. Elle prouve que le refus vient de la bonne règle.
Écris une valeur explicite pour les clés dont tu as besoin plus loin, ou retrouve-les par une sous-requête sur un code. Une contrainte différée se vérifie à la fin de la préparation, puis à la fin de l'action : mets ensemble, dans la même partie, ce qui doit être écrit ensemble.
Traduis le fond : si la base range l'information autrement que le récit, écris-la là où elle la range. Si la règle porte sur une donnée que la base calcule elle-même dans une vue, cherche l'écriture qui mène au cas décrit.
Un scénario que les tables ne permettent pas d'écrire : `{"impossible": "donnee_absente"|"structure_l_interdit", "raison": "…"}`. `donnee_absente` : la base n'a nulle part où mettre l'information, ou ne peut pas représenter le cas. `structure_l_interdit` : l'état interdit ne peut pas exister, par la forme même des tables.
Une base qui n'a pas la règle doit quand même recevoir le test : n'écris pas « impossible » parce que tu penses qu'elle acceptera.
Rends seulement un objet JSON : {"scenarios": {"A01": {"preparation": "sql", "action": "sql"}, "N01": {"preparation": "sql", "action": "sql", "temoin": "sql"}, …}}"""
REPARER = """Voici ce qu'a donné ton SQL. Ces scénarios ne testent pas encore ce qu'ils disent : la préparation échoue, ou le témoin échoue, ou l'action échoue par une faute de ton SQL.
Corrige ton SQL, jamais l'intention du scénario. Si c'est bien la base qui refuse à tort un cas permis, garde ton SQL tel quel. Rends le même objet JSON, avec seulement les scénarios ci-dessous."""
ARBITRER = """Une base PostgreSQL a été éprouvée par des scénarios. Certains ont donné un résultat contraire à celui attendu. Tu n'as écrit ni la base, ni les tests.
Pour chaque scénario, dis d'où vient l'écart : `test`, si le SQL du test est fautif ou ne traduit pas le scénario ; `base`, si la base accepte ce qu'elle doit refuser, ou refuse ce qu'elle doit accepter, ou n'a pas de place pour le cas.
Si c'est le test, donne le SQL juste. Le même SQL sera rejoué : il ne comptera que s'il donne le résultat attendu. Mêmes règles : `preparation`, `action`, et `temoin` pour un refus (la même écriture, qui respecte la règle et doit passer). Aucun CREATE, ALTER, DROP, BEGIN ni COMMIT.
Rends seulement un objet JSON : {"scenarios": {"N03": {"faute": "base"|"test", "raison": "une phrase", "preparation": "…", "action": "…", "temoin": "…"}, …}}. Sans correction, pas de SQL."""


def sans_commentaires(sql: str) -> str:
    """Les commentaires disent parfois quel outil a écrit le script : le traducteur ne doit pas le savoir."""
    morceaux = re.split(r"('(?:[^']|'')*')", sql)
    for i in range(0, len(morceaux), 2):
        morceaux[i] = re.sub(r"/\*.*?\*/", "", re.sub(r"--[^\n]*", "", morceaux[i]), flags=re.S)
    return re.sub(r"\n\s*\n+", "\n\n", "".join(morceaux)).strip()


def ouvrir():
    for n in range(3):
        try:
            return pg.base_jetable()
        except Exception:  # noqa: BLE001
            time.sleep(5 * (n + 1))
    return pg.base_jetable()


def executer(script: str) -> list[str]:
    with _serveur, ouvrir() as b:
        return b.executer(script)


def _partie(cur, sql: str) -> str | None:
    for x in pg.decouper(sql or ""):
        if re.match(r"(BEGIN|START|COMMIT|END|ROLLBACK|CREATE|ALTER|DROP)\b", x.strip(), re.I):
            return f"interdit dans un test : {x[:60]}"
        cur.execute(x)
        if sans_effet(x, cur.rowcount):
            return f"aucune ligne touchée : {x[:120]}"
    return None


def jouer_un(cx, preparation: str, suite: str) -> dict:
    """{ou: preparation|action|ok, message}. Les contraintes différées se vérifient à la fin de chaque partie."""
    with cx.cursor() as cur:
        cur.execute("BEGIN")
        ou = "preparation"
        try:
            for ou, sql in (("preparation", preparation), ("action", suite)):
                if x := _partie(cur, sql):
                    return {"ou": ou, "message": x, "test": True}
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")
                cur.execute("SET CONSTRAINTS ALL DEFERRED")
            return {"ou": "ok", "message": ""}
        except pg_erreurs() as exc:
            code = getattr(exc, "pgcode", "") or ""
            # 42 : SQL mal écrit ; 22 : valeur mal formée ; 23502 : colonne obligatoire oubliée.
            return {"ou": ou, "message": f"{str(exc).strip()[:400]} [{code}]", "code": code, "test": ou == "preparation" or code[:2] == "42" or code == "23502"}
        finally:
            cur.execute("ROLLBACK")


def pg_erreurs():
    import psycopg2
    return psycopg2.Error


def jouer(script: str, tests: dict, scenarios: list[dict]) -> dict:
    out = {}
    with _serveur, ouvrir() as b:
        if pb := b.executer(script):
            return {"script": pb}
        for s in scenarios:
            t, i = tests.get(s["id"]) or {"impossible": "donnee_absente", "raison": "non traduit"}, s["id"]
            if t.get("impossible"):
                out[i] = {"juste": False, "etat": t["impossible"], "message": t.get("raison", "")}
                continue
            r = jouer_un(b.cx, t.get("preparation", ""), t.get("action", ""))
            if s["attendu"] == "accepte":
                out[i] = {"juste": r["ou"] == "ok", "etat": "accepté" if r["ou"] == "ok" else "préparation en échec" if r["ou"] == "preparation" else "refusé à tort", "message": r["message"], "revoir": bool(r.get("test"))}
            elif r["ou"] == "ok":
                out[i] = {"juste": False, "etat": "accepté à tort", "message": "", "revoir": False}
            elif r.get("test") and r.get("code") != "23502":
                out[i] = {"juste": False, "etat": "test fautif", "message": r["message"], "revoir": True}
            else:
                w = jouer_un(b.cx, t.get("preparation", ""), t["temoin"]) if t.get("temoin") else {"ou": "action", "message": "aucun témoin"}
                out[i] = {"juste": w["ou"] == "ok", "etat": "refusé" if w["ou"] == "ok" else "témoin en échec", "message": r["message"], "temoin": w["message"], "revoir": w["ou"] != "ok"}
    return out


# --- le script de chaque voie -------------------------------------------------------------------------
def script_b(essai: str, n: int, d: Path, limite: float) -> dict:
    rendu = BASE / f"rendus-{n}" / essai
    shutil.copytree(rendu / "apres", d / "travail")
    shutil.copytree(BASE / f"essais-{n}" / essai / "methode", d / "travail" / "methode")
    script = (d / "travail" / "schema.sql").read_text(encoding="utf-8")
    r = {"erreurs": executer(script), "usd": 0.0, "secondes": 0, "reparation": False}
    (d / "schema-1.sql").write_text(script, encoding="utf-8")
    if r["erreurs"]:
        x = appel(f"{n} {essai} réparation", "Ton script schema.sql a été lancé dans une base PostgreSQL vide. Erreurs :\n\n" + "\n".join(r["erreurs"][:30]) + "\n\nCorrige schema.sql, et modele.md s'il en dépend.",
                  d / "travail", ajout=COMMUN + "\n\n" + EXPERT, outils=LIRE, limite=limite)
        script = (d / "travail" / "schema.sql").read_text(encoding="utf-8")
        r |= {"reparation": True, "usd": x["usd"], "secondes": x["secondes"], "erreurs_apres": executer(script)}
    return r | {"script": script}


def script_c(essai: str, n: int, d: Path, limite: float) -> dict:
    """La casquette dba, dans une copie. Comme `livrer`, le banc lui rend les refus et les écarts du moteur, trois fois au plus, avant toute exécution."""
    t = d / "travail"
    shutil.copytree(BASE / f"essais-{n}" / essai, t, ignore=shutil.ignore_patterns("projets"))
    shutil.copytree(BASE / f"rendus-{n}" / essai / "apres" / "projet", t / "projets" / nom(n))
    part = outil_c("part", t, n)
    chemin = f"projets/{nom(n)}/scripts/postgresql.sql"
    message = (f"Prends la casquette dba pour le projet {nom(n)}, étape `convertir`, base PostgreSQL. Ta part : {part['a_faire']}. Écris-la dans {chemin}. "
               "`schema` et `livrer` sont déjà pris en charge : le schéma est ci-dessous, et le contrôle se fera après toi ; ne lance aucune commande. Réponds par une ligne.\n\n" + part["schema"])
    r = {"usd": 0.0, "secondes": 0, "reparation": False, "controles": []}
    session = None

    def tour(m: str, poste: str) -> dict:
        nonlocal session
        x = appel(f"{n} {essai} {poste}", m, t, ajout=COMMUN, outils=[o for o in OUTILS["C"] if "(" not in o], session=session, limite=limite)
        session = x["session"]
        r["usd"] += x["usd"]
        r["secondes"] += x["secondes"]
        return outil_c("assembler", t, n)
    a = tour(message, "dba")
    for _ in range(3):
        if not (pb := a["refuses"] or a["ecarts"]):
            break
        r["controles"].append(pb)
        a = tour(f"Le contrôle de `livrer` rend, avant toute exécution :\n- " + "\n- ".join(pb[:40]) + f"\n\nCorrige {chemin}, jamais le schéma.", "dba, contrôle")
    (d / "schema-1.sql").write_text(a["script"], encoding="utf-8")
    r |= {"reste_refuse": a["refuses"] or a["ecarts"], "erreurs": executer(a["script"])}
    if r["erreurs"]:
        a = tour("Le script a été lancé dans une base PostgreSQL vide. Erreurs :\n\n" + "\n".join(r["erreurs"][:30]) + f"\n\nCorrige {chemin}.", "réparation")
        r |= {"reparation": True, "erreurs_apres": executer(a["script"])}
    return r | {"script": a["script"], "ajout": a["ajout"]}


def eprouver(essai: str, n: int) -> dict:
    d, limite = BASE / f"rendus-{n}" / essai / "script", LIMITE if n == 1 else PLAFOND_TOTAL
    f = d / "script.json"
    if f.is_file():
        r = json.loads(f.read_text(encoding="utf-8"))
    else:
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        r = (script_c if essai[0] == "C" else script_b)(essai, n, d, limite)
        (d / "schema.sql").write_text(r["script"], encoding="utf-8")
        f.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    bilan = {k: v for k, v in r.items() if k not in ("script", "ajout")}
    if r.get("erreurs_apres", r["erreurs"]):
        bilan |= {"scenarios_justes": 0, "raison": "le script ne s'exécute pas, même réparé"}
    else:
        bilan |= scenarios(d, r["script"], n, essai, limite)
    (d / "resultat.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"essai": essai, **{k: v for k, v in bilan.items() if k != "details"}}


def scenarios(d: Path, script: str, n: int, essai: str, limite: float) -> dict:
    l = json.loads((BASE / f"projet-{n}" / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]
    nu, ids = sans_commentaires(script), {s["id"] for s in l}
    dit = json.dumps([{k: s[k] for k in ("id", "attendu", "recit", "regle")} for s in l], ensure_ascii=False, indent=1)
    base = f"SCRIPT DE LA BASE\n\n{nu}\n\nSCÉNARIOS\n\n{dit}"
    tests = demander(d / "tests-1.json", f"{n} {essai} scénarios", TRADUIRE, base, lambda x: f"scénarios manquants : {sorted(ids - set(x['scenarios']))}" if ids - set(x["scenarios"]) else None, limite)["scenarios"]
    res = jouer(script, tests, l)

    def reprendre(nom_: str, systeme: str, choisis: list[str], plus: str) -> None:
        nonlocal res
        vus = json.dumps({i: {"sql": tests.get(i), "resultat": {k: v for k, v in res[i].items() if k != "revoir"}} for i in choisis}, ensure_ascii=False, indent=1)
        x = demander(d / f"{nom_}.json", f"{n} {essai} {nom_}", systeme, f"{base}\n\n{plus}À REVOIR\n\n{vus}", lambda y: None if set(y["scenarios"]) <= ids else "identifiant inconnu", limite)["scenarios"]
        for i, t in x.items():
            if i in choisis and (t.get("action") or t.get("impossible")):
                tests[i] = {**t}
        res = jouer(script, tests, l)
        for i, t in x.items():
            if t.get("faute") and i in res:
                res[i]["arbitre"] = f"{t['faute']} : {t.get('raison', '')}"
    if a := [i for i, x in res.items() if x.get("revoir")]:
        reprendre("tests-2", TRADUIRE, a, REPARER + "\n\n")
    if a := [i for i, x in res.items() if not x["juste"]]:
        reprendre("arbitrage", ARBITRER, a, "")
    (d / "tests.json").write_text(json.dumps(tests, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"scenarios_justes": sum(x["juste"] for x in res.values()), "refus_par_structure": [i for i, x in res.items() if x["etat"] == "structure_l_interdit" and i[0] == "N"],
            "faux": {i: f"{x['etat']} ; {x.get('arbitre') or x['message'][:160]}" for i, x in res.items() if not x["juste"]}, "details": res}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[1])
    with ThreadPoolExecutor(3) as ex:
        for r in ex.map(lambda e: eprouver(e, n), sys.argv[2:]):
            print(json.dumps(r, ensure_ascii=False, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
