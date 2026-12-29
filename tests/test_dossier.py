"""Le dossier de conception : lisible à toute étape, chaque identifiant suivi de son libellé, rien d'inventé."""
import copy
import json
import re
from pathlib import Path

import pytest

from moteur import controles, dossier, generation, projet as pilote
from test_parcours import (DECISIONS, DICO, EXEMPLES, MCD, METIER, REGLES, TECHNIQUE, approuver, cadrer, ecrire, etape,  # noqa: F401
                           extraire, p, poser_mcd, question)

ETABLI = dossier.NON_ETABLI


def lire(p):  # noqa: F811
    return dossier.texte(p, pilote.statut(p))


def section(texte, titre):
    """Contenu d'une section, retrouvée par son titre sans son numéro."""
    m = re.search(rf"^## \d+\. {re.escape(titre)}\n(.*?)(?=^## |\Z)", texte, re.S | re.M)
    assert m, f"section absente : {titre}"
    return m[1]


def complet(p, dico=DICO):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, *TECHNIQUE]), ecrire(p, "dictionnaire", dico)
    ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p)


def test_projet_vide(p):  # noqa: F811
    t = lire(p)
    assert t.startswith("# Dossier de conception : livres\n")
    for titre in ("Objectif et périmètre", "Glossaire", "Dictionnaire", "Règles", "Remarques du relecteur"):
        assert ETABLI in section(t, titre), titre
    numeros = [int(n) for n in re.findall(r"^## (\d+)\.", t, re.M)]
    assert numeros == list(range(1, len(numeros) + 1)), "aucun trou dans la numérotation"


def test_a_toute_etape(p):  # noqa: F811
    for avancer in (lambda: cadrer(p), lambda: extraire(p, []), lambda: ecrire(p, "relecture", {"remarques": []}),
                    lambda: extraire(p), lambda: approuver(p), lambda: poser_mcd(p), lambda: approuver(p),
                    lambda: ecrire(p, "questions", {"questions": METIER + TECHNIQUE}),
                    lambda: ecrire(p, "decisions", DECISIONS)):
        avancer()
        assert pilote.statut(p)["message"].split(",")[0][:30] in lire(p)
    assert "None" not in lire(p) and "null" not in lire(p) and "{" not in lire(p)


def test_fichier_en_cours_de_correction(p):  # noqa: F811
    cadrer(p), extraire(p)
    ecrire(p, "regles", {"regles": [{"id": "RG-001"}]})
    assert "à corriger" in section(lire(p), "Règles")
    (p / "modele" / "regles.json").write_text("{", encoding="utf-8")
    assert "à corriger" in section(dossier.texte(p, None), "Règles")


def test_chaque_identifiant_suivi_de_son_libelle(p):  # noqa: F811
    r = copy.deepcopy(DICO)
    r["donnees"][1]["definition"] = "Voir RG-001 et ATT-003 (pages)."
    r["donnees"][2]["sources"] = [{"type": "regle", "ref": "RG-001"}, {"type": "question", "ref": "Q-007"}]
    complet(p, r)
    t = lire(p)
    assert "Voir RG-001 « Un auteur écrit des livres » et ATT-003 (pages)." in t
    nus = re.findall(r"\b(?:ATT|ENT|REL|RG|CTR|CPT|Q|SRC|REM|CAS)-\d{3,}(?! [«(:]).{0,20}", t)
    assert nus == []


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


def test_hypotheses_et_choix_par_defaut(p):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0]["sources"] = [{"type": "question", "ref": "Q-030"}]
    d["donnees"][1]["longueur"] = 13
    complet(p, d)
    h = question(30, "metier", "formats", statut="hypothese", question="TVA ?", reponse="20 %", raison="taux courant")
    ecrire(p, "questions", {"questions": [*METIER, h, *TECHNIQUE]})
    ecrire(p, "decisions", {**DECISIONS, "choix_par_defaut": ["Pas de partitionnement"]})
    s = section(lire(p), "Hypothèses et choix par défaut")
    ligne = next(x for x in s.splitlines() if "TVA ?" in x)
    assert "20 %" in ligne and "taux courant" in ligne and "ATT-001 « nom »" in ligne and "oui" in ligne
    assert "Pas de partitionnement" in s
    assert "ATT-001 « nom »" in s and "longueur" in s.lower() and "ATT-002" not in s
    assert "suppression" in s.lower() and "REL-001 « ECRIRE »" in s, "la suppression refusée n'a pas été demandée"
    ecrire(p, "decisions", {**DECISIONS, "suppressions": [{"association": "REL-001", "action": "interdire"}]})
    assert "REL-001" not in section(lire(p), "Hypothèses et choix par défaut")


