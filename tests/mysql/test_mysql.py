"""Pièges propres à MySQL, vérifiés sur une vraie base."""
import copy
import json
import subprocess
from pathlib import Path

import pytest

from moteur import mld
from moteur.dialectes import mysql
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

EXEMPLE = Path(__file__).parents[1] / "exemple"


def lire(nom):
    return json.loads((EXEMPLE / f"{nom}.json").read_text(encoding="utf-8"))


def schema(**decisions):
    return mld.construire(lire("dictionnaire"), lire("regles"), lire("mcd"), {**lire("decisions"), **decisions})


@pytest.fixture
def base():
    contexte = mysql.base_jetable()
    try:
        b = contexte.__enter__()
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    try:
        yield b
    finally:
        contexte.__exit__(None, None, None)


@pytest.fixture
def biblio(base):
    assert base.executer(mysql.generer(schema())) == []
    return base


PREP = ["INSERT INTO adherent (id, numero, nom) VALUES (1, 'A1', 'É')",
        "INSERT INTO livre (id, isbn, titre, prix, total) VALUES (1, 'I1', 'x', 1, 9), (2, 'I2', 'y', 1, 9)",
        "INSERT INTO pret (id, reference, date_pret, adherent_id) VALUES (1, 'P1', '2026-01-15', 1), "
        "(2, 'P2', '2026-01-15', 1), (3, 'P3', '2026-01-15', 1)",
        "INSERT INTO contenir (pret_id, livre_id, quantite) VALUES (1, 1, 1), (2, 1, 1), (3, 1, 1)"]
VALIDER_2 = "UPDATE pret SET statut = 'validé' WHERE id = 2"


def refuse(base, sql, *extrait):
    """La dernière instruction, et elle seule, est refusée, avec le message voulu."""
    r = base.jouer(PREP + sql)
    assert r and r[0] == len(PREP + sql) - 1, r
    for x in extrait:
        assert x in r[1]


def passe(base, *sql):
    assert base.jouer(PREP + list(sql)) is None


# --- plusieurs lignes : une seule fautive suffit à tout refuser ----------
@pytest.mark.parametrize("sql, extrait", [
    (["INSERT INTO pret (reference, date_pret, adherent_id, statut) VALUES ('P8', '2026-01-15', 1, 'brouillon'), "
      "('P9', '2026-01-15', 1, 'validé')"], "pret : valeur initiale"),
    ([VALIDER_2, "UPDATE pret SET statut = 'rendu'"], "pret : changement de statut"),
    ([VALIDER_2, "INSERT INTO recu (pret_id, montant) VALUES (1, 1), (2, 1)", "UPDATE recu SET statut = 'validé' WHERE pret_id = 2",
      "UPDATE pret SET statut = 'annulé'"], "interdit par recu"),
    ([VALIDER_2, "UPDATE pret SET remise = 5"], "pret : modification verrouillée"),
    (["DELETE FROM contenir", VALIDER_2, "DELETE FROM pret"], "pret : suppression verrouillée"),
    ([VALIDER_2, "INSERT INTO contenir (pret_id, livre_id, quantite) VALUES (1, 2, 1), (2, 2, 1)"], "contenir : ajout"),
    ([VALIDER_2, "UPDATE contenir SET quantite = 7"], "contenir : modification"),
    ([VALIDER_2, "DELETE FROM contenir"], "contenir : suppression"),
], ids=["transition-ins", "transition-upd", "interdit-si", "verrou-upd", "verrou-del", "lie-ins", "lie-upd", "lie-del"])
def test_plusieurs_lignes(biblio, sql, extrait):
    refuse(biblio, sql, extrait, "RG-001")


def test_plusieurs_lignes_permises(biblio):
    passe(biblio, "UPDATE pret SET statut = 'validé'", "UPDATE pret SET statut = 'rendu'")
    passe(biblio, VALIDER_2, "DELETE FROM contenir WHERE pret_id <> 2", "DELETE FROM pret WHERE id <> 2")


