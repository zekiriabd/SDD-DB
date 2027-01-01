"""Plan des documents : propositions, décisions refusées, construction du schéma neutre, bornes et lectures."""
import copy
import json
from pathlib import Path

import pytest

from moteur import coherence_documents, controles, documents
from moteur.plan_documents import Plan
from test_contraintes import att, ctr, ent, rel
from test_specialisations import herite, spe
from test_specialisations import monde as sous_types

pytestmark = pytest.mark.usefixtures("sans_traducteur", "noms_courts")
ATTENDU = json.loads((Path(__file__).parent / "nosql" / "commandes.json").read_text(encoding="utf-8"))
MONGO = {"nom": "mongodb", "saisi": None, "version": "8.0"}


def lec(i, depuis, donnees, filtre=(), tri=()):
    return {"id": f"LEC-{i:03}", "phrase": f"lecture {i}", "depuis": depuis, "donnees": list(donnees),
            "filtre": [{"donnee": a, "operateur": op, **({} if op in ("vide", "non_vide") else {"valeur": v})} for a, op, v in filtre],
            "tri": [{"donnee": a, "sens": s} for a, s in tri]}


def lien(association, forme, **k):
    return {"association": association, "forme": forme, **k}


def copie(donnee, dans, par, mise_a_jour="differee"):
    return {"donnee": donnee, "dans": dans, "par": par, "mise_a_jour": mise_a_jour, "justification": "essai"}


def decisions(*liens, copies=(), **k):
    return {**documents.ESSAI, "moteur": MONGO, "exports": [], "choix_par_defaut": [], "documents": {"liens": list(liens), "copies": list(copies)}, **k}


def construire(mcd, dico, dec, lectures=(), famille="document"):
    mpd = documents.construire(dico, {"regles": []}, mcd, {"lectures": list(lectures)}, dec, famille)
    assert controles.schema("mpd-documents", mpd) == []
    assert coherence_documents.fidelite(mcd, dico, mpd, dec, {"lectures": list(lectures)}, famille) == []
    return mpd


def refus(mcd, dico, *liens, famille="document", **k):
    pb = documents.defauts(dico, {"regles": []}, mcd, {"lectures": []}, decisions(*liens, **k), famille, [])
    return " | ".join(pb)


def monde(pattes_x="0,n", pattes_y="1,1", atts=(), identifiant=None, plus=(), contraintes=()):
    """X (ENT-001) et Y (ENT-002), reliés par REL-001."""
    dico = {"donnees": [att(1, "nom x"), att(2, "nom y"), att(3, "note", "entier"), att(4, "nom z"), att(5, "nom t")]}
    y = ent(2, "Y", "ATT-002")
    mcd = {"entites": [ent(1, "X", "ATT-001", ident=["ATT-001"]), {**y, "identifiant": identifiant or y["identifiant"]}],
           "associations": [rel(1, "LIER", ("ENT-001", pattes_x), ("ENT-002", pattes_y), atts=atts)], "contraintes": list(contraintes)}
    for x in plus:
        mcd["entites" if x["id"].startswith("ENT") else "associations"].append(x)
    return mcd, dico


RELATIF = {"nature": "relatif", "relatif_a": ["ENT-001"], "attributs": ["ATT-002"]}
METIER = {"nature": "metier", "attributs": ["ATT-002"]}


# --- l'exemple de la conception -------------------------------------------------------
def commandes():
    types = {}
    for c in ATTENDU["collections"]:
        for _, x in documents.parcourir(c["champs"]):
            if x["nature"] == "donnee":
                types[x["origine"]] = x
    dico = {"donnees": [att(int(i[4:]), x["nom"], x["type"]["base"], **{k: v for k, v in x["type"].items() if k != "base"},
                            obligatoire=x["obligatoire"], defaut=(x["defaut"] or {}).get("valeur"), definition=x["commentaire"])
                        for i, x in sorted(types.items())]}
    def e(i, nom, *a, ident):
        c = next((c for c in ATTENDU["collections"] if c["origine"] == f"ENT-{i:03}"), None)
        return {**ent(i, nom, *(f"ATT-{n:03}" for n in a), ident=[f"ATT-{ident:03}"]), "definition": c["commentaire"] if c else "Lignes de la commande"}
    ligne = e(3, "LIGNE", 18, 12, 16, ident=18)
    ligne["identifiant"] = {"nature": "relatif", "relatif_a": ["ENT-002"], "attributs": ["ATT-018"]}
    mcd = {"entites": [e(1, "CLIENT", 1, 2, 3, 4, ident=1), e(2, "COMMANDE", 14, 15, 10, 11, ident=14), ligne,
                       e(4, "PRODUIT", 5, 6, 7, 8, 9, ident=5), e(5, "FACTURE", 17, 13, ident=17)],
           "associations": [rel(1, "PASSER", ("ENT-001", "0,n"), ("ENT-002", "1,1")), rel(2, "CONTENIR", ("ENT-002", "1,n"), ("ENT-003", "1,1")),
                            rel(3, "PORTER SUR", ("ENT-003", "1,1"), ("ENT-004", "0,n")), rel(4, "FACTURER", ("ENT-002", "0,1"), ("ENT-005", "1,1"))],
           "contraintes": [
               ctr(1, "intervalle", attribut="ATT-011", min=0, max=20), ctr(2, "intervalle", attribut="ATT-009", min=0, max=None),
               ctr(3, "transitions", attribut="ATT-010", initiales=["brouillon"], transitions=[
                   ["brouillon", "validée"], ["brouillon", "annulée"], ["validée", "expédiée"], ["validée", "annulée"]]),
               ctr(4, "verrou", attribut="ATT-013", valeurs=["validée"], cible="ENT-005"),
               ctr(5, "intervalle", attribut="ATT-012", min=0, max=None, min_exclu=True)]}
    for c, rg in zip(mcd["contraintes"], (["RG-011"], ["RG-007"], ["RG-005", "RG-006"], ["RG-010"], ["RG-003"])):
        c["justifie_par"] = rg
    lectures = [lec(1, "ENT-002", ["ATT-014", "ATT-002", "ATT-012", "ATT-006"], [("ATT-014", "=", "C1")]),
                lec(2, "ENT-002", ["ATT-014"], [("ATT-001", "=", "1")], [("ATT-015", "decroissant")]),
                lec(3, "ENT-004", ["ATT-005"], tri=[("ATT-005", "croissant")]), lec(4, "ENT-001", ["ATT-002"], [("ATT-001", "=", "1")])]
    dec = decisions(lien("REL-001", "referencer"), lien("REL-002", "imbriquer", dans="ENT-002", max=200, nom="lignes"),
                    lien("REL-003", "referencer"), lien("REL-004", "referencer"),
                    copies=[copie("ATT-002", "ENT-002", "REL-001"), copie("ATT-006", "ENT-003", "REL-003")],
                    index=[{"table": "ENT-002", "attributs": ["REL-001", "ATT-015"],
                            "justification": "LEC-002 : commandes d'un client, les plus récentes d'abord"}])
    return mcd, dico, dec, lectures


def epure(x):
    """Sans les niveaux de garantie, inconnus tant qu'aucun traducteur n'existe, ni les textes libres."""
    if isinstance(x, dict):
        return {k: epure(v) for k, v in x.items() if k not in ("garantie", "commentaire", "remarque", "justifie_par")}
    return [epure(v) for v in x] if isinstance(x, list) else x


def par_nom(l):
    return sorted(epure(l), key=lambda x: x["nom"])


def test_l_exemple_de_la_conception():
    mpd = construire(*commandes())
    for a, b in zip(mpd["collections"], ATTENDU["collections"], strict=True):
        assert par_nom(a["regles"]) == par_nom(b["regles"])
        assert epure({**a, "regles": 0}) == epure({**b, "regles": 0})
    assert epure(mpd["lectures"]) == epure(ATTENDU["lectures"])
    assert mpd["garanties"] == {"moteur": "mongodb", **{k: None for k in documents.GARANTIES}, "transaction": None}


@pytest.mark.parametrize("nom, reserve, autre", [("mongodb", "`_id` est cette valeur", "findOneAndUpdate"), ("dynamodb", "attribute_not_exists", "ConditionCheck"),
                                                 ("firestore", "l'identifiant est tiré de cette valeur", "dans la transaction de l'écriture"),
                                                 ("autre", "la clé est cette valeur", "refuser si un autre le change")])
def test_le_conseil_tient_a_deux_ecritures_simultanees(nom, reserve, autre):
    c = documents.Constructeur.__new__(documents.Constructeur)
    c.moteur = nom
    regle = {"type": "maximum", "portee": "collection", "chemin": "x_id"}
    assert reserve in c.conseil("unique") and autre in c.conseil("autre")
    assert "compteur" in c.conseil_regle({"nom": "x"}, regle) and "compteur" not in c.conseil_regle({"nom": "x"}, {**regle, "portee": "liste"})
    verrou = {"type": "verrou", "condition": {"collection": "y"}}
    assert autre in c.conseil_regle({"nom": "x"}, verrou) and autre not in c.conseil_regle({"nom": "y"}, verrou).replace("dans la transaction qui l'écrit", "")
    assert ("conditionnelle" in c.conseil_regle({"nom": "x"}, {"type": "transitions"})) == (nom != "firestore")


@pytest.mark.parametrize("nom, a_part, limite", [("mongodb", "collection à part", "avec `upsert`"), ("firestore", "collection à part", "après l'avoir lu"),
                                                 ("dynamodb", "table à part", "absent ou sous le maximum")])
