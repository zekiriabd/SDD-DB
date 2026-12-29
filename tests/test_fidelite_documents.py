"""`fidelite_documents` : un schéma faussé à la main est toujours détecté, et le module ne doit rien à celui qui construit."""
import ast
import copy
from pathlib import Path

import pytest

from moteur import coherence, documents
from test_documents import IMBRIQUER, commandes, construire, copie, decisions, ix, lec, lien, monde, moteur, sous_types
from test_contraintes import att, ctr, ent, rel

pytestmark = pytest.mark.usefixtures("sans_traducteur", "noms_courts")
MOTEUR = Path(__file__).parents[1] / ".sddm" / "moteur"


def col(m, nom):
    return next(c for c in m["collections"] if c["nom"] == nom)


def champ(m, nom, chemin):
    return dict(documents.parcourir(col(m, nom)["champs"]))[chemin]


def regle(m, nom, type_):
    return next(r for r in col(m, nom)["regles"] if r["type"] == type_)


def deplacer(m):
    c = col(m, "commande")
    ligne = c["champs"].pop()
    m["collections"].append({**copy.deepcopy(col(m, "client")), "nom": "ligne", "origine": "ENT-003", "champs": ligne["champs"], "uniques": []})


@pytest.mark.parametrize("fausser, message", [
    (deplacer, "ENT-003 LIGNE : attendu dans COMMANDE"),                                                                # 1
    (lambda m: m["collections"].remove(col(m, "produit")), "ENT-004 PRODUIT : une place attendue, 0"),
    (lambda m: col(m, "client")["champs"].append(copy.deepcopy(champ(m, "produit", "stock"))), "ATT-009 : (stock) attendue une seule fois"),    # 2
    (lambda m: champ(m, "produit", "stock").update(obligatoire=False), "produit.stock : caractère obligatoire : écart"),
    (lambda m: champ(m, "produit", "prix_hors_taxe")["type"].update(precision=9), "type : écart"),
    (lambda m: champ(m, "commande", "statut_commande").update(defaut=None), "valeur par défaut : écart"),
    (lambda m: champ(m, "commande", "lignes").update(max=500), "de 1 à 200 éléments attendus, de 1 à 500"),              # 3
    (lambda m: champ(m, "commande", "client_id").update(obligatoire=False), "REL-001 PASSER"),
    (lambda m: champ(m, "facture", "commande_id")["reference"].update(collection="client"), "ne désigne pas la clé de COMMANDE"),
    (lambda m: champ(m, "facture", "commande_id")["reference"].update(suppression="cascade"), "« interdire » décidé"),
    (lambda m: champ(m, "commande", "nom_client")["copie"].update(mise_a_jour="immediate"), "copie différente"),        # 4
    (lambda m: col(m, "commande")["champs"].pop(5), "copie décidée dans COMMANDE, absente"),
    (lambda m: col(m, "facture")["champs"].append({**champ(m, "commande", "nom_client")}), "recopiée sans décision"),
    (lambda m: col(m, "client")["uniques"][0].update(ignore_absents=True), "si la valeur peut manquer"),
    (lambda m: col(m, "client")["uniques"].clear(), "ENT-001 CLIENT : l'identifiant n'est pas tenu"),                   # 5
    (lambda m: col(m, "facture")["uniques"].pop(), "facture.commande_id devrait être unique"),
    (lambda m: col(m, "commande")["regles"].remove(regle(m, "commande", "cle_tableau")), "ENT-003 LIGNE : l'identifiant n'est pas tenu"),
    (lambda m: col(m, "client")["cle"].update(nature="natif"), "clé « natif », « uuid » décidée"),
    (lambda m: regle(m, "commande", "intervalle").update(max=30), "CTR-001 : (intervalle)"),                            # 6
    (lambda m: regle(m, "commande", "valeurs")["valeurs"].pop(), "liste des états permis manque"),
    (lambda m: regle(m, "commande", "transitions")["transitions"].pop(), "CTR-003 : (transitions)"),
    (lambda m: regle(m, "facture", "verrou").update(libres=["numero_facture"]), "CTR-004 : (verrou)"),
    (lambda m: m["hors_base"].remove(next(h for h in m["hors_base"] if h.startswith("vr_facture_1"))), "vr_facture_1 : non garantie"),          # 7
    (lambda m: m["hors_base"].remove(next(h for h in m["hors_base"] if h.startswith("commande.nom_client recopie"))), "commande.nom_client : à tenir"),
    (lambda m: m["lectures"][0].update(collection="client"), "LEC-001 : collection ou index"),
    (lambda m: m["lectures"].pop(), "LEC-004 : lecture sans entrée"),                                                   # 8
    (lambda m: col(m, "produit")["index"].append({"nom": "ix_z", "champs": [{"chemin": "stock", "sens": "croissant"}], "justification": "x",
                                                  "lectures": []}), "ix_z : index que rien ne justifie"),
    (lambda m: col(m, "client")["champs"].append({**champ(m, "produit", "stock"), "nom": "cree_le", "nature": "technique", "origine": "decision:creation"}),
     "champs techniques différents"),                                                                                   # 9
    (lambda m: col(m, "commande")["index"].clear(), "index décidé (REL-001, ATT-015), absent")])                        # 10
