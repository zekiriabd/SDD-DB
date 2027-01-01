"""Suppression « annuler » : la ligne reste, son lien est vidé. Seulement quand le modèle permet l'absence de lien."""
import copy

import pytest

from moteur import coherence, controles, dessin, dialectes, exemples, exports, mld, page_mpd
from moteur.commun import ErreurProjet
from moteur.dialectes.base import attendu, ecarts
from test_dialectes import base, d  # noqa: F401
from test_mld import convertir, modele, supprimer
from test_parcours import donnee

ANNULER = supprimer("ENT-002", "annuler")


def employes(verrou=None, sauf=()):
    """Un employé a au plus un service. `verrou` : entité dont l'état fige l'employé."""
    m = modele(["EMPLOYE", "SERVICE"], [("EMPLOYE", "0,1"), ("SERVICE", "0,n")], "TRAVAILLER")
    m["entites"][0]["attributs"], m["entites"][1]["attributs"] = ["ATT-001", "ATT-002"], ["ATT-003", "ATT-004"]
    dico = {"donnees": [{**donnee(i, n, "CPT-001"), "longueur": 20} for i, n in
                        enumerate(("nom", "etat", "code", "etat service"), 1)]}
    if verrou:
        m["contraintes"] = [{"id": "CTR-001", "justifie_par": ["RG-001"], "type": "verrou", "cible": "ENT-001", "valeurs": ["clos"],
                             "attribut": {"ENT-001": "ATT-002", "ENT-002": "ATT-004"}[verrou], "sauf": list(sauf)}]
    return m, dico, mld.construire(dico, {"regles": []}, m, {**controles.ESSAI, **ANNULER})


def cas(etat="ouvert", etat_service="ouvert", attendu_="accepte"):
    return {"preparation": [
        {"inserer": "ENT-002", "alias": "s", "valeurs": {"ATT-003": "S1", "ATT-004": "ouvert"}},
        {"inserer": "ENT-001", "alias": "e", "valeurs": {"ATT-001": "Ana", "ATT-002": etat, "REL-001": "s"}},
        {"modifier": "s", "valeurs": {"ATT-004": etat_service}}],
        "cas": [{"id": "CAS-001", "phrase": "suppression du service", "attendu": attendu_, "etapes": [{"supprimer": "s"}]}]}


def test_annuler_dans_le_schema_neutre():
    m, dico, mpd = employes()
    (f,) = [f for t in mpd["tables"] for f in t["cles_etrangeres"]]
    assert f["suppression"] == "annuler" and controles.schema("mpd-relationnel", mpd) == []
    dec = {**controles.ESSAI, **ANNULER}
    assert coherence.fidelite(m, dico, mpd, dec) == []
    faux = copy.deepcopy(mpd)
    next(f for t in faux["tables"] for f in t["cles_etrangeres"])["suppression"] = "cascade"
    assert any("annuler attendu" in x for x in coherence.fidelite(m, dico, faux, dec))


@pytest.mark.parametrize("pattes, patte", [
    ([("A", "1,1"), ("B", "0,n")], "ENT-002"),      # lien obligatoire
    ([("A", "0,n"), ("B", "0,n")], "ENT-002"),      # table d'association
    ([("A", "0,n"), ("B", "0,n")], None)])
def test_annuler_refuse_sur_un_lien_obligatoire(pattes, patte):
    with pytest.raises(ValueError, match="annuler.*facultatif"):
        convertir(modele(["A", "B"], pattes), **supprimer(patte, "annuler"))


def test_annuler_se_lit_partout():
    mpd = employes()[2]
    dec = {"moteur": {"nom": "postgresql", "saisi": None, "version": None}}
    r = {"moteur": "postgresql", "verdict": "teste", "cas_joues": 0, "raison": None, "problemes": []}
    assert "lien vidé à la suppression" in dessin.physique("x", mpd, dec, r, "0")
    assert "[delete: set null]" in exports.dbml(mpd, lambda c: "x")
    page = page_mpd.donnees("x", mpd, dec, r, [], None, "0", [])
    assert [f["annuler"] for t in page["tables"] for f in t["liens"]] == [True]


def test_sql_server_refuse_les_chemins_multiples():
    mpd = convertir(modele(["PERSONNE"], [("PERSONNE", "0,1", "suivant"), ("PERSONNE", "0,n", "chef")]), **supprimer("chef", "annuler"))
    with pytest.raises(ErreurProjet, match="plusieurs chemins"):
        dialectes.charger("sqlserver").generer(mpd)
    assert "ON DELETE SET NULL" in dialectes.charger("postgresql").generer(mpd)


def test_mysql_refuse_un_verrou_contourne():
    """MySQL vide le lien sans déclencher les triggers de la table fille."""
    mysql = dialectes.charger("mysql")
    with pytest.raises(ValueError, match="contourné"):
        mysql.generer(employes("ENT-001")[2])
    mysql.generer(employes("ENT-001", ["REL-001"])[2]), mysql.generer(employes("ENT-002")[2])


def test_oracle_laisse_vider_le_lien_vers_la_table_supprimee():
    o = dialectes.charger("oracle")
    vide = 'NOT (:OLD."SERVICE_ID" IS NOT NULL AND :NEW."SERVICE_ID" IS NULL)'
    assert "ON DELETE SET NULL" in o.generer(employes("ENT-002")[2]) and vide in o.generer(employes("ENT-002")[2])


@pytest.mark.parametrize("verrou, x", [
    (None, cas()), ("ENT-002", cas(etat_service="clos")), ("ENT-001", cas(etat="ouvert")),
    ("ENT-001", cas(etat="clos", attendu_="refuse"))], ids=["simple", "service clos", "employe ouvert", "employe clos"])
def test_sur_une_vraie_base(d, base, verrou, x):  # noqa: F811
    if d.NOM == "mysql" and verrou == "ENT-001":
        return      # refusé à la génération, voir plus haut
    mpd = employes(verrou)[2]
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    (c,) = exemples.instructions(d, mpd, x)
    assert exemples.jouer(base, [c]) == []
    if c["attendu"] == "accepte":
        q = d.citer
        assert base.jouer(c["sql"] + [f"UPDATE {q('employe')} SET {q('nom')} = 'vu' WHERE {q('service_id')} IS NULL"]) is None
