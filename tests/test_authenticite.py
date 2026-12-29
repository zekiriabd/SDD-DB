"""Lot 0.3 : une validation écrite hors de approuver.py se voit."""
import json
import shutil

import pytest

from moteur import approuver as validation, authenticite, projet as pilote, versions
from moteur.commun import empreintes
from test_parcours import p, poser_mcd  # noqa: F401
from test_versions import Terminal, adopter, longueur, pret, valider  # noqa: F401


def lancer(capsys, action="statut"):
    capsys.readouterr()
    code = pilote.main([action, "livres"])
    s = capsys.readouterr()
    return code, json.loads(s.out if code == 0 else s.err)


def forger(p, signature=None):  # noqa: F811
    """Ce qu'un script ferait : une version bien chaînée et bien scellée, puis l'approbation qui la cite."""
    avant, vues = versions.toutes(p), empreintes(p)
    n = len(avant) + 1
    v = versions.sceller({"version": n, "date": "2026-12-29T10:00:00", "auteur": "faux", "fichiers": {},
                          "elements": {k: {"sha256": s, "contenu": None} for k, s in vues.items()}}, avant)
    (p / "versions").mkdir(exist_ok=True)
    versions.deposer(p / "versions" / f"{n:04}.json", v | ({"signature": signature} if signature else {}))
    versions.deposer(p / "modele" / "approbations.json", {k: {"sha256": s, "version": n, "date": "x", "auteur": "faux"} for k, s in vues.items()})


def test_une_vraie_validation_passe(p, valider, capsys):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    assert authenticite.verifier(p) == ([], [])
    assert lancer(capsys)[0] == 0


@pytest.mark.parametrize("signature, attendu", [
    (None, "n'est pas signée"), ("copiee", "fausse signature")])
def test_validation_forgee_refusee(p, valider, monkeypatch, capsys, signature, attendu):  # noqa: F811
    pret(p), valider(), longueur(p, 80)
    if signature:
        signature = json.loads((p / "versions" / "0001.json").read_text(encoding="utf-8"))["signature"]
    forger(p, signature)
    assert len(versions.toutes(p)) == 2, "l'enchaînement seul ne la voit pas"
    code, r = lancer(capsys)
    assert code == 1 and attendu in r["erreur"] and "approuver.py" in r["erreur"]
    monkeypatch.setattr("sys.stdin", Terminal("oui\n")), monkeypatch.setattr("sys.stdout", Terminal())
    assert validation.main(["livres"]) == 1 and len(versions.toutes(p)) == 2, "et rien ne se valide par-dessus"


def test_approbation_sans_version_refusee(p, valider, capsys):  # noqa: F811
    pret(p), valider(), longueur(p, 80)
    versions.deposer(p / "modele" / "approbations.json", {k: {"sha256": s} for k, s in empreintes(p).items()})
    code, r = lancer(capsys)
    assert code == 1 and "ne cite aucune version" in r["erreur"]


def test_premiere_validation_forgee_refusee(p, monkeypatch, capsys):  # noqa: F811
    """Aucune version signée ne la précède : elle est fausse quand même."""
    pret(p), forger(p)
    code, r = lancer(capsys)
    assert code == 1 and "version 1 n'est pas signée" in r["erreur"] and "approuver.py livres --adopter" in r["erreur"]


@pytest.mark.parametrize("version, attendu", [(None, "version 1 absente"), ({}, "version 1 illisible"), ([], "version 1 illisible")])
def test_approbation_qui_cite_une_version_inventee_refusee(p, capsys, version, attendu):  # noqa: F811
    pret(p), forger(p)
    f = p / "versions" / "0001.json"
    f.unlink() if version is None else f.write_text(json.dumps(version), encoding="utf-8")
    code, r = lancer(capsys)
    assert code == 1 and attendu in r["erreur"]


