"""Cas générés d'un modèle à états : colonnes vides selon le statut, cycle de vie, verrous. Et ce qui reste non prouvé se voit."""
import copy
import json
import re

import pytest

from moteur import approuver as validation, coherence, commun, controles, dialectes, dossier, generation, index, mld, preuves, projet as pilote, refus, valeurs
from moteur.dialectes.base import BaseIndisponible
from test_contraintes import REGLES, att, ctr, ent, rel
from test_dialectes import base, d  # noqa: F401
from test_parcours import DECISIONS, METIER, TECHNIQUE, approuver, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401

FACTURE = ["ATT-007", "ATT-008", "ATT-009", "ATT-010", "ATT-011", "ATT-012", "ATT-013"]
LIVRAISON = ["ATT-005", "ATT-006"]
FACULTATIF = {"obligatoire": False}


def statut(*v):
    return {"attribut": "ATT-004", "valeurs": list(v)}


DICO = {"donnees": [
    att(1, "nom"), att(2, "numéro"), att(3, "passée le", "date"), att(4, "statut", valeurs=["préparée", "livrée", "facturée", "annulée"], defaut="préparée"),
    att(5, "bon", **FACULTATIF), att(6, "livrée le", "date", **FACULTATIF), att(7, "facture", **FACULTATIF), att(8, "facturée le", "date", **FACULTATIF),
    att(9, "échéance", "date", **FACULTATIF), *(att(n, x, **FACULTATIF) for n, x in ((10, "nom facturé"), (11, "adresse"), (12, "code postal"), (13, "ville"))),
    att(14, "désignation"), att(15, "prix", "entier")]}
MCD = {"entites": [
    ent(1, "CLIENT", "ATT-001", ident=["ATT-001"]), ent(2, "COMMANDE", *(f"ATT-{n:03}" for n in range(2, 14)), ident=["ATT-002"]),
    ent(3, "PRODUIT", "ATT-014", ident=["ATT-014"])],
    "associations": [rel(1, "PASSER", ("ENT-002", "1,1"), ("ENT-001", "0,n")), rel(2, "CONTENIR", ("ENT-002", "0,n"), ("ENT-003", "0,n"), atts=["ATT-015"])],
    "contraintes": [
        ctr(1, "transitions", attribut="ATT-004", initiales=["préparée"], transitions=[["préparée", "livrée"], ["préparée", "annulée"], ["livrée", "facturée"]]),
        ctr(2, "condition", si=statut("préparée", "annulée"), vides=LIVRAISON + FACTURE),
        ctr(3, "condition", si=statut("livrée"), obligatoires=LIVRAISON, vides=FACTURE),
        ctr(4, "condition", si=statut("facturée"), obligatoires=LIVRAISON + FACTURE),
        ctr(5, "comparaison", gauche="ATT-006", operateur=">=", droite="ATT-003"), ctr(6, "comparaison", gauche="ATT-008", operateur=">=", droite="ATT-006"),
        ctr(7, "format", attribut="ATT-007", modeles=["FA-{chiffre:4}"]), ctr(8, "unique", attributs=["ATT-007"]),
        ctr(9, "verrou", attribut="ATT-004", valeurs=["livrée"], cible="ENT-002", sauf=["ATT-004", "ATT-006", *FACTURE]),
        ctr(10, "verrou", attribut="ATT-004", valeurs=["facturée", "annulée"], cible="ENT-002", sauf=["ATT-004"]),
        ctr(11, "verrou", attribut="ATT-004", valeurs=["livrée", "facturée", "annulée"], cible="REL-002")]}
FIGE = "CTR-004 : COMMANDE sans bon, alors"      # exigé et figé par l'état d'avant : MySQL joue le verrou avant le contrôle visé


