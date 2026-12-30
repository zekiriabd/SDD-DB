"""Rôles, droits et filtre des lignes, écrits pour chaque base, et de quoi les essayer sous l'identité d'un rôle.

Choix communs :
- le script donne l'état complet : sur SQL Server et PostgreSQL il se relance, et retire d'abord ce qu'il avait donné. Un rôle du
  même nom venu d'ailleurs l'arrête : ses membres recevraient des droits sans que personne l'ait décidé. Sur MySQL et Oracle, qui
  n'annulent pas un CREATE ROLE, tout rôle déjà présent l'arrête dès la première instruction ;
- une table filtrée l'est pour tous, propriétaire compris. Seuls les triggers du schéma voient toutes les lignes : un maximum ou un
  verrou compté sur les seules lignes visibles serait contourné sans bruit ;
- une identité se compare à la lettre près, même si la colonne confond majuscules ou accents ;
- politiques et fonctions portent l'empreinte du projet dans leur nom : un autre projet du même schéma garde les siennes.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from collections.abc import Callable
from contextlib import closing
from types import ModuleType

SQL = {"lire": "SELECT", "ajouter": "INSERT", "modifier": "UPDATE", "supprimer": "DELETE"}
MARQUE = "sddm_droits"


def _prefixe(projet: str) -> str:
    """Empreinte plutôt que nom : avec un rôle de 30 lettres, PostgreSQL couperait à 63 octets."""
    return f"{MARQUE}_{hashlib.sha256(projet.encode()).hexdigest()[:8]}"


def _filtrees(mpd: dict, roles: list[dict]) -> list[dict]:
    """Tables dont au moins un rôle ne voit ou n'écrit que certaines lignes."""
    noms = {t for r in roles for t, a in r["acces"].items() if any(x["lignes"] for x in a.values())}
    return [t for t in mpd["tables"] if t["nom"] in noms]


def _accordes(roles: list[dict], table: str, action: str) -> list[tuple[str, dict | None]]:
    return [(r["nom"], r["acces"][table][action]["lignes"]) for r in roles if action in r["acces"].get(table, {})]


def _grants(d: ModuleType, mpd: dict, roles: list[dict], table: Callable[[dict], str], citer: Callable[[str], str]) -> list[str]:
    out = []
    for r in roles:
        for t in mpd["tables"]:
            a = r["acces"].get(t["nom"], {})
            droits = [SQL[k] + (f" ({', '.join(map(d.citer, a[k]['colonnes']))})" if a[k]["colonnes"] else "") for k in SQL if k in a]
            if droits:
                out.append(f"GRANT {', '.join(droits)} ON {table(t)} TO {citer(r['nom'])};")
    return out


def _colonnes(t: dict) -> dict[str, dict]:
    return {c["nom"]: c for c in t["colonnes"]}


def _une_ligne(x: str) -> str:
    """Pour un commentaire ; sqlcmd lit $(x) même là."""
    return " ".join(x.split()).replace("$(", "$ (")


def _entete(titre: str, roles: list[dict], *suite: str) -> list[str]:
    return [f"-- {_une_ligne(x)}" for x in (
        f"Droits : {titre}. À jouer après le script du schéma, et de nouveau après chaque évolution des tables.",
        "Ne crée ni utilisateur ni mot de passe : l'administrateur rattache chaque compte à son rôle.", *suite,
        *(f"Rôle {r['nom']} : {r['description']} ({', '.join(r['sources'])})" for r in roles))]


