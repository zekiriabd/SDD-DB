"""Contrat des traducteurs NoSQL, prouvé de bout en bout avec un module factice : fichiers, empreinte, essai, verdict."""
import json
import sys
from types import SimpleNamespace

import pytest

from moteur import approuver as validation, commun, dialectes, dialectes_documents, dossier, generation, projet as pilote
from moteur.dialectes_documents import base
from test_dossier import lancer
from test_parcours import DECISIONS, EXEMPLES, METIER, TECHNIQUE, approuver, ecrire, etape, p  # noqa: F401
from test_parcours_nosql import CHOIX, LECTURE, genere, nosql, type_base

GARANTIES = {"obligation": "base", "type": "base", "unique": "base", "valeurs": "base", "transaction": "sous_condition"}
NOMS = {"mongodb": "schema.mongodb.js", "dynamodb": "schema.dynamodb/livre.json", "firestore": "firestore.rules"}


def tous(**issues):
    """Chaque cas conforme ; `issues` en change un, par son attente."""
    return {c["id"]: issues.get(c["attendu"], ("accepte" if c["attendu"] == "accepte" else "refuse", "")) for c in EXEMPLES["cas"]}


def factice(nom="mongodb", essai=None, **k):
    def essayer(fichiers, mpd, exemples):
        assert list(fichiers) == [NOMS[nom]] and exemples["cas"] == EXEMPLES["cas"] and "preparation" in exemples and mpd["type"] == "documents"
        if isinstance(essai, Exception):
            raise essai
        return essai or base.Essai(cas=tous(), support="base" if nom == "mongodb" else "emulateur")
    return SimpleNamespace(**{
        "GARANTIES": GARANTIES, "fichiers": lambda mpd: {NOMS[nom]: "".join(f"// {c['nom']}\n" for c in mpd["collections"])},
        "non_traduits": lambda mpd: ["durée de vie des données : non générée"], "disponible": lambda: (True, ""), "essayer": essayer, **k})


@pytest.fixture
def poser(monkeypatch):
    def f(nom="mongodb", essai=None, **k):
        module = factice(nom, essai, **k)
        monkeypatch.setattr(dialectes_documents, "charger", lambda n: module if n == nom else None)
        return module
    return f


def test_teste_de_bout_en_bout(p, poser, capsys, monkeypatch):  # noqa: F811
    poser()
    r = genere(p)
    n = len(EXEMPLES["cas"])
    assert (r["verdict"], r["problemes"], r["fichiers"], r["support"]) == ("teste", [], ["schema.mongodb.js"], "base")
    assert r["cas_joues"] == n and r["cas"]["accepte"] + r["cas"]["refuse"] == n
    mpd = commun.charger(p, "mpd-documents")
    assert mpd["garanties"]["obligation"] == "base" and mpd["garanties"]["reference"] == "application" and mpd["garanties"]["transaction"] == "sous_condition"
    assert not any("Aucun traducteur" in a for a in mpd["avertissements"])
    assert r["a_programmer"] == len(mpd["hors_base"]) + 1
    assert (p / "sortie" / "schema.mongodb.js").read_bytes() == b"// auteur\n// livre\n"
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    for attendu in ("testé sur une base jetable", "`schema.mongodb.js`", "durée de vie des données", "refusé par la base, pour la raison attendue"):
        assert attendu in rapport, attendu
    assert "| garanti par la base |" in rapport and "non essayé" not in rapport
    e = pilote.statut(p)
    assert e["etape"] == "valider-mpd" and "testé sur une base jetable" in e["message"]
    validation.presenter(p, "mpd")
    texte = capsys.readouterr().out
    assert "schema.mongodb.js" in texte and "Ce que ces fichiers ne posent pas" in texte


def test_sans_essai_une_garantie_vient_de_la_documentation(p, poser):  # noqa: F811
    poser(disponible=lambda: (False, "image absente"), GARANTIES={**GARANTIES, "intervalle": "base"}), genere(p)
    for texte in ((p / "sortie" / "rapport.md").read_text(encoding="utf-8"), dossier.texte(p, None)):
        assert "garanti par la base ; d'après la documentation, non essayé" in texte and "garanti par la base |" not in texte


def test_le_dossier_cite_les_fichiers_et_leurs_limites(p, poser):  # noqa: F811
    poser(), genere(p)
    texte = dossier.texte(p, None)
    assert "### Fichiers de la base" in texte and "- `schema.mongodb.js`" in texte and "- durée de vie des données : non générée" in texte


def test_un_plan_d_avant_le_traducteur_se_regenere(p, poser, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dialectes_documents, "charger", lambda nom: None)
    r = genere(p)
    approuver(p)
    assert etape(p) == "fin" and generation.generation_documents.depasse(r) is None
    poser()
    dit = generation.generation_documents.depasse(r)
    assert "sait maintenant écrire les fichiers MongoDB" in dit and "Le modèle ne change pas" in dit
    assert generation.resultat(p) is None and etape(p) == "generer" and generation.pourquoi_regenerer(p) == dit
    r = generation.generer(p)
    assert r["verdict"] == "teste" and generation.generation_documents.depasse(r) is None and etape(p) == "valider-mpd"
    assert generation.pourquoi_regenerer(p) is None


