"""Comportements propres à SQL Server : instructions multi-lignes, NULL, casse, cascade, sqlcmd."""
import copy
import shutil
import subprocess

import pyodbc
import pytest

from moteur.commun import ErreurProjet
from moteur.dialectes import sqlserver as d
from moteur.dialectes.base import attendu, ecarts
from moteur.sqlserver import connexion as cx
from test_dialectes import schema_neutre

UUID = {"cle_primaire": {"strategie": "uuid", "exceptions": {}}}
PREPARATION = [
    "INSERT INTO adherent (numero, nom) VALUES (N'A1', N'L''Été')",
    "INSERT INTO livre (isbn, titre, prix, total) VALUES (N'I1', N'Un', 1, 9), (N'I2', N'Deux', 1, 9)",
    "INSERT INTO pret (reference, date_pret, adherent_id) SELECT v.r, '2026-01-15', a.id "
    "FROM adherent a CROSS JOIN (VALUES (N'P1'), (N'P2'), (N'P3')) v(r)",
    "INSERT INTO contenir (pret_id, livre_id, quantite) SELECT p.id, l.id, 1 "
    "FROM pret p CROSS JOIN livre l WHERE l.isbn = N'I1'",
    "INSERT INTO recu (numero, montant, pret_id) SELECT CASE reference WHEN N'P1' THEN N'n1' END, 5, id FROM pret",
]
VALIDER_P1 = "UPDATE pret SET statut = N'validé' WHERE reference = N'P1'"
VALIDER_RECUS = "UPDATE recu SET statut = N'validé'"


def _table(mpd, nom):
    return next(t for t in mpd["tables"] if t["nom"] == nom)


@pytest.fixture(scope="module", params=[{}, UUID], ids=["numero", "uuid"])
def base(request):
    with d.base_jetable() as b:
        assert b.executer(d.generer(schema_neutre(**request.param))) == []
        yield b


def _accepte(base, *sql):
    assert base.jouer(PREPARATION + list(sql)) is None


def _refuse(base, message, *sql):
    r = base.jouer(PREPARATION + list(sql))
    assert r is not None, "aurait dû être refusé"
    assert r[0] == len(PREPARATION) + len(sql) - 1 and message in r[1], r


# Transitions

def test_transition_multi_lignes(base):
    _accepte(base, "UPDATE pret SET statut = N'validé'", "UPDATE pret SET statut = N'rendu'")
    _refuse(base, "pret : passage de statut non permis (RG-001)", VALIDER_P1, "UPDATE pret SET statut = N'rendu'")


def test_statuts_differents_dans_une_instruction(base):
    _accepte(base, VALIDER_P1, "UPDATE pret SET statut = CASE reference WHEN N'P1' THEN N'rendu' ELSE N'validé' END")
    # Chaque ancien et chaque nouveau statut existe ; c'est l'appariement par ligne qui est fautif.
    _refuse(base, "passage de statut", VALIDER_P1,
            "UPDATE pret SET statut = CASE reference WHEN N'P1' THEN N'brouillon' ELSE N'rendu' END")


def test_etat_initial_multi_lignes(base):
    sql = ("INSERT INTO pret (reference, date_pret, adherent_id, statut) SELECT v.r, '2026-01-15', a.id, v.s "
           "FROM adherent a CROSS JOIN (VALUES (N'P8', N'brouillon'), (N'P9', N'{}')) v(r, s)")
    _accepte(base, sql.format("brouillon"))
    _refuse(base, "pret : statut initial non permis", sql.format("validé"))


def test_interdit_si_multi_lignes(base):
    _accepte(base, "UPDATE pret SET statut = N'annulé'")
    _refuse(base, "interdit par recu", "UPDATE recu SET statut = N'validé' WHERE numero IS NOT NULL",
            "UPDATE pret SET statut = N'annulé'")


def test_changement_de_cle_ne_contourne_pas_les_transitions():
    with d.base_jetable() as b:
        assert b.executer(d.generer(schema_neutre(**UUID))) == []
        libre = ["DELETE FROM recu", "DELETE FROM contenir"]
        _accepte(b, *libre, "UPDATE pret SET id = NEWID()")
        _accepte(b, *libre, "UPDATE pret SET id = NEWID(), statut = N'validé'")
        _refuse(b, "passage de statut", *libre, "UPDATE pret SET id = NEWID(), statut = N'rendu'")


