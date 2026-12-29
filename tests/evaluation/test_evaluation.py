"""L'outil d'évaluation mesure juste : sans faute sur la référence, et la bonne mesure baisse sur un modèle faussé.

Aucune IA n'est lancée : ces tests ne disent rien de la qualité des skills.
"""
import copy
import json
from pathlib import Path

import pytest

import evaluer
import jouer
from comparer import apparier, cle, comparer, plat, resumer
from moteur import controles, conversion, legacy_sql, mld

NOMS = evaluer.references()
SOURCE = [{"type": "question", "ref": "Q-900"}]


def produire(ref):
    """Le projet parfait : ce qu'une IA sans défaut aurait écrit à partir de cette référence."""
    ids, donnees, types = {}, [], {}
    for r in ref["regles"]:
        for x in r.get("contrainte", {}).get("sur", []):
            types[x] = {"intervalle": "decimal", "comparaison": "date"}.get(r["contrainte"]["type"], "texte")
    n = {x["nom"]: f"ENT-{i:03}" for i, x in enumerate(ref["entites"], 1)}
    concept = {x["nom"]: f"CPT-{i:03}" for i, x in enumerate(ref["entites"] + ref["associations"], 1)}

    def attributs(x):
        for a in x["attributs"]:
            nom = f"{x['nom']}.{a['nom']}"
            ids[nom] = f"ATT-{len(ids) + 1:03}"
            donnees.append({"id": ids[nom], "nom": a["nom"], "definition": "d", "concept": concept[x["nom"]], "type": types.get(nom, "texte"),
                            "longueur": 50 if types.get(nom, "texte") == "texte" else None, "obligatoire": True, "defaut": None, "calculee": False,
                            "figee": False, "donnee_personnelle": False, "sources": SOURCE})
        return [ids[f"{x['nom']}.{a['nom']}"] for a in x["attributs"]]
    entites = [{"id": n[x["nom"]], "nom": x["nom"], "definition": "d", "sources": SOURCE, "attributs": attributs(x), "identifiant": {
        "nature": x["identifiant"]["nature"], "attributs": [ids[f"{x['nom']}.{a}"] for a in x["identifiant"]["attributs"]],
        **({"relatif_a": [n[p] for p in x["identifiant"]["relatif_a"]]} if "relatif_a" in x["identifiant"] else {})}} for x in ref["entites"]]
    associations = [{"id": f"REL-{i:03}", "nom": x["nom"], "attributs": attributs(x), "sources": SOURCE,
                     "pattes": [{**p, "entite": n[p["entite"]], "verbe": "v", "sources": SOURCE} for p in x["pattes"]]}
                    for i, x in enumerate(ref["associations"], 1)]
    contraintes, regles = [], []
    for i, r in enumerate(ref["regles"], 1):
        regles.append({"id": f"RG-{i:03}", "enonce": r["citation"], "compris": "c", "destination": ["cardinalite"],
                       "sources": [{"type": "source", "ref": "SRC-001", "citation": r["citation"]}]})
        if "contrainte" in r:
            c = dict(r["contrainte"])
            sur = [ids[x] for x in c.pop("sur")]
            champs = {"comparaison": {"gauche": sur[0], "droite": sur[-1]}, "unique": {"attributs": sur}}.get(c["type"], {"attribut": sur[0]})
            if c["type"] == "verrou":
                champs["cible"] = next(e["id"] for e in entites if sur[0] in e["attributs"])
            contraintes.append({"id": f"CTR-{i:03}", "justifie_par": [f"RG-{i:03}"], **c, **champs})
    questions = [{"id": f"Q-{i:03}", "serie": "metier", "sujet": s["sujets"][0], "question": " ".join(g[0] for g in s["mots"]) + " ?",
                  "bloquante": True, "statut": "ouverte"} for i, s in enumerate(ref["semes"], 1)]
    return {"mcd": {"entites": entites, "associations": associations, "contraintes": contraintes},
            "dictionnaire": {"concepts": [{"id": v, "nom": k, "definition": "d", "synonymes": [], "sources": SOURCE} for k, v in concept.items()],
                             "donnees": donnees, "ignores": []}, "regles": {"regles": regles}, "questions": {"questions": questions}}


def mesures(ref, x):
    return comparer(ref, *(x[k] for k in evaluer.PRODUITS))["mesures"]


@pytest.fixture
def garage():
    ref = evaluer.reference("garage")
    return ref, produire(ref)


def trouver(x, quoi, nom):
    return next(e for e in x["mcd"][quoi] if e["nom"] == nom)