def test_l_approbation_couvre_chaque_fichier(p, poser):  # noqa: F811
    poser(), genere(p), approuver(p)
    assert "mpd" not in commun.a_approuver(p)
    f = p / "sortie" / "schema.mongodb.js"
    f.write_text("// autre\n", encoding="utf-8")
    assert "mpd" in commun.a_approuver(p)


@pytest.mark.parametrize("k, raison", [
    ({"disponible": lambda: (False, "image mongo:8.0 absente")}, "image mongo:8.0 absente"),
    ({"essai": base.BaseIndisponible("pilote pymongo absent")}, "pilote pymongo absent"),
    ({"essai": base.Essai(cas={c["id"]: ("non_joue", "pas encore traduit") for c in EXEMPLES["cas"]})}, "aucun cas n'a été joué")])
def test_non_teste_livre_quand_meme_les_fichiers(p, poser, k, raison):  # noqa: F811
    poser(**k)
    r = genere(p)
    assert r["verdict"] == "non_teste" and raison in r["raison"] and r["fichiers"] == ["schema.mongodb.js"] and r["problemes"] == []
    assert (p / "sortie" / "schema.mongodb.js").is_file() and "NON TESTÉ" in pilote.statut(p)["message"]


UN = EXEMPLES["cas"][0]["id"]


@pytest.mark.parametrize("essai, dit", [
    (base.Essai(["index uq_livre_isbn absent"], tous()), "index uq_livre_isbn absent"),
    (base.Essai(cas={k: v for k, v in tous().items() if k != UN}), f"{UN} : cas passé sous silence"),
    (base.Essai(cas={**tous(), UN: ("echec", "la base accepte")}), f"{UN} : la base accepte"),
    (base.Essai(cas={**tous(), UN: ("non_joue", "")}), "sans dire pourquoi"),
    (base.Essai(cas={**tous(), "CAS-999": ("accepte", "")}), "un cas qui n'existe pas"),
    (base.Essai(cas=tous(accepte=("application", ""))), "alors que le cas attend « accepte »"),
    (base.Essai(cas=tous(refuse=("accepte", ""))), "alors que le cas attend « refuse »"),
    (RuntimeError("connexion perdue"), "essai interrompu : RuntimeError connexion perdue")])
def test_echec(p, poser, essai, dit):  # noqa: F811
    poser(essai=essai)
    r = genere(p)
    assert r["verdict"] == "echec" and any(dit in x for x in r["problemes"]), r["problemes"]
    assert "EN ÉCHEC" in pilote.statut(p)["message"]


def _change(mpd):
    mpd["collections"].pop()
    return {"schema.mongodb.js": ""}


@pytest.mark.parametrize("k, dit", [
    ({"fichiers": lambda mpd, n=iter(range(9)): {"schema.mongodb.js": str(next(n))}}, "le rendu change d'une fois à l'autre"),
    ({"fichiers": _change}, "il modifie le plan"),
    ({"fichiers": lambda mpd: {}}, "aucun fichier rendu"),
    ({"fichiers": lambda mpd: {"../schema.mongodb.js": ""}}, "refusé"),
    ({"fichiers": lambda mpd: {"rapport.md": ""}}, "refusé"),
    ({"non_traduits": lambda mpd: ["uq_livre_isbn : non posé"]}, "uq_livre_isbn : dite garantie par la base, et non traduite")])
def test_traducteur_hors_contrat(p, poser, k, dit):  # noqa: F811
    poser(**k)
    r = genere(p)
    assert r["verdict"] == "echec" and any(dit in x for x in r["problemes"]), r["problemes"]
    assert r["fichiers"] == [] and not list((p / "sortie").glob("*.mongodb.js"))


@pytest.mark.parametrize("k, dit", [
    ({"GARANTIES": {"unik": "base"}}, "garantie « unik » inconnue"), ({"GARANTIES": None}, "table GARANTIES absente"),
    ({"GARANTIES": {**GARANTIES, "transaction": "base"}}, "valeur inconnue"), ({"essayer": None}, r"essayer\(\) manque")])
def test_traducteur_incomplet(p, poser, k, dit):  # noqa: F811
    poser(**k)
    with pytest.raises(commun.ErreurProjet, match=dit):
        genere(p)


def test_une_valeur_que_la_base_ne_garde_pas(p, poser):  # noqa: F811
    def refuser(mpd):
        raise ValueError("prix : pas de décimal exact ; choisis un entier de centimes")
    poser(fichiers=refuser)
    r = genere(p)
    assert r["verdict"] == "echec" and r["problemes"] == ["MongoDB : prix : pas de décimal exact ; choisis un entier de centimes"]