# --- SQL Server ------------------------------------------------------------------------------
def _sqlserver(d: ModuleType, mpd: dict, roles: list[dict], projet: str, application: list[str]) -> str:
    filtrees, schema = _filtrees(mpd, roles), d._schema(mpd["tables"][0])
    s, texte = d.citer(schema), d._chaine
    prefixe = _prefixe(projet)
    politique = f"{s}.{d.citer(prefixe)}"
    suite = ["Se relance : les droits qu'il avait donnés sont d'abord retirés."]
    if filtrees:
        suite += [f"Suspendre le filtre des lignes, le temps d'une migration : ALTER SECURITY POLICY {politique} WITH (STATE = OFF); puis ON.",
                  f"Si elle change une colonne filtrée ou renomme une table filtrée, retire-le d'abord : DROP SECURITY POLICY {politique}; puis relance ce script.",
                  "Sans filtre, chaque rôle voit toutes les lignes : ferme les accès pendant ce temps."]
    if cles := _cles(roles):
        suite += [f"À chaque connexion prise, dans un pool comme ailleurs, l'application donne : EXEC sys.sp_set_session_context N'{k}', <valeur>, @read_only = 1;" for k in cles]
    L = [*d.ENTETE.split("\n")[1:], *_entete("SQL Server 2019 et plus", roles, *suite), "SET XACT_ABORT ON;", "BEGIN TRANSACTION;", "DECLARE @sql NVARCHAR(MAX);", ""]
    for r in roles:
        n = texte(r["nom"])
        L += [f"IF DATABASE_PRINCIPAL_ID({n}) IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sys.extended_properties WHERE class = 4 AND name = N'{MARQUE}'",
              f"        AND major_id = DATABASE_PRINCIPAL_ID({n}) AND CONVERT(NVARCHAR(200), value) = {texte(projet)})",
              f"    THROW 50001, {texte(_existe(r['nom']))}, 1;",
              f"IF DATABASE_PRINCIPAL_ID({n}) IS NULL", "BEGIN", f"    CREATE ROLE {d.citer(r['nom'])};",
              f"    EXEC sys.sp_addextendedproperty N'{MARQUE}', {texte(projet)}, N'USER', {n};", "END;"]
    L += ["", "-- Repartir de zéro", f"DROP SECURITY POLICY IF EXISTS {politique};",
          "SELECT @sql = STRING_AGG(CONVERT(NVARCHAR(MAX), N'DROP FUNCTION ' + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';'), N' ')",
          f"    FROM sys.objects WHERE type = N'IF' AND schema_id = SCHEMA_ID({texte(schema)}) AND name LIKE N'{prefixe.replace('_', '[_]')}[_]%';", "EXEC (@sql);",
          "SELECT @sql = STRING_AGG(CONVERT(NVARCHAR(MAX), x.ordre), N' ') FROM (",
          "    SELECT DISTINCT N'REVOKE ' + p.permission_name COLLATE DATABASE_DEFAULT + N' ON ' + QUOTENAME(OBJECT_SCHEMA_NAME(p.major_id)) + N'.'",
          "        + QUOTENAME(OBJECT_NAME(p.major_id)) + N' FROM ' + QUOTENAME(USER_NAME(p.grantee_principal_id)) + N';' AS ordre",
          "    FROM sys.database_permissions AS p JOIN sys.extended_properties AS e ON e.class = 4 AND e.major_id = p.grantee_principal_id",
          f"    WHERE p.class = 1 AND e.name = N'{MARQUE}' AND CONVERT(NVARCHAR(200), e.value) = {texte(projet)}) AS x;", "EXEC (@sql);",
          "", "-- Droits", *_grants(d, mpd, roles, d._table, d.citer)]
    predicats = []
    for t in filtrees:
        cols = _colonnes(t)
        lues = list(dict.fromkeys(x["lignes"]["colonne"] for r in roles for x in r["acces"].get(t["nom"], {}).values() if x["lignes"]))
        for action in SQL:
            f = f"{s}." + d.citer(f"{prefixe}_{t['nom']}_{action}")
            # Dans un trigger du schéma, toutes les lignes comptent.
            permis = ["TRIGGER_NESTLEVEL() > 0"]
            for role, l in _accordes(roles, t["nom"], action):
                qui = f"IS_ROLEMEMBER({texte(role)}) = 1"
                permis.append(f"({qui} AND {_egal_sqlserver(d, cols[l['colonne']], '@c' + str(lues.index(l['colonne'])), l)})" if l else qui)
            corps = (f"CREATE FUNCTION {f} ({', '.join(f'@c{i} {d.type_affiche(cols[c])}' for i, c in enumerate(lues))})\n"
                     f"RETURNS TABLE WITH SCHEMABINDING AS RETURN\n    SELECT 1 AS permis WHERE " + "\n        OR ".join(permis) + ";")
            L.append("EXEC (N'" + corps.replace("'", "''") + "');")
            args = f"{f}({', '.join(map(d.citer, lues))}) ON {d._table(t)}"
            predicats += {"lire": [f"ADD FILTER PREDICATE {args}"], "ajouter": [f"ADD BLOCK PREDICATE {args} AFTER INSERT"],
                          "modifier": [f"ADD BLOCK PREDICATE {args} BEFORE UPDATE", f"ADD BLOCK PREDICATE {args} AFTER UPDATE"],
                          "supprimer": [f"ADD BLOCK PREDICATE {args} BEFORE DELETE"]}[action]
    if predicats:
        L += ["", "-- Lignes", "EXEC (N'" + (f"CREATE SECURITY POLICY {politique}\n    " + ",\n    ".join(predicats) + "\n    WITH (STATE = ON);").replace("'", "''") + "');"]
    return "\ufeff" + "\n".join([*L, "", "COMMIT;", "GO"]) + "\n"