def test_un_compteur_va_a_part_augmente_et_diminue(nom, a_part, limite):
    """Les fichiers livrés refusent un champ inconnu : un compteur dans l'élément désigné ne s'écrirait pas. Jamais diminué, il bloquerait tout."""
    mcd, dico, dec, lectures = commandes()
    mcd["contraintes"].append(ctr(6, "maximum", association="REL-001", max=5, si={"attribut": "ATT-010", "valeurs": ["brouillon"]}))
    mpd = construire(mcd, dico, {**dec, "moteur": {"nom": nom, "saisi": None, "version": None}}, lectures, "cle_valeur" if nom == "dynamodb" else "document")
    dit, = [h for h in mpd["hors_base"] if h.startswith("mx_commande_client_id (")]
    assert a_part in dit and limite in dit and "créée par l'application" in dit and "{" not in dit
    assert "commence à compter (création, changement de client_id ou de statut_commande)" in dit
    assert "le diminuer quand il cesse de compter (suppression, changement de client_id ou de statut_commande)" in dit


@pytest.mark.parametrize("nom, lien_, suppression", [
    ("mongodb", "son verrou", "modifier d'abord le verrou"), ("dynamodb", "ne vise qu'une fois un même élément", "compteur des liens"),
    ("firestore", "le lire dans la transaction", "programme serveur"), ("autre", "refuser si un autre", "compteur des liens")])
def test_lier_et_supprimer_au_meme_moment(nom, lien_, suppression):
    mcd, dico = monde()
    dec = decisions(lien("REL-001", "referencer"), moteur=moteur(nom) | ({"saisi": "X"} if nom == "autre" else {}))
    dits = construire(mcd, dico, dec, famille="cle_valeur" if nom == "dynamodb" else "document")["hors_base"]
    assert lien_ in next(h for h in dits if "désigné existe" in h) and "en y modifiant un champ" not in " ".join(dits)
    dit, = [h for h in dits if h.startswith("Supprimer dans x : ")]
    assert "laisse passer un lien ajouté entre-temps" in dit and suppression in dit


@pytest.mark.parametrize("resultat, suite", [
    (None, " ; d'après la documentation, non essayé"), ({"verdict": "non_teste"}, " ; d'après la documentation, non essayé"),
    ({"verdict": "echec"}, " ; d'après la documentation, non prouvé : l'essai a échoué"), ({"verdict": "teste", "support": "base"}, ""),
    ({"verdict": "teste", "support": "emulateur"}, " ; essayé sur l'émulateur officiel, pas sur le service")])
def test_une_garantie_dit_d_ou_elle_vient(resultat, suite):
    for g in ("base", "client"):
        assert documents.niveau_en_clair(g, resultat) == documents.NIVEAUX[g] + suite
    for g in ("structure", "application", None):
        assert documents.niveau_en_clair(g, resultat) == documents.NIVEAUX[g]


def test_deux_constructions_identiques():
    a, b = (json.dumps(construire(*commandes()), ensure_ascii=False) for _ in range(2))
    assert a == b


def test_le_modele_et_les_decisions_ne_sont_pas_modifies():
    entrees = commandes()
    avant = copy.deepcopy(entrees)
    construire(*entrees)
    assert entrees == avant


# --- ce que le moteur propose -----------------------------------------------------------
def propose(mcd, dico, lectures=(), ecrans=(), dec=None):
    return documents.propositions(dico, {"regles": []}, mcd, {"lectures": list(lectures)}, list(ecrans), dec)


def forme(mcd, dico, lectures=(), ecrans=(), n=0):
    x = propose(mcd, dico, lectures, ecrans)["liens"][n]
    return x["regle"], x["forme"], x.get("dans"), x["a_donner"]


Z = (ent(3, "Z", "ATT-004"),)
VERS_Y = (*Z, rel(2, "VISER", ("ENT-003", "1,1"), ("ENT-002", "0,n")))


@pytest.mark.parametrize("cas, attendu", [
    (monde(identifiant=RELATIF), ("P1", "imbriquer", "ENT-001", ["max"])),
    (monde(identifiant=RELATIF, plus=VERS_Y), ("P3", "referencer", None, [])),
    (monde(), ("P2", "imbriquer", "ENT-001", ["max"])),
    (monde(identifiant=METIER), ("P3", "referencer", None, [])),
    (monde("0,n", "0,1"), ("P3", "referencer", None, [])),
    (monde("0,1", "1,1"), ("P4", "imbriquer", "ENT-001", [])),
    (monde("0,1", "1,1", identifiant=METIER), ("P4", "referencer", None, [])),
    (monde("0,1", "1,1", plus=VERS_Y), ("P4", "referencer", None, [])),
    (monde("1,n", "0,n", atts=["ATT-003"]), ("P5", "imbriquer", "ENT-001", ["max"])),
    (monde("0,n", "0,n", atts=["ATT-003"]), ("P5", "collection", None, [])),
    (monde("0,n", "0,n"), ("P6", "collection", None, []))])
def test_forme_conseillee(cas, attendu):
    assert forme(*cas) == attendu


def test_p2_et_p5_selon_les_lectures():
    assert forme(*monde(), [lec(1, "ENT-002", ["ATT-002"])])[:2] == ("P3", "referencer")
    traverse = [lec(1, "ENT-002", ["ATT-001"])]
    assert forme(*monde("1,n", "0,n", atts=["ATT-003"]), traverse)[:3] == ("P5", "imbriquer", "ENT-002"), "du côté des lectures"


def test_p6_liste_du_cote_des_lectures():
    m = monde("0,n", "0,n")
    assert forme(*m, [lec(1, "ENT-002", ["ATT-001"])]) == ("P6", "referencer", "ENT-002", ["max"])
    assert forme(*m, [lec(1, "ENT-002", ["ATT-001"]), lec(2, "ENT-001", ["ATT-002"])])[1] == "collection"


def test_p7_trois_pattes_et_p8_reflexive():
    trois = rel(2, "TROIS", ("ENT-001", "0,n"), ("ENT-002", "0,n"), ("ENT-003", "0,n"))
    assert forme(*monde(plus=(*Z, trois)), n=1) == ("P7", "collection", None, [])
    boucle = rel(2, "SUIVRE", ("ENT-001", "0,1"), ("ENT-001", "0,n"))
    x = propose(*monde(plus=[boucle]))["liens"][1]
    assert (x["regle"], x["forme"]) == ("P8", "referencer") and "ne se contient pas lui-même" in x["raison"]


def test_raisons_tirees_des_ecrans_et_des_lectures():
    mcd, dico = monde(identifiant=RELATIF)
    mcd["entites"][0]["concept"], mcd["entites"][1]["concept"] = "CPT-001", "CPT-002"
    ecrans = [{"id": "ECR-001", "actions": [{"type": "creer", "concept": "CPT-001"}, {"type": "creer", "concept": "CPT-002"}]}]
    raison = propose(mcd, dico, [lec(3, "ENT-002", ["ATT-002"])], ecrans)["liens"][0]["raison"]
    assert "même écran (ECR-001)" in raison and "LEC-003" in raison and "plaide contre" in raison


def test_maximum_du_modele_repris_dans_la_proposition():
    m = monde(contraintes=[ctr(1, "maximum", association="REL-001", max=5)])
    x = propose(*m)["liens"][0]
    assert (x["max"], x["a_donner"]) == (5, []) and "CTR-001" in x["raison"]


