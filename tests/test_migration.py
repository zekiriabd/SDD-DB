"""K-01 : ancien schéma + migration = nouveau schéma, et les lignes présentes survivent ou arrêtent le script."""
import copy
import json
import re
import uuid

import pytest

from moteur import catalogue, commun, dialectes, migration, mld, projet as pilote
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts
import client_psql
from test_clients import lancer
from test_dialectes import lire

ENTREES = ("dictionnaire", "regles", "mcd", "decisions")


def schema(*changements, **decisions):
    """Schéma physique de l'exemple, après des changements faits sur le modèle."""
    x = {n: lire(n) for n in ENTREES}
    x["decisions"].update(decisions)
    x["att"] = {a["id"]: a for a in x["dictionnaire"]["donnees"]}
    x["ent"] = {e["id"]: e for e in x["mcd"]["entites"]}
    x["rel"] = {r["id"]: r for r in x["mcd"]["associations"]}
    x["ctr"] = x["mcd"]["contraintes"]
    for f in changements:
        f(x)
    return json.loads(json.dumps(mld.construire(*(x[n] for n in ("dictionnaire", "regles", "mcd", "decisions")))))


def donnee(x, i, nom, entite, **k):
    a = {**copy.deepcopy(x["att"]["ATT-053"]), "id": i, "nom": nom, **k}
    x["dictionnaire"]["donnees"].append(a)
    x["ent"][entite]["attributs"].append(i)


def retirer(x, i):
    x["dictionnaire"]["donnees"] = [a for a in x["dictionnaire"]["donnees"] if a["id"] != i]
    for e in x["mcd"]["entites"] + x["mcd"]["associations"]:
        e["attributs"] = [a for a in e["attributs"] if a != i]


def renommer(x):
    x["att"]["ATT-021"]["nom"], x["att"]["ATT-022"]["nom"] = "intitulé", "tarif"
    x["att"]["ATT-024"]["nom"] = "retenu"                        # portée par deux contrôles et un défaut
    x["att"]["ATT-012"]["nom"] = "état"                          # portée par un index et trois triggers
    x["ent"]["ENT-003"]["nom"], x["ent"]["ENT-004"]["nom"] = "OUVRAGE", "ATTESTATION"
    x["att"]["ATT-021"]["definition"] = "le titre d'usage"


def echanger(x):
    """Deux tables et deux colonnes échangent leurs noms."""
    x["ent"]["ENT-001"]["nom"], x["ent"]["ENT-004"]["nom"] = "REÇU", "ADHÉRENT"
    x["att"]["ATT-023"]["nom"], x["att"]["ATT-024"]["nom"] = "réservé", "total"


def elargir(x):
    x["att"]["ATT-002"]["longueur"], x["att"]["ATT-020"]["longueur"] = 150, 40
    x["att"]["ATT-022"]["precision"] = 14
    x["att"]["ATT-013"]["defaut"] = 5
    x["att"]["ATT-021"]["obligatoire"] = False
    x["ctr"][0]["max"] = 50


def ajouter(x):
    donnee(x, "ATT-060", "langue", "ENT-003", longueur=10, obligatoire=True, defaut="fr")
    donnee(x, "ATT-061", "résumé", "ENT-003", longueur=5000)
    donnee(x, "ATT-062", "rayon", "ENT-003", longueur=20, defaut="A1")
    donnee(x, "ATT-063", "créé le", "ENT-004", type="date_heure", longueur=None, obligatoire=True, defaut={"fonction": "maintenant"})
    x["mcd"]["entites"].append({**copy.deepcopy(x["ent"]["ENT-004"]), "id": "ENT-006", "nom": "AUTEUR", "attributs": []})
    x["ent"]["ENT-006"] = x["mcd"]["entites"][-1]
    donnee(x, "ATT-064", "nom", "ENT-006", obligatoire=True)
    x["mcd"]["associations"].append({**copy.deepcopy(x["rel"]["REL-003"]), "id": "REL-006", "nom": "ÉCRIRE", "attributs": [],
                                     "pattes": [{"entite": "ENT-006", "min": 0, "max": "n"}, {"entite": "ENT-003", "min": 0, "max": "n"}]})


def contraindre(x):
    x["att"]["ATT-003"]["obligatoire"] = True
    x["att"]["ATT-021"]["longueur"] = 60
    x["att"]["ATT-022"]["echelle"] = 1
    x["ctr"].append({"id": "CTR-061", "justifie_par": ["RG-001"], "type": "unique", "attributs": ["ATT-021"]})
    x["ctr"].append({"id": "CTR-062", "justifie_par": ["RG-001"], "type": "intervalle", "attribut": "ATT-023", "min": 0, "max": 1000})


def supprimer(x):
    retirer(x, "ATT-053"), retirer(x, "ATT-033")
    x["mcd"]["associations"] = [r for r in x["mcd"]["associations"] if r["id"] != "REL-001"]


def deplacer(x):
    """1-n devient n-n : le lien quitte la colonne pour une table."""
    x["rel"]["REL-005"]["pattes"][1].update(max="n")
    x["ent"]["ENT-005"]["identifiant"] = {"nature": "metier", "attributs": ["ATT-050"]}


def cascade(x):
    x["decisions"]["suppressions"] = []


def pascal(x):
    x["decisions"]["nommage"] = "PascalCase"