# --- les références elles-mêmes --------------------------------------------------------------------------
def textes(nom):
    entrees = evaluer.REFERENCES / nom / "entrees"
    return {f: controles._normal(conversion.texte_brut(f)) for f in sorted(entrees.rglob("*")) if f.is_file()}


def test_cinq_projets():
    assert len(NOMS) == 5


@pytest.mark.parametrize("nom", NOMS)
def test_reference_prouvee_par_ses_documents(nom):
    ref, t = evaluer.reference(nom), textes(nom)
    tout, fiche = " ".join(t.values()), (evaluer.REFERENCES / nom / "fiche.md").read_text(encoding="utf-8")
    citations = [r["citation"] for r in ref["regles"]] + [d["citation"] for d in ref["deja_dit"]]
    citations += [c for s in ref["semes"] for c in s.get("citations", [])]
    assert [c for c in citations if controles._normal(c) not in tout] == []
    lisible = f" {cle(tout)} {cle(fiche)} "
    for x in ref["entites"] + ref["associations"]:
        for a in x["attributs"]:
            assert any(cle(m) in lisible for m in (a["nom"], *a["synonymes"])), f"{x['nom']}.{a['nom']} ne vient de nulle part"
    for s in ref["semes"]:
        assert f"**{s['id']}**" in fiche, f"{s['id']} : l'utilisateur simulé n'a pas de réponse"
        if s["genre"] == "contradiction":
            assert len({f for c in s["citations"] for f, x in t.items() if controles._normal(c) in x}) == 2, "deux documents s'opposent"
    assert {f.parent.name for f in t} <= {"regles", "documents", "ecrans-cibles", "ecrans-legacy", "bases-legacy"}


@pytest.mark.parametrize("nom", NOMS)
def test_reference_convertible_et_mesuree_sans_faute(nom):
    ref = evaluer.reference(nom)
    x = produire(ref)
    assert controles.schema("mcd", x["mcd"]) == [] and controles.schema("dictionnaire", x["dictionnaire"]) == []
    assert mld.construire(x["dictionnaire"], x["regles"], x["mcd"], controles.ESSAI)["tables"]
    r = comparer(ref, *(x[k] for k in evaluer.PRODUITS))
    assert r["details"] == {} and r["mesures"].pop("questions_inutiles") == 0
    assert r["mesures"].pop("questions_posees") == len(ref["semes"]) and set(r["mesures"].values()) == {1.0}


def test_script_legacy_de_reference_accepte():
    f = evaluer.REFERENCES / "location-materiel/entrees/bases-legacy/ancienne-base.sql"
    assert len(legacy_sql.analyser(conversion.texte_brut(f), "postgresql").gardees) == 3


# --- appariement un pour un --------------------------------------------------------------------------------
def test_noms_comparables():
    assert cle("Date de début") == cle("date_debut") and cle("ADHÉRENTS") == cle("adhérent") and cle("Nom") != cle("Prénom")
    assert plat("L'Été_n°1") == "l ete n 1"


def test_appariement_un_pour_un_et_maximal():
    assert apparier(["a", "a"], ["a"], lambda g, d: int(g == d)) == {0: 0}, "un élément produit ne sert qu'une fois"
    liens = {("g1", "d1"), ("g1", "d2"), ("g2", "d1")}
    assert apparier(["g1", "g2"], ["d1", "d2"], lambda g, d: int((g, d) in liens)) == {0: 1, 1: 0}, "le premier venu ne prive pas l'autre"
    poids = {("g1", "d1"): 1, ("g2", "d1"): 2}
    assert apparier(["g1", "g2"], ["d1"], lambda g, d: poids.get((g, d), 0)) == {1: 0}, "un nom exact passe avant un synonyme"


# --- modèles faussés : la bonne mesure baisse, et elle seule --------------------------------------------------
def baisses(ref, juste, faux):
    a, b = mesures(ref, juste), mesures(ref, faux)
    return {k: b[k] for k in a if a[k] != b[k]}


