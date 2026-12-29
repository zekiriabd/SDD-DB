"""Données calculées par la base, et historique d'une valeur."""
import copy
from decimal import Decimal

import pytest

from moteur import calcul, coherence, controles, dessin, donnees, dossier, exemples, exports, mld, page_mpd, preuves, refus, valeurs
from moteur.dialectes.base import attendu, ecarts
from test_contraintes import REGLES, att, ctr, ent, rel
from test_dialectes import base, d  # noqa: F401
from test_parcours import DICO as DICO_PROJET, cadrer, ecrire, extraire, p  # noqa: F401


def op(operation, *termes):
    return {"operation": operation, "termes": list(termes)}


HT = op("produit", "ATT-002", "ATT-003")
NET = op("produit", "ATT-002", op("difference", "ATT-003", "ATT-004"), 0.35)
MARGE = op("somme", op("difference", "ATT-003", "ATT-004", "ATT-007"), 10)


def argent(i, nom, **k):
    return att(i, nom, "decimal", precision=10, echelle=2, **k)


def calculee(i, nom, e, type_="decimal", **k):
    return {**att(i, nom, type_, **({"precision": 20, "echelle": 2} if type_ == "decimal" else {}), **k), "calculee": True, "calcul": e}


def monde(*contraintes):
    dico = {"donnees": [att(1, "numéro"), att(2, "quantité", "entier"), argent(3, "prix"), argent(4, "remise", obligatoire=False),
                        calculee(5, "montant", HT), calculee(6, "net", NET, obligatoire=False), att(7, "frais", "grand_entier"),
                        calculee(8, "marge", MARGE, obligatoire=False), calculee(9, "unités", op("somme", "ATT-002", "ATT-007"), "grand_entier"),
                        att(10, "état", valeurs=["ouvert", "clos"])]}
    mcd = {"entites": [ent(1, "LIGNE", *(f"ATT-{i:03}" for i in range(1, 11)), ident=["ATT-001"])], "associations": [],
           "contraintes": list(contraintes)}
    return mcd, dico


BORNES = [ctr(1, "intervalle", attribut="ATT-005", min=5, max=1000), ctr(2, "comparaison", gauche="ATT-006", operateur="<=", droite="ATT-005"),
          ctr(3, "verrou", attribut="ATT-010", valeurs=["clos"], cible="ENT-001")]


def construire(mcd, dico, **decisions):
    mpd = mld.construire(dico, REGLES, mcd, {**controles.ESSAI, **decisions})
    assert controles.schema("mcd", mcd) == [] and controles.schema("mpd-relationnel", mpd) == []
    return mpd


def ligne(alias, q, prix, remise=None, etat="ouvert", **k):
    return {"inserer": "ENT-001", "alias": alias, "valeurs": {"ATT-001": alias, "ATT-002": q, "ATT-003": prix, "ATT-004": remise, "ATT-007": 1,
                                                              "ATT-010": etat, **{c.replace("_", "-"): v for c, v in k.items()}}}


def cas(i, viole, *etapes):
    return {"id": f"CAS-{i:03}", "phrase": f"cas {i}", "attendu": "refuse" if viole else "accepte", "justifie_par": ["RG-001"],
            **({"viole": {"nature": "contrainte", "element": viole}} if viole else {}), "etapes": list(etapes)}


CAS = {"preparation": [], "cas": [
    cas(1, None, ligne("a", 10, 100, 1), {"modifier": "a", "valeurs": {"ATT-002": 9}}), cas(2, "CTR-001", ligne("a", 11, 100)),
    cas(3, "CTR-001", ligne("a", 1, 4.99)), cas(4, "CTR-001", ligne("a", 10, 100), {"modifier": "a", "valeurs": {"ATT-003": 100.01}}),
    cas(5, "CTR-002", ligne("a", 1, 10, -90)), cas(6, None, ligne("a", 1, 5, etat="clos")),
    cas(7, "CTR-003", ligne("a", 1, 10, etat="clos"), {"modifier": "a", "valeurs": {"ATT-002": 2}})]}
DECISIONS = [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}]


