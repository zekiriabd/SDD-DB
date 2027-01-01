"""Sous-types : même clé que le parent, exclusivité tenue par la base, totalité renvoyée à l'application."""
import json

import pytest

from moteur import alertes, coherence, commun, controles, dessin, dialectes, donnees, dossier, exemples, exports, generation, mld, notation, preuves, refus
from moteur.dialectes.base import attendu, ecarts
from test_contraintes import REGLES, att, ctr, ent, rel
from test_dialectes import base, d  # noqa: F401
from test_parcours import (DECISIONS, DICO, METIER, REGLES as REGLES_PROJET, SRC, TECHNIQUE, approuver, cadrer, ecrire, etape, extraire, p, question)  # noqa: F401


def herite(i, nom, *atts, ident=()):
    e = ent(i, nom, *atts, ident=ident)
    return e if ident else {**e, "identifiant": {"nature": "herite", "attributs": []}}


def spe(exclusif=True, total=False, i=1, parent="ENT-001", enfants=("ENT-002", "ENT-003"), **k):
    return {"id": f"SPE-{i:03}", "parent": parent, "enfants": list(enfants), "exclusif": exclusif, "total": total, "sources": SRC, **k}


def monde(*spes, **k):
    """PERSONNE, ses sous-types CLIENT (siret propre) et ENSEIGNANT, CADRE sous ENSEIGNANT, COMMANDE d'un CLIENT."""
    dico = {"donnees": [att(1, "nom"), att(2, "siret"), att(3, "matière"), att(4, "numéro"), att(5, "prime", "entier"),
                        att(6, "état", defaut="ouvert"), att(7, "sorte", **k)]}
    mcd = {"entites": [
        ent(5, "CADRE", "ATT-005"), herite(2, "CLIENT", "ATT-002", "ATT-006", ident=["ATT-002"]), herite(3, "ENSEIGNANT", "ATT-003"),
        ent(4, "COMMANDE", "ATT-004", ident=["ATT-004"]), ent(1, "PERSONNE", "ATT-001", "ATT-007", ident=["ATT-001"])],
        "associations": [rel(1, "PASSER", ("ENT-004", "1,1"), ("ENT-002", "0,n"))],
        "contraintes": [ctr(1, "transitions", attribut="ATT-006", initiales=["ouvert"], transitions=[["ouvert", "clos"]]),
                        ctr(2, "verrou", attribut="ATT-006", valeurs=["clos"], cible="ENT-004")],
        "specialisations": list(spes) or [spe(), spe(i=2, parent="ENT-003", enfants=["ENT-005"], total=True)]}
    if any("ENT-005" in s["enfants"] for s in mcd["specialisations"]):
        mcd["entites"][0]["identifiant"] = {"nature": "herite", "attributs": []}
    return mcd, dico


def construire(mcd, dico, **decisions):
    mpd = mld.construire(dico, REGLES, mcd, {**controles.ESSAI, **decisions})
    assert controles.schema("mcd", mcd) == [] and controles.schema("mpd-relationnel", mpd) == []
    return mpd


def pose(table, alias, **v):
    return {"inserer": table, "alias": alias, "valeurs": {k.replace("_", "-"): x for k, x in v.items()}}


def cas(i, viole, *etapes, nature="contrainte"):
    return {"id": f"CAS-{i:03}", "phrase": f"cas {i}", "attendu": "refuse" if viole else "accepte", "justifie_par": ["RG-001"],
            **({"viole": {"nature": nature, "element": viole}} if viole else {}), "etapes": list(etapes)}


PREPARATION = [pose("ENT-001", "zoe", ATT_001="Zoé", ATT_007="x", SPE_001="ENT-002"), pose("ENT-001", "ali", ATT_001="Ali", ATT_007="x", SPE_001="ENT-003"),
               pose("ENT-001", "lea", ATT_001="Léa", ATT_007="x")]