# Verrou sur la ligne elle-même

def test_verrou_multi_lignes(base):
    _accepte(base, "UPDATE pret SET remise = 1")
    _refuse(base, "pret : ligne verrouillée par statut", VALIDER_P1, "UPDATE pret SET remise = 1")
    _refuse(base, "ligne verrouillée", "UPDATE recu SET statut = N'validé' WHERE numero IS NOT NULL", "DELETE FROM recu")


@pytest.mark.parametrize("modification", [
    "numero = CASE WHEN numero IS NULL THEN N'n2' ELSE numero END",    # NULL -> valeur
    "numero = NULL",                                                   # valeur -> NULL
    "valide_le = '2026-01-15T10:00:00'",
    "numero = UPPER(numero)",
    "numero = numero + N' '",
])
def test_verrou_null_casse_et_espace_final(base, modification):
    filtre = " WHERE numero IS NULL" if modification.startswith(("numero = CASE", "valide_le")) else ""
    if "CASE" in modification:
        filtre += " AND pret_id = (SELECT id FROM pret WHERE reference = N'P2')"
    _refuse(base, "recu : ligne verrouillée par statut", VALIDER_RECUS, f"UPDATE recu SET {modification}{filtre}")


def test_valeur_reecrite_a_l_identique(base):
    _accepte(base, VALIDER_RECUS, "UPDATE recu SET numero = numero, valide_le = NULL, montant = 5, statut = N'validé'")


def test_verrou_binaire():
    """0x01 et 0x0100 sont égaux pour SQL Server : la longueur doit compter."""
    mpd = schema_neutre()
    t = _table(mpd, "recu")
    t["colonnes"].append({"nom": "image", "origine": None, "nullable": True, "auto": False, "defaut": None,
                          "commentaire": None, "type": {"base": "binaire", "longueur": None, "precision": None,
                                                        "echelle": None}})
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        image = "UPDATE recu SET image = 0x01"
        _accepte(b, image, VALIDER_RECUS, image)
        _refuse(b, "ligne verrouillée", image, VALIDER_RECUS, "UPDATE recu SET image = 0x0100")


# Verrou venant d'une ligne liée

def test_verrou_lie_multi_lignes(base):
    ajout = ("INSERT INTO contenir (pret_id, livre_id, quantite) SELECT p.id, l.id, 1 "
             "FROM pret p CROSS JOIN livre l WHERE l.isbn = N'I2'")
    for sql in (ajout, "UPDATE contenir SET quantite = 2", "DELETE FROM contenir"):
        _accepte(base, sql)
        _refuse(base, "contenir : ligne verrouillée par statut de pret (RG-001)", VALIDER_P1, sql)


def test_deplacer_une_ligne_depuis_ou_vers_un_parent_verrouille(base):
    vider = "DELETE FROM contenir WHERE pret_id = (SELECT id FROM pret WHERE reference = N'{}')"
    deplacer = ("UPDATE contenir SET pret_id = (SELECT id FROM pret WHERE reference = N'{}') "
                "WHERE pret_id = (SELECT id FROM pret WHERE reference = N'{}')")
    _accepte(base, vider.format("P3"), VALIDER_P1, deplacer.format("P3", "P2"))
    _refuse(base, "ligne verrouillée", vider.format("P3"), VALIDER_P1, deplacer.format("P3", "P1"))
    _refuse(base, "ligne verrouillée", vider.format("P1"), VALIDER_P1, deplacer.format("P1", "P2"))


# Cascade

def test_cascade_multi_lignes(base):
    _accepte(base, "DELETE FROM recu", "DELETE FROM pret",
             "IF EXISTS (SELECT 1 FROM contenir) THROW 50000, 'lignes restantes', 1")
    _refuse(base, "pret : ligne verrouillée", "DELETE FROM recu", VALIDER_P1, "DELETE FROM pret")


