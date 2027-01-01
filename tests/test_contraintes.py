"""Contraintes sous condition, exclusion, format, nombre maximum, bornes de date : du modèle à la base réelle."""
import copy
import threading

import pytest

from moteur import coherence, controles, dessin, dialectes, donnees, dossier, exemples, exports, mld, preuves, refus, valeurs
from moteur.dialectes.base import attendu, ecarts, jetons
from test_dialectes import base, d  # noqa: F401
from test_parcours import SRC, donnee


def ent(i, nom, *atts, ident=()):
    return {"id": f"ENT-{i:03}", "nom": nom, "definition": nom, "sources": SRC, "attributs": list(atts),
            "identifiant": {"nature": "metier" if ident else "technique", "attributs": list(ident)}}


def rel(i, nom, *pattes, atts=()):
    return {"id": f"REL-{i:03}", "nom": nom, "attributs": list(atts), "phrases": ["a", "b"], "sources": SRC,
            "pattes": [{"entite": e, "min": int(c[0]), "max": c[2]} for e, c in pattes]}


def ctr(i, type_, **k):
    return {"id": f"CTR-{i:03}", "justifie_par": ["RG-001"], "type": type_, **k}


def att(i, nom, type_="texte", **k):
    return {**donnee(i, nom, "CPT-001"), "type": type_, **({"longueur": 20} if type_ == "texte" else {}), **k}


ENCOURS = {"attribut": "ATT-004", "valeurs": ["en cours"]}
DICO = {"donnees": [
    att(1, "numéro"), att(2, "code"), att(3, "référence"), att(4, "état", defaut="en cours"),
    att(5, "rendu le", "date", obligatoire=False), att(6, "sorti le", "date"), att(7, "rang", "entier"),
    att(8, "libellé"), att(9, "suspendu le", "date", obligatoire=False)]}
MCD = {"entites": [
    ent(1, "ADHÉRENT", "ATT-001", ident=["ATT-001"]), ent(2, "EXEMPLAIRE", "ATT-002", ident=["ATT-002"]),
    ent(3, "PRÊT", "ATT-003", "ATT-004", "ATT-005", "ATT-006", "ATT-009", ident=["ATT-003"]), ent(4, "SERVICE", "ATT-008", ident=["ATT-008"])],
    "associations": [
        rel(1, "SORTIR", ("ENT-003", "1,1"), ("ENT-002", "0,n")), rel(2, "EMPRUNTER", ("ENT-003", "0,1"), ("ENT-001", "0,n")),
        rel(3, "AFFECTER", ("ENT-003", "0,1"), ("ENT-004", "0,n")),
        rel(4, "RÉSERVER", ("ENT-001", "0,n"), ("ENT-002", "0,n"), atts=["ATT-007"])],
    "contraintes": [
        ctr(1, "transitions", attribut="ATT-004", initiales=["en cours"], transitions=[["en cours", "rendu"], ["rendu", "archivé"]]),
        ctr(2, "condition", si={"attribut": "ATT-004", "valeurs": ["rendu", "archivé"]}, obligatoires=["ATT-005"]),
        ctr(3, "condition", si=ENCOURS, vides=["ATT-005"]),
        ctr(4, "exclusion", elements=["REL-002", "REL-003"], mode="exactement_un"),
        ctr(5, "format", attribut="ATT-003", modeles=["P-{chiffre:4}", "{majuscule:2}/{alphanumerique:3}"]),
        ctr(6, "unique", attributs=["REL-001"], si=ENCOURS),
        ctr(7, "maximum", association="REL-002", max=2, si=ENCOURS),
        ctr(8, "intervalle", attribut="ATT-006", min="2020-01-01", max="2030-12-31"),
        ctr(9, "unique", attributs=["REL-004/ENT-002", "ATT-007"]),
        ctr(10, "condition", si={"attribut": "ATT-009", "vide": False}, obligatoires=["REL-002"])]}
REGLES = {"regles": []}
SCHEMAS = [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}},
           {"classement": "insensible_casse_accents"}]


def construire(mcd=MCD, dico=DICO, **decisions):
    mpd = mld.construire(dico, REGLES, mcd, {**controles.ESSAI, **decisions})
    assert controles.schema("mcd", mcd) == [] and controles.schema("mpd-relationnel", mpd) == []
    return mpd