def test_synonyme_reconnu_sans_perte(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    trouver(x, "entites", "VÉHICULE")["nom"] = "Voitures"
    assert baisses(ref, juste, x) == {}


def test_entite_en_double_compte_une_fois(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    x["mcd"]["entites"].append({**trouver(x, "entites", "VÉHICULE"), "id": "ENT-090", "nom": "VOITURE", "attributs": []})
    assert baisses(ref, juste, x) == {"entites_precision": 0.833}


def test_entite_oubliee(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    x["mcd"]["entites"].remove(trouver(x, "entites", "MÉCANICIEN"))
    x["mcd"]["associations"].remove(trouver(x, "associations", "RÉALISER"))
    assert baisses(ref, juste, x) == {"entites_rappel": 0.8, "associations_rappel": 0.75, "cardinalites_rappel": 0.75, "attributs_rappel": 0.889}


def test_attribut_mal_place_dit_ou(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    v, c = trouver(x, "entites", "VÉHICULE"), trouver(x, "entites", "CLIENT")
    c["attributs"].append(v["attributs"].pop())
    assert set(baisses(ref, juste, x)) == {"attributs_precision", "attributs_rappel"}
    assert comparer(ref, *(x[k] for k in evaluer.PRODUITS))["details"]["attributs_manquants"] == ["VÉHICULE.modèle (placé dans CLIENT)"]


@pytest.mark.parametrize("change", [{"min": 0}, {"max": "1"}])
def test_cardinalite_fausse_patte_par_patte(garage, change):
    ref, juste = garage
    x = copy.deepcopy(juste)
    trouver(x, "associations", "RÉALISER")["pattes"][1].update(change)
    assert baisses(ref, juste, x) == {"cardinalites_exactes": 0.875, "cardinalites_rappel": 0.875}


def test_cardinalites_inversees(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    a, b = trouver(x, "associations", "POSSÉDER")["pattes"]
    a["entite"], b["entite"] = b["entite"], a["entite"]
    assert baisses(ref, juste, x) == {"cardinalites_exactes": 0.75, "cardinalites_rappel": 0.75}


def test_association_entre_d_autres_entites_n_est_pas_la_meme(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    trouver(x, "associations", "POSSÉDER")["pattes"][0]["entite"] = trouver(x, "entites", "PIÈCE")["id"]
    assert baisses(ref, juste, x) == {"associations_precision": 0.75, "associations_rappel": 0.75, "cardinalites_rappel": 0.75}


def test_identifiant_faux(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    trouver(x, "entites", "VÉHICULE")["identifiant"] = {"nature": "technique", "attributs": []}
    assert baisses(ref, juste, x) == {"identifiants_exacts": 0.8}


def test_rattachement_faux():
    ref = evaluer.reference("festival")
    juste = produire(ref)
    x = copy.deepcopy(juste)
    trouver(x, "entites", "CRÉNEAU")["identifiant"]["relatif_a"] = [trouver(x, "entites", "BÉNÉVOLE")["id"]]
    assert baisses(ref, juste, x) == {"identifiants_exacts": 0.667}


def test_lien_vers_soi_meme_inverse_se_voit_par_les_roles():
    ref = evaluer.reference("festival")
    juste = produire(ref)
    x = copy.deepcopy(juste)
    a, b = trouver(x, "associations", "PARRAINER")["pattes"]
    a["role"], b["role"] = b["role"], a["role"]
    assert set(baisses(ref, juste, x)) == {"cardinalites_exactes", "cardinalites_rappel"}
    a["role"], b["role"] = "x", "y"
    r = comparer(ref, *(x[k] for k in evaluer.PRODUITS))
    assert "rôles non reconnus" in r["details"]["rapprochements_incertains"][0], "rapprochées au mieux, mais annoncées"


def test_deux_associations_entre_les_memes_entites():
    ref = evaluer.reference("location-materiel")
    juste = produire(ref)
    x = copy.deepcopy(juste)
    trouver(x, "associations", "LIVRER À")["nom"], trouver(x, "associations", "FACTURER À")["nom"] = "ENVOYER", "RÉGLER"
    assert baisses(ref, juste, x) == {}, "les rôles suffisent"
    x["mcd"]["associations"].remove(trouver(x, "associations", "RÉGLER"))
    assert set(baisses(ref, juste, x)) == {"associations_rappel", "cardinalites_rappel"}, "comparer les nombres de liens ne suffirait pas"


def test_association_a_trois(garage):
    ref, _ = garage
    ref = copy.deepcopy(ref)
    ref["associations"].append({"nom": "ASSIGNER", "synonymes": [], "attributs": [], "pattes": [
        {"entite": e, "min": 0, "max": "n"} for e in ("MÉCANICIEN", "INTERVENTION", "PIÈCE")]})
    juste = produire(ref)
    x = copy.deepcopy(juste)
    trouver(x, "associations", "ASSIGNER")["pattes"].pop()
    assert "associations_rappel" in baisses(ref, juste, x)


@pytest.mark.parametrize("casse", [lambda c: c.update(min=0), lambda c: c.update(max=10), lambda c: c.update(attribut="ATT-001"),
                                   lambda c: c.update(type="unique", attributs=[c["attribut"]])])
def test_regle_citee_mais_contrainte_fausse(garage, casse):
    ref, juste = garage
    x = copy.deepcopy(juste)
    casse(next(c for c in x["mcd"]["contraintes"] if c.get("min") == 1))
    assert baisses(ref, juste, x) == {"regles_couvertes": 0.8}


def test_regle_oubliee_et_ecritures_equivalentes(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    c = next(c for c in x["mcd"]["contraintes"] if c.get("min") == 1)
    next(a for a in x["dictionnaire"]["donnees"] if a["id"] == c["attribut"])["type"] = "entier"
    c.update(min=0, min_exclu=True)
    assert baisses(ref, juste, x) == {}, "pour un entier, « plus de 0 » vaut « au moins 1 »"
    x["regles"]["regles"].pop(0)
    assert baisses(ref, juste, x) == {"regles_couvertes": 0.8}


def test_comparaison_ecrite_dans_l_autre_sens():
    ref = evaluer.reference("location-materiel")
    juste = produire(ref)
    x = copy.deepcopy(juste)
    c = next(c for c in x["mcd"]["contraintes"] if c["type"] == "comparaison")
    c.update(gauche=c["droite"], droite=c["gauche"], operateur="<=")
    assert baisses(ref, juste, x) == {}
    c["operateur"] = ">="
    assert set(baisses(ref, juste, x)) == {"regles_couvertes"}


def test_contradiction_posee_comme_une_simple_question(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    next(q for q in x["questions"]["questions"] if q["sujet"] == "contradiction")["sujet"] = "cardinalite"
    assert baisses(ref, juste, x) == {"contradictions_devenus_question": 0.0}
    assert "sous un autre sujet" in comparer(ref, *(x[k] for k in evaluer.PRODUITS))["details"]["semes_sans_question"][0]


def test_manque_non_demande(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)
    x["questions"]["questions"].pop(0)
    assert baisses(ref, juste, x) == {"manques_devenus_question": 0.667, "questions_posees": 3}


def test_questions_inutiles_et_a_relire(garage):
    ref, juste = garage
    x = copy.deepcopy(juste)

    def q(i, sujet, texte):
        return {"id": f"Q-{i:03}", "serie": "metier", "sujet": sujet, "question": texte, "bloquante": False, "statut": "ouverte"}
    x["questions"]["questions"] += [q(50, "cardinalite", "Un véhicule peut-il avoir plusieurs propriétaires ?"), q(51, "droits", "Qui voit quoi ?"),
                                    q(52, "autre", "Quelle couleur pour le logo ?"), {**juste["questions"]["questions"][1], "id": "Q-053"}]
    r = comparer(ref, *(x[k] for k in evaluer.PRODUITS))
    assert r["mesures"]["questions_inutiles"] == 2
    assert [d.split(" ")[0] for d in r["details"]["questions_inutiles"]] == ["Q-050", "Q-053"]
    assert len(r["details"]["questions_a_relire"]) == 1 and "logo" in r["details"]["questions_a_relire"][0], "un sujet obligatoire n'est pas inutile"


def test_modele_vide(garage):
    ref, _ = garage
    m = comparer(ref, {"entites": [], "associations": [], "contraintes": []}, {"donnees": []}, {"regles": []}, {"questions": []})["mesures"]
    assert m["entites_rappel"] == 0 and m["entites_precision"] is None and m["regles_couvertes"] == 0


# --- outil ------------------------------------------------------------------------------------------------------
def test_resume_montre_l_ecart_entre_essais():
    r = resumer([{"mesures": {"a": v, "b": None}} for v in (1.0, 0.5, 0.6)])
    assert r["a"] == {"moyenne": 0.7, "min": 0.5, "max": 1.0, "essais": 3} and r["b"]["moyenne"] is None


@pytest.fixture
def leger(monkeypatch):
    """Sans les pilotes ni les fichiers d'un harness : la copie complète est lente."""
    monkeypatch.setattr(evaluer, "APPLICATION", ("bootstrap.py", "CLAUDE.md"))


def test_preparer_cache_les_reponses(tmp_path, leger):
    essais = evaluer.preparer("garage", tmp_path / "g")
    assert [d.name for d in essais] == ["essai-1", "essai-2", "essai-3"]
    for d in essais:
        fichiers = {f.relative_to(d).as_posix() for f in d.rglob("*") if f.is_file()}
        assert "projets/garage/entrees/regles/reglement.md" in fichiers and "bootstrap.py" in fichiers
        assert not any(Path(f).name in ("attendu.json", "fiche.md") or f.startswith("tests/") for f in fichiers)
    with pytest.raises(evaluer.Refus, match="n'est pas vide"):
        evaluer.preparer("garage", tmp_path / "g")
    with pytest.raises(evaluer.Refus, match="hors de l'application"):
        evaluer.preparer("garage", evaluer.RACINE / "projets" / "x")


def test_l_application_copiee_ne_contient_aucune_reponse():
    assert not {"tests", "projets", "."} & set(evaluer.APPLICATION)
    for x in evaluer.APPLICATION:
        d = evaluer.RACINE / x
        assert not any(f.name in ("attendu.json", "fiche.md") for f in (d.rglob("*") if d.is_dir() else []))


def test_mesurer_trois_essais(tmp_path, leger, garage, capsys):
    ref, juste = garage
    essais = evaluer.preparer("garage", tmp_path / "g")
    assert evaluer.main(["mesurer", "garage", str(tmp_path / "g")]) == 1, "rien de produit, rien de mesuré"
    faux = copy.deepcopy(juste)
    trouver(faux, "entites", "VÉHICULE")["identifiant"] = {"nature": "technique", "attributs": []}
    for d, x in zip(essais, (juste, faux)):
        for k in evaluer.PRODUITS:
            (d / "projets/garage/modele" / f"{k}.json").write_text(json.dumps(x[k], ensure_ascii=False), encoding="utf-8")
    r = evaluer.mesurer("garage", tmp_path / "g")
    assert list(r["essais"]) == ["essai-1", "essai-2"] and "inachevé" in r["non_mesures"]["essai-3"]
    assert r["resume"]["identifiants_exacts"] == {"moyenne": 0.9, "min": 0.8, "max": 1.0, "essais": 2}
    capsys.readouterr()
    assert evaluer.main(["mesurer", "garage", str(tmp_path / "g")]) == 0
    vu = capsys.readouterr().out
    assert "| identifiants exacts | 0.9 | 0.8 | 1 |" in vu and "Moins de trois essais" in vu and "essai-3" in vu


def test_erreurs_claires(tmp_path, capsys):
    assert evaluer.main(["preparer", "inconnu", str(tmp_path)]) == 1 and "garage" in capsys.readouterr().err
    assert evaluer.main(["mesurer", "garage", str(tmp_path)]) == 1 and "aucun essai" in capsys.readouterr().err


def test_mode_d_emploi_dit_que_rien_n_est_mesure():
    texte = (evaluer.ICI / "README.md").read_text(encoding="utf-8")
    assert "n'est pas encore mesurée" in texte and all(f"`{n}`" in texte for n in NOMS)


def test_une_session_neuve_s_ouvre_quand_l_outil_la_propose(tmp_path, monkeypatch):
    """Sans IA : le moteur rend une pause, l'outil propose `/clear` au deuxième échange ; l'utilisateur simulé n'est pas appelé, la session repart de rien."""
    appels, dits = [], iter(["Quel est le but ?", "15 réponses sont enregistrées. Tapez `/clear`, puis `/modeliser garage`.", "Et la suite ?", "À valider."])

    def claude(args, message, dossier, delai):
        if "--system-prompt" in args:
            appels.append(("utilisateur", message))
            return {"result": "ok", "total_cost_usd": 0.01}
        appels.append((args[args.index("--resume") + 1] if "--resume" in args else None, message))
        return {"session_id": f"s{len(appels)}", "result": next(dits), "total_cost_usd": 1, "subtype": "success"}
    monkeypatch.setattr(jouer, "claude", claude)
    monkeypatch.setattr(jouer, "pauses", lambda d, n: int(len(appels) >= 3))
    monkeypatch.setattr(jouer, "etape", lambda d, n: {"etape": "valider-mcd", "type": "utilisateur" if len(appels) == 6 else "skill"})
    m = jouer.jouer("garage", tmp_path, "", 15, 10, None)
    assert [a[0] for a in appels] == [None, "utilisateur", "s1", None, "utilisateur", "s4"], appels
    assert appels[3] == (None, "/modeliser garage") and (m["sessions"], m["pauses"], m["cout_usd"], m["fin"]) == (2, 1, 4, "valider-mcd")
    assert not jouer.session_neuve("inutile de taper /clear", 1, 1) and not jouer.session_neuve("Une question ?", 2, 1)
    assert jouer.session_neuve("Ouvrez une nouvelle session.", 2, 1)
    assert "## 3. Session neuve" in (tmp_path / "echanges.md").read_text(encoding="utf-8")
