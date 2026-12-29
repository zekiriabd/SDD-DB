"""Défauts de conversion signalés tôt et en clair, et choix propres à chaque base (index, texte long)."""
import copy

import pytest

from moteur import controles, dialectes, exemples, mld
from moteur.dialectes.base import attendu, ecarts
from test_dialectes import base, d  # noqa: F401
from test_mld import SRC, convertir, modele, resume
from test_parcours import DICO, MCD, REGLES, SRC as PREUVE, cadrer, donnee, ecrire, extraire, p, poser_mcd  # noqa: F401


def mcd_avec(*, entites=None, associations=None):
    m = copy.deepcopy(MCD)
    for i, champs in (entites or {}).items():
        m["entites"][i].update(champs)
    m["associations"] += [{**r, "sources": PREUVE, "pattes": [{**x, "sources": PREUVE} for x in r["pattes"]]}
                          for r in associations or []]
    return m


def lien(i, nom, livre=None, auteur=None):
    """Seconde association LIVRE 1,1 / AUTEUR 0,n : sa clé étrangère tombe dans la même table que REL-001."""
    return {"id": f"REL-{i:03}", "nom": nom, "attributs": [], "phrases": ["a", "b"], "sources": SRC,
            "pattes": [{"entite": "ENT-001", "min": 0, "max": "n", **({"role": auteur} if auteur else {})},
                       {"entite": "ENT-002", "min": 1, "max": "1", **({"role": livre} if livre else {})}]}


def problemes(p, m, dico=DICO):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p, m), ecrire(p, "dictionnaire", dico)
    return controles.mcd(p)


# --- a : deux associations sans rôle entre les mêmes entités ---------------------------
def test_deux_associations_vers_la_meme_entite_demandent_un_role(p):  # noqa: F811
    m = mcd_avec(associations=[lien(2, "PREFACER")])
    pb = problemes(p, m)
    assert any("REL-001" in x and "REL-002" in x and "donne un rôle à la patte AUTEUR" in x for x in pb), pb
    with pytest.raises(ValueError, match="donne un rôle"):
        mld.construire(DICO, REGLES, m, controles.ESSAI)


def test_un_role_suffit_a_distinguer_deux_associations(p):  # noqa: F811
    pb = problemes(p, mcd_avec(associations=[lien(2, "PREFACER", auteur="préfacier")]))
    assert [x for x in pb if "aucun lien validé" not in x] == []


def test_deux_pattes_de_meme_role_refusees(p):  # noqa: F811
    m = mcd_avec(associations=[{**lien(2, "CITER"), "pattes": [{"entite": "ENT-001", "min": 0, "max": "n", "role": "Cité"},
                                                              {"entite": "ENT-001", "min": 0, "max": "n", "role": "cite"}]}])
    assert any("REL-002" in x and "même rôle" in x for x in problemes(p, m))


# --- b : identifiant relatif sans attribut propre --------------------------------------
@pytest.mark.parametrize("auteur, refuse", [("n", True), ("1", False)])
def test_identifiant_relatif_sans_attribut_propre(p, auteur, refuse):  # noqa: F811
    m = mcd_avec(entites={1: {"identifiant": {"nature": "relatif", "attributs": [], "relatif_a": ["ENT-001"]}}})
    m["associations"][0]["pattes"][0]["max"] = auteur
    pb = problemes(p, m)
    assert any("ENT-002" in x and "identifiant relatif sans attribut propre" in x for x in pb) == refuse, pb


# --- f, g : noms dont on ne peut pas tirer une table ou une colonne -------------------
def test_nom_sans_lettre_ni_chiffre_refuse(p):  # noqa: F811
    assert any("ENT-001" in x and "€" in x for x in problemes(p, mcd_avec(entites={0: {"nom": "€"}})))
    d = copy.deepcopy(DICO)
    d["donnees"][0]["nom"] = "%"
    assert any("ATT-001" in x and "%" in x for x in problemes(p, MCD, d))
    assert any("REL-002" in x and "rôle" in x for x in problemes(p, mcd_avec(associations=[lien(2, "PREFACER", auteur="€")])))


