"""Pièges de modélisation : signalés, posés à l'utilisateur, et sans fausse alerte sur un bon modèle."""
import copy
import json
import re
from pathlib import Path

import pytest

from moteur import alertes, controles, projet as pilote
from test_parcours import (DICO, MCD, METIER, approuver, cadrer, donnee, ecrire, etape, extraire, p,  # noqa: F401
                           poser_mcd, question)


def modele(entites, associations, types=None, **marques):
    """entites : {nom: [attributs]}, le premier est l'identifiant ; associations : {nom: ([(entité, min, max)], [attributs])}."""
    dico, n = {"donnees": []}, 0

    def poser(noms):
        nonlocal n
        ids = []
        for x in noms:
            n += 1
            dico["donnees"].append({**donnee(n, x, "CPT-001"), "type": (types or {}).get(x, "texte"), **marques.get(x, {})})
            ids.append(f"ATT-{n:03}")
        return ids
    ids, ents, rels = {}, [], []
    for i, (nom, atts) in enumerate(entites.items(), 1):
        ids[nom], a = f"ENT-{i:03}", poser(atts)
        ents.append({"id": ids[nom], "nom": nom, "identifiant": {"nature": "metier", "attributs": a[:1]}, "attributs": a})
    for i, (nom, (pattes, atts)) in enumerate(associations.items(), 1):
        rels.append({"id": f"REL-{i:03}", "nom": nom, "attributs": poser(atts),
                     "pattes": [{"entite": ids[e], "min": mi, "max": ma} for e, mi, ma in pattes]})
    return alertes.alertes({"entites": ents, "associations": rels, "contraintes": []}, dico)


ADH, LIV = {"ADHERENT": ["numero_adherent", "nom"]}, {"LIVRE": ["isbn", "titre"]}
NN = [("ADHERENT", 0, "n"), ("LIVRE", 0, "n")]


def test_reemprunter_le_meme_livre():
    a = modele({**ADH, **LIV}, {"EMPRUNTER": (NN, ["date_emprunt"])}, {"date_emprunt": "date"})
    assert list(a) == ["HISTORIQUE:REL-001"]
    assert modele({**ADH, **LIV}, {"AIMER": (NN, ["note"])}) == {}


def test_donnee_calculee():
    e = {"FACTURE": ["numero", "montantTotal", "nb_lignes", "nom", "agence", "totalement_paye"], **LIV}
    lien = {"CITER": ([("FACTURE", 0, "n"), ("LIVRE", 0, "n")], [])}
    assert set(modele(e, lien)) == {"DERIVEE:ATT-002", "DERIVEE:ATT-003"}
    assert modele(e, lien, montantTotal={"figee": True}, nb_lignes={"calculee": True}) == {}


def test_cle_etrangere_dessinee_et_cardinalites_inversees():
    e = {**ADH, "CARTE": ["code", "numero_adherent"]}
    a = modele(e, {"AVOIR": ([("ADHERENT", 0, "n"), ("CARTE", 1, "1")], [])})
    assert list(a) == ["RENVOI:ATT-004"] and "inversées" not in a["RENVOI:ATT-004"]
    banal = {"ADHERENT": ["numero", "nom"], "CARTE": ["code", "numero"]}
    assert modele(banal, {"AVOIR": ([("ADHERENT", 0, "n"), ("CARTE", 1, "1")], [])}) == {}
    a = modele(e, {"AVOIR": ([("ADHERENT", 1, "1"), ("CARTE", 0, "n")], [])})
    assert "inversées" in a["RENVOI:ATT-004"]


STAGE = {"STAGE": ["code_stage", "sujet"], "TUTEUR": ["code_tuteur", "nom"], "ENTREPRISE": ["siret", "raison"]}


def test_deux_chemins():
    r = {"ACCUEILLIR": ([("STAGE", 1, "1"), ("ENTREPRISE", 0, "n")], []),
         "ENCADRER": ([("STAGE", 1, "1"), ("TUTEUR", 0, "n")], []), "TRAVAILLER": ([("TUTEUR", 1, "1"), ("ENTREPRISE", 0, "n")], [])}
    a = modele(STAGE, r)
    assert list(a) == ["CHEMINS:ENT-001:ENT-003"] and "ENCADRER puis TRAVAILLER" in a["CHEMINS:ENT-001:ENT-003"]
    del r["ACCUEILLIR"]
    assert modele(STAGE, r) == {}


