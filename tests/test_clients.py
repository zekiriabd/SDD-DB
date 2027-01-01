"""Le script et le fichier de cas livrés se rejouent dans le client officiel : autant d'erreurs que de cas refusés."""
import json
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

import pytest

from client_psql import ERREURS, lire, psql
from moteur import dialectes, exemples, mld
from moteur.dialectes import conteneur
from moteur.dialectes.base import BaseIndisponible

X = Path(__file__).parent / "exemple"
DICO, REGLES, MCD, DEC, CAS = (json.loads((X / f"{n}.json").read_text(encoding="utf-8"))
                               for n in ("dictionnaire", "regles", "mcd", "decisions", "exemples"))


def lancer(args, entree=None, acces=None):
    if isinstance(args, str):
        return lire(psql(acces, "-c", args, base="postgres"))
    r = subprocess.run(args, input=entree, capture_output=True, timeout=60)
    return (r.stdout + r.stderr).decode("utf-8", "replace")


@pytest.mark.parametrize("nom, erreur", ERREURS.items(), ids=list(ERREURS))
def test_rejouer_dans_le_client(nom, erreur):
    d = dialectes.charger(nom)
    mpd = mld.construire(DICO, REGLES, MCD, DEC)
    schema, cas = d.generer(mpd), exemples.script(d, exemples.instructions(d, mpd, CAS))
    base = f"jetable_{uuid.uuid4().hex}"
    try:
        with d.base_jetable() as neuve:      # démarre le serveur si besoin
            acces = getattr(neuve, "acces", None)
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
    if nom == "sqlserver":
        cmd = ["sqlcmd", "-S", r"(localdb)\SddModelisation", "-E"]
        creer, supprimer = [*cmd, "-Q", f"CREATE DATABASE {base}"], [*cmd, "-Q", f"DROP DATABASE {base}"]

        def jouer(script):
            with tempfile.TemporaryDirectory() as t:
                f = Path(t) / "s.sql"
                f.write_text(script, encoding="utf-8")
                return lancer([*cmd, "-d", base, "-i", str(f)])
    elif nom == "postgresql":
        creer, supprimer = f"CREATE DATABASE {base}", f"DROP DATABASE {base}"

        def jouer(script):
            return lire(psql(acces, base=base, entree=script.encode()))
    else:
        sh = ["docker", "exec", "-i", "sddm-mysql", "sh", "-c"]
        cli = 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot --force '
        creer, supprimer = [*sh, f'{cli} -e "CREATE DATABASE {base}"'], [*sh, f'{cli} -e "DROP DATABASE {base}"']

        def jouer(script):
            return lancer([*sh, cli + base], script.encode())
    lancer(creer, acces=acces)
    try:
        assert not re.findall(erreur, jouer(schema), re.M)
        sortie = jouer(cas)
        refus = sum(c["attendu"] == "refuse" for c in CAS["cas"])
        assert len(re.findall(erreur, sortie, re.M)) == refus, sortie
    finally:
        lancer(supprimer, acces=acces)