def remplacer(x):
    """Même nom, autre identifiant : ce n'est pas la même donnée."""
    retirer(x, "ATT-053")
    donnee(x, "ATT-065", "order", "ENT-005", type="entier", longueur=None)


def chaine_colonnes(x):
    """total devient réservé, réservé devient retenu : le second d'abord."""
    x["att"]["ATT-023"]["nom"], x["att"]["ATT-024"]["nom"] = "réservé", "retenu"


def chaine_tables(x):
    x["ent"]["ENT-003"]["nom"], x["ent"]["ENT-005"]["nom"] = "EXEMPLAIRE", "COPIE"


def porteur_change(x):
    """ATTESTER, 1-1 : la clé étrangère passe de recu à pret."""
    a, b = x["rel"]["REL-004"]["pattes"]
    a["min"], b["min"] = 1, 0
    next(c for c in x["ctr"] if c["id"] == "CTR-007").pop("interdit_si")


def recu_facultatif(x):
    """ATTESTER, 1-1 facultative des deux côtés, portée par recu."""
    a, b = x["rel"]["REL-004"]["pattes"]
    a["min"], b["min"] = 0, 0
    x["rel"]["REL-004"]["pattes"] = [b, a]
    next(c for c in x["ctr"] if c["id"] == "CTR-007").pop("interdit_si")


def pret_facultatif(x):
    """La même, portée par pret."""
    recu_facultatif(x)
    x["rel"]["REL-004"]["pattes"].reverse()


TECHNIQUES = {"creation": {"tables": "toutes", "auteur": True}, "modification": {"tables": "toutes", "auteur": True},
              "version": {"tables": "toutes"}, "societe": {"tables": ["ENT-001", "REL-003"]}}


def techniques(x):
    x["decisions"]["colonnes_techniques"] = TECHNIQUES


def regle(x, i, type_, **k):
    x["ctr"].append({"id": i, "justifie_par": ["RG-001"], "type": type_, **k})


def conditions(x):
    """Unicité sous condition, contrôle conditionnel, présence, format, maximum, borne de date."""
    donnee(x, "ATT-090", "code postal", "ENT-001", longueur=5)
    x["att"]["ATT-053"]["valeurs"] = ["A", "B"]
    regle(x, "CTR-080", "unique", attributs=["ATT-030", "ATT-032"], si={"attribut": "ATT-031", "valeurs": ["brouillon"]})
    regle(x, "CTR-081", "unique", attributs=["ATT-050"], si={"attribut": "ATT-053", "vide": True})
    regle(x, "CTR-082", "condition", si={"attribut": "ATT-053", "valeurs": ["B"]}, obligatoires=["ATT-051"])
    regle(x, "CTR-083", "exclusion", elements=["ATT-051", "ATT-052"], mode="au_plus_un")
    regle(x, "CTR-084", "format", attribut="ATT-090", modeles=["{chiffre:5}"])
    regle(x, "CTR-085", "maximum", association="REL-002", max=4, si={"attribut": "ATT-012", "valeurs": ["brouillon"]})
    regle(x, "CTR-086", "intervalle", attribut="ATT-011", min="2000-01-01", max=None)


def calculer(x):
    donnee(x, "ATT-091", "reste", "ENT-003", type="entier", longueur=None, obligatoire=True, calculee=True,
           calcul={"operation": "difference", "termes": ["ATT-023", "ATT-024"]})
    regle(x, "CTR-087", "intervalle", attribut="ATT-091", min=0, max=None)


def recalculer(x):
    """La formule change, et une donnée lue est renommée."""
    calculer(x)
    next(a for a in x["dictionnaire"]["donnees"] if a["id"] == "ATT-091")["calcul"]["termes"].append(0)
    x["att"]["ATT-023"]["nom"] = "stock"


def tout(x):
    renommer(x), elargir(x), ajouter(x), supprimer(x)


CAS = {"remplacer": remplacer, "tout": tout, "renommer": renommer, "echanger": echanger, "elargir": elargir, "ajouter": ajouter, "contraindre": contraindre,
       "chaine_colonnes": chaine_colonnes, "chaine_tables": chaine_tables, "porteur_change": porteur_change, "techniques": techniques,
       "conditions": conditions, "calculer": calculer, "supprimer": supprimer, "deplacer": deplacer, "cascade": cascade, "pascal": pascal}


@pytest.fixture(params=dialectes.RELATIONNELS)
def d(request):
    return dialectes.charger(request.param)


@pytest.fixture
def base(d):
    try:
        contexte = d.base_jetable()
        b = contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    try:
        yield b
    finally:
        contexte.__exit__(None, None, None)


def plan(d, *changements):
    return migration.planifier(d.NOM, schema(), schema(*changements))


def aller(x, moteur):
    """Oracle ne raccourcit pas un nombre : ce cas y est refusé, voir plus bas."""
    if moteur == "oracle" and x is contraindre:
        def sans_nombre(m):
            contraindre(m)
            m["att"]["ATT-022"]["echelle"] = 2
        return sans_nombre
    return x