def construire(mcd=MCD, dico=DICO, **k):
    mpd = mld.construire(dico, REGLES, mcd, {**controles.ESSAI, **k})
    assert controles.schema("mcd", mcd) == [] and coherence.fidelite(mcd, dico, mpd) == []
    return mpd


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}], ids=["defaut", "pascal", "uuid"])
def test_chaque_etat_se_prouve_par_le_controle_vise(d, base, decisions):  # noqa: F811
    mpd = construire(**decisions)
    assert base.executer(d.generer(mpd)) == []
    g, raisons = preuves.generer(d, mpd, MCD, DICO), refus.Raisons(d, mpd, MCD)
    assert g.non_prouves == []
    pb, sans = preuves.jouer(base, g.cas, raisons)
    assert pb == [] and [FIGE.lower() in x.lower() for x in sans] == ([True] if d.NOM == "mysql" else []), "chaque refus nomme le contrôle visé"
    phrases = [c["phrase"] for c in g.cas]
    # 3 départs et 9 passages interdits, une valeur inconnue ; 9 vides dans chacun des états préparée et annulée, 2 exigées et 7 vides à l'état livrée, 9 exigées à l'état facturée.
    assert [sum(x.startswith(f"CTR-00{n} ") for x in phrases) for n in (1, 2, 3, 4, 7)] == [13, 18, 9, 9, 1]
    assert g.cas == preuves.generer(d, mpd, MCD, DICO).cas


def affaiblies(mpd):
    """[(colonne oubliée par contrôle, schéma)] : une colonne de moins dans chaque condition à la fois. Chaque colonne de chacune y passe."""
    out = []
    for n in range(max(len(k["expression"].get("obligatoires", [])) + len(k["expression"].get("vides", [])) for t in mpd["tables"] for k in t["checks"])):
        faux, oubliees = copy.deepcopy(mpd), {}
        for k in (k for t in faux["tables"] for k in t["checks"] if k["expression"]["type"] == "condition"):
            e = k["expression"]
            for genre, col in [(g, c) for g in ("obligatoires", "vides") for c in e[g]][n:n + 1]:
                e[genre].remove(col)
                oubliees["nom", k["nom"]] = (col, "vide" if genre == "obligatoires" else "rempli")
        for t in faux["tables"]:        # une condition sans colonne ne s'écrit pas : la base n'a plus ce contrôle
            t["checks"] = [k for k in t["checks"] if k["expression"]["type"] != "condition" or k["expression"]["obligatoires"] or k["expression"]["vides"]]
        out.append((oubliees, faux))
    return out


def jouer_sur(d, faux, g, raisons):
    """Phrases des cas que cette base, affaiblie, ne prouve plus."""
    try:
        with d.base_jetable() as b:
            assert b.executer(d.generer(faux)) == []
            pb, sans = preuves.jouer(b, g.cas, raisons)
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    perdus = {x.split()[0] for x in pb + sans}
    return {c["phrase"] for c in g.cas if c["id"] in perdus}


def test_chaque_colonne_oubliee_par_la_base_est_vue(d):  # noqa: F811
    """La base oublie une colonne d'un contrôle : les cas qui la visent, et eux seuls, ne sont plus prouvés."""
    mpd = construire()
    g, raisons = preuves.generer(d, mpd, MCD, DICO), refus.Raisons(d, mpd, MCD)
    vues = 0
    for oubliees, faux in affaiblies(mpd):
        attendus = {c["phrase"] for c in g.cas if any(oubliees.get(tuple(a)) == c.get("defaut", 0) for a in c["attendues"])}
        assert len(attendus) >= len(oubliees), "chaque colonne de chaque contrôle est visée"
        assert jouer_sur(d, faux, g, raisons) == attendus | ({x for x in (c["phrase"] for c in g.cas) if FIGE in x} if d.NOM == "mysql" else set())
        vues += len(oubliees)
    assert vues == 27


def test_un_etat_oublie_par_la_base_est_vu(d):  # noqa: F811
    """Le contrôle ne joue plus à l'état annulée ; et le statut n'est plus obligatoire, ce que MySQL ne montre pas : son trigger refuse d'abord."""
    mpd = construire()
    g, raisons = preuves.generer(d, mpd, MCD, DICO), refus.Raisons(d, mpd, MCD)
    faux = copy.deepcopy(mpd)
    t = next(t for t in faux["tables"] if t["nom"] == "commande")
    next(k for k in t["checks"] if "annulée" in k["expression"].get("si", {}).get("valeurs", []))["expression"]["si"]["valeurs"].remove("annulée")
    next(c for c in t["colonnes"] if c["nom"] == "statut")["nullable"] = True
    perdus = {x for x in jouer_sur(d, faux, g, raisons) if FIGE not in x}
    assert perdus == {c["phrase"] for c in g.cas if "vaut « annulée »" in c["phrase"] or "sans « statut »" in c["phrase"] and d.NOM != "mysql"}