def test_trois_pattes_paire_et_entite_vide():
    trois = [("STAGE", 0, "n"), ("TUTEUR", 0, "1"), ("ENTREPRISE", 0, "n")]
    assert list(modele(STAGE, {"R": (trois, [])})) == ["DEPENDANCE:REL-001"]
    assert list(modele({**ADH, **LIV}, {"R": ([("ADHERENT", 1, "1"), ("LIVRE", 1, "1")], [])})) == ["FUSION:REL-001"]
    assert list(modele({**ADH, "VILLE": ["ville"]}, {"R": ([("ADHERENT", 1, "1"), ("VILLE", 0, "n")], [])})) == ["VIDE:ENT-002"]


@pytest.mark.parametrize("statut, passe", [("ouverte", False), ("hypothese", False), ("repondue", True)])
def test_seule_une_reponse_ferme_l_alerte(p, statut, passe):  # noqa: F811
    d, m = copy.deepcopy(DICO), copy.deepcopy(MCD)
    d["donnees"][0]["nom"] = "nombre_de_prix"
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), ecrire(p, "dictionnaire", d), poser_mcd(p, m), approuver(p)
    s = pilote.statut(p)
    assert s["etape"] == "confirmer-modele" and s["problemes"][0].startswith("DERIVEE:ATT-001"), "même approuvé, le piège est posé"
    q = question(41, "metier", "calcul", statut=statut, alerte="DERIVEE:ATT-001")
    assert (alertes.a_confirmer(m, d, [q]) == []) == passe
    if passe:
        ecrire(p, "questions", {"questions": [*METIER, q]})
        assert etape(p) == "valider-mcd", "la réponse au piège est validée avec le modèle"
        approuver(p)
        assert etape(p) == "questionner-technique"


@pytest.mark.parametrize("type_", ["date", "date_heure"])
def test_entite_date_ajoutee_pour_historiser(type_):
    """Le guide propose d'ajouter une entité DATE à une association : ni entité vide, ni historique à signaler."""
    e = {**ADH, **LIV, "JOUR": ["jour"]}
    trois = [("ADHERENT", 0, "n"), ("LIVRE", 0, "n"), ("JOUR", 0, "n")]
    assert modele(e, {"EMPRUNTER": (trois, ["date_retour"])}, {"jour": type_, "date_retour": "date"}) == {}


def test_entite_date_reconnue_a_son_type_pas_a_son_nom():
    trois = [("ADHERENT", 0, "n"), ("LIVRE", 0, "n"), ("DATE", 0, "n")]
    a = modele({**ADH, **LIV, "DATE": ["date"]}, {"EMPRUNTER": (trois, ["date_retour"])}, {"date_retour": "date"})
    assert set(a) == {"HISTORIQUE:REL-001", "VIDE:ENT-003"}, "un identifiant texte ne date rien"
    a = modele({**ADH, **LIV, "JOUR": ["jour", "ferie"]}, {"EMPRUNTER": (trois[:2] + [("JOUR", 0, "n")], ["date_retour"])},
               {"jour": "date", "date_retour": "date"})
    assert set(a) == {"HISTORIQUE:REL-001"}, "un jour qui porte d'autres données est un objet du métier"


# --- normalisation : une valeur par donnée, et chaque donnée dépend de l'identifiant -------------
def seule(nom, atts, types=None, **marques):
    """Une entité reliée à LIVRE par une association saine."""
    return modele({nom: atts, **LIV}, {"LIER": ([(nom, 0, "n"), ("LIVRE", 0, "n")], [])}, types, **marques)


def test_client_mal_normalise():
    a = seule("CLIENT", ["numero_client", "telephones", "adresse", "ville", "code postal"])
    assert set(a) == {"LISTE:ATT-002", "TRANSITIVE:ATT-004"}, "avec sa ville à côté, l'adresse est déjà découpée"
    assert "code postal" in a["TRANSITIVE:ATT-004"] and all(x.rstrip().endswith("?") for x in a.values())


@pytest.mark.parametrize("nom", ["telephones", "liste_couleurs", "numerosTelephone", "e-mails", "mots clés"])
def test_plusieurs_valeurs_dans_une_donnee(nom):
    assert set(seule("CLIENT", ["code", nom])) == {"LISTE:ATT-002"}


def test_donnees_numerotees():
    a = seule("CLIENT", ["code", "telephone1", "telephone2", "telephone3"])
    assert set(a) == {"LISTE:ATT-002"} and "telephone1, telephone2, telephone3" in a["LISTE:ATT-002"]
    assert seule("CLIENT", ["code", "adresse_ligne1", "adresse_ligne2", "article_82"]) == {}


@pytest.mark.parametrize("nom", ["adresse", "adresse_client", "Adresse de livraison", "nom_prenom", "nom et prénom", "coordonnées"])
def test_plusieurs_informations_dans_une_donnee(nom):
    assert set(seule("CLIENT", ["code", nom])) == {"COMPOSE:ATT-002"}