def test_p9_copie_seulement_proposee():
    mcd, dico = monde(identifiant=METIER)
    l = [lec(1, "ENT-002", ["ATT-002", "ATT-001"], [("ATT-002", "=", "a")])]
    x, = propose(mcd, dico, l)["copies"]
    assert (x["regle"], x["donnee"], x["dans"], x["par"], x["lectures"]) == ("P9", "ATT-001", "ENT-002", "REL-001", ["LEC-001"])
    dec = decisions(lien("REL-001", "referencer"))
    sans = construire(mcd, dico, dec, l)
    assert sans["lectures"][0]["requetes"] == 2 and all(c["nature"] != "copie" for k in sans["collections"] for c in k["champs"])
    avec = construire(mcd, dico, decisions(lien("REL-001", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001")]), l)
    assert avec["lectures"][0]["requetes"] == 1
    assert propose(mcd, dico, l, dec=decisions(lien("REL-001", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001")]))["copies"] == []


def test_p10_egalites_puis_un_tri():
    mcd, dico, dec, lectures = commandes()
    x, = propose(mcd, dico, lectures, dec={**dec, "index": []})["index"]
    assert (x["table"], x["attributs"], x["lectures"]) == ("ENT-002", ["REL-001", "ATT-015"], ["LEC-002"])
    assert propose(mcd, dico, lectures, dec=dec)["index"] == []


# --- décisions refusées --------------------------------------------------------------------
IMBRIQUER = lien("REL-001", "imbriquer", dans="ENT-001", max=5)


@pytest.mark.parametrize("cas, liens, k, message", [
    (monde(), [], {}, "imbriquer, référencer ou collection à part ? Proposition (P2) : imbriquer dans X"),
    (monde(), [lien("REL-001", "imbriquer", dans="ENT-001")], {}, "sans maximum, la liste peut dépasser la taille"),
    (monde(), [lien("REL-001", "imbriquer", max=5)], {}, "précise `dans`"),
    (monde(), [lien("REL-001", "imbriquer", dans="ENT-009", max=5)], {}, "ENT-009 n'est pas un côté"),
    (monde(), [lien("REL-001", "imbriquer", dans="ENT-002", max=5)], {}, "ne peut pas vivre dans un seul"),
    (monde("0,n", "0,1"), [IMBRIQUER], {}, "peut exister sans X"),
    (monde(), [IMBRIQUER, IMBRIQUER], {}, "deux formes décidées"),
    (monde(), [IMBRIQUER, lien("REL-007", "referencer")], {}, "association inconnue REL-007"),
    (monde(), [lien("REL-001", "collection")], {}, "une collection à part ne servirait à rien"),
    (monde(), [lien("REL-001", "referencer", max=3)], {}, "`max` est sans effet"),
    (monde(), [lien("REL-001", "referencer", dans="ENT-001")], {}, "la référence va dans Y"),
    (monde("0,n", "0,n", atts=["ATT-003"]), [lien("REL-001", "referencer", dans="ENT-001", max=3)], {}, "porte des données"),
    (monde("0,n", "0,n"), [IMBRIQUER], {}, "ne porte aucune donnée"),
    (monde(contraintes=[ctr(1, "maximum", association="REL-001", max=3)]), [IMBRIQUER], {}, "CTR-001 n'en permet que 3"),
    (monde(plus=VERS_Y), [IMBRIQUER, lien("REL-002", "referencer")], {}, "lui faut sa propre adresse"),
    (monde(plus=(*Z, rel(2, "AUSSI", ("ENT-003", "0,n"), ("ENT-002", "1,1")))), [IMBRIQUER, lien("REL-002", "imbriquer", dans="ENT-003", max=2)],
     {}, "un élément n'a qu'une place"),
    (monde(plus=(*Z, rel(2, "SOUS", ("ENT-002", "0,n"), ("ENT-003", "1,1")))), [IMBRIQUER, lien("REL-002", "imbriquer", dans="ENT-002", max=2)],
     {}, "une liste dans une liste"),
    (monde("0,1", "1,1", plus=(rel(2, "RETOUR", ("ENT-002", "0,1"), ("ENT-001", "1,1")),)),
     [lien("REL-001", "imbriquer", dans="ENT-001"), lien("REL-002", "imbriquer", dans="ENT-002")], {}, "imbrications en boucle"),
    (monde(plus=[rel(2, "SUIVRE", ("ENT-001", "0,1"), ("ENT-001", "0,n"))]), [IMBRIQUER, lien("REL-002", "imbriquer", dans="ENT-001", max=2)],
     {}, "ne se contient pas lui-même"),
    (monde(), [IMBRIQUER], {"suppressions": [{"association": "REL-001", "action": "interdire"}]}, "supprimer un X supprime ce qu'il contient"),
    (monde(), [lien("REL-001", "referencer")], {"copies": [copie("ATT-002", "ENT-002", "REL-001")]}, "n'est pas atteinte par REL-001"),
    (monde(), [lien("REL-001", "referencer")], {"copies": [copie("ATT-009", "ENT-002", "REL-001")]}, "donnée inconnue"),
    (monde(), [lien("REL-001", "referencer")], {"copies": [copie("ATT-001", "ENT-002", "REL-001")] * 2}, "décidée deux fois"),
    (monde("0,n", "0,n"), [lien("REL-001", "referencer", dans="ENT-002", max=2)], {"copies": [copie("ATT-001", "ENT-002", "REL-001")]},
     "pas de place pour une copie"),
    (monde(), [IMBRIQUER], {"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}}, "un numéro automatique n'existe pas dans cette base"),
    (monde(), [IMBRIQUER], {"cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-002": "uuid"}}}, "pas de clé à lui"),
    (monde(identifiant=RELATIF), [lien("REL-001", "referencer")], {"cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-002": "metier"}}},
     "un seul champ peut servir de clé"),
    (monde(), [IMBRIQUER], {"cle_primaire": {"strategie": "natif", "exceptions": {}}, "moteur": {**MONGO, "nom": "dynamodb"}}, "« natif » demande"),
    (monde(), [IMBRIQUER], {"schema": "compta"}, "schema : sans objet"),
    (monde(), [IMBRIQUER], {"index": [{"table": "ENT-001", "attributs": ["ATT-001"], "justification": "x"}]}, "sert déjà cette recherche"),
    (monde(), [IMBRIQUER], {"index": [{"table": "ENT-001", "attributs": ["ATT-004"], "justification": "x"}]}, "ATT-004"),
    (monde(), [IMBRIQUER], {"colonnes_techniques": {"creation": {"tables": ["ENT-002"], "auteur": False}}}, "n'a pas sa propre collection")])
def test_decision_refusee(cas, liens, k, message):
    assert message in refus(*cas, *liens, **k)


@pytest.mark.parametrize("champ, valeur", [("type", "json"), ("type", "binaire"), ("calculee", True)])
def test_copie_impossible(champ, valeur):
    mcd, dico = monde()
    dico["donnees"][0][champ] = valeur
    mcd["entites"][0]["identifiant"] = {"nature": "technique", "attributs": []}
    assert "ne se recopie pas" in refus(mcd, dico, lien("REL-001", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001")])


def test_trop_de_profondeur():
    plus = (*Z, ent(4, "T", "ATT-005"), rel(2, "A", ("ENT-002", "0,1"), ("ENT-003", "1,1")), rel(3, "B", ("ENT-003", "0,1"), ("ENT-004", "1,1")))
    liens = [lien(f"REL-00{n}", "imbriquer", dans=f"ENT-00{n}") for n in (1, 2, 3)]
    assert "3 niveaux de profondeur, 2 au plus" in refus(*monde("0,1", plus=plus), *liens)


# --- construction ------------------------------------------------------------------------------
def champs(mpd, nom):
    return dict(documents.parcourir(next(c for c in mpd["collections"] if c["nom"] == nom)["champs"]))


def regles(mpd, type_):
    return [r for c in mpd["collections"] for r in c["regles"] if r["type"] == type_]


def test_association_en_collection():
    mpd = construire(*monde("0,n", "0,n", atts=["ATT-003"]), decisions(lien("REL-001", "collection")))
    c = next(c for c in mpd["collections"] if c["origine"] == "REL-001")
    assert [x["nom"] for x in c["champs"]] == ["note", "x_id", "y_id"] and c["uniques"][0]["champs"] == ["x_id", "y_id"]


def test_association_imbriquee():
    mpd = construire(*monde("1,n", "0,n", atts=["ATT-003"]), decisions(IMBRIQUER))
    x = champs(mpd, "x")["lier"]
    assert (x["min"], x["max"], x["cle"], x["obligatoire"]) == (1, 5, ["y_id"], True)
    assert [r["champs"] for r in regles(mpd, "cle_tableau")] == [["y_id"]]


def test_liste_de_references():
    mpd = construire(*monde("0,n", "1,n"), decisions(lien("REL-001", "referencer", dans="ENT-002", max=7)))
    x = champs(mpd, "y")["x_id"]
    assert (x["multiple"], x["max"], x["obligatoire"]) == (True, 7, True) and regles(mpd, "cle_tableau")[0]["champs"] == []


def test_identifiant_relatif_reference_et_un_un():
    mpd = construire(*monde(identifiant=RELATIF), decisions(lien("REL-001", "referencer")))
    assert [u["champs"] for c in mpd["collections"] for u in c["uniques"]] == [["nom_x"], ["x_id", "nom_y"]]
    mpd = construire(*monde("0,1", "1,1"), decisions(lien("REL-001", "referencer")))
    assert ["x_id"] in [u["champs"] for c in mpd["collections"] for u in c["uniques"]]


def test_cle_metier_natif_et_camel_case():
    dec = decisions(lien("REL-001", "referencer"), cle_primaire={"strategie": "natif", "exceptions": {"ENT-001": "metier"}}, nommage="camelCase")
    mpd = construire(*monde(), dec, [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a")]), lec(2, "ENT-002", ["ATT-001"])])
    x, y = mpd["collections"]
    assert x["cle"]["nature"] == "metier" and x["cle"]["origines"] == ["ATT-001"] and x["champs"] == [] and x["uniques"] == []
    assert y["cle"]["nature"] == "natif" and [c["nom"] for c in y["champs"]] == ["nomY", "xId"]
    assert y["champs"][1]["type"] == {"base": "texte", "longueur": 20, "precision": None, "echelle": None}
    # Le numéro de X est sa clé : il est déjà dans la référence.
    assert [(l["acces"], l["requetes"]) for l in mpd["lectures"]] == [("cle", 1), ("parcours", 1)]


def test_champs_techniques_dans_les_collections_seulement():
    mpd = construire(*monde(), decisions(IMBRIQUER, colonnes_techniques={"creation": {"tables": "toutes", "auteur": True}}))
    assert [c for c, x in champs(mpd, "x").items() if x["nature"] == "technique"] == ["cree_le", "cree_par"]
    assert any(h.startswith("cree_le, cree_par") for h in mpd["hors_base"])


def test_copie_prefixee_quand_le_nom_est_pris():
    mcd, dico = monde()
    dico["donnees"][1]["nom"] = "nom x"
    mpd = construire(mcd, dico, decisions(lien("REL-001", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001", "immediate")]))
    assert champs(mpd, "y")["x_nom_x"]["copie"] == {"collection": "x", "champ": "nom_x", "par": "x_id", "mise_a_jour": "immediate"}
    assert any("dans la même opération" in h and "y.x_nom_x" in h for h in mpd["hors_base"])


def test_noms_de_collection_en_double():
    mcd, dico = monde()
    mcd["entites"][1]["nom"] = "x"
    assert "deux collections portent le même nom" in refus(mcd, dico, lien("REL-001", "referencer"))


# --- contraintes récentes, données calculées, sous-types -------------------------------------------
def test_toutes_les_contraintes():
    si = {"attribut": "ATT-004", "valeurs": ["a"]}
    mcd, dico = monde(plus=(*Z, rel(2, "VOIR", ("ENT-003", "0,1"), ("ENT-001", "0,n"))), contraintes=[
        ctr(1, "valeurs", attribut="ATT-004", valeurs=["a", "b"]), ctr(2, "condition", si=si, obligatoires=["REL-002"]),
        ctr(3, "format", attribut="ATT-001", modeles=["{chiffre:3}"]), ctr(4, "maximum", association="REL-002", max=3, si=si),
        ctr(5, "maximum", association="REL-001", max=9), ctr(6, "unique", attributs=["REL-002"], si=si),
        ctr(7, "unique", attributs=["REL-001", "ATT-002"]), ctr(8, "exclusion", elements=["REL-002", "ATT-005"], mode="au_plus_un")])
    mcd["entites"][2]["attributs"].append("ATT-005")
    dico["donnees"][4]["obligatoire"] = False
    mpd = construire(mcd, dico, decisions(IMBRIQUER, lien("REL-002", "referencer")))
    condition, = regles(mpd, "condition")
    assert condition["si"] == {"chemin": "nom_z", "valeurs": ["a"]} and condition["obligatoires"] == ["x_id"]
    assert regles(mpd, "format")[0]["modeles"] == ["{chiffre:3}"] and regles(mpd, "exclusion")[0]["elements"] == ["x_id", "nom_t"]
    assert [(r["portee"], r["chemin"], r["max"]) for r in regles(mpd, "maximum")] == [("liste", "y", 9), ("collection", "x_id", 3)]
    assert [r["champs"] for r in regles(mpd, "cle_tableau")] == [["nom_y"]]
    assert [u.get("si") for c in mpd["collections"] for u in c["uniques"] if u["champs"] == ["x_id"]] == [{"chemin": "nom_z", "valeurs": ["a"]}]
    for r in (x for c in mpd["collections"] for x in c["regles"] + c["uniques"]):
        assert any(h.startswith(f"{r['nom']} (") for h in mpd["hors_base"]), r


def test_contrainte_entre_deux_documents_refusee():
    m = monde(contraintes=[ctr(1, "comparaison", gauche="ATT-001", operateur="<>", droite="ATT-002")])
    assert "n'est pas dans le même document" in refus(*m, lien("REL-001", "referencer"))


def test_contrainte_sur_un_lien_tenu_par_la_forme():
    m = monde(contraintes=[ctr(1, "condition", si={"attribut": "ATT-002", "valeurs": ["a"]}, obligatoires=["REL-001"])])
    assert "tenu par l'imbrication" in refus(*m, IMBRIQUER)


def test_donnee_calculee_a_la_charge_de_l_application():
    mcd, dico = monde("1,n", "0,n", atts=["ATT-003", "ATT-005"])
    dico["donnees"][4] |= {"type": "entier", "calculee": True, "calcul": {"operation": "produit", "termes": ["ATT-003", 2]}}
    mpd = construire(mcd, dico, decisions(IMBRIQUER))
    x = champs(mpd, "x")["lier.nom_t"]
    assert x["calcul"]["termes"][0] == {"colonne": "lier.note", "base": "entier"}
    assert any("x.lier.nom_t : calculée par l'application" in h for h in mpd["hors_base"])


def test_sous_types_dans_le_document_du_parent():
    mcd, dico = sous_types()
    mpd = construire(mcd, dico, decisions(lien("REL-001", "referencer")))
    assert [c["nom"] for c in mpd["collections"]] == ["commande", "personne"]
    x = champs(mpd, "personne")
    assert x["client"]["via"] == "SPE-001" and not x["client"]["obligatoire"] and x["enseignant.cadre"]["via"] == "SPE-002"
    assert champs(mpd, "commande")["client_id"]["reference"]["collection"] == "personne"
    assert any("commande.client_id désigne un CLIENT" in h for h in mpd["hors_base"])
    r = regles(mpd, "sous_type")
    assert [(k["exclusif"], k["total"], [e["chemin"] for e in k["enfants"]]) for k in r] == [
        (True, False, ["client", "enseignant"]), (True, True, ["enseignant.cadre"])]
    assert regles(mpd, "verrou")[0]["condition"] == {
        "collection": "personne", "chemin": "client.etat", "par": {"collection": "commande", "chemin": "client_id"}, "valeurs": ["clos"]}


# --- bornes et lectures ---------------------------------------------------------------------------
def gros(longueur, **k):
    mcd, dico = monde()
    dico["donnees"][1] |= {"longueur": longueur, **k}
    return mcd, dico


def test_taille_d_un_document():
    m = gros(1000)      # 4 000 octets par élément
    assert "MongoDB en accepte 16 777 216" in refus(*m, lien("REL-001", "imbriquer", dans="ENT-001", max=5000))
    alerte = construire(*m, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=3000)))["avertissements"]
    assert any("plus de 50% de la limite" in a.replace(" %", "%") for a in alerte) and any("3000 éléments, plus de 1000" in a for a in alerte)
    assert not any("limite de" in a for a in construire(*m, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=100)))["avertissements"])
    inconnu = construire(*m, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=5000), moteur={"nom": "autre", "saisi": "CouchDB", "version": None}))
    c = inconnu["collections"][0]
    assert c["taille"]["limite"] is None and c["taille"]["octets"] > 20_000_000 and "au plus" not in documents.taille_en_clair(c)


def bson(v):
    """Octets réels d'une valeur au format BSON."""
    if isinstance(v, (dict, list)):
        paires = v.items() if isinstance(v, dict) else enumerate(v)
        return 4 + sum(1 + len(str(k).encode()) + 1 + bson(x) for k, x in paires) + 1
    return 4 + len(v.encode()) + 1 if isinstance(v, str) else 8


def petits(maxi, nom, famille="document", **k):
    """Une liste de petits nombres : presque tout le poids vient du format."""
    mcd, dico = monde()
    dico["donnees"][1] |= {"type": "entier", "longueur": None}
    return construire(mcd, dico, decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=maxi), moteur={**MONGO, "nom": nom}, **k), famille=famille)["collections"][0]


def test_la_taille_annoncee_est_une_borne_haute():
    c = petits(1000, "mongodb")
    plein = bson({"_id": "u" * 36, "nom_x": "\U0001F600" * 20, "y": [{"nom_y": 1}] * 1000})
    assert plein <= c["taille"]["octets"] <= plein * 1.01
    # Règles de calcul publiées par AWS : nom + valeur, 3 octets par liste ou objet, 1 par élément.
    element = 1 + 3 + 1 + len("nom_y") + (1 + 5)
    n = petits(1000, "dynamodb", "cle_valeur")["taille"]["octets"]
    assert 1000 * element <= n <= 1000 * (element + 3)


def firestore(chemin, champs, objet=0):
    """Octets réels d'un document Firestore. `objet` : surcoût d'un objet imbriqué, que la documentation laisse entre 0 et 32."""
    def valeur(v):
        if isinstance(v, str):
            return len(v.encode()) + 1
        if isinstance(v, bool):
            return 1
        if isinstance(v, list):
            return sum(map(valeur, v))
        return objet + sum(len(k.encode()) + 1 + valeur(x) for k, x in v.items()) if isinstance(v, dict) else 8
    return sum(len(x.encode()) + 1 for x in chemin.split("/")) + 16 + valeur(champs) - objet + 32


def test_la_taille_firestore_est_une_borne_haute():
    # L'exemple chiffré de la documentation de Google : 147 octets.
    exemple = {"type": "Personal", "done": False, "priority": 1, "description": "Learn Cloud Firestore"}
    assert firestore("users/jeff/tasks/my_task_id", exemple) == firestore("users/jeff/tasks/my_task_id", exemple, 32) == 147
    plein = {"nom_x": "\U0001F600" * 20, "y": [{"nom_y": 1}] * 1000}
    n = petits(1000, "firestore")["taille"]["octets"]
    assert firestore("x/" + "u" * 36, plein) <= n and firestore("x/" + "u" * 36, plein, 32) <= n <= firestore("x/" + "u" * 36, plein, 32) * 1.01


def test_beaucoup_de_petits_elements_depassent_la_limite():
    for nom, famille, maxi in (("mongodb", "document", 600_000), ("dynamodb", "cle_valeur", 40_000), ("firestore", "document", 25_000)):
        with pytest.raises(ValueError, match="baisse un maximum, ou référence"):
            petits(maxi, nom, famille)
        assert "au plus" in documents.taille_en_clair(petits(maxi // 10, nom, famille))


def test_sans_taille_connue_on_ne_dit_pas_au_plus():
    c = construire(*gros(None), decisions(IMBRIQUER))["collections"][0]
    assert "au plus" not in documents.taille_en_clair(c) and "sans compter y.nom_y" in documents.taille_en_clair(c)


def test_champ_sans_taille_connue():
    mpd = construire(*gros(None), decisions(IMBRIQUER))
    assert mpd["collections"][0]["taille"]["inconnue"] == ["y.nom_y"] and any("longueur non décidée pour y.nom_y" in a for a in mpd["avertissements"])
    mpd = construire(*gros(None, type="binaire"), decisions(IMBRIQUER))
    assert any("taille inconnue pour y.nom_y" in a and "garde plutôt son adresse" in a for a in mpd["avertissements"])


def test_index_ou_tout_va_au_meme_endroit():
    mcd, dico = monde(contraintes=[ctr(1, "valeurs", attribut="ATT-002", valeurs=["a", "b"])])
    dec = decisions(lien("REL-001", "referencer"), index=[{"table": "ENT-002", "attributs": ["ATT-002", "REL-001"], "justification": "x"}],
                    moteur={**MONGO, "nom": "dynamodb"})
    assert any("toutes les écritures iront au même endroit" in a for a in construire(mcd, dico, dec, famille="cle_valeur")["avertissements"])
    assert not any("même endroit" in a for a in construire(mcd, dico, dec)["avertissements"])


def test_trop_d_index():
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 24)]}
    mcd = {"entites": [ent(1, "X", *(f"ATT-{n:03}" for n in range(1, 24)))], "associations": [], "contraintes": []}
    index = [{"table": "ENT-001", "attributs": [f"ATT-{n:03}"], "justification": "x"} for n in range(1, 22)]
    assert "x : 21 index, DynamoDB en accepte 20" in refus(mcd, dico, famille="cle_valeur", index=index, moteur={**MONGO, "nom": "dynamodb"})


def test_parcours_signale():
    m = monde()
    l = [lec(1, "ENT-002", ["ATT-002"], [("ATT-002", "=", "a")])]
    dec = decisions(lien("REL-001", "referencer"))
    mpd = construire(*m, dec, l)
    assert mpd["lectures"][0]["acces"] == "parcours" and any("toute la collection est lue" in a for a in mpd["avertissements"])
    dynamo = construire(*m, {**dec, "moteur": {**MONGO, "nom": "dynamodb"}}, l, "cle_valeur")
    assert any("lue, et facturée" in a for a in dynamo["avertissements"])


def test_reference_suivie_a_l_envers():
    m, dec = monde(), decisions(lien("REL-001", "referencer"))
    l = [lec(1, "ENT-001", ["ATT-001", "ATT-002"], [("ATT-001", "=", "a")])]
    mpd = construire(*m, dec, l)
    assert mpd["lectures"][0]["suit"] == [{"reference": "x_id", "collection": "y", "pour": ["ATT-002"], "inverse": True, "de": 0,
                                         "acces": "parcours", "par": None, "filtre": []}]
    assert any("aucun index sur x_id, suivi à l'envers" in a for a in mpd["avertissements"])
    x, = propose(*m, l, dec=dec)["index"]
    assert (x["table"], x["attributs"]) == ("ENT-002", ["REL-001"])
    mpd = construire(*m, {**dec, "index": [{"table": "ENT-002", "attributs": ["REL-001"], "justification": "LEC-001"}]}, l)
    assert not any("LEC-001" in a for a in mpd["avertissements"]) and mpd["collections"][1]["index"][0]["lectures"] == ["LEC-001"]


def test_lecture_qui_part_d_un_element_imbrique():
    mpd = construire(*monde(), decisions(IMBRIQUER), [lec(1, "ENT-002", ["ATT-002", "ATT-001"])])
    assert mpd["lectures"][0]["collection"] == "x" and mpd["lectures"][0]["requetes"] == 1
    assert any("part d'éléments rangés dans x.y" in a for a in mpd["avertissements"])


def test_le_plan_ne_touche_pas_au_modele():
    mcd, dico = monde()
    assert Plan(dico, mcd, decisions(IMBRIQUER)).collections() == ["ENT-001"]


def test_maximum_sur_un_objet_imbrique_seul():
    """Un élément au plus, et une contrainte qui en compte : la liste n'a pas de `max` décidé."""
    m = monde("1,1", "1,1", contraintes=[ctr(1, "maximum", association="REL-001", max=4)])
    r, = regles(construire(*m, decisions(lien("REL-001", "imbriquer", dans="ENT-001"))), "maximum")
    assert (r["chemin"], r["portee"], r["max"]) == ("y", "liste", 4)


def test_verrou_entre_deux_documents_de_la_meme_collection():
    """CLIENT et ENSEIGNANT vivent chacun dans une PERSONNE : la référence qui les relie reste à suivre."""
    mcd, dico = sous_types()
    mcd["associations"].append(rel(2, "SUIVRE", ("ENT-003", "1,1"), ("ENT-002", "0,n")))
    mcd["contraintes"] = [ctr(1, "verrou", attribut="ATT-006", valeurs=["clos"], cible="ENT-003")]
    r, = regles(construire(mcd, dico, decisions(lien("REL-001", "referencer"), lien("REL-002", "referencer"))), "verrou")
    assert r["cible"] == "personne.enseignant" and r["condition"]["par"] == {"collection": "personne", "chemin": "enseignant.client_id"}


def test_lecture_qui_passe_par_un_sous_type():
    """Un sous-type vit dans le document de son parent : le rejoindre ne demande pas une requête de plus."""
    mcd, dico = sous_types()
    lecture = lec(1, "ENT-004", ["ATT-004", "ATT-001"], [("ATT-004", "=", "K1")])
    l, = construire(mcd, dico, decisions(lien("REL-001", "referencer")), [lecture])["lectures"]
    assert l["requetes"] == 2 and l["suit"] == [{"reference": "client_id", "collection": "personne", "pour": ["ATT-001"], "de": 0,
                                               "acces": "cle", "par": None, "filtre": []}]


# --- accès, sens et côtés d'un index -----------------------------------------------------------------
def moteur(nom):
    return {**MONGO, "nom": nom}


def ix(*attributs, table="ENT-001"):
    return {"table": table, "attributs": list(attributs), "justification": "essai"}


def seul(nom="mongodb", lectures=(), index=()):
    """Une collection de cinq champs."""
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 6)]}
    mcd = {"entites": [ent(1, "X", *(f"ATT-{n:03}" for n in range(1, 6)))], "associations": [], "contraintes": []}
    famille = "cle_valeur" if nom == "dynamodb" else "document"
    dec = decisions(index=list(index), moteur=moteur(nom))
    conseils = documents.propositions(dico, {"regles": []}, mcd, {"lectures": list(lectures)}, [], dec, famille)
    return construire(mcd, dico, dec, lectures, famille), conseils["index"]


