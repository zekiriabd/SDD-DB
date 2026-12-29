"""Valeurs par défaut : contrôlées face au type avant toute génération ; « maintenant » s'exprime sans SQL."""
import copy

import pytest

from moteur import coherence, controles, dessin, dialectes, exports, mld, page_mpd
from moteur.dialectes.base import attendu, ecarts
from test_dialectes import base, d  # noqa: F401
from test_mld import modele
from test_parcours import DICO, donnee

VIDE = {"entites": [], "associations": [], "contraintes": []}
MAINTENANT, JOUR = {"fonction": "maintenant"}, {"fonction": "aujourd_hui"}


def refus(type_, defaut, **k):
    return coherence.contradictions(VIDE, {"donnees": [{**donnee(1, "x", "CPT-001"), "type": type_, "defaut": defaut, **k}]})


@pytest.mark.parametrize("type_, defaut, k", [
    ("texte", "brouillon", {"longueur": 9}), ("texte", "maintenant", {}), ("entier", 5, {}), ("entier", "-5", {}),
    ("decimal", 1.5, {}), ("decimal", "999.99", {"precision": 5, "echelle": 2}), ("booleen", True, {}), ("booleen", "faux", {}),
    ("date", "2026-01-31", {}), ("date", JOUR, {}), ("date_heure", "2026-01-31T10:00:00", {}), ("date_heure", MAINTENANT, {}),
    ("heure", "08:30", {}), ("uuid", "6f9619ff-8b86-d011-b42d-00c04fc964ff", {}), ("entier", None, {}), (None, "x", {}),
])
def test_defaut_accepte(type_, defaut, k):
    assert refus(type_, defaut, **k) == []


@pytest.mark.parametrize("type_, defaut, k, attendu", [
    ("entier", "beaucoup", {}, "nombre entier"), ("entier", 1.5, {}, "nombre entier"), ("entier", True, {}, "nombre entier"),
    ("entier", 2**31, {}, "nombre entier"), ("decimal", "NaN", {}, "nombre"),
    ("decimal", 1000, {"precision": 5, "echelle": 2}, "5 chiffres"), ("decimal", 1.234, {"precision": 5, "echelle": 2}, "2 décimales"),
    *((t, v, {}, "écrit simplement") for t, v in (("entier", "1_000"), ("entier", "1e3"), ("entier", 5.0), ("decimal", "1E+2"), ("decimal", " 5"))),
    ("date_heure", "2026-01-31T10:00", {}, "HH:MM:SS"), ("heure", "24:00", {}, "HH:MM"), ("date_heure", "2026-01-31T24:00:00", {}, "HH:MM:SS"),
    ("texte", "brouillon", {"longueur": 8}, "8 caractères"), ("booleen", "peut-être", {}, "vrai ou faux"),
    ("date", "31/01/2026", {}, "AAAA-MM-JJ"), ("date", "2026-02-30", {}, "AAAA-MM-JJ"), ("date", "20260131", {}, "AAAA-MM-JJ"),
    ("date_heure", "CURRENT_TIMESTAMP", {}, "maintenant"), ("date_heure", "2026-01-31T10:00:00+02:00", {}, "fuseau"),
    ("heure", "25:00", {}, "HH:MM"), ("uuid", "abc", {}, "UUID"), ("binaire", "0x00", {}, "binaire"),
    ("date", MAINTENANT, {}, "aujourd_hui"), ("texte", MAINTENANT, {}, "date_heure"), ("date_heure", JOUR, {}, "maintenant"),
])
def test_defaut_refuse_en_clair(type_, defaut, k, attendu):
    pb = refus(type_, defaut, **k)
    assert len(pb) == 1 and "ATT-001" in pb[0] and attendu in pb[0], pb


def test_fonction_avec_une_liste_de_valeurs_ou_un_cycle():
    """Une fonction ne se compare pas à une liste : un seul message, sur le type."""
    assert len(refus("texte", MAINTENANT, valeurs=["a"])) == 1


def dates():
    m = modele(["DOSSIER"], [("DOSSIER", "0,1", "suite"), ("DOSSIER", "0,1", "origine")])
    m["entites"][0]["attributs"] = ["ATT-001", "ATT-002", "ATT-003"]
    dico = {"donnees": [donnee(1, "nom", "CPT-001"), {**donnee(2, "cree le", "CPT-001"), "type": "date_heure", "defaut": MAINTENANT},
                        {**donnee(3, "jour", "CPT-001"), "type": "date", "defaut": JOUR}]}
    return m, dico, mld.construire(dico, {"regles": []}, m, controles.ESSAI)