def test_cascade_d_un_parent_supprimable_malgre_le_verrou_des_lignes():
    mpd = schema_neutre()
    _table(mpd, "pret")["verrous"] = []
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        _refuse(b, "contenir : ligne verrouillée", VALIDER_P1, "DELETE FROM contenir")
        _accepte(b, "DELETE FROM recu", VALIDER_P1, "DELETE FROM pret")


# Divers

def test_instruction_sans_ligne(base):
    _accepte(base, VALIDER_P1, "SET NOCOUNT ON; UPDATE pret SET statut = N'rendu', remise = 3 WHERE 1 = 0",
             "SET NOCOUNT ON; UPDATE contenir SET quantite = 3 WHERE 1 = 0", "SET NOCOUNT ON; DELETE FROM recu WHERE 1 = 0",
             "INSERT INTO pret (reference, date_pret, statut, adherent_id) "
             "SELECT N'X', '2026-01-15', N'rendu', id FROM adherent WHERE 1 = 0")


def test_statut_dans_une_autre_casse_refuse(base):
    _refuse(base, "ck_pret_statut", "UPDATE pret SET statut = N'VALIDÉ'")


def test_jouer_annule_toujours(base):
    assert base.jouer(PREPARATION) is None
    assert base.jouer(["IF EXISTS (SELECT 1 FROM adherent) THROW 50000, 'reste', 1"]) is None


def test_verrou_lie_attend_le_parent_en_cours_de_validation():
    """Avec RCSI, une lecture simple verrait l'ancien statut et laisserait passer la suppression."""
    with d.base_jetable() as b:
        assert b.executer(d.generer(schema_neutre())) == []
        assert b.executer(f"ALTER DATABASE [{b.nom}] SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK IMMEDIATE") == []
        assert b.executer("\nGO\n".join(PREPARATION)) == []
        un, deux = cx.connecter(b.nom), cx.connecter(b.nom)
        try:
            un.autocommit = False
            un.execute(VALIDER_P1)
            deux.execute("SET LOCK_TIMEOUT 300")
            with pytest.raises(pyodbc.Error, match="1222"):
                deux.execute("DELETE FROM contenir")
        finally:
            un.rollback()
            un.close()
            deux.close()


def test_element_desactive_ou_filtre_modifie_signale():
    mpd = schema_neutre()
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        assert b.executer("DISABLE TRIGGER tr_pret_statut ON pret\nGO\nDROP INDEX uq_recu_numero ON recu;\n"
                          "CREATE UNIQUE INDEX uq_recu_numero ON recu (numero) WHERE numero > N'a'") == []
        pb = ecarts(attendu(d, mpd), b.lire())
        assert len(pb) == 2 and "pret.triggers" in pb[0] and "recu.uniques" in pb[1]


def test_unique_compose_ignore_les_nuls():
    mpd = schema_neutre()
    _table(mpd, "adherent")["uniques"].append(
        {"nom": "uq_nom_email", "colonnes": ["nom", "email"], "ignore_nuls": True, "justifie_par": []})
    ajout = "INSERT INTO adherent (numero, nom, email) VALUES (N'{}', N'X', {})"
    with d.base_jetable() as b:
        assert b.executer(d.generer(mpd)) == []
        assert ecarts(attendu(d, mpd), b.lire()) == []
        assert b.jouer([ajout.format(1, "NULL"), ajout.format(2, "NULL"), ajout.format(3, "N'e'")]) is None
        assert b.jouer([ajout.format(1, "N'e'"), ajout.format(2, "N'e'")])[0] == 1


# Ce que SQL Server ne sait pas faire

def _cascades(*paires):
    mpd = schema_neutre()
    modele = mpd["tables"][0]
    tables = {}
    for nom in sorted({n for p in paires for n in p}):
        t = tables[nom] = copy.deepcopy(modele)
        t.update(nom=nom, uniques=[], index=[], cles_etrangeres=[])
        t["cle_primaire"]["nom"] = f"pk_{nom}"
        t["colonnes"] = [t["colonnes"][0]]
    for n, (enfant, parent) in enumerate(paires):
        col = f"c{n}"
        tables[enfant]["colonnes"].append({**modele["colonnes"][-1], "nom": col})
        tables[enfant]["cles_etrangeres"].append(
            {"nom": f"fk_{n}", "colonnes": [col], "table": parent, "colonnes_cibles": ["id"],
             "suppression": "cascade", "origine": "REL-001"})
    return {**mpd, "tables": list(tables.values())}