def _egal_sqlserver(d: ModuleType, c: dict, param: str, l: dict) -> str:
    if l["contexte"] is None:
        return f"{param} {d.EXACT} = USER_NAME()"
    v = f"CONVERT(NVARCHAR(4000), SESSION_CONTEXT(N'{l['contexte']}'))"
    return f"{param} {d.EXACT} = {v}" if c["type"]["base"] == "texte" else f"{param} = TRY_CONVERT({d.type_affiche(c)}, {v})"


def _cles(roles: list[dict]) -> list[str]:
    return sorted({x["lignes"]["contexte"] for r in roles for a in r["acces"].values() for x in a.values() if x["lignes"] and x["lignes"]["contexte"]})


def _existe(role: str) -> str:
    return f"le rôle {role} existe déjà et ne vient pas de ce projet : change son nom dans les décisions, ou renomme l'autre ; rien n'a été changé"


# --- PostgreSQL ------------------------------------------------------------------------------
def _postgresql(d: ModuleType, mpd: dict, roles: list[dict], projet: str, application: list[str]) -> str:
    filtrees, t0, texte = _filtrees(mpd, roles), mpd["tables"][0], d._texte
    marque, prefixe = texte(f"{MARQUE}:{projet}"), _prefixe(projet)
    les_miennes = texte(prefixe.replace("_", "\\_") + "\\_%")
    suite = ["Se relance : les droits qu'il avait donnés sont d'abord retirés. À jouer avec le compte propriétaire des tables, qui a CREATEROLE.",
             "Un rôle PostgreSQL vaut pour tout le serveur, ses droits pour cette seule base.",
             "S'arrête si tout le monde peut créer dans le schéma, comme dans public jusqu'à PostgreSQL 14 : un membre d'un rôle y prendrait les droits du propriétaire."]
    if filtrees:
        suite += ["Un superutilisateur, ou un compte BYPASSRLS, voit toujours toutes les lignes : l'application ne s'en sert jamais.",
                  "Une vue lit avec les droits de son propriétaire : crée-la WITH (security_invoker = true), à partir de PostgreSQL 15.",
                  "Suspendre le filtre des lignes, le temps d'une migration : ALTER TABLE … NO FORCE ROW LEVEL SECURITY; puis relancer ce script.",
                  f"Si elle change une colonne filtrée, supprime d'abord les politiques {prefixe}_… de la table : DROP POLICY <nom> ON <table>;"]
    suite += [f"Au début de CHAQUE transaction, l'application donne : SELECT set_config('app.{k}', <valeur>, true); la valeur s'efface à la fin, un pool ne la passe à personne." for k in _cles(roles)]
    L = [*_entete("PostgreSQL 14 et plus", roles, *suite), "SET client_encoding = 'UTF8';", "BEGIN;"]
    if t0.get("schema"):
        L.append(f"SET LOCAL search_path TO {d.citer(t0['schema'])};")
    tables = ", ".join(texte(t["nom"]) for t in mpd["tables"])
    L += ["DO $sddm$", "DECLARE x record;", "BEGIN",
          "    -- Les triggers agissent avec les droits du propriétaire : un opérateur créé là par n'importe qui en hériterait",
          "    IF has_schema_privilege('public', current_schema(), 'CREATE') THEN",
          "        RAISE EXCEPTION USING MESSAGE = format('tout le monde peut créer dans le schéma %I : un membre d''un rôle pourrait y prendre les droits du '",
          "            'propriétaire. Vérifie qui en a besoin, joue REVOKE CREATE ON SCHEMA %I FROM PUBLIC; puis relance ; rien n''a été changé',",
          "            current_schema(), current_schema());", "    END IF;",
          # Un projet renommé, par exemple : ses anciennes politiques s'ajouteraient aux nouvelles.
          f"    SELECT tablename, policyname INTO x FROM pg_policies WHERE schemaname = current_schema() AND tablename IN ({tables})",
          f"        AND policyname LIKE {texte(MARQUE.replace('_', chr(92) + '_') + chr(92) + '_%')} AND policyname NOT LIKE {les_miennes} LIMIT 1;",
          "    IF FOUND THEN",
          "        RAISE EXCEPTION USING MESSAGE = format('la table %s porte déjà la politique %s, d''un autre projet : supprime-la si elle ne sert plus ; '",
          "            'rien n''a été changé', x.tablename, x.policyname);", "    END IF;"]
    for r in roles:
        n = texte(r["nom"])
        L += [f"    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {n}) THEN", f"        CREATE ROLE {d.citer(r['nom'])};",
              f"        COMMENT ON ROLE {d.citer(r['nom'])} IS {marque};",
              f"    ELSIF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = {n} AND shobj_description(oid, 'pg_authid') = {marque}) THEN",
              f"        RAISE EXCEPTION USING MESSAGE = {texte(_existe(r['nom']))};", "    END IF;"]
    L += ["    -- Repartir de zéro",
          f"    FOR x IN SELECT rolname FROM pg_roles WHERE shobj_description(oid, 'pg_authid') = {marque} LOOP",
          "        EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM %I', current_schema(), x.rolname);",
          "        EXECUTE format('GRANT USAGE ON SCHEMA %I TO %I', current_schema(), x.rolname);", "    END LOOP;",
          f"    FOR x IN SELECT tablename, policyname FROM pg_policies WHERE schemaname = current_schema() AND policyname LIKE {les_miennes} LOOP",
          "        EXECUTE format('DROP POLICY %I ON %I', x.policyname, x.tablename);",
          "        -- Une politique posée par quelqu'un d'autre garde son filtre",
          "        IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = current_schema() AND tablename = x.tablename) THEN",
          "            EXECUTE format('ALTER TABLE %I DISABLE ROW LEVEL SECURITY, NO FORCE ROW LEVEL SECURITY', x.tablename);",
          "        END IF;", "    END LOOP;",
          "    -- Un trigger du schéma lit des tables que le rôle ne lit pas toujours : il agit avec les droits du propriétaire",
          "    FOR x IN SELECT DISTINCT g.tgfoid::regprocedure AS f FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid",
          f"        WHERE NOT g.tgisinternal AND c.relnamespace = current_schema()::regnamespace AND c.relname IN ({tables}) LOOP",
          "        EXECUTE format('ALTER FUNCTION %s SECURITY DEFINER SET search_path = %I, pg_temp', x.f, current_schema());",
          "        -- Un trigger joue sans ce droit ; avec lui, un rôle attacherait la fonction à sa propre table et lirait par elle",
          "        EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', x.f);", "    END LOOP;",
          "END;", "$sddm$;", "", *_grants(d, mpd, roles, lambda t: d.citer(t["nom"]), d.citer)]
    for t in filtrees:
        nom, cols = d.citer(t["nom"]), _colonnes(t)
        L += ["", f"ALTER TABLE {nom} ENABLE ROW LEVEL SECURITY, FORCE ROW LEVEL SECURITY;",
              # Le propriétaire est filtré comme les autres, sauf dans un trigger.
              f"DO $sddm$ BEGIN\n    EXECUTE format('CREATE POLICY {prefixe}_triggers ON %I TO %I USING (pg_trigger_depth() > 0)', {texte(t['nom'])},\n"
              f"        (SELECT pg_get_userbyid(relowner) FROM pg_class WHERE relname = {texte(t['nom'])} AND relnamespace = current_schema()::regnamespace));\n"
              "END; $sddm$;"]
        for action, ordre in SQL.items():
            for role, l in _accordes(roles, t["nom"], action):
                si = _egal_postgresql(d, cols[l["colonne"]], l) if l else "true"
                clause = {"ajouter": f"WITH CHECK ({si})", "modifier": f"USING ({si}) WITH CHECK ({si})"}.get(action, f"USING ({si})")
                L.append(f"CREATE POLICY {d.citer(f'{prefixe}_{role}_{action}')} ON {nom} FOR {ordre} TO {d.citer(role)}\n    {clause};")
    return "\n".join([*L, "", "COMMIT;"]) + "\n"


