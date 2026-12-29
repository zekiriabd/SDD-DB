"""Le questionnaire sort en Markdown et en CSV, et revient sans jamais écraser une réponse en silence."""
import csv
import io
import json

import pytest

from moteur import commun, controles, projet as pilote, questionnaire as echange
from test_harness import hook
from test_parcours import METIER, TECHNIQUE, cadrer, ecrire, extraire, p, question  # noqa: F401

LIBRE = [
    question(30, "metier", "identification", question="Numéro ; saisi ou automatique ?", statut="ouverte", bloquante=True,
             concerne=["CPT-001"], choix=["Automatique", "Saisi", "Autre"], recommandation="Automatique",
             raison="Plus sûr", enjeu="Le type de la clé", reponse=None, auteur=None, date=None),
    question(31, "metier", "formats", question="=Combien\nde pages ?", statut="hypothese", concerne=["ATT-003"], reponse="500", raison="les livres fournis font 480 pages au plus"),
    question(32, "metier", "droits", question="Qui voit quoi ?", statut="differee", attend_de="le juriste", concerne=[],
             depend_de=["Q-030"], reponse=None),
    question(60, "technique", "volumes", question="Taille ?", statut="ouverte", destinataire="dba", reponse=None)]


@pytest.fixture
def q(p):  # noqa: F811
    cadrer(p), extraire(p, [*METIER, *LIBRE])
    return p


def questions(q):
    return {x["id"]: x for x in json.loads((q / "modele" / "questions.json").read_text(encoding="utf-8"))["questions"]}


def rows(q):
    return list(csv.DictReader(io.StringIO((q / "sortie" / "questionnaire.csv").read_text(encoding="utf-8-sig")), delimiter=";"))


def remplir(q, reponses, encodage="utf-8-sig", separateur=";", **k):
    """Le fichier exporté, rempli comme dans Excel puis enregistré ailleurs."""
    if not (q / "sortie" / "questionnaire.csv").exists():
        echange.exporter(q)
    lignes = rows(q)
    for x in lignes:
        x["Réponse"] = reponses.get(x["Identifiant"], "")
        x.update(k.get(x["Identifiant"].replace("-", ""), {}))
    f = q.parent / "retour.csv"
    with f.open("w", encoding=encodage, newline="", errors="replace") as h:
        w = csv.DictWriter(h, lignes[0], delimiter=separateur)
        w.writeheader(), w.writerows(lignes)
    return f


# --- export --------------------------------------------------------------------
def test_export_pour_excel_francais(q):
    echange.exporter(q)
    brut = (q / "sortie" / "questionnaire.csv").read_bytes()
    assert brut.startswith(b"\xef\xbb\xbf") and b"Identifiant;" in brut and b"\r\n" in brut
    r = {x["Identifiant"]: x for x in rows(q)}
    assert set(r) == {"Q-030", "Q-031", "Q-032", "Q-060"}, "seulement ce qui attend une réponse"
    assert [r[i]["Destinataire"] for i in ("Q-030", "Q-032", "Q-060")] == ["Métier", "Métier", "DBA"]
    assert r["Q-030"]["Question"] == "Numéro ; saisi ou automatique ?" and "A) Automatique" in r["Q-030"]["Choix possibles"]
    assert r["Q-031"]["Question"].startswith("'="), "Excel ne doit pas y voir une formule"
    assert "500" in r["Q-031"]["État"] and "le juriste" in r["Q-032"]["État"] and "Q-030" in r["Q-032"]["État"]
    assert all(x["Réponse"] == "" for x in r.values())


def test_export_lisible(q):
    echange.exporter(q)
    t = (q / "sortie" / "questionnaire.md").read_text(encoding="utf-8")
    assert t.index("## Métier") < t.index("### auteur") < t.index("### livre") < t.index("### Tout le projet") < t.index("## DBA")
    assert "Numéro ; saisi ou automatique ?" in t and "Le type de la clé" in t and "Automatique" in t and "Plus sûr" in t
    assert f"{len(METIER)} questions ont déjà une réponse" in t and "None" not in t


def test_destinataire_facultatif(q):
    assert controles.schema("questions", {"questions": METIER + TECHNIQUE}) == []
    assert controles.schema("questions", {"questions": [{**METIER[0], "destinataire": "stagiaire"}]}) != []


def test_export_sans_question(p):  # noqa: F811
    cadrer(p), extraire(p)
    assert echange.exporter(p)["questions"] == 0