def test_longueur_par_defaut_lue_dans_le_schema(p):  # noqa: F811
    complet(p)
    assert "255" in section(lire(p), "Hypothèses et choix par défaut")


def test_decisions_techniques_et_index(p):  # noqa: F811
    complet(p)
    qs = [{**q, "question": "Quelle clé ?", "reponse": "BIGINT auto"} if q["sujet"] == "cle_primaire" else q for q in TECHNIQUE]
    ecrire(p, "questions", {"questions": [*METIER, *qs]})
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None},
                            "index": [{"table": "ENT-002", "attributs": ["ATT-003"], "justification": "tri par taille"}],
                            "suppressions": [{"association": "REL-001", "action": "cascade"}]})
    generation.generer(p)
    s = section(lire(p), "Décisions techniques")
    assert "Quelle clé ?" in s and "BIGINT auto" in s and "MariaDB" in s
    assert "tri par taille" in s and "pages" in s
    assert "auteur_id" in s and "clé étrangère" in s, "un index ajouté par le moteur est montré et expliqué"
    assert "ENT-001 « AUTEUR »" in s and "supprimés avec" in s


def test_matrice_des_regles(p):  # noqa: F811
    complet(p)
    m = section(lire(p), "De la règle au test")
    ligne = next(x for x in m.splitlines() if "CTR-001" in x)
    assert "RG-001 « Un auteur écrit des livres »" in ligne and "ENT-002 « LIVRE »" in ligne
    assert "livre.pages" in ligne and "au moins 1" in ligne and "ck_livre_pages" in ligne
    assert "CAS-002 « Un livre sans page est refusé »" in m


def test_matrice_avant_le_schema_physique(p):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    m = section(lire(p), "De la règle au test")
    assert "ENT-002 « LIVRE »" in m and "pas encore établi" in m and "livre.pages" not in m


def test_schema_physique_perime(p):  # noqa: F811
    complet(p)
    assert "livre.pages" in lire(p)
    ecrire(p, "decisions", {**DECISIONS, "nommage": "PascalCase"})
    t = lire(p)
    assert "livre.pages" not in t and "ne correspond plus" in t


def test_remarques_et_validations(p):  # noqa: F811
    cadrer(p), extraire(p)
    ecrire(p, "relecture", {"remarques": [
        {"id": "REM-001", "nature": "oubli", "element": "CPT-002 livre", "constat": "sans éditeur", "source": None,
         "suite": {"action": "question", "question": "Q-002", "explication": "juste"}},
        {"id": "REM-002", "nature": "invention", "element": "x", "constat": "y", "source": None}]})
    approuver(p)
    fiche = json.loads((p / "modele" / "approbations.json").read_text(encoding="utf-8"))
    fiche["dictionnaire"].update(auteur="awa", date="2026-03-02T10:15:00")
    ecrire(p, "approbations", fiche)
    t = lire(p)
    r = section(t, "Remarques du relecteur")
    assert "CPT-002 livre |" in r and "REM-001 : sans éditeur" in r and "Q-002 « ? »" in r and "juste" in r and "aucune suite" in r
    v = section(t, "Validations")
    assert "awa" in v and "02/03/2026 à 10:15" in v and fiche["dictionnaire"]["sha256"][:8] in v
    assert v.count("pas encore") == 2
    d = copy.deepcopy(DICO)
    d["donnees"][0]["obligatoire"] = False
    ecrire(p, "dictionnaire", d)
    assert "modifié depuis" in section(lire(p), "Validations")