CLIENT, ENSEIGNANT = pose("ENT-002", "c", SPE_001="zoe", ATT_002="S1"), pose("ENT-003", "e", SPE_001="ali", ATT_003="maths")
COMMANDE = pose("ENT-004", "k", ATT_004="K1", REL_001="c")
CAS = {"preparation": PREPARATION, "cas": [
    cas(1, None, CLIENT, ENSEIGNANT, COMMANDE), cas(2, "SPE-001", pose("ENT-003", "e", SPE_001="zoe", ATT_003="maths")),
    cas(3, "SPE-001", pose("ENT-002", "c", SPE_001="lea", ATT_002="S1")),
    cas(4, "ENT-002", CLIENT, pose("ENT-002", "c2", SPE_001="zoe", ATT_002="S2"), nature="identifiant"),
    cas(5, "SPE-001", CLIENT, {"modifier": "zoe", "valeurs": {"SPE-001": "ENT-003"}}),
    cas(6, None, {"modifier": "lea", "valeurs": {"SPE-001": "ENT-002"}}, pose("ENT-002", "c", SPE_001="lea", ATT_002="S1")),
    cas(7, None, CLIENT, {"supprimer": "zoe"}, pose("ENT-001", "zoe2", ATT_001="Zoé", ATT_007="x", SPE_001="ENT-002"), pose("ENT-002", "c2", SPE_001="zoe2", ATT_002="S1")),
    cas(8, "CTR-002", CLIENT, COMMANDE, {"modifier": "c", "valeurs": {"ATT-006": "clos"}}, {"modifier": "k", "valeurs": {"ATT-004": "K2"}}),
    cas(9, "ENT-002", CLIENT, {"modifier": "ali", "valeurs": {"SPE-001": "ENT-002"}}, pose("ENT-002", "c2", SPE_001="ali", ATT_002="S1"), nature="identifiant")]}

SORTES = {"attribut": "ATT-007", "valeurs": {"ENT-002": "cli", "ENT-003": "ens"}}
MONDES = {"deux niveaux": monde(), "XT": monde(spe(total=True)), "T": monde(spe(False, True)), "libre": monde(spe(False)),
          "donnee": monde(spe(total=True, discriminant=SORTES), valeurs=["cli", "ens"]),
          "donnee facultative": monde(spe(discriminant=SORTES), obligatoire=False)}
DECISIONS_ = [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}, {"classement": "insensible_casse"}]


@pytest.mark.parametrize("nom, decisions", [(n, {}) for n in MONDES] + [("deux niveaux", x) for x in DECISIONS_[1:]],
                         ids=[*MONDES, "pascal", "uuid", "insensible"])
def test_structure_et_preuves(d, base, nom, decisions):  # noqa: F811
    mcd, dico = MONDES[nom]
    mpd = construire(mcd, dico, **decisions)
    assert coherence.fidelite(mcd, dico, mpd, {**controles.ESSAI, **decisions}) == [] and coherence.contradictions(mcd, dico) == []
    assert base.executer(d.generer(mpd)) == []
    assert ecarts(attendu(d, mpd), base.lire()) == []
    g = preuves.generer(d, mpd, mcd, dico)
    assert preuves.jouer(base, g.cas, refus.Raisons(d, mpd, mcd)) == ([], []) and g.non_prouves == []
    assert any("à la fois CLIENT et ENSEIGNANT" in c["phrase"] for c in g.cas) == mcd["specialisations"][0]["exclusif"]


@pytest.mark.parametrize("decisions", DECISIONS_, ids=["defaut", "pascal", "uuid", "insensible"])
def test_cas_de_l_utilisateur(d, base, decisions):  # noqa: F811
    mcd, dico = monde(spe())
    mpd = construire(mcd, dico, **decisions)
    assert controles.schema("exemples", CAS) == []
    assert base.executer(d.generer(mpd)) == []
    assert exemples.verifier(base, exemples.instructions(d, mpd, CAS), refus.Raisons(d, mpd, mcd)) == ([], [])


@pytest.mark.parametrize("c", CAS["cas"], ids=lambda c: c["id"])
def test_jeu_de_demonstration(c):
    if any("supprimer" in e for e in c["etapes"]):
        pytest.skip("un jeu n'efface rien")
    mcd, dico = monde(spe())
    mpd = construire(mcd, dico)
    pb = [x for x in donnees.controler(mpd, mcd, {"lignes": PREPARATION + c["etapes"]}) if not x.startswith("couverture")]
    if c["attendu"] == "accepte":
        assert pb == []
    else:
        noms = {n for _, n in refus.Raisons(dialectes.charger("postgresql"), mpd, mcd).attendues(c)}
        # Le jeu cite la contrainte par son nom, sauf un verrou : la donnée qui fige.
        assert len(pb) == 1 and any(n in pb[0] or "verrou" in n and "figée par client.etat" in pb[0] for n in noms), (pb, noms)


