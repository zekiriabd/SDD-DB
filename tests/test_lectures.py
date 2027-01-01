"""Cas de lecture : un chemin d'associations et un seul, un SELECT par base, joué sur la base jetable."""
import copy

import pytest

from moteur import commun, comparaisons, controles, dialectes, generation, lectures, lectures_sql, mld
from test_contraintes import att, ent, rel
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import DECISIONS, EXEMPLES, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd  # noqa: F401


def lec(depuis, donnees, **k):
    return {"id": "LEC-001", "phrase": "Ce qu'on lit", "source": "RG-001", "depuis": depuis, "donnees": donnees, **k}


def controler(l, mcd=None, dico=None):
    x = {**lire("exemples"), "lectures": [l]}
    assert controles.schema("exemples", x) == []
    return lectures.controler([l], mcd or lire("mcd"), dico or lire("dictionnaire"), {"ECR-001"}, {"RG-001"})


def filtre(donnee, operateur, *v, **k):
    return {"donnee": donnee, "operateur": operateur, **({"valeurs": list(v)} if operateur == "parmi" else {"valeur": v[0]} if v else {}), **k}


PARRAIN = [{"association": "REL-001", "vers": "parrain"}]
FILLEUL = [{"association": "REL-001", "vers": "filleul"}]
ZOE = {"inserer": "ENT-001", "alias": "z", "valeurs": {"ATT-001": "A2", "ATT-002": "Zoé", "REL-001": "a1"}}
JUSTES = {
    "lien facultatif vide garde": (lec("ENT-001", ["ATT-001", {"donnee": "ATT-001", "chemin": PARRAIN}], tri=[{"donnee": "ATT-001", "sens": "croissant"}]),
                                   [["A1", None], ["A2", "A1"]]),
    "sans pret garde": (lec("ENT-001", ["ATT-001", "ATT-010"]), [["A1", "P1"], ["A2", None]]),
    "association et au-dela": (lec("ENT-002", ["ATT-010", "ATT-002", "ATT-040", "ATT-021", "ATT-011"]), [["P1", "L'Été", 2, "Livre 1", "2026-01-15"]]),
    "depuis une association": (lec("REL-003", ["ATT-040", "ATT-020", "ATT-001"]), [[2, "I1", "A1"]]),
    "types": (lec("ENT-003", ["ATT-020", "ATT-022", "ATT-025"], filtre=[filtre("ATT-025", "=", True), filtre("ATT-022", ">", 10)]), [["I1", 12.5, True]]),
    "different garde les vides": (lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-010", "<>", "P1")]), "refus"),
    "different, lien simple": (lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-001", "<>", "A1", chemin=PARRAIN)]), [["A1"]]),
    "vide": (lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-001", "vide", chemin=PARRAIN)]), [["A1"]]),
    "au moins un, sans repeter": (lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-020", "parmi", "I1", "I2")]), [["A1"]]),
    "au moins un filleul": (lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", "=", "Zoé", chemin=FILLEUL)]), [["A1"]]),
    "vides a la fin": (lec("ENT-001", ["ATT-001", {"donnee": "ATT-001", "chemin": PARRAIN}], tri=[
        {"donnee": "ATT-001", "chemin": PARRAIN, "sens": "croissant"}]), [["A2", "A1"], ["A1", None]]),
    "aucune ligne": (lec("ENT-005", ["ATT-050", "ATT-051"], filtre=[filtre("ATT-051", ">=", "08:00:00")]), [])}


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}],
                         ids=["defaut", "pascal", "uuid"])
def test_lectures_sur_une_vraie_base(d, base, decisions):  # noqa: F811
    mpd, x = schema_neutre(**decisions), lire("exemples")
    x["preparation"].append(ZOE)
    x["lectures"] = [{**l, "id": f"LEC-{n:03}", "phrase": nom, "attendu": v} for n, (nom, (l, v)) in enumerate(JUSTES.items(), 1) if v != "refus"]
    assert lectures.controler(x["lectures"], lire("mcd"), lire("dictionnaire"), set(), {"RG-001"}) == []
    assert base.executer(d.generer(mpd)) == []
    lues, b = lectures_sql.traduire(d, mpd, lire("mcd"), x), lectures_sql.bilan(x, [])
    assert lectures_sql.jouer(base, d, mpd, x, lues, b) == []
    assert b["conformes"] == b["jouees"] - 1 == len(x["lectures"]) - 1 and b["sans_ordre"] == 0
    assert b["vides"] == 1 and b["details"][-1]["statut"] == "vide", "un résultat vide se compte à part"
    assert base.executer(lectures_sql.script(d, lues)) == [], "le fichier livré se joue tel quel"
    assert base.interroger([], lues[0]["sql"]) == ([], None), "rien ne reste des données de préparation"


@pytest.mark.parametrize("attendu, message", [([["A1"]], "lignes en trop : (A2)"), ([["A1"], ["A2"], ["A3"]], "absentes : (A3)"),
                                              ([["A1"], ["A2"]], "ordre différent")])
def test_ecart_signale(d, base, attendu, message):  # noqa: F811
    mpd, x = schema_neutre(), lire("exemples")
    x["preparation"].append(ZOE)
    x["lectures"] = [lec("ENT-001", ["ATT-001"], tri=[{"donnee": "ATT-001", "sens": "decroissant"}], attendu=attendu)]
    assert base.executer(d.generer(mpd)) == []
    b = lectures_sql.bilan(x, [])
    (pb,) = lectures_sql.jouer(base, d, mpd, x, lectures_sql.traduire(d, mpd, lire("mcd"), x), b)
    assert message in pb and b["details"][0]["statut"] == "echec" and b["conformes"] == 0


def test_lecture_refusee_par_la_base(d, base):  # noqa: F811
    mpd, x = schema_neutre(), {**lire("exemples"), "lectures": [lec("ENT-001", ["ATT-001"], attendu=[["A1"]])]}
    assert base.executer(d.generer(mpd)) == []
    lues, b = lectures_sql.traduire(d, mpd, lire("mcd"), x), lectures_sql.bilan(x, [])
    lues[0]["sql"] = "SELECT x FROM table_absente"
    (pb,) = lectures_sql.jouer(base, d, mpd, x, lues, b)
    assert pb.startswith("LEC-001 : Ce qu'on lit -> refusée par la base : ") and len(pb) > 60
    assert b["details"][0] == {"id": "LEC-001", "statut": "echec", "lignes": None, "remarque": None} and b["jouees"] == 1 and b["conformes"] == 0


@pytest.mark.parametrize("nom", dialectes.RELATIONNELS)
def test_select_deterministe_et_jamais_inner(nom):
    trad, mpd = dialectes.charger(nom), schema_neutre()
    for l, _ in JUSTES.values():
        sql = lectures_sql.select(trad, mpd, lire("mcd"), l)
        assert sql == lectures_sql.select(trad, mpd, lire("mcd"), copy.deepcopy(l)) and sql.count("JOIN") == sql.count("LEFT JOIN")


def essayer(d, base, *liste, ajout=(), mcd=None, dico=None, prepa=None, **decisions):  # noqa: F811
    """(bilan, problèmes) de lectures jouées sur un schéma neuf."""
    mpd = mld.construire(dico or lire("dictionnaire"), {"regles": []} if mcd else lire("regles"), mcd or lire("mcd"),
                         {**(controles.ESSAI if mcd else lire("decisions")), **decisions})
    mcd, dico = mcd or lire("mcd"), dico or lire("dictionnaire")
    x = {"preparation": [*(lire("exemples")["preparation"] if prepa is None else prepa), *ajout],
         "lectures": [{**l, "id": f"LEC-{n:03}"} for n, l in enumerate(liste, 1)]}
    assert lectures.controler(x["lectures"], mcd, dico, set(), {"RG-001"}) == []
    assert base.executer(d.generer(mpd)) == []
    if d.NOM == "postgresql":       # comme dans une session neuve : seul un nom complet trouve un schéma SQL
        with base.cx.cursor() as cur:
            cur.execute("SET search_path TO public")
    b = lectures_sql.bilan(x, [])
    return b, lectures_sql.jouer(base, d, mpd, x, lectures_sql.traduire(d, mpd, mcd, x), b)


# --- textes : même réponse sur toutes les bases -------------------------------------------
def personne(n, nom):
    return {"inserer": "ENT-001", "alias": f"t{n}", "valeurs": {"ATT-001": f"T{n}", "ATT-002": nom}}


NOMS = [personne(1, "abc"), personne(2, "ABC"), personne(3, "abc "), personne(4, "àbc"), personne(5, "zut")]


@pytest.mark.parametrize("classement, egaux", [(None, "1"), ("sensible", "1"), ("insensible_casse", "12"), ("insensible_casse_accents", "124")])
def test_texte_compare_pareil_partout(d, base, classement, egaux):  # noqa: F811
    def l(attendus, *f, **k):
        return lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", *f)], attendu=[[f"T{n}"] for n in attendus], **k)
    autres = "".join(n for n in "12345" if n not in egaux)
    b, pb = essayer(d, base, l(egaux, "=", "abc"), l(autres, "<>", "abc"), l(egaux + "5", "parmi", "abc", "zut"), l("3", "=", "abc "),
                    l(egaux + "3", "parmi", "abc", "abc "), l("1245", "<>", "abc "), prepa=NOMS, **({"classement": classement} if classement else {}))
    assert pb == [] and b["conformes"] == 6


@pytest.mark.parametrize("classement, genre", [("insensible_casse", "BINARY_CI"), ("insensible_casse_accents", "BINARY_AI"), (None, None)])
def test_classement_sur_oracle_sans_base(classement, genre):
    """Oracle compare octet par octet : un classement insensible doit donc être écrit dans la condition."""
    x = [f"NLSSORT({v}, 'NLS_SORT={genre}')" if genre else v for v in ('"t"."nom"', "'abc'")]
    c = {"nom": "nom", "type": {"base": "texte", "classement": classement}}
    oracle = dialectes.charger("oracle")
    assert comparaisons.condition(oracle, '"t"."nom"', c, "=", ["abc"]) == f"{x[0]} = {x[1]}"
    assert comparaisons.condition(oracle, '"t"."nom"', c, "<>", ["abc"]) == f'({x[0]} <> {x[1]} OR "t"."nom" IS NULL)'


def test_borne_sur_un_texte(d, base):  # noqa: F811
    b, pb = essayer(d, base, lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", ">", "a")], attendu=[["T1"], ["T3"], ["T4"], ["T5"]]),
                    lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", "<", "a")], attendu=[["T2"]]), prepa=NOMS)
    assert pb == [] and b["conformes"] == 2, "par code de caractère : majuscules, minuscules, puis lettres accentuées"


# --- ordre : vérifié, ou annoncé comme non vérifié ----------------------------------------------
def test_ordre_verifie_sur_une_donnee_cachee(d, base):  # noqa: F811
    def l(*ordre):
        return lec("ENT-001", ["ATT-001"], tri=[{"donnee": "ATT-002", "sens": "decroissant"}], attendu=[[x] for x in ordre])
    prepa = [personne(1, "bleu"), personne(2, "vert"), personne(3, "zut"), personne(4, "bleu")]
    b, pb = essayer(d, base, l("T3", "T2", "T1", "T4"), l("T3", "T2", "T4", "T1"), l("T2", "T3", "T1", "T4"), prepa=prepa)
    assert [x["statut"] for x in b["details"]] == ["conforme", "conforme", "echec"] and len(pb) == 1 and "ordre différent" in pb[0]


def test_ordre_non_garanti_jamais_compare(d, base):  # noqa: F811
    prepa = [personne(1, "bleu"), personne(2, "Vert"), personne(3, "éclair"), personne(4, "1er")]
    l = lec("ENT-001", ["ATT-001"], tri=[{"donnee": "ATT-002", "sens": "croissant"}])
    b, pb = essayer(d, base, {**l, "attendu": [["T4"], ["T1"], ["T3"], ["T2"]]}, {**l, "attendu": [["T4"], ["T2"], ["T1"], ["T3"]]},
                    {**l, "attendu": [["T1"], ["T4"], ["T2"], ["T3"]]}, prepa=prepa)
    assert [x["statut"] for x in b["details"]] == ["sans_ordre", "sans_ordre", "echec"] and b["conformes"] == 0 and b["sans_ordre"] == 2
    assert "dépend de la base" in b["details"][0]["remarque"] and len(pb) == 1


@pytest.mark.parametrize("a, b, type_, sur", [
    ("P-1", "P-2", "texte", True), ("bleu", "vert", "texte", True), ("ab", "abc", "texte", True), ("a", "B", "texte", False),
    ("abc", "ABC", "texte", False), ("a-b", "ab", "texte", False), ("a", "a ", "texte", False), ("e", "é", "texte", False),
    (None, "é", "texte", True), (1, 2, "entier", True), (1, 2, "uuid", False)])
def test_ordre_sur(a, b, type_, sur):
    assert comparaisons.ordre_sur(a, b, type_) is sur and comparaisons.ordre_sur(b, a, type_) is sur


# --- structures et types ------------------------------------------------------------------------
def test_tables_dans_un_schema_sql(d, base):  # noqa: F811
    decisions = {} if d.NOM in ("mysql", "oracle") else {"schema": "ventes"}
    b, pb = essayer(d, base, JUSTES["association et au-dela"][0] | {"attendu": JUSTES["association et au-dela"][1]},
                    JUSTES["au moins un, sans repeter"][0] | {"attendu": [["A1"]]}, **decisions)
    assert pb == [] and b["conformes"] == 2
    if decisions:
        sql = lectures_sql.select(d, schema_neutre(**decisions), lire("mcd"), JUSTES["au moins un, sans repeter"][0])
        assert sql.count(d.citer("ventes") + ".") == sql.count("FROM") + sql.count("JOIN")


U = "0f8fad5b-d9cb-469f-a165-70867728950e"
V = "f0000000-0000-4000-8000-000000000001"


def tous_types():
    dico = {"donnees": [att(1, "code"), att(2, "créé le", "date_heure"), att(3, "ouvre à", "heure"), att(4, "jeton", "uuid"),
                        att(5, "instant", "date_heure_fuseau"), att(6, "mesure", "flottant"), att(7, "grand", "grand_entier")]}
    return {"entites": [ent(1, "FICHE", *(f"ATT-{n:03}" for n in range(1, 8)), ident=["ATT-001"])], "associations": [], "contraintes": []}, dico


def fiche(code, *v):
    return {"inserer": "ENT-001", "alias": code, "valeurs": {"ATT-001": code, **{f"ATT-{n:03}": x for n, x in enumerate(v, 2)}}}


def test_types(d, base):  # noqa: F811
    mcd, dico = tous_types()
    un = ["2026-01-15T10:30:00", "08:30:00", U, "2026-07-01T12:00:00+02:00", 0.1, 9007199254740993]
    deux = ["2026-01-15T10:30:01", "18:00:00", V, "2026-07-01T10:30:00Z", 2.5, 9007199254740992]
    toutes = [f"ATT-{n:03}" for n in range(1, 8)]
    choix = [filtre(a, "=", v) for a, v in zip(toutes[1:], un) if a != "ATT-006"]
    ls = [lec("ENT-001", toutes, filtre=[f], attendu=[["F1", *un[:3], "2026-07-01T10:00:00Z", *un[4:]]]) for f in choix]
    ls += [lec("ENT-001", ["ATT-001"], filtre=[filtre(a, ">", v)], attendu=[["F2"]]) for a, v in zip(toutes[1:], un) if a not in ("ATT-004", "ATT-007")]
    ls += [lec("ENT-001", ["ATT-001"], tri=[{"donnee": a, "sens": "decroissant"}], attendu=[["F2"], ["F1"]]) for a in toutes[1:] if a not in ("ATT-004", "ATT-007")]
    b, pb = essayer(d, base, *ls, lec("ENT-001", ["ATT-001"], tri=[{"donnee": "ATT-004", "sens": "croissant"}], attendu=[["F2"], ["F1"]]),
                    mcd=mcd, dico=dico, prepa=[fiche("F1", *un), fiche("F2", *deux)])
    assert pb == [] and b["conformes"] == len(ls) and b["details"][-1]["statut"] == "sans_ordre", "l'ordre des uuid change avec la base"


def trois_pattes():
    dico = {"donnees": [att(1, "nom"), att(2, "sigle"), att(3, "salle"), att(4, "heures", "entier")]}
    return {"entites": [ent(1, "PROF", "ATT-001", ident=["ATT-001"]), ent(2, "COURS", "ATT-002", ident=["ATT-002"]), ent(3, "LIEU", "ATT-003", ident=["ATT-003"])],
            "associations": [rel(1, "DONNER", ("ENT-001", "0,n"), ("ENT-002", "0,n"), ("ENT-003", "0,n"), atts=["ATT-004"])], "contraintes": []}, dico


def test_association_a_trois_pattes(d, base):  # noqa: F811
    mcd, dico = trois_pattes()
    def pose(t, alias, **v):
        return {"inserer": t, "alias": alias, "valeurs": {k.replace("_", "-"): x for k, x in v.items()}}
    prepa = [pose("ENT-001", "a", ATT_001="Ada"), pose("ENT-001", "b", ATT_001="Bob"), pose("ENT-002", "m", ATT_002="MAT"), pose("ENT-002", "g", ATT_002="GEO"),
             pose("ENT-003", "s", ATT_003="S1"), pose("ENT-003", "t", ATT_003="S2"),
             pose("REL-001", "x", ENT_001="a", ENT_002="m", ENT_003="s", ATT_004=2), pose("REL-001", "y", ENT_001="a", ENT_002="g", ENT_003="t", ATT_004=3)]
    b, pb = essayer(d, base,
                    lec("ENT-001", ["ATT-001", "ATT-002", "ATT-003", "ATT-004"], attendu=[["Ada", "MAT", "S1", 2], ["Ada", "GEO", "S2", 3], ["Bob", None, None, None]]),
                    lec("REL-001", ["ATT-003", "ATT-001"], filtre=[filtre("ATT-002", "=", "GEO")], attendu=[["S2", "Ada"]]),
                    # le même cours ET le même lieu : une seule ligne de l'association doit porter les deux
                    lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", "=", "MAT"), filtre("ATT-003", "=", "S2")], attendu=[]),
                    lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-002", "=", "MAT"), filtre("ATT-003", "=", "S1")], attendu=[["Ada"]]),
                    mcd=mcd, dico=dico, prepa=prepa)
    assert pb == [] and [x["statut"] for x in b["details"]] == ["conforme", "conforme", "vide", "conforme"]


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}], ids=["defaut", "pascal", "uuid"])
def test_sous_types(d, base, decisions):  # noqa: F811
    from test_specialisations import CLIENT, COMMANDE, ENSEIGNANT, PREPARATION, monde
    mcd, dico = monde()
    cadre = {"inserer": "ENT-005", "alias": "cadre", "valeurs": {"SPE-002": "e", "ATT-005": 7}}
    prepa = [*PREPARATION, CLIENT, {**ENSEIGNANT, "valeurs": {**ENSEIGNANT["valeurs"], "SPE-002": "ENT-005"}}, cadre, COMMANDE]
    croissant = {"tri": [{"donnee": "ATT-001", "sens": "croissant"}]}
    b, pb = essayer(d, base,
                    lec("ENT-002", ["ATT-002", "ATT-001"], attendu=[["S1", "Zoé"]]),                                   # sous-type -> parent
                    lec("ENT-001", ["ATT-001", "ATT-002", "ATT-003"], **croissant, attendu=[["Ali", None, "maths"], ["Léa", None, None], ["Zoé", "S1", None]]),
                    lec("ENT-004", ["ATT-004", "ATT-001"], attendu=[["K1", "Zoé"]]),                                   # par une association
                    lec("ENT-005", ["ATT-005", "ATT-001"], attendu=[[7, "Ali"]]),                                       # deux niveaux
                    lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-004", "=", "K1")], attendu=[["Zoé"]]),              # au moins une commande
                    lec("ENT-004", ["ATT-004", {"donnee": "ATT-001", "chemin": [{"association": "REL-001"}, {"association": "SPE-001", "vers": "ENT-001"}]}],
                        attendu=[["K1", "Zoé"]]), mcd=mcd, dico=dico, prepa=prepa, **decisions)
    assert pb == [] and b["conformes"] == 6
    clair = lectures.en_clair(lec("ENT-004", ["ATT-001"]), dico, mcd)["chemin"]
    assert clair == "COMMANDE → REL-001 PASSER → CLIENT → PERSONNE (SPE-001, type général)"


