"""Tri des 98 questions déjà écrites de `gestion-stock` avec les règles du moteur, sans rien écrire dans le projet.

C'est une ESTIMATION : `CHANGE` et `ECARTS` sont remplis à la main, d'après l'`enjeu` écrit de chaque question. Aucun appui n'est ajouté :
chaque hypothèse dit qu'aucune source ne la prouve. Les réponses du projet ont été déléguées à l'IA : rien ne montre qu'un utilisateur
accepterait ces hypothèses. Seule une vraie exécution, sur un projet neuf, dira combien de questions sont posées. Pour lire le détail : python tests/test_tri_gestion_stock.py
"""
import json
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / ".sddm"))
from moteur import controles, hypotheses as H  # noqa: E402

PROJET = RACINE / "projets" / "gestion-stock"
SERIES = (("metier", (*controles.SUJETS_METIER, "reprise_existant")), ("technique", controles.SUJETS_TECHNIQUES))
CONTRADICTIONS = [1, 2, 3, 4, 53, 67, 68, 69]
# Ce que la réponse change : l'agent le déclare, le moteur ne peut pas toujours le deviner.
CHANGE = {
    "structure": [5, 6, 8, 9, 10, 22, 29, 37, 38, 39, 42, 45, 47, 60, 95], "cardinalite": [7, 12, 13, 14, 16, 48], "identifiant": [15, 71],
    "historique": [19, 20, 21, 23, 46, 51, 52, 56, 70, 87],
    "regle": [11, 17, 18, 25, 26, 30, 31, 54, 57, 58, 59, 66, 72, 73, 74, 75, 76, 77, 85, 92],
}
ECARTS = [24, 34, 55]       # sujets dont la réponse du projet est « non, rien à garder »
# Oublis et champs inutiles relevés à la main dans les entrées : chacun reste une question, ou se lit dans le tableau.
OUBLIS = {8: "EMPLACEMENT", 9: "CODE BARRE", 10: "ZONE LIBRE 1 et NO FAX", 47: "Délai (jours)", 45: "vente au comptoir", 6: "livraisons clients", 19: "inventaire",
          22: "taux de TVA", 37: "type de client", 52: "date de réception"}


def trier():
    """(contexte, {identifiant: 'question' | 'hypothese' | 'ecartee'})."""
    change = {n: k for k, l in CHANGE.items() for n in l}
    sans_reponse = {"auteur": None, "date": None}
    qs, avant = [], {}
    for q in json.loads((PROJET / "modele" / "questions.json").read_text(encoding="utf-8"))["questions"]:
        n = int(q["id"][2:])
        avant[q["id"]] = {k: q[k] for k in ("statut", "auteur", "date")}
        q = {**q, **({"change": change[n]} if n in change else {})}
        if n in ECARTS:
            q |= {**sans_reponse, "statut": "non_applicable", "justification": q["raison"]}
        elif n not in change and n not in CONTRADICTIONS:
            q |= {**sans_reponse, "statut": "hypothese", "sources": []}
        qs.append(q)
    c = H.Contexte(PROJET, qs)
    # Le moteur a le dernier mot : une hypothèse ou un écart qu'il refuse redevient une question.
    while refusees := {x[:5] for s, sujets in SERIES for x in H.refus(c, s, sujets) if x.startswith("Q-")}:
        for i in refusees:
            c.par_id[i] |= avant[i]
            c.par_id[i].pop("sources", None)
    return c, {q["id"]: "ecartee" if H.ecartee(q) else "hypothese" if H.proposee(q) else "question" for q in qs}


@pytest.fixture(scope="module")
def tri():
    if len(json.loads((PROJET / "modele" / "questions.json").read_text(encoding="utf-8"))["questions"]) != 98:
        pytest.skip("gestion-stock a changé : le tri est à refaire")
    return trier()


def test_compte(tri):
    sortes = list(tri[1].values())
    assert {k: sortes.count(k) for k in ("question", "hypothese", "ecartee")} == {"question": 70, "hypothese": 26, "ecartee": 2}


def test_chaque_contradiction_reste_une_question_posee_seule(tri):
    c, t = tri
    assert [int(q["id"][2:]) for q in c.questions if q["sujet"] == "contradiction"] == CONTRADICTIONS
    for n in CONTRADICTIONS:
        q = c.par_id[f"Q-{n:03}"]
        assert t[q["id"]] == "question" and H.a_poser(q, c) == "c'est une contradiction"
        # Même rangée sous un autre sujet, et proposée en hypothèse, elle est refusée.
        for sujet in ("contradiction", "autre", "formats"):
            faux = {**q, "sujet": sujet, "statut": "hypothese", "auteur": None, "sources": []}
            assert H.conflit(faux, c), f"{q['id']} sous « {sujet} »"
    ordre = sorted((q for q in c.questions if q["serie"] == "metier"), key=lambda q: H.rang(q, c, controles.ORDRE))
    assert [int(q["id"][2:]) for q in ordre[:8]] == CONTRADICTIONS


def test_oublis_des_entrees_toujours_demandes(tri):
    assert {OUBLIS[n] for n in OUBLIS if tri[1][f"Q-{n:03}"] != "question"} == set()


def test_couverture_par_concept_gardee(tri):
    c, _ = tri
    for s in H.PAR_CONCEPT:
        couverts = {i for q in c.questions if q["sujet"] == s for i in q["concerne"]}
        assert {x["id"] for x in c.concepts} - couverts == set(), s


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    c, t = trier()
    for sorte in ("question", "hypothese", "ecartee"):
        ids = [i for i, x in t.items() if x == sorte]
        print(f"\n{sorte} : {len(ids)} ({sum(c.par_id[i]['serie'] == 'metier' for i in ids)} métier)")
        for i in ids:
            print(f"  {i} {c.par_id[i]['sujet']} : {c.par_id[i]['question'][:110]}" + (f"  [{H.a_poser(c.par_id[i], c)}]" if sorte == "question" else ""))
    forcees = [i for i, x in t.items() if x == "question" and H.a_poser({k: v for k, v in c.par_id[i].items() if k != "change"}, c)]
    print(f"\nQuestions que le moteur impose sans l'aide de `change` : {len(forcees)}")
    print("Autres :", ", ".join(i for i, x in t.items() if x == "question" and i not in forcees))
    print("Estimation sur des questions déjà écrites : seule une vraie exécution le prouvera.")
