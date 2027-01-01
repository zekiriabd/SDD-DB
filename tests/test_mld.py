"""Règles de passage du modèle au schéma relationnel. Chaque schéma attendu est écrit à la main.

Une patte (entité, min, max) se lit : un élément de l'entité participe à l'association de min à max fois.
"""
import copy

import pytest

from moteur import coherence, controles, mld

SRC = [{"type": "question", "ref": "Q-001"}]
VIDE = {"pk": ["id"], "fks": {}, "uniques": [], "index": []}


def modele(entites, pattes, nom="R"):
    """entites : noms ; pattes : [(entité, "min,max"[, rôle])]. Les entités n'ont que leur clé technique."""
    ids = {n: f"ENT-{i:03}" for i, n in enumerate(entites, 1)}
    ents = [{"id": ids[n], "nom": n, "definition": n, "identifiant": {"nature": "technique", "attributs": []},
             "attributs": [], "sources": SRC} for n in entites]
    p = [{"entite": ids[x[0]], "min": int(x[1][0]), "max": x[1][2], **({"role": x[2]} if len(x) > 2 else {})}
         for x in pattes]
    return {"entites": ents, "contraintes": [],
            "associations": [{"id": "REL-001", "nom": nom, "pattes": p, "attributs": [], "phrases": ["a", "b"],
                              "sources": SRC}]}


def convertir(mcd, **decisions):
    mpd = mld.construire({"donnees": []}, {"regles": []}, mcd, {**controles.ESSAI, **decisions})
    assert controles.schema("mpd-relationnel", mpd) == []
    return mpd


def resume(mpd):
    """Ce qui compte dans une table : clé, clés étrangères {colonne: (table visée, vide permis)}, unicités, index."""
    out = {}
    for t in mpd["tables"]:
        nuls = {c["nom"]: c["nullable"] for c in t["colonnes"]}
        out[t["nom"]] = {"pk": t["cle_primaire"]["colonnes"],
                         "fks": {f["colonnes"][0]: (f["table"], nuls[f["colonnes"][0]]) for f in t["cles_etrangeres"]},
                         "uniques": sorted(u["colonnes"] for u in t["uniques"]),
                         "index": sorted(i["colonnes"] for i in t["index"])}
    return out


def porte(cible, vide, unique=False):
    """Table d'entité qui porte la clé étrangère vers `cible`. Une unicité sur la même colonne sert aussi d'index."""
    col = f"{cible}_id"
    return {"pk": ["id"], "fks": {col: (cible, vide)}, "uniques": [[col]] if unique else [],
            "index": [] if unique else [[col]]}


def lien(*cibles, pk=None, uniques=(), index=()):
    """Table d'association : une clé étrangère obligatoire par patte."""
    return {"pk": list(pk or [f"{c}_id" for c in cibles]), "fks": {f"{c}_id": (c, False) for c in cibles},
            "uniques": sorted(list(u) for u in uniques), "index": sorted(list(i) for i in index)}


# (cardinalité de A, cardinalité de B, tables attendues, minimums de 1 laissés à l'application)
DEUX_PATTES = [
    ("0,1", "0,1", {"a": porte("b", True, unique=True), "b": VIDE}, 0),
    ("0,1", "1,1", {"a": VIDE, "b": porte("a", False, unique=True)}, 0),
    ("0,1", "0,n", {"a": porte("b", True), "b": VIDE}, 0),
    ("0,1", "1,n", {"a": porte("b", True), "b": VIDE}, 1),
    ("1,1", "0,1", {"a": porte("b", False, unique=True), "b": VIDE}, 0),
    ("1,1", "1,1", {"a": porte("b", False, unique=True), "b": VIDE}, 1),
    ("1,1", "0,n", {"a": porte("b", False), "b": VIDE}, 0),
    ("1,1", "1,n", {"a": porte("b", False), "b": VIDE}, 1),
    ("0,n", "0,1", {"a": VIDE, "b": porte("a", True)}, 0),
    ("0,n", "1,1", {"a": VIDE, "b": porte("a", False)}, 0),
    ("0,n", "0,n", {"a": VIDE, "b": VIDE, "r": lien("a", "b", index=[["b_id"]])}, 0),
    ("0,n", "1,n", {"a": VIDE, "b": VIDE, "r": lien("a", "b", index=[["b_id"]])}, 1),
    ("1,n", "0,1", {"a": VIDE, "b": porte("a", True)}, 1),
    ("1,n", "1,1", {"a": VIDE, "b": porte("a", False)}, 1),
    ("1,n", "0,n", {"a": VIDE, "b": VIDE, "r": lien("a", "b", index=[["b_id"]])}, 1),
    ("1,n", "1,n", {"a": VIDE, "b": VIDE, "r": lien("a", "b", index=[["b_id"]])}, 2),
]


