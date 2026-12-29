"""F-04 : chaque validation est archivée ; les versions se listent, se comparent et se restaurent."""
import copy
import io
import json

import pytest

from moteur import approuver as validation, commun, projet as pilote, versions
from test_harness import hook
from test_parcours import (DICO, METIER, approuver, cadrer, ecrire, etape, extraire, p, poser_mcd,  # noqa: F401
                           question)


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def valider(p, monkeypatch):  # noqa: F811
    """L'utilisateur, dans son terminal : relectures faites, puis « oui » dans approuver.py."""
    monkeypatch.setattr(pilote, "RACINE", p.parents[1])
    monkeypatch.setattr(validation.webbrowser, "open", lambda *a: None)
    monkeypatch.setattr(validation, "console_utf8", lambda: None)

    def agir(reponse="oui"):
        etape(p)        # en mode rapide, les réponses puis le modèle sont relus avant la même validation
        assert etape(p).startswith("valider-")
        with monkeypatch.context() as m:
            m.setattr("sys.stdin", Terminal(reponse + "\n"))
            m.setattr("sys.stdout", Terminal())
            return validation.main(["livres"])
    return agir


def adopter(p, monkeypatch, reponse="adopter"):  # noqa: F811
    """L'utilisateur, dans son terminal, reconnaît des validations sans signature."""
    with monkeypatch.context() as m:
        m.setattr("sys.stdin", Terminal(reponse + "\n")), m.setattr("sys.stdout", Terminal())
        return validation.main(["livres", "--adopter"])


def longueur(p, n):  # noqa: F811
    d = copy.deepcopy(DICO)
    d["donnees"][0]["longueur"] = n
    ecrire(p, "dictionnaire", d)


def pret(p):  # noqa: F811
    cadrer(p), extraire(p), ecrire(p, "relecture", {"remarques": []})


def test_chaque_validation_est_archivee(p, valider):  # noqa: F811
    pret(p)
    assert versions.lister(p) == []
    assert valider("non") == 1 and versions.lister(p) == [], "sans accord, aucune version"
    assert valider() == 0
    poser_mcd(p)
    assert valider() == 0
    longueur(p, 80)
    assert valider() == 0
    v = versions.lister(p)
    assert [x["version"] for x in v] == [1, 2, 3]
    assert [x["elements"] for x in v] == [["dictionnaire"], ["mcd"], ["dictionnaire"]]
    assert all(x["date"] and x["auteur"] for x in v)
    assert versions.lire(p, 1)["elements"]["dictionnaire"]["contenu"][0]["donnees"][0].get("longueur") is None
    assert commun.a_approuver(p) == []


def test_comparer_deux_versions_et_l_etat_actuel(p, valider):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider(), longueur(p, 80), valider()
    c = versions.comparer(p, 1, 3)
    assert "ATT-001 nom modifié : longueur (null -> 80)" in c["dictionnaire"][0]
    assert "première validation" in c["mcd"][0], "le modèle n'existait pas à la version 1"
    assert versions.comparer(p, 2, 3).keys() == {"dictionnaire"}
    longueur(p, 90)
    assert "(80 -> 90)" in versions.comparer(p, 3)["dictionnaire"][0]
    with pytest.raises(commun.ErreurProjet, match="version inconnue : 9"):
        versions.comparer(p, 9)


def test_restaurer_ne_perd_rien_et_se_revalide(p, valider):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    longueur(p, 80)
    ecrire(p, "questions", {"questions": [*METIER, question(60, "metier", "autre", reponse="tard")]})
    valider()
    avant = {f.name: f.read_bytes() for f in (p / "versions").glob("*.json")}
    fiche = (p / "modele" / "approbations.json").read_bytes()
    longueur(p, 90)         # travail en cours, jamais validé
    r = versions.restaurer(p, 2)
    assert commun.charger(p, "dictionnaire") == DICO and commun.charger(p, "mcd") is not None
    assert "Q-060" in {q["id"] for q in commun.charger(p, "questions")["questions"]}, "une réponse ne disparaît pas"
    assert "Q-060" in " ".join(r["avertissements"])
    garde = json.loads((p.parents[1] / r["sauvegarde"] / "dictionnaire.json").read_text(encoding="utf-8"))
    assert garde["donnees"][0]["longueur"] == 90
    assert (p / "modele" / "approbations.json").read_bytes() == fiche and r["a_revalider"] == ["dictionnaire"]
    assert etape(p) == "valider-dictionnaire", "restaurer n'approuve rien"
    assert valider() == 0
    assert len(versions.lister(p)) == 4
    assert all((p / "versions" / n).read_bytes() == x for n, x in avant.items()), "une version ne se réécrit jamais"


def test_restaurer_avant_le_modele_retire_le_modele(p, valider):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    versions.restaurer(p, 1)
    assert commun.charger(p, "mcd") is None and etape(p) == "proposer-mcd"
    r = versions.restaurer(p, 2)
    assert commun.charger(p, "mcd") is not None and r["a_revalider"] == []


