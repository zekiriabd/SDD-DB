import re
import sys
from pathlib import Path

import pytest

# Rend `moteur` importable quel que soit le dossier de lancement.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".sddm"))
sys.path.append(str(Path(__file__).resolve().parents[1] / ".sddm" / "pilotes"))


@pytest.fixture(autouse=True)
def cle_d_essai(tmp_path_factory, monkeypatch):
    """Jamais la vraie clé de l'utilisateur dans un essai."""
    from moteur import authenticite
    monkeypatch.setattr(authenticite, "CLE", tmp_path_factory.mktemp("cle") / "cle-validation")


@pytest.fixture(autouse=True)
def validations_ecrites_par_l_essai(request, cle_d_essai, monkeypatch):
    """Beaucoup d'essais écrivent approbations.json à la place de l'utilisateur : ils l'adoptent aussi à sa place.
    Ceux qui portent sur l'authenticité gardent la vraie vérification."""
    if Path(request.fspath).stem in ("test_authenticite", "test_versions"):
        return
    from moteur import authenticite
    vrai = authenticite.examiner

    def examiner(projet):
        authenticite.inscrire(projet)
        return vrai(projet)
    monkeypatch.setattr(authenticite, "examiner", examiner)


@pytest.fixture
def sans_traducteur(monkeypatch):
    """Le plan des documents seul, quels que soient les traducteurs livrés."""
    from moteur import dialectes_documents
    monkeypatch.setattr(dialectes_documents, "charger", lambda nom: None)


@pytest.fixture
def noms_courts(monkeypatch):
    """Les essais nomment leurs collections « x » et « y », que DynamoDB refuserait."""
    from moteur import coherence_documents, limites_documents
    monkeypatch.setitem(limites_documents.LIMITES["dynamodb"], "nom_min", 1)
    monkeypatch.setitem(coherence_documents.BORNES["dynamodb"], "nom", 1)


def pytest_terminal_summary(terminalreporter):
    """Un test ignoré faute de base réelle ne prouve rien : le dire en fin de suite, moteur par moteur."""
    ignores: dict[tuple[str, str], int] = {}
    for r in terminalreporter.stats.get("skipped", []):
        moteur = re.search(r"sqlserver|postgresql|mysql|oracle|mongodb|dynamodb|firestore", r.nodeid)
        raison = r.longrepr[2] if isinstance(r.longrepr, tuple) else str(r.longrepr)
        cle = (moteur.group() if moteur else "autre", raison.removeprefix("Skipped: "))
        ignores[cle] = ignores.get(cle, 0) + 1
    if ignores:
        terminalreporter.section("NON PROUVÉ sur une base réelle")
        for (moteur, raison), n in sorted(ignores.items()):
            terminalreporter.write_line(f"{moteur} : {n} test(s) ignoré(s) : {raison}")