def test_schema_fausse(fausser, message):
    mcd, dico, dec, lectures = commandes()
    mpd = construire(mcd, dico, dec, lectures)
    fausser(mpd)
    assert message in " | ".join(coherence.fidelite_documents(mcd, dico, mpd, dec, {"lectures": lectures}))


def test_decision_en_double_ou_sans_effet():
    mcd, dico, dec, lectures = commandes()
    mpd = construire(mcd, dico, dec, lectures)
    dec = {**dec, "documents": {**dec["documents"], "copies": dec["documents"]["copies"] * 2}, "suppressions": [{"association": "REL-009", "action": "cascade"}]}
    pb = " | ".join(coherence.fidelite_documents(mcd, dico, mpd, dec, {"lectures": lectures}))
    assert "copie décidée 2 fois" in pb and "REL-009 : suppression décidée sans effet" in pb


def test_le_maximum_et_les_sous_types_sont_relus():
    m = monde(contraintes=[ctr(1, "maximum", association="REL-001", max=9)])
    dec = decisions(IMBRIQUER)
    mpd = construire(*m, dec)
    regle(mpd, "x", "maximum")["portee"] = "collection"
    assert any("CTR-001" in x for x in coherence.fidelite_documents(*m, mpd, dec, {}))
    m, dec = sous_types(), decisions(lien("REL-001", "referencer"))
    mpd = construire(*m, dec)
    regle(mpd, "personne", "sous_type")["exclusif"] = False
    assert any("SPE-001" in x for x in coherence.fidelite_documents(*m, mpd, dec, {}))


def test_une_copie_peut_rester_correcte_dans_une_collection_d_association():
    m = monde("0,n", "0,n", atts=["ATT-003"])
    construire(*m, decisions(lien("REL-001", "collection"), copies=[copie("ATT-001", "REL-001", "REL-001"), copie("ATT-002", "REL-001", "REL-001")]))


def test_rien_n_est_repris_du_code_qui_construit():
    """La relecture ne prouve quelque chose que si elle est indépendante."""
    noms = set()
    for n in ast.walk(ast.parse((MOTEUR / "coherence_documents.py").read_text(encoding="utf-8"))):
        if isinstance(n, ast.ImportFrom):
            noms |= {n.module, *(a.name for a in n.names)}
        elif isinstance(n, ast.Import):
            noms |= {a.name for a in n.names}
    assert not any(x and x.split(".")[0] == "moteur" for x in noms)


def retirer(m, ou, debut):
    lignes = [x for x in m[ou] if debut in x]
    assert lignes, debut
    m[ou] = [x for x in m[ou] if x not in lignes]


def lecture(m, i):
    return next(l for l in m["lectures"] if l["id"] == i)