def test_anciennes_approbations_reprises(p, valider, monkeypatch):  # noqa: F811
    pret(p)
    c = commun.contenus(p)
    ecrire(p, "approbations", {k: {"sha256": commun.empreinte(x), "contenu": x, "auteur": "Awa", "date": "2026-01-02T10:00:00"}
                               for k, x in c.items()})
    (v,) = versions.lister(p)
    assert v["version"] == 1 and v["auteur"] == "Awa" and v["reprise"]
    with pytest.raises(commun.ErreurProjet, match="avant l'historique"):
        versions.restaurer(p, 1)
    longueur(p, 80)
    assert valider() == 1 and adopter(p, monkeypatch) == 0 and valider() == 0
    v = versions.lister(p)
    assert [x["auteur"] for x in v][0] == "Awa" and len(v) == 2
    assert "longueur (null -> 80)" in versions.comparer(p, 1, 2)["dictionnaire"][0]


def test_approbation_sans_contenu_reste_valide(p):  # noqa: F811
    pret(p), approuver(p)
    assert etape(p) == "proposer-mcd"
    (v,) = versions.lister(p)
    assert v["version"] == 1 and v["date"] is None
    assert versions.comparer(p, 1) == {}
    longueur(p, 80)
    assert "contenu non archivé" in versions.comparer(p, 1)["dictionnaire"][0]


def test_version_alteree_signalee(p, valider):  # noqa: F811
    pret(p), valider()
    f = p / "versions" / "0001.json"
    f.write_text(f.read_text(encoding="utf-8").replace("Un livre a un seul auteur", "Un livre a deux auteurs"), encoding="utf-8")
    with pytest.raises(commun.ErreurProjet, match="version 1 modifiée"):
        versions.lister(p)


def test_reponse_changee_dite_a_la_restauration(p, valider):  # noqa: F811
    """La réponse la plus récente de l'utilisateur ne disparaît pas sans bruit."""
    pret(p), valider()
    q = copy.deepcopy(METIER)
    vieille, q[0]["reponse"] = q[0]["reponse"], "finalement non"
    ecrire(p, "questions", {"questions": q}), valider()
    a = " ".join(versions.restaurer(p, 1)["avertissements"])
    assert q[0]["id"] in a and "finalement non" in a and vieille in a
    assert commun.charger(p, "questions")["questions"][0]["reponse"] == vieille
    assert versions.restaurer(p, 1)["avertissements"] == [], "rien n'a changé depuis : rien à dire"


@pytest.mark.parametrize("casse", [lambda v: (v / "0002.json").unlink(), lambda v: [f.unlink() for f in v.glob("*.json")]], ids=["derniere", "tout"])
def test_fin_d_historique_supprimee(p, valider, casse):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    assert commun.charger(p, "approbations")["mcd"]["version"] == 2
    casse(p / "versions")
    with pytest.raises(commun.ErreurProjet, match="absente.*sauvegarde"):
        versions.lister(p)
    longueur(p, 80)
    assert valider() == 1, "on ne valide pas par-dessus un historique troué"


def test_version_reecrite_avec_son_sceau(p, valider):  # noqa: F811
    """Recalculer le sceau d'une version ne suffit pas : la suivante et l'approbation le connaissent."""
    pret(p), valider(), poser_mcd(p), valider(), longueur(p, 80), valider()
    f = p / "versions" / "0002.json"
    v = json.loads(f.read_text(encoding="utf-8"))
    v.pop("sceau"), v.pop("signature")
    v["auteur"] = "quelqu'un d'autre"
    f.write_text(json.dumps({**v, "sceau": commun.empreinte(v)}), encoding="utf-8")
    with pytest.raises(commun.ErreurProjet, match="version 3 ne suit pas la version 2"):
        versions.lister(p)


def test_anciennes_archives_sans_chaine_acceptees(p, valider, monkeypatch, capsys):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    for f in sorted((p / "versions").glob("*.json")):
        v = json.loads(f.read_text(encoding="utf-8"))
        v.pop("sceau"), v.pop("signature"), v.pop("precedent", None)
        f.write_text(json.dumps({**v, "sceau": commun.empreinte(v)}), encoding="utf-8")
    fiche = commun.charger(p, "approbations")
    ecrire(p, "approbations", {k: {c: x[c] for c in x if c != "version"} for k, x in fiche.items()})
    assert len(versions.lister(p)) == 2 and commun.a_approuver(p) == []
    assert adopter(p, monkeypatch) == 0
    assert commun.charger(p, "approbations")["mcd"].keys().isdisjoint({"version"}), "adopter ou lire ne réécrit pas le projet"
    longueur(p, 80)
    assert valider() == 0 and len(versions.lister(p)) == 3
    assert {k: x["version"] for k, x in commun.charger(p, "approbations").items()} == {"dictionnaire": 3, "mcd": 2}
    assert pilote.main(["statut", "livres"]) == 0, "une validation partielle ne bloque pas l'ancien reste"