@pytest.mark.parametrize("cas", CAS)
def test_ancien_plus_migration_egale_nouveau_avec_ses_lignes(d, cas):
    p = plan(d, aller(CAS[cas], d.NOM))
    script = p.ecrire("essai")
    assert script == plan(d, aller(CAS[cas], d.NOM)).ecrire("essai"), "déterministe"
    r = migration.essayer(p, script)
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["problemes"] == [] and r["verdict"] == "teste"
    sans = [x for x in r["tables_sans_ligne"] if not (cas == "porteur_change" and "reste à remplir" in x)]
    assert r["lignes_suivies"] >= 4 and sans == [], "les lignes présentes sont relues après la migration"


@pytest.mark.parametrize("cas", ["renommer", "echanger", "elargir", "ajouter", "cascade", "pascal", "chaine_colonnes",
                                 "chaine_tables", "deplacer", "techniques", "conditions", "calculer"])
def test_aller_puis_retour(d, base, cas):
    """Les noms internes suivent aussi : sinon la migration suivante ne les trouverait pas."""
    a, b = schema(), schema(CAS[cas])
    assert base.executer(d.generer(a)) == []
    neuve = catalogue.photo(d, base)
    assert base.executer(migration.planifier(d.NOM, a, b).ecrire("aller")) == []
    assert ecarts(attendu(d, b), base.lire()) == []
    if d.NOM == "oracle" and cas == "elargir":
        return      # le retour rétrécit un nombre, ce qu'Oracle refuse
    assert base.executer(migration.planifier(d.NOM, b, a).ecrire("retour")) == []
    assert ecarts(attendu(d, a), base.lire()) == [] and ecarts(neuve, catalogue.photo(d, base)) == []


@pytest.mark.parametrize("nom, erreur", client_psql.ERREURS.items(), ids=list(client_psql.ERREURS))
def test_script_joue_dans_le_client_officiel(nom, erreur, tmp_path):
    """Contrôles, triggers et fin de transaction : lus par le vrai client, pas seulement par notre découpage."""
    d, b = dialectes.charger(nom), f"jetable_{uuid.uuid4().hex}"
    p = migration.planifier(nom, schema(), schema(renommer, contraindre))
    try:
        with d.base_jetable() as neuve:
            acces = getattr(neuve, "acces", None)
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    f = tmp_path / "s.sql"
    if nom == "sqlserver":
        cmd = ["sqlcmd", "-S", r"(localdb)\SddModelisation", "-E", "-b", "-I"]
        admin, client = lambda sql: lancer([*cmd, "-Q", sql]), lambda: lancer([*cmd, "-d", b, "-i", str(f)])
    elif nom == "postgresql":
        admin = lambda sql: lancer(sql, acces=acces)  # noqa: E731
        client = lambda: client_psql.lire(client_psql.psql(acces, base=b, entree=f.read_bytes()))  # noqa: E731
    else:
        cmd = ["docker", "exec", "-i", "sddm-mysql", "sh", "-c"]
        mysql = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot '
        admin, client = lambda sql: lancer([*cmd, f'{mysql} -e "{sql}"']), lambda: lancer([*cmd, mysql + b], f.read_bytes())
    admin(f"CREATE DATABASE {b}")
    try:
        for script in (d.generer(p.ancien), p.ecrire("essai"), migration.planifier(nom, p.nouveau, p.ancien).ecrire("retour")):
            f.write_text(script, encoding="utf-8", newline="\n")
            assert not re.findall(erreur, client(), re.M)
        assert re.findall(erreur, client(), re.M), "rejoué, le même script échoue : le client a bien tout exécuté"
    finally:
        admin(f"DROP DATABASE {b}")


def test_ligne_perdue_vue_par_l_essai(d):
    """L'essai lui-même est prouvé : une migration qui vide une table ne passe pas."""
    p = plan(d, renommer)
    script = p.ecrire("essai")
    vider = p.e.instruction("TRUNCATE TABLE " + d.citer("exemplaire"))
    marque = "ALTER TABLE" if d.NOM != "sqlserver" else "DROP TRIGGER"
    r = migration.essayer(p, script.replace(marque, vider + "\n" + marque, 1))
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["verdict"] == "echec" and "ligne perdue" in r["problemes"][0]


@pytest.mark.parametrize("change, quoi, faux", [
    (elargir, "DEFAULT 5", "DEFAULT 6"), (elargir, "<= 50", "<= 49"), (renommer, "verrouillée", "verrouillee")], ids=["defaut", "controle", "trigger"])
def test_essai_compare_defauts_controles_et_triggers(d, change, quoi, faux):
    p = plan(d, change)
    script = p.ecrire("essai")
    assert quoi in script, script
    r = migration.essayer(p, script.replace(quoi, faux))
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["verdict"] == "echec" and "détail" in r["problemes"][0], r


# --- jouer deux fois, ou sur la mauvaise base -----------------------------------------------------
def jumelles(x):
    donnee(x, "ATT-080", "ville", "ENT-001", longueur=50), donnee(x, "ATT-081", "pays", "ENT-001", longueur=50)


def jumelles_echangees(x):
    jumelles(x)
    x["dictionnaire"]["donnees"][-2]["nom"], x["dictionnaire"]["donnees"][-1]["nom"] = "pays", "ville"


@pytest.mark.parametrize("avant, apres", [(jumelles, jumelles_echangees), (lambda x: None, elargir), (lambda x: None, renommer), (lambda x: None, ajouter)],
                         ids=["noms_echanges", "regles", "noms", "ajouts"])