def dossiers():
    """Chaque condition interdit ce qu'une autre exige, et l'une ne dépend d'aucun état : le repreneur, possible au dernier état, demande un motif."""
    def etat(v):
        return {"attribut": "ATT-002", "valeurs": [v]}
    dico = {"donnees": [att(1, "numéro"), att(2, "état", valeurs=["ouvert", "réservé", "libéré"], defaut="ouvert"), att(3, "réservé le", "date", **FACULTATIF),
                        att(4, "motif", **FACULTATIF), att(5, "libéré le", "date", **FACULTATIF), att(6, "ouvert par", **FACULTATIF), att(7, "repreneur", **FACULTATIF)]}
    mcd = {"entites": [ent(1, "DOSSIER", *(f"ATT-{n:03}" for n in range(1, 8)), ident=["ATT-001"])], "associations": [], "contraintes": [
        ctr(1, "transitions", attribut="ATT-002", initiales=["ouvert"], transitions=[["ouvert", "réservé"], ["réservé", "libéré"]]),
        ctr(2, "condition", si=etat("ouvert"), obligatoires=["ATT-006"], vides=["ATT-003", "ATT-005", "ATT-007"]),
        ctr(3, "condition", si=etat("réservé"), obligatoires=["ATT-003"], vides=["ATT-005", "ATT-007"]),
        ctr(4, "condition", si=etat("libéré"), obligatoires=["ATT-005"], vides=["ATT-003"]),
        ctr(5, "condition", si={"attribut": "ATT-007", "vide": False}, obligatoires=["ATT-004"])]}
    return construire(mcd, dico), mcd, dico


def test_condition_imbriquee_et_colonnes_croisees(d):  # noqa: F811
    mpd, mcd, dico = dossiers()
    g, raisons = preuves.generer(d, mpd, mcd, dico), refus.Raisons(d, mpd, mcd)
    assert g.non_prouves == [] and any(c["phrase"].startswith("CTR-005 : DOSSIER sans motif") for c in g.cas)
    assert jouer_sur(d, mpd, g, raisons) == set()
    for oubliees, faux in affaiblies(mpd):
        assert jouer_sur(d, faux, g, raisons) == {c["phrase"] for c in g.cas if any(oubliees.get(tuple(a)) == c.get("defaut", 0) for a in c["attendues"])}


def test_un_cas_a_plusieurs_defauts_n_est_pas_joue():
    pg = dialectes.charger("postgresql")
    mpd = construire()
    g, r = preuves.Generateur(pg, mpd, MCD, DICO), refus.Raisons(pg, mpd, MCD)
    si, voulues = {"colonne": "statut", "valeurs": ["préparée"]}, r.attendues({"viole": {"nature": "contrainte", "element": "CTR-002"}, "etapes": [{}]})
    for remplies, joue in (({"bon"}, True), ({"bon", "ville"}, False)):
        g.essai("essai", voulues, lambda s, x=remplies: s.creer_si("commande", si, {c: None for c in ("facture", "echeance") if c not in x}, voulues, x),
                defaut=("bon", "rempli"), si=si)
        assert bool(g.cas) is joue or "ville rempli" in g.non_prouves[-1]
    assert len(g.cas) <= 1 and "ville rempli" in g.non_prouves[-1] and g.restes[-1]["si"] == ("statut", "préparée")


def test_un_etat_jamais_atteint_est_dit():
    mcd = copy.deepcopy(MCD)
    mcd["contraintes"][0]["transitions"].remove(["préparée", "annulée"])
    mpd = mld.construire(DICO, REGLES, mcd, controles.ESSAI)
    restes = [x for x in preuves.generer(dialectes.charger("postgresql"), mpd, mcd, DICO).non_prouves if x.startswith("CTR-002")]
    assert len(restes) == 9 and all("vaut « annulée »" in x and "n'atteint jamais annulée" in x for x in restes)
    restes = [x for x in preuves.generer(dialectes.charger("postgresql"), mpd, mcd, DICO).non_prouves if x.startswith("CTR-001")]
    assert len(restes) == 3 and all("de l'état « annulée »" in x and "n'atteint jamais annulée" in x for x in restes)


