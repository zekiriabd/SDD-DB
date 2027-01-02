"""Les écrans passent dans le parcours : HTML vérifié mot à mot, image montrée à l'utilisateur."""
import copy

import pytest

from moteur import commun, controles, dossier, ecrans
from test_parcours import DICO, METIER, ecrire, etape, extraire, p, question  # noqa: F401

HTML = "<h1>Fiche livre</h1><label>ISBN</label><input required><label>Nombre de pages</label><input><button>Enregistrer</button>"


def champ(libelle, **k):
    return {"libelle": libelle, "controle": "saisie", "obligatoire": None, "lecture_seule": False,
            "destination": {"type": "donnee", "ref": "ATT-002"}, **k}


def ecran(i, source, champs, **k):
    return {"id": f"ECR-{i:03}", "source": source, "titre": f"écran {i}", "role": "Saisir un livre.", "acteurs": ["bibliothécaire"],
            "champs": champs, "actions": [{"type": "creer", "concept": "CPT-002", "libelle": "Enregistrer"}], **k}


REPRISE = question(41, "metier", "reprise_existant")


@pytest.fixture
def projet(p):  # noqa: F811
    for chemin, contenu in (("ecrans-cibles/livre.html", HTML.encode()), ("ecrans-legacy/ancien.png", b"\x89PNG")):
        f = p / "entrees" / chemin
        f.parent.mkdir(parents=True)
        f.write_bytes(contenu)
    ecrire(p, "cadrage", {"objectif": "o", "hors_perimetre": None, "methode": "merise", "type_base": "relationnelle", "moteur_evoque": None,
                          "mode": "complet", "anonymisation_confirmee": True, "sources": [
                              {"id": f"SRC-{i:03}", **f} for i, f in enumerate(controles.fichiers_entrees(p), 1)]})
    extraire(p, [*METIER, REPRISE])
    return p


def poser(projet, cible=None, legacy=None):
    """SRC-002 : écran cible en HTML. SRC-003 : capture de l'application actuelle."""
    ecrire(projet, "ecrans", {"ecrans": [
        ecran(1, "SRC-002", cible or [champ("ISBN"), champ("Nombre de pages", destination={"type": "donnee", "ref": "ATT-003"})]),
        ecran(2, "SRC-003", legacy or [champ("Code livre", lieu="en haut à gauche", reprise="garder")])]})
    return controles.extraction(projet)


def test_ecran_sans_inventaire_bloque(projet):
    d = {**DICO, "ignores": [{"element": "tout l'écran", "source": s, "raison": "r"} for s in ("SRC-002", "SRC-003")]}
    ecrire(projet, "dictionnaire", d)
    pb = controles.extraction(projet)
    assert len(pb) == 2 and all("écran non inventorié" in x for x in pb), "ignorer tout l'écran ne suffit pas"
    assert etape(projet) == "brouillon"


@pytest.mark.parametrize("cote, faux, attendu", [
    ("cible", champ("Auteur principal"), "libellé introuvable"), ("cible", champ("label"), "libellé introuvable"),
    ("cible", champ("ISBN", destination={"type": "donnee", "ref": "ATT-099"}), "donnée inconnue"),
    ("cible", champ("ISBN", destination={"type": "question", "ref": "Q-099"}), "question inconnue"),
    ("legacy", champ("Code", reprise="garder"), "précise le lieu"),
    ("legacy", champ("Code", lieu="haut"), "garder, le changer ou l'abandonner"),
    ("legacy", champ("Code", lieu="haut", reprise="abandonner"), "abandonné"),
])
def test_champ_refuse(projet, cote, faux, attendu):
    pb = [x for x in poser(projet, **{cote: [faux]}) if "mais pas dans l'inventaire" not in x]
    assert len(pb) == 1 and attendu in pb[0]


def test_champ_et_bouton_oublies(projet):
    pb = poser(projet, cible=[champ("ISBN")])
    assert len(pb) == 1 and "nombre de pages" in pb[0] and "pas dans l'inventaire" in pb[0]
    e = commun.charger(projet, "ecrans")
    e["ecrans"][0]["actions"][0]["libelle"] = "autre"
    ecrire(projet, "ecrans", e)
    assert any("« enregistrer »" in x for x in controles.extraction(projet))


def test_bouton_sans_effet_sur_la_base(projet):
    poser(projet)
    e = commun.charger(projet, "ecrans")
    e["ecrans"][0]["actions"].append({"type": "aucune", "libelle": "Quitter"})
    ecrire(projet, "ecrans", e)
    assert controles.schema("ecrans", e) == [] and not any("Quitter" in x for x in controles.extraction(projet))
    dico = commun.charger(projet, "dictionnaire")
    assert ecrans.matrice(e["ecrans"], dico) == ecrans.matrice([{**x, "actions": [a for a in x["actions"] if a["type"] != "aucune"]}
                                                                for x in e["ecrans"]], dico)


def test_actions_verifiees(projet):
    d = copy.deepcopy(DICO)
    d["donnees"][1]["valeurs"] = ["disponible", "prêté"]
    poser(projet), ecrire(projet, "dictionnaire", d)
    e = commun.charger(projet, "ecrans")
    e["ecrans"][0]["actions"] = [{"type": "transition", "donnee": "ATT-002", "vers": "perdu", "libelle": "Perdre"},
                                 {"type": "lire", "concept": "CPT-009", "libelle": "Voir"}]
    ecrire(projet, "ecrans", e)
    pb = [x for x in controles.extraction(projet) if "pas dans l'inventaire" not in x]
    assert len(pb) == 2 and "n'a pas la valeur « perdu »" in pb[0] and "concept inconnu CPT-009" in pb[1]
    assert controles.schema("ecrans", {"ecrans": [{**e["ecrans"][0], "actions": []}]}), "un écran a au moins une action"


def test_matrice_et_dossier(projet):
    poser(projet)
    e = commun.charger(projet, "ecrans")["ecrans"]
    e[1]["actions"] = [{"type": "transition", "donnee": "ATT-002", "vers": "x", "libelle": "t"}, {"type": "lire", "concept": "CPT-001", "libelle": "v"}]
    assert ecrans.matrice(e, DICO) == {("ECR-001", "CPT-002"): "C", ("ECR-002", "CPT-002"): "M", ("ECR-002", "CPT-001"): "L"}
    assert ecrans.jamais_crees(e, DICO) == ["CPT-001"] and ecrans.jamais_crees([], DICO) == []
    t = dossier.texte(projet, None)
    assert "Écrans" in t and "Nombre de pages" in t and "Créés par aucun écran fourni" in t