def test_approbation_d_un_element_absent_de_sa_version_refusee(p, valider, capsys):  # noqa: F811
    pret(p), valider(), poser_mcd(p)
    fiche = json.loads((p / "modele" / "approbations.json").read_text(encoding="utf-8"))
    versions.deposer(p / "modele" / "approbations.json", fiche | {"mcd": {"sha256": empreintes(p)["mcd"], "version": 1, "date": "x", "auteur": "faux"}})
    code, r = lancer(capsys)
    assert code == 1 and "l'approbation de mcd ne correspond pas à la version 1" in r["erreur"]


def poste_invente(p, valider):  # noqa: F811
    pret(p), valider(), longueur(p, 80)
    forger(p, {"poste": "000000000000", "valeur": "x"})


def test_poste_inconnu_bloque_jusqu_a_sa_declaration(p, valider, monkeypatch, capsys):  # noqa: F811
    poste_invente(p, valider)
    code, r = lancer(capsys)
    assert code == 1 and "poste inconnu, 000000000000" in r["erreur"]
    monkeypatch.setattr("sys.stdin", Terminal("oui\n")), monkeypatch.setattr("sys.stdout", Terminal())
    assert validation.main(["livres"]) == 1 and len(versions.toutes(p)) == 2
    assert adopter(p, monkeypatch) == 0
    longueur(p, 90), forger(p, {"poste": "000000000000", "valeur": "y"})
    faux, dits = authenticite.verifier(p)
    assert not faux and "autre poste" in dits[0] and "2, 3" in dits[0], "poste déclaré : ses versions passent, et cela se dit"
    longueur(p, 95), forger(p, {"poste": "111111111111", "valeur": "y"})
    assert "111111111111" in authenticite.verifier(p)[0][0], "un seul poste a été déclaré"


def contenu(dossier):
    return {f.relative_to(dossier): f.read_bytes() for f in dossier.rglob("*") if f.is_file()}


def anciennes(p, valider):  # noqa: F811
    """Un projet comme gestion-stock : versions chaînées, d'avant la signature."""
    pret(p), valider(), poser_mcd(p), valider()
    for f in (p / "versions").glob("*.json"):
        v = json.loads(f.read_text(encoding="utf-8"))
        del v["signature"]
        versions.deposer(f, v)
    shutil.rmtree(authenticite.CLE.parent / "projets")


def test_ancien_projet_adopte_sans_etre_modifie(p, valider, monkeypatch, capsys):  # noqa: F811
    anciennes(p, valider)
    avant = contenu(p)
    code, r = lancer(capsys)
    assert code == 1 and "python .sddm/moteur/approuver.py livres --adopter" in r["erreur"]
    assert adopter(p, monkeypatch, "oui") == 1 and authenticite.verifier(p)[0], "seul le mot demandé adopte"
    assert adopter(p, monkeypatch) == 0 and contenu(p) == avant
    faux, dits = authenticite.verifier(p)
    assert not faux and "adoptées par l'utilisateur : versions 1, 2" in dits[0]
    longueur(p, 80), forger(p)
    assert "version 3 n'est pas signée" in authenticite.verifier(p)[0][0], "l'adoption ne vaut pas pour la suite"


def test_adopter_exige_un_terminal(p, valider, monkeypatch):  # noqa: F811
    anciennes(p, valider)
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("adopter\n"))
    assert validation.main(["livres", "--adopter"]) == 2 and authenticite.verifier(p)[0]


def test_registre_retouche_ignore(p, valider, monkeypatch):  # noqa: F811
    """Ajouter une version au registre sans la clé ne la rend pas vraie."""
    pret(p), valider(), longueur(p, 80), forger(p)
    f = authenticite._fichier(p)
    r = json.loads(f.read_text(encoding="utf-8"))
    r["connues"].append(json.loads((p / "versions" / "0002.json").read_text(encoding="utf-8"))["sceau"])
    f.write_text(json.dumps(r), encoding="utf-8")
    assert "version 2 n'est pas signée" in authenticite.verifier(p)[0][0]


