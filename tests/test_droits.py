"""Rôles, droits et filtre des lignes : contrôlés, écrits à part du schéma, et essayés sous l'identité de chaque rôle."""
import copy
import json
import re
import secrets
import time

import pytest

from moteur import commun, controles, dialectes, dossier, droits, droits_sql, generation, mld
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import DECISIONS, METIER, REGLES, TECHNIQUE, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd  # noqa: F401

TOUT = ["lire", "ajouter", "modifier", "supprimer"]
SOCIETE = {"colonne": "societe", "egale": {"contexte": "societe"}}
TECHNIQUES = {"societe": {"tables": "toutes"}, "modification": {"tables": ["ENT-003"]}}
# Exemple de la bibliothèque : l'administrateur voit tout, l'agence ne voit que les siens, le magasinier corrige une seule donnée.
ROLES = [
    {"role": "administrateur", "description": "Gère tout", "sources": ["RG-001"], "tables": [
        {"table": t, "actions": TOUT} for t in ("ENT-001", "ENT-002", "ENT-003", "ENT-004", "ENT-005", "REL-003")]},
    {"role": "agence", "description": "Ses lignes seulement", "sources": ["RG-001"], "tables": [
        {"table": "ENT-001", "actions": TOUT, "lignes": SOCIETE}, {"table": "ENT-002", "actions": TOUT, "lignes": SOCIETE},
        {"table": "REL-003", "actions": TOUT}, {"table": "ENT-003", "actions": ["lire"]},
        {"table": "ENT-003", "actions": ["ajouter"], "lignes": SOCIETE}]},
    {"role": "magasinier", "description": "Corrige un livre", "sources": ["Q-001"], "tables": [
        {"table": "ENT-003", "actions": ["lire", "modifier"], "colonnes": ["ATT-023"]}]}]


def poser(d, roles=None, **decisions):
    decisions = {"colonnes_techniques": TECHNIQUES, **decisions}
    dec = {**lire("decisions"), **decisions, "droits": copy.deepcopy(roles or ROLES)}
    mpd = schema_neutre(**decisions)
    return mpd, *droits.preparer(d, mpd, dec, "essai")


def cherche(liste, *mots):
    return any(all(m in x for m in mots) for x in liste)


# --- contrôle de la décision -------------------------------------------------------------
def defauts(change=lambda r: None, moteur="postgresql", connus=("RG-001", "Q-001")):
    roles = copy.deepcopy(ROLES)
    change(roles)
    dec = {**lire("decisions"), "colonnes_techniques": TECHNIQUES, "droits": roles, "moteur": {"nom": moteur, "saisi": None, "version": None}}
    assert controles.schema("decisions", dec) == []
    return droits.defauts(dec, schema_neutre(colonnes_techniques=TECHNIQUES)["tables"], set(connus))


def test_decision_juste():
    assert defauts() == []


@pytest.mark.parametrize("change, mots", [
    (lambda r: r[2]["tables"][0].update(table="ENT-099"), ("ENT-099", "ne donne pas de table")),
    (lambda r: r[2]["tables"][0].update(colonnes=["ATT-001"]), ("ATT-001", "n'est pas une colonne")),
    (lambda r: r[2]["tables"][0].update(actions=["lire"]), ("`colonnes`", "modifier")),
    (lambda r: r[2]["tables"][0].update(actions=["modifier"]), ("sans « lire »",)),
    (lambda r: r[2].update(tables=[]), ("magasinier", "aucun droit")),
    (lambda r: r[2].update(role="Agence"), ("écrit deux fois",)),
    (lambda r: r[2].update(role="public"), ("public", "réservé")),
    (lambda r: r[2].update(role="pg_lecteur"), ("pg_lecteur", "réservé")),
    (lambda r: r[2].update(role="group"), ("group", "réservé")),
    (lambda r: r[2].update(sources=["RG-099"]), ("source inconnue RG-099",)),
    (lambda r: r[1]["tables"].append({"table": "ENT-001", "actions": ["lire"]}), ("décidé deux fois",)),
    (lambda r: r[1]["tables"][0].update(lignes={"colonne": "ATT-020", "egale": "utilisateur"}), ("ATT-020", "n'est pas une colonne")),
    (lambda r: r[2]["tables"][0].update(lignes={"colonne": "ATT-023", "egale": "utilisateur"}), ("ne se compare pas",)),
    (lambda r: r[1]["tables"].__setitem__(0, {"table": "ENT-001", "actions": ["lire"], "lignes": SOCIETE}) or r[1]["tables"].append(
        {"table": "ENT-001", "actions": ["modifier"]}), ("même condition",)),
])
def test_decision_fausse(change, mots):
    assert cherche(defauts(change), *mots), defauts(change)


@pytest.mark.parametrize("change, decisions", [
    (lambda r: r[1].update(role="agence\n"), {}),
    (lambda r: r[1]["tables"][0].update(lignes={"colonne": "societe", "egale": {"contexte": "societe\n"}}), {}), (lambda r: None, {"schema": "biblio\n"})],
    ids=["role", "contexte", "schema"])
def test_saut_de_ligne_final_refuse(change, decisions):
    """`$` laisse passer un saut de ligne final : le reste de l'en-tête du script serait exécuté."""
    roles = copy.deepcopy(ROLES)
    change(roles)
    dec = {**lire("decisions"), "colonnes_techniques": TECHNIQUES, "droits": roles, "moteur": {"nom": "postgresql", "saisi": None, "version": None}, **decisions}
    assert controles.schema("decisions", dec)
    if not decisions:
        assert cherche(droits.defauts(dec, schema_neutre(colonnes_techniques=TECHNIQUES)["tables"], {"RG-001", "Q-001"}), "invalide"), "même sans le schéma"


