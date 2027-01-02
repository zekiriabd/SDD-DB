"""Le dossier de conception : lisible à toute étape, chaque identifiant suivi de son libellé, rien d'inventé."""
import copy
import json
import re
from pathlib import Path

import pytest

from moteur import controles, dossier, generation, projet as pilote
from test_parcours import DICO, MCD, cadrer, ecrire, extraire, p, poser_mcd, question  # noqa: F401

ETABLI = dossier.NON_ETABLI


def lire(p):  # noqa: F811
    return dossier.texte(p, pilote.statut(p))


def section(texte, titre):
    """Contenu d'une section, retrouvée par son titre sans son numéro."""
    m = re.search(rf"^## \d+\. {re.escape(titre)}\n(.*?)(?=^## |\Z)", texte, re.S | re.M)
    assert m, f"section absente : {titre}"
    return m[1]


def test_projet_vide(p):  # noqa: F811
    t = lire(p)
    assert t.startswith("# Dossier de conception : livres\n")
    for titre in ("Objectif et périmètre", "Glossaire", "Dictionnaire", "Règles"):
        assert ETABLI in section(t, titre), titre
    numeros = [int(n) for n in re.findall(r"^## (\d+)\.", t, re.M)]
    assert numeros == list(range(1, len(numeros) + 1)), "aucun trou dans la numérotation"


def test_fichier_en_cours_de_correction(p):  # noqa: F811
    cadrer(p), extraire(p)
    ecrire(p, "regles", {"regles": [{"id": "RG-001"}]})
    assert "à corriger" in section(lire(p), "Règles")
    (p / "modele" / "regles.json").write_text("{", encoding="utf-8")
    assert "à corriger" in section(dossier.texte(p, None), "Règles")


def test_glossaire_dictionnaire_et_ignores(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["concepts"][1]["synonymes"] = ["ouvrage", "titre | volume"]
    d["donnees"][0].update(longueur=80, donnee_personnelle=True)
    d["donnees"][1].update(type=None, obligatoire=None)
    d["donnees"][2].update(defaut=0, figee=True)
    d["ignores"] = [{"element": "logo", "source": "SRC-001", "raison": "décor"}]
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", d)
    t = lire(p)
    assert "ouvrage, titre \\| volume" in section(t, "Glossaire")
    dico = section(t, "Dictionnaire")
    assert "### auteur" in dico and "texte (80 caractères au plus)" in dico and "donnée personnelle" in dico
    ligne = next(x for x in dico.splitlines() if "isbn" in x)
    assert ligne.count("à décider") == 2
    assert "| 0 |" in next(x for x in dico.splitlines() if "pages" in x), "zéro est un défaut, pas une absence"
    assert "logo" in t and "décor" in t


def test_questions_par_concept(p):  # noqa: F811
    qs = [question(1, "metier", "identification", question="Numéro ?", concerne=["CPT-001"], auteur="Awa", date="2026-03-02"),
          question(2, "metier", "formats", question="Pages ?", concerne=["ATT-003"], statut="ouverte"),
          question(3, "metier", "droits", question="Droits ?", concerne=[], statut="differee", attend_de="le juriste"),
          question(4, "metier", "formats", question="Les deux ?"),
          question(5, "metier", "autre", question="Citée ?", concerne=[]),
          question(50, "technique", "volumes", question="Combien ?")]
    d = copy.deepcopy(DICO)
    d["donnees"][0]["sources"] = [{"type": "question", "ref": "Q-005"}]
    cadrer(p), extraire(p, qs), ecrire(p, "dictionnaire", d)
    blocs = dict(re.findall(r"### (.+?)\n(.*?)(?=^### |\Z)", section(lire(p), "Questions et réponses"), re.S | re.M))
    assert list(blocs) == ["auteur", "livre", "Plusieurs concepts", "Tout le projet", "Questions techniques"]
    assert "Numéro ?" in blocs["auteur"] and "Awa" in blocs["auteur"] and "02/03/2026" in blocs["auteur"]
    assert "Citée ?" in blocs["auteur"], "sans `concerne`, la donnée qui cite la réponse suffit"
    assert "sans réponse" in blocs["livre"] and "le juriste" in blocs["Tout le projet"]


def test_matrice_avant_le_schema_physique(p):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    m = section(lire(p), "De la règle au test")
    assert "ENT-002 « LIVRE »" in m and "pas encore établi" in m and "livre.pages" not in m


def test_le_dessin_suit_le_modele(p):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    dossier.ecrire(p, None)
    m = copy.deepcopy(MCD)
    m["entites"][0]["nom"] = "ECRIVAIN"
    poser_mcd(p, m)
    assert controles.mcd(p) == []
    dossier.ecrire(p, None)
    assert "ECRIVAIN" in (p / "sortie" / "mcd.merise.svg").read_text(encoding="utf-8")


def test_matrice_du_jeu_d_exemple(p):  # noqa: F811
    """Chaque contrainte du modèle ne montre que ses propres gardes dans la base."""
    for f in (Path(__file__).parent / "exemple").glob("*.json"):
        ecrire(p, f.stem, json.loads(f.read_text(encoding="utf-8")))
    d = json.loads((p / "modele" / "decisions.json").read_text(encoding="utf-8"))
    ecrire(p, "decisions", {**d, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    ecrire(p, "questions", {"questions": []})
    generation.generer(p)
    m = section(dossier.texte(p, None), "De la règle au test")
    gardes = {c: re.findall(r"\((\w+)\)", next(x for x in m.splitlines() if f"| {c} «" in x).rsplit("»", 1)[1])
              for c in ("CTR-003", "CTR-004", "CTR-005", "CTR-007", "CTR-008", "CTR-009", "CTR-010")}
    assert gardes == {"CTR-003": ["ck_livre_reserve"], "CTR-004": ["ck_livre_reserve_total"], "CTR-005": ["uq_recu_numero"],
                      "CTR-007": ["ck_pret_statut", "tr_pret_statut"], "CTR-008": ["tr_recu_verrou_1"],
                      "CTR-009": ["tr_pret_verrou_1"], "CTR-010": ["tr_contenir_verrou_1"]}
    assert "interdit si statut (REÇU) vaut" in m, "deux données ont le même nom : on dit laquelle"


# --- E-02 : disponible à chaque validation, sans script SQL -------------------------------
def lancer(p, monkeypatch, capsys, *args):  # noqa: F811
    """La commande telle que l'agent la tape."""
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    code = pilote.main(list(args))
    sortie = capsys.readouterr()
    return code, json.loads(sortie.out or sortie.err)


def test_commande_dossier_a_toute_etape(p, monkeypatch, capsys):  # noqa: F811
    assert lancer(p, monkeypatch, capsys, "dossier", "livres") == (0, {"dossier": "projets/livres/sortie/dossier.md"})
    (p / "modele" / "regles.json").write_text("{", encoding="utf-8")
    cadrer(p)
    assert lancer(p, monkeypatch, capsys, "dossier", "livres")[0] == 0, "un fichier illisible n'empêche pas de lire le reste"
    assert "à corriger" in (p / "sortie" / "dossier.md").read_text(encoding="utf-8")


def test_option_inconnue_toujours_refusee(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    with pytest.raises(SystemExit) as e:
        pilote.main(["methode", "livres", "autre"])
    assert e.value.code == 2