@pytest.mark.parametrize("a, b, tables, hors", DEUX_PATTES, ids=[f"{a} / {b}" for a, b, _, _ in DEUX_PATTES])
def test_deux_pattes(a, b, tables, hors):
    mcd = modele(["A", "B"], [("A", a), ("B", b)])
    mpd = convertir(mcd)
    assert resume(mpd) == tables
    assert len(mpd["hors_base"]) == hors
    assert coherence.fidelite(mcd, {"donnees": []}, mpd) == []


def personne(fks, **k):
    return {"personne": {"pk": ["id"], "fks": {c: ("personne", vide) for c, vide in fks.items()},
                         "uniques": [], "index": sorted([c] for c in fks)} | k}


# Réflexives : la colonne porte le rôle de la patte visée.
REFLEXIVES = [
    ([("0,1", "filleul"), ("0,n", "parrain")], personne({"parrain_id": True})),
    ([("0,n", "chef"), ("1,1", "subordonne")], personne({"chef_id": False})),
    ([("0,1", "epoux"), ("0,1", "epouse")], personne({"epouse_id": True}, uniques=[["epouse_id"]], index=[])),
    ([("0,n", "ami"), ("0,n", "connaissance")],
     {"personne": VIDE, "r": {"pk": ["ami_id", "connaissance_id"], "uniques": [], "index": [["connaissance_id"]],
                              "fks": {"ami_id": ("personne", False), "connaissance_id": ("personne", False)}}}),
]


@pytest.mark.parametrize("pattes, tables", REFLEXIVES, ids=[" / ".join(f"{r} {c}" for c, r in p) for p, _ in REFLEXIVES])
def test_reflexives(pattes, tables):
    mcd = modele(["PERSONNE"], [("PERSONNE", c, role) for c, role in pattes])
    mpd = convertir(mcd)
    assert resume(mpd) == tables
    assert coherence.fidelite(mcd, {"donnees": []}, mpd) == []


ENTITES = {"salle": VIDE, "creneau": VIDE, "cours": VIDE}
# Trois pattes : une patte à maximum 1 identifie le lien à elle seule ; sans elle, il faut toutes les pattes.
TROIS_PATTES = [
    (("0,n", "0,n", "0,n"), lien("salle", "creneau", "cours", index=[["creneau_id"], ["cours_id"]]), 0),
    (("0,n", "0,n", "1,1"), lien("salle", "creneau", "cours", pk=["cours_id"], index=[["salle_id"], ["creneau_id"]]), 1),
    (("0,n", "0,1", "0,1"), lien("salle", "creneau", "cours", pk=["creneau_id"], uniques=[["cours_id"]],
                                 index=[["salle_id"]]), 0),
    (("0,1", "0,1", "0,1"), lien("salle", "creneau", "cours", pk=["salle_id"], uniques=[["creneau_id"], ["cours_id"]]), 0),
]


def trois(cards):
    return modele(["SALLE", "CRENEAU", "COURS"], list(zip(("SALLE", "CRENEAU", "COURS"), cards)), "PLANIFIER")


@pytest.mark.parametrize("cards, table, hors", TROIS_PATTES, ids=[" / ".join(c) for c, _, _ in TROIS_PATTES])
def test_trois_pattes(cards, table, hors):
    mcd = trois(cards)
    mpd = convertir(mcd)
    assert resume(mpd) == {**ENTITES, "planifier": table}
    assert len(mpd["hors_base"]) == hors
    assert coherence.fidelite(mcd, {"donnees": []}, mpd) == []