def test_coupure_entre_archive_et_approbation(p, valider, monkeypatch):  # noqa: F811
    """La version est déposée, l'approbation non : la validation se refait, sans rien réparer à la main."""
    pret(p)
    vrai = validation.versions.deposer

    def coupure(f, contenu):
        if f.name == "approbations.json":
            raise KeyboardInterrupt
        vrai(f, contenu)
    with monkeypatch.context() as m:
        m.setattr(validation.versions, "deposer", coupure)
        with pytest.raises(KeyboardInterrupt):
            valider()
    assert commun.charger(p, "approbations") is None and etape(p) == "valider-dictionnaire"
    assert valider() == 0 and commun.a_approuver(p) == [] and len(versions.lister(p)) == 2


def test_ecriture_coupee_ne_laisse_pas_de_fichier_tronque(tmp_path, monkeypatch):
    f = tmp_path / "x.json"
    versions.deposer(f, {"a": 1})

    def coupure(*a):
        raise OSError("coupure")
    monkeypatch.setattr(versions.os, "replace", coupure)
    with pytest.raises(OSError):
        versions.deposer(f, {"a": 2})
    assert json.loads(f.read_text(encoding="utf-8")) == {"a": 1} and [x.name for x in tmp_path.iterdir()] == ["x.json"]


def test_fichier_tenu_un_instant_par_windows(tmp_path, monkeypatch):
    vrai, essais = versions.os.replace, []

    def tenu(*a):
        essais.append(a)
        if len(essais) < 3:
            raise PermissionError("tenu")
        vrai(*a)
    monkeypatch.setattr(versions.os, "replace", tenu)
    versions.deposer(tmp_path / "x.json", {"a": 1})
    assert len(essais) == 3 and json.loads((tmp_path / "x.json").read_text(encoding="utf-8")) == {"a": 1}


def test_version_illisible_dit_quoi_faire(p, valider):  # noqa: F811
    pret(p), valider(), poser_mcd(p), valider()
    (p / "versions" / "0003.json").write_text('{"version": 3, "elem', encoding="utf-8")
    with pytest.raises(commun.ErreurProjet, match="n'a pas abouti.*supprime.*0003.json"):
        versions.lister(p)
    (p / "versions" / "0003.json").unlink()
    (p / "versions" / "0002.json").write_text('{"version": 2, "elem', encoding="utf-8")
    with pytest.raises(commun.ErreurProjet, match="version 2 illisible.*sauvegarde"):
        versions.lister(p)


def test_commandes(p, valider, capsys):  # noqa: F811
    pret(p), valider(), longueur(p, 80), valider()
    capsys.readouterr()
    assert pilote.main(["versions", "livres"]) == 0
    assert len(json.loads(capsys.readouterr().out)["versions"]) == 2
    assert pilote.main(["comparer", "livres", "1", "2"]) == 0
    assert "null -> 80" in capsys.readouterr().out
    assert pilote.main(["restaurer", "livres"]) == 1
    assert "numéro" in capsys.readouterr().err
    assert pilote.main(["restaurer", "livres", "1"]) == 0


@pytest.mark.parametrize("entree", [
    {"file_path": "projets/x/versions/0001.json"}, {"command": "echo {} > projets/x/versions/0002.json"},
    {"command": "rm -rf projets/x/versions"}, {"command": r"Remove-Item projets\x\versions\0001.json"},
    {"command": "cd projets/x && rm -rf versions"}, {"command": "cd projets/x; rm versions/0003.json"}, {"command": "cd projets/x/versions; rm 0003.json"},
    {"command": "cd projets/x; cd versions; rm 0003.json"}, {"command": "cd projets/x && rm -rf sortie"},
    {"command": r"rmdir /s /q projets\x\versions"}, {"command": r"rd /s /q projets\x\versions"}, {"command": "ri -Recurse projets/x/versions"},
    {"command": r"erase projets\x\versions\0003.json"}, {"command": r"ren projets\x\versions\0003.json 0003.bak"},
    {"command": "Clear-Content projets/x/versions/0003.json"}, {"command": "python -c \"import pathlib; pathlib.Path('projets/x/versions/0003.json').unlink()\""},
    {"command": "python -c \"import shutil; shutil.rmtree('projets/x/versions')\""}, {"command": "git clean -fdx"},
    {"command": "find projets/x/versions -name '*.json' -delete"}, {"command": "robocopy vide projets/x/versions /MIR"},
    {"file_path": "projets/x/modele/mpd-relationnel.json"}, {"command": "sed -i s/50/80/ projets/x/modele/mpd-relationnel.json"},
    {"command": "cd projets/x/modele; echo {} > mpd-relationnel.json"}])
def test_archive_reservee_au_moteur(entree):
    assert hook(entree) == 2


@pytest.mark.parametrize("cmd", ["versions x", "versions x > /dev/null", "comparer x 1 2", "restaurer x 1", "migration x", "generer x"])
def test_actions_permises_a_l_agent(cmd):
    assert hook({"command": f"python .sddm/moteur/projet.py {cmd}"}) == 0


@pytest.mark.parametrize("cmd", ["cat projets/x/versions/0001.json", "ls projets/x/versions", "python .sddm/moteur/projet.py statut x && ls sortie",
                                 "Get-Content projets/x/modele/mpd-relationnel.json"])
def test_lire_reste_permis(cmd):
    assert hook({"command": cmd}) == 0