def test_moteur_sans_traducteur():
    assert cherche(defauts(moteur="mongodb"), "aucun traducteur")


def test_oracle_une_seule_valeur_de_session():
    def change(r):
        r[1]["tables"][1]["lignes"] = {"colonne": "societe", "egale": {"contexte": "agence"}}
    assert defauts(change) == [] and cherche(defauts(change, "oracle"), "une seule valeur de session")


@pytest.mark.parametrize("enonce, vu", [
    ("Seul le magasinier peut corriger un stock", True), ("Les agents n'ont pas accès aux salaires", True),
    ("La suppression d'un client est réservée au responsable", True), ("Un vendeur ne voit que ses clients", True),
    ("Seul un livre disponible peut être prêté", False), ("Un livre réservé reste une semaine", False),
    ("Les valeurs autorisées sont A et B", False), ("Un auteur écrit des livres", False)])
def test_regle_de_droits_non_reprise(p, enonce, vu):
    regle = {**REGLES["regles"][0], "enonce": enonce}
    ecrire(p, "regles", {"regles": [regle]}), ecrire(p, "decisions", DECISIONS)
    assert cherche(droits.regles_oubliees(p), "RG-001") == vu
    ecrire(p, "decisions", {**DECISIONS, "droits": [{**ROLES[2], "sources": ["RG-001"]}]})
    assert droits.regles_oubliees(p) == [], "citée par un rôle, elle est reprise"


# --- écriture ------------------------------------------------------------------------------
def test_script_deterministe_sans_compte_ni_mot_de_passe(d):
    _, _, script, bilan = poser(d)
    assert script == poser(d)[2]
    ordres = "\n".join(x for x in script.split("\n") if not x.lstrip().startswith("--")).upper()
    assert "CREATE ROLE" in ordres and "GRANT" in ordres
    assert not any(x in ordres for x in ("CREATE USER", "CREATE LOGIN", "PASSWORD", "IDENTIFIED", "ALTER ROLE"))
    assert cherche(bilan["a_savoir"], "après chaque évolution")


def test_aucun_texte_ne_sort_de_l_en_tete(d):
    """Même si le contrôle laissait passer un nom, il resterait dans son commentaire."""
    mpd, r, _, _ = poser(d)
    r[1].update(nom="x\n; DROP TABLE recu; --", description="lit\u2028DROP TABLE recu;\rDROP TABLE recu;", sources=["RG-001\nDROP TABLE recu;"])
    entete = droits_sql.script(d, mpd, r, "essai", ["a\nDROP TABLE recu;"]).split("SET " + {
        "sqlserver": "XACT_ABORT", "postgresql": "client_encoding", "mysql": "NAMES", "oracle": "SQLBLANKLINES"}[d.NOM])[0]
    assert "DROP TABLE recu" in entete
    assert all(x.startswith("--") for x in re.split(r"[\r\n\u2028]", entete) if "DROP TABLE" in x)


def lignes_decidees(moteur, roles):
    mpd = schema_neutre(colonnes_techniques=TECHNIQUES)
    return droits.a_savoir(mpd, droits.resoudre(roles, mpd["tables"], moteur)[0], moteur)


def test_lien_vers_une_ligne_invisible_dit():
    """La clé étrangère atteint l'adhérent d'une autre société : aucune base ne le refuse."""
    assert cherche(lignes_decidees("postgresql", ROLES[1:2]), "agence peut lier", "pret vers adherent", "contenir vers pret")
    assert not cherche(lignes_decidees("postgresql", [ROLES[0], ROLES[2]]), "peut lier"), "tout lu, ou aucun lien écrit"
    aveugle = [{**ROLES[2], "tables": [{"table": "ENT-002", "actions": ["ajouter"]}]}]
    assert cherche(lignes_decidees("mysql", aveugle), "magasinier peut lier", "pret vers adherent")
    assert not cherche(lignes_decidees("mysql", ROLES[1:2]), "pret vers adherent"), "MySQL laisse lire toutes les lignes"
    par_lien = [{**ROLES[2], "tables": [{"table": "ENT-002", "actions": ["lire", "modifier"], "colonnes": ["REL-002"]}]}]
    assert cherche(lignes_decidees("postgresql", par_lien), "pret vers adherent")


@pytest.mark.parametrize("nom, mot", [("sqlserver", "est refusée en entier"), ("postgresql", "l'ignore sans rien dire"), ("oracle", "l'ignore sans rien dire")])
def test_difference_entre_bases_dite(nom, mot):
    assert cherche(lignes_decidees(nom, LIRE_TOUT), "controleur lit toutes les lignes de adherent", "modifier ou supprimer", mot)


def test_valeur_de_session_par_transaction_sur_postgresql():
    from moteur.dialectes import postgresql
    _, _, script, bilan = poser(postgresql)
    assert "set_config('app.societe', <valeur>, true)" in script and "<valeur>, false)" not in script
    assert cherche(bilan["a_savoir"], "au début de chaque transaction") and not cherche(bilan["a_savoir"], "à chaque connexion prise")


def test_mysql_dit_ce_que_son_script_ne_garantit_pas():
    from moteur.dialectes import mysql
    _, _, script, _ = poser(mysql)
    assert "sans --force" in script and "SHOW GRANTS FOR" in script and "si ces rôles viennent bien de ce script" in script
    assert "non garanti par MySQL" in droits.resume(ROLES, moteur="mysql")[1][1] and "MySQL" not in droits.resume(ROLES, moteur="oracle")[1][1]
    assert "sauf le choix des lignes" in droits.refuse(ROLES, "mysql")
    assert droits.refuse(ROLES, "postgresql") == droits.refuse(ROLES[2:], "mysql") == "tout le reste est refusé"