def test_ligne_deplacee_vers_ou_depuis_un_pret_verrouille(biblio):
    refuse(biblio, [VALIDER_2, "DELETE FROM contenir WHERE pret_id = 3",
                    "UPDATE contenir SET pret_id = 3 WHERE pret_id = 2"], "contenir")
    refuse(biblio, ["DELETE FROM contenir WHERE pret_id = 2", VALIDER_2,
                    "UPDATE contenir SET pret_id = 2 WHERE pret_id = 3"], "contenir")


# --- NULL et réécriture à l'identique ------------------------------------
def test_null_compte_dans_un_verrou(biblio):
    recu = "INSERT INTO recu (pret_id, montant, numero) VALUES (1, 1, NULL), (2, 1, 'N2')"
    valider = "UPDATE recu SET statut = 'validé'"
    refuse(biblio, [recu, valider, "UPDATE recu SET numero = 'N1' WHERE pret_id = 1"], "recu")
    refuse(biblio, [recu, valider, "UPDATE recu SET numero = NULL WHERE pret_id = 2"], "recu")
    passe(biblio, recu, valider, "UPDATE recu SET numero = numero, valide_le = NULL, montant = 1.00")


def test_verrou_voit_un_caractere_ignore_par_la_collation(biblio):
    refuse(biblio, [VALIDER_2, "UPDATE pret SET reference = CONCAT('P2', CHAR(1 USING utf8mb4)) WHERE id = 2"], "pret")


# --- accents et casse ----------------------------------------------------
@pytest.mark.parametrize("statut", ["valide", "Validé", "VALIDÉ", "validé "])
def test_accents_et_casse(biblio, statut):
    refuse(biblio, [f"UPDATE pret SET statut = '{statut}' WHERE id = 1"], "pret")


def test_check_seul_distingue_les_accents(biblio):
    refuse(biblio, ["INSERT INTO recu (pret_id, montant, statut) VALUES (1, 1, 'valide')"], "ck_recu_statut")


# --- cascade -------------------------------------------------------------
def cascade_vers_recu():
    return schema(suppressions=[{"association": "REL-003", "patte": "ENT-002", "action": "cascade"},
                                {"association": "REL-004", "action": "cascade"}])


def test_cascade_ne_contourne_pas_le_verrou_de_la_fille(base):
    mpd = cascade_vers_recu()
    assert base.executer(mysql.generer(mpd)) == []
    assert ecarts(attendu(mysql, mpd), base.lire()) == []
    recu = "INSERT INTO recu (pret_id, montant) VALUES (1, 1), (2, 1)"
    refuse(base, [recu, "UPDATE recu SET statut = 'validé' WHERE pret_id = 2", "DELETE FROM pret"],
           "pret : suppression interdite", "recu")
    passe(base, recu, "UPDATE recu SET statut = 'validé' WHERE pret_id = 2", "DELETE FROM pret WHERE id <> 2")
    # Le trigger de garde n'est pas annoncé par noms_triggers : son absence doit rester visible
    assert base.executer("DROP TRIGGER tr_pret_cascade;") == []
    assert any("tr_pret_cascade (absent)" in e for e in ecarts(attendu(mysql, mpd), base.lire()))


def test_cascade_a_deux_niveaux(base):
    mpd = cascade_vers_recu()
    pret = next(t for t in mpd["tables"] if t["nom"] == "pret")
    pret["cles_etrangeres"][0]["suppression"] = "cascade"
    pret["verrous"] = []
    assert base.executer(mysql.generer(mpd)) == []
    assert ecarts(attendu(mysql, mpd), base.lire()) == []
    recu = "INSERT INTO recu (pret_id, montant) VALUES (1, 1), (2, 1)"
    refuse(base, [recu, "UPDATE recu SET statut = 'validé' WHERE pret_id = 2", "DELETE FROM adherent"], "adherent")
    # contenir est verrouillé par un prêt qui disparaît lui-même : rien n'empêche la cascade
    passe(base, recu, VALIDER_2, "DELETE FROM adherent")