def en_trop(m, nom, cle, **k):
    x = copy.deepcopy(col(m, nom)[cle][0])
    col(m, nom)[cle].append({**x, "nom": "en_trop", **k})
    m["hors_base"].append("en_trop (x) : dite, mais demandée par personne")


def sens_contraire(m):
    col(m, "commande")["index"][0]["champs"][0].update(sens="decroissant")


@pytest.mark.parametrize("fausser, message", [
    (sens_contraire, "sens différent de celui du tri"),
    (lambda m: m["collections"].remove(col(m, "client")), "ENT-001 CLIENT : une place attendue, 0"),
    (lambda m: col(m, "client").update(nom="clientx"), "ne désigne pas la clé de CLIENT"),
    (lambda m: col(m, "client")["champs"].pop(0), "ATT-001 : (numero_client) attendue une seule fois"),
    (lambda m: col(m, "client")["champs"][0].update(nature="technique"), "ATT-001 : (numero_client) attendue une seule fois"),
    (lambda m: champ(m, "commande", "client_id").update(multiple=True), "liste, obligation ou maximum différents"),
    (lambda m: regle(m, "commande", "cle_tableau").update(justifie_par=["ENT-009"]), "ou justifiée autrement"),
    (lambda m: lecture(m, "LEC-003").update(acces="cle", par=None), "LEC-003 : lue par la clé, que rien ne donne"),
    (lambda m: lecture(m, "LEC-001").update(acces="parcours", par=None), "LEC-001 : un index sert cette lecture"),
    (lambda m: lecture(m, "LEC-002").update(par=None), "LEC-002 : un index est nommé, ou manque"),
    (lambda m: lecture(m, "LEC-004").update(acces="index_manquant", par=None), "index composite manquant annoncé sans raison"),
    (lambda m: lecture(m, "LEC-001").update(requetes=5), "LEC-001 : 5 requête(s) annoncée(s)"),
    (lambda m: lecture(m, "LEC-002").update(suit=[], requetes=1), "LEC-002 : ATT-001 n'est lue nulle part"),
    (lambda m: lecture(m, "LEC-002")["suit"][0].update(collection="produit"), "aucune référence client_id ne mène à produit"),
    (lambda m: lecture(m, "LEC-002")["suit"][0].update(pour=["ATT-005"]), "client suivie pour une donnée qu'elle n'a pas"),
    (lambda m: col(m, "commande")["index"][0]["champs"][1].update(sens="croissant"), "sens différent de celui du tri"),
    (lambda m: col(m, "commande")["index"][0].update(lectures=[]), "lectures servies inexactes"),
    (lambda m: col(m, "client")["uniques"][0].update(garantie="base"), "garantie « base », « None » attendue"),
    (lambda m: regle(m, "commande", "intervalle").update(garantie="structure"), "garantie « structure », « None » attendue"),
    (lambda m: m["garanties"].update(reference="base"), "garanties : « reference »"),
    (lambda m: m["garanties"].update(transaction="oui"), "garanties : « transaction »"),
    (lambda m: retirer(m, "hors_base", "À contrôler par l'application"), "contrôle « obligatoires » : passé sous silence"),
    (lambda m: retirer(m, "hors_base", "ne vérifie pas que l'élément désigné existe"), "existence de l'élément désigné"),
    (lambda m: retirer(m, "hors_base", "Suppression dans client"), "commande.client_id : suppression : passé sous silence"),
    (lambda m: retirer(m, "hors_base", "valeur par défaut"), "valeur par défaut : passé sous silence"),
    (lambda m: en_trop(m, "client", "uniques", champs=["nom_client"]), "en_trop : ni le modèle ni les décisions ne la demandent"),
    (lambda m: en_trop(m, "facture", "uniques"), "en_trop : ni le modèle"),
    (lambda m: en_trop(m, "commande", "regles", type="cle_tableau", origine="REL-002", justifie_par=["REL-002"], chemin="lignes", champs=["quantite"]),
     "en_trop : ni le modèle"),
    (lambda m: col(m, "client")["uniques"][0].update(justifie_par=["ENT-002"]), "justifiée autrement que par le modèle"),
    (lambda m: col(m, "commande")["taille"].update(octets=12), "commande : taille annoncée 12 octets"),
    (lambda m: col(m, "commande")["taille"].update(limite=None), "commande : taille annoncée"),
    (lambda m: m.update(famille="cle_valeur"), "famille « cle_valeur », « document » choisie"),
    (lambda m: retirer(m, "avertissements", "Aucun traducteur"), "absence de traducteur : passé sous silence"),
    (lambda m: retirer(m, "avertissements", "supprimer un document"), "commande.lignes : suppression du contenant")])
