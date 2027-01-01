"""Un cas refusé doit l'être pour la bonne raison, quelle que soit la façon dont la base l'écrit."""
import copy

import pytest

from moteur import controles, exemples, generation, refus
from test_dialectes import base, d, lire, schema_neutre  # noqa: F401
from test_parcours import DECISIONS, EXEMPLES, cadrer, ecrire, extraire, p, poser_mcd  # noqa: F401


def essai(d, mpd, cas, preparation=None):  # noqa: F811
    x = {"preparation": lire("exemples")["preparation"] if preparation is None else preparation, "cas": cas}
    return exemples.instructions(d, mpd, x)


def refuse(i, viole, *etapes):
    v = dict(zip(("nature", "element", "patte"), viole)) if viole else None
    return {"id": f"CAS-{i}", "phrase": "x", "attendu": "refuse", **({"viole": v} if v else {}), "etapes": list(etapes)}


def adherent(**k):
    return {"inserer": "ENT-001", "alias": "z", "valeurs": {"ATT-001": "Z", "ATT-002": "Z", **k}}


@pytest.mark.parametrize("decisions", [{}, {"nommage": "PascalCase"},
                                       {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}],
                         ids=["defaut", "pascal", "uuid"])
def test_chaque_refus_de_l_exemple_a_sa_raison(d, base, decisions):  # noqa: F811
    mpd, mcd = schema_neutre(**decisions), lire("mcd")
    assert base.executer(d.generer(mpd)) == []
    cas = exemples.instructions(d, mpd, lire("exemples"))
    assert exemples.verifier(base, cas, refus.Raisons(d, mpd, mcd)) == ([], [])


def test_refus_pour_une_autre_raison(d, base):  # noqa: F811
    mpd, mcd = schema_neutre(), lire("mcd")
    assert base.executer(d.generer(mpd)) == []
    # Chaque cas est bien refusé sur sa dernière étape, mais annonce une autre raison que la vraie.
    cas = [refuse(901, ("obligation", "ATT-002"), adherent(**{"ATT-001": "A1"})),                 # doublon, pas une absence
           refuse(902, ("identifiant", "ENT-001"), adherent(**{"ATT-002": None})),                # absence, pas un doublon
           refuse(903, ("obligation", "ATT-001"), adherent(**{"ATT-002": None})),                 # l'autre colonne
           refuse(904, ("contrainte", "CTR-004"), {"modifier": "p1", "valeurs": {"ATT-013": 21}}),  # l'autre contrôle
           refuse(905, ("contrainte", "CTR-001"), {"modifier": "p1", "valeurs": {"ATT-012": "rendu"}}),  # un trigger
           refuse(906, ("contrainte", "CTR-007"), {"modifier": "p1", "valeurs": {"ATT-012": "validé"}},
                  {"modifier": "p1", "valeurs": {"ATT-013": 5}}),                                 # l'autre trigger
           refuse(907, ("lien", "REL-002"), {"supprimer": "l1"}),                                 # l'autre lien
           refuse(908, ("contrainte", "CTR-001"), adherent(**{"ATT-001": "P" * 30}))]             # trop long
    pb, sans = exemples.verifier(base, essai(d, mpd, cas), refus.Raisons(d, mpd, mcd))
    assert [x.split()[0] for x in pb] == [c["id"] for c in cas] and sans == []
    assert all("pas pour la raison prévue" in x for x in pb)


def test_absences_formats_et_cycle_de_vie(d, base):  # noqa: F811
    """Une colonne obligatoire n'a pas de nom de contrainte ; un type refusé ne nomme pas toujours sa colonne."""
    mpd, mcd = schema_neutre(), lire("mcd")
    assert base.executer(d.generer(mpd)) == []
    pret = {"ATT-010": "P9", "ATT-011": "2026-01-15"}
    cas = [refuse(901, ("obligation", "ATT-002"), {"modifier": "a1", "valeurs": {"ATT-002": None}}),
           refuse(902, ("obligation", "ATT-002"), {"inserer": "ENT-001", "alias": "z", "valeurs": {"ATT-001": "Z"}}),
           refuse(903, ("obligation", "REL-002"), {"inserer": "ENT-002", "alias": "z", "valeurs": {**pret, "REL-002": None}}),
           # MySQL joue le trigger du cycle de vie avant de regarder si la colonne est obligatoire.
           refuse(904, ("obligation", "ATT-012"), {"inserer": "ENT-002", "alias": "z",
                                                   "valeurs": {**pret, "ATT-012": None, "REL-002": "a1"}})]
    raisons = refus.Raisons(d, mpd, mcd)
    assert exemples.verifier(base, essai(d, mpd, cas), raisons) == ([], [])
    trop_long = [refuse(905, ("format", "ATT-001"), adherent(**{"ATT-001": "P" * 30}))]
    pb, sans = exemples.verifier(base, essai(d, mpd, trop_long), raisons)
    assert pb == []
    # PostgreSQL ne dit pas quelle colonne est trop longue : c'est signalé, pas compté comme vérifié.
    assert len(sans) == (d.NOM == "postgresql")