def test_ecrit_et_stable(p):  # noqa: F811
    complet(p)
    e = pilote.statut(p)
    f = dossier.ecrire(p, e)
    avant = f.read_bytes()
    assert f == p / "sortie" / "dossier.md" and dossier.ecrire(p, e).read_bytes() == avant
    assert "(mcd.merise.svg)" in avant.decode() and (p / "sortie" / "mcd.merise.svg").is_file()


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


def test_dossier_ecrit_avant_chaque_validation(p, monkeypatch, capsys):  # noqa: F811
    f = p / "sortie" / "dossier.md"
    cadrer(p), extraire(p, [])
    _, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    assert "dossier" not in r and not f.exists(), "rien à valider : rien n'est écrit"
    extraire(p), ecrire(p, "relecture", {"remarques": []})
    etape(p)       # relecture des réponses
    _, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    assert r["etape"] == "valider-dictionnaire" and r["dossier"].endswith("sortie/dossier.md") and f.is_file()
    approuver(p), poser_mcd(p), etape(p)
    _, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    assert r["etape"] == "valider-mcd" and "ENT-002 « LIVRE »" in f.read_text(encoding="utf-8")


def test_dossier_en_nosql(p, monkeypatch, capsys):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, *TECHNIQUE]), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p), approuver(p)
    ecrire(p, "cadrage", {**json.loads((p / "modele" / "cadrage.json").read_text(encoding="utf-8")), "type_base": "nosql"})
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "mongodb", "saisi": None, "version": None}})
    _, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    t = (p / "sortie" / "dossier.md").read_text(encoding="utf-8")
    assert r["etape"] == "fin" and "dossier" in r and "MongoDB" in t and "NoSQL non disponible" in t
    assert (p / "sortie" / "mcd.merise.svg").is_file()


def test_dossier_ecrit_avec_la_generation(p, monkeypatch, capsys):  # noqa: F811
    complet(p), approuver(p)
    (p / "sortie" / "resultat.json").unlink()
    code, r = lancer(p, monkeypatch, capsys, "generer", "livres")
    assert code == 0 and r["dossier"].endswith("dossier.md")
    assert "livre.pages" in (p / "sortie" / "dossier.md").read_text(encoding="utf-8")


def test_dossier_verrouille_ne_bloque_pas_le_statut(p, monkeypatch, capsys):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), etape(p)
    (p / "sortie" / "dossier.md").mkdir(parents=True)
    code, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    assert code == 0 and r["etape"] == "valider-dictionnaire" and "dossier" not in r
    assert "n'a pas pu être écrit" in r["avertissement"]


def test_option_inconnue_toujours_refusee(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    with pytest.raises(SystemExit) as e:
        pilote.main(["methode", "livres", "autre"])
    assert e.value.code == 2


def test_validation_annonce_le_dossier(p, capsys):  # noqa: F811
    from moteur import approuver as validation
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []})
    validation.montrer_dossier(p)
    assert "dossier.md" in capsys.readouterr().out and (p / "sortie" / "dossier.md").is_file()


def test_modele_avec_verbes_presente_a_la_validation(p, monkeypatch, capsys):  # noqa: F811
    """Le format demandé aujourd'hui : un verbe par patte, sans `phrases`."""
    from moteur import approuver as validation
    m = json.loads(json.dumps(MCD))
    del m["associations"][0]["phrases"]
    for x, v in zip(m["associations"][0]["pattes"], ("écrit", "est écrit par")):
        x["verbe"] = v
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []}), approuver(p), poser_mcd(p, m)
    assert etape(p) == "valider-mcd"
    code, r = lancer(p, monkeypatch, capsys, "statut", "livres")
    assert code == 0 and "dossier" in r and "est écrit par" in (p / "sortie" / "dossier.md").read_text(encoding="utf-8")
    monkeypatch.setattr(validation.webbrowser, "open", lambda x: None)
    validation.montrer_dossier(p), validation.presenter(p, "mcd")
    assert "est écrit par exactement" in capsys.readouterr().out