def test_dossier_renomme_ou_copie_reste_valide(p, valider, monkeypatch):  # noqa: F811
    anciennes(p, valider), adopter(p, monkeypatch), longueur(p, 80), valider()
    copie = p.parent / "livres-v2"
    shutil.copytree(p, copie)
    faux, dits = authenticite.verifier(copie)
    assert not faux and "copie ou le nouveau nom" in dits[0]
    p.rename(p.parent / "bibliotheque")
    assert authenticite.verifier(p.parent / "bibliotheque")[0] == []


def test_validations_d_un_autre_projet_refusees(p, valider):  # noqa: F811
    """Deux projets validés ici : l'historique de l'un, posé dans l'autre, ne passe pas."""
    pret(p), valider()
    autre = p.parent / "autre"
    shutil.copytree(p, autre)
    authenticite.inscrire(autre)
    longueur(p, 80), valider()
    for f in ("versions/0002.json", "modele/approbations.json", "modele/dictionnaire.json"):
        shutil.copy(p / f, autre / f)
    assert len(versions.toutes(autre)) == 2, "l'enchaînement seul ne le voit pas"
    assert "validée dans un autre dossier" in authenticite.verifier(autre)[0][0] and authenticite.verifier(p) == ([], [])


def test_signature_d_avant_le_registre(p, valider):  # noqa: F811
    """Elle contenait le nom du dossier : elle reste bonne sans rien demander, sauf après un renommage."""
    pret(p), valider()
    f = p / "versions" / "0001.json"
    v = json.loads(f.read_text(encoding="utf-8"))
    v["signature"]["valeur"] = authenticite._hmac(authenticite._cle(), p.name, v["sceau"])
    versions.deposer(f, v), shutil.rmtree(authenticite.CLE.parent / "projets")
    assert authenticite.verifier(p) == ([], [])
    p.rename(p.parent / "autre-nom")
    assert "changement de nom" in authenticite.verifier(p.parent / "autre-nom")[0][0]


def test_coupure_entre_registre_et_version(p, valider, monkeypatch):  # noqa: F811
    pret(p)
    vrai = versions.deposer

    def coupure(f, x):
        if f.name == "0001.json":
            raise KeyboardInterrupt
        vrai(f, x)
    with monkeypatch.context() as m:
        m.setattr(versions, "deposer", coupure)
        with pytest.raises(KeyboardInterrupt):
            valider()
    assert authenticite.verifier(p) == ([], []) and valider() == 0 and authenticite.verifier(p) == ([], [])


@pytest.mark.parametrize("action", ["statut", "controler", "generer", "migration", "enregistrer", "sceller", "dossier", "questionnaire"])
def test_aucune_action_ne_part_d_une_validation_fausse(p, valider, monkeypatch, capsys, action):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    pret(p), forger(p)
    (p / "modele" / "lot.json").write_text('{"questions": {"questions": []}}', encoding="utf-8")
    avant = contenu(p)
    code, r = lancer(capsys, action)
    assert code == 1 and "non reconnues" in r["erreur"] and contenu(p) == avant
    assert lancer(capsys, "versions")[0] == 0, "l'historique se relit avant de l'adopter"


def test_creer_refuse_sur_une_base_reprise(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    ventes = p.parent / "ventes"
    (ventes / ".sys").mkdir(parents=True)
    assert pilote.main(["creer", "ventes"]) == 1 and "base reprise" in capsys.readouterr().err
    assert [x.name for x in ventes.iterdir()] == [".sys"]


def test_projet_sans_validation(p):  # noqa: F811
    pret(p)
    assert authenticite.verifier(p) == ([], [])


def test_base_reprise_tenue_a_part(p, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    (p.parent / "ventes" / ".sys").mkdir(parents=True)
    assert pilote.main(["statut"]) == 0
    assert json.loads(capsys.readouterr().out) == {"projets": ["livres"], "bases_reprises": ["ventes"]}
    assert pilote.main(["statut", "ventes"]) == 1 and "reverse_base.py" in capsys.readouterr().err
