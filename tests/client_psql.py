"""Le vrai client psql, avec Docker ou avec PostgreSQL installé sur le poste."""
import os
import shutil
import subprocess

import pytest

ERREURS = {"sqlserver": r"^(?:Msg|Message) \d+", "postgresql": r"(?:ERROR|ERREUR) ?:", "mysql": r"^ERROR \d+"}   # le client parle la langue du poste


def psql(acces: dict, *options: str, base: str | None = None, entree: bytes | None = None) -> subprocess.CompletedProcess:
    args = ["psql", "-X", "-q", *options, "-U", acces["user"], "-d", base or acces["dbname"]]
    if shutil.which("psql"):
        cmd = [*args, "-h", acces["host"], "-p", str(acces["port"])]
        env = {**os.environ, "PGPASSWORD": acces["password"], "PGCLIENTENCODING": "UTF8"}
    elif shutil.which("docker"):
        cmd, env = ["docker", "exec", "-i", "sddm-postgresql", *args], None
    else:
        pytest.skip("client psql absent")
    return subprocess.run(cmd, input=entree, capture_output=True, timeout=120, env=env)


def lire(r: subprocess.CompletedProcess) -> str:
    return (r.stdout + r.stderr).decode("utf-8", "replace")