# --- sur une vraie base --------------------------------------------------------------------------
@pytest.mark.parametrize("decisions", DECISIONS, ids=["defaut", "pascal", "uuid"])
def test_structure_cas_et_preuves(d, base, decisions):  # noqa: F811
    mcd, dico = monde(*BORNES)
    mpd = construire(mcd, dico, **decisions)
    assert coherence.fidelite(mcd, dico, mpd, {**controles.ESSAI, **decisions}) == []
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    raisons = refus.Raisons(d, mpd, mcd)
    assert exemples.verifier(base, exemples.instructions(d, mpd, CAS), raisons) == ([], [])
    g = preuves.generer(d, mpd, mcd, dico)
    assert preuves.jouer(base, g.cas, raisons) == ([], []) and g.non_prouves == []
    assert sum(c["attendu"] == "accepte" for c in g.cas) == 4


@pytest.mark.parametrize("q, prix, remise", [(1, 0.1, 0), (3, 1.15, 0.05), (7, 2.33, 1.02), (1, -0.1, 0), (3, 0.05, 0.2), (2147483647, 99999.99, None)])
def test_la_base_calcule_comme_le_moteur(d, base, q, prix, remise):  # noqa: F811
    """Arrondi d'une moitié, nombre négatif, produit plus grand qu'un entier, valeur vide."""
    mcd, dico = monde()
    mpd = construire(mcd, dico)
    assert base.executer(d.generer(mpd)) == []
    t = exemples.Traducteur(d, mpd)
    sql = [t.etape(ligne("a", q, prix, remise))]
    table = mpd["tables"][0]
    prevue = valeurs.completer(table, {"quantite": q, "prix": prix, "remise": remise, "frais": 1})
    for c in (c["nom"] for c in table["colonnes"] if c.get("calcul")):
        v = "IS NULL" if prevue[c] is None else f"= {Decimal(prevue[c]):f}"
        sql.append(f"UPDATE {t._table(table)} SET {d.citer('quantite')} = {d.citer('quantite')} WHERE {d.citer(c)} {v}")
    assert base.jouer(sql) is None, prevue


def test_entier_calcule_au_dela_de_2_puissance_53(d, base):  # noqa: F811
    """Un flottant perdrait la dernière unité : la preuve chercherait une autre valeur que celle de la base."""
    dico = {"donnees": [att(1, "numéro"), att(2, "quantité", "grand_entier"), calculee(3, "total", op("somme", "ATT-002", 9007199254740993), "grand_entier"),
                        calculee(4, "double", op("produit", "ATT-002", 9007199254740993), "grand_entier")]}
    mcd = {"entites": [ent(1, "LIGNE", "ATT-001", "ATT-002", "ATT-003", "ATT-004", ident=["ATT-001"])], "associations": [], "contraintes": []}
    mpd = construire(mcd, dico)
    assert base.executer(d.generer(mpd)) == []
    g = preuves.generer(d, mpd, mcd, dico)
    assert preuves.jouer(base, g.cas, refus.Raisons(d, mpd, mcd)) == ([], []) and g.non_prouves == []


def test_une_autre_formule_se_voit(d, base):  # noqa: F811
    mcd, dico = monde()
    mpd = construire(mcd, dico)
    faux = copy.deepcopy(mpd)
    next(c for c in faux["tables"][0]["colonnes"] if c["nom"] == "montant")["calcul"]["operation"] = "somme"
    assert base.executer(d.generer(faux)) == []
    assert ["montant" in x for x in ecarts(attendu(d, mpd), base.lire())] == [True]
    pb, _ = preuves.jouer(base, preuves.generer(d, mpd, mcd, dico).cas, refus.Raisons(d, mpd, mcd))
    assert len(pb) == 1 and "autre valeur" in pb[0]


# --- sans base -----------------------------------------------------------------------------------
def test_calcul_exact():
    c = {"calcul": calcul.remplacer(NET, lambda i: {"colonne": i, "base": "decimal"}), "type": {"base": "decimal", "echelle": 2}}
    v = {"ATT-002": Decimal(1), "ATT-003": Decimal("0.1"), "ATT-004": Decimal(0)}
    assert calcul.arrondi(calcul.evaluer(c["calcul"], v.get), c["type"]) == Decimal("0.04")      # 0.035
    assert calcul.evaluer(c["calcul"], {**v, "ATT-004": None}.get) is None
    assert calcul.lisible(NET) == "ATT-002 × (ATT-003 − ATT-004) × 0.35"


def test_avertissements_et_ecriture_interdite():
    mcd, dico = monde()
    mpd = construire(mcd, dico)
    texte = " | ".join(mpd["avertissements"])
    assert "ligne.montant : calculée par la base, quantite × prix" in texte and "vide dès qu'une donnée manque, arrondie à 2 décimales" in texte
    pb = donnees.controler(mpd, mcd, {"lignes": [ligne("a", 1, 10, ATT_005=10)]})
    assert len(pb) == 1 and "calculée par la base" in pb[0]