def test_script_lance_deux_fois(d, base, avant, apres):
    p = migration.planifier(d.NOM, schema(avant), schema(apres))
    script = p.ecrire("x")
    assert base.executer(d.generer(p.ancien)) == [] and base.executer(script) == []
    une = catalogue.photo(d, base)
    assert "DEPART" in base.executer(script)[0]
    assert ecarts(attendu(d, p.nouveau), base.lire()) == []
    apres_refus = catalogue.photo(d, base)
    if d.NOM == "mysql":
        assert apres_refus.pop("routine sddm_controle") and "ne laisse que la procédure sddm_controle" in script
    assert apres_refus == une


def test_mauvaise_base_de_depart(d, base):
    assert base.executer(d.generer(schema(ajouter))) == []
    e = base.executer(plan(d, ajouter).ecrire("x"))
    assert "DEPART" in e[0] and ecarts(attendu(d, schema(ajouter)), base.lire()) == []


@pytest.mark.parametrize("casse", ["renommage", "syntaxe"])
def test_sqlserver_sans_b_ne_valide_rien_apres_une_erreur(casse, tmp_path):
    """sqlcmd sans -b continue après une erreur : c'est le script qui doit tout annuler."""
    d = dialectes.charger("sqlserver")
    p = plan(d, renommer if casse == "renommage" else obligatoire)
    try:
        with d.base_jetable() as base:
            assert base.executer(d.generer(p.ancien)) == []
            script = p.ecrire("x")
            if casse == "renommage":
                assert base.executer("CREATE PROCEDURE dbo.pk_ouvrage AS SELECT 1 AS n;\n") == []
                assert "N'pk_ouvrage'" in script, "nom déjà pris, et que rien ne réutilise ensuite : la suite passerait"
            else:
                assert "-- UPDATE" in script
                script = script.replace("-- UPDATE", "UPDATEE")
            f = tmp_path / "s.sql"
            f.write_text(script, encoding="utf-8", newline="\n")
            sortie = lancer(["sqlcmd", "-S", r"(localdb)\SddModelisation", "-E", "-I", "-d", base.nom, "-i", str(f)])
            assert re.search(client_psql.ERREURS["sqlserver"], sortie, re.M), sortie
            assert ecarts(attendu(d, p.ancien), base.lire()) == []
    except BaseIndisponible as exc:
        pytest.skip(str(exc))


# --- éléments récents du schéma neutre -------------------------------------------------------------
def test_formule_changee_se_recalcule(d):
    p = migration.planifier(d.NOM, schema(calculer), schema(recalculer))
    assert any("reste" in x and "recalcul" in x for x in p.changements) and p.signalements() != []
    r = migration.essayer(p, p.ecrire("x"))
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["problemes"] == []


def monde(total=False):
    from test_specialisations import construire, monde as modele, spe
    return json.loads(json.dumps(construire(*modele(spe(total=total)))))


def test_specialisation_ajoutee(d):
    """Le parent reçoit le type, les sous-types naissent avec sa clé."""
    from test_contraintes import att, ent
    from test_specialisations import construire, monde as modele, spe
    mcd, dico = modele(spe())
    avant = {**mcd, "entites": [e for e in mcd["entites"] if e["id"] in ("ENT-001", "ENT-005")], "associations": [], "contraintes": [], "specialisations": []}
    a, b = json.loads(json.dumps(construire(avant, dico))), json.loads(json.dumps(construire(mcd, dico)))
    for x, y in ((a, b), (b, a)):
        p = migration.planifier(d.NOM, x, y)
        r = migration.essayer(p, p.ecrire("x"))
        if r["verdict"] == "non_teste":
            pytest.skip(r["raison"])
        assert r["problemes"] == []


def test_entite_devenue_sous_type_refusee(d):
    from test_specialisations import construire, monde as modele, spe
    mcd, dico = modele(spe())
    libre = {**mcd, "specialisations": [], "entites": [{**e, "identifiant": {"nature": "technique", "attributs": []}} if e["id"] == "ENT-003" else e
                                                     for e in mcd["entites"]]}
    a, b = (json.loads(json.dumps(construire(x, dico))) for x in (libre, mcd))
    with pytest.raises(commun.ErreurProjet, match="clé primaire change"):
        migration.planifier(d.NOM, a, b)


@pytest.mark.parametrize("avant, apres, attendu_", [
    ({}, {"schema": "ventes"}, "schéma"), ({"schema": "ventes"}, {"schema": "achats"}, "schéma"),
    ({}, {"classement": "insensible_casse"}, "classement"), ({"classement": "sensible"}, {"classement": "insensible_casse"}, "classement")])
def test_decision_non_traduite_refusee(avant, apres, attendu_):
    with pytest.raises(commun.ErreurProjet, match=attendu_):
        migration.planifier("sqlserver", schema(**avant), schema(**apres))


@pytest.mark.parametrize("decisions", [{"classement": "insensible_casse_accents"}, {"schema": "ventes"}, {"reprise_existant": True}],
                         ids=["classement", "schema", "reprise"])
def test_decision_stable_n_empeche_rien(d, decisions):
    if "schema" in decisions and d.NOM in ("mysql", "oracle"):
        return      # refusé par mld avant même la migration
    dec = {**decisions, "moteur": {"nom": d.NOM, "saisi": None, "version": None}}
    p = migration.planifier(d.NOM, schema(**dec), schema(ajouter, renommer, conditions, **dec))
    r = migration.essayer(p, p.ecrire("x"))
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["problemes"] == [] and r["lignes_suivies"] >= 4


