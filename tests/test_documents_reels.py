"""Les fichiers NoSQL joués sur les vraies bases : MongoDB, émulateur officiel de DynamoDB, émulateur de Firestore. Ignoré si la base manque.

Firestore : un émulateur lancé à part, désigné par FIRESTORE_EMULATOR_HOST. Un émulateur n'est pas le service en ligne."""
import copy
import os

import pytest

from moteur import dialectes_documents, documents, generation
from test_contraintes import CAS as CAS_PRETS, DICO, MCD
from test_documents import commandes, decisions, lien
from test_livraison_nosql import LIVRES
from test_parcours import etape, p  # noqa: F401
from test_parcours_nosql import CHOIX, approuver, nosql
from test_specialisations import CAS as CAS_SOUS_TYPES, MONDES, spe
from test_specialisations import monde as monde_sous_types

REFERENCES = [lien(f"REL-00{n}", "referencer") for n in (1, 2, 3)]
CLIENT = {"inserer": "ENT-001", "alias": "c", "valeurs": {"ATT-001": "1", "ATT-002": "Zoé", "ATT-003": "z@x", "ATT-004": "ici"}}
VIDE = {"inserer": "ENT-002", "alias": "k", "valeurs": {"ATT-014": "K", "ATT-015": "2026-01-01", "REL-001": "c"}}
CAS_COMMANDES = {"preparation": [CLIENT], "cas": [
    {"id": "CAS-001", "phrase": "commande sans ligne", "attendu": "refuse", "justifie_par": ["RG-003"], "viole": {"nature": "obligation", "element": "REL-002"}, "etapes": [VIDE]},
    {"id": "CAS-002", "phrase": "client changé", "attendu": "accepte", "justifie_par": ["RG-003"], "etapes": [{"modifier": "c", "valeurs": {"ATT-002": "Éloïse"}}]}]}
MONDES_ESSAYES = {
    "prets": lambda: (MCD, DICO, decisions(*REFERENCES, lien("REL-004", "imbriquer", dans="ENT-001", max=5, nom="reservations")), [], CAS_PRETS),
    "un niveau": lambda: (*monde_sous_types(spe()), decisions(lien("REL-001", "referencer")), [], CAS_SOUS_TYPES),
    "commandes": lambda: (*commandes(), CAS_COMMANDES),
    **{f"sous-types {n}": lambda n=n: (*MONDES[n], decisions(lien("REL-001", "referencer")), [], CAS_SOUS_TYPES) for n in MONDES}}


def base_reelle(moteur, monkeypatch):
    module = dialectes_documents.charger(moteur)
    if moteur == "firestore":       # les règles valent pour tout un projet de l'émulateur : deux essais lancés ensemble se les remplaceraient
        monkeypatch.setattr(module, "PROJET", f"demo-sddm-{os.getpid()}")       # rétabli après l'essai : test_firestore attend le nom d'origine
    possible, raison = module.disponible()
    if not possible:
        pytest.skip(raison)
    return module


@pytest.mark.parametrize("nom", MONDES_ESSAYES)
@pytest.mark.parametrize("moteur", LIVRES)
def test_la_base_se_comporte_comme_le_plan_le_dit(moteur, nom, monkeypatch):
    module = base_reelle(moteur, monkeypatch)
    mcd, dico, dec, lectures, exemples = copy.deepcopy(MONDES_ESSAYES[nom]())
    if moteur == "firestore":       # refuse les décimaux exacts : le moteur le dit, ce n'est pas l'objet de cet essai
        for a in dico["donnees"]:
            if a["type"] == "decimal":
                a.update(type="entier", precision=None, echelle=None)
    if "donnee" in nom:             # leur donnée « sorte » dit le sous-type : celle des cas communs, « x », n'existe pas ici
        for e, sorte in zip(exemples["preparation"], ("cli", "ens", "cli")):
            e["valeurs"]["ATT-007"] = sorte
        neuvieme = next(c for c in exemples["cas"] if c["id"] == "CAS-009")     # Ali devient client : sa « sorte » aussi
        neuvieme["etapes"][1]["valeurs"]["ATT-007"] = "cli"
    mpd = documents.construire(dico, {"regles": []}, mcd, {"lectures": list(lectures)},
                               {**dec, "moteur": {"nom": moteur, "saisi": None, "version": None}}, LIVRES[moteur][0])
    essai = module.essayer(module.fichiers(mpd), mpd, exemples)
    assert essai.controler(exemples) == [], essai
    if nom in ("prets", "un niveau", "commandes"):      # ailleurs, un sous-type obligatoire que ces cas n'écrivent pas empêche de les jouer
        assert essai.nombres()["accepte"], essai.cas


@pytest.mark.parametrize("moteur", LIVRES)
def test_un_projet_entier_est_declare_teste(p, moteur, monkeypatch):  # noqa: F811
    base_reelle(moteur, monkeypatch)
    nosql(p, LIVRES[moteur][0], {**CHOIX, "moteur": {"nom": moteur, "saisi": None, "version": "8.0" if moteur == "mongodb" else None}})
    etape(p), approuver(p), etape(p), approuver(p)
    assert etape(p) == "generer"
    r = generation.generer(p)
    assert (r["verdict"], r["problemes"]) == ("teste", []), r