def _table(mpd, nom):
    return next(t for t in mpd["tables"] if t["nom"] == nom)


@pytest.mark.parametrize("cards, casse", [
    # L'ancienne règle : la clé sur les pattes à n, la patte à 1 sans unicité.
    (("0,n", "0,n", "1,1"), lambda t: t["cle_primaire"].update(colonnes=["salle_id", "creneau_id"])),
    (("0,n", "0,1", "0,1"), lambda t: t["cle_primaire"].update(colonnes=["salle_id"]) or t["uniques"].clear()),
    # Une unicité en trop ajoute une règle absente du modèle ; une unicité en moins en retire une.
    (("0,n", "0,n", "1,1"), lambda t: t["cle_primaire"].update(colonnes=["salle_id"])),
    (("0,n", "0,1", "0,1"), lambda t: t["uniques"].clear()),
    (("0,n", "0,n", "0,n"), lambda t: t["cle_primaire"]["colonnes"].pop()),
    (("0,n", "0,n", "0,n"), lambda t: t["uniques"].append({"nom": "uq", "colonnes": ["cours_id"], "ignore_nuls": False,
                                                           "justifie_par": []})),
    # L'ancienne clé, avec l'unicité juste à côté : une règle que le modèle ne dit pas.
    (("0,n", "0,n", "1,1"), lambda t: (t["cle_primaire"].update(colonnes=["salle_id", "creneau_id"]),
                                       t["uniques"].append({"nom": "uq", "colonnes": ["cours_id"], "ignore_nuls": False, "justifie_par": []}))),
])
def test_fidelite_refuse_une_cle_d_association_fausse(cards, casse):
    mcd = trois(cards)
    mpd = copy.deepcopy(convertir(mcd))
    casse(_table(mpd, "planifier"))
    assert any("REL-001" in x for x in coherence.fidelite(mcd, {"donnees": []}, mpd))


def test_fidelite_distingue_deux_pattes_vers_la_meme_entite():
    mcd = modele(["PROF", "COURS"], [("PROF", "0,1", "remplacant"), ("PROF", "0,n", "titulaire"), ("COURS", "0,n")], "PLANIFIER")
    mpd = convertir(mcd)
    assert coherence.fidelite(mcd, {"donnees": []}, mpd) == []
    cle = _table(mpd, "planifier")["cle_primaire"]
    assert "remplacant" in cle["colonnes"][0]
    cle["colonnes"] = [x.replace("remplacant", "titulaire") for x in cle["colonnes"]]
    assert any("REL-001" in x for x in coherence.fidelite(mcd, {"donnees": []}, mpd))


def test_nommage_pascal():
    mpd = convertir(modele(["BON DE COMMANDE", "CLIENT"], [("BON DE COMMANDE", "1,1"), ("CLIENT", "0,n")]), nommage="PascalCase")
    assert resume(mpd) == {"BonDeCommande": {"pk": ["Id"], "fks": {"ClientId": ("Client", False)}, "uniques": [],
                                             "index": [["ClientId"]]},
                           "Client": {"pk": ["Id"], "fks": {}, "uniques": [], "index": []}}


# --- suppressions : décidées côté par côté --------------------------------------------
def actions(mpd, table="r"):
    return {f["colonnes"][0]: f["suppression"] for f in _table(mpd, table)["cles_etrangeres"]}


def supprimer(patte=None, action="cascade", association="REL-001"):
    return {"suppressions": [{"association": association, "action": action, **({"patte": patte} if patte else {})}]}