def test_mysql_laisse_les_lignes_a_l_application():
    from moteur.dialectes import mysql
    _, roles, script, bilan = poser(mysql)
    assert len(bilan["application"]) == 3 and cherche(bilan["application"], "agence sur adherent", "societe")
    assert "NON GARANTI PAR LA BASE" in script and "agence sur adherent" in script
    assert not any(x["lignes"] for r in roles for a in r["acces"].values() for x in a.values())


def test_oracle_filtre_et_dit_ce_qu_il_exige():
    from moteur.dialectes import oracle
    _, _, script, bilan = poser(oracle)
    assert "DBMS_RLS.ADD_POLICY" in script and "update_check => TRUE" in script and "jamais essayé" in script
    assert cherche(bilan["a_savoir"], "EXECUTE sur DBMS_RLS")
    ordres = oracle.decouper(script)
    assert sum(x.startswith("CREATE ROLE") for x in ordres) == 3
    assert max(i for i, x in enumerate(ordres) if "ADD_POLICY" in x) < min(i for i, x in enumerate(ordres) if x.startswith("GRANT")), (
        "arrêté en route, il ne laisse pas un rôle qui lit tout")
    assert "CREATE PROCEDURE" in script and "AUTHID CURRENT_USER" in script and script.startswith("SET DEFINE OFF\n--"), "« & » se lit même en commentaire"
    f = next(x for x in ordres if x.startswith("CREATE OR REPLACE FUNCTION"))
    assert "''SESSION_USER'') <> '" in f and f.index("''SESSION_USER''") < f.index("AND (SYS_CONTEXT"), "le propriétaire reçoit les rôles qu'il crée"
    assert sum("ADD_POLICY" in x for x in ordres) == 12 == sum(x.startswith("CREATE OR REPLACE FUNCTION") for x in ordres), "trois tables, quatre actions"


def test_oracle_sans_filtre():
    """Les politiques d'une décision précédente sont retirées, et rien n'est présenté comme essayé."""
    from moteur.dialectes import oracle
    _, _, script, bilan = poser(oracle, ROLES[2:])
    assert "ADD_POLICY" not in script and "EXECUTE IMMEDIATE 'BEGIN DBMS_RLS.DROP_POLICY" in script
    assert cherche(bilan["a_savoir"], "rien de ce script n'a été essayé")


def test_noms_par_projet_et_assez_courts(d):
    """Un nom coupé par la base en rendrait deux identiques."""
    if d.NOM == "mysql":
        return
    mpd, r, _, _ = poser(d)
    r[1]["nom"] = "r" * 30
    noms = [set(re.findall(r"sddm_droits_\w+", droits_sql.script(d, mpd, r, x, []), re.I)) for x in ("projet-a", "projet-b")]
    assert noms[0] and not noms[0] & noms[1]
    assert max(map(len, noms[0])) <= {"postgresql": 63, "oracle": 30, "sqlserver": 128}[d.NOM]


# --- sur une vraie base ----------------------------------------------------------------------
MIENS = []


@pytest.fixture(autouse=True)
def _marques(monkeypatch):
    """Les rôles vivent sur le serveur, partagé : une autre exécution en même temps y pose les siens."""
    vrai = secrets.token_hex
    monkeypatch.setattr(droits_sql.secrets, "token_hex", lambda *a: MIENS.append(vrai(*a)) or MIENS[-1])


def roles_d_essai(base):
    """Les rôles d'essai de cette exécution encore présents."""
    assert MIENS, "aucun essai n'a tiré de nom"
    return {x for x in roles_du_serveur(base) if any(f"sddm_e_{m}" in x for m in MIENS)}


def roles_du_serveur(base):
    if hasattr(base, "acces"):
        with base.cx.cursor() as cur:
            cur.execute("SELECT rolname FROM pg_roles WHERE rolname LIKE 'sddm%'")
            return {x for x, in cur.fetchall()}
    return {x for x, in base._lignes("SELECT User FROM mysql.user WHERE User LIKE 'sddm%'")} if hasattr(base, "_cnx") else set()


IDENTITE = [ROLES[0], {"role": "adherent_connecte", "description": "Sa fiche", "sources": ["RG-001"], "tables": [
    {"table": "ENT-001", "actions": ["lire", "modifier"], "lignes": {"colonne": "ATT-002", "egale": "utilisateur"}}]}]
LIRE_TOUT = [ROLES[0], {"role": "controleur", "description": "Lit tout, ne change que les siens", "sources": ["RG-001"], "tables": [
    {"table": "ENT-001", "actions": ["lire"]}, {"table": "ENT-001", "actions": ["modifier", "supprimer"], "lignes": SOCIETE}]}]
PAR_LIEN = [ROLES[0], {"role": "guichet", "description": "Les prêts d'un adhérent", "sources": ["RG-001"], "tables": [
    {"table": "ENT-002", "actions": TOUT, "lignes": {"colonne": "REL-002", "egale": {"contexte": "adherent"}}}]}]


@pytest.mark.parametrize("roles, decisions", [
    (ROLES, {}), (IDENTITE, {}), (LIRE_TOUT, {}), (PAR_LIEN, {}), (PAR_LIEN, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}),
    (ROLES, {"nommage": "PascalCase", "classement": "insensible_casse"})], ids=["societe", "identite", "lire-tout", "lien", "lien-uuid", "pascal"])
def test_chaque_droit_est_prouve(d, base, roles, decisions):
    mpd, r, _, bilan = poser(d, roles, **decisions)
    assert base.executer(d.generer(mpd)) == []
    assert droits.essayer(base, d, mpd, r, bilan) == []
    assert bilan["verdict"] == "teste" and bilan["non_prouves"] == [] and bilan["essais"] >= 4 * len(roles) * len(mpd["tables"])
    assert not roles_d_essai(base), "aucun rôle d'essai ne reste"


