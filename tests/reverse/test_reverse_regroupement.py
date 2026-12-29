"""Modules : regroupement par nom ou par dépendances, numéros stables d'une lecture à l'autre. Porté de SDD_Pro."""
import pytest
from outils_reverse import PROC, introspection, lecture, ligne, objet

from sdd_reverse import db_introspect as dbi
from sdd_reverse import proc_module_clusterer as pmc
from sdd_reverse.proc_module_clusterer import cluster, cluster_with_report, learn_name_profile, parse_routine_name
from sdd_reverse_scripts.reverse_proc_introspect import _clustering_summary, build_inventory


def routines(*noms, **signaux):
    return [{"name": n, "signals": dict(signaux.get(n, {}))} for n in noms]


# --- structure des noms propre à la base ---------------------------------------------------------
@pytest.mark.parametrize("noms", [[], ["usp_Client_Get", "usp_Client_Insert"]])
def test_trop_peu_de_noms_pas_de_statistique(noms):
    p = learn_name_profile(noms)
    assert p["usable"] is False and p["structural"] == p["actions"] == set() and p["stats"]["names"] == len(noms)


BI = ["SP_BI_Campgne_Select", "SP_BI_Campgne_DeleteById", "SP_BI_Facture_Select", "STP_BI_Facture_Insert", "STP_BI_Contact_Select",
      "STP_BI_Contact_Update", "SP_BI_Devis_Select", "SP_BI_Devis_Insert", "SP_BI_Avoir_Select", "STP_BI_Avoir_Update"]
CLIENT = ["Zq_Client_Select", "Zq_Client_Insert", "Zq_Client_Update", "Zq_Client_Delete", "Zq_ClientAdresse_Select", "Zq_ClientContact_Insert",
          "Zq_Client_Liste", "Zq_Client_Compter", "Zq_ClientFacture_Select", "Zq_Client_Valider"]
ADS = ["SP_API_ShopperAds_Liste", "SP_API_ShopperAds_Insert", "SP_API_ShopperAds_Update", "SP_API_ShopperClicks_Liste", "SP_API_ShopperClicks_Insert",
       "SP_API_Facture_Liste", "SP_API_Facture_Insert", "SP_API_Contact_Liste"]


@pytest.mark.parametrize("noms, marque, objets, nom, objet_", [
    (BI, "bi", ("campgne", "facture", "contact", "devis", "avoir", "sp"), "STP_BI_Facture_Insert", "Facture"),
    (CLIENT, "zq", ("client",), "Zq_Client_Select", "Client"),                       # présent partout, mais c'est l'objet métier
    (ADS, "api", ("shopperads", "shopper"), "SP_API_ShopperAds_Insert", "ShopperAds")])      # une bosse ne coupe pas un mot
def test_prefixes_de_la_base_reconnus(noms, marque, objets, nom, objet_):
    p = learn_name_profile(noms)
    assert p["usable"] and marque in p["structural"] and not p["structural"] & set(objets) and parse_routine_name(nom, p)["object"] == objet_
    assert learn_name_profile(noms) == p and p["stats"]["names"] == len(noms)
    assert p["stats"]["dfThreshold"] == max(pmc._PROFILE_MIN_DF, round(pmc._PROFILE_DF_RATIO * len(noms)))


def test_verbe_propre_a_la_base_et_effet_du_profil():
    p = learn_name_profile([f"SP_{o}_Zzqry" for o in ("Client", "Facture", "Contact", "Devis", "Avoir", "Commande", "Reglement", "Livraison")])
    assert "zzqry" in p["actions"] and "zzqry" not in p["structural"]
    p = learn_name_profile([f"STP_Zx_{o}_Select" for o in ("Client", "Facture", "Contact", "Devis", "Avoir", "Commande", "Reglement", "Livraison")])
    assert parse_routine_name("STP_Zx_Client_Select", p)["object"] == "Client" != parse_routine_name("STP_Zx_Client_Select")["object"]


@pytest.mark.parametrize("nom, verbe, objet_", [
    ("usp_Contact_Insert", "create", "Contact"), ("usp_Contact_Delete", "delete", "Contact"), ("usp_GetContactList", "read", "Contact"),
    ("sp_UpdateOrder", "update", "Order"), ("usp_Order_Create", "create", "Order")])