def test_reprise_de_l_existant_decidee_plus_tard(d):
    for a, b in (({}, {"reprise_existant": True}), ({"reprise_existant": True}, {})):
        p = migration.planifier(d.NOM, schema(**a), schema(**b))
        assert bool(p.etapes) == (d.NOM in ("postgresql", "oracle")), "les deux autres bases n'y voient pas de différence"
        r = migration.essayer(p, p.ecrire("x"))
        assert r["problemes"] == []


def test_public_id_refuse_sur_mysql_seulement(d):
    def mixte(x):
        x["decisions"]["cle_primaire"]["exceptions"]["ENT-002"] = "mixte"
    if d.NOM == "mysql":
        with pytest.raises(commun.ErreurProjet, match="public_id.*MySQL"):
            plan(d, mixte)
        return
    p = plan(d, mixte)
    assert migration.essayer(p, p.ecrire("x"))["problemes"] == []


def test_controle_qui_croise_une_colonne_neuve(d, base):
    """La colonne neuve vaut 0 pour les lignes présentes : la règle est jugée avant toute modification."""
    def quota(x):
        donnee(x, "ATT-067", "quota", "ENT-003", type="entier", longueur=None, obligatoire=True, defaut=0)
        regle(x, "CTR-070", "comparaison", gauche="ATT-024", operateur="<=", droite="ATT-067")
    p = plan(d, quota)
    remplie(d, base, p)
    q = d.citer
    assert base.executer(f"UPDATE {q('livre')} SET {q('total')} = 5, {q('reserve')} = 3;\n") == []
    assert "CONTROLE 1" in base.executer(p.ecrire("x"))[0] and ecarts(attendu(d, p.ancien), base.lire()) == []
    assert base.executer(f"UPDATE {q('livre')} SET {q('reserve')} = 0;\n") == []
    assert base.executer(p.ecrire("x")) == [] and ecarts(attendu(d, p.nouveau), base.lire()) == []


@pytest.mark.parametrize("avant, apres", [
    (lambda x: None, lambda x: regle(x, "CTR-088", "maximum", association="REL-002", max=1)),
    (lambda x: None, lambda x: regle(x, "CTR-088", "unique", attributs=["REL-002"], si={"attribut": "ATT-012", "valeurs": ["brouillon"]}))],
    ids=["maximum", "unicite_conditionnelle"])
def test_nouvelle_regle_a_condition_controlee_avant(d, base, avant, apres):
    p = migration.planifier(d.NOM, schema(avant), schema(apres))
    remplie(d, base, p)
    q = d.citer
    assert base.executer(f"INSERT INTO {q('pret')} ({q('reference')}, {q('date_pret')}, {q('adherent_id')}) "
                         f"SELECT 'ZZ9', MIN({q('date_pret')}), MIN({q('adherent_id')}) FROM {q('pret')};\n") == []
    assert "CONTROLE 1" in base.executer(p.ecrire("x"))[0] and ecarts(attendu(d, p.ancien), base.lire()) == []


def test_garanties_retirees_dites(d):
    """Aucune donnée perdue, mais la base protège moins : c'est écrit dans les changements."""
    p = migration.planifier(d.NOM, schema(conditions), schema())
    s = " ; ".join(p.changements)
    for mot in ("n'est plus unique", "contrôle ck_exemplaire", "plus de nombre maximum"):
        assert mot in s, s
    def sans_cycle(x):
        x["mcd"]["contraintes"] = [c for c in x["ctr"] if c["type"] not in ("transitions", "verrou")]
    s = " ; ".join(plan(d, sans_cycle).changements)
    assert "cycle de vie de pret.statut retiré" in s and "verrou de recu" in s


def test_ordre_des_colonnes_dit(d):
    def inverser(x):
        x["ent"]["ENT-003"]["attributs"].reverse()
    p = plan(d, inverser)
    assert p.etapes == [] and any("livre" in x and "ordre" in x for x in p.ordres)
    s = " ".join(plan(d, ajouter).signalements())
    assert "recu : cree_le, en fin de table" in s and "livre : langue" not in s, "dans livre, elles étaient déjà attendues à la fin"


def test_renommage_ne_supprime_rien(d):
    s = plan(d, renommer).ecrire("x")
    assert "DROP COLUMN" not in s and "DROP TABLE" not in s and "ACCORD 1" not in s and "ADD COLUMN" not in s


# --- arrêts avant toute modification ----------------------------------------------------
def remplie(d, base, p):
    assert base.executer(d.generer(p.ancien)) == []
    lignes, *_ = migration.remplir(migration.planifier(d.NOM, p.ancien, p.ancien))
    assert base.executer("".join(f"{x};\n" for x in lignes)) == []


def obligatoire(x):
    donnee(x, "ATT-070", "éditeur", "ENT-003", longueur=30, obligatoire=True)


@pytest.mark.parametrize("change, attendu_", [(supprimer, "ACCORD"), (obligatoire, "REMPLIR")])
def test_perte_ou_manque_arrete_le_script_avant_de_toucher_a_la_base(d, base, change, attendu_):
    p = plan(d, change)
    remplie(d, base, p)
    if change is supprimer:
        assert base.executer(f"UPDATE {d.citer('exemplaire')} SET {d.citer('order')} = 'A';\n") == []
    e = base.executer(p.ecrire("x"))
    assert attendu_ in e[0]
    assert ecarts(attendu(d, p.ancien), base.lire()) == [], "rien n'a bougé"


