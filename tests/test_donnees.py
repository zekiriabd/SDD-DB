"""Jeu de démonstration : facultatif, vérifié sans base, essayé sur une vraie base, livré à part."""
import copy

import pytest

from moteur import controles, dialectes, donnees, generation
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import DECISIONS, cadrer, ecrire, etape, extraire, p, poser_mcd  # noqa: F401


def ajout(table, alias, **valeurs):
    return {"inserer": table, "alias": alias, "valeurs": {k.replace("_", "-"): v for k, v in valeurs.items()}}


def change(alias, **valeurs):
    return {"modifier": alias, "valeurs": {k.replace("_", "-"): v for k, v in valeurs.items()}}


def pret(i, adherent):
    return ajout("ENT-002", f"p{i}", ATT_010=f"P{i}", ATT_011="2026-01-15", REL_002=adherent)


JEU = {"lignes": [
    ajout("ENT-001", "zoe", ATT_001="A1", ATT_002="Zoé d'Été", ATT_003="zoe@exemple.test"),
    ajout("ENT-001", "ali", ATT_001="A2", ATT_002="Ali", REL_001="zoe"),
    ajout("ENT-001", "lea", ATT_001="A3", ATT_002="Léa", REL_001="zoe"),
    ajout("ENT-003", "l1", ATT_020="I1", ATT_021="Livre 1", ATT_022=12.5, ATT_023=5, ATT_024=1),
    ajout("ENT-003", "l2", ATT_020="I2", ATT_021="Livre 2", ATT_022=8),
    ajout("ENT-005", "e1", REL_005="l1", ATT_050=1, ATT_051="08:30:00", ATT_052="image", ATT_053="rayon A"),
    ajout("ENT-005", "e2", REL_005="l1", ATT_050=2),
    *(pret(i, a) for i, a in enumerate(("zoe", "zoe", "ali", "lea"), 1)),
    ajout("REL-003", "c1", ENT_002="p1", ENT_003="l1", ATT_040=2),
    ajout("REL-003", "c2", ENT_002="p1", ENT_003="l2", ATT_040=1),
    ajout("REL-003", "c3", ENT_002="p2", ENT_003="l1", ATT_040=1),
    ajout("ENT-004", "r1", REL_004="p2", ATT_032=20, ATT_030="N1", ATT_033="2026-01-16T10:00:00"),
    ajout("ENT-004", "r2", REL_004="p1", ATT_032=5),
    change("r1", ATT_031="validé"),
    change("p2", ATT_012="validé"), change("p3", ATT_012="validé"), change("p3", ATT_012="rendu"), change("p4", ATT_012="annulé")]}


def problemes(*ajouts, sans=()):
    jeu = {"lignes": [x for x in JEU["lignes"] if (x.get("alias") or x["modifier"]) not in sans] + list(ajouts)}
    assert controles.schema("donnees", jeu) == []
    return donnees.controler(schema_neutre(), lire("mcd"), jeu)


def test_jeu_juste_et_complet():
    assert problemes() == []


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"}, {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}],
                         ids=["defaut", "pascal", "uuid"])
def test_le_script_livre_se_joue_sur_une_vraie_base(d, base, decisions):  # noqa: F811
    mpd = schema_neutre(**decisions)
    assert base.executer(d.generer(mpd)) == []
    sql = donnees.instructions(d, mpd, JEU)
    assert base.jouer(sql) is None
    script = donnees.script(d, sql)
    assert "ROLLBACK;" not in script and script == donnees.script(d, donnees.instructions(d, mpd, JEU))
    assert base.executer(script) == []
    # Les lignes sont bien restées : la même insertion se heurte maintenant à l'identifiant.
    assert base.jouer(sql[:1])[0] == 0


@pytest.mark.parametrize("ajouts, attendu", [
    ([ajout("ENT-001", "x", ATT_001="A1", ATT_002="x")], "uq_adherent_numero : même valeur que zoe"),
    ([ajout("ENT-001", "x", ATT_001="A9")], "nom est obligatoire"),
    ([ajout("ENT-001", "x", ATT_001="A" * 21, ATT_002="x")], "dépasse 20 caractères"),
    ([ajout("ENT-001", "x", ATT_001="A9", ATT_002="x", REL_001="inconnu")], "alias inconnu : inconnu"),
    ([ajout("ENT-001", "zoe", ATT_001="A9", ATT_002="x")], "alias déjà pris"),
    ([ajout("ENT-001", "x", ATT_001="A9", ATT_002=["x"])], "valeur simple"),
    ([ajout("ENT-001", "x", ATT_001="A9", ATT_002="x", ATT_050=1)], "ATT-050 absent de adherent"),
    ([ajout("ENT-009", "x")], "élément inconnu 'ENT-009'"),
    ([change("personne", ATT_002="x")], "alias inconnu : personne"),
    ([change("p1", ATT_013=20.5)], "ck_pret_remise"),
    ([change("p1", ATT_013=1.234)], "plus de 2 décimales"),
    ([change("p1", ATT_011="15/01/2026")], "date AAAA-MM-JJ"),
    ([change("l1", ATT_024=6)], "ck_livre_reserve_total"),
    ([change("p1", ATT_012="rendu")], "ne peut pas passer de « brouillon » à « rendu »"),
    ([{**pret(9, "zoe"), "valeurs": {**pret(9, "zoe")["valeurs"], "ATT-012": "validé"}}], "ne peut pas commencer à « validé »"),
    ([change("p2", ATT_012="annulé")], "interdit par recu"),
    ([change("p2", ATT_013=5)], "ligne figée par pret.statut"),
    ([change("r1", ATT_032=1)], "ligne figée par recu.statut"),
    ([ajout("REL-003", "x", ENT_002="p2", ENT_003="l2", ATT_040=1)], "ligne figée par pret.statut"),
    ([ajout("REL-003", "x", ENT_002="p1", ENT_003="l1", ATT_040=1)], "pk_contenir : même valeur que c1"),
    ([ajout("ENT-004", "x", REL_004="p1", ATT_032=1)], "uq_recu_pret_id"),
])
def test_ligne_fausse_signalee_sans_base(ajouts, attendu):
    pb = problemes(*ajouts)
    assert len(pb) == 1 and attendu in pb[0], pb