def pret(ref, exemplaire="e1", **k):
    return {"inserer": "ENT-003", "alias": ref, "valeurs": {"ATT-003": ref, "ATT-006": "2026-01-01", "REL-001": exemplaire, "REL-002": "a1",
                                                            **{c.replace("_", "-"): v for c, v in k.items()}}}


def change(alias, **k):
    return {"modifier": alias, "valeurs": {c.replace("_", "-"): v for c, v in k.items()}}


def cas(i, viole, *etapes):
    return {"id": f"CAS-{i:03}", "phrase": f"cas {i}", "attendu": "refuse" if viole else "accepte", "justifie_par": ["RG-001"],
            **({"viole": {"nature": "contrainte", "element": viole}} if viole else {}), "etapes": list(etapes)}


RENDU = {"ATT_004": "rendu", "ATT_005": "2026-02-01"}
CAS = {"preparation": [
    {"inserer": "ENT-001", "alias": "a1", "valeurs": {"ATT-001": "1"}}, {"inserer": "ENT-001", "alias": "a2", "valeurs": {"ATT-001": "2"}},
    *({"inserer": "ENT-002", "alias": f"e{i}", "valeurs": {"ATT-002": str(i)}} for i in range(1, 5)),
    {"inserer": "ENT-004", "alias": "s", "valeurs": {"ATT-008": "Accueil"}}],
    "cas": [
        cas(1, None, pret("P-0001"), change("P-0001", **RENDU), change("P-0001", ATT_004="archivé")),
        cas(2, "CTR-002", pret("P-0001"), change("P-0001", ATT_004="rendu")),
        cas(3, "CTR-003", pret("P-0001", ATT_005="2026-02-01")),
        cas(4, "CTR-004", pret("P-0001", REL_003="s")), cas(5, "CTR-004", pret("P-0001", REL_002=None)),
        cas(6, None, pret("AB/x9Z", REL_002=None, REL_003="s")),
        cas(7, "CTR-005", pret("P-00012")), cas(8, "CTR-005", pret("p-0001")), cas(9, "CTR-005", pret("P-0001 ")), cas(10, "CTR-005", pret("ÉB/x9Z")),
        cas(11, "CTR-006", pret("P-0001"), pret("P-0002", REL_002="a2")),
        cas(12, None, pret("P-0001"), change("P-0001", **RENDU), pret("P-0002"), change("P-0002", **RENDU), pret("P-0003")),
        cas(13, "CTR-007", pret("P-0001"), pret("P-0002", "e2"), pret("P-0003", "e3")),
        cas(14, "CTR-007", pret("P-0001"), pret("P-0002", "e2"), pret("P-0003", "e3", REL_002="a2"), change("P-0003", REL_002="a1")),
        cas(15, None, pret("P-0001"), pret("P-0002", "e2"), change("P-0002", ATT_006="2026-01-02"), change("P-0001", **RENDU), pret("P-0003", "e3")),
        cas(16, "CTR-008", pret("P-0001", ATT_006="2019-12-31")), cas(17, "CTR-008", pret("P-0001", ATT_006="2031-01-01")),
        cas(18, None, pret("P-0001", ATT_006="2020-01-01"), pret("P-0002", "e2", ATT_006="2030-12-31")),
        cas(19, "CTR-009", *({"inserer": "REL-004", "alias": f"r{i}", "valeurs": {"ENT-001": f"a{i}", "ENT-002": "e1", "ATT-007": 1}} for i in (1, 2))),
        cas(20, "CTR-010", pret("P-0001", REL_002=None, REL_003="s", ATT_009="2026-01-05"))]}


# --- sur une vraie base --------------------------------------------------------------------------
@pytest.mark.parametrize("decisions", SCHEMAS, ids=["defaut", "pascal", "uuid", "insensible"])
def test_structure_cas_et_preuves(d, base, decisions):  # noqa: F811
    mpd = construire(**decisions)
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    raisons = refus.Raisons(d, mpd, MCD)
    assert exemples.verifier(base, exemples.instructions(d, mpd, CAS), raisons) == ([], [])
    g = preuves.generer(d, mpd, MCD, DICO)
    assert preuves.jouer(base, g.cas, raisons) == ([], []) and g.non_prouves == []
    for c in MCD["contraintes"]:
        if c["type"] not in ("transitions", "intervalle", "unique") or "si" in c:
            assert any(x["phrase"].startswith(c["id"]) for x in g.cas), c["id"]