def test_chaque_passage_interdit_admis_par_la_base_est_vu(d):  # noqa: F811
    """La base admet tous les départs et tous les passages : chaque cas qui en essaie un, et eux seuls, n'est plus prouvé."""
    mpd = construire()
    g, raisons = preuves.generer(d, mpd, MCD, DICO), refus.Raisons(d, mpd, MCD)
    faux = copy.deepcopy(mpd)
    (cycle,) = [r for t in faux["tables"] for r in t["transitions"]]
    etats = ["préparée", "livrée", "facturée", "annulée"]
    cycle.update(initiales=etats, transitions=[[a, b] for a in etats for b in etats if a != b])
    attendus = {c["phrase"] for c in g.cas if c.get("passage", [0, 0, None])[2]}
    assert len(attendus) == 12 and {x for x in jouer_sur(d, faux, g, raisons) if FIGE not in x} == attendus


def test_trop_de_passages_est_dit(monkeypatch):
    monkeypatch.setattr(preuves, "PASSAGES_MAX", 5)
    g = preuves.generer(dialectes.charger("postgresql"), construire(), MCD, DICO)
    assert sum("passage" in c for c in g.cas) == 6, "5 passages, et la valeur inconnue"
    assert len(g.non_prouves) == 7 and all("12 départs et passages interdits, 5 au plus" in x for x in g.non_prouves)


def test_les_vides_se_deduisent_sans_chercher(monkeypatch):
    """La colonne qui décide peut venir avant ou après celles qu'elle vide."""
    monkeypatch.setattr(valeurs, "ESSAIS_MAX", 100)
    t = next(t for t in construire()["tables"] if t["nom"] == "commande")
    cols = [c["nom"] for c in t["colonnes"] if (c["origine"] or "").startswith("ATT-")]
    for ordre in (cols, cols[::-1]):
        ligne = valeurs.remplir(t, ordre, {}, 0, lambda *_: True)
        assert list(ligne) == ordre and ligne["statut"] == "préparée" and ligne["bon"] is None is ligne["ville"]
    # Deux départs possibles, dont un seul vide tout : le statut se choisit d'abord, où qu'il soit.
    t = {**t, "transitions": [{**t["transitions"][0], "initiales": ["livrée", "préparée"]}]}
    monkeypatch.setattr(valeurs, "ESSAIS_MAX", 300)
    ligne = valeurs.remplir(t, cols[::-1], {}, 0, lambda *_: True)
    assert list(ligne) == cols[::-1] and ligne["statut"] == "préparée" and ligne["bon"] is None


