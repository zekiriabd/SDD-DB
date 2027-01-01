"""Cas générés : ils prouvent le modèle sur une base réelle, et disent ce qu'ils ne prouvent pas."""
import copy
import json

import pytest

from moteur import controles, dialectes, generation, mld, preuves, refus, valeurs
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_mld import DEUX_PATTES, REFLEXIVES, TROIS_PATTES, modele
from test_parcours import DECISIONS, DICO, EXEMPLES, cadrer, donnee, ecrire, extraire, p, poser_mcd  # noqa: F401


def garnir(mcd):
    """Un nom obligatoire par entité : sans aucune donnée, une ligne ne se retrouve pas."""
    for i, e in enumerate(mcd["entites"], 1):
        e["attributs"] = [f"ATT-{i:03}"]
    return mcd, {"donnees": [donnee(i, "nom", "CPT-001") for i in range(1, len(mcd["entites"]) + 1)]}


def convertir(mcd, dico, **decisions):
    return mld.construire(dico, {"regles": []}, mcd, {**controles.ESSAI, **decisions})


def prouver(d, base, mpd, mcd, dico):  # noqa: F811
    assert base.executer(d.generer(mpd)) == []
    g = preuves.generer(d, mpd, mcd, dico)
    pb, sans = preuves.jouer(base, g.cas, refus.Raisons(d, mpd, mcd))
    return g, pb, g.non_prouves + sans