@pytest.mark.parametrize("si", [{"attribut": "ATT-005", "vide": True}, {"attribut": "ATT-010", "valeurs": [True]},
                                {"attribut": "ATT-007", "valeurs": [1, 2]}, {"attribut": "ATT-005", "vide": False}], ids=["vide", "booleen", "nombre", "rempli"])
def test_unicite_sous_toutes_les_conditions(d, base, si):  # noqa: F811
    mcd, dico = simple(ctr(1, "unique", attributs=["REL-001", "ATT-002"], si=si), ctr(2, "maximum", association="REL-001", max=3, si=si))
    mpd = construire(mcd, dico)
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    g = preuves.generer(d, mpd, mcd, dico)
    assert preuves.jouer(base, g.cas, refus.Raisons(d, mpd, mcd)) == ([], []) and g.non_prouves == []
    assert sum(x["phrase"].startswith("CTR") for x in g.cas) == 2 * len(si.get("valeurs", [0])), "un cas par valeur de la condition"


def simple(*contraintes, **k):
    """A (texte, texte facultatif, date et entier, booléen) relié à B."""
    dico = {"donnees": [att(1, "nom"), att(2, "suite", obligatoire=False), att(5, "fin", "date", obligatoire=False),
                        att(7, "rang", "entier", **k), att(10, "actif", "booleen"), att(11, "code b")]}
    return {"entites": [ent(1, "A", "ATT-001", "ATT-002", "ATT-005", "ATT-007", "ATT-010"), ent(2, "B", "ATT-011", ident=["ATT-011"])],
            "associations": [rel(1, "R", ("ENT-001", "0,1"), ("ENT-002", "0,n"))], "contraintes": list(contraintes)}, dico


@pytest.mark.parametrize("casse, voulu", [
    (lambda t: t["uniques"][1].pop("condition"), None), (lambda t: t["uniques"][1].update(condition={"colonne": "etat", "valeurs": ["rendu"]}), "rendu"),
], ids=["perdue", "autre"])
def test_condition_differente_vue_dans_la_structure(d, base, casse, voulu):  # noqa: F811
    mpd = construire()
    faux = copy.deepcopy(mpd)
    t = next(t for t in faux["tables"] if t["nom"] == "pret")
    assert t["uniques"][1]["condition"]
    casse(t)
    assert base.executer(d.generer(faux)) == []
    vus = [x for x in ecarts(attendu(d, mpd), base.lire()) if "uniques" in x]
    assert vus and all("en cours" in x and (voulu is None or voulu in x) for x in vus), vus


def test_textes_et_formats_exacts(d, base):  # noqa: F811
    """Le même modèle de texte, jugé pareil en Python et par chaque base."""
    modeles = ["{texte}@{texte}.{texte}", "100%_[a]", "{minuscule}{lettre:2}\\.*?+()|^$", "'{chiffre}'"]
    mcd, dico = simple(ctr(1, "format", attribut="ATT-001", modeles=modeles))
    mpd = construire(mcd, dico)
    assert base.executer(d.generer(mpd)) == []
    t, e = next(t for t in mpd["tables"] if t["nom"] == "a"), {"type": "format", "colonne": "nom", "modeles": modeles}
    for x in ("a@b.c", "a b@é.\nfr", "@b.c", "a@b.", "a@b", "100%_[a]", "100XX[a]", "100%_a", "aBc\\.*?+()|^$", "ABc\\.*?+()|^$", "aéc\\.*?+()|^$",
              "'5'", "5", "'5'\n", "a@b.c\n"):
        juste = valeurs.respecte(e, {"nom": x}, {"nom": "texte"})
        r = base.jouer([f"INSERT INTO {d.citer(t['nom'])} ({d.citer('nom')}, {d.citer('rang')}, {d.citer('actif')}) "
                        f"VALUES ({d.litteral(x, 'texte')}, 1, {d.litteral(True, 'booleen')})"])
        assert (r is None) == juste, (x, r)