@pytest.mark.parametrize("nom", ["sqlserver", "postgresql"])
def test_dans_un_schema_a_part(nom):
    from moteur import dialectes
    d = dialectes.charger(nom)
    mpd, r, _, bilan = poser(d, schema="biblio")
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        assert droits.essayer(b, d, mpd, r, bilan) == [] and bilan["non_prouves"] == []


def alterer(monkeypatch, d, change):
    vrai = droits_sql.ECRITURES[d.NOM]
    monkeypatch.setitem(droits_sql.ECRITURES, d.NOM, lambda *a: change(vrai(*a)))


def essai_altere(monkeypatch, d, base, change):
    mpd, r, script, bilan = poser(d)
    assert change(script) != script, "l'altération doit porter"
    assert base.executer(d.generer(mpd)) == []
    alterer(monkeypatch, d, change)
    pb = droits.essayer(base, d, mpd, r, bilan)
    assert not roles_d_essai(base), "supprimés même après un échec"
    assert bilan["verdict"] == "echec"
    return pb


def test_droit_de_trop_vu(d, base, monkeypatch):
    trop = essai_altere(monkeypatch, d, base, lambda s: s.replace("GRANT SELECT, UPDATE (", "GRANT SELECT, DELETE, UPDATE ("))
    assert cherche(trop, "magasinier : supprimer dans livre", "devait être refusé")


def test_droit_manquant_vu(d, base, monkeypatch):
    pb = essai_altere(monkeypatch, d, base, lambda s: s.replace("GRANT SELECT, INSERT, UPDATE, DELETE", "GRANT SELECT, INSERT, UPDATE"))
    assert cherche(pb, "administrateur : supprimer dans livre", "devait passer")


def test_colonne_en_trop_vue(d, base, monkeypatch):
    pb = essai_altere(monkeypatch, d, base, lambda s: re.sub(r"UPDATE \([^)]*\)", "UPDATE", s))
    assert cherche(pb, "magasinier : modifier livre.", "devait être refusé")


FAIBLES = [
    ("postgresql", r"ENABLE (ROW LEVEL SECURITY), FORCE ROW LEVEL SECURITY", r"DISABLE \1", "lire dans adherent"),
    ("postgresql", r"(FOR INSERT TO \S+_1\"\n    WITH CHECK) \(.*\);", r"\1 (true);", "ajouter dans adherent une ligne d'autrui"),
    ("postgresql", r"(FOR UPDATE TO \S+_1\"\n    USING .*) WITH CHECK \(.*\);", r"\1 WITH CHECK (true);", "modifier dans adherent pour donner sa ligne à autrui"),
    ("sqlserver", r"    ADD FILTER PREDICATE \S+adherent_lire.*\n", "", "lire dans adherent"),
    ("sqlserver", r"    ADD BLOCK PREDICATE \S+adherent_ajouter.*\n", "", "ajouter dans adherent une ligne d'autrui"),
    ("sqlserver", r"    ADD BLOCK PREDICATE \S+adherent_modifier.* AFTER UPDATE,\n", "", "modifier dans adherent pour donner sa ligne à autrui")]


@pytest.mark.parametrize("nom, motif, par, vu", FAIBLES, ids=[f"{x[0]}-{i}" for i, x in enumerate(FAIBLES)])
def test_filtre_affaibli_vu(nom, motif, par, vu, monkeypatch):
    d = dialectes.charger(nom)
    mpd, r, _, bilan = poser(d)
    vrai = droits_sql.ECRITURES[nom]

    def faible(*a):
        s = re.sub(motif, par, vrai(*a))
        assert s != vrai(*a), "l'altération doit porter"
        return s
    monkeypatch.setitem(droits_sql.ECRITURES, nom, faible)
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        assert cherche(droits.essayer(b, d, mpd, r, bilan), f"agence : {vu}")


@pytest.mark.parametrize("nom, motif, par", [
    ("postgresql", r"(FOR DELETE TO \S+_1\"\n    USING) \(.*\);", r"\1 (true);"), ("sqlserver", r",\n    ADD BLOCK PREDICATE \S+adherent_supprimer.*BEFORE DELETE", "")])
def test_ligne_d_autrui_lue_mais_pas_supprimee(nom, motif, par, monkeypatch):
    d = dialectes.charger(nom)
    mpd, r, script, bilan = poser(d, LIRE_TOUT)
    faible = lambda s: re.sub(motif, par, s)  # noqa: E731
    monkeypatch.setitem(droits_sql.ECRITURES, nom, lambda *a, vrai=droits_sql.ECRITURES[nom]: faible(vrai(*a)))
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        assert cherche(droits.essayer(b, d, mpd, r, bilan), "controleur : supprimer dans adherent une ligne d'autrui")


@pytest.fixture
def roles_uniques(base):
    """Rôles d'un script livré tel quel : supprimés du serveur dans tous les cas."""
    noms = [f"sddm_t_{secrets.token_hex(4)}_{i}" for i in range(4)]
    yield noms
    if hasattr(base, "_cnx"):
        for n in noms:
            with base._cnx.cursor() as cur:
                cur.execute(f"DROP ROLE IF EXISTS '{n}'")
    elif hasattr(base, "acces"):
        with base.cx.cursor() as cur:
            cur.execute("ROLLBACK"), cur.execute("RESET ROLE")
            presents = roles_du_serveur(base)
            for n in noms:
                if n in presents:
                    cur.execute(f'DROP OWNED BY "{n}" CASCADE'), cur.execute(f'DROP ROLE "{n}"')


def rebaptiser(roles, noms):
    return [{**r, "nom": n} for r, n in zip(roles, noms)]


