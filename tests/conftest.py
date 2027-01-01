import re
import sys
import types
from pathlib import Path

import pytest

# Rend `moteur` importable quel que soit le dossier de lancement.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".sddm"))


class Retire(types.ModuleType):
    """Module de l'ancien parcours à dix agents, supprimé. Un essai qui s'en sert ne prouve plus rien : il est ignoré, avec sa raison."""

    def __getattr__(self, nom):
        if nom.startswith("__"):
            raise AttributeError(nom)
        return Absent(self.__name__)


class Absent:
    """Ce qui n'existe plus : s'en servir, l'appeler ou le remplacer ignore l'essai."""

    def __init__(self, ou):
        self.__dict__["ou"] = ou

    def __call__(self, *a, **k):
        pytest.skip(f"{self.ou} : retiré avec l'ancien parcours")

    def __getattr__(self, nom):
        if nom.startswith("__"):
            raise AttributeError(nom)
        return self()


import moteur  # noqa: E402
from moteur import controles  # noqa: E402

for _nom in ("relectures", "approuver", "phrases", "reprise"):
    sys.modules[f"moteur.{_nom}"] = Retire(f"moteur.{_nom}")
    setattr(moteur, _nom, sys.modules[f"moteur.{_nom}"])
controles.questionnaire = Absent("controles.questionnaire")      # les séries de sujets obligatoires : remplacées par le tableau d'hypothèses
controles.SUJETS_METIER = ("identification", "cycle_de_vie", "historisation", "suppression", "droits", "donnees_personnelles", "formats", "synonymes", "acces_simultanes",
                           "tracabilite", "acteurs", "restitutions", "sous_types", "valeurs_multiples", "referentiels")
controles.SUJETS_TECHNIQUES = ("cle_primaire", "nommage", "transactions", "volumes", "moteur", "version", "exports")
controles.SUJETS_NOSQL = ("moteur", "version", "imbrication", "cle_primaire", "nommage", "transactions", "volumes", "exports")


# Essais de l'ancien parcours : leurs étapes, leurs agents ou leurs guides n'existent plus. Gardés pour mémoire, jamais comptés comme réussis.
PERIMES = {
    "test_alertes": ("test_chaque_alerte_a_son_correctif_dans_le_guide",),
    "test_harness": ("test_relecteur_et_schema_ont_les_memes_natures",),
    "test_hypotheses": ("test_contradiction_refusee_des_l_extraction",),
    "test_ecrans": ("test_exemple_livre_avec_ecrans",),
    "test_parcours": ("test_parcours_complet", "test_mcd_fourni_transcrit_avec_ses_erreurs", "test_consignes_pour_un_modele_fourni"),
    "test_phrases": ("test_le_testeur_ne_doit_pas_lire_le_modele",),
    "test_questionnaire": ("test_sujet_dans_sa_serie",),
    "test_relectures": ("test_les_trois_relectures_dans_l_ordre", "test_remarque_d_une_autre_phase_refusee", "test_premiere_relecture_par_ajout_seul", "test_consignes_des_agents"),
    "test_reprise": ("test_resume_dit_l_essentiel", "test_resume_d_un_projet_vide_ou_enorme"),
}


def pytest_collection_modifyitems(items):
    for x in items:
        nom = getattr(x, "originalname", x.name)
        if nom in PERIMES.get(x.path.stem, ()):
            x.add_marker(pytest.mark.skip(reason="étape, agent ou guide de l'ancien parcours"))
        if x.path.stem == "test_tri_gestion_stock":
            x.add_marker(pytest.mark.skip(reason="son projet n'est plus sur ce poste"))


@pytest.fixture(autouse=True)
def cle_d_essai(tmp_path_factory, monkeypatch):
    """Jamais la vraie clé de l'utilisateur dans un essai, ni la conversation en cours."""
    from moteur import authenticite
    monkeypatch.delenv("CLAUDECODE", raising=False)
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