def test_export_n_ecrase_pas_des_reponses_non_importees(q):
    echange.exporter(q)
    f = q / "sortie" / "questionnaire.csv"
    f.write_bytes(remplir(q, {"Q-030": "Saisi"}).read_bytes())
    avant = f.read_bytes()
    with pytest.raises(commun.ErreurProjet, match="Q-030"):
        echange.exporter(q)
    assert f.read_bytes() == avant
    echange.importer_reponses(q, f, "Awa")
    echange.exporter(q)
    assert "Q-030" not in {x["Identifiant"] for x in rows(q)}


# --- import --------------------------------------------------------------------
def test_aller_retour(q):
    r = echange.importer_reponses(q, remplir(q, {"Q-030": "Saisi ; par l'agence\nou le siège", "Q-032": "Tout le monde"}), " Awa Diop ")
    x = questions(q)
    assert x["Q-030"]["statut"] == "repondue" and x["Q-030"]["reponse"] == "Saisi ; par l'agence\nou le siège"
    assert x["Q-030"]["auteur"] == "Awa Diop" and len(x["Q-030"]["date"]) == 10
    assert x["Q-032"]["statut"] == "repondue" and x["Q-031"]["statut"] == "hypothese", "une case vide ne change rien"
    assert controles.schema("questions", {"questions": list(x.values())}) == []
    assert [y["id"] for y in r["enregistrees"]] == ["Q-030", "Q-032"] and r["sans_reponse"] == ["Q-031", "Q-060"]


def test_lettre_d_un_choix(q):
    r = echange.importer_reponses(q, remplir(q, {"Q-030": "b", "Q-031": "A"}), "Awa")
    assert questions(q)["Q-030"]["reponse"] == "Saisi" and r["enregistrees"][0]["reponse"] == "Saisi"
    assert questions(q)["Q-031"]["reponse"] == "A", "sans choix proposés, une lettre est une réponse"


@pytest.mark.parametrize("encodage, separateur", [("utf-8", ";"), ("cp1252", ";"), ("utf-8-sig", ","), ("utf-8-sig", "\t")])
def test_variantes_d_excel(q, encodage, separateur):
    echange.importer_reponses(q, remplir(q, {"Q-030": "Créé à la main"}, encodage, separateur), "Awa")
    assert questions(q)["Q-030"]["reponse"] == "Créé à la main"


def test_colonnes_vides_de_fin_perdues_par_excel(q):
    f = q.parent / "court.csv"
    f.write_text("Identifiant;Question;Réponse\r\nQ-060;Taille ?\r\n;;\r\nQ-032;Qui voit quoi ?;Tous\r\n", encoding="utf-8-sig")
    assert echange.importer_reponses(q, f, "Awa")["sans_reponse"] == ["Q-060"]


def test_meme_reponse_deja_enregistree(q):
    f = remplir(q, {"Q-030": "Saisi", "Q-032": "Tous"})
    echange.importer_reponses(q, f, "Awa")
    avant = (q / "modele" / "questions.json").read_bytes()
    r = echange.importer_reponses(q, f, "Un autre")
    assert r["enregistrees"] == [] and r["deja_enregistrees"] == ["Q-030", "Q-032"]
    assert (q / "modele" / "questions.json").read_bytes() == avant


@pytest.mark.parametrize("reponses, modif, attendu", [
    ({"Q-030": "Saisi", "Q-031": "x"}, {"Q031": {"Identifiant": "Q-099"}}, "inconnu"),
    ({"Q-030": "Saisi", "Q-031": "x"}, {"Q031": {"Identifiant": ""}}, "sans identifiant"),
    ({"Q-030": "Saisi", "Q-031": "x"}, {"Q031": {"Identifiant": "Q-030"}}, "deux fois"),
    ({"Q-030": "Saisi", "Q-031": "x"}, {"Q031": {"Question": "Autre texte"}}, "a changé"),
    ({"Q-030": "C", "Q-032": "Tous"}, {}, "précise"),
    ({"Q-030": "autre", "Q-032": "Tous"}, {}, "précise"),
])
def test_une_erreur_et_rien_n_est_ecrit(q, reponses, modif, attendu):
    f = remplir(q, reponses, **modif)
    avant = (q / "modele" / "questions.json").read_bytes()
    with pytest.raises(commun.ErreurProjet, match=attendu) as e:
        echange.importer_reponses(q, f, "Awa")
    assert "ligne" in str(e.value) and "rien n'a été enregistré" in str(e.value)
    assert (q / "modele" / "questions.json").read_bytes() == avant