def test_cascade_decidee_par_patte():
    mcd = modele(["ETUDIANT", "COURS"], [("ETUDIANT", "0,n"), ("COURS", "0,n")])
    assert actions(convertir(mcd)) == {"etudiant_id": "interdire", "cours_id": "interdire"}
    mpd = convertir(mcd, **supprimer("ENT-001"))
    assert actions(mpd) == {"etudiant_id": "cascade", "cours_id": "interdire"}, "une participation facultative n'écarte plus la décision"
    assert mpd["avertissements"] == []
    deux = {"suppressions": supprimer("ENT-001")["suppressions"] + supprimer("ENT-002")["suppressions"]}
    assert actions(convertir(mcd, **deux)) == {"etudiant_id": "cascade", "cours_id": "cascade"}
    assert actions(convertir(mcd, **supprimer(action="interdire"))) == {"etudiant_id": "interdire", "cours_id": "interdire"}


def test_cascade_par_role_sur_une_reflexive():
    mcd = modele(["PERSONNE"], [("PERSONNE", "0,n", "ami"), ("PERSONNE", "0,n", "connaissance")])
    assert actions(convertir(mcd, **supprimer("connaissance"))) == {"ami_id": "interdire", "connaissance_id": "cascade"}
    with pytest.raises(ValueError, match="plusieurs côtés"):
        convertir(mcd, **supprimer("ENT-001"))


def test_cascade_sur_une_cle_etrangere_d_entite():
    mcd = modele(["COMMANDE", "CLIENT"], [("COMMANDE", "1,1"), ("CLIENT", "0,n")])
    for patte in (None, "ENT-002"):
        assert actions(convertir(mcd, **supprimer(patte)), "commande") == {"client_id": "cascade"}
    with pytest.raises(ValueError, match="aucune clé étrangère"):
        convertir(mcd, **supprimer("ENT-001"))     # supprimer une commande ne supprime pas son client


@pytest.mark.parametrize("decision, attendu", [
    (supprimer(), "côté par côté"), (supprimer("ENT-009"), "aucune clé étrangère"),
    (supprimer("ENT-001", association="REL-009"), "association inconnue"),
    ({"suppressions": supprimer("ENT-001")["suppressions"] * 2}, "deux décisions"),
    ({"suppressions": supprimer(action="interdire")["suppressions"] + supprimer("ENT-001")["suppressions"]}, "deux décisions"),
])
def test_aucune_decision_de_suppression_ne_disparait(decision, attendu):
    mcd = modele(["ETUDIANT", "COURS"], [("ETUDIANT", "0,n"), ("COURS", "0,n")])
    with pytest.raises(ValueError, match=attendu):
        convertir(mcd, **decision)


def test_cascade_qui_peut_vider_un_minimum_avertit():
    mcd = modele(["PRET", "LIVRE"], [("PRET", "1,n"), ("LIVRE", "0,n")])
    assert convertir(mcd, **supprimer("ENT-001"))["avertissements"] == [], "supprimer le prêt emporte ses lignes : rien à signaler"
    (a,) = convertir(mcd, **supprimer("ENT-002"))["avertissements"]
    assert "livre" in a and "pret" in a and "sans lien" in a


def test_fidelite_compare_les_suppressions_aux_decisions():
    mcd = modele(["ETUDIANT", "COURS"], [("ETUDIANT", "0,n"), ("COURS", "0,n")])
    dec = {**controles.ESSAI, **supprimer("ENT-001")}
    mpd = convertir(mcd, **supprimer("ENT-001"))
    assert coherence.fidelite(mcd, {"donnees": []}, mpd, dec) == []
    faux = copy.deepcopy(mpd)
    _table(faux, "r")["cles_etrangeres"][0]["suppression"] = "interdire"
    assert any("ne suit pas la décision" in x for x in coherence.fidelite(mcd, {"donnees": []}, faux, dec))
    faux = copy.deepcopy(mpd)
    _table(faux, "r")["cles_etrangeres"][1]["suppression"] = "cascade"
    assert any("ne suit pas la décision" in x for x in coherence.fidelite(mcd, {"donnees": []}, faux, dec))
    assert any("sans effet" in x for x in coherence.fidelite(mcd, {"donnees": []}, mpd, {**dec, **supprimer("ENT-009")}))
    faux = copy.deepcopy(mpd)
    del _table(faux, "r")["cles_etrangeres"][0]["patte"]
    assert any("ne désigne pas un côté" in x for x in coherence.fidelite(mcd, {"donnees": []}, faux, dec))