def test_deux_ajouts_simultanes_ne_depassent_pas_le_maximum(d, base):  # noqa: F811
    """Deux transactions ouvertes en même temps, une place libre : une seule passe."""
    if d.NOM not in ("postgresql", "mysql", "sqlserver"):
        pytest.skip("pas de base")
    mpd = construire()
    assert base.executer(d.generer(mpd)) == []
    sql = exemples.instructions(d, mpd, {"preparation": CAS["preparation"], "cas": [
        cas(1, None, pret("P-0001"), pret("P-0002", "e2"), pret("P-0003", "e3"))]})[0]["sql"]
    assert base.executer(donnees.script(d, sql[:-2])) == []
    ouvrir = {"postgresql": lambda: __import__("psycopg2").connect(**base.acces),
              "mysql": lambda: __import__("pymysql").connect(
                  host="127.0.0.1", port=base._cnx.port, user="root", password=base._cnx.password.decode(), database=base._cnx.db.decode()
                  if isinstance(base._cnx.db, bytes) else base._cnx.db, charset="utf8mb4"),
              "sqlserver": lambda: connexion_sqlserver(base.nom)}[d.NOM]
    barriere, sorties = threading.Barrier(2), []

    def ajouter(instruction):
        cx = ouvrir()
        try:
            cur = cx.cursor()
            # Chaque transaction a déjà lu la table : elle garde, sur MySQL, l'image d'avant.
            cur.execute(f"SELECT COUNT(*) FROM {d.citer('pret')}")
            cur.fetchall()
            barriere.wait(10)
            cur.execute(instruction)
            cx.commit()
            sorties.append("passe")
        except Exception as exc:  # noqa: BLE001 : le type dépend du pilote
            sorties.append(str(exc))
        finally:
            cx.close()
    fils = [threading.Thread(target=ajouter, args=(s,)) for s in sql[-2:]]
    [f.start() for f in fils], [f.join(60) for f in fils]
    assert sorted(s == "passe" for s in sorties) == [False, True], sorties


def connexion_sqlserver(nom):
    from moteur.sqlserver import connexion
    return connexion.connecter(nom)


# --- jeu de démonstration, jugé sans base ----------------------------------------------------------
@pytest.mark.parametrize("c", [c for c in CAS["cas"]], ids=lambda c: c["id"])
def test_le_jeu_de_demonstration_est_juge_comme_la_base(c):
    mpd = construire()
    pb = [x for x in donnees.controler(mpd, MCD, {"lignes": CAS["preparation"] + c["etapes"]}) if not x.startswith("couverture")]
    if c["attendu"] == "accepte":
        assert pb == []
    else:
        noms = {n for _, n in refus.Raisons(dialectes.charger("postgresql"), mpd, MCD).attendues(c)}
        assert len(pb) == 1 and any(n in pb[0] for n in noms), pb


# --- modèle : fidélité, contradictions, refus clairs -------------------------------------------------
def test_fidelite_voit_chaque_contrainte():
    mpd = construire()
    assert coherence.fidelite(MCD, DICO, mpd) == []
    for n in range(2, 11):
        c = MCD["contraintes"][n - 1]
        (_, nom), = refus.Raisons(dialectes.charger("postgresql"), mpd, MCD).attendues(cas(1, c["id"], {}))
        for t in (faux := copy.deepcopy(mpd))["tables"]:
            for k in ("uniques", "checks", "maximums"):
                if k in t:
                    t[k] = [x for x in t[k] if x["nom"] != nom]
        assert any(c["id"] in x for x in coherence.fidelite(MCD, DICO, faux)), c["id"]


def test_fidelite_voit_une_condition_changee():
    mpd = construire()
    pret_ = next(t for t in mpd["tables"] if t["nom"] == "pret")
    pret_["maximums"][0]["max"] = 3
    next(u for u in pret_["uniques"] if u.get("condition"))["condition"]["valeurs"] = ["rendu"]
    # Deux fois vue : la règle du modèle manque, et celle de la base est en trop.
    assert {x.split()[0] for x in coherence.fidelite(MCD, DICO, mpd)} == {"CTR-006", "CTR-007", "pret"}


FIN_VIDE = {"attribut": "ATT-005", "vide": True}


@pytest.mark.parametrize("contraintes, attendu_", [
    ([ctr(1, "condition", si=FIN_VIDE, vides=["ATT-001"])], "ATT-001 (nom) est obligatoire, il ne peut pas être vide"),
    ([ctr(1, "condition", si=FIN_VIDE, vides=["ATT-005"])], "dépend de lui-même"),
    ([ctr(1, "condition", si=FIN_VIDE, vides=["ATT-002"]), ctr(2, "condition", si=FIN_VIDE, obligatoires=["ATT-002"])], "à la fois rempli et vide"),
    ([ctr(1, "exclusion", elements=["ATT-001", "ATT-002"], mode="au_plus_un")], "les autres ne pourraient jamais"),
    ([ctr(1, "exclusion", elements=["ATT-001", "ATT-002"], mode="au_moins_un")], "toujours vraie"),
    ([ctr(1, "valeurs", attribut="ATT-001", valeurs=["AB", "A1"]), ctr(2, "format", attribut="ATT-001", modeles=["{majuscule:2}"])],
     "« A1 » de ATT-001 (nom) n'a pas la forme"),
    ([ctr(1, "valeurs", attribut="ATT-001", valeurs=["x"]), ctr(2, "unique", attributs=["ATT-002"], si={"attribut": "ATT-001", "valeurs": ["y"]})],
     "ne peut pas valoir y"),
    ([ctr(1, "intervalle", attribut="ATT-005", min="2026-02-01", max="2026-01-01")], "aucune valeur possible entre CTR-001 (minimum 2026-02-01)")])