@pytest.mark.parametrize("paires, permis", [
    ([("b", "a"), ("c", "b"), ("c", "d")], True),
    ([("a", "a")], False),
    ([("a", "b"), ("b", "a")], False),
    ([("b", "a"), ("b", "a")], False),
    ([("b", "a"), ("c", "a"), ("d", "b"), ("d", "c")], False),
])
def test_cascades_multiples_refusees_comme_par_le_moteur(paires, permis, monkeypatch):
    mpd = _cascades(*paires)
    if not permis:
        with pytest.raises(ErreurProjet, match="plusieurs chemins"):
            d.generer(mpd)
    monkeypatch.setattr(d, "_verifier", lambda _: None)
    with d.base_jetable() as b:
        erreurs = b.executer(d.generer(mpd))
    assert (erreurs == []) is permis and all("1785" in e or "1750" in e for e in erreurs)


def test_texte_trop_long_dans_un_index():
    mpd = schema_neutre()
    numero = _table(mpd, "adherent")["colonnes"][2]
    numero["type"]["longueur"] = 4001
    assert d.type_affiche(numero) == "nvarchar(max)"
    assert d.type_catalogue(numero) == "nvarchar(max) CHECK (datalength([numero])<=(8002))", "la longueur reste gardée"
    with pytest.raises(ErreurProjet, match="adherent.numero"):
        d.generer(mpd)


def test_defaut_impossible_a_convertir():
    mpd = schema_neutre()
    _table(mpd, "pret")["colonnes"][2]["defaut"] = {"valeur": "aujourd'hui"}
    with pytest.raises(ErreurProjet, match="pret.date_pret"):
        d.generer(mpd)


@pytest.mark.parametrize("valeur, base, sql", [
    (None, "texte", "NULL"), ("L'Été", "texte", "N'L''Été'"), ("", "texte", "N''"), (5, "texte", "N'5'"),
    (True, "booleen", "1"), ("non", "booleen", "0"), (20.01, "decimal", "20.01"), (1e-7, "decimal", "0.0000001"),
    ("0x0aFF", "binaire", "0x0aFF"), ("é", "binaire", "0xC3A9"), ("2026-01-15", "date", "N'2026-01-15'"),
])
def test_litteral(valeur, base, sql):
    assert d.litteral(valeur, base) == sql


# Client officiel

@pytest.mark.skipif(shutil.which("sqlcmd") is None, reason="sqlcmd absent")
def test_script_accepte_par_sqlcmd(tmp_path):
    """Fichier écrit comme par generation.py : UTF-8, fins de ligne LF."""
    piege = "l'é $(x)\nGO\n:r y"
    mpd = schema_neutre()
    adherent = _table(mpd, "adherent")
    adherent["commentaire"] = piege
    adherent["colonnes"][3]["defaut"] = {"valeur": piege}
    f = tmp_path / "schema.sql"
    f.write_text(d.generer(mpd), encoding="utf-8", newline="\n")
    with d.base_jetable() as b:
        r = subprocess.run(["sqlcmd", "-S", cx.INSTANCE, "-d", b.nom, "-E", "-b", "-I", "-i", str(f)],
                           capture_output=True, timeout=120)
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b"")
        assert ecarts(attendu(d, mpd), b.lire()) == []
        # Accents intacts et texte piégé conservé à l'identique.
        assert b.jouer(PREPARATION + [VALIDER_P1, "INSERT INTO adherent (numero) VALUES (N'A9')",
                                      f"IF NOT EXISTS (SELECT 1 FROM adherent WHERE nom = {d.litteral(piege, 'texte')} "
                                      f"AND LEN(nom) = {len(piege)}) THROW 50000, 'texte abîmé', 1"]) is None