# --- ce qui reste non prouvé -------------------------------------------------------------------------
def test_seul_un_cas_qui_vise_le_meme_defaut_prouve():
    pg = dialectes.charger("postgresql")
    mpd = construire()
    r = refus.Raisons(pg, mpd, MCD)
    g = preuves.generer(pg, mpd, MCD, DICO)
    restes = [{"texte": c["phrase"], "attendues": c["attendues"], "defaut": c.get("defaut"), "si": c.get("si"), "passage": c.get("passage")} for c in g.cas]

    def etape(k, **v):
        return {k: "c", "valeurs": {x.replace("_", "-"): y for x, y in v.items()}}

    def cas(viole, nature, *etapes):
        return {"preparation": [{"inserer": "ENT-001", "alias": "a", "valeurs": {"ATT-001": "A"}}, {"inserer": "ENT-002", "alias": "c", "valeurs": {
            "ATT-002": "C1", "ATT-003": "2026-01-01", "REL-001": "a"}}], "cas": [{"id": "CAS-001", "phrase": "x", "attendu": "refuse", "justifie_par": ["RG-001"],
                                                                                 "viole": {"nature": nature, "element": viole}, "etapes": list(etapes)}]}

    def prouves(x, **k):
        assert controles.schema("exemples", x) == []
        reste = preuves.sans_autre_preuve(pg, mpd, x, r, restes, **k)
        return [t["texte"] for t in restes if t["texte"] not in reste]
    sans_date = cas("CTR-003", "contrainte", etape("modifier", ATT_004="livrée", ATT_005="B1"))
    (vu,) = prouves(sans_date)
    assert vu.startswith("CTR-003 : COMMANDE sans livree_le")
    assert prouves(sans_date, sauf={"CAS-001"}) == []
    assert prouves(cas("CTR-003", "contrainte", etape("modifier", ATT_004="livrée"))) == [], "deux défauts à la fois ne disent pas lequel est refusé"
    (vu,) = prouves(cas("CTR-002", "contrainte", etape("modifier", ATT_004="annulée", ATT_005="B1")))
    assert vu.startswith("CTR-002 : COMMANDE avec bon (quand statut vaut « annulée »)"), "l'état préparée n'est pas prouvé par l'état annulée"
    neuve = {"ATT-002": "C2", "ATT-003": "2026-01-01", "REL-001": "a"}
    for etapes, dit in (([etape("modifier", ATT_004="facturée")], "de l'état « préparée » à « facturée »"),
                        ([etape("modifier", ATT_004="annulée"), etape("modifier", ATT_004="livrée")], "de l'état « annulée » à « livrée »"),
                        ([{"inserer": "ENT-002", "alias": "n", "valeurs": {**neuve, "ATT-004": "livrée"}}], "à l'état « livrée » dès la création"),
                        ([etape("modifier", ATT_004="perdue")], "à l'état inconnu « ? »")):
        assert prouves(cas("CTR-001", "contrainte", *etapes)) == [f"CTR-001 : COMMANDE {dit} est refusé"]
    assert prouves(cas("REL-001", "lien", {"supprimer": "a"})) == [], "garder un client cité n'est pas refuser un client inexistant"
    (vu,) = prouves(cas("REL-001", "obligation", etape("modifier", REL_001=None)))
    assert vu.startswith("PASSER : COMMANDE sans CLIENT")