def _egal_postgresql(d: ModuleType, c: dict, l: dict) -> str:
    if l["contexte"] is None:
        return f"{d._exact(c)} = current_user::text"
    v = f"NULLIF(current_setting('app.{l['contexte']}', true), '')"
    return f"{d._exact(c)} = {v}" + ("" if c["type"]["base"] == "texte" else f"::{d.type_affiche(c)}")


# --- MySQL -----------------------------------------------------------------------------------
def _mysql(d: ModuleType, mpd: dict, roles: list[dict], projet: str, application: list[str]) -> str:
    noms = ", ".join(d.citer(r["nom"]) for r in roles)
    suite = ["S'arrête si l'un des rôles existe déjà, sans rien changer : un rôle MySQL vaut pour tout le serveur.",
             "À jouer avec mysql <base> < ce fichier, sans --force : un client qui continue après la première erreur donnerait ces droits au rôle déjà présent.",
             "Un rôle déjà présent peut venir d'ailleurs, rien ne le distingue : SHOW GRANTS FOR <rôle>; dit ce qu'il porte, à lire avant de le supprimer.",
             f"Pour relancer, si ces rôles viennent bien de ce script : DROP ROLE {noms}; puis rattacher de nouveau les comptes à leur rôle.",
             "Un rôle ne joue que s'il est actif : SET DEFAULT ROLE ALL TO <compte>; après l'avoir donné à un compte."]
    if application:
        suite += ["NON GARANTI PAR LA BASE, à la charge de l'application :", *(f"- {x}" for x in application)]
    return "\n".join([*_entete("MySQL 8.0.16 et plus, dans la base du schéma", roles, *suite), f"SET NAMES utf8mb4 COLLATE {d.COLLATION};",
                      f"CREATE ROLE {noms};", *_grants(d, mpd, roles, lambda t: d.citer(t["nom"]), d.citer)]) + "\n"