def test_dynamodb_ne_sert_que_par_l_egalite_du_premier_champ():
    borne = [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", ">", "a")]), lec(2, "ENT-001", ["ATT-001"], tri=[("ATT-001", "croissant")])]
    mpd, conseils = seul("dynamodb", borne, [ix("ATT-001")])
    assert [l["acces"] for l in mpd["lectures"]] == ["parcours"] * 2 and conseils == []
    assert sum("toute la table est lue, et facturée" in a for a in mpd["avertissements"]) == 2
    assert [l["acces"] for l in seul("mongodb", borne, [ix("ATT-001")])[0]["lectures"]] == ["index"] * 2
    egalite = [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a"), ("ATT-002", ">", "b")])]
    assert seul("dynamodb", egalite)[1][0]["attributs"] == ["ATT-001", "ATT-002"]
    assert seul("dynamodb", egalite, [ix("ATT-001", "ATT-002")])[0]["lectures"][0]["acces"] == "index"


@pytest.mark.parametrize("sens, acces", [(("croissant", "decroissant"), "index"), (("decroissant", "croissant"), "index"),
                                        (("croissant", "croissant"), "parcours")])
def test_un_index_ne_sert_un_tri_que_dans_son_sens(sens, acces):
    """La première lecture donne le sens ; la base sait aussi lire l'index entier à l'envers."""
    tris = [lec(1, "ENT-001", ["ATT-001"], tri=[("ATT-001", "croissant"), ("ATT-002", "decroissant")]),
            lec(2, "ENT-001", ["ATT-001"], tri=[("ATT-001", sens[0]), ("ATT-002", sens[1])])]
    mpd, _ = seul(lectures=tris, index=[ix("ATT-001", "ATT-002")])
    assert [f["sens"] for f in mpd["collections"][0]["index"][0]["champs"]] == ["croissant", "decroissant"]
    assert [l["acces"] for l in mpd["lectures"]] == ["index", acces]


def test_un_index_ne_sert_pas_une_partie_du_tri_ni_un_filtre_absent():
    tri = [("ATT-001", "croissant"), ("ATT-002", "croissant")]
    assert seul(lectures=[lec(1, "ENT-001", ["ATT-001"], tri=tri)], index=[ix("ATT-001")])[0]["lectures"][0]["acces"] == "parcours"
    assert seul(lectures=[lec(1, "ENT-001", ["ATT-001"], tri=tri)])[1][0]["attributs"] == ["ATT-001", "ATT-002"]
    filtre = lec(1, "ENT-001", ["ATT-001"], [("ATT-003", "=", "a")], [("ATT-001", "croissant")])
    assert seul(lectures=[filtre], index=[ix("ATT-001")])[0]["lectures"][0]["acces"] == "parcours"


def test_firestore_indexe_seul_chaque_champ():
    simples = [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a"), ("ATT-002", "=", "b")]), lec(2, "ENT-001", ["ATT-001"], tri=[("ATT-003", "decroissant")])]
    mpd, conseils = seul("firestore", simples)
    assert [(l["acces"], l["par"]) for l in mpd["lectures"]] == [("index", None)] * 2 and conseils == []
    with pytest.raises(ValueError, match="Firestore crée seul l'index de chaque champ"):
        seul("firestore", simples, [ix("ATT-001")])


def test_firestore_refuse_une_requete_sans_index_composite():
    l = [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a")], [("ATT-002", "decroissant")]),
         lec(2, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a")], [("ATT-002", "croissant")])]
    mpd, conseils = seul("firestore", l[:1])
    assert mpd["lectures"][0]["acces"] == "index_manquant" and conseils[0]["attributs"] == ["ATT-001", "ATT-002"]
    assert any("Firestore refuse cette requête" in a and "(d1, d2 décroissant)" in a for a in mpd["avertissements"])
    assert not any("toute la collection" in a for a in mpd["avertissements"])
    mpd, _ = seul("firestore", l, [ix("ATT-001", "ATT-002")])        # le sens inverse demande un autre index
    assert [x["acces"] for x in mpd["lectures"]] == ["index", "index_manquant"]


def test_index_sur_un_cote_d_une_association():
    m = monde("0,n", "0,n", atts=["ATT-003"], identifiant=METIER)
    l = [lec(1, "ENT-002", ["ATT-003", "ATT-001"], [("ATT-002", "=", "a")])]
    dec = decisions(lien("REL-001", "collection"))
    x, = propose(*m, l, dec=dec)["index"]
    assert (x["table"], x["attributs"], x["champs"]) == ("REL-001", ["REL-001/ENT-002"], ["y_id"])
    choix = {k: x[k] for k in ("table", "attributs", "justification")}
    assert controles.schema("decisions", {**dec, "index": [choix]}) == []
    mpd = construire(*m, {**dec, "index": [choix]}, l)
    assert next(c for c in mpd["collections"] if c["origine"] == "REL-001")["index"][0]["lectures"] == ["LEC-001"]
    assert propose(*m, l, dec={**dec, "index": [choix]})["index"] == []
    assert "écris REL-001/ENT-001 ou REL-001/ENT-002" in refus(*m, lien("REL-001", "collection"), index=[ix("REL-001", table="REL-001")])


def test_index_sur_un_cote_d_une_association_a_trois():
    m = monde(plus=(*Z, rel(2, "TROIS", ("ENT-001", "0,n"), ("ENT-002", "0,n"), ("ENT-003", "0,n"))))
    l = [lec(1, "ENT-003", ["ATT-004", {"donnee": "ATT-002", "chemin": [{"association": "REL-002", "vers": "ENT-002"}]}], [("ATT-004", "=", "a")])]
    liens = [lien("REL-001", "referencer"), lien("REL-002", "collection")]
    conseils = {(x["table"], *x["attributs"]) for x in propose(*m, l, dec=decisions(*liens))["index"]}
    assert ("REL-002", "REL-002/ENT-003") in conseils
    construire(*m, decisions(*liens, index=[ix("REL-002/ENT-003", table="REL-002")]), l)


# --- unicités et suppressions chez un contenant ----------------------------------------------------------
def test_unicite_sous_condition_du_seul_lien_imbrique():
    """« Un seul Y principal par X » : la liste reste permise, la condition limite l'unicité."""
    si = {"attribut": "ATT-002", "valeurs": ["principal"]}
    m = monde(contraintes=[ctr(1, "unique", attributs=["REL-001"], si=si)])
    r, = regles(construire(*m, decisions(IMBRIQUER)), "maximum")
    assert (r["chemin"], r["portee"], r["max"], r["si"]) == ("y", "liste", 1, {"chemin": "y.nom_y", "valeurs": ["principal"]})
    assert documents.regle_en_clair({"nom": "x"}, r) == "x.y : au plus 1 élément dans la liste, quand y.nom_y vaut « principal »"
    assert "corrige la cardinalité" in refus(*monde(contraintes=[ctr(1, "unique", attributs=["REL-001"])]), IMBRIQUER)


def test_unicite_d_un_cote_d_une_liste_de_references():
    liste = lien("REL-001", "referencer", dans="ENT-001", max=4)
    un = lambda *a: monde("0,n", "0,n", contraintes=[ctr(1, "unique", attributs=list(a))])      # noqa: E731
    assert "un seul y_id par document, alors que la liste en permet plusieurs" in refus(*un("REL-001/ENT-001"), liste)
    mpd = construire(*un("REL-001/ENT-002"), decisions(liste))
    assert ["y_id"] in [u["champs"] for u in next(c for c in mpd["collections"] if c["nom"] == "x")["uniques"]]
    r, = regles(construire(*un("REL-001/ENT-001", "REL-001/ENT-002"), decisions(liste)), "cle_tableau")
    assert (r["chemin"], r["champs"], r["origine"]) == ("y_id", [], "CTR-001")


def test_identifiant_relatif_d_un_objet_seul_dans_une_liste():
    """Chaque Y n'a qu'un Z : deux Y ont le droit d'avoir un Z de même numéro."""
    z = {**ent(3, "Z", "ATT-004"), "identifiant": {"nature": "relatif", "relatif_a": ["ENT-002"], "attributs": ["ATT-004"]}}
    m = monde(plus=(z, rel(2, "AVOIR", ("ENT-002", "0,1"), ("ENT-003", "1,1"))))
    liens = [IMBRIQUER, lien("REL-002", "imbriquer", dans="ENT-002")]
    r, = regles(construire(*m, decisions(*liens)), "cle_tableau")
    assert r["chemin"] == "y.z" and r["garantie"] == "structure" and "un seul élément par contenant" in documents.regle_en_clair({"nom": "x"}, r)
    # Un numéro propre à Z, lui, ne se répète dans aucun élément de la liste.
    z["identifiant"] = {"nature": "metier", "attributs": ["ATT-004"]}
    r, = regles(construire(*m, decisions(*liens)), "cle_tableau")
    assert (r["chemin"], r["champs"], r["garantie"]) == ("y", ["z.nom_z"], None)


def test_suppression_d_un_element_cite_dans_une_liste():
    m, liste = monde("1,n", "0,n"), lien("REL-001", "referencer", dans="ENT-001", max=4)
    for action in ("cascade", "annuler"):
        mpd = construire(*m, decisions(liste, suppressions=[{"association": "REL-001", "action": action, "patte": "ENT-002"}]))
        dit, = [h for h in mpd["hors_base"] if h.startswith("Suppression dans y")]
        assert "retirer sa référence de x.y_id, sans supprimer le document" in dit and "au moins une" in dit
    assert "« annuler » est impossible ici" in refus(*m, liste, suppressions=[{"association": "REL-001", "action": "annuler", "patte": "ENT-001"}])


def test_cascade_vers_un_element_imbrique_ou_un_document():
    cascade = {"suppressions": [{"association": "REL-001", "action": "cascade", "patte": "ENT-002"}]}
    dits = construire(*monde("1,n", "0,n", atts=["ATT-003"]), decisions(IMBRIQUER, **cascade))["hors_base"]
    assert any("retirer de x chaque lier qui le désigne par x.lier.y_id, sans supprimer le document" in h for h in dits)
    dits = construire(*monde("0,n", "0,n"), decisions(lien("REL-001", "collection"), **cascade))["hors_base"]
    assert any("supprimer aussi chaque document de lier qui le désigne par lier.y_id" in h for h in dits)


# --- propositions qui tiennent ensemble --------------------------------------------------------------------
def test_un_seul_contenant_propose():
    """Y pourrait vivre dans X ou dans Z : le moteur n'en propose qu'un, celui que les lectures suivent."""
    m = monde(plus=(*Z, rel(2, "AUSSI", ("ENT-003", "0,n"), ("ENT-002", "1,1"))))
    for depart, dedans in (("ENT-001", "REL-001"), ("ENT-003", "REL-002")):
        x, y = sorted(propose(*m, [lec(1, depart, ["ATT-002"])])["liens"], key=lambda l: l["association"] != dedans)
        assert (x["association"], x["forme"], y["forme"], y["a_donner"]) == (dedans, "imbriquer", "referencer", [])
        assert "LEC-001 lit les Y avec leur" in x["raison"] and f"vit déjà dans son {'X' if dedans == 'REL-001' else 'Z'} ({dedans})" in y["raison"]


def test_une_proposition_suit_ce_qui_est_decide():
    m = monde(plus=(*Z, rel(2, "AUSSI", ("ENT-003", "0,n"), ("ENT-002", "1,1"))))
    dec = decisions(lien("REL-002", "imbriquer", dans="ENT-003", max=3))
    x = propose(*m, dec=dec)["liens"][0]
    assert (x["association"], x["forme"]) == ("REL-001", "referencer") and "REL-002" in x["raison"]
    assert "Proposition (P2) : référencer" in refus(*m, lien("REL-002", "imbriquer", dans="ENT-003", max=3))


def test_la_raison_vient_des_lectures_reelles():
    raison = propose(*monde())["liens"][0]["raison"]
    assert raison == "aucune lecture ne part des Y, et rien d'autre ne les désigne"
    x = propose(*monde("0,1", "1,1"), [lec(1, "ENT-002", ["ATT-002"])])["liens"][0]
    assert (x["regle"], x["forme"]) == ("P4", "referencer") and "LEC-001 part des Y" in x["raison"] and "plaide" not in x["raison"]


def test_copies_et_index_selon_la_cle_et_la_base_decidees():
    l = [lec(1, "ENT-002", ["ATT-002", "ATT-001"], [("ATT-001", "=", "a")])]
    m, dec = monde(identifiant=METIER), decisions(lien("REL-001", "referencer"))
    assert propose(*m, l, dec=dec)["copies"]
    metier = {**dec, "cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-001": "metier"}}}
    assert propose(*m, l, dec=metier)["copies"] == []       # la clé est déjà dans la référence
    assert propose(*m, l, dec=metier)["index"][0]["attributs"] == ["REL-001"]
    assert propose(*m, l, dec={**metier, "moteur": moteur("firestore")})["index"] == []
    # Les décisions d'un ancien projet relationnel n'empêchent pas de proposer.
    ancien = {"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}, "moteur": moteur("postgresql"), "index": [], "suppressions": []}
    assert "remarque" not in propose(*m, l, dec=ancien) and propose(*m, l, dec=ancien)["copies"]


def test_un_sous_type_et_une_reflexive_sans_proposition_impossible():
    mcd, dico = sous_types()
    raison = next(x for x in propose(mcd, dico)["liens"] if x["association"] == "REL-001")["raison"]
    assert "CLIENT" in raison
    boucle = {**rel(2, "SUIVRE", ("ENT-001", "0,n"), ("ENT-001", "0,n"))}
    boucle["pattes"][0]["role"], boucle["pattes"][1]["role"] = "suiveur", "suivi"
    m = monde(plus=[boucle])
    l = [{**lec(1, "ENT-001", [{"donnee": "ATT-001", "chemin": [{"association": "REL-002", "de": "suivi", "vers": "suiveur"}]}])}]
    dec = decisions(lien("REL-001", "referencer"), lien("REL-002", "collection"))
    x = propose(*m, l, dec=dec)
    assert x["copies"] == [] and [i["attributs"] for i in x["index"]] == [["REL-002/suivi"]]
    choix = [{k: i[k] for k in ("table", "attributs", "justification")} for i in x["index"]]
    construire(*m, {**dec, "index": choix}, l)


# --- clé métier et bornes de chaque base --------------------------------------------------------------------
def cle_metier(nom, famille="document", **donnee):
    mcd, dico = monde()
    dico["donnees"][0] |= donnee
    dec = decisions(lien("REL-001", "referencer"), cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}}, moteur=moteur(nom))
    return construire(mcd, dico, dec, famille=famille)


@pytest.mark.parametrize("nom, famille, bon, trop", [("dynamodb", "cle_valeur", 512, 513), ("firestore", "document", 375, 376)])
def test_longueur_d_une_cle_metier(nom, famille, bon, trop):
    cle_metier(nom, famille, longueur=bon)
    with pytest.raises(ValueError, match="la clé est « nom x », jusqu'à .* choisis « uuid »"):
        cle_metier(nom, famille, longueur=trop)
    assert any("longueur non décidée ; " in a and "refuse une clé de plus de" in a for a in cle_metier(nom, famille, longueur=None)["avertissements"])
    cle_metier("mongodb", longueur=trop)


def test_une_cle_metier_dit_son_nom_et_ne_change_plus():
    mpd = cle_metier("firestore")
    assert any("la clé est « nom x » : sa valeur ne pourra plus changer" in a for a in mpd["avertissements"])
    assert any("contient « / »" in h for h in mpd["hors_base"])
    assert documents.arbre(next(c for c in mpd["collections"] if c["nom"] == "x"))[1] == "  id * (nom x)"
    with pytest.raises(ValueError, match="« a/b » ; Firestore refuse"):
        cle_metier("firestore", valeurs=["a/b", "c"])


def test_soixante_quatre_index_avec_mongodb():
    """La clé et chaque unicité sont des index : 64 en tout."""
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 66)]}
    mcd = {"entites": [ent(1, "X", *(f"ATT-{n:03}" for n in range(1, 66)), ident=["ATT-001"])], "associations": [], "contraintes": []}
    dec = decisions(index=[ix(f"ATT-{n:03}") for n in range(2, 64)])
    assert len(construire(mcd, dico, dec)["collections"][0]["index"]) == 62
    assert "x : 65 index, MongoDB en accepte 64" in refus(mcd, dico, index=[ix(f"ATT-{n:03}") for n in range(2, 65)])