def lire_droits(d, base):
    """Droits réellement posés, vus du catalogue."""
    if d.NOM == "sqlserver":
        q = "SELECT USER_NAME(grantee_principal_id), OBJECT_NAME(major_id), minor_id, permission_name FROM sys.database_permissions WHERE class = 1 AND major_id > 0"
    else:
        q = ("SELECT grantee, table_name, column_name, privilege_type FROM information_schema.column_privileges WHERE grantee LIKE 'sddm%' UNION ALL "
             "SELECT grantee, table_name, '', privilege_type FROM information_schema.table_privileges WHERE grantee LIKE 'sddm%'")
    lignes, e = base.interroger([], q)
    assert e is None, e
    return {tuple(map(str, x)) for x in lignes}


def test_relance(d, base, roles_uniques):
    """SQL Server et PostgreSQL : l'état final est celui de la dernière décision. MySQL : arrêt dès la première instruction."""
    mpd, r, _, _ = poser(d)
    r = rebaptiser(r, roles_uniques)
    assert base.executer(d.generer(mpd)) == []
    assert base.executer(droits_sql.script(d, mpd, r, "essai", [])) == []
    if d.NOM == "mysql":
        assert "1396" in base.executer(droits_sql.script(d, mpd, r, "essai", []))[0]
        return
    premier = lire_droits(d, base)
    assert premier and base.executer(droits_sql.script(d, mpd, r, "essai", [])) == [] and lire_droits(d, base) == premier
    # Le magasinier perd son droit de modifier, et plus aucune ligne n'est filtrée.
    moins = [{**r[2], "acces": {"livre": {"lire": {"colonnes": None, "lignes": None}}}}]
    assert base.executer(droits_sql.script(d, mpd, moins, "essai", [])) == []
    apres = lire_droits(d, base)
    assert {x[0] for x in apres} == {roles_uniques[2]} and {x[3] for x in apres} == {"SELECT"}
    q = "SELECT COUNT(*) FROM sys.security_policies" if d.NOM == "sqlserver" else "SELECT COUNT(*) FROM pg_class WHERE relrowsecurity OR relforcerowsecurity"
    assert base.interroger([], q)[0][0][0] == 0


def test_role_venu_d_ailleurs_arrete_tout(d, base, roles_uniques):
    mpd, r, _, _ = poser(d)
    r = rebaptiser(r, roles_uniques)
    assert base.executer(d.generer(mpd)) == []
    assert base.executer(f"CREATE ROLE {d.citer(roles_uniques[2])};") == []
    e = base.executer(droits_sql.script(d, mpd, r, "essai", []))
    assert e and ("1396" in e[0] if d.NOM == "mysql" else "existe déjà" in e[0]), e
    if d.NOM != "mysql":
        assert lire_droits(d, base) == set(), "rien n'a été changé"
    else:
        assert not roles_du_serveur(base) & {roles_uniques[0], roles_uniques[1]}


def etat_du_filtre(d, base):
    q = ("SELECT p.name, OBJECT_NAME(x.target_object_id), x.operation_desc FROM sys.security_policies p JOIN sys.security_predicates x ON x.object_id = p.object_id "
         "WHERE p.is_enabled = 1" if d.NOM == "sqlserver" else "SELECT p.tablename, p.policyname, c.relforcerowsecurity FROM pg_policies p JOIN pg_class c ON c.relname = p.tablename "
         "AND c.relrowsecurity")
    lignes, e = base.interroger([], q)
    assert e is None, e
    return {tuple(map(str, x)) for x in lignes}


@pytest.mark.parametrize("d", ["sqlserver", "postgresql"], indirect=True)
def test_un_autre_projet_garde_son_filtre(d, base, roles_uniques):
    mpd, r, _, _ = poser(d)
    assert base.executer(d.generer(mpd)) == [] and base.executer(droits_sql.script(d, mpd, rebaptiser(r, roles_uniques), "projet-a", [])) == []
    avant = etat_du_filtre(d, base)
    autre = {**mpd["tables"][0], "nom": "facture", "cles_etrangeres": []}
    assert avant and base.executer(f"CREATE TABLE {d.citer('facture')} (id int PRIMARY KEY, societe varchar(9));") == []
    b = [{**r[2], "nom": roles_uniques[3], "acces": {"facture": {"lire": {"colonnes": None, "lignes": None}}}}]
    assert base.executer(droits_sql.script(d, {"tables": [autre]}, b, "projet-b", [])) == []
    assert etat_du_filtre(d, base) == avant, "aucun filtre en B : celui de A reste"


@pytest.mark.parametrize("d", ["postgresql"], indirect=True)
def test_postgresql_la_politique_d_autrui_garde_son_filtre(d, base, roles_uniques):
    mpd, r, _, _ = poser(d)
    r = rebaptiser(r, roles_uniques)
    assert base.executer(d.generer(mpd)) == [] and base.executer(droits_sql.script(d, mpd, r, "essai", [])) == []
    tables = {t for t, _, _ in etat_du_filtre(d, base)}
    assert "livre" in tables and len(tables) > 1
    assert base.executer("CREATE POLICY a_la_main ON livre USING (true);") == []
    moins = [{**r[2], "acces": {"livre": {"lire": {"colonnes": None, "lignes": None}}}}]
    assert base.executer(droits_sql.script(d, mpd, moins, "essai", [])) == []
    assert etat_du_filtre(d, base) == {("livre", "a_la_main", "True")}, "les autres tables sont libérées"


def test_colonne_trop_courte_pour_le_compte_d_essai_dit_pourquoi():
    d = dialectes.charger("postgresql")
    mpd, r, _, _ = poser(d)
    adherent = next(t for t in mpd["tables"] if t["nom"] == "adherent")
    with pytest.raises(droits.preuves.Impossible, match=r"adherent.numero \(20 caractères\) ne peut pas contenir le nom du compte d'essai \(29\)"):
        droits._Essai(d, mpd, r, None)._scene(adherent, {"colonne": "numero", "contexte": None}, "x" * 29)