# --- Oracle ----------------------------------------------------------------------------------
def _oracle(d: ModuleType, mpd: dict, roles: list[dict], projet: str, application: list[str]) -> str:
    filtrees, prefixe = _filtrees(mpd, roles), _prefixe(projet)
    suite = ["À lancer avec le compte propriétaire des tables, qui a CREATE ROLE. S'arrête si l'un des rôles existe déjà.",
             "Oracle valide chaque instruction : arrêté en route, il laisse des rôles, sans aucun droit si l'arrêt précède les GRANT, écrits en dernier.",
             "Un rôle déjà présent peut venir d'ailleurs, rien ne le distingue : lis ROLE_TAB_PRIVS et DBA_ROLE_PRIVS avant de le supprimer.",
             "Pour relancer, si ces rôles viennent bien de ce script : DROP ROLE pour chacun, puis rattacher de nouveau les comptes à leur rôle.",
             "Écrit, jamais essayé : aucune base Oracle disponible."]
    if filtrees:
        suite += ["Le filtre des lignes (VPD) demande une édition Enterprise ou Free, CREATE PROCEDURE, et le droit EXECUTE sur DBMS_RLS, donné par un administrateur.",
                  "Le suspendre, le temps d'une migration : DBMS_RLS.ENABLE_POLICY(USER, '<table>', '<politique>', FALSE), puis TRUE.",
                  "Une procédure du propriétaire voit toutes les lignes, et peut-être une vue aussi : crée-les AUTHID CURRENT_USER et BEQUEATH CURRENT_USER."]
    if _cles(roles):
        suite.append(f"À chaque connexion prise, dans un pool comme ailleurs, l'application donne « {_cles(roles)[0]} » : DBMS_SESSION.SET_IDENTIFIER(<valeur>).")
    # DEFINE d'abord : SQL*Plus lit « & » même dans un commentaire.
    L = ["SET DEFINE OFF", *_entete("Oracle Database 19c et plus", roles, *suite), "SET SQLBLANKLINES ON", "WHENEVER SQLERROR EXIT FAILURE ROLLBACK", "",
         *(f"CREATE ROLE {d.citer(r['nom'])};" for r in roles),
         # Toujours : la décision d'avant filtrait peut-être. Dynamique : sans politique à retirer, DBMS_RLS n'est pas exigé.
         f"BEGIN\n    FOR p IN (SELECT object_name, policy_name FROM user_policies WHERE policy_name LIKE '{prefixe.upper().replace('_', chr(92) + '_')}{chr(92)}_%' ESCAPE '{chr(92)}') LOOP\n"
         "        EXECUTE IMMEDIATE 'BEGIN DBMS_RLS.DROP_POLICY(USER, :1, :2); END;' USING p.object_name, p.policy_name;\n    END LOOP;\nEND;\n/"]
    n = 0
    for t in filtrees:
        cols = _colonnes(t)
        for action, ordre in SQL.items():
            n += 1
            # Le rôle se lit dans la requête de l'utilisateur, pas dans la fonction, qui a les droits du propriétaire.
            permis = []
            for role, l in _accordes(roles, t["nom"], action):
                qui = f"SYS_CONTEXT('SYS_SESSION_ROLES', '{d.nom_physique(role)}') = 'TRUE'"
                permis.append(f"({qui} AND {_egal_oracle(d, cols[l['colonne']], l)})" if l else qui)
            f = f"{prefixe}_F{n}"
            L += [f"CREATE OR REPLACE FUNCTION {d.citer(f)} (proprietaire IN VARCHAR2, objet IN VARCHAR2) RETURN VARCHAR2 AS\nBEGIN\n"
                  "    -- Le propriétaire connecté ne voit rien, bien qu'il reçoive d'office les rôles qu'il crée.\n"
                  "    -- Dans un trigger du schéma, l'utilisateur courant est le propriétaire : toutes les lignes comptent.\n"
                  "    RETURN 'SYS_CONTEXT(''USERENV'', ''SESSION_USER'') <> ''' || proprietaire || ''' AND (SYS_CONTEXT(''USERENV'', ''CURRENT_USER'') = ''' || proprietaire || ''''"
                  + "".join("\n        || ' OR " + x.replace("'", "''") + "'" for x in permis) + " || ')';\nEND;\n/\nSHOW ERRORS",
                  f"BEGIN\n    DBMS_RLS.ADD_POLICY(object_schema => USER, object_name => '{d.nom_physique(t['nom'])}', policy_name => '{prefixe.upper()}_{action.upper()}',\n"
                  f"        function_schema => USER, policy_function => '{d.nom_physique(f)}', statement_types => '{ordre}'"
                  + (", update_check => TRUE" if action in ("ajouter", "modifier") else "") + ");\nEND;\n/"]
    # Les droits en dernier : un arrêt avant ne laisse pas un rôle qui lit tout.
    return "\n".join(x for x in [*L, *_grants(d, mpd, roles, lambda t: d.citer(t["nom"]), d.citer)] if x) + "\n"