@pytest.mark.parametrize("nom", ["id", "Id", "ID", " id "])
def test_attribut_nomme_comme_la_cle_technique(p, nom):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0]["nom"] = nom
    pb = problemes(p, MCD, d)
    assert any("ATT-001" in x and "clé technique" in x for x in pb), pb


# --- e : rôles dont l'un commence comme l'autre ----------------------------------------
class Neutre:
    citer = staticmethod(str)
    litteral = staticmethod(lambda v, base: repr(v))


def test_roles_dont_l_un_commence_comme_l_autre():
    mcd = modele(["PERSONNE"], [("PERSONNE", "0,n", "chef"), ("PERSONNE", "0,n", "chef adjoint")], "SECONDER")
    mcd["entites"][0]["attributs"] = ["ATT-001"]
    mpd = mld.construire({"donnees": [donnee(1, "nom", "CPT-001")]}, {"regles": []}, mcd, controles.ESSAI)
    cas = {"preparation": [{"inserer": "ENT-001", "alias": x, "valeurs": {"ATT-001": x}} for x in "ab"],
           "cas": [{"id": "CAS-001", "phrase": "x", "attendu": "accepte", "justifie_par": ["RG-001"],
                    "etapes": [{"inserer": "REL-001", "alias": "s", "valeurs": {"chef": "a", "Chef Adjoint": "b"}}]}]}
    (c,) = exemples.instructions(Neutre, mpd, cas)
    assert c["sql"][-1].startswith("INSERT INTO seconder (chef_id, chef_adjoint_id)")
    cas["cas"][0]["etapes"][0]["valeurs"] = {"che": "a", "chef adjoint": "b"}
    with pytest.raises(ValueError, match="che : lien introuvable"):
        exemples.instructions(Neutre, mpd, cas)


# --- c : index simple en double d'une unicité ------------------------------------------
def un_a_un():
    """A 0,1 / B 0,1 : la clé étrangère est facultative et unique. A porte aussi un texte long."""
    mcd = modele(["A", "B"], [("A", "0,1"), ("B", "0,1")])
    mcd["entites"][0]["attributs"] = ["ATT-001"]
    dico = {"donnees": [{**donnee(1, "note", "CPT-001"), "longueur": 5000, "obligatoire": False}]}
    return mcd, dico, mld.construire(dico, {"regles": []}, mcd, controles.ESSAI)


@pytest.mark.parametrize("nom, index", [("postgresql", []), ("mysql", []), ("sqlserver", [["b_id"]]), ("oracle", [["B_ID"]])])
def test_index_simple_seulement_si_l_unicite_ne_sert_pas_aux_recherches(nom, index):
    _, _, mpd = un_a_un()
    assert resume(mpd)["a"]["index"] == [["b_id"]], "le schéma neutre demande toujours l'index"
    dialecte = dialectes.charger(nom)
    assert attendu(dialecte, mpd)[dialecte.nom_physique("a")]["index"] == index
    assert ("ix_a_b_id" in dialecte.generer(mpd).lower()) == bool(index)


# --- d : la longueur d'un texte long est gardée par toutes les bases --------------------
@pytest.mark.parametrize("nom, garde", [("sqlserver", "DATALENGTH([note]) <= 10000"), ("oracle", 'LENGTH("NOTE") <= 5000')])
def test_longueur_d_un_texte_long_gardee_par_un_controle(nom, garde):
    _, _, mpd = un_a_un()
    assert garde in dialectes.charger(nom).generer(mpd)


def test_un_a_un_et_texte_long_sur_une_vraie_base(d, base):  # noqa: F811
    mcd, dico, mpd = un_a_un()
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    cas = {"preparation": [], "cas": [
        {"id": f"CAS-00{i}", "phrase": phrase, "attendu": voulu, "justifie_par": ["RG-001"],
         "etapes": [{"inserer": "ENT-001", "alias": "a", "valeurs": {"ATT-001": "é" * n}}]}
        for i, (phrase, voulu, n) in enumerate((("5000 caractères passent", "accepte", 5000),
                                               ("5001 caractères sont refusés", "refuse", 5001)), 1)]}
    assert exemples.jouer(base, exemples.instructions(d, mpd, cas)) == []