def test_la_reserve_se_voit_partout(p, d, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    monkeypatch.setattr(validation.webbrowser, "open", lambda *_: True)
    cadrer(p), extraire(p, METIER + TECHNIQUE), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": d.NOM, "saisi": None, "version": None}, "exports": ["html"]})
    approuver(p)
    vrai = preuves.Generateur._vide

    def bloque(self, phrase, t, col):       # « pages » ne se construit plus, et aucun cas validé ne l'essaie
        if col == "pages":
            self.laisser(f"{phrase} est refusé : essai impossible", {("vide", t["nom"], col)})
        else:
            vrai(self, phrase, t, col)
    r = generation.generer(p)
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    monkeypatch.setattr(commun, "a_approuver", lambda *_: [])
    assert preuves.reserve(r) is None and "réserve" not in pilote.statut(p)["message"]
    monkeypatch.setattr(preuves.Generateur, "_vide", bloque)
    r = generation.generer(p)
    assert r["verdict"] == "teste" and len(r["cas_generes"]["sans_autre_preuve"]) == 1
    dit = "1 non essayé(s) sur 5 cas générés, dont 1 qu'aucun cas validé ne prouve"
    s = pilote.statut(p)
    assert s["etape"] == "valider-mpd" and dit in s["message"] and "pages" in s["sans_preuve"][0]
    assert s["problemes"] == [], "ce n'est pas une erreur du projet"
    validation.presenter(p, "mpd")
    vu = capsys.readouterr().out
    assert dit in vu and "« pages » est refusé" in vu
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert dit in rapport.split("## Cas générés")[0] and "**Prouvés par rien**" in rapport
    assert dit in dossier.texte(p, s) and "réserve" in (p / "sortie" / "mpd.svg").read_text(encoding="utf-8")
    page = json.loads(re.search(r"const D = (\{.*\});", (p / "sortie" / "mpd.html").read_text(encoding="utf-8"))[1])
    assert page["reserve"] == dit and "pages" in page["sans_preuve"][0]
    approuver(p)
    s = pilote.statut(p)
    assert s["etape"] == "fin" and dit in s["message"] and s["sans_preuve"]


def test_reserve_couverte_ou_ancienne():
    r = {"verdict": "teste", "cas_generes": {"construits": 2, "non_prouves": ["x : y", "GEN-002 z"], "sans_autre_preuve": []}}
    assert preuves.reserve(r) == "1 non essayé(s) et 1 sans conclusion sur 3 cas générés, tous prouvés par un cas validé"
    del r["cas_generes"]["sans_autre_preuve"]
    assert "relance la génération" in preuves.reserve(r)
    assert preuves.reserve({**r, "verdict": "non_teste"}) is None and preuves.reserve({"verdict": "teste", "cas_generes": None}) is None


# --- index écarté ------------------------------------------------------------------------------------
def avis_index(demandes=(), questions=(), **decisions):
    from test_index import PAR_DATE, lire, schema_neutre
    dec = {**lire("decisions"), "index": list(demandes), **decisions}
    return index.avertissements(schema_neutre(index=list(demandes)), lire("mcd"), lire("dictionnaire"), dec, [PAR_DATE], "postgresql", list(questions))


ECARTE = {"index_ecartes": [{"lecture": "LEC-001", "justification": "dix lignes par an"}]}
QUESTION = {"id": "Q-097", "serie": "technique", "sujet": "volumes", "question": "Faut-il des index en plus ?", "statut": "repondue", "reponse": "Non, aucun",
            "raison": "LEC-001 lit peu de lignes."}


def test_index_ecarte_par_une_decision():
    (a,) = avis_index(**ECARTE)
    assert "sans index utile ; index écarté, raison : dix lignes par an" in a and "à proposer" not in a
    from test_index import demande
    assert avis_index([demande("ENT-002", "ATT-011")]) == []
    (a,) = avis_index([demande("ENT-002", "ATT-011")], **ECARTE)
    assert "sans effet" in a, "la lecture est déjà servie"


@pytest.mark.parametrize("change, citee", [
    ({}, True), ({"question": "Les index prévus suffisent-ils ?", "reponse": "Non, il en faut un sur la date"}, True),
    ({"question": "Peut-on se passer d'un index pour LEC-001 ?", "reponse": "Non"}, True), ({"reponse": "Non pour LEC-002, oui pour LEC-001"}, True),
    ({"reponse": "Non décidé, à revoir avec le DBA"}, True), ({"raison": "LEC-0010 seulement"}, False),
    ({"raison": "LEC-002 lit dix lignes.", "enjeu": "LEC-001 n'est pas concernée"}, False), ({"statut": "hypothese"}, False),
    ({"question": "Quel volume prévoir ?"}, False), ({"serie": "metier"}, False)])
def test_une_reponse_ne_retire_jamais_l_avertissement(change, citee):
    from test_index import demande
    q = {**QUESTION, **change}
    (a,) = avis_index(questions=[q])
    assert "sans index utile ; à proposer" in a and "écarté" not in a and (f"à lire avec Q-097 « {q['reponse']} »" in a) is citee
    assert avis_index([demande("ENT-002", "ATT-011")], [q]) == [], "une lecture déjà servie n'a pas d'avertissement"


def test_index_ecartes_controles_et_approuves(p):  # noqa: F811
    cadrer(p), extraire(p, METIER + TECHNIQUE), ecrire(p, "relecture", {"remarques": []}), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, **ECARTE})
    assert any("lecture inconnue LEC-001" in x for x in controles.decisions(p))
    assert controles._index_ecartes({"index_ecartes": ECARTE["index_ecartes"] * 2}, {"lectures": [{"id": "LEC-001"}]}) == [
        "index_ecartes : LEC-001 écrit deux fois, réunis les raisons"]
    ecrire(p, "mpd-relationnel", {}), ecrire(p, "decisions", DECISIONS)
    (p / "sortie").mkdir(exist_ok=True), (p / "sortie" / "resultat.json").write_text('{"moteur": "postgresql"}', encoding="utf-8")
    sans = commun.empreintes(p)["mpd"]
    ecrire(p, "decisions", {**DECISIONS, "index_ecartes": []})
    assert commun.empreintes(p)["mpd"] == sans, "un projet qui n'écarte rien reste approuvé"
    ecrire(p, "decisions", {**DECISIONS, **ECARTE})
    assert commun.empreintes(p)["mpd"] != sans