def test_raison_absente_signalee_sans_faire_echouer(d, base):  # noqa: F811
    mpd = schema_neutre()
    assert base.executer(d.generer(mpd)) == []
    pb, sans = exemples.verifier(base, essai(d, mpd, [refuse(901, None, adherent(**{"ATT-001": "A1"}))]),
                                 refus.Raisons(d, mpd, lire("mcd")))
    assert pb == [] and len(sans) == 1 and "CAS-901 : `viole` absent" in sans[0]


# --- Oracle : aucune image ici, messages de la documentation ---------------------------------
@pytest.mark.parametrize("sql, message, attendu", [
    ('INSERT INTO "ADHERENT" (', "ORA-00001: unique constraint (SDDM_1.UQ_ADHERENT_NUMERO) violated", ("nom", "uq_adherent_numero")),
    ('INSERT INTO "ADHERENT" (', 'ORA-01400: cannot insert NULL into ("SDDM_1"."ADHERENT"."NOM")', ("vide", "adherent", "nom")),
    ('UPDATE "ADHERENT" SET', 'ORA-01407: cannot update ("SDDM_1"."ADHERENT"."NOM") to NULL', ("vide", "adherent", "nom")),
    ('UPDATE "PRET" SET', "ORA-02290: check constraint (SDDM_1.CK_PRET_REMISE) violated", ("nom", "ck_pret_remise")),
    ('INSERT INTO "RECU" (', "ORA-02291: integrity constraint (SDDM_1.FK_RECU_PRET_ID) violated - parent key not found", ("nom", "fk_recu_pret_id")),
    ('UPDATE "PRET" SET', "ORA-20001: pret : transition de statut interdite (RG-001)\nORA-06512: at \"SDDM_1.TR_PRET_STATUT\", line 9\n"
                          "ORA-04088: error during execution of trigger 'SDDM_1.TR_PRET_STATUT'", ("nom", "tr_pret_statut")),
    ('INSERT INTO "ADHERENT" (', 'ORA-12899: value too large for column "SDDM_1"."ADHERENT"."NUMERO" (actual: 30, maximum: 20)',
     ("format", "adherent", "numero")),
])
def test_messages_oracle(sql, message, attendu):
    from moteur import dialectes
    assert refus.Raisons(dialectes.charger("oracle"), schema_neutre(), lire("mcd")).lue(sql, message) == {attendu}


# --- contrôle du fichier -----------------------------------------------------------------------
@pytest.mark.parametrize("viole, attendu", [
    (None, None), ({"nature": "contrainte", "element": "CTR-001"}, None),
    ({"nature": "contrainte", "element": "CTR-009"}, "contrainte inconnue CTR-009"),
    ({"nature": "obligation", "element": "ATT-099"}, "ATT-099 ne correspond à aucune colonne"),
    ({"nature": "maximum", "element": "REL-001"}, "aucune unicité ne porte ce maximum"),
    ({"nature": "maximum", "element": "ATT-001"}, "ATT-001"),
])
def test_viole_controle_avant_la_generation(p, viole, attendu):  # noqa: F811
    x = copy.deepcopy(EXEMPLES)
    if viole:
        x["cas"][1]["viole"] = viole
    cadrer(p), extraire(p), poser_mcd(p), ecrire(p, "exemples", x)
    pb = controles.mcd(p)
    assert pb == [] if attendu is None else any(attendu in m for m in pb), pb


def test_viole_reserve_aux_refus():
    x = copy.deepcopy(EXEMPLES)
    x["cas"][0]["viole"] = {"nature": "contrainte", "element": "CTR-001"}
    assert controles.schema("exemples", x)
    assert controles.schema("exemples", lire("exemples")) == []


# --- dans le rapport ----------------------------------------------------------------------------
@pytest.mark.parametrize("viole, verdict, sans", [
    (None, "teste", 1), ({"nature": "contrainte", "element": "CTR-001"}, "teste", 0),
    ({"nature": "obligation", "element": "ATT-003"}, "echec", 0)], ids=["absent", "juste", "faux"])
def test_le_rapport_dit_ce_qui_n_est_pas_verifie(p, d, viole, verdict, sans):  # noqa: F811
    x = copy.deepcopy(EXEMPLES)
    if viole:
        x["cas"][1]["viole"] = viole
    r = generer(p, d, x)
    assert r["verdict"] == verdict, r["problemes"]
    assert len(r["raisons_non_verifiees"]) == sans
    assert ("Raison du refus non vérifiée" in (p / "sortie" / "rapport.md").read_text(encoding="utf-8")) == bool(sans)


def generer(p, d, x):  # noqa: F811
    cadrer(p), extraire(p), poser_mcd(p), ecrire(p, "exemples", x)
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": d.NOM, "saisi": None, "version": None}, "exports": []})
    r = generation.generer(p)
    if r["verdict"] == "non_teste":
        pytest.skip(r["raison"])
    return r