@pytest.mark.parametrize("ligne, attendu_", [
    (pose("ENT-002", "c2", SPE_001="k", ATT_002="S2"), "k est une ligne de commande"), (pose("ENT-004", "k2", ATT_004="K2", REL_001="ali"), "ali est une ligne de personne")])
def test_alias_d_une_autre_table(ligne, attendu_):
    mcd, dico = monde(spe())
    mpd = construire(mcd, dico)
    pb = donnees.controler(mpd, mcd, {"lignes": PREPARATION + [CLIENT, COMMANDE, ligne]})
    assert len(pb) == 1 and attendu_ in pb[0], pb
    with pytest.raises(ValueError, match=attendu_):
        exemples.instructions(dialectes.charger("postgresql"), mpd, {"preparation": PREPARATION + [CLIENT, COMMANDE], "cas": [cas(1, None, ligne)]})


def test_un_sous_type_vaut_aussi_son_parent():
    """Même clé : un lien vers PERSONNE accepte l'alias d'un CLIENT."""
    mcd, dico = monde(spe())
    mcd["associations"].append(rel(2, "OUVRIR", ("ENT-004", "0,1"), ("ENT-001", "0,n")))
    lignes = PREPARATION + [CLIENT, pose("ENT-004", "k", ATT_004="K1", REL_001="c", REL_002="c")]
    assert [x for x in donnees.controler(construire(mcd, dico), mcd, {"lignes": lignes}) if not x.startswith("couverture")] == []


def test_un_verrou_du_parent_ne_fige_pas_ses_sous_types():
    mcd, dico = monde(spe(), spe(i=2, parent="ENT-003", enfants=["ENT-005"]))
    verrou = [ctr(i, "verrou", attribut="ATT-007", valeurs=["x"], cible=e) for i, e in ((3, "ENT-001"), (4, "ENT-002"))]
    mcd["contraintes"] += verrou
    dits = [x for x in construire(mcd, dico)["hors_base"] if "verrou" in x]
    assert len(dits) == 2 and "enseignant" in dits[0] and "client" not in dits[0] and "un verrou par sous-type" in dits[0], dits
    assert "cadre" in dits[1] and "application" in dits[1], "aucun lien direct : la base ne peut pas le figer"
    mcd["contraintes"].pop(), mcd["contraintes"].pop()
    assert not any("verrou" in x for x in construire(mcd, dico)["hors_base"])


def test_la_totalite_va_a_l_application():
    for exclusif in (True, False):
        mpd = construire(*monde(spe(exclusif, True)))
        assert any("SPE-001" in x and "la base ne le garantit pas" in x for x in mpd["hors_base"])
        assert any("SPE-001" in x and "supprime aussi" in x for x in mpd["avertissements"])
    assert not any("SPE-001" in x for x in construire(*monde(spe()))["hors_base"])


def test_schema_attendu():
    t = {t["nom"]: t for t in construire(*monde(spe()))["tables"]}
    client, personne = t["client"], t["personne"]
    assert client["cle_primaire"]["colonnes"] == ["id"] and client["index"] == []
    assert [(f["colonnes"], f["table"], f["colonnes_cibles"], f["suppression"]) for f in client["cles_etrangeres"]] == [
        (["id", "type_personne"], "personne", ["id", "type_personne"], "cascade")]
    assert next(c for c in personne["colonnes"] if c["nom"] == "type_personne")["nullable"] is True
    assert t["commande"]["cles_etrangeres"][0]["table"] == "client"


@pytest.mark.parametrize("casse", [
    lambda t: t["client"]["cles_etrangeres"].clear(), lambda t: t["client"]["checks"].clear(),
    lambda t: t["client"]["cles_etrangeres"][0].update(colonnes=["id"], colonnes_cibles=["id"]),
    lambda t: t["enseignant"]["checks"][0]["expression"].update(valeurs=["client"]),
    lambda t: next(c for c in t["personne"]["colonnes"] if c["nom"] == "type_personne").update(nullable=False),
    lambda t: t["commande"]["cles_etrangeres"].append({**t["client"]["cles_etrangeres"][0]})],
    ids=["lien", "type libre", "exclusivite", "meme type", "total a tort", "en trop"])
def test_fidelite_voit_un_sous_type_mal_converti(casse):
    mcd, dico = monde(spe())
    mpd = construire(mcd, dico)
    casse({t["nom"]: t for t in mpd["tables"]})
    assert coherence.fidelite(mcd, dico, mpd)


# --- modèle refusé ------------------------------------------------------------------------------
def nature(m, i, n):
    next(e for e in m["entites"] if e["id"] == i)["identifiant"]["nature"] = n