def test_fonction_dans_le_schema_neutre():
    m, dico, mpd = dates()
    assert controles.schema("dictionnaire", {**DICO, "donnees": dico["donnees"]}) == []
    assert controles.schema("mpd-relationnel", mpd) == [] and coherence.fidelite(m, dico, mpd) == []
    assert any("UTC" in a for a in mpd["avertissements"]) and any("jour" in a for a in mpd["avertissements"])
    for faux in (None, {"valeur": "maintenant"}, JOUR):
        autre = copy.deepcopy(mpd)
        next(c for c in autre["tables"][0]["colonnes"] if c["origine"] == "ATT-002")["defaut"] = faux
        assert any("valeur par défaut" in x for x in coherence.fidelite(m, dico, autre))


def test_fonction_affichee_en_clair():
    c = next(c for c in dates()[2]["tables"][0]["colonnes"] if c["origine"] == "ATT-002")
    assert "maintenant" in dessin._defaut(c) and "maintenant" in page_mpd._defaut(c)
    assert "default: `now()`" in exports.dbml(dates()[2], lambda c: "x")


@pytest.mark.parametrize("nom, instant, jour", [
    ("sqlserver", "SYSUTCDATETIME()", "CAST(GETDATE() AS DATE)"), ("postgresql", "(now() AT TIME ZONE 'UTC')", "CURRENT_DATE"),
    ("mysql", "(UTC_TIMESTAMP(6))", "(CURRENT_DATE)"), ("oracle", "SYS_EXTRACT_UTC(SYSTIMESTAMP)", "TRUNC(SYSDATE)")])
def test_fonction_traduite(nom, instant, jour):
    sql = dialectes.charger(nom).generer(dates()[2])
    assert f"DEFAULT {instant}" in sql and f"DEFAULT {jour}" in sql


ECART = {"sqlserver": "ABS(DATEDIFF(second, cree_le, SYSUTCDATETIME())) < 60 AND ABS(DATEDIFF(day, jour, GETDATE())) < 2",
         "postgresql": "abs(extract(epoch FROM cree_le - (now() AT TIME ZONE 'UTC'))) < 60 AND abs(jour - CURRENT_DATE) < 2",
         "mysql": "ABS(TIMESTAMPDIFF(SECOND, cree_le, UTC_TIMESTAMP(6))) < 60 AND ABS(DATEDIFF(jour, CURRENT_DATE)) < 2",
         "oracle": "cree_le > SYS_EXTRACT_UTC(SYSTIMESTAMP) - INTERVAL '1' MINUTE AND ABS(jour - SYSDATE) < 2"}


def test_fonction_sur_une_vraie_base(d, base):  # noqa: F811
    mpd = dates()[2]
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []
    # Un UPDATE sans ligne trouvée est signalé : il prouve donc les deux valeurs. Fuseau de session loin de l'UTC : une heure
    # locale prise pour l'UTC se verrait.
    fuseau = {"postgresql": ["SET TIME ZONE 'Asia/Tokyo'"], "mysql": ["SET time_zone = '+09:00'"], "oracle": ["ALTER SESSION SET TIME_ZONE = '+09:00'"]}
    assert base.jouer([*fuseau.get(d.NOM, []), "INSERT INTO dossier (nom) VALUES ('a')", f"UPDATE dossier SET nom = 'b' WHERE {ECART[d.NOM]}"]) is None


ACCEPTES = [("texte", "l'été", {}), ("entier", -5, {}), ("grand_entier", 2**40, {}), ("decimal", "999.99", {"precision": 5, "echelle": 2}),
            ("flottant", "1.5e3", {}), ("booleen", "faux", {}), ("booleen", True, {}), ("date", "2026-01-31", {}), ("date", JOUR, {}),
            ("date_heure", "2026-01-31T10:00:00", {}), ("date_heure", MAINTENANT, {}), ("date_heure_fuseau", "2026-01-31T10:00:00+02:00", {}),
            ("heure", "08:30", {}), ("heure", "23:59:59", {}), ("uuid", "6f9619ff-8b86-d011-b42d-00c04fc964ff", {})]


def test_chaque_defaut_accepte_joue_sur_une_vraie_base(d, base):  # noqa: F811
    """Créer la table ne suffit pas : SQL Server ne lit un défaut qu'à l'insertion qui s'en sert."""
    m = modele(["DOSSIER"], [("DOSSIER", "0,1", "suite"), ("DOSSIER", "0,1", "origine")])
    m["entites"][0]["attributs"] = [f"ATT-{i:03}" for i in range(1, len(ACCEPTES) + 2)]
    dico = {"donnees": [donnee(1, "nom", "CPT-001"), *({**donnee(i, f"champ {i}", "CPT-001"), "type": t, "defaut": v, **k}
                                                         for i, (t, v, k) in enumerate(ACCEPTES, 2))]}
    assert coherence.contradictions(VIDE, dico) == []
    assert base.executer(d.generer(mld.construire(dico, {"regles": []}, m, controles.ESSAI))) == []
    assert base.jouer(["INSERT INTO dossier (nom) VALUES ('a')"]) is None