def _egal_oracle(d: ModuleType, c: dict, l: dict) -> str:
    q, v = d.citer(c["nom"]), "SYS_CONTEXT('USERENV', 'SESSION_USER')" if l["contexte"] is None else "SYS_CONTEXT('USERENV', 'CLIENT_IDENTIFIER')"
    base = c["type"]["base"]
    # Une valeur mal formée ne trouve aucune ligne : comparer en texte évite une erreur de conversion.
    return f"{q} = {v}" if base == "texte" else f"RAWTOHEX({q}) = UPPER(REPLACE({v}, '-'))" if base == "uuid" else f"TO_CHAR({q}) = {v}"


ECRITURES = {"sqlserver": _sqlserver, "postgresql": _postgresql, "mysql": _mysql, "oracle": _oracle}


def script(d: ModuleType, mpd: dict, roles: list[dict], projet: str, application: list[str]) -> str:
    return ECRITURES[d.NOM](d, mpd, roles, projet, application)


# --- essai sous l'identité d'un rôle ---------------------------------------------------------
# essayer(préparation, rôle, contexte, sql) -> (code d'erreur ou None, message, lignes atteintes ou nombre lu). Rien ne reste après.
# `sql` et les valeurs de `contexte` reçoivent de quoi lire une valeur en administrateur.
ESSAI = re.compile(r"sddm_e_[0-9a-f]{10}(?:_([0-9a-f]{8}))?_\d+u?")      # aucun rôle décidé ne commence par sddm_
ANCIEN = 3600       # secondes : bien plus qu'un essai


def marque_essai() -> str:
    """Nom unique et daté : PostgreSQL ne dit pas quand un rôle a été créé."""
    return f"sddm_e_{secrets.token_hex(5)}_{int(time.time()):08x}"


class _Acteur:
    REFUS: tuple = ()
    AUTRUI: int | str = 0       # un ordre qui vise la ligne d'autrui, lue mais non permise : rien n'est atteint, ou « refus »

    def __init__(self, base, mpd: dict, roles: list[str]) -> None:
        self.base, self.mpd, self.roles = base, mpd, roles

    def compte(self, role: str) -> str:
        """Membre du rôle, au nom unique : c'est lui qui se connecte, comme en vrai."""
        return f"{role}u"

    def balayer(self) -> None:
        """Supprime les rôles qu'un essai interrompu il y a plus d'une heure a laissés sur le serveur."""


def _atteintes(cur, sql: str) -> int:
    return cur.fetchone()[0] if sql.startswith("SELECT") else cur.rowcount