def test_cascade_en_boucle_refusee():
    mpd = cascade_vers_recu()
    t = next(t for t in mpd["tables"] if t["nom"] == "recu")
    t["cles_etrangeres"].append({**t["cles_etrangeres"][0], "nom": "fk_boucle", "table": "recu"})
    with pytest.raises(ValueError, match="boucle"):
        mysql.generer(mpd)


# --- concurrence ---------------------------------------------------------
def test_validation_en_cours_dans_une_autre_transaction(biblio):
    """L'ajout d'une ligne attend la validation du prêt au lieu de lire l'ancien statut."""
    for sql in PREP:
        assert biblio.executer(sql) == []
    nom = biblio._lignes("SELECT DATABASE()")[0][0]
    with mysql.base_jetable() as autre:     # sert seulement de seconde connexion
        assert autre.executer(f"USE {nom}; SET innodb_lock_wait_timeout = 1; START TRANSACTION; SELECT * FROM pret") == []
        biblio._cnx.begin()
        assert biblio.executer(VALIDER_2) == []
        ajout = "INSERT INTO contenir (pret_id, livre_id, quantite) VALUES (2, 2, 1)"
        with pytest.raises(Exception, match="Lock wait timeout"):
            autre.executer(ajout)
        biblio._cnx.commit()
        assert "ajout verrouillé" in autre.executer(ajout)[0]
        autre._cnx.rollback()


# --- types ---------------------------------------------------------------
def test_types_completes_par_un_check(biblio):
    e = "INSERT INTO exemplaire (rang, livre_id, ouverture) VALUES "
    passe(biblio, e + "(1, 1, '23:59:59'), (2, 1, NULL)")
    refuse(biblio, [e + "(1, 1, '24:00:00')"], "ct_exemplaire__ouverture")
    refuse(biblio, ["UPDATE livre SET visible = 2"], "ct_livre__visible")
    refuse(biblio, ["UPDATE livre SET total = 'abc'"])


def test_uuid_distincts_et_ordonnes(biblio):
    assert biblio.executer("INSERT INTO livre (id, isbn, titre, prix) VALUES (1, 'I1', 'x', 1);"
                           + "".join(f"INSERT INTO exemplaire (rang, livre_id) VALUES ({i}, 1), ({i + 1}, 1);"
                                     for i in range(1, 40, 2))) == []
    rangs = [r for r, in biblio._lignes("SELECT rang FROM exemplaire ORDER BY id")]
    assert rangs == list(range(1, 41))
    u = "0190a6b0-1111-7222-8333-444455556666"
    lu = biblio._lignes(f"SELECT BIN_TO_UUID({mysql.litteral(u, 'uuid')}, 1)")
    assert lu == [(u,)]


def test_textes_longs(base):
    """Unicité et index sur des colonnes que MySQL ne sait pas indexer entières."""
    mpd = schema()
    a = next(t for t in mpd["tables"] if t["nom"] == "adherent")
    for c in a["colonnes"]:
        if c["nom"] in ("numero", "nom", "email"):
            c["type"]["longueur"] = 5000 if c["nom"] == "numero" else 700
    a["index"].append({"nom": "ix_long", "colonnes": ["nom", "email", "numero"]})
    a["uniques"].append({"nom": "uq_long", "colonnes": ["nom", "email"], "ignore_nuls": True, "justifie_par": []})
    assert base.executer(mysql.generer(mpd)) == []
    assert ecarts(attendu(mysql, mpd), base.lire()) == []
    i = "INSERT INTO adherent (numero, nom, email) VALUES "
    assert base.jouer([i + "(CONCAT(REPEAT('é', 4999), 'a'), 'x', NULL), (CONCAT(REPEAT('é', 4999), 'b'), 'x', NULL)"]) is None
    assert base.jouer([i + "(REPEAT('é', 5000), 'x', NULL)", i + "(REPEAT('é', 5000), 'y', NULL)"])[0] == 1
    assert "ct_adherent__numero" in base.jouer([i + "(REPEAT('é', 5001), 'x', NULL)"])[1]