@pytest.mark.parametrize("d", ["postgresql"], indirect=True)
def test_postgresql_arrets_sans_rien_changer(d, base, roles_uniques):
    mpd, r, _, _ = poser(d)
    r = rebaptiser(r, roles_uniques)
    assert base.executer(d.generer(mpd)) == []
    assert base.executer("GRANT CREATE ON SCHEMA public TO PUBLIC;") == [], "comme jusqu'à PostgreSQL 14"
    e = base.executer(droits_sql.script(d, mpd, r, "essai", []))
    assert "tout le monde peut créer" in e[0] and "REVOKE CREATE ON SCHEMA public FROM PUBLIC" in e[0], e
    assert not roles_du_serveur(base) & set(roles_uniques) and base.interroger([], "SELECT has_schema_privilege('public', 'public', 'CREATE')")[0] == [(True,)]
    assert base.executer("REVOKE CREATE ON SCHEMA public FROM PUBLIC;") == [] and base.executer(droits_sql.script(d, mpd, r, "essai", [])) == []
    avant = etat_du_filtre(d, base)
    # Projet renommé, rôles aussi : les anciennes politiques s'ajouteraient aux nouvelles.
    e = base.executer(droits_sql.script(d, mpd, [{**r[2], "nom": roles_uniques[3]}], "renomme", []))
    assert "d'un autre projet" in e[0] and roles_uniques[3] not in roles_du_serveur(base) and etat_du_filtre(d, base) == avant


@pytest.mark.parametrize("d", ["postgresql"], indirect=True)
def test_un_role_n_attache_pas_un_trigger_du_schema(d, base, roles_uniques):
    """La fonction agit en propriétaire : attachée à une table du rôle, elle lui dirait l'état d'une ligne invisible."""
    mpd, r, _, _ = poser(d)
    assert base.executer(d.generer(mpd)) == [] and base.executer(droits_sql.script(d, mpd, rebaptiser(r, roles_uniques), "essai", [])) == []
    with base.cx.cursor() as cur:
        cur.execute("SELECT tgfoid::regprocedure::text FROM pg_trigger WHERE NOT tgisinternal LIMIT 1")
        f = cur.fetchone()[0]
        cur.execute(f'SET ROLE "{roles_uniques[1]}"'), cur.execute("CREATE TEMP TABLE sddm_t (id int)")
        with pytest.raises(base._erreurs) as e:
            cur.execute(f"CREATE TRIGGER x AFTER INSERT ON sddm_t FOR EACH ROW EXECUTE FUNCTION {f}")
        assert e.value.pgcode == "42501"


@pytest.mark.parametrize("d", ["sqlserver", "postgresql"], indirect=True)
def test_migrer_une_colonne_filtree(d, base, roles_uniques):
    """La consigne de l'en-tête suffit, et le script se relance ensuite."""
    mpd, r, _, _ = poser(d)
    script = droits_sql.script(d, mpd, rebaptiser(r, roles_uniques), "essai", [])
    assert base.executer(d.generer(mpd)) == [] and base.executer(script) == []
    avant = etat_du_filtre(d, base)
    migrer = {"sqlserver": "ALTER TABLE [dbo].[adherent] ALTER COLUMN [societe] nvarchar(60) NULL;",
              "postgresql": 'ALTER TABLE "adherent" ALTER COLUMN "societe" TYPE varchar(60);'}[d.NOM]
    assert base.executer(migrer), "refusé tant que le filtre est là"
    if d.NOM == "sqlserver":
        assert base.executer(re.search(r"DROP SECURITY POLICY \S+;", script.split("SET XACT_ABORT")[0])[0]) == []
    else:
        prefixe = re.search(r"supprime d'abord les politiques (\w+)…", script)[1]
        assert base.executer("\n".join(f'DROP POLICY "{p}" ON "{t}";' for t, p, _ in avant if t == "adherent" and p.startswith(prefixe))) == []
    assert base.executer(migrer) == [] and base.executer(script) == [] and etat_du_filtre(d, base) == avant


@pytest.mark.parametrize("d", ["postgresql", "mysql"], indirect=True)
def test_restes_d_un_essai_interrompu(d, base):
    """Plus d'une heure : balayés. Un essai en cours, ou un nom qui n'est pas le nôtre, reste."""
    vieux, neuf = int(time.time()) - 2 * droits_sql.ANCIEN, int(time.time())
    perdu, en_cours, autre = (f"sddm_e_{secrets.token_hex(5)}_{x:08x}_0" for x in (vieux, neuf, vieux))
    autre = autre.replace("sddm_e_", "sddm_t_")
    noms = [perdu, perdu + "u", en_cours, autre]
    try:
        with d.base_jetable() as orpheline:
            for n in noms:
                assert base.executer(f"CREATE ROLE {d.citer(n)};") == []
            if d.NOM == "postgresql":       # la base de l'essai interrompu est restée, et retient le rôle
                assert orpheline.executer(f'CREATE TABLE t (id int); GRANT SELECT ON t TO "{perdu}";') == []
            else:
                for n in (perdu, perdu + "u", autre):
                    base._lignes(f"UPDATE mysql.user SET password_last_changed = NOW() - INTERVAL 2 HOUR WHERE User = '{n}'")
                base._lignes("FLUSH PRIVILEGES")
            droits_sql.ACTEURS[d.NOM](base, {"tables": []}, []).balayer()
            assert roles_du_serveur(base) & set(noms) == {en_cours, autre}
    finally:
        for n in roles_du_serveur(base) & set(noms):
            base.executer(f"DROP ROLE {d.citer(n)};")