@pytest.mark.parametrize("c", CAS["cas"], ids=lambda c: c["id"])
def test_jeu_de_demonstration(c):
    mcd, dico = monde(*BORNES)
    pb = [x for x in donnees.controler(construire(mcd, dico), mcd, {"lignes": c["etapes"]}) if not x.startswith("couverture")]
    assert len(pb) == (c["attendu"] == "refuse"), pb


def test_non_placee_ou_sans_calcul():
    mcd, dico = monde()
    mcd["entites"][0]["attributs"].remove("ATT-005")
    mpd = construire(mcd, dico)
    assert any("ATT-005 montant" in x and "quantité × prix" in x for x in mpd["hors_base"])
    for a in dico["donnees"]:
        a.pop("calcul", None)
    mpd = construire(mcd, dico)
    assert not any("ATT-005" in x for x in mpd["hors_base"]) and not any("calcul" in c for c in mpd["tables"][0]["colonnes"])


@pytest.mark.parametrize("change, message", [
    ({"calculee": False}, "n'est pas calculée"), ({"figee": True}, "figée"), ({"defaut": 1}, "pas de valeur par défaut"), ({"type": "texte"}, "pas un type texte"),
    ({"type": "entier"}, "2 décimales"), ({"calcul": op("somme", 1, 2)}, "ne lit aucune donnée"), ({"calcul": op("somme", "ATT-002", op("somme", 1, 2))}, "ne lit aucune donnée"),
    ({"calcul": op("somme", "ATT-002", "ATT-099")}, "inconnue ATT-099"), ({"calcul": op("somme", "ATT-002", "ATT-005")}, "elle-même calculée"),
    ({"calcul": op("somme", "ATT-002", "ATT-008")}, "elle-même calculée"), ({"calcul": op("somme", "ATT-002", "ATT-001")}, "de type texte"),
    ({"calcul": op("somme", "ATT-002", "ATT-004")}, "facultative"), ({"calcul": op("produit", "ATT-003", "ATT-003", "ATT-003", "ATT-003")}, "38")])
def test_calcul_refuse(p, change, message):  # noqa: F811
    mcd, dico = monde()
    dico["donnees"][4].update(change)
    par_id = {a["id"]: a for a in dico["donnees"]}
    pb = calcul.defauts(par_id["ATT-005"], par_id)
    assert len(pb) == 1 and message in pb[0]
    with pytest.raises(ValueError, match=message):
        mld.construire(dico, REGLES, mcd, controles.ESSAI)


def test_autre_table_refusee():
    mcd, dico = monde()
    mcd["entites"][0]["attributs"].remove("ATT-003")
    mcd["entites"].append(ent(2, "PRODUIT", "ATT-003"))
    with pytest.raises(ValueError, match="n'est pas dans la table ligne"):
        mld.construire(dico, REGLES, mcd, controles.ESSAI)


@pytest.mark.parametrize("c", [ctr(1, "unique", attributs=["ATT-005"]), ctr(1, "exclusion", elements=["ATT-004", "ATT-006"], mode="au_plus_un"),
                               ctr(1, "condition", si={"attribut": "ATT-006", "vide": True}, vides=["ATT-004"])], ids=lambda c: c["type"])
def test_usages_refuses(c):
    with pytest.raises(ValueError, match="une donnée calculée n'accepte"):
        construire(*monde(c))
    with pytest.raises(ValueError, match="une donnée calculée n'accepte"):
        construire(*monde(), index=[{"table": "ENT-001", "attributs": ["ATT-005"], "raison": "tri"}])


def test_fidelite_voit_un_calcul_change():
    mcd, dico = monde()
    for change in (lambda c: c.pop("calcul"), lambda c: c["calcul"].update(operation="somme"), lambda c: c["calcul"]["termes"].reverse()):
        mpd = construire(mcd, dico)
        change(next(c for c in mpd["tables"][0]["colonnes"] if c["nom"] == "montant"))
        assert any("calcul différent" in x for x in coherence.fidelite(mcd, dico, mpd))


def test_controle_du_dictionnaire(p):  # noqa: F811
    dico = copy.deepcopy(DICO_PROJET)
    cadrer(p), extraire(p)
    a = dico["donnees"][2]
    a.update(calculee=True, type="entier", defaut=None, calcul=op("somme", dico["donnees"][0]["id"], 1))
    ecrire(p, "dictionnaire", dico)
    assert any("le calcul lit" in x for x in controles.extraction(p))
    a["calcul"] = {"operation": "quotient", "termes": ["ATT-001", 2]}
    ecrire(p, "dictionnaire", dico)
    assert any("dictionnaire.json" in x for x in controles.extraction(p))