def test_contradictions(contraintes, attendu_):
    mcd, dico = simple(*contraintes)
    assert any(attendu_ in x for x in coherence.contradictions(mcd, dico)), coherence.contradictions(mcd, dico)


def test_modele_juste_sans_contradiction():
    assert coherence.contradictions(MCD, DICO) == []
    assert controles._types_des_contraintes(MCD["contraintes"], {a["id"]: a for a in DICO["donnees"]}) == []


@pytest.mark.parametrize("c, attendu_", [
    (ctr(1, "intervalle", attribut="ATT-005", min="01/02/2026", max=None), "borne d'intervalle impossible"),
    (ctr(1, "intervalle", attribut="ATT-005", min=3, max=None), "borne d'intervalle impossible"),
    (ctr(1, "intervalle", attribut="ATT-007", min="3", max=None), "doit être un nombre"),
    (ctr(1, "intervalle", attribut="ATT-001", min="a", max=None), "pas ATT-001 (nom, texte)"),
    (ctr(1, "format", attribut="ATT-007", modeles=["{chiffre}"]), "un format ne contrôle qu'un texte"),
    (ctr(1, "format", attribut="ATT-001", modeles=["{chiffre:21}"]), "dépasse les 20 caractères"),
    (ctr(1, "unique", attributs=["ATT-001"], si={"attribut": "ATT-007", "valeurs": ["x"]}), "condition impossible")])
def test_types_impossibles_refuses(c, attendu_):
    _, dico = simple()
    pb = controles._types_des_contraintes([c], {a["id"]: a for a in dico["donnees"]})
    assert len(pb) == 1 and attendu_ in pb[0], pb


@pytest.mark.parametrize("c, attendu_", [
    (ctr(1, "exclusion", elements=["REL-001", "ATT-011"], mode="au_plus_un"), "destination `application`"),
    (ctr(1, "maximum", association="REL-001", max=2, si={"attribut": "ATT-011", "valeurs": ["x"]}), "destination `application`"),
    (ctr(1, "unique", attributs=["ATT-002"], si={"attribut": "ATT-001", "valeurs": ["x"]}), "texte libre"),
    (ctr(1, "unique", attributs=["REL-001/ENT-001", "ATT-002"]), "attendu : REL-001/ENT-002")])
def test_refus_clairs_a_la_conversion(c, attendu_):
    with pytest.raises(ValueError, match=attendu_):
        construire(*simple(c))


def test_patte_a_preciser_et_maximum_inutile():
    mcd = copy.deepcopy(MCD)
    mcd["contraintes"] = [ctr(1, "unique", attributs=["REL-004", "ATT-007"])]
    with pytest.raises(ValueError, match="attendu : REL-004/ENT-001 ou REL-004/ENT-002"):
        construire(mcd)
    mcd["contraintes"] = [ctr(1, "maximum", association="REL-001", max=2)]
    mcd["associations"][0]["pattes"][1]["max"] = "1"
    with pytest.raises(ValueError, match="qu'un seul lien"):
        construire(mcd)


@pytest.mark.parametrize("modele", ["{chiffres}", "{chiffre:0}", "A{", "{texte:3}", ""])
def test_forme_illisible_refusee_par_le_schema(modele):
    mcd, _ = simple(ctr(1, "format", attribut="ATT-001", modeles=[modele]))
    assert controles.schema("mcd", mcd)


def test_mysql_ne_vide_pas_un_lien_controle():
    mpd = construire(suppressions=[{"association": "REL-002", "action": "annuler"}])
    with pytest.raises(ValueError, match="Choisis « interdire »"):
        dialectes.charger("mysql").generer(mpd)