@pytest.mark.parametrize("nom, famille, limite", [("mongodb", "document", 16_777_216), ("firestore", "document", 1_048_576), ("dynamodb", "cle_valeur", 409_600)])
def test_taille_maximale_de_chaque_base(nom, famille, limite):
    """La plus grande longueur admise passe juste sous la limite ; un caractère de plus est refusé."""
    def plan(longueur):
        return construire(*gros(longueur), decisions(lien("REL-001", "referencer"), moteur=moteur(nom)), famille=famille)["collections"][1]["taille"]
    reste = limite - plan(1)["octets"]
    assert plan(1 + reste // 4)["octets"] > limite - 4 and plan(1)["limite"] == limite
    with pytest.raises(ValueError, match="baisse un maximum, ou référence"):
        plan(2 + reste // 4)


def test_donnee_recopiee_a_plusieurs_endroits():
    m = monde(plus=(*Z, rel(2, "VOIR", ("ENT-003", "1,1"), ("ENT-001", "0,n"))))
    dec = decisions(lien("REL-001", "referencer"), lien("REL-002", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001"), copie("ATT-001", "ENT-003", "REL-002")])
    assert any("x.nom_x est recopiée à 2 endroits (y.nom_x, z.nom_x)" in a for a in construire(*m, dec)["avertissements"])


def test_l_index_du_tri_ne_sert_pas_a_suivre_un_lien():
    m = monde(identifiant=METIER)
    l = [lec(1, "ENT-001", ["ATT-001", "ATT-002"], tri=[("ATT-002", "croissant")])]
    assert any("aucun index sur x_id, suivi à l'envers" in a for a in construire(*m, decisions(lien("REL-001", "referencer")), l)["avertissements"])


def test_firestore_n_entre_pas_dans_une_liste_d_objets():
    """Filtrer dans la liste : tout est lu. Trier d'après elle : l'application trie, le filtre reste servi."""
    m, dec = monde(), decisions(IMBRIQUER, moteur=moteur("firestore"))
    dans = [lec(1, "ENT-001", ["ATT-001"], [("ATT-002", "=", "a")]), lec(2, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a")], [("ATT-002", "croissant")])]
    assert [l["acces"] for l in construire(*m, dec, dans)["lectures"]] == ["parcours", "index"]
    assert "n'indexe pas y.nom_y" in refus(*m, IMBRIQUER, moteur=moteur("firestore"), index=[ix("ATT-002")])


def test_firestore_borne_et_tri_sur_deux_champs():
    l = [lec(1, "ENT-001", ["ATT-001"], [("ATT-001", ">", "a")], [("ATT-002", "croissant")])]
    assert seul("firestore", l)[1][0]["attributs"] == ["ATT-002", "ATT-001"]
    assert seul("firestore", l, [ix("ATT-002", "ATT-001")])[0]["lectures"][0]["acces"] == "index"


# --- un index annoncé sert vraiment ---------------------------------------------------
FAMILLES = {"mongodb": "document", "firestore": "document", "dynamodb": "cle_valeur", "autre": "document"}


def acceptees(mcd, dico, lectures, dec, famille):
    """Tout ce que le moteur propose, accepté tel quel : le plan se construit, et `construire` vérifie que la fidélité l'accepte."""
    p = documents.propositions(dico, {"regles": []}, mcd, {"lectures": lectures}, [], dec, famille)
    assert "remarque" not in p
    decidees = {l["association"] for l in dec["documents"]["liens"]}
    liens = dec["documents"]["liens"] + [{k: v for k, v in x.items() if k in ("association", "forme", "dans", "max")} | ({"max": 5} if x["a_donner"] else {})
                                         for x in p["liens"] if x["association"] not in decidees]
    copies = dec["documents"]["copies"] + [{**{k: x[k] for k in ("donnee", "dans", "par")}, "mise_a_jour": "differee", "justification": "x"} for x in p["copies"]]
    index = dec["index"] + [{k: x[k] for k in ("table", "attributs", "justification")} for x in p["index"]]
    neuf = {**dec, "documents": {"liens": liens, "copies": copies}, "index": index}
    return construire(mcd, dico, neuf, lectures, famille), p, neuf


@pytest.mark.parametrize("cle", ["uuid", "metier"])
@pytest.mark.parametrize("nom", FAMILLES)
def test_tout_accepter_donne_un_plan_fidele(nom, cle):
    """Une lecture triée sur deux documents, sur une clé, sur un champ cherché ; chaque index proposé sert les lectures qu'il cite."""
    SENS = ("croissant", "decroissant")
    X, Y, NOTE = "ATT-001", "ATT-002", "ATT-003"
    tris = [[(X, s), (Y, t)] for s in SENS for t in SENS] + [[(NOTE, s), (X, t)] for s in SENS for t in SENS] + [[(X, s)] for s in SENS] + [[(Y, s), (NOTE, s)] for s in SENS]
    filtres = [(), [(NOTE, ">=", 1)], [(X, "=", "a")], [(Y, "=", "a")]]
    dec = {**decisions(moteur=moteur(nom), cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"} if cle == "metier" else {}}), "index": []}
    for liens in ([], [lien("REL-001", "referencer")]):
        for tri in tris:
            for filtre in filtres:
                mcd, dico = monde()
                mcd["entites"][1]["attributs"].append(NOTE)
                l = [lec(1, "ENT-002", [Y, X], filtre, tri), lec(2, "ENT-001", [X], tri=[(X, "decroissant")])]
                suite = {**dec, "documents": {"liens": liens, "copies": []}}
                for _ in range(2):
                    mpd, p, suite = acceptees(mcd, dico, l, suite, FAMILLES[nom])
                    servis = {tuple(f["chemin"] for f in i["champs"]): i["lectures"] for c in mpd["collections"] for i in c["index"]}
                    if not liens or not p["copies"]:      # sinon, une copie refusée vient d'être acceptée
                        assert all(set(x["lectures"]) <= set(servis[tuple(x["champs"])]) for x in p["index"])


def lue(mpd, i="LEC-001"):
    return next(l for l in mpd["lectures"] if l["id"] == i)


@pytest.mark.parametrize("copiees, attendu", [
    ((), None), ((3,), {"collection": "x", "chemin": "d4", "ailleurs": True}), ((3, 4), {"collection": "y", "chemin": "d4"})])
def test_deux_donnees_comparees_se_lisent_au_meme_endroit(copiees, attendu):
    """Une seule des deux recopiée : l'autre est dans un autre document, et le plan le dit."""
    dico = {"donnees": [att(1, "d1"), att(2, "d2"), att(3, "d3", "entier"), att(4, "d4", "entier")]}
    mcd = {"entites": [ent(1, "X", "ATT-001", "ATT-003", "ATT-004"), ent(2, "Y", "ATT-002")],
           "associations": [rel(1, "LIER", ("ENT-001", "0,n"), ("ENT-002", "1,1"))], "contraintes": []}
    l = {**lec(1, "ENT-002", ["ATT-002"]), "filtre": [{"donnee": "ATT-003", "operateur": "au_plus", "autre": "ATT-004"}]}
    dec = decisions(lien("REL-001", "referencer"))
    dec["documents"]["copies"] = [{"donnee": f"ATT-{n:03}", "dans": "ENT-002", "par": "REL-001", "mise_a_jour": "differee", "justification": "x"} for n in copiees]
    x = lue(construire(mcd, dico, dec, [l]))
    ici = x["filtre"] if copiees else x["suit"][0]["filtre"]
    assert ici[0]["autre"] == (attendu or {"collection": "x", "chemin": "d4"}) and len(x["suit"]) == (not copiees)


def test_un_tri_sur_deux_documents_revient_a_l_application():
    l = [lec(1, "ENT-002", ["ATT-002", "ATT-001"], tri=[("ATT-001", "croissant"), ("ATT-002", "decroissant")])]
    m, dec = monde(), decisions(lien("REL-001", "referencer"), index=[ix("ATT-002", table="ENT-002")])
    x = lue(construire(*m, dec, l))
    assert (x["acces"], x["par"]) == ("parcours", None) and "Tri à faire après la lecture : il porte sur x, un autre document" in x["remarque"]
    assert propose(*m, l, dec={**dec, "index": []})["index"] == []


def facultatif(nom, lectures, index=(), contraintes=()):
    """Une collection dont le deuxième champ peut manquer."""
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 4)]}
    dico["donnees"][1]["obligatoire"] = False
    mcd = {"entites": [ent(1, "X", "ATT-001", "ATT-002", "ATT-003")], "associations": [], "contraintes": list(contraintes)}
    dec, famille = decisions(index=list(index), moteur=moteur(nom)), FAMILLES[nom]
    return construire(mcd, dico, dec, lectures, famille), documents.propositions(dico, {"regles": []}, mcd, {"lectures": lectures}, [], dec, famille)["index"]


def test_un_index_incomplet_ne_sert_pas():
    """Un document sans l'un des champs n'est pas dans l'index : s'en servir le perdrait."""
    egal, double, tri = lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")]), [ix("ATT-001", "ATT-002")], [("ATT-002", "croissant")]
    mpd, conseils = facultatif("dynamodb", [egal], double)
    assert lue(mpd)["acces"] == "parcours" and any("ix_x_d1_d2 ignore les documents sans d2" in a for a in mpd["avertissements"])
    assert [x["attributs"] for x in conseils] == [["ATT-001"]]
    assert lue(facultatif("dynamodb", [egal], [*double, ix("ATT-001")])[0])["par"] == "ix_x_d1"      # l'index plus court n'est pas en double
    deux = lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a"), ("ATT-002", ">", "b")])
    assert lue(facultatif("dynamodb", [deux], double)[0])["par"] == "ix_x_d1_d2"      # ce champ est cherché : il est donc rempli
    x = lue(facultatif("firestore", [lec(1, "ENT-001", ["ATT-003"], tri=tri)])[0])
    assert x["acces"] == "parcours" and "d2 peut manquer" in x["remarque"]
    unique = [ctr(1, "unique", attributs=["ATT-001", "ATT-002"])]
    mpd, conseils = facultatif("mongodb", [egal], contraintes=unique)
    assert lue(mpd)["acces"] == "parcours" and [x["attributs"] for x in conseils] == [["ATT-001"]]
    assert lue(facultatif("mongodb", [egal], double)[0])["acces"] == "index"          # un index simple de MongoDB garde aussi les absents


def test_dynamodb_ne_range_que_dans_un_sens_et_cherche_une_valeur_a_la_fois():
    mele = lec(1, "ENT-001", ["ATT-001"], [("ATT-001", "=", "a")], [("ATT-002", "croissant"), ("ATT-003", "decroissant")])
    mpd, conseils = seul("dynamodb", [mele], [ix("ATT-001", "ATT-002", "ATT-003")])
    assert lue(mpd)["acces"] == "index" and "une requête ne range que dans un seul sens" in lue(mpd)["remarque"]
    assert [x["attributs"] for x in seul("dynamodb", [mele])[1]] == [["ATT-001"]]
    parmi = lec(1, "ENT-001", ["ATT-001"])
    parmi["filtre"] = [{"donnee": "ATT-001", "operateur": "parmi", "valeurs": ["a", "b"]}]
    mpd, conseils = seul("dynamodb", [parmi], [ix("ATT-001")])
    assert (lue(mpd)["acces"], lue(mpd)["par"]) == ("index", "ix_x_d1") and "Une requête par valeur cherchée dans x.d1" in lue(mpd)["remarque"]
    parmi["tri"] = [{"donnee": "ATT-002", "sens": "croissant"}]
    mpd, conseils = seul("dynamodb", [parmi])
    assert conseils[0]["attributs"] == ["ATT-001"]        # chaque valeur a son ordre : le tri ne gagne rien à être dans l'index
    assert "Tri à faire après la lecture" in lue(seul("dynamodb", [parmi], [ix("ATT-001", "ATT-002")])[0])["remarque"]


def test_firestore_un_tri_sur_un_champ_cherche_ne_compte_pas():
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")], [("ATT-001", "decroissant"), ("ATT-002", "croissant")])]
    mpd, _ = seul("firestore", l, [ix("ATT-001", "ATT-002")])
    assert lue(mpd)["par"] and [f["sens"] for f in mpd["collections"][0]["index"][0]["champs"]] == ["croissant", "croissant"]
    borne = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a"), ("ATT-002", ">", "b")], [("ATT-001", "decroissant")])]
    assert lue(seul("firestore", borne, [ix("ATT-001", "ATT-002")])[0])["par"]


def test_firestore_range_un_champ_borne_dans_le_sens_du_dernier_tri():
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", ">", "a")], [("ATT-002", "decroissant")])]
    mpd, conseils = seul("firestore", l, [ix("ATT-002", "ATT-001")])
    assert lue(mpd)["par"] and [f["sens"] for f in mpd["collections"][0]["index"][0]["champs"]] == ["decroissant"] * 2 and conseils == []


# --- propositions d'index ----------------------------------------------------------------
def test_deux_lectures_de_sens_differents_le_disent():
    l = [lec(n, "ENT-001", ["ATT-001"], tri=[("ATT-001", "croissant"), ("ATT-002", s)]) for n, s in ((1, "decroissant"), (2, "croissant"))]
    for nom in ("mongodb", "firestore"):
        conseils = seul(nom, l)[1]
        assert [(x["attributs"], x["lectures"]) for x in conseils] == [(["ATT-001", "ATT-002"], ["LEC-001"])]
        sens = []
        for ordre in (l, l[::-1]):          # l'ordre du fichier ne change rien
            mpd, reste = seul(nom, ordre, [ix("ATT-001", "ATT-002")])
            assert reste == [] and lue(mpd)["acces"] == "index" and lue(mpd, "LEC-002")["acces"] != "index"
            assert any("LEC-002" in a and "range dans un autre sens" in a and "ajoute-le toi-même" in a for a in mpd["avertissements"])
            sens.append(mpd["collections"][0]["index"][0]["champs"])
        assert sens[0] == sens[1]


def test_les_index_comptent_sur_les_copies_proposees_avec_eux():
    mcd, dico, dec, lectures = commandes()
    vide = {**dec, "documents": {"liens": [], "copies": []}, "index": []}
    assert ["ATT-001", "ATT-015"] in [x["attributs"] for x in propose(mcd, dico, lectures, dec=vide)["index"]]
    # Formes décidées, copie refusée : l'index repasse par la référence.
    refusee = {**dec, "documents": {**dec["documents"], "copies": []}, "index": []}
    assert ["REL-001", "ATT-015"] in [x["attributs"] for x in propose(mcd, dico, lectures, dec=refusee)["index"]]


def test_un_index_propose_peut_finir_par_la_cle():
    l = [lec(1, "ENT-001", ["ATT-002"], [("ATT-002", "=", "a")], [("ATT-003", "croissant"), ("ATT-001", "croissant")])]
    dico = {"donnees": [att(n, f"d{n}") for n in range(1, 4)]}
    mcd = {"entites": [ent(1, "X", "ATT-001", "ATT-002", "ATT-003", ident=["ATT-001"])], "associations": [], "contraintes": []}
    for nom, attendu in (("mongodb", ["ATT-002", "ATT-003", "ATT-001"]), ("firestore", None)):
        dec = {**decisions(moteur=moteur(nom), cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}}), "index": []}
        mpd, p, _ = acceptees(mcd, dico, l, dec, "document")
        assert [x["attributs"] for x in p["index"]] == ([attendu] if attendu else [])
        assert lue(mpd)["acces"] == "index" and ("Firestore range autrement la clé" in (lue(mpd)["remarque"] or "")) == (nom == "firestore")


# --- tailles et clés ---------------------------------------------------------------------
@pytest.mark.parametrize("precision, echelle", [(1, 0), (2, 2), (3, 1), (9, 2), (18, 4), (38, 10)])
def test_un_decimal_plein_tient_dans_la_borne(precision, echelle):
    m = gros(None, type="decimal", precision=precision, echelle=echelle)
    m[1]["donnees"][0]["longueur"] = 1
    entiers = "9" * (precision - echelle) or "0"
    texte = f"-{entiers}" + (f".{'9' * echelle}" if echelle else "")
    vide = gros(None, type="booleen")
    vide[1]["donnees"][0]["longueur"] = 1

    def poids(monde_, nom):
        c = construire(*monde_, decisions(IMBRIQUER, moteur=moteur(nom)), famille=FAMILLES[nom])["collections"][0]
        maxi = c["champs"][-1]["max"]
        return c["taille"]["octets"] / maxi, maxi
    for nom, reel in (("firestore", max(8, len(texte.encode()) + 1)), ("dynamodb", (precision + 1) // 2 + 2)):
        (a, n), (b, _) = poids(m, nom), poids(vide, nom)
        assert reel <= round((a - b) * n) / n + 1 <= max(reel + 4, 8)       # + 1 : l'octet du booléen retiré


@pytest.mark.parametrize("contrainte", [ctr(1, "valeurs", attribut="ATT-001", valeurs=["a/b", "c"]), ctr(1, "valeurs", attribut="ATT-001", valeurs=[".."]),
                                        ctr(1, "valeurs", attribut="ATT-001", valeurs=["__a__"]), ctr(1, "valeurs", attribut="ATT-001", valeurs=["."]),
                                        ctr(1, "format", attribut="ATT-001", modeles=["{chiffre:4}/{chiffre:2}"]),
                                        ctr(1, "format", attribut="ATT-001", modeles=["__{chiffre:3}__"])])
def test_firestore_refuse_une_cle_que_le_modele_permet(contrainte):
    dec = decisions(lien("REL-001", "referencer"), cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}})
    m = monde(contraintes=[contrainte])
    with pytest.raises(ValueError, match="Firestore refuse une clé .* choisis « uuid »"):
        construire(*m, {**dec, "moteur": moteur("firestore")})
    construire(*m, dec)


def test_verrou_d_une_association_imbriquee_qui_designe_un_autre_document():
    """L'état qui fige est dans le document désigné par le lien, pas dans celui qui contient."""
    m = monde("0,n", "1,n", atts=["ATT-003"], contraintes=[ctr(1, "verrou", attribut="ATT-001", valeurs=["b"], cible="REL-001")])
    m[0]["specialisations"] = [{"id": "SPE-001", "parent": "ENT-001", "enfants": ["ENT-002"], "exclusif": False, "total": False}]
    m[0]["entites"][1]["identifiant"] = {"nature": "herite", "attributs": []}
    mpd = construire(*m, decisions(lien("REL-001", "imbriquer", dans="ENT-002", max=5)))
    assert "par" in next(r for c in mpd["collections"] for r in c["regles"] if r["type"] == "verrou")["condition"]