def test_colonne_obligatoire_remplie_par_l_utilisateur(d, base):
    p = plan(d, obligatoire)
    remplie(d, base, p)
    script = migration.sans_blocs(p.ecrire("x"), "REMPLIR")
    assert base.executer(script), "sans valeur, la base refuse"
    if not p.e.TRANSACTION:
        return      # MySQL et Oracle s'arrêtent au milieu : c'est écrit en tête du script
    assert ecarts(attendu(d, p.ancien), base.lire()) == []
    rempli = script.replace("-- UPDATE", "UPDATE").replace("= ... WHERE", f"= {d.litteral('Inconnu', 'texte')} WHERE")
    assert base.executer(rempli) == [] and ecarts(attendu(d, p.nouveau), base.lire()) == []


def test_colonne_obligatoire_remplie_mysql():
    d = dialectes.charger("mysql")
    p = plan(d, obligatoire)
    try:
        with d.base_jetable() as base:
            remplie(d, base, p)
            script = migration.sans_blocs(p.ecrire("x"), "REMPLIR").replace("-- UPDATE", "UPDATE").replace("= ... WHERE", "= 'Inconnu' WHERE")
            assert base.executer(script) == [] and ecarts(attendu(d, p.nouveau), base.lire()) == []
    except BaseIndisponible as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("sql, change", [
    ("UPDATE {livre} SET {titre} = 'un titre bien trop long pour la suite'", lambda x: x["att"]["ATT-021"].update(longueur=10)),
    ("UPDATE {livre} SET {prix} = 12.34", lambda x: x["att"]["ATT-022"].update(echelle=1)),
    ("UPDATE {livre} SET {prix} = 123456", lambda x: x["att"]["ATT-022"].update(precision=5)),
    ("UPDATE {adherent} SET {email} = NULL", lambda x: x["att"]["ATT-003"].update(obligatoire=True)),
    ("UPDATE {livre} SET {total} = 5000", lambda x: x["ctr"].append(
        {"id": "CTR-062", "justifie_par": ["RG-001"], "type": "intervalle", "attribut": "ATT-023", "min": 0, "max": 1000})),
    ("INSERT INTO {adherent} ({numero}, {nom}) SELECT 'autre', MIN({nom}) FROM {adherent}", lambda x: x["ctr"].append(
        {"id": "CTR-061", "justifie_par": ["RG-001"], "type": "unique", "attributs": ["ATT-002"]})),
], ids=["texte", "decimales", "chiffres", "vide", "controle", "doublon"])
def test_ligne_qui_ne_respecte_pas_la_nouvelle_regle(d, base, sql, change):
    noms = {n: d.citer(n) for n in ("livre", "titre", "prix", "adherent", "email", "total", "numero", "nom")}
    if d.NOM == "oracle" and "prix" in sql:
        with pytest.raises(commun.ErreurProjet, match="colonne vide"):
            plan(d, change)
        return
    p = plan(d, change)
    remplie(d, base, p)
    assert base.executer(sql.format(**noms) + ";\n") == []
    assert "CONTROLE 1" in base.executer(p.ecrire("x"))[0]
    assert ecarts(attendu(d, p.ancien), base.lire()) == []


# --- refus -------------------------------------------------------------------------------------
def inverser_le_parrainage(x):
    a, b = x["rel"]["REL-001"]["pattes"]
    a["max"], b["max"] = "n", "1"


@pytest.mark.parametrize("change, attendu_", [
    (lambda x: x["att"]["ATT-011"].update(type="texte", longueur=20), "passage de date à texte"),
    (lambda x: x["decisions"]["cle_primaire"].update(strategie="uuid"), "la clé primaire change de type"),
    (inverser_le_parrainage, "renommé ou inversé"),
], ids=["type", "cle", "role"])
def test_changement_non_traduit_refuse(d, change, attendu_):
    with pytest.raises(commun.ErreurProjet, match=attendu_):
        plan(d, change)


@pytest.mark.parametrize("casse", [
    lambda m: m.update(schemas=["ventes"]), lambda m: m["tables"][0].update(partition="x"),
    lambda m: m["tables"][0]["colonnes"][1].update(chiffree=True), lambda m: m["tables"][0]["colonnes"][1]["type"].update(masque="x")])
def test_champ_inconnu_refuse(d, casse):
    m = schema()
    casse(m)
    with pytest.raises(commun.ErreurProjet, match="pas encore pris en charge"):
        migration.planifier(d.NOM, schema(), m)
    migration.planifier(d.NOM, m, m)        # inchangé, il ne gêne pas


def test_instruction_inconnue_refusee(monkeypatch):
    d = dialectes.charger("postgresql")
    vrai = d.generer
    monkeypatch.setattr(d, "generer", lambda m: vrai(m) + ("CREATE VIEW v AS SELECT 1;\n" if m["tables"][0]["commentaire"] == "x" else ""))
    m = schema()
    m["tables"][0]["commentaire"] = "x"
    with pytest.raises(commun.ErreurProjet, match="instruction non reconnue : CREATE VIEW"):
        migration.planifier("postgresql", schema(), m)