@pytest.mark.parametrize("d", ["postgresql", "mysql"], indirect=True)
def test_un_essai_balaie_et_date_ses_roles(d, base, monkeypatch):
    mpd, r, _, bilan = poser(d, ROLES[2:])
    vus, acteur = [], droits_sql.ACTEURS[d.NOM]
    monkeypatch.setattr(acteur, "balayer", lambda self: vus.extend(self.roles))
    assert base.executer(d.generer(mpd)) == [] and droits.essayer(base, d, mpd, r, bilan) == []
    m = droits_sql.ESSAI.fullmatch(vus[0])
    assert abs(int(m[1], 16) - time.time()) < droits_sql.ANCIEN and len(vus[0] + "9u") <= 32, "32 : nom de compte MySQL"


def avec_maximum():
    mcd = lire("mcd")
    mcd["contraintes"].append({"id": "CTR-900", "type": "maximum", "association": "REL-002", "max": 1, "justifie_par": ["RG-001"]})
    return mld.construire(lire("dictionnaire"), lire("regles"), mcd, {**lire("decisions"), "colonnes_techniques": TECHNIQUES})


@pytest.mark.parametrize("nom", ["sqlserver", "postgresql"])
def test_un_trigger_compte_les_lignes_invisibles(nom):
    """Un adhérent a déjà un prêt, d'une autre société : l'agence ne le voit pas, mais le maximum de 1 doit tenir."""
    d, mpd = dialectes.charger(nom), avec_maximum()
    r, pb = droits.resoudre(ROLES, mpd["tables"], nom)
    assert pb == []
    r = [{**x, "nom": f"sddm_t_{secrets.token_hex(4)}"} for x in r[1:2]]
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        acteur = droits_sql.ACTEURS[nom](b, mpd, [r[0]["nom"]])
        try:
            assert b.executer(droits_sql.script(d, mpd, r, "essai", [])) == []
            acteur.ouvrir()
            s = droits.preuves.Scene(d, mpd)
            a = s.creer("adherent", {}, {"societe": "A"})
            s.creer("pret", {"adherent": a}, {"societe": "B"})
            neuf = s.creer("pret", {"adherent": a}, {"societe": "A"}, enfreint=set())
            ajout = droits._Essai(d, mpd, r, acteur)._insertion(s, neuf)
            autres = droits._Essai._sans(s, neuf)
            seul = [x for x in autres if x != s.trad.inserer("pret1", *s.trad.lignes["pret1"])]
            ctx = {"societe": lambda lire: "A"}
            assert acteur.essayer(seul, r[0]["nom"], ctx, ajout)[0] is None, "sans l'autre prêt, l'ajout passe"
            assert acteur.essayer(autres, r[0]["nom"], ctx, lambda lire: f"SELECT COUNT(*) FROM {d.citer('pret')}")[2] == 0, "l'autre prêt est invisible"
            code, message, _ = acteur.essayer(autres, r[0]["nom"], ctx, ajout)
            assert code is not None and code not in acteur.REFUS and "au plus 1" in message, message
        finally:
            acteur.fermer()


@pytest.mark.parametrize("d", ["postgresql"], indirect=True)
def test_le_proprietaire_est_filtre_mais_pas_ses_triggers(d, base, roles_uniques):
    mpd = avec_maximum()
    r, _ = droits.resoudre(ROLES, mpd["tables"], "postgresql")
    r, chef = rebaptiser(r, roles_uniques), roles_uniques[3]
    with base.cx.cursor() as cur:
        cur.execute(f'CREATE ROLE "{chef}" CREATEROLE'), cur.execute(f'GRANT ALL ON SCHEMA public TO "{chef}"'), cur.execute(f'SET ROLE "{chef}"')
        assert base.executer(d.generer(mpd)) == [] and base.executer(droits_sql.script(d, mpd, r, "essai", [])) == []
        assert base.executer(droits_sql.script(d, mpd, r, "essai", [])) == [], "le propriétaire relance son script"
        cur.execute("RESET ROLE")
        s = droits.preuves.Scene(d, mpd)
        a = s.creer("adherent", {}, {"societe": "A"})
        s.creer("pret", {"adherent": a}, {"societe": "B"})
        for x in s.sql:
            cur.execute(x)
        cur.execute(f'SET ROLE "{chef}"'), cur.execute("SELECT COUNT(*) FROM adherent")
        assert cur.fetchone()[0] == 0, "FORCE : le propriétaire ne voit rien sans rôle"
        cur.execute("RESET ROLE"), cur.execute("SELECT id FROM adherent")
        n = cur.fetchone()[0]
        cur.execute(f'SET ROLE "{roles_uniques[1]}"'), cur.execute("SELECT set_config('app.societe', 'A', false)")
        cur.execute("SELECT COUNT(*) FROM pret")
        assert cur.fetchone()[0] == 0
        cible = s.creer("pret", {"adherent": a}, {"societe": "A"})
        with pytest.raises(base._erreurs, match="au plus 1"):
            cur.execute(droits._Essai(d, mpd, r, None)._insertion(s, cible)(lambda q: n))


# --- dans un projet ----------------------------------------------------------------------------
MAGASINIER = [{"role": "magasinier", "description": "Corrige les pages", "sources": ["RG-001"], "tables": [
    {"table": "ENT-002", "actions": ["lire", "modifier"], "colonnes": ["ATT-003"]}]}]


def monter(p, **decisions):
    cadrer(p), extraire(p, METIER + TECHNIQUE), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "exports": [], **decisions}), approuver(p)