class _ActeurSqlserver(_Acteur):
    REFUS = (229, 230, 33504)       # table, colonne, prédicat de blocage
    AUTRUI = "refus"

    def ouvrir(self) -> None:
        from moteur.sqlserver.connexion import connecter
        self.cx = connecter(self.base.nom)
        cur = self.cx.cursor()
        # Le filtre change dans la transaction de l'essai : des statistiques créées au même moment attendraient deux secondes ce verrou.
        cur.execute("ALTER DATABASE CURRENT SET AUTO_CREATE_STATISTICS OFF")
        for r in self.roles:
            cur.execute(f"CREATE USER [{self.compte(r)}] WITHOUT LOGIN")
            cur.execute(f"ALTER ROLE [{r}] ADD MEMBER [{self.compte(r)}]")
        ligne = cur.execute("SELECT QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) FROM sys.security_policies").fetchone()
        self.politique = ligne and ligne[0]
        self.cles: set[str] = set()

    def essayer(self, prep, role, contexte, sql):
        import pyodbc
        cur = self.cx.cursor()

        def lire(q: str):
            return cur.execute(f"SELECT {q}").fetchone()[0]

        def filtrer(etat: str) -> None:
            if self.politique:
                cur.execute(f"ALTER SECURITY POLICY {self.politique} WITH (STATE = {etat})")
        try:
            cur.execute("BEGIN TRANSACTION")
            filtrer("OFF")
            for x in prep:
                cur.execute(x)
            valeurs, ordre = {k: v(lire) for k, v in contexte.items()}, sql(lire)
            filtrer("ON")
            self.cles |= valeurs.keys()
            for k in self.cles:         # ROLLBACK n'efface pas une valeur de session
                cur.execute("EXEC sys.sp_set_session_context ?, ?", k, valeurs.get(k))
            cur.execute(f"EXECUTE AS USER = N'{self.compte(role)}'")
            return None, "", _atteintes(cur.execute(ordre), ordre)
        except pyodbc.Error as exc:
            message = str(exc.args[-1])
            code = re.search(r"\((\d+)\) \(SQL", message)
            return int(code[1]) if code else 0, message, 0
        finally:
            cur.close()
            fin = self.cx.cursor()
            fin.execute("IF @@TRANCOUNT > 0 ROLLBACK")
            fin.execute("REVERT")

    def fermer(self) -> None:
        """Rôles et comptes sont dans la base jetable : ils partent avec elle."""
        if hasattr(self, "cx"):
            self.cx.close()


class _ActeurPostgresql(_Acteur):
    REFUS = ("42501",)              # droit manquant, ou ligne refusée par une politique

    def balayer(self) -> None:
        import psycopg2
        with closing(psycopg2.connect(**self.base.acces)) as cx, cx.cursor() as cur:
            cx.autocommit = True
            cur.execute("SELECT rolname FROM pg_roles WHERE rolname LIKE 'sddm%'")
            for nom in [n for n, in cur.fetchall() if (m := ESSAI.fullmatch(n)) and m[1] and time.time() - int(m[1], 16) > ANCIEN]:
                try:
                    # Sa base jetable, si elle est restée, retient le rôle.
                    cur.execute("SELECT datname FROM pg_database WHERE datname ~ '^sddm_[0-9a-f]{16}$' AND oid IN (SELECT dbid FROM pg_shdepend "
                                "WHERE refclassid = 'pg_authid'::regclass AND refobjid = (SELECT oid FROM pg_roles WHERE rolname = %s))", (nom,))
                    for base, in cur.fetchall():
                        with closing(psycopg2.connect(**{**self.base.acces, "dbname": base})) as la, la.cursor() as c:
                            la.autocommit = True
                            c.execute(f'DROP OWNED BY "{nom}"')
                    cur.execute(f'DROP ROLE IF EXISTS "{nom}"')
                except psycopg2.Error:      # un autre essai balaie en même temps, ou le rôle sert ailleurs : au prochain
                    pass

    def ouvrir(self) -> None:
        with self.base.cx.cursor() as cur:
            for r in self.roles:
                cur.execute(f'CREATE ROLE "{self.compte(r)}"')
                cur.execute(f'GRANT "{r}" TO "{self.compte(r)}"')

    def essayer(self, prep, role, contexte, sql):
        with self.base.cx.cursor() as cur:
            def lire(q: str):
                cur.execute(f"SELECT {q}")
                return cur.fetchone()[0]
            cur.execute("BEGIN")
            try:
                for x in prep:
                    cur.execute(x)
                valeurs, ordre = {k: v(lire) for k, v in contexte.items()}, sql(lire)
                for k, v in valeurs.items():
                    cur.execute("SELECT set_config(%s, %s, true)", (f"app.{k}", str(v)))
                cur.execute(f'SET LOCAL ROLE "{self.compte(role)}"')
                cur.execute(ordre)
                return None, "", _atteintes(cur, ordre)
            except self.base._erreurs as exc:
                return exc.pgcode or "?", str(exc).strip(), 0
            finally:
                if not self.base.cx.closed:
                    cur.execute("ROLLBACK")

    def fermer(self) -> None:
        """Une connexion neuve : celle de l'essai a pu tomber, et ces rôles vivent hors de la base jetable."""
        import psycopg2
        if not self.base.cx.closed:
            self.base.cx.rollback()
        cx = psycopg2.connect(**self.base.acces)
        try:
            cx.autocommit = True
            with cx.cursor() as cur:
                for r in self.roles:
                    for nom in (self.compte(r), r):
                        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (nom,))
                        if cur.fetchone():
                            cur.execute(f'DROP OWNED BY "{nom}"')
                            cur.execute(f'DROP ROLE "{nom}"')
        finally:
            cx.close()