@pytest.mark.parametrize("s, change, attendu_", [
    ([spe(), spe(i=2)], None, "un seul parent"), ([spe(enfants=["ENT-009"])], None, "entité inconnue ENT-009"),
    ([spe()], lambda m: nature(m, "ENT-003", "technique"), "l'identité de son parent"),
    ([spe(enfants=["ENT-002"])], None, "aucune spécialisation"),
    ([spe(discriminant={**SORTES, "attribut": "ATT-003"})], None, "n'est pas une donnée du parent"),
    ([spe(discriminant={"attribut": "ATT-007", "valeurs": {"ENT-002": "a"}})], None, "une valeur différente à chaque sous-type"),
    ([spe(discriminant={"attribut": "ATT-007", "valeurs": {"ENT-002": "a", "ENT-003": "A"}})], None, "« a » et « A »"),
    ([spe(discriminant={"attribut": "ATT-007", "valeurs": {"ENT-002": "salarié", "ENT-003": " Salarie "}})], None, "casse, les accents ou les espaces"),
    ([spe(False, discriminant=SORTES)], None, "plusieurs sous-types")])
def test_specialisation_fausse(s, change, attendu_):
    mcd, dico = monde(*s)
    if change:
        change(mcd)
    pb = controles._specialisations(mcd["entites"], mcd["specialisations"], {a["id"]: a for a in dico["donnees"]})
    assert any(attendu_ in x for x in pb), pb


def test_boucles():
    mcd, dico = monde(spe(), spe(i=2, parent="ENT-003", enfants=["ENT-001"]))
    (pb,) = controles._boucles(mcd["entites"], [], mcd["specialisations"])
    assert "retire une de ces spécialisations" in pb and "minimum" not in pb
    with pytest.raises(ValueError, match="en boucle"):
        mld.construire(dico, REGLES, mcd, controles.ESSAI)
    # PERSONNE exige une COMMANDE, qui exige un CLIENT, qui exige une PERSONNE.
    mcd, _ = monde(spe())
    liens = [*mcd["associations"], rel(2, "OUVRIR", ("ENT-001", "1,1"), ("ENT-004", "0,n"))]
    (pb,) = controles._boucles(mcd["entites"], liens, mcd["specialisations"])
    assert "sous-type" in pb and "PASSER ou OUVRIR" in pb or "OUVRIR ou PASSER" in pb


def test_decision_de_cle_et_colonne_en_double():
    mcd, dico = monde(spe())
    dec = {**controles.ESSAI, "cle_primaire": {"strategie": "uuid", "exceptions": {"ENT-002": "int_auto"}}}
    assert "sa clé est celle de PERSONNE" in mld.defauts_decisions(mcd, dec)[0]
    dico["donnees"][6]["nom"] = "type personne"
    with pytest.raises(ValueError, match="donne un autre `nom`"):
        construire(mcd, dico)
    mcd["specialisations"][0]["nom"] = "statut"
    assert construire(mcd, dico)


def test_discriminant_contredit_par_le_dictionnaire():
    mcd, dico = monde(spe(total=True, discriminant=SORTES), valeurs=["cli"], obligatoire=False)
    pb = coherence.contradictions(mcd, dico)
    assert any("ne peut pas valoir ens" in x for x in pb) and any("n'est pas obligatoire" in x for x in pb)


def test_sous_type_vide_signale():
    mcd, dico = monde(spe())
    mcd["entites"][2]["attributs"] = []
    assert "sous-type sans donnée" in alertes.alertes(mcd, dico)["VIDE:ENT-003"]


# --- ce que l'on voit -----------------------------------------------------------------------------
@pytest.mark.parametrize("exclusif, total, signe, mots, lu", [
    (True, True, "XT", "{disjoint, complete}", "exactement un"), (True, False, "X", "{disjoint, incomplete}", "au plus un"),
    (False, True, "T", "{overlapping, complete}", "au moins un"), (False, False, "", "{overlapping, incomplete}", "aucun, un ou plusieurs")])
def test_dessins(exclusif, total, signe, mots, lu):
    mcd, dico = monde(spe(exclusif, total))
    merise, uml = (dessin.conceptuel("x", mcd, dico, m) for m in ("merise", "uml"))
    assert 'data-id="SPE-001"' in merise and f">{signe}</text>" in merise and "data-heritage" not in merise
    assert uml.count("data-heritage") == 2 and mots in uml and 'data-id="SPE-001"' not in uml
    assert notation.lecture(mcd)[-1] == (f"Sous-types de PERSONNE : chaque PERSONNE est {lu} de CLIENT, ENSEIGNANT ; "
                                         "chaque CLIENT, chaque ENSEIGNANT est aussi un élément de PERSONNE")