@pytest.mark.parametrize("classement, meme", [("sensible", []), ("insensible_casse", ["ÉTÉ"]), ("insensible_casse_accents", ["ÉTÉ", "ete"])])
def test_les_accents_et_la_casse_suivent_le_classement(d, base, classement, meme):  # noqa: F811
    """L'unicité, même sous condition, compare deux textes comme le classement décidé, pareil sur chaque base."""
    mcd, dico = simple(ctr(1, "unique", attributs=["ATT-001"], si={"attribut": "ATT-010", "valeurs": [True]}))
    mpd = construire(mcd, dico, classement=classement)
    assert base.executer(d.generer(mpd)) == []

    def a(alias, nom, actif):
        return {"inserer": "ENT-001", "alias": alias, "valeurs": {"ATT-001": nom, "ATT-007": 1, "ATT-010": actif}}
    for autre in ("ÉTÉ", "ete", "étés"):
        viole = "CTR-001" if autre in meme else None
        essais = {"preparation": [a("x", "été", True)], "cas": [cas(1, viole, a("y", autre, True)), cas(2, None, a("y", autre, False))]}
        assert exemples.verifier(base, exemples.instructions(d, mpd, essais), refus.Raisons(d, mpd, mcd)) == ([], []), autre


def test_classement_de_l_index_sous_condition_sur_oracle():
    """Oracle absent : seul le script est vérifié."""
    mcd, dico = simple(ctr(1, "unique", attributs=["ATT-001"], si={"attribut": "ATT-010", "valeurs": [True]}))
    assert "NLSSORT" in dialectes.charger("oracle").generer(construire(mcd, dico, classement="insensible_casse")).split("CREATE UNIQUE INDEX")[1]


@pytest.mark.parametrize("mode, permis", [("au_plus_un", {0, 1}), ("au_moins_un", {1, 2, 3}), ("exactement_un", {1})])
def test_exclusion_dans_les_trois_modes(d, base, mode, permis):  # noqa: F811
    mcd, dico = simple(ctr(1, "exclusion", elements=["ATT-002", "ATT-005", "REL-001"], mode=mode))
    mpd = construire(mcd, dico)
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    remplis = [{"ATT-002": "s"}, {"ATT-005": "2026-01-01"}, {"REL-001": "b"}]
    essais = {"preparation": [{"inserer": "ENT-002", "alias": "b", "valeurs": {"ATT-011": "B"}}], "cas": [
        cas(n + 1, None if n in permis else "CTR-001", {"inserer": "ENT-001", "alias": "x", "valeurs": {
            "ATT-001": "x", "ATT-007": 1, "ATT-010": True, **{k: v for r in remplis[:n] for k, v in r.items()}}}) for n in range(4)]}
    raisons = refus.Raisons(d, mpd, mcd)
    assert exemples.verifier(base, exemples.instructions(d, mpd, essais), raisons) == ([], [])
    g = preuves.generer(d, mpd, mcd, dico)
    assert preuves.jouer(base, g.cas, raisons) == ([], []) and g.non_prouves == []


def test_les_raisons_se_lisent_avec_un_schema_nomme(d, base):  # noqa: F811
    """Maximum, obligation et unicité : la base cite alors `ventes.pret`, et non `pret`."""
    if d.NOM in ("mysql", "oracle"):
        pytest.skip("pas de schéma nommé sur ce moteur")
    mpd = construire(schema="ventes")
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    raisons = refus.Raisons(d, mpd, MCD)
    sans_date = cas(21, "ATT-006", pret("P-0001", ATT_006=None))
    double = cas(22, "ENT-003", pret("P-0001"), pret("P-0001", "e2"))
    sans_date["viole"]["nature"], double["viole"]["nature"] = "obligation", "identifiant"
    essais = {**CAS, "cas": [*CAS["cas"], sans_date, double]}
    assert exemples.verifier(base, exemples.instructions(d, mpd, essais), raisons) == ([], [])
    g = preuves.generer(d, mpd, MCD, DICO)
    assert preuves.jouer(base, g.cas, raisons) == ([], []) and g.non_prouves == []


@pytest.mark.parametrize("n, attributs, max_, faux", [
    (1, ["REL-001"], "n", True), (1, ["REL-001"], "1", False), (4, ["REL-004/ENT-002"], "n", True), (1, ["REL-001", "ATT-004"], "n", False)])