def test_donnee_calculee(d, base):  # noqa: F811
    from test_calculs import monde
    mcd, dico = monde()
    prepa = [{"inserer": "ENT-001", "alias": a, "valeurs": {"ATT-001": a, "ATT-002": q, "ATT-003": prix, "ATT-004": None, "ATT-007": 0, "ATT-010": "ouvert"}}
             for a, q, prix in (("a", 2, 12.5), ("b", 1, 40))]
    b, pb = essayer(d, base, lec("ENT-001", ["ATT-001", "ATT-005", "ATT-006"], tri=[{"donnee": "ATT-005", "sens": "decroissant"}],
                                 attendu=[["b", 40, None], ["a", 25, None]]),
                    lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-005", "=", 25)], attendu=[["a"]]), mcd=mcd, dico=dico, prepa=prepa)
    assert pb == [] and b["conformes"] == 2


def deux_liens():
    m = lire("mcd")
    m["associations"].append({**copy.deepcopy(m["associations"][1]), "id": "REL-009", "nom": "RENDRE", "pattes": [
        {"entite": "ENT-001", "min": 0, "max": "n"}, {"entite": "ENT-002", "role": "rendeur", "min": 0, "max": "1"}]})
    return m


def test_plusieurs_chemins_jamais_choisis():
    (pb,) = controler(lec("ENT-002", ["ATT-010", "ATT-002"]), deux_liens())
    assert "plusieurs chemins possibles" in pb and "DEMANDER" in pb and "RENDRE" in pb
    rend, demande = ({"chemin": [{"association": x}]} for x in ("REL-009", "REL-002"))
    nom = {"donnee": "ATT-002", **rend}
    for reste in ({"donnees": [nom, "ATT-001"]}, {"donnees": [nom], "filtre": [filtre("ATT-001", "=", "A1")]},
                  {"donnees": [nom], "tri": [{"donnee": "ATT-002", "sens": "croissant"}]}):
        (pb,) = controler({**lec("ENT-002", []), **reste}, deux_liens())
        assert "plusieurs chemins possibles" in pb, "un chemin écrit ne vaut que pour sa donnée"
    precis = lec("ENT-002", ["ATT-010", nom, {"donnee": "ATT-001", **demande}], filtre=[filtre("ATT-001", "=", "A1", **rend)],
                 tri=[{"donnee": "ATT-002", **demande, "sens": "croissant"}])
    assert controler(precis, deux_liens()) == []
    t = lectures.en_clair(precis, lire("dictionnaire"), deux_liens())["chemin"].split(" ; ")
    assert [("RENDRE" in x, x.split(" : ")[0]) for x in t] == [(True, "nom"), (False, "numéro"), (True, "filtre sur numéro"), (False, "tri sur nom")]


def test_chemin_ecrit_jamais_repris(d, base):  # noqa: F811
    """Le nom vient du parrain ; le numéro et le filtre, sans chemin, restent ceux de l'emprunteur."""
    chez_le_parrain = [{"association": "REL-002"}, *PARRAIN]
    l = lec("ENT-002", ["ATT-010", {"donnee": "ATT-002", "chemin": chez_le_parrain}, "ATT-001"], filtre=[filtre("ATT-001", "=", "A2")],
            attendu=[["P2", "L'Été", "A2"]])
    assert controler(l) == []
    clair = lectures.en_clair(l, lire("dictionnaire"), lire("mcd"))["chemin"]
    assert "nom : " in clair and "numéro : " in clair and "filtre sur numéro : " in clair, "un choix existait : le chemin se lit donnée par donnée"
    b, pb = essayer(d, base, l, ajout=[ZOE, {"inserer": "ENT-002", "alias": "p2", "valeurs": {"ATT-010": "P2", "ATT-011": "2026-02-01", "REL-002": "z"}}])
    assert pb == [] and b["conformes"] == 1


def test_tous_les_chemins_ambigus_signales_ensemble():
    l = lec("ENT-002", ["ATT-010", "ATT-001", "ATT-002"], filtre=[filtre("ATT-003", "=", "a@b.fr")], tri=[{"donnee": "ATT-002", "sens": "croissant"}])
    pb = controler(l, deux_liens())
    assert [x.split(" : ")[1] for x in pb] == ["ATT-001", "ATT-002", "ATT-003"], "un message par donnée, dès le premier contrôle"


def deux_donnees(operateur, a="ATT-002", b="ATT-003"):
    return {"donnee": a, "operateur": operateur, "autre": b}


def articles(type_="entier", **k):
    dico = {"donnees": [att(1, "référence"), att(2, "stock", type_, obligatoire=False), att(3, "seuil", "decimal", precision=10, echelle=2), att(4, "nom"),
                        att(5, "rayon")]}
    return {"entites": [ent(1, "ARTICLE", "ATT-001", "ATT-002", "ATT-003", "ATT-004", ident=["ATT-001"]), ent(2, "RAYON", "ATT-005", ident=["ATT-005"])],
            "associations": [rel(1, "RANGER", ("ENT-001", "0,1"), ("ENT-002", "0,n"))], "contraintes": []}, dico


def test_comparer_deux_donnees(d, base):  # noqa: F811
    mcd, dico = articles()
    prepa = [{"inserer": "ENT-002", "alias": "r", "valeurs": {"ATT-005": "R1"}}, {"inserer": "ENT-002", "alias": "s", "valeurs": {"ATT-005": "R2"}}] + [
        {"inserer": "ENT-001", "alias": x, "valeurs": {"ATT-001": x, "ATT-002": n, "ATT-003": 30, "ATT-004": x, "REL-001": r}}
        for x, n, r in (("A", 29, "r"), ("B", 30, "r"), ("C", 31, "s"), ("D", None, "s"))]
    ls = [lec("ENT-001", ["ATT-001"], filtre=[deux_donnees(op)], attendu=[[x] for x in voulu]) for op, voulu in (
        ("plus_petit_que", "A"), ("au_plus", "AB"), ("egal_a", "B"), ("au_moins", "BC"), ("plus_grand_que", "C"))]
    ls.append(lec("ENT-002", ["ATT-005"], filtre=[deux_donnees("plus_petit_que")], attendu=[["R1"]]))      # au moins un article sous son seuil
    b, pb = essayer(d, base, *ls, mcd=mcd, dico=dico, prepa=prepa)
    assert pb == [] and b["conformes"] == 6
    assert lectures.en_clair(ls[0], dico, mcd)["filtre"] == "stock est plus petit que seuil"


@pytest.mark.parametrize("type_, a, b, attendu", [
    ("entier", "ATT-002", "ATT-002", "à elle-même"), ("entier", "ATT-002", "ATT-005", "même élément"), ("entier", "ATT-001", "ATT-004", "de type texte"),
    ("date", "ATT-002", "ATT-003", "de type date"), ("flottant", "ATT-002", "ATT-003", "de type flottant"), ("entier", "ATT-002", "ATT-099", "donnée inconnue ATT-099")])
def test_comparaison_refusee(type_, a, b, attendu):
    mcd, dico = articles(type_)
    (pb,) = controler(lec("ENT-001", ["ATT-001"], filtre=[deux_donnees("egal_a", a, b)]), mcd, dico)
    assert attendu in pb and ("de type" not in attendu or "deux entiers ou décimaux, sinon deux données du même type" in pb)


def test_comparaison_refusee_en_nosql(p):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    d, m = commun.charger(p, "dictionnaire"), commun.charger(p, "mcd")
    ecrire(p, "dictionnaire", {**d, "donnees": [*d["donnees"], {**d["donnees"][2], "id": "ATT-004", "nom": "pages lues", "obligatoire": False}]})
    m["entites"][1]["attributs"].append("ATT-004")
    ecrire(p, "mcd", m)
    ecrire(p, "exemples", {**EXEMPLES, "lectures": [{**LIVRES, "depuis": "ENT-002", "filtre": [deux_donnees("egal_a", "ATT-003", "ATT-004")]}]})
    assert controles.mcd(p) == []
    ecrire(p, "cadrage", {**commun.charger(p, "cadrage"), "type_base": "nosql", "famille": "document"})
    assert any("LEC-001 : la comparaison de deux données n'est pas prise en charge en NoSQL" in x for x in controles.mcd(p))


def test_chemin_absent():
    m = lire("mcd")
    m["associations"] = [r for r in m["associations"] if r["id"] != "REL-005"]
    (pb,) = controler(lec("ENT-003", ["ATT-020", "ATT-050"]), m)
    assert "aucune association ne relie" in pb


@pytest.mark.parametrize("l, attendu", [
    (lec("ENT-009", ["ATT-001"]), "élément inconnu ENT-009"),
    (lec("REL-002", ["ATT-001"]), "ne devient pas une table"),
    (lec("ENT-001", ["ATT-099"]), "donnée inconnue ATT-099"),
    ({**lec("ENT-001", ["ATT-001"]), "ecran": "ECR-009"}, "écran inconnu"),
    ({**lec("ENT-001", ["ATT-001"]), "source": "RG-099"}, "source inconnue"),
    (lec("ENT-001", ["ATT-001", "ATT-001"]), "demandée deux fois"),
    (lec("ENT-001", ["ATT-001", {"donnee": "ATT-020", "chemin": PARRAIN}]), "ne mène pas"),
    (lec("ENT-003", ["ATT-020", "ATT-050", "ATT-010"]), "deux listes indépendantes"),
    (lec("ENT-001", ["ATT-001"], tri=[{"donnee": "ATT-010", "sens": "croissant"}]), "plusieurs valeurs possibles par ligne"),
    JUSTES["different garde les vides"][:1] + ("ambigu",),
    (lec("ENT-005", ["ATT-050"], filtre=[filtre("ATT-052", "=", "x")]), "un fichier ne se compare pas"),
    (lec("ENT-003", ["ATT-020"], filtre=[filtre("ATT-025", "<", True)]), "n'a pas de sens"),
    (lec("ENT-003", ["ATT-020"], filtre=[filtre("ATT-020", "=", "")]), "opérateur « vide »"),
    (lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-011", ">", "15/01/2026")]), "date AAAA-MM-JJ"),
    (lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-012", "=", "perdu")]), "n'est pas une valeur possible"),
    (lec("ENT-001", ["ATT-001"], attendu=[["A1", "x"]]), "1 valeurs attendues"),
    (lec("ENT-005", ["ATT-052"], attendu=[]), "ne se compare pas : retire-le")])
def test_lecture_refusee(l, attendu):
    pb = controler(l)
    assert len(pb) == 1 and attendu in pb[0], pb


def test_donnee_calculee_refusee():
    dico, m = lire("dictionnaire"), lire("mcd")
    next(a for a in dico["donnees"] if a["id"] == "ATT-003")["calculee"] = True
    m["entites"][0]["attributs"].remove("ATT-003")
    assert "calculée" in controler(lec("ENT-001", ["ATT-003"]), m, dico)[0]


# --- dans le parcours -----------------------------------------------------------------
LIVRES = {"id": "LEC-001", "phrase": "Les auteurs et leurs livres", "source": "RG-001", "depuis": "ENT-001", "donnees": ["ATT-001", "ATT-002"]}


def preparer(p, moteur, *liste):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "exemples", {**EXEMPLES, "lectures": list(liste)} if liste else EXEMPLES)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": moteur, "saisi": "MariaDB", "version": None}})
    assert controles.mcd(p) == []
    return generation.generer(p), (p / "sortie" / "rapport.md").read_text(encoding="utf-8")


def test_ancien_projet_inchange(p):  # noqa: F811
    """Sans lecture : ni bilan, ni rapport, ni contenu à valider en plus. Les empreintes sont celles d'avant ce lot."""
    r, rapport = preparer(p, "autre")
    assert r["lectures"] is None and "## Lectures" not in rapport
    c = commun.contenus(p)
    assert c["mcd"][2] == EXEMPLES and "lectures" not in c["mcd"][2] and c["mpd"][4] == {"choix_par_defaut": []}
    dec = commun.charger(p, "decisions")
    ancienne = commun.empreinte([r["moteur"], commun.charger(p, "mpd-relationnel"), None, [], {"choix_par_defaut": dec["choix_par_defaut"]}])
    approuver(p)
    assert commun.charger(p, "approbations")["mpd"]["sha256"] == ancienne and commun.a_approuver(p) == []


def test_compte_a_part_et_fichier_livre(p, d):  # noqa: F811
    f = p / "sortie" / f"lectures.{d.NOM}.sql"
    r, rapport = preparer(p, d.NOM, {**LIVRES, "attendu": [["Hugo", None]]}, {**LIVRES, "id": "LEC-002"})
    assert f.is_file() and "LEFT JOIN" in f.read_text(encoding="utf-8") and "## Lectures" in rapport
    if r["verdict"] != "non_teste":
        assert (r["verdict"], r["lectures"]["conformes"], r["lectures"]["jouees"]) == ("teste", 1, 2) and r["cas_joues"] == 2
        assert "**1 conformes au résultat attendu sur 2**" in rapport and "sans résultat attendu" in rapport
        r, _ = preparer(p, d.NOM, {**LIVRES, "attendu": [["Zola", None]]})
        assert r["verdict"] == "echec" and r["problemes"][0].startswith("lecture : LEC-001")
    else:
        assert "Aucune n'a été jouée" in rapport
    preparer(p, "autre", LIVRES)
    assert not f.exists(), "le fichier d'une génération précédente ne reste pas"


def test_controle_du_modele_refuse_une_lecture_fausse(p):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "exemples", {**EXEMPLES, "lectures": [{**LIVRES, "donnees": ["ATT-099"]}, LIVRES]})
    pb = controles.mcd(p)
    assert any("identifiant en double LEC-001" in x for x in pb) and any("donnée inconnue ATT-099" in x for x in pb)


def test_ecran_qui_lit_sans_lecture():
    champ = {"libelle": "n", "controle": "affichage", "obligatoire": None, "lecture_seule": True, "destination": {"type": "donnee", "ref": "ATT-003"}}
    e = {"id": "ECR-001", "titre": "Fiche", "champs": [champ], "actions": [{"type": "lire", "concept": "CPT-001", "libelle": "Voir"}]}
    dico = lire("dictionnaire")
    assert "aucune lecture ne prouve" in lectures.ecrans_sans_lecture([e], [], dico)[0]
    l = {**lec("ENT-001", ["ATT-001"]), "ecran": "ECR-001"}
    assert "ATT-003" in lectures.ecrans_sans_lecture([e], [l], dico)[0]
    assert lectures.ecrans_sans_lecture([e], [{**l, "donnees": ["ATT-003"]}], dico) == []
    assert lectures.ecrans_sans_lecture([{**e, "actions": [{"type": "creer", "concept": "CPT-001", "libelle": "x"}]}], [], dico) == []


def test_ecrans_qui_montrent_sans_action_lire():
    def champ(ref, controle="saisie"):
        return {"libelle": ref, "controle": controle, "obligatoire": None, "lecture_seule": controle == "affichage", "destination": {"type": "donnee", "ref": ref}}

    def ecran(champs, *actions):
        return {"id": "ECR-001", "titre": "Écran", "champs": champs, "actions": [
            {"type": "transition", "donnee": "ATT-012", "vers": "rendu", "libelle": "x"} if a == "transition" else {"type": a, "concept": "CPT-001", "libelle": a}
            for a in actions]}

    def avis(e, *l):
        return lectures.ecrans_sans_lecture([e], [{**x, "ecran": "ECR-001"} for x in l], lire("dictionnaire"))
    fiche = ecran([champ("ATT-001"), champ("ATT-002"), champ("ATT-003"), champ("ATT-010", "recherche")], "lire", "modifier")
    (a,) = avis(fiche, lec("ENT-001", ["ATT-001"]))
    assert "ATT-002" in a and "ATT-003" in a and "ATT-010" not in a, "les champs déjà remplis doivent être relus ; un critère de recherche, non"
    assert avis(fiche, lec("ENT-001", ["ATT-001", "ATT-002", "ATT-003"])) == []
    assert "aucune lecture ne prouve" in avis(ecran([champ("ATT-010", "affichage")], "transition"))[0]
    assert "aucune lecture ne prouve" in avis(ecran([champ("ATT-010", "tableau")], "modifier"))[0]
    assert avis(ecran([champ("ATT-010", "tableau")], "creer")) == [] and avis(ecran([champ("ATT-010")], "creer", "modifier")) == []


def test_dossier_et_validation_montrent_les_lectures(p, capsys, monkeypatch):  # noqa: F811
    from moteur import approuver, dossier, projet as pilote
    ecran = {"id": "ECR-001", "source": "SRC-001", "titre": "Fiche livre", "role": "Voir un livre.", "acteurs": [], "champs": [
        {"libelle": "isbn", "controle": "affichage", "obligatoire": None, "lecture_seule": True, "destination": {"type": "donnee", "ref": "ATT-002"}}],
        "actions": [{"type": "lire", "concept": "CPT-002", "libelle": "Voir"}]}
    preparer(p, "autre", {**LIVRES, "attendu": [["Hugo", None]]})
    ecrire(p, "ecrans", {"ecrans": [ecran]})
    t = dossier.texte(p, None)
    assert "LEC-001 : Les auteurs et leurs livres" in t and "non jouée" in t and "ECR-001 « Fiche livre »" in t
    assert "aucune lecture ne prouve" in t
    monkeypatch.setattr(approuver.webbrowser, "open", lambda *_: True)
    monkeypatch.setattr(approuver, "dessiner", lambda *_: None)
    approuver.presenter(p, "mcd")
    s = capsys.readouterr().out
    assert "savoir relire" in s and "attendu : Hugo, vide" in s and "Attention : ECR-001" in s
    monkeypatch.setattr(pilote, "statut", lambda _: {"etape": "valider-mcd", "type": "utilisateur", "problemes": []})
    assert pilote.main(["controler", p.name]) == 0 and "ECR-001" in capsys.readouterr().out, "l'agent voit l'écran oublié"