UUID = {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"}, UUID], ids=["defaut", "pascal", "uuid"])
def test_tout_l_exemple_est_prouve(d, base, decisions):  # noqa: F811
    g, pb, sans = prouver(d, base, schema_neutre(**decisions), lire("mcd"), lire("dictionnaire"))
    assert (pb, sans) == ([], []) and len(g.cas) == 40
    assert len({c["id"] for c in g.cas}) == 40 and all(c["id"].startswith("GEN-") for c in g.cas)


MODELES = {f"{a} - {b}": modele(["A", "B"], [("A", a), ("B", b)]) for a, b, *_ in DEUX_PATTES}
MODELES |= {" - ".join(r for _, r in x): modele(["PERSONNE"], [("PERSONNE", c, r) for c, r in x]) for x, _ in REFLEXIVES}
MODELES |= {" - ".join(c): modele(["SALLE", "CRENEAU", "COURS"], list(zip(("SALLE", "CRENEAU", "COURS"), c)), "PLANIFIER")
            for c, *_ in TROIS_PATTES}


def maximums(mcd):
    return sum(x["max"] == "1" for x in mcd["associations"][0]["pattes"])


@pytest.mark.parametrize("nom", MODELES)
def test_chaque_maximum_de_1_est_compte(nom):
    """Sans base : chaque maximum de 1 a son cas, ou est garanti par la forme des tables, ou est dit non prouvé."""
    mcd, dico = garnir(copy.deepcopy(MODELES[nom]))
    pg = dialectes.charger("postgresql")
    g = preuves.generer(pg, convertir(mcd, dico), mcd, dico)
    vus = sum("second lien" in c["phrase"] for c in g.cas) + sum("second lien" in x for x in g.non_prouves) + len(g.structure)
    assert vus == maximums(mcd)


@pytest.mark.parametrize("nom", ["0,1 - 0,1", "1,1 - 1,1", "epoux - epouse", "ami - connaissance",
                                 *(" - ".join(c) for c, *_ in TROIS_PATTES)])
def test_cardinalites_prouvees(d, base, nom):  # noqa: F811
    mcd, dico = garnir(copy.deepcopy(MODELES[nom]))
    _, pb, sans = prouver(d, base, convertir(mcd, dico), mcd, dico)
    assert (pb, sans) == ([], [])


def test_l_ancien_defaut_a01_serait_vu(d, base):  # noqa: F811
    """La clé prise sur les pattes à n : la base accepte alors deux liens pour un cours qui n'en permet qu'un."""
    mcd, dico = garnir(copy.deepcopy(MODELES["0,n - 0,n - 1,1"]))
    mpd = convertir(mcd, dico)
    t = next(t for t in mpd["tables"] if t["nom"] == "planifier")
    t["cle_primaire"]["colonnes"] = ["salle_id", "creneau_id"]
    _, pb, _ = prouver(d, base, mpd, mcd, dico)
    assert len(pb) == 1 and "la base accepte" in pb[0] and "second lien pour le même COURS" in pb[0]


def test_colonne_facultative_a_tort_et_cle_etrangere_perdue(d, base):  # noqa: F811
    mpd, mcd = schema_neutre(), lire("mcd")
    livre, pret = (next(t for t in mpd["tables"] if t["nom"] == n) for n in ("livre", "pret"))
    next(c for c in livre["colonnes"] if c["nom"] == "titre")["nullable"] = True
    pret["cles_etrangeres"].clear()
    _, pb, sans = prouver(d, base, mpd, mcd, lire("dictionnaire"))
    assert len(pb) == 1 and "sans « titre »" in pb[0]
    assert any("DEMANDER : aucune clé étrangère" in x for x in sans)


# --- ce qui ne se prouve pas est dit ----------------------------------------------------------
def test_cycle_de_liens_obligatoires():
    mcd, dico = garnir(modele(["A", "B"], [("A", "1,1"), ("B", "0,n")]))
    mcd["associations"].append({**copy.deepcopy(mcd["associations"][0]), "id": "REL-002", "nom": "S"})
    mcd["associations"][1]["pattes"] = [{"entite": "ENT-001", "min": 0, "max": "n"}, {"entite": "ENT-002", "min": 1, "max": "1"}]
    g = preuves.generer(dialectes.charger("postgresql"), convertir(mcd, dico), mcd, dico)
    assert any("cycle de liens obligatoires (b -> a -> b)" in x for x in g.non_prouves), g.non_prouves
    # Le lien absent, lui, rompt le cycle : il reste prouvable.
    assert any("R : A sans B" in c["phrase"] for c in g.cas)


def test_reflexive_obligatoire(d, base):  # noqa: F811
    """1,1 vers soi-même : avec un numéro automatique, aucune première ligne ; avec un UUID, elle se désigne elle-même."""
    mcd, dico = garnir(modele(["P"], [("P", "0,1", "chef"), ("P", "1,1", "sub")]))
    g = preuves.generer(d, convertir(mcd, dico), mcd, dico)
    assert [x for x in g.non_prouves if "second lien" in x and "cycle" in x]
    _, pb, sans = prouver(d, base, convertir(mcd, dico, **UUID), mcd, dico)
    assert (pb, sans) == ([], [])


def test_table_sans_donnee():
    mcd = modele(["A", "B"], [("A", "0,1"), ("B", "0,1")])
    g = preuves.generer(dialectes.charger("mysql"), convertir(mcd, {"donnees": []}), mcd, {"donnees": []})
    assert any("n'a aucune donnée" in x for x in g.non_prouves)


# --- valeurs -----------------------------------------------------------------------------------
def champs(*donnees, contraintes=()):
    mcd = modele(["A", "B"], [("A", "1,1"), ("B", "0,1")])
    dico = {"donnees": [{**donnee(i, f"x{i}", "CPT-001"), **x} for i, x in enumerate(donnees, 1)]}
    mcd["entites"][0]["attributs"] = [a["id"] for a in dico["donnees"][:-1]]
    mcd["entites"][1]["attributs"] = [dico["donnees"][-1]["id"]]
    mcd["contraintes"] = [{"id": f"CTR-{i:03}", "justifie_par": ["RG-001"], **c} for i, c in enumerate(contraintes, 1)]
    return mcd, dico


def comparer(g, op, dr):
    return {"type": "comparaison", "gauche": f"ATT-{g:03}", "operateur": op, "droite": f"ATT-{dr:03}"}


def borne(a, bas, haut, **k):
    return {"type": "intervalle", "attribut": f"ATT-{a:03}", "min": bas, "max": haut, **k}


VARIES = {
    "comparaisons en chaine": champs(*[{"type": "entier"}] * 4, {}, contraintes=[
        comparer(1, "<", 2), comparer(2, "<", 3), comparer(3, "<=", 4), borne(1, 100, None), borne(4, None, 105)]),
    "egal et different": champs({"type": "decimal", "precision": 5, "echelle": 2}, {"type": "entier"}, {"type": "entier"}, {},
                               contraintes=[comparer(1, "=", 2), comparer(2, "<>", 3), borne(2, 50, None)]),
    "decimal etroit": champs({"type": "decimal", "precision": 2, "echelle": 2}, {"type": "decimal", "precision": 12, "echelle": 4}, {},
                             contraintes=[borne(1, 0, 0.05, min_exclu=True, max_exclu=True), borne(2, 1000.5, 1000.6)]),
    "dates": champs({"type": "date"}, {"type": "date"}, {"type": "heure"}, {"type": "heure"}, {"type": "date_heure"}, {"type": "date_heure"}, {},
                    contraintes=[comparer(2, ">", 1), comparer(3, "<", 4), comparer(5, ">=", 6)]),
    "textes courts": champs({"longueur": 1}, {"longueur": 2}, {"longueur": 3}, {"valeurs": ["un", "deux"], "longueur": 4}, {"longueur": 1}),
    "autres types": champs({"type": "booleen"}, {"type": "uuid"}, {"type": "binaire"}, {"type": "booleen"}),
    "negatif": champs({"type": "entier"}, {}, contraintes=[borne(1, None, -5)]),
}


@pytest.mark.parametrize("nom", VARIES)
def test_les_valeurs_respectent_types_et_controles(d, base, nom):  # noqa: F811
    mcd, dico = VARIES[nom]
    _, pb, sans = prouver(d, base, convertir(mcd, dico), mcd, dico)
    assert (pb, sans) == ([], [])


def test_controles_impossibles_dits():
    mcd, dico = champs({"type": "entier"}, {"type": "entier"}, {}, contraintes=[comparer(1, "<", 2), comparer(2, "<", 1)])
    g = preuves.generer(dialectes.charger("postgresql"), convertir(mcd, dico), mcd, dico)
    assert any("second lien" in x and "aucune valeur trouvée" in x for x in g.non_prouves)


@pytest.mark.parametrize("e, ligne, voulu", [
    ({"type": "intervalle", "colonne": "a", "min": 0, "max": 1, "min_exclu": True, "max_exclu": False}, {"a": 0}, False),
    ({"type": "intervalle", "colonne": "a", "min": 0, "max": 1, "min_exclu": True, "max_exclu": False}, {"a": 1}, True),
    ({"type": "valeurs", "colonne": "a", "valeurs": [1, 2]}, {"a": "2.0"}, True),
    ({"type": "comparaison", "gauche": "a", "operateur": "<", "droite": "b"}, {"a": 10, "b": 9}, False),
    ({"type": "comparaison", "gauche": "a", "operateur": "<", "droite": "b"}, {"a": 10, "b": None}, True)])
def test_respecte(e, ligne, voulu):
    assert valeurs.respecte(e, ligne, {"a": "entier", "b": "entier"}) is voulu


# --- dans le résultat et le rapport ------------------------------------------------------------
def test_comptes_a_part_dans_le_resultat_et_le_rapport(p, d, monkeypatch):  # noqa: F811
    from moteur.dialectes.base import BaseIndisponible
    cadrer(p), extraire(p), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": d.NOM, "saisi": None, "version": None}, "exports": []})

    def lire_rapport():
        return (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    r = generation.generer(p)
    if r["verdict"] != "non_teste":
        assert r["verdict"] == "teste", r["problemes"]
        g = r["cas_generes"]
        assert r["cas_joues"] == len(EXEMPLES["cas"]), "les cas de l'utilisateur gardent leur propre compte"
        assert g["construits"] == g["joues"] == g["prouves"] == 5 and g["non_prouves"] == []
        assert "**5 prouvés sur 5**" in lire_rapport()
        assert json.loads((p / "sortie" / "resultat.json").read_text(encoding="utf-8"))["cas_generes"] == g
    sql = (p / "sortie" / f"tests-generes.{d.NOM}.sql").read_text(encoding="utf-8")
    assert "GEN-001" in sql and "non validés" in sql
    assert "GEN-" not in (p / "sortie" / f"tests.{d.NOM}.sql").read_text(encoding="utf-8")

    def absente():
        raise BaseIndisponible("rien ici")
    monkeypatch.setattr(d, "base_jetable", absente)
    r = generation.generer(p)
    assert r["cas_generes"]["joues"] == 0 and "**Aucun n'a été joué** : 5 cas construits sur 5" in lire_rapport()


def test_un_maximum_perdu_met_la_generation_en_echec(p, d, monkeypatch):  # noqa: F811
    """Même si `fidelite` ne voyait rien, la base elle-même trahit la conversion fausse."""
    vrai = mld.construire

    def faux(*a):
        mpd = vrai(*a)
        for t in mpd["tables"]:
            for c in t["colonnes"]:
                c["nullable"] = c["nullable"] or c["origine"] == "ATT-003"
        return mpd
    cadrer(p), extraire(p), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": d.NOM, "saisi": None, "version": None}, "exports": []})
    monkeypatch.setattr(mld, "construire", faux)
    monkeypatch.setattr(generation.coherence, "fidelite", lambda *a: [])
    r = generation.generer(p)
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["verdict"] == "echec" and any("cas généré" in x and "pages" in x for x in r["problemes"])


TECHNIQUES = {"creation": {"tables": "toutes", "auteur": True}, "modification": {"tables": "toutes"}, "version": {"tables": "toutes"}}


@pytest.mark.parametrize("decisions", [{"colonnes_techniques": TECHNIQUES}, {"classement": "insensible_casse"}, {"schema": "ventes"},
                                       {"schema": "Ventes", "nommage": "PascalCase", "colonnes_techniques": TECHNIQUES}],
                         ids=["techniques", "classement", "schema", "schema-pascal"])
def test_exemple_prouve_avec_les_decisions_techniques(d, base, decisions):  # noqa: F811
    if "schema" in decisions and d.NOM in ("mysql", "oracle"):
        decisions = {k: v for k, v in decisions.items() if k != "schema"}
    g, pb, sans = prouver(d, base, schema_neutre(**decisions), lire("mcd"), lire("dictionnaire"))
    assert (pb, sans) == ([], []) and len(g.cas) == 40


def test_nouveaux_types_prouves(d, base):  # noqa: F811
    mcd = modele(["A", "B"], [("A", "0,n"), ("B", "1,1")])
    types = ["texte", "grand_entier", "flottant", "json", "date_heure_fuseau"]
    mcd["entites"][0]["attributs"], mcd["entites"][1]["attributs"] = [f"ATT-{i:03}" for i in range(1, 6)], ["ATT-006"]
    dico = {"donnees": [*({**donnee(i, f"champ {t}", "CPT-001"), "type": t} for i, t in enumerate(types, 1)), donnee(6, "nom", "CPT-002")]}
    g, pb, sans = prouver(d, base, convertir(mcd, dico), mcd, dico)
    assert (pb, sans) == ([], []) and sum("sans «" in c["phrase"] for c in g.cas) == 6