def test_projet_sans_droits_inchange(p):
    monter(p)
    r = generation.generer(p)
    assert r["verdict"] == "teste" and "droits" not in r and not list((p / "sortie").glob("droits.*"))
    assert "## Droits" not in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert set(commun.contenus(p)["mpd"][4]) == {"choix_par_defaut"}, "l'empreinte déjà approuvée reste valable"


def test_projet_avec_droits(p):
    monter(p, droits=MAGASINIER)
    assert controles.decisions(p) == []
    r = generation.generer(p)
    assert r["verdict"] == "teste" and r["droits"]["verdict"] == "teste" and r["droits"]["essais"] == 9, r
    f = p / "sortie" / "droits.sqlserver.sql"
    assert "magasinier" in f.read_text(encoding="utf-8")
    assert "GRANT" not in (p / "sortie" / "schema.sqlserver.sql").read_text(encoding="utf-8")
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert "## Droits" in rapport and "LIVRE : lire, modifier (modifie seulement pages)" in rapport and "9 essais concluants sur 9" in rapport
    montre = "\n".join(dossier.choix_techniques(p))
    assert "magasinier" in montre and "tout le reste est refusé" in montre
    assert "Rôle magasinier" in dossier.texte(p, None)
    assert etape(p) == "valider-mpd"
    approuver(p)
    assert etape(p) == "fin"
    f.write_text(f.read_text(encoding="utf-8") + "GRANT DELETE ON livre TO magasinier;\n", encoding="utf-8")
    assert etape(p) == "valider-mpd", "un fichier de droits modifié à la main n'est plus validé"
    f.unlink()
    assert etape(p) == "valider-mpd"
    generation.generer(p)
    assert etape(p) == "fin", "régénéré à l'identique"
    ecrire(p, "decisions", DECISIONS), generation.generer(p)
    assert not f.exists(), "des droits retirés ne laissent pas leur script"


def test_ce_qui_n_est_pas_prouve_est_dit(p, monkeypatch):
    monter(p, droits=MAGASINIER)
    vrai = droits._Essai._scene

    def scene(self, t, l, compte):
        if t["nom"].lower() == "livre":
            raise droits.preuves.Impossible("aucune ligne possible")
        return vrai(self, t, l, compte)
    monkeypatch.setattr(droits._Essai, "_scene", scene)
    b = generation.generer(p)["droits"]
    n = len(b["non_prouves"])
    assert (b["verdict"], b["raison"], n, b["essais"]) == ("teste", None, 3, 8), "les trois impossibles comptent parmi les essais"
    assert f"{b['essais'] - n} essais concluants sur {b['essais']}" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert droits.reserve(b) == "droits testés, 3 point(s) non prouvé(s)"
    montre = dossier.choix_techniques(p)
    assert cherche(montre, "3 point(s) non prouvé(s)") and cherche(montre, "non prouvé : magasinier", "aucune ligne possible")


def test_mysql_ne_garantit_pas_les_lignes_dit_partout(p, monkeypatch):
    from moteur.dialectes import mysql
    from moteur.dialectes.base import BaseIndisponible

    def absente():
        raise BaseIndisponible("base éteinte")
    monkeypatch.setattr(mysql, "base_jetable", absente)
    role = {**MAGASINIER[0], "tables": [{"table": "ENT-001", "actions": ["lire"], "lignes": {"colonne": "ATT-001", "egale": "utilisateur"}}]}
    monter(p, droits=[role], moteur={"nom": "mysql", "saisi": None, "version": None})
    generation.generer(p)
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    for texte in (rapport, "\n".join(dossier.choix_techniques(p)), dossier.texte(p, None)):
        assert "non garanti par MySQL, à la charge de l'application" in texte
    assert "sauf le choix des lignes" in rapport and "sauf le choix des lignes" in "\n".join(dossier.choix_techniques(p))


def test_droits_non_essayes_disent_pourquoi(p, monkeypatch):
    """Le schéma est en échec avant : les droits ne sont pas joués, et la raison n'est jamais « None »."""
    monter(p, droits=MAGASINIER)
    monkeypatch.setattr(generation, "ecarts", lambda *a: ["table en trop"])
    r = generation.generer(p)
    assert r["verdict"] == "echec" and r["droits"]["verdict"] == "non_teste"
    assert "**Non testé** : le schéma a un problème" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8").split("## Droits")[1]
    assert droits.reserve(r["droits"]).startswith("droits NON TESTÉS : le schéma") and droits.reserve(None) is None


def test_droits_refuses_en_nosql():
    assert "`notes.droits`" in controles._decisions_documents.__globals__["droits"].defauts(
        {"droits": MAGASINIER, "moteur": {"nom": "mongodb", "saisi": None}}, [], set())[0]


def test_projet_non_teste_le_dit(p, monkeypatch):
    from moteur.dialectes import sqlserver
    from moteur.dialectes.base import BaseIndisponible

    def absente():
        raise BaseIndisponible("base éteinte")
    monkeypatch.setattr(sqlserver, "base_jetable", absente)
    monter(p, droits=MAGASINIER)
    r = generation.generer(p)
    assert r["droits"]["verdict"] == "non_teste" and (p / "sortie" / "droits.sqlserver.sql").is_file()
    assert "**Non testé** : base éteinte" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8").split("## Droits")[1]


def test_defaut_bloque_et_oubli_signale(p):
    monter(p, droits=[{**MAGASINIER[0], "role": "public", "sources": ["RG-077"]}])
    pb = controles.decisions(p)
    assert cherche(pb, "public", "réservé") and cherche(pb, "source inconnue RG-077")
    r = copy.deepcopy(commun.charger(p, "regles"))
    r["regles"][0]["enonce"] = "Seul le magasinier peut corriger un stock"
    ecrire(p, "regles", r), ecrire(p, "decisions", DECISIONS)
    assert cherche(controles.avertissements(p), "RG-001", "semble parler de droits")
