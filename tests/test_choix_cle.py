"""La clé choisie au départ : numéro automatique, UUID, ou les deux. Sans réponse, rien ne change pour un projet d'avant."""
import json
import re
import shutil
import uuid
from pathlib import Path

import pytest

from moteur import neutre, preparation, remise, traduction
from moteur.commun import charger, empreintes
from moteur.dialectes import mysql

BASES = ["sqlserver", "postgresql", "mysql", "oracle"]
ATTENDU = {"numero": {"sqlserver": "BIGINT IDENTITY", "postgresql": "bigint NOT NULL GENERATED", "mysql": "AUTO_INCREMENT", "oracle": "AS IDENTITY"},
           "uuid": {"sqlserver": "NEWSEQUENTIALID", "postgresql": "uuid", "mysql": "UUID_TO_BIN", "oracle": "SYS_GUID"},
           "mixte": {"sqlserver": "NEWID()", "postgresql": "gen_random_uuid", "mysql": "UNHEX(CONCAT('4'", "oracle": "SYS_GUID"}}


@pytest.fixture
def projet(tmp_path):
    p = tmp_path / "projets" / "exemple"
    shutil.copytree(Path(__file__).parent / "donnees" / "exemple", p)
    for d in ("scripts", "sortie"):
        (p / d).mkdir()
    return p


def preparer(p, **k):
    return preparation.preparer(p, None, ",".join(BASES), None, None, False, **k)


@pytest.mark.parametrize("cle", ["numero", "uuid", "mixte"])
def test_la_cle_choisie_arrive_dans_chaque_script(projet, cle):
    (projet / "modele" / "decisions.json").unlink()
    preparer(projet, cle=cle)
    assert neutre.calculer(projet) == []
    assert charger(projet, "decisions")["cle_primaire"]["strategie"] == neutre.CLES[cle]
    assert not any("clé technique" in x for x in charger(projet, "decisions")["choix_par_defaut"]), "un choix demandé n'est pas « non demandé »"
    for b in BASES:
        assert ATTENDU[cle][b] in traduction.ecrire(neutre.schema(projet), b)[f"{b}.sql"], b


def test_changer_d_avis_garde_les_exceptions(projet):
    f = projet / "modele" / "decisions.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["cle_primaire"]["exceptions"] = {"ENT-001": "int_auto"}
    f.write_text(json.dumps(d), encoding="utf-8")
    preparer(projet, cle="uuid")
    assert charger(projet, "decisions")["cle_primaire"] == {"strategie": "uuid", "exceptions": {"ENT-001": "int_auto"}}


def test_sans_reponse_rien_ne_change(projet):
    """Un projet déjà validé garde son empreinte."""
    assert neutre.par_defaut(projet) is neutre.DECISIONS
    assert neutre.calculer(projet) == []
    avant = empreintes(projet)
    preparation.preparer(projet, None, None, None, None, False, essai="oui")
    assert neutre.calculer(projet) == [] and empreintes(projet) == avant


def test_les_uuid_qui_se_devinent_se_disent(projet):
    preparer(projet, cle="uuid")
    assert neutre.calculer(projet) == []
    dits = {b: " ".join(remise._non_garanti(b, remise.assembler(projet, b))) for b in BASES}
    assert all("se deviner" in dits[b] for b in ("sqlserver", "mysql", "oracle")) and "se deviner" not in dits["postgresql"]


def test_l_uuid_aleatoire_de_mysql_est_un_vrai_uuid_v4():
    """La formule, rejouée ici : MySQL n'est pas forcément installé. BIN_TO_UUID(x, 1) remet les trois premiers groupes à leur place."""
    import secrets
    assert re.sub(r"\s+", "", mysql.UUID_ALEATOIRE).count("RANDOM_BYTES") == 5
    for _ in range(200):
        h = ("4" + secrets.token_hex(2)[-3:] + secrets.token_hex(6) + "%X" % (8 + (secrets.token_bytes(1)[0] & 3)) + secrets.token_hex(2)[-3:] + secrets.token_hex(6))
        assert len(h) == 32
        u = uuid.UUID(h[8:16] + h[4:8] + h[:4] + h[16:])
        assert u.version == 4 and u.variant == uuid.RFC_4122


@pytest.mark.parametrize("base", ["postgresql", "sqlserver"])
@pytest.mark.parametrize("cle", ["uuid", "mixte"])
def test_essai_reel(projet, base, cle):
    preparer(projet, cle=cle)
    assert neutre.calculer(projet) == []
    mpd = traduction.plan(projet, base)
    r = traduction.essayer(mpd, base, traduction.ecrire(mpd, base), "")
    if r["verdict"] == "non_essaye":
        pytest.skip(r["raison"])
    assert r["verdict"] == "essaye", r