def test_exports_et_dossier(p):  # noqa: F811
    mcd, dico = monde(spe())
    mpd = construire(mcd, dico)
    (lien,) = [f for f in exports._liens(mpd) if f["enfant"] == "client"]
    assert lien["un"] and not lien["facultatif"]
    assert 'startArrow=block;startFill=0' in exports.drawio(mpd, mcd, dico, lambda c: "x")
    assert '"client".("id", "type_personne") - "personne".("id", "type_personne")' in exports.dbml(mpd, lambda c: "x")
    cadrer(p), extraire(p), ecrire(p, "mcd", mcd)
    texte = "\n".join(dossier._modele(dossier.Projet(p)))
    assert "SPE-001 « sous-types de PERSONNE »" in texte and "l'identifiant de PERSONNE" in texte


@pytest.mark.parametrize("relies", [True, False])
def test_validation_dit_les_sous_types_une_fois(p, capsys, monkeypatch, relies):  # noqa: F811
    from moteur import approuver
    monkeypatch.setattr(approuver.webbrowser, "open", lambda *_: True)
    monkeypatch.setattr(approuver, "dessiner", lambda *_: {})
    mcd, dico = monde(spe())
    mcd["associations"] = [*mcd["associations"], rel(2, "SUIVRE", ("ENT-003", "0,n"), ("ENT-004", "0,n"))] if relies else []
    cadrer(p), extraire(p), ecrire(p, "dictionnaire", {**DICO, **dico}), ecrire(p, "mcd", mcd), ecrire(p, "exemples", CAS)
    ecrire(p, "regles", {"regles": []})
    approuver.presenter(p, "mcd")
    assert capsys.readouterr().out.count("Sous-types de PERSONNE") == 1


def test_tracabilite_d_un_sous_type(p):  # noqa: F811
    mcd, dico = monde(spe())
    cadrer(p), extraire(p), ecrire(p, "decisions", DECISIONS), ecrire(p, "exemples", CAS)
    texte = generation.rapport(p, construire(mcd, dico), mcd, dico, {"regles": []},
                               {"moteur": "postgresql", "verdict": "non_teste", "raison": "essai", "problemes": [], "cas_joues": 0})
    lignes = [x for x in texte.splitlines() if x.startswith(("| client.id |", "| client.type_personne |", "| personne.type_personne |"))]
    assert len(lignes) == 3 and all("SRC-001" in x and "décision technique" not in x for x in lignes), lignes