def test_verbe_et_objet(nom, verbe, objet_):
    p = parse_routine_name(nom)
    assert (p["verb"], p["object"]) == (verbe, objet_)


# --- regroupement par nom ------------------------------------------------------------------------
@pytest.mark.parametrize("noms, modules, rattaches", [
    (["usp_Contact_Insert", "usp_GetContactList", "usp_Order_Create", "usp_UpdateOrder"], {"Contact": 2, "Order": 2}, {}),
    (["usp_Client_Insert", "usp_Client_Get", "usp_ClientAdresse_Insert", "usp_ClientAdresse_Get"], {"Client": 4}, {"ClientAdresse": "Client"}),
    (["usp_ClientAdresse_Insert", "usp_ClientAdresse_Get"], {"ClientAdresse": 2}, {}),                     # aucun parent inventé
    (["usp_Client_Get", "usp_Client_Insert", "usp_Clientele_Get"], {"Client": 2, "Clientele": 1}, {}),
    (["usp_Client_Get", "usp_Client_Insert", "usp_AdresseClient_Get"], {"Client": 2, "AdresseClient": 1}, {}),
    (["usp_Commande_Get", "usp_CommandeLot_Get", "usp_CommandeLotBordereau_Get"], {"Commande": 3},
     {"CommandeLot": "Commande", "CommandeLotBordereau": "Commande"}),
    (["usp_Process", "usp_MiscThing_Get", "usp_Run"], {"Misc": 1, "MiscThing": 1, "Run": 1}, {}),
    (["usp_CampgnePV_Select", "usp_CampgnePV_Insert"], {"CampgnePV": 2}, {})])
def test_modules_par_nom(noms, modules, rattaches):
    m, r = cluster_with_report(routines(*noms), use_cohesion=False)
    assert ({k: len(v) for k, v in m.items()}, r["subObjectMerges"]) == (modules, rattaches)


def test_sous_objet_garde_son_nom_et_table_ecrite_en_secours():
    r = routines("usp_Client_Get", "usp_ClientAdresse_Get")
    cluster(r, use_cohesion=False)
    assert [(x["module"], x["object"]) for x in r] == [("Client", "Client"), ("Client", "ClientAdresse")]
    assert set(cluster(routines("usp_Process", usp_Process={"tablesWritten": ["Invoices"]}))) == {"Invoice"}


# --- noms inexploitables : les dépendances --------------------------------------------------------
def test_choix_automatique():
    m, r = cluster_with_report(routines(*(f"usp_{o}_{v}" for o in ("Client", "Facture", "Contact") for v in ("Insert", "Get", "Update"))))
    assert r["strategy"] == "naming" and "degraded" not in r and set(m) == {"Client", "Facture", "Contact"}
    petit = routines("usp_Alpha_Get", "usp_Beta_Get", "usp_Gamma_Get")
    assert len(petit) < pmc._AUTO_MIN_ROUTINES and cluster_with_report(petit)[1]["strategy"] == "naming"


def test_noms_inexploitables_regroupes_par_tables():
    groupes = {"dbo.Facture": ("Zeta", "Kappa", "Omega", "Sigma"), "dbo.Client": ("Delta", "Theta", "Lambda", "Iota")}
    s = {f"usp_{n}_Run": {"tablesRead": [t], "tablesWritten": [t]} for t, noms in groupes.items() for n in noms}
    m, r = cluster_with_report(routines(*s, **s))
    assert r["strategy"] == "cohesion" and "naming unusable" in r["reason"] and len(m) < r["modulesByNaming"] and r["fragmentation"] >= pmc._AUTO_FRAGMENTATION


def test_ni_noms_ni_dependances_c_est_dit():
    rs = routines(*(f"usp_Obj{i}_Run" for i in range(10)))
    m, r = cluster_with_report(rs)
    assert r["strategy"] == "naming" and r["degraded"] and len(m) == 10 and all(x["name"] in [y["name"] for y in m[x["module"]]] for x in rs)


@pytest.mark.parametrize("force, strategie", [(True, "cohesion"), (False, "naming")])
def test_strategie_imposee(force, strategie):
    r = cluster_with_report(routines(*(f"usp_Obj{i}_Run" for i in range(10))), use_cohesion=force)[1]
    assert (r["strategy"], r["reason"]) == (strategie, "forced") and "profile" in r