@pytest.mark.parametrize("atts", [["code_categorie", "libelle_categorie"], ["categorie_id", "categorie_nom"],
                                  ["codeTva", "tauxTva"], ["numero_fournisseur", "nom_fournisseur"]])
def test_donnee_qui_depend_d_une_autre(atts):
    a = seule("PRODUIT", ["reference", *atts])
    assert set(a) == {"TRANSITIVE:ATT-003"} and atts[0] in a["TRANSITIVE:ATT-003"]


def test_entite_sans_donnee():
    def m(pattes):
        ents = [{"id": f"ENT-00{i}", "nom": n, "identifiant": {"nature": "technique", "attributs": []}, "attributs": a}
                for i, n, a in ((1, "SALLE", []), (2, "SITE", ["ATT-001"]), (3, "COURS", ["ATT-002"]))]
        return alertes.alertes({"entites": ents, "contraintes": [], "associations": [
            {"id": f"REL-00{i}", "nom": f"R{i}", "attributs": [], "pattes": p} for i, p in enumerate(pattes, 1)]},
            {"donnees": [donnee(1, "nom", "CPT-001"), donnee(2, "sujet", "CPT-001")]})

    def lien(e, mini, maxi):
        return [{"entite": "ENT-001", "min": mini, "max": maxi}, {"entite": e, "min": 0, "max": "n"}]
    assert set(m([lien("ENT-002", 1, "1")])) == {"VIDE:ENT-001"}
    assert m([lien("ENT-002", 1, "1"), lien("ENT-003", 1, "1")]) == {}, "elle relie deux entités : une inscription, par exemple"


@pytest.mark.parametrize("nom, atts", [
    ("CLIENT", ["code", "pays", "statut", "commentaires", "remarques", "adresse_email", "adresse ip", "temps", "devis", "status", "address"]),
    ("CLIENT", ["code", "rue", "adresse", "commune"]),
    ("ADRESSE", ["code", "rue", "code_postal", "ville"]),
    ("VILLE", ["code_insee", "code_postal", "ville"]),
    ("CATEGORIE", ["code", "code_categorie", "libelle_categorie"]),
    ("PERSONNE", ["matricule", "numero_rue", "nom_rue", "numero_telephone", "type_telephone", "nom", "prenom"]),
    ("PRODUIT", ["reference_produit", "libelle_produit", "prix_hors_taxe", "taux_tva", "stock"]),
    ("COMMANDE", ["numero", "code_promo", "date_commande", "nom_livraison"]),
])
def test_modele_sain_sans_alerte(nom, atts):
    assert seule(nom, atts) == {}


def test_normalisation_marques_et_types():
    e = ["numero", "code_tva", "taux_tva", "adresse", "pages", "jours"]
    vus = seule("FACTURE", e, {"pages": "entier"}, jours={"valeurs": ["lundi", "mardi"]})
    assert set(vus) == {"TRANSITIVE:ATT-003", "COMPOSE:ATT-004"}, "ni un nombre, ni une liste fermée de choix"
    assert seule("FACTURE", e, {"pages": "entier"}, jours={"calculee": True}, taux_tva={"figee": True}, adresse={"figee": True}) == {}


def test_jeu_d_exemple_sans_alerte_de_normalisation():
    ex = Path(__file__).parent / "exemple"
    m, d = (json.loads((ex / f"{n}.json").read_text(encoding="utf-8")) for n in ("mcd", "dictionnaire"))
    assert not [c for c in alertes.alertes(m, d) if c.split(":")[0] in ("LISTE", "COMPOSE", "TRANSITIVE", "VIDE")]


def test_code_d_alerte_accepte_par_le_questionnaire():
    a = seule("CLIENT", ["code", "telephones", "adresse", "code_tva", "taux_tva"])
    qs = [question(40 + i, "metier", "autre", alerte=c) for i, c in enumerate(a)]
    assert len(qs) == 3 and controles.schema("questions", {"questions": qs}) == []


def test_chaque_alerte_a_son_correctif_dans_le_guide():
    """L'étape « confirmer-modele » renvoie au guide : un code sans explication laisserait l'agent improviser."""
    sddm = Path(__file__).resolve().parents[1] / ".sddm"
    codes = {c for f in (sddm / "moteur").glob("*.py") for c in re.findall(r'\[f"([A-Z]+):\{', f.read_text(encoding="utf-8"))}
    assert {"HISTORIQUE", "LISTE", "TRANSITIVE"} <= codes
    guide = (sddm / "skills/proposer-mcd/guide.md").read_text(encoding="utf-8")
    assert not {c for c in codes if f"| `{c}` |" not in guide}