def dynamo(p):  # noqa: F811
    nosql(p, "cle_valeur", {**CHOIX, "moteur": {"nom": "dynamodb", "saisi": None, "version": None}})
    etape(p), approuver(p), etape(p), approuver(p)
    return generation.generer(p)


def test_un_emulateur_n_est_pas_la_base(p, poser):  # noqa: F811
    poser("dynamodb", base.Essai(cas=tous(refuse=("application", "")), non_verifies=["débit : ignoré par l'émulateur"], support="emulateur"))
    r = dynamo(p)
    assert r["verdict"] == "teste" and r["cas"]["application"] and (p / "sortie" / "schema.dynamodb" / "livre.json").is_file()
    message = pilote.statut(p)["message"]
    rapport, texte_dossier = (p / "sortie" / "rapport.md").read_text(encoding="utf-8"), dossier.texte(p, None)
    for texte in (message, rapport, texte_dossier):
        assert "émulateur officiel de DynamoDB" in texte and "base jetable" not in texte
    assert "débit : ignoré par l'émulateur" in rapport
    assert "garanti par la base ; essayé sur l'émulateur officiel, pas sur le service" in rapport and "| garanti par la base |" not in rapport
    poser("dynamodb", base.Essai(cas=tous()))
    assert any("doit être dit comme tel" in x for x in generation.generer(p)["problemes"])


def test_changer_de_base_efface_les_fichiers_d_avant(p, poser, monkeypatch, capsys):  # noqa: F811
    poser("dynamodb"), dynamo(p)
    _, r = lancer(p, monkeypatch, capsys, "type-base", "livres", "nosql", "document")
    assert r["seront_supprimes"] == ["sortie/schema.dynamodb/livre.json"]
    ecrire(p, "decisions", CHOIX), poser()
    assert generation.generer(p)["fichiers"] == ["schema.mongodb.js"] and not (p / "sortie" / "schema.dynamodb").exists()
    type_base(p, "relationnelle"), ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    ecrire(p, "decisions", {**DECISIONS, "exports": [], "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}})
    generation.generer(p)
    assert not (p / "sortie" / "schema.mongodb.js").exists()


def test_sans_module_rien_ne_change(p, sans_traducteur):  # noqa: F811
    r = genere(p)
    assert r["raison"] == "aucun traducteur pour MongoDB, le plan des documents est livré seul" and r["fichiers"] == [] and "support" not in r


def test_deposer_un_fichier_suffit(tmp_path, monkeypatch):
    """Trois traducteurs s'écrivent en parallèle : aucun ne modifie un fichier commun."""
    (tmp_path / "mongodb.py").write_text('GARANTIES = {"unique": "base"}\n', encoding="utf-8")
    monkeypatch.setattr(dialectes_documents, "__path__", [str(tmp_path)])
    for x in dialectes_documents.CONNUS:        # un autre test a pu en importer ; monkeypatch les remet
        monkeypatch.delitem(sys.modules, f"moteur.dialectes_documents.{x}", raising=False)
        monkeypatch.delattr(dialectes_documents, x, raising=False)
    try:
        assert dialectes.garanties("mongodb") == {"unique": "base"}
        assert [dialectes_documents.charger(x) for x in ("dynamodb", "base", "autre", None)] == [None] * 4 and dialectes.garanties("dynamodb") is None
    finally:
        sys.modules.pop("moteur.dialectes_documents.mongodb", None)
        vars(dialectes_documents).pop("mongodb", None)


@pytest.mark.parametrize("nom", dialectes_documents.CONNUS)
def test_un_traducteur_livre_suit_le_contrat(nom):
    if (module := dialectes_documents.charger(nom)) is None:
        pytest.skip(f"traducteur {nom} pas encore écrit")
    assert base.defauts(nom, module) == []


def test_noms_de_fichiers():
    bons = {"mongodb": ["schema.mongodb.js", "tests-generes.mongodb.js"], "dynamodb": ["schema.dynamodb/ligne_commande.json", "lectures.dynamodb.json"],
            "firestore": ["firestore.rules", "firestore.indexes.json"]}
    for nom, noms in bons.items():
        assert base.mal_nommes(nom, noms) == []
    for f in ("schema.dynamodb/../x.json", "schema.dynamodb/a/b.json", "/schema.dynamodb/x.json", "C:/x.json", "schema.dynamodb\\x.json", "schema.dynamodb/CON.json"):
        assert len(base.mal_nommes("dynamodb", [f])) == 1, f
    assert base.mal_nommes("dynamodb", ["schema.dynamodb/A.json", "schema.dynamodb/a.json"])


def test_les_garanties_du_contrat_sont_celles_du_schema():
    schema = json.loads((commun.SCHEMAS / "mpd-documents.schema.json").read_text(encoding="utf-8"))
    assert {k for k in schema["properties"]["garanties"]["properties"]} == {"moteur", "transaction", *base.GENERALES}
    assert {x["properties"]["type"]["const"] for x in schema["$defs"]["regle"]["oneOf"]} == set(base.REGLES)