# --- comparaison structurelle --------------------------------------------
@pytest.mark.parametrize("sql, extrait", [
    ("ALTER TABLE pret MODIFY statut varchar(20) COLLATE utf8mb4_0900_ai_ci NOT NULL", "pret.colonnes.statut"),
    ("ALTER TABLE pret ALTER CHECK ck_pret_remise NOT ENFORCED", "pret.checks"),
    ("ALTER TABLE livre DROP CHECK ct_livre__visible", "livre.colonnes.visible"),
    ("CREATE INDEX zz ON pret (remise)", "pret.index"),
    ("ALTER TABLE pret DROP FOREIGN KEY fk_pret_adherent_id, DROP KEY ix_pret_adherent_id, "
     "ADD CONSTRAINT fk2 FOREIGN KEY (adherent_id) REFERENCES adherent (id)", "pret.index"),
    ("DROP TRIGGER tr_pret_statut_upd", "pret.triggers"),
])
def test_un_vrai_ecart_se_voit(biblio, sql, extrait):
    assert biblio.executer(sql) == []
    trouves = ecarts(attendu(mysql, schema()), biblio.lire())
    assert len(trouves) == 1 and trouves[0].startswith(extrait), trouves


def test_index_automatique_ignore(base):
    """Sans index déclaré, InnoDB crée le sien : ce n'est pas un écart."""
    mpd = schema()
    for t in mpd["tables"]:
        t["index"] = []
    assert base.executer(mysql.generer(mpd)) == []
    assert ecarts(attendu(mysql, mpd), base.lire()) == []


# --- découpage et client officiel ----------------------------------------
def test_decoupage():
    script = ("-- l'apostrophe ; ici\nSELECT 'a;$$', `b;`; # fin ;\nDELIMITER $$\nBEGIN\n  SELECT 'l''é\\'; x'; END$$\n"
              "delimiter ;\r\n/* ; */ SELECT 1")
    assert mysql.decouper(script) == ["SELECT 'a;$$', `b;`", "BEGIN\n  SELECT 'l''é\\'; x'; END", "SELECT 1"]


def test_noms_et_messages_longs(base):
    mpd = copy.deepcopy(schema())
    p = next(t for t in mpd["tables"] if t["nom"] == "pret")
    p["verrous"][0]["nom"] = "tr_" + "v" * 70
    p["verrous"][0]["justifie_par"] = [f"RG-{i:03}" for i in range(60)]
    p["commentaire"] = "l'état ; $$ \\ « validé »"
    assert base.executer(mysql.generer(mpd)) == []
    assert ecarts(attendu(mysql, mpd), base.lire()) == []
    refuse(base, [VALIDER_2, "UPDATE pret SET remise = 1"], "pret : modification verrouillée", "RG-000")


def test_script_accepte_par_le_client_mysql(base):
    """Le même script, joué par le client officiel, donne la même structure."""
    mpd = cascade_vers_recu()
    nom = base._lignes("SELECT DATABASE()")[0][0]
    r = subprocess.run(["docker", "exec", "-i", "sddm-mysql", "sh", "-c",
                        f'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" exec mysql -uroot {nom}'],
                       input=mysql.generer(mpd).encode(), capture_output=True, timeout=60)
    assert r.returncode == 0, r.stderr.decode()
    assert ecarts(attendu(mysql, mpd), base.lire()) == []
    refuse(base, ["INSERT INTO recu (pret_id, montant) VALUES (1, 1)", "UPDATE recu SET statut = 'validé'",
                  "DELETE FROM pret WHERE id = 1"], "pret : suppression interdite, recu est verrouillée")