def test_schema_fausse_sur_ce_qui_est_annonce(fausser, message):
    mcd, dico, dec, lectures = commandes()
    mpd = construire(mcd, dico, dec, lectures)
    fausser(mpd)
    assert message in " | ".join(coherence.fidelite_documents(mcd, dico, mpd, dec, {"lectures": lectures}))


def ecarts(m, dec, mpd, lectures=(), famille="document"):
    return " | ".join(coherence.fidelite_documents(*m, mpd, dec, {"lectures": list(lectures)}, famille))


def simple(nom, lectures, *attributs, **k):
    """Une collection de cinq champs, et un index."""
    m = {"entites": [ent(1, "X", *(f"ATT-{n:03}" for n in range(1, 6)))], "associations": [], "contraintes": []}, {"donnees": [att(n, f"d{n}") for n in range(1, 6)]}
    for a, v in k.items():
        m[1]["donnees"][int(a[1:]) - 1] |= v
    dec, famille = decisions(index=[ix(*attributs)] if attributs else [], moteur=moteur(nom)), "cle_valeur" if nom == "dynamodb" else "document"
    return m, dec, construire(*m, dec, lectures, famille), famille


def test_un_index_de_sens_contraire_a_une_lecture_se_voit():
    l = [lec(n, "ENT-001", ["ATT-001"], tri=[("ATT-001", "croissant"), ("ATT-002", s)]) for n, s in ((1, "decroissant"), (2, "croissant"))]
    m, dec, mpd, _ = simple("mongodb", l, "ATT-001", "ATT-002")
    i = mpd["collections"][0]["index"][0]
    lecture(mpd, "LEC-002").update(acces="index", par=i["nom"], remarque=None), i["lectures"].append("LEC-002")
    mpd["avertissements"] = [a for a in mpd["avertissements"] if "LEC-002" not in a]
    assert "LEC-002 : l'accès ne rend pas l'ordre demandé, et rien ne le dit" in ecarts(m, dec, mpd, l)


@pytest.mark.parametrize("fausser, message", [
    (lambda l: l["filtre"].clear(), "le filtre sur ATT-003 manque"),
    (lambda l: l["filtre"][0].update(valeur=9), "le filtre sur ATT-003 manque"),
    (lambda l: l["filtre"].append({"chemin": "note", "operateur": "vide"}), "que la lecture ne demande pas"),
    (lambda l: l["tri"][0].update(sens="decroissant"), "tri différent"),
    (lambda l: l["tri"][0].update(de=1), "tri différent"),
    (lambda l: l.update(tri_par="base"), "à tort"),
    (lambda l: l.pop("tri_par"), "en partie seulement"),
    (lambda l: l["suit"][0].pop("avant"), "à lire d'abord, ou non"),
    (lambda l: l["suit"][0].update(de=1), "pas encore cité"),
    (lambda l: l["suit"][0].update(acces="cle", par=None), "alors que la clé est cherchée, ou ne l'est pas"),
    (lambda l: l["suit"][0].update(acces="index", par="ix_absent"), "ne sert pas ce qui est cherché")])