def test_origine_deplacee_signalee(d):
    """Une donnée qui change d'entité n'est pas un renommage : ses valeurs ne suivent pas, et le script le dit."""
    def bouger(x):
        x["ent"]["ENT-003"]["attributs"].remove("ATT-021"), x["ent"]["ENT-005"]["attributs"].append("ATT-021")
    s = " ".join(plan(d, bouger).signalements())
    assert "ACCORD 1" in s and "ATT-021 est maintenant dans exemplaire" in s and "REMPLIR 1" in s


def fermer(x):
    """n-n devient 1-n : la table contenir disparaît, le lien passe dans pret."""
    x["rel"]["REL-003"]["pattes"][0].update(max="1", min=0)
    x["decisions"]["suppressions"] = []
    x["mcd"]["contraintes"] = [c for c in x["ctr"] if c.get("cible") != "REL-003" and c.get("attribut") != "ATT-040"]
    retirer(x, "ATT-040")


def test_association_devenue_colonne_signalee(d):
    """Les liens suivent ; les valeurs portées par l'association sont perdues, et un prêt n'en garde qu'un."""
    p = plan(d, fermer)
    s = " ".join(p.signalements())
    assert "table contenir supprimée" in p.changements
    assert "ACCORD 1" in s and "quantite" in s and "CONTROLE 1" in s and "plusieurs liens" in s


# --- liens qui changent de place -------------------------------------------------------------
def lire_valeurs(d, base, table, *cols):
    q = d.citer
    lignes, e = base.interroger([], f"SELECT {', '.join(map(q, cols))} FROM {q(table)}")
    assert e is None, e
    return sorted(tuple(str(v) for v in x) for x in lignes)


def test_lien_1_n_devenu_table_garde_ses_liens(d, base):
    p = plan(d, deplacer)
    assert not any(x.startswith("ACCORD") for x in p.signalements()), "rien n'est perdu : les liens sont recopiés"
    remplie(d, base, p)
    avant = lire_valeurs(d, base, "exemplaire", "id", "livre_id")
    assert avant and base.executer(p.ecrire("x")) == []
    assert lire_valeurs(d, base, "exister", "exemplaire_id", "livre_id") == avant


def test_lien_1_1_qui_change_de_cote(d, base):
    p = migration.planifier(d.NOM, schema(recu_facultatif), schema(pret_facultatif))
    assert not any(x.startswith(("ACCORD", "REMPLIR")) for x in p.signalements())
    remplie(d, base, p)
    q = d.citer
    assert base.executer(f"UPDATE {q('recu')} SET {q('pret_id')} = (SELECT MIN({q('id')}) FROM {q('pret')});\n") == []
    avant = lire_valeurs(d, base, "recu", "pret_id", "id")
    assert base.executer(p.ecrire("x")) == [] and avant[0][0] != "None"
    assert [x for x in lire_valeurs(d, base, "pret", "id", "recu_id") if x[1] != "None"] == avant


def test_lien_obligatoire_manquant_a_remplir(d, base):
    """La nouvelle place existe avant la suppression de l'ancienne, et le script s'arrête s'il manque un lien."""
    p = plan(d, porteur_change)
    remplie(d, base, p)
    q = d.citer
    script, attente = p.ecrire("x"), "REMPLIR 1"
    assert script.index("-- REMPLIR ici") < script.index(p.e.retirer_colonne(p.sb.tables["recu"].cite, "pret_id"))
    assert base.executer(f"DELETE FROM {q('recu')};\n") == []
    assert attente in base.executer(script)[0] and ecarts(attendu(d, p.ancien), base.lire()) == []


def test_n_n_devenu_1_n(d, base):
    p = plan(d, fermer)
    remplie(d, base, p)
    q = d.citer
    avant = lire_valeurs(d, base, "contenir", "pret_id", "livre_id")
    script = migration.sans_blocs(p.ecrire("x"), "ACCORD")
    livre = "INSERT INTO {l} ({i}, {t}, {p}) SELECT 'autre', MIN({t}), MIN({p}) FROM {l}".format(
        l=q("livre"), i=q("isbn"), t=q("titre"), p=q("prix"))
    second = "INSERT INTO {c} ({a}, {b}, {n}) SELECT MIN({a}), MAX({l}.{i}), 1 FROM {c}, {l}".format(
        c=q("contenir"), a=q("pret_id"), b=q("livre_id"), n=q("quantite"), l=q("livre"), i=q("id"))
    assert base.executer(f"{livre};\n{second};\n") == []
    assert "CONTROLE 1" in base.executer(script)[0], "deux livres pour un prêt : un seul pourrait être gardé"
    assert base.executer(f"DELETE FROM {q('contenir')} WHERE {q('quantite')} = 1 AND {q('livre_id')} <> {avant[0][1]};\n") == []
    assert base.executer(script) == []
    assert [x for x in lire_valeurs(d, base, "pret", "id", "livre_id") if x[1] != "None"] == avant


# --- dans un projet --------------------------------------------------------------------------------
from test_parcours import (DECISIONS, DICO, METIER, TECHNIQUE, cadrer, ecrire, etape, extraire, p,  # noqa: E402, F401
                           poser_mcd)
from test_versions import valider  # noqa: E402, F401


VRAIE_BASE = dialectes.charger("postgresql").base_jetable