def test_unicite_d_un_seul_lien_contraire_a_la_cardinalite(n, attributs, max_, faux):
    mcd = copy.deepcopy(MCD)
    mcd["associations"][n - 1]["pattes"][1]["max"] = max_
    pb = controles._unicites_d_un_lien([ctr(1, "unique", attributs=attributs)], mcd["associations"])
    assert len(pb) == faux and all("mets le maximum" in x and "ajoute `si`" in x for x in pb), pb
    assert controles._unicites_d_un_lien([ctr(1, "unique", attributs=attributs, si=ENCOURS)], mcd["associations"]) == []


def test_fidelite_voit_ce_qui_est_en_trop():
    mpd = construire()
    si = {"colonne": "etat", "valeurs": ["rendu"]}
    for cle, x in (("maximums", {"nom": "trop", "colonne": "service_id", "table": "service", "cible": "id", "max": 2, "justifie_par": ["RG-001"]}),
                   ("uniques", {"nom": "trop", "colonnes": ["service_id"], "ignore_nuls": True, "condition": si, "justifie_par": ["RG-001"]}),
                   ("checks", {"nom": "trop", "expression": {"type": "condition", "si": si, "obligatoires": ["suspendu_le"], "vides": []}, "justifie_par": ["RG-001"]}),
                   ("checks", {"nom": "trop", "expression": {"type": "valeurs", "colonne": "etat", "valeurs": ["rendu"]}, "justifie_par": ["RG-001"]})):
        faux = copy.deepcopy(mpd)
        next(t for t in faux["tables"] if t["nom"] == "pret")[cle].append(x)
        assert [y for y in coherence.fidelite(MCD, DICO, faux) if "trop" in y and "ne prévoit pas" in y], cle


def test_fidelite_voit_une_justification_fausse():
    mpd, vus = construire(), 0
    for i, t in enumerate(mpd["tables"]):
        for cle in ("maximums", "uniques", "checks", "transitions", "verrous"):
            for n, x in enumerate(t.get(cle, [])):
                faux = copy.deepcopy(mpd)
                faux["tables"][i][cle][n]["justifie_par"] = ["RG-999"]
                assert [y for y in coherence.fidelite(MCD, DICO, faux) if x["nom"] in y and "RG-999" in y], x["nom"]
                vus += 1
    assert vus > 10


def test_maximum_chiffre_renvoie_vers_sa_contrainte():
    c = cas(1, "REL-002", {})
    c["viole"]["nature"] = "maximum"
    with pytest.raises(ValueError, match="`contrainte`.*CTR-007"):
        refus.Raisons(dialectes.charger("postgresql"), construire(), MCD).attendues(c)


def test_lien_vers_une_ligne_d_une_autre_table():
    pb = donnees.controler(construire(), MCD, {"lignes": CAS["preparation"] + [pret("P-0001", "s")]})
    assert len(pb) == 1 and "s est une ligne de service" in pb[0] and "REL-001 attend une ligne de exemplaire" in pb[0], pb


@pytest.mark.parametrize("cas_, sans", [
    ([], {"CTR-001", "CTR-002", "CTR-003"}), ([{"element": "CTR-001"}], {"CTR-002", "CTR-003"}), ([{"element": "CTR-001"}, {"element": "CTR-002"}], {"CTR-003"}),
    ([None], {"CTR-001", "CTR-002"})])
def test_contrainte_sans_cas_refuse(cas_, sans):
    """CTR-001 et CTR-002 portent la même règle : un seul cas refusé ne vérifie pas les deux."""
    contraintes = [ctr(1, "a"), ctr(2, "b"), {**ctr(3, "c"), "justifie_par": ["RG-002"]}]
    liste = [{**cas(n, "x"), "viole": {"nature": "contrainte", **v}} if v else {**cas(n, None), "attendu": "refuse", "justifie_par": ["RG-001", "RG-002"]}
             for n, v in enumerate(cas_)]
    assert {x.split()[0] for x in controles.contraintes_sans_cas(contraintes, liste)} == sans