@pytest.mark.parametrize("change", [{"statut": "repondue", "reponse": "Automatique"},
                                    {"statut": "non_applicable", "reponse": None, "justification": "sans objet"}])
def test_ne_remplace_pas_une_reponse_donnee(q, change):
    f = remplir(q, {"Q-030": "Saisi", "Q-032": "Tous"})
    ecrire(q, "questions", {"questions": [*METIER, {**LIBRE[0], "auteur": "Léa", "date": "2026-01-01", **change}, *LIBRE[1:]]})
    with pytest.raises(commun.ErreurProjet, match="Q-030.*déjà"):
        echange.importer_reponses(q, f, "Awa")
    assert questions(q)["Q-032"]["statut"] == "differee"


@pytest.mark.parametrize("contenu, attendu", [
    (b"PK\x03\x04classeur", "CSV"), ("a;b\r\n1;2\r\n".encode(), "colonnes"), (b"", "colonnes"),
    ("Identifiant;Question;Réponse\r\nQ-060;Taille ?;1;2\r\n".encode(), "colonnes en trop")])
def test_fichier_inutilisable(q, contenu, attendu):
    f = q.parent / "x.csv"
    f.write_bytes(contenu)
    with pytest.raises(commun.ErreurProjet, match=attendu):
        echange.importer_reponses(q, f, "Awa")
    with pytest.raises(commun.ErreurProjet, match="introuvable"):
        echange.importer_reponses(q, q / "absent.csv", "Awa")


def test_auteur_obligatoire(q):
    with pytest.raises(commun.ErreurProjet, match="auteur"):
        echange.importer_reponses(q, remplir(q, {"Q-030": "Saisi"}), "  ")


def test_dependance_signalee(q):
    r = echange.importer_reponses(q, remplir(q, {"Q-032": "Tous"}), "Awa")
    assert "Q-032" in r["avertissements"][0] and "Q-030" in r["avertissements"][0]


# --- commandes et garde-fous ------------------------------------------------------
def test_commandes(q, monkeypatch, capsys):
    monkeypatch.setattr(pilote, "RACINE", q.parents[1])
    assert pilote.main(["questionnaire", "livres"]) == 0
    assert json.loads(capsys.readouterr().out)["questions"] == 4
    f = remplir(q, {"Q-030": "Saisi"})
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert pilote.main(["importer-reponses", "livres", str(f), "--auteur", "Awa"]) == 1
    assert "terminal" in capsys.readouterr().err and questions(q)["Q-030"]["statut"] == "ouverte"

    class Terminal(io.StringIO):
        def isatty(self):
            return True
    monkeypatch.setattr("sys.stdin", Terminal())
    assert pilote.main(["importer-reponses", "livres", str(f)]) == 1, "l'auteur est demandé"
    assert "--auteur" in capsys.readouterr().err
    assert pilote.main(["importer-reponses", "livres", str(f), "--auteur", "Awa"]) == 0
    assert questions(q)["Q-030"]["auteur"] == "Awa"


@pytest.mark.parametrize("cmd", [
    "python .sddm/moteur/projet.py importer-reponses x r.csv --auteur Awa",
    "python .sddm\\moteur\\projet.py 'importer-reponses' x r.csv --auteur Awa",
    'python .sddm/moteur/projet.py importer-"reponses" x r.csv --auteur Awa',
    'python -c "from moteur.questionnaire import importer_reponses"',
    "python .sddm/moteur/projet.py IMPORTER-REPONSES x r.csv"])
def test_hook_refuse_l_import(cmd):
    assert hook({"command": cmd}) == 2


@pytest.mark.parametrize("cmd", ["python .sddm/moteur/projet.py questionnaire x", "python .sddm/moteur/projet.py dossier x"])
def test_hook_autorise_l_export(cmd):
    assert hook({"command": cmd}) == 0


def test_lettre_hors_des_choix_refusee(q):
    with pytest.raises(commun.ErreurProjet, match="n'est pas l'un des choix"):
        echange.importer_reponses(q, remplir(q, {"Q-030": "D"}), "Awa")


def test_hypothese_confirmee_garde_sa_valeur(q):
    avant = questions(q)["Q-031"]["reponse"]
    for ambigu in ("oui", "Oui."):
        with pytest.raises(commun.ErreurProjet, match="ambigu"):
            echange.importer_reponses(q, remplir(q, {"Q-031": ambigu}), "Awa")
    echange.importer_reponses(q, remplir(q, {"Q-031": "OK"}), "Awa")
    x = questions(q)["Q-031"]
    assert x["reponse"] == avant and x["statut"] == "repondue"