@pytest.mark.parametrize("sans, attendu", [
    ({"e1", "e2"}, "exemplaire n'a aucune ligne"), ({"p4"}, "pret.statut ne montre jamais annulé"),
    ({"r2"}, "recu.numero n'est jamais vide"), ({"e1"}, "exemplaire.image n'est jamais rempli"),
    ({"c2"}, "aucune ligne de pret n'est liée à plusieurs lignes de contenir"),
    ({"c3"}, "aucune ligne de livre n'est liée à plusieurs lignes de contenir")])
def test_couverture_exigee(sans, attendu):
    assert any(attendu in x and x.startswith("couverture") for x in problemes(sans=sans)), problemes(sans=sans)


def test_les_controles_python_disent_comme_la_base(d, base):  # noqa: F811
    """Chaque ligne refusée sans base l'est aussi par la vraie base."""
    mpd = schema_neutre()
    assert base.executer(d.generer(mpd)) == []
    for faux in (change("p1", ATT_013=20.5), change("l1", ATT_024=6), change("p2", ATT_012="annulé"), change("r1", ATT_032=1),
                 change("p2", ATT_013=5), ajout("REL-003", "x", ENT_002="p2", ENT_003="l2", ATT_040=1),
                 ajout("REL-003", "x", ENT_002="p1", ENT_003="l1", ATT_040=1)):
        sql = donnees.instructions(d, mpd, {"lignes": [*JEU["lignes"], faux]})
        assert (r := base.jouer(sql)) and r[0] == len(sql) - 1, faux


# --- dans la génération ------------------------------------------------------------------------
LIVRES = {"lignes": [ajout("ENT-001", "h", ATT_001="Hugo"), ajout("ENT-002", "a", ATT_002="I1", ATT_003=10, REL_001="h"),
                     ajout("ENT-002", "b", ATT_002="I2", ATT_003=20, REL_001="h")]}


def preparer(p, moteur, jeu=None):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": moteur, "saisi": None, "version": None}, "exports": []})
    if jeu:
        ecrire(p, "donnees", jeu)
    r = generation.generer(p)
    return r, p / "sortie" / f"donnees.{moteur}.sql", (p / "sortie" / "rapport.md").read_text(encoding="utf-8")


def test_facultatif(p):  # noqa: F811
    r, f, rapport = preparer(p, "postgresql")
    assert r["donnees"] is None and not f.exists() and "démonstration" not in rapport


def test_livre_a_part_du_schema(p, d):  # noqa: F811
    r, f, rapport = preparer(p, d.NOM, LIVRES)
    assert r["donnees"] == {"verdict": r["verdict"], "problemes": []} and "Données de démonstration" in rapport
    assert "Hugo" in f.read_text(encoding="utf-8")
    assert "Hugo" not in (p / "sortie" / f"schema.{d.NOM}.sql").read_text(encoding="utf-8")
    assert generation.resultat(p) is not None
    jeu = copy.deepcopy(LIVRES)
    jeu["lignes"][1]["valeurs"]["ATT-003"] = 0
    ecrire(p, "donnees", jeu)
    assert generation.resultat(p) is None, "un jeu modifié périme le résultat"
    avant = r["verdict"]
    r = generation.generer(p)
    assert r["verdict"] == avant, "un jeu faux ne met pas le schéma en cause"
    assert r["donnees"]["verdict"] == "non_livrees" and "ck_livre_pages" in r["donnees"]["problemes"][0]
    assert not f.exists(), "l'ancien fichier ne reste pas"


def test_format_et_moteur_sans_traducteur(p):  # noqa: F811
    r, _, _ = preparer(p, "postgresql", {"lignes": [{"supprimer": "h"}]})
    assert r["donnees"]["verdict"] == "non_livrees" and "donnees.json" in r["donnees"]["problemes"][0]
    r, f, rapport = preparer(p, "autre", LIVRES)
    assert r["donnees"] == {"verdict": "non_livrees", "problemes": []} and not f.exists() and "**Non livrées**" in rapport


def test_erreur_en_cours_de_script_n_insere_rien():
    oracle, ms = (donnees.script(dialectes.charger(n), ["SELECT 1"]) for n in ("oracle", "sqlserver"))
    assert "WHENEVER SQLERROR EXIT FAILURE ROLLBACK" in oracle and "SET XACT_ABORT ON;" in ms
    assert all(x.count("COMMIT;") == 1 for x in (oracle, ms))