def test_filtre_tri_et_acces_d_une_lecture_sont_relus(fausser, message):
    m = {"entites": [ent(1, "X", "ATT-001"), ent(2, "Y", "ATT-002", "ATT-003")], "associations": [rel(1, "LIER", ("ENT-001", "0,n"), ("ENT-002", "1,1"))],
         "contraintes": []}, {"donnees": [att(1, "nom x"), att(2, "nom y"), att(3, "note", "entier")]}
    l, dec = [lec(1, "ENT-002", ["ATT-002"], [("ATT-001", ">", "a"), ("ATT-003", "=", 1)], [("ATT-002", "croissant")])], decisions(lien("REL-001", "referencer"))
    mpd = construire(*m, dec, l)
    assert ecarts(m, dec, mpd, l) == ""
    fausser(lecture(mpd, "LEC-001"))
    assert message in ecarts(m, dec, mpd, l)


def test_un_index_composite_qui_manque_ne_se_change_pas_en_index():
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")], [("ATT-002", "croissant")])]
    m, dec, mpd, _ = simple("firestore", l)
    mpd["lectures"][0].update(acces="index")
    assert "LEC-001 : Firestore exige un index composite, que rien n'annonce" in ecarts(m, dec, mpd, l)


def test_un_index_composite_qui_manque_se_voit_aussi_sur_une_copie():
    """La donnée cherchée est à la fois recopiée et la clé de l'élément désigné : elle se lit ici de toute façon."""
    m, l = monde(), [lec(1, "ENT-002", ["ATT-002"], [("ATT-001", "=", "a")], [("ATT-002", "croissant")])]
    dec = decisions(lien("REL-001", "referencer"), copies=[copie("ATT-001", "ENT-002", "REL-001")], moteur=moteur("firestore"),
                    cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}})
    mpd = construire(*m, dec, l)
    assert mpd["lectures"][0]["acces"] == "index_manquant"
    mpd["lectures"][0].update(acces="index")
    assert "Firestore exige un index composite" in ecarts(m, dec, mpd, l)


def test_un_index_incomplet_annonce_se_voit():
    l = [lec(1, "ENT-001", ["ATT-003"], [("ATT-001", "=", "a")])]
    m, dec, mpd, famille = simple("dynamodb", l, "ATT-001", "ATT-002", d2={"obligatoire": False})
    i = mpd["collections"][0]["index"][0]
    lecture(mpd, "LEC-001").update(acces="index", par=i["nom"]), i["lectures"].append("LEC-001")
    assert "ou ignore des documents" in ecarts(m, dec, mpd, l, famille)


@pytest.mark.parametrize("filtre", [(), [("ATT-003", "=", 1)]])
def test_une_collection_suivie_lue_en_entier_ne_se_tait_pas(filtre):
    """Les Y d'un X, sans index sur la référence ; ou les X d'un Y cherché par sa note, sans index sur la note."""
    m = monde()
    m[0]["entites"][1]["attributs"].append("ATT-003")
    l, dec = [lec(1, "ENT-001", ["ATT-001", "ATT-002"], filtre)], decisions(lien("REL-001", "referencer"))
    mpd = construire(*m, dec, l)
    retirer(mpd, "avertissements", "LEC-001 (lecture 1) : y")
    assert "LEC-001 : y lue en entier : passé sous silence" in ecarts(m, dec, mpd, l)


def test_un_document_trop_gros_se_voit(monkeypatch):
    m = monde()
    m[1]["donnees"][1]["longueur"] = 1000
    dec = decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=500), moteur=moteur("dynamodb"))
    monkeypatch.setitem(documents.LIMITES, "dynamodb", {"document": 10 ** 9, "index": 20, "cle": 2048})
    mpd = documents.construire(m[1], {"regles": []}, m[0], {}, dec, "cle_valeur")
    x = col(mpd, "x")
    x["taille"]["limite"] = 409_600
    mpd["avertissements"].append(f"x : au plus {x['taille']['octets']} octets, limite de DynamoDB, 409 600")
    assert "la base en accepte 409600" in ecarts(m, dec, mpd, (), "cle_valeur")