class _ActeurMysql(_Acteur):
    REFUS = (1142, 1143)            # table, colonne

    def balayer(self) -> None:
        """MySQL date lui-même ses comptes, donc aussi ceux d'avant les noms datés."""
        for nom, in self.base._lignes(f"SELECT User FROM mysql.user WHERE User LIKE 'sddm%' AND password_last_changed < NOW() - INTERVAL {ANCIEN} SECOND "
                                      "AND User NOT IN (SELECT USER FROM information_schema.PROCESSLIST)"):
            if ESSAI.fullmatch(nom):
                try:
                    self._racine(f"DROP USER IF EXISTS '{nom}'@'%'")
                except self.base._erreur:       # un autre essai balaie en même temps : au prochain
                    pass

    def ouvrir(self) -> None:
        """MySQL ne sait pas prendre l'identité d'un autre : des comptes d'essai, au mot de passe tiré au hasard et jamais écrit."""
        import pymysql
        self.cx, racine = {}, self.base._cnx
        self.prep = None
        for r in self.roles:
            u, mdp = self.compte(r), secrets.token_urlsafe(24)
            self._racine(f"CREATE USER '{u}'@'%' IDENTIFIED BY '{mdp}'", f"GRANT '{r}' TO '{u}'@'%'", f"SET DEFAULT ROLE ALL TO '{u}'@'%'")
            base = racine.db.decode() if isinstance(racine.db, bytes) else racine.db
            self.cx[r] = pymysql.connect(host=racine.host, port=racine.port, user=u, password=mdp, database=base, charset="utf8mb4", autocommit=True,
                                         client_flag=pymysql.constants.CLIENT.FOUND_ROWS, connect_timeout=5, read_timeout=60)

    def _racine(self, *ordres: str) -> None:
        with self.base._cnx.cursor() as cur:
            for x in ordres:
                cur.execute(x)

    def _vider(self) -> None:
        """TRUNCATE ne déclenche aucun trigger : un verrou refuserait DELETE."""
        self._racine("SET FOREIGN_KEY_CHECKS = 0", *(f"TRUNCATE TABLE `{t['nom']}`" for t in self.mpd["tables"]), "SET FOREIGN_KEY_CHECKS = 1")

    def essayer(self, prep, role, contexte, sql):
        def lire(q: str):
            with self.base._cnx.cursor() as cur:
                cur.execute(f"SELECT {q}")
                return cur.fetchone()[0]
        erreur = self.base._erreur
        cx = self.cx[role]
        try:
            if prep != self.prep:       # une autre session ne voit que des lignes validées
                self._vider()
                self.prep = None
                self._racine(*prep)
                self.prep = prep
            ordre = sql(lire)
            cx.begin()
            with cx.cursor() as cur:
                cur.execute(ordre)
                return None, "", _atteintes(cur, ordre)
        except erreur as exc:
            return exc.args[0], str(exc.args[-1]), 0
        finally:
            cx.rollback()

    def fermer(self) -> None:
        for cx in getattr(self, "cx", {}).values():
            if cx.open:
                cx.close()
        if not self.base._cnx.open:     # tombée pendant l'essai : ces rôles vivent hors de la base jetable
            self.base._cnx.connect()
        self._racine("SET FOREIGN_KEY_CHECKS = 1", *(f"DROP USER IF EXISTS '{self.compte(r)}'@'%'" for r in self.roles),
                     *(f"DROP ROLE IF EXISTS '{r}'" for r in self.roles))
        if hasattr(self, "prep"):
            self._vider()


ACTEURS = {"sqlserver": _ActeurSqlserver, "postgresql": _ActeurPostgresql, "mysql": _ActeurMysql}