@pytest.fixture
def livres(p, valider, monkeypatch):  # noqa: F811
    """Un projet dont le schéma physique vient d'être validé ; aucune base n'est disponible."""
    d = dialectes.charger("postgresql")

    def absente():
        raise BaseIndisponible("Docker n'est pas démarré")
    monkeypatch.setattr(d, "base_jetable", absente)
    cadrer(p, "rapide"), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    valider()
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "postgresql", "saisi": None, "version": "16"}, "exports": []})
    assert pilote.main(["generer", "livres"]) == 0
    assert valider() == 0 and etape(p) == "fin"
    return p


def changer(p, valider, generer=True, **k):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0].update(k)
    ecrire(p, "dictionnaire", d), valider()
    if generer:
        assert pilote.main(["generer", "livres"]) == 0


def test_migration_du_projet(livres, valider, capsys):  # noqa: F811
    with pytest.raises(commun.ErreurProjet, match="aucun schéma physique différent"):
        migration.migrer(livres)
    changer(livres, valider, generer=False, nom="patronyme")
    with pytest.raises(commun.ErreurProjet, match="génère d'abord"):
        migration.migrer(livres)
    pilote.main(["generer", "livres"])
    complet = (livres / "sortie" / "schema.postgresql.sql").read_bytes()
    capsys.readouterr()
    assert pilote.main(["migration", "livres"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["depuis_version"] == 2 and r["verdict"] == "non_teste" and "Docker" in r["raison"] and r["avertissements"] == []
    script = (livres / "sortie" / "migration.postgresql.sql").read_text(encoding="utf-8")
    assert 'RENAME COLUMN "nom" TO "patronyme"' in script and "schéma non encore validé" in script
    assert "NON TESTÉ" in script, "un script non testé le dit lui-même"
    assert (livres / "sortie" / "schema.postgresql.sql").read_bytes() == complet
    valider()
    assert migration.migrer(livres)["depuis_version"] == 2, "une fois validé, on part encore du schéma d'avant"
    pilote.main(["generer", "livres"])
    assert not list((livres / "sortie").glob("migration.*")), "un schéma régénéré périme la migration"


def test_migration_depuis_une_version_choisie(livres, valider):  # noqa: F811
    changer(livres, valider, longueur=80), valider(), changer(livres, valider, longueur=90)
    assert migration.migrer(livres)["depuis_version"] == 4 and migration.migrer(livres, 2)["depuis_version"] == 2
    with pytest.raises(commun.ErreurProjet, match="n'a pas validé de schéma physique"):
        migration.migrer(livres, 1)


def test_migration_refusee_entre_deux_bases(livres, valider):  # noqa: F811
    ecrire(livres, "decisions", {**DECISIONS, "moteur": {"nom": "mysql", "saisi": None, "version": "8"}, "exports": []})
    m = dialectes.charger("mysql")
    vrai, m.base_jetable = m.base_jetable, dialectes.charger("postgresql").base_jetable
    try:
        pilote.main(["generer", "livres"])
    finally:
        m.base_jetable = vrai
    with pytest.raises(commun.ErreurProjet, match="d'une base à une autre"):
        migration.migrer(livres)


def test_moteur_change_depuis_l_epoque(livres, valider, monkeypatch):  # noqa: F811
    d = dialectes.charger("postgresql")
    vrai = d.generer
    changer(livres, valider, longueur=80)
    monkeypatch.setattr(d, "generer", lambda m: vrai(m) + "\n")
    assert "comme à l'époque" in migration.migrer(livres)["avertissements"][0]


def test_migration_testee_puis_en_echec(livres, valider, monkeypatch, capsys):  # noqa: F811
    """Un script prouvé dit ce qui a été comparé ; un script en échec n'est jamais livré, ni l'ancien laissé en place."""
    d = dialectes.charger("postgresql")
    changer(livres, valider, nom="patronyme")
    monkeypatch.setattr(d, "base_jetable", VRAIE_BASE)
    r, f = migration.migrer(livres), livres / "sortie" / "migration.postgresql.sql"
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["verdict"] == "teste" and r["problemes"] == [] and r["lignes_suivies"] > 0 and r["fichier"]
    script = f.read_text(encoding="utf-8")
    assert "Testé sur une base jetable" in script and "corps des triggers" in script and "NON TESTÉ" not in script
    vrai = migration.Plan.ecrire
    monkeypatch.setattr(migration.Plan, "ecrire", lambda self, *a: vrai(self, *a).replace('TO "patronyme"', 'TO "autre"'))
    r = migration.migrer(livres)
    assert r["verdict"] == "echec" and r["problemes"] and r["fichier"] is None and not f.exists()
    capsys.readouterr()
    pilote.main(["migration", "livres"])
    assert json.loads(capsys.readouterr().out)["verdict"] == "echec"


def test_schema_neutre_retouche_a_la_main_refuse(livres, valider):  # noqa: F811
    changer(livres, valider, longueur=80)
    f = livres / "modele" / "mpd-relationnel.json"
    m = json.loads(f.read_text(encoding="utf-8"))
    m["tables"][0]["colonnes"][-1]["nullable"] = not m["tables"][0]["colonnes"][-1]["nullable"]
    f.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(commun.ErreurProjet):
        migration.migrer(livres)
    assert "modifié à la main" in migration.retouche(livres)
    assert not list((livres / "sortie").glob("migration.*"))