def test_fragmentation_mesuree_apres_rattachement_et_rien_de_perdu():
    noms = [f"usp_{p}{s}_Get" for p in ("Client", "Facture", "Contact", "Devis", "Avoir") for s in ("", "Bordereau")]
    m, r = cluster_with_report(routines(*noms), use_cohesion=False)
    assert (len(m), len(r["subObjectMerges"]), r["fragmentation"]) == (5, 5, 0.5) and sorted(x["name"] for v in m.values() for x in v) == sorted(noms)


@pytest.mark.parametrize("rapport, presents", [
    ({"strategy": "naming", "fragmentation": 0.2}, ["nommage"]), ({"strategy": "cohesion", "fragmentation": 0.82}, ["cohésion", "inexploitable", "0.82"]),
    ({"strategy": "naming", "fragmentation": 0.9, "degraded": True}, ["dégradé"]), ({"strategy": "naming", "subObjectMerges": {"a": "b", "c": "b"}}, ["2 sous-objet(s)"]),
    ({}, ["nommage"]), (None, ["nommage"])])
def test_strategie_dite_en_une_ligne(rapport, presents):
    ligne_ = _clustering_summary(rapport)
    assert "\n" not in ligne_ and all(x in ligne_ for x in presents)


# --- inventaire ----------------------------------------------------------------------------------
def test_deux_user_stories_d_un_module_n_ont_jamais_le_meme_nom():
    lu = lecture(*(objet(f"dbo.usp_{o}_Get") for o in ("Client", "ClientAdresse", "Facture")), objet("dbo.usp_Contact_Insert"), objet("dbo.usp_Contact_Add"))
    for i, p in enumerate(lu["procedures"]):
        p["id"] = f"SP-{i}"
    inv = build_inventory(lu, project="Ventes")
    noms = {u["suggestedName"]: [p["usName"] for p in u["procedures"]] for u in inv["units"]}
    assert set(noms) == {"Client", "Facture", "Contact"} and "usp-ClientAdresse-Get" in noms["Client"]
    assert all(len(set(v)) == len(v) for v in noms.values()) and inv["_clusteringReport"]["subObjectMerges"] == {"ClientAdresse": "Client"}


def test_seconde_lecture_agrandit_le_module_sans_rien_renumeroter(tmp_path):
    a = dbi.write_snapshot(tmp_path, introspection([ligne("dbo.usp_Contact_Insert", PROC, "CREATE PROCEDURE x AS INSERT INTO Contacts(a) VALUES (1)")]))
    inv_a = build_inventory(a, project="Ventes")
    b = dbi.write_snapshot(tmp_path, introspection([ligne("dbo.usp_Contact_Delete", PROC, "CREATE PROCEDURE y AS DELETE FROM Contacts"),
                                                    ligne("dbo.usp_Achat_Insert", PROC, "CREATE PROCEDURE z AS INSERT INTO Achats(a) VALUES (1)")]))
    lu = dbi.merge_introspection(a, b)
    inv_b = build_inventory(lu, project="Ventes", prior=inv_a)
    u, v = (next(x for x in i["units"] if x["suggestedName"] == "Contact") for i in (inv_a, inv_b))
    assert u["id"] == v["id"] and inv_a["_featAllocations"][u["id"]] == inv_b["_featAllocations"][v["id"]] == 1 and lu["summary"]["proceduresCount"] == 3
    avant, apres = ({p["fqName"]: (p["usIndex"], p["usName"]) for p in x["procedures"]} for x in (u, v))
    assert apres["dbo.usp_Contact_Insert"] == avant["dbo.usp_Contact_Insert"] and len({n for n, _ in apres.values()}) == 2
    dbi.write_snapshot(tmp_path, lu)      # réécrire l'ensemble garde les corps déjà lus
    assert "INSERT INTO Contacts" in (tmp_path / ".sys/proc-snapshot/dbo.usp_Contact_Insert.sql").read_text(encoding="utf-8")


def test_numero_de_module_jamais_repris():
    a, b, c = (lecture({**objet(f"dbo.usp_{o}_Get"), "id": "SP-1"}) for o in ("Client", "Facture", "Devis"))
    n = {}
    inv = None
    for x in (a, b, c):
        inv = build_inventory(x, project="Ventes", prior=inv)
        n |= {u["suggestedName"]: inv["_featAllocations"][u["id"]] for u in inv["units"]}
    assert n == {"Client": 1, "Facture": 2, "Devis": 3}