def test_affichage():
    mpd = construire(*monde())
    assert "calculée : quantite × prix" in exports.dbml(mpd, dessin.type_de("postgresql"))
    assert "= quantite × prix" in dessin.physique("p", mpd, {**controles.ESSAI, "moteur": {"nom": "postgresql", "version": "18"}}, {"moteur": "postgresql", "verdict": "teste", "cas_joues": 0, "raison": "", "problemes": []}, "x")
    assert page_mpd._defaut(mpd["tables"][0]["colonnes"][5]) == "calculée, quantite × prix"
    assert any("ATT-002 × ATT-003" in x for x in dossier.nature(monde()[1]["donnees"][4]))


def test_une_donnee_calculee_se_reconnait_partout():
    mcd, dico = monde()
    mpd = construire(mcd, dico)
    assert "montant (calculée)" in dessin.conceptuel("x", mcd, dico, "merise") and "prix (calculée)" not in dessin.conceptuel("x", mcd, dico, "merise")
    assert "/ montant : decimal" in dessin.conceptuel("x", mcd, dico, "uml")
    for texte in (exports.mermaid(mpd, lambda c: "x"), exports.plantuml(mpd, lambda c: "x")):
        assert {x.split()[1 if "erDiagram" in texte else 0 if x.split()[0] != "*" else 1] for x in texte.splitlines() if "calculée" in x} == {
            "montant", "net", "marge", "unites"}, texte


def test_precision_par_defaut_d_un_calcul_dans_les_hypotheses(p):  # noqa: F811
    mcd, dico = monde()
    for a in dico["donnees"][4:6]:
        a.pop("precision"), a.pop("echelle")
    mcd["entites"][0]["attributs"].remove("ATT-006")
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", {**DICO_PROJET, **dico}), ecrire(p, "mcd", mcd)
    texte = "\n".join(dossier._hypotheses(dossier.Projet(p)))
    assert "ATT-005" in texte and "Précision non décidée" in texte and "ATT-006" not in texte, "ATT-006 n'est pas placée"


# --- historique d'une valeur : le patron du guide --------------------------------------------------
HISTORIQUE = {"donnees": [att(1, "code"), att(2, "début", "date"), att(3, "fin", "date", obligatoire=False), argent(4, "prix")]}
TARIF = {**ent(2, "TARIF", "ATT-002", "ATT-003", "ATT-004"), "identifiant": {"nature": "relatif", "attributs": ["ATT-002"], "relatif_a": ["ENT-001"]}}
SUIVI = {"entites": [ent(1, "PRODUIT", "ATT-001", ident=["ATT-001"]), TARIF], "associations": [rel(1, "TARIFER", ("ENT-002", "1,1"), ("ENT-001", "0,n"))],
         "contraintes": [ctr(1, "comparaison", gauche="ATT-003", operateur=">", droite="ATT-002"),
                         ctr(2, "unique", attributs=["REL-001"], si={"attribut": "ATT-003", "vide": True})]}


def tarif(alias, debut, fin=None):
    return {"inserer": "ENT-002", "alias": alias, "valeurs": {"ATT-002": debut, "ATT-003": fin, "ATT-004": 10, "REL-001": "x"}}


def test_historique(d, base):  # noqa: F811
    mpd = construire(SUIVI, HISTORIQUE)
    assert coherence.fidelite(SUIVI, HISTORIQUE, mpd) == [] and base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    essais = {"preparation": [{"inserer": "ENT-001", "alias": "x", "valeurs": {"ATT-001": "X"}}], "cas": [
        cas(1, None, tarif("a", "2026-01-01"), {"modifier": "a", "valeurs": {"ATT-003": "2026-02-01"}}, tarif("b", "2026-02-01")),
        cas(2, "CTR-002", tarif("a", "2026-01-01"), tarif("b", "2026-02-01")), cas(3, "CTR-001", tarif("a", "2026-01-01", "2026-01-01"))]}
    raisons = refus.Raisons(d, mpd, SUIVI)
    assert exemples.verifier(base, exemples.instructions(d, mpd, essais), raisons) == ([], [])
    g = preuves.generer(d, mpd, SUIVI, HISTORIQUE)
    assert preuves.jouer(base, g.cas, raisons) == ([], []) and g.non_prouves == []