def test_cle_champs_techniques_et_cle_de_liste_sont_relus():
    m = monde("1,n", "0,n", atts=["ATT-003"])
    dec = decisions(IMBRIQUER, cle_primaire={"strategie": "uuid", "exceptions": {"ENT-001": "metier"}}, moteur=moteur("firestore"),
                    colonnes_techniques={"creation": {"tables": "toutes", "auteur": True}})
    bon = construire(*m, dec)
    for fausser, message in [
            (lambda x: x["cle"].update(nom="autre"), "nom ou type de la clé"), (lambda x: x["cle"]["type"].update(longueur=9), "nom ou type de la clé"),
            (lambda x: next(c for c in x["champs"] if c["nom"] == "cree_le").update(obligatoire=False), "nom, type ou obligation d'un champ technique"),
            (lambda x: next(c for c in x["champs"] if c["nom"] == "cree_par")["type"].update(longueur=5), "nom, type ou obligation d'un champ technique"),
            (lambda x: next(c for c in x["champs"] if c["nature"] == "objets").update(cle=[]), "`cle` ne nomme pas la référence")]:
        mpd = copy.deepcopy(bon)
        fausser(col(mpd, "x"))
        assert message in ecarts(m, dec, mpd)
    mpd = copy.deepcopy(bon)
    retirer(mpd, "hors_base", "Firestore refuse une clé")
    assert "x.id : valeurs que Firestore refuse : passé sous silence" in ecarts(m, dec, mpd)


def test_un_verrou_ne_tait_pas_un_champ_libre():
    m = monde(contraintes=[ctr(1, "verrou", attribut="ATT-001", valeurs=["b"], cible="ENT-001")])
    dec = decisions(IMBRIQUER)
    mpd = construire(*m, dec)
    r = regle(mpd, "x", "verrou")
    assert r["libres"] == ["y"]
    r["libres"] = []
    assert "CTR-001 : (verrou)" in ecarts(m, dec, mpd)


def test_un_nom_ne_se_confond_pas_avec_un_plus_long():
    """« x.nom » n'est pas dit par une ligne qui parle de « x.nom_court »."""
    m = {"entites": [ent(1, "X", "ATT-001", "ATT-002")], "associations": [], "contraintes": []}, {"donnees": [att(1, "nom"), att(2, "nom court")]}
    for a in m[1]["donnees"]:
        a["defaut"] = "a"
    mpd = construire(*m, decisions())
    retirer(mpd, "hors_base", "x.nom : la valeur par défaut")
    assert "x.nom : valeur par défaut : passé sous silence" in ecarts(m, decisions(), mpd)


def test_une_lecture_lente_ou_une_grande_taille_ne_se_taisent_pas():
    m = monde()
    m[1]["donnees"][1]["longueur"] = 1000
    dec, l = decisions(lien("REL-001", "imbriquer", dans="ENT-001", max=3000)), [lec(1, "ENT-001", ["ATT-001"])]
    mpd = construire(*m, dec, l)
    mpd["avertissements"] = []
    pb = " | ".join(coherence.fidelite_documents(*m, mpd, dec, {"lectures": l}))
    for attendu in ("LEC-001 : accès", "x : taille proche de la limite", "x.y : longue liste"):
        assert attendu in pb


def test_les_garanties_d_un_traducteur_sont_celles_attendues():
    """Au lot suivant, le traducteur donnera sa table : le schéma d'aujourd'hui ne la respecterait pas."""
    m, dec = monde(), decisions(IMBRIQUER)
    pb = coherence.fidelite_documents(*m, construire(*m, dec), dec, {}, "document", {"unique": "base"})
    assert "uq_x_nom_x : garantie « None », « base » attendue" in pb


def test_une_regle_laissee_a_l_application_est_dite():
    m, dec = monde(), decisions(IMBRIQUER)
    regles = {"regles": [{"id": "RG-001", "enonce": "essai", "destination": ["application"]}]}
    assert coherence.fidelite_documents(*m, construire(*m, dec), dec, {}, "document", None, regles) == [
        "RG-001 : règle laissée à l'application : passé sous silence dans `hors_base`"]