# --- le parcours entier, avec un sous-type, un maximum et une donnée calculée ----------------------
def projet_du_lot(p):  # noqa: F811
    def d(i, nom, concept, type_="texte", **k):
        return {**att(i, nom, type_, **k), "concept": concept}
    concepts = [{"id": f"CPT-00{i}", "nom": n, "definition": n, "synonymes": [], "sources": SRC}
                for i, n in enumerate(("personne", "client", "enseignant", "commande"), 1)]
    donnees_ = [d(1, "nom", "CPT-001"), d(8, "ville", "CPT-001"), d(2, "siret", "CPT-002"), d(3, "matière", "CPT-003"), d(4, "numéro", "CPT-004"),
                d(5, "quantité", "CPT-004", "entier"), d(6, "prix", "CPT-004", "decimal", precision=10, echelle=2),
                {**d(7, "montant", "CPT-004", "decimal"), "calculee": True, "calcul": {"operation": "produit", "termes": ["ATT-005", "ATT-006"]}}]
    liens = [{"id": "LIE-001", "sources": SRC, "cotes": [
        {"concept": "CPT-002", "verbe": "passe", "min": 0, "max": "n", "sources": SRC},
        {"concept": "CPT-004", "verbe": "est passée par", "min": 1, "max": "1", "sources": SRC}]}]
    regle = {**REGLES_PROJET["regles"][0], "enonce": "Deux commandes au plus par client", "compris": "2 au plus"}
    concerne = [c["id"] for c in concepts]
    metier, technique = ([{**q, "concerne": concerne} for q in l] for l in (METIER, TECHNIQUE))
    cadrer(p), ecrire(p, "questions", {"questions": metier}), ecrire(p, "regles", {"regles": [{**regle, "destination": ["trigger"]}]})
    ecrire(p, "dictionnaire", {"concepts": concepts, "donnees": donnees_, "ignores": [], "liens": liens})
    ecrire(p, "relecture", {"remarques": []})
    ents = [ent(1, "PERSONNE", "ATT-001", "ATT-008", ident=["ATT-001"]), herite(2, "CLIENT", "ATT-002"), herite(3, "ENSEIGNANT", "ATT-003"),
            ent(4, "COMMANDE", "ATT-004", "ATT-005", "ATT-006", "ATT-007", ident=["ATT-004"])]
    ecrire(p, "mcd", {"entites": [{**e, "concept": c} for e, c in zip(ents, concerne)], "specialisations": [spe(True, True)],
                      "contraintes": [ctr(1, "maximum", association="REL-001", max=2)],
                      "associations": [{"id": "REL-001", "nom": "PASSER", "attributs": [], "liens": ["LIE-001"], "sources": SRC, "pattes": [
                          {"entite": "ENT-002", "verbe": "passe", "min": 0, "max": "n", "sources": SRC},
                          {"entite": "ENT-004", "verbe": "est passée par", "min": 1, "max": "1", "sources": SRC}]}]})

    def commande(n):
        return pose("ENT-004", f"k{n}", ATT_004=f"K{n}", ATT_005=2, ATT_006=10, REL_001="c")
    ecrire(p, "exemples", {"preparation": [pose("ENT-001", "zoe", ATT_001="Zoé", ATT_008="Lyon", SPE_001="ENT-002"),
                                           pose("ENT-002", "c", SPE_001="zoe", ATT_002="S1")],
                           "cas": [cas(1, None, commande(1), commande(2)), cas(2, "CTR-001", commande(1), commande(2), commande(3))]})
    return metier + technique


@pytest.mark.parametrize("moteur", ["postgresql", "sqlserver", "mysql"])
def test_parcours_entier_du_lot(p, moteur, monkeypatch, capsys):  # noqa: F811
    from moteur import approuver as validation, projet as pilote
    monkeypatch.setattr(pilote, "dossier_projet", lambda nom: p)
    monkeypatch.setattr(validation.webbrowser, "open", lambda *_: True)

    def statut():
        capsys.readouterr()
        assert pilote.main(["statut", "livres"]) == 0
        return json.loads(capsys.readouterr().out)

    def montre(phase):
        validation.presenter(p, phase)
        return capsys.readouterr().out
    questions = projet_du_lot(p)
    assert etape(p) == "valider-dictionnaire", pilote.statut(p)
    montre("dictionnaire"), approuver(p)
    assert controles.mcd(p) == [] and controles.avertissements(p) == []
    ecrire(p, "approbations", {k: v for k, v in commun.charger(p, "approbations").items() if k == "dictionnaire"})
    assert etape(p) == "valider-mcd", pilote.statut(p)
    vu = montre("mcd")
    assert vu.count("Sous-types de PERSONNE") == 1 and "cas 2" in vu
    livre = statut()
    assert livre["etape"] == "valider-mcd", livre
    texte = "\n".join(f.read_text(encoding="utf-8") for f in (p / "sortie").rglob("*.md"))
    assert "au plus 2 liens par CLIENT" in texte and "ATT-005 « quantité » × ATT-006 « prix »" in texte and "Précision non décidée" in texte
    approuver(p)
    ecrire(p, "questions", {"questions": questions})
    ecrire(p, "decisions", {**DECISIONS, "exports": ["html", "drawio", "mermaid", "plantuml", "dbml"], "moteur": {"nom": moteur, "saisi": None, "version": "2019" if moteur == "sqlserver" else None}})
    approuver(p)
    s = statut()
    assert s["etape"] == "generer" and any("nombre maximum de liens" in x for x in s["avertissements"]), s
    r = generation.generer(p)
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    assert r["verdict"] == "teste" and r["problemes"] == [] and r["raisons_non_verifiees"] == [] and r["cas_generes"]["non_prouves"] == [], r
    assert etape(p) == "valider-mpd"
    vu = montre("mpd")
    assert "SPE-001" in vu and "nombre maximum de liens" in vu
    assert "décision technique" not in [x.split("|")[3].strip() for x in (p / "sortie" / "rapport.md").read_text(encoding="utf-8").splitlines()
                                        if "| SPE-001" in x]
    approuver(p)
    assert statut()["etape"] == "fin"