# --- ce que l'utilisateur lit ------------------------------------------------------------------------
def test_phrases_du_dessin_et_des_exports():
    mpd = construire()
    regles = dessin.regles(next(t for t in mpd["tables"] if t["nom"] == "pret"))
    for x in ("Unique : exemplaire_id si etat = en cours", "Maximum : 2 lignes au plus par adherent_id, si etat = en cours",
              "Contrôle : si etat = rendu ou archivé : rendu_le obligatoire", "Contrôle : si etat = en cours : rendu_le vide",
              "Contrôle : si suspendu_le est rempli : adherent_id obligatoire", "Contrôle : adherent_id, service_id : exactement un rempli",
              "Contrôle : reference de la forme P-{chiffre:4} ou {majuscule:2}/{alphanumerique:3}"):
        assert x in regles, regles
    texte = exports.dbml(mpd, lambda c: "x")
    lignes = {x.split('"')[1]: x for x in texte.split('Table "pret"')[1].split("indexes")[0].splitlines() if x.strip().startswith('"')}
    assert "unique" in lignes["reference"] and "unique" not in lignes["exemplaire_id"]
    assert "{chiffre:4}" in texte
    # Une unicité sous condition ne fait pas un lien « un pour un ».
    (lien,) = [f for f in exports._liens(mpd) if f["colonnes"] == ["exemplaire_id"] and f["enfant"] == "pret"]
    assert lien["un"] is False


def test_jetons():
    assert jetons("F{chiffre:2}{texte}") == [("", "F"), ("chiffre", 2), ("texte", 1)]


@pytest.mark.parametrize("base_", ["flottant", "json", "date_heure_fuseau"])
def test_un_type_recent_obligatoire_a_des_valeurs(base_):
    """Sans elles, la preuve de tout modèle qui l'emploie s'arrêtait sur une erreur."""
    assert len(valeurs.candidats({"nom": "x", "type": {"base": base_, "longueur": None, "precision": None, "echelle": None}}, [])) > 3


def test_phrases_du_dossier():
    p = dossier.Projet.__new__(dossier.Projet)
    p.associations, p.porteurs = MCD["associations"], {}
    p.noms = {x["id"]: x["nom"] for x in MCD["entites"] + MCD["associations"] + DICO["donnees"]}
    assert [p.contrainte(c) for c in MCD["contraintes"][1:]] == [
        "quand état vaut « rendu », « archivé » : rendu le obligatoire", "quand état vaut « en cours » : rendu le sans valeur",
        "EMPRUNTER, AFFECTER : un et un seul", "référence : de la forme P-{chiffre:4} ou {majuscule:2}/{alphanumerique:3}",
        "jamais deux fois la même valeur pour SORTIR, quand état vaut « en cours »",
        "EMPRUNTER : au plus 2 liens par ADHÉRENT, quand état vaut « en cours »", "sorti le : au moins 2020-01-01 et au plus 2030-12-31",
        "jamais deux fois la même valeur pour RÉSERVER (EXEMPLAIRE) + rang", "quand suspendu le est rempli : EMPRUNTER obligatoire"]


@pytest.mark.parametrize("moteur, attendu_", [("sqlserver", "1205"), ("mysql", "1213"), ("postgresql", "READ COMMITTED"), ("oracle", "non prouvé")])
def test_les_ajouts_simultanes_sont_annonces(moteur, attendu_):
    avert = construire(moteur={"nom": moteur, "saisi": None, "version": None})["avertissements"]
    assert any("nombre maximum de liens" in x and attendu_ in x for x in avert)
    assert any("en un seul UPDATE" in x for x in avert) == (moteur == "mysql")


def test_echange_en_une_instruction(d, base):  # noqa: F811
    """Deux éléments pleins échangent un lien : juste à la fin, mais MySQL juge chaque ligne au passage, et on le dit."""
    mpd = construire()
    assert base.executer(d.generer(mpd)) == []
    t = exemples.Traducteur(d, mpd)
    sql = [t.etape(e) for e in [*CAS["preparation"], pret("P-0001"), pret("P-0002", "e2"), pret("P-0003", "e3", REL_002="a2"), pret("P-0004", "e4", REL_002="a2")]]
    q, un = d.citer, d.litteral("P-0001", "texte")
    sql.append(f"UPDATE {q('pret')} SET {q('adherent_id')} = CASE WHEN {q('reference')} = {un} THEN {t._ref('a2', 'id')} ELSE {t._ref('a1', 'id')} END "
               f"WHERE {q('reference')} IN ({un}, {d.litteral('P-0003', 'texte')})")
    assert (base.jouer(sql) is None) == (d.NOM != "mysql")


def test_exclusions_sous_le_dessin_du_modele():
    assert "Contrainte XT entre EMPRUNTER, AFFECTER : un et un seul" in dessin.conceptuel("x", MCD, DICO, "merise")
    assert "Contrainte entre EMPRUNTER, AFFECTER : un et un seul" in dessin.conceptuel("x", MCD, DICO, "uml")
