"""Serveur d'essai privé, lancé avec les programmes déjà installés, quand Docker manque.

Il a son propre dossier de données, temporaire, un port libre sur 127.0.0.1 et un mot de passe tiré au hasard. Il s'arrête et son dossier s'efface à la
fin de la commande. Le serveur installé sur la machine n'est jamais contacté, ni ses données lues : seuls ses programmes servent. Rien n'est téléchargé.
"""
from __future__ import annotations

import atexit
import glob
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from moteur.dialectes.base import BaseIndisponible

PROGRAMMES = {"postgresql": ("initdb", "pg_ctl"), "mysql": ("mysqld",), "mongodb": ("mongod",), "dynamodb": ("DynamoDBLocal.jar",),
              "firestore": ("cloud-firestore-emulator*.jar",)}
JAVA = ("dynamodb", "firestore")     # émulateurs officiels, lancés par Java
DOSSIERS = {
    "postgresql": (r"C:\Program Files\PostgreSQL\*\bin", "/usr/lib/postgresql/*/bin", "/opt/homebrew/opt/postgresql*/bin", "/usr/local/opt/postgresql*/bin"),
    "mysql": (r"C:\Program Files\MySQL\MySQL Server *\bin", "/usr/sbin", "/opt/homebrew/opt/mysql*/bin", "/usr/local/mysql*/bin"),
    "mongodb": (r"C:\Program Files\MongoDB\Server\*\bin", "/opt/homebrew/opt/mongodb*/bin"),
    "mongosh": (r"C:\Program Files\mongosh", os.path.expandvars(r"%LOCALAPPDATA%\Programs\mongosh")),
    "dynamodb": (),
    "firestore": (str(Path.home() / ".cache" / "firebase" / "emulators"),),       # là où firebase-tools le range
}
VARIABLE = "SDDM_SERVEURS"      # un dossier de programmes décompressés, un sous-dossier par base : seulement si l'utilisateur le donne
DELAI = 60


def _recent(dossier: str) -> list[int]:
    return [int(x) for x in "".join(c if c.isdigit() else " " for c in dossier).split()]


def trouver(genre: str, programme: str) -> str | None:
    """Chemin du programme : le dossier donné, puis les emplacements habituels, le plus récent d'abord, puis le PATH."""
    fichier = programme if "." in programme or os.name != "nt" else f"{programme}.exe"
    if donne := os.environ.get(VARIABLE):
        if f := next((x for x in sorted((Path(donne) / genre).rglob(fichier)) if x.is_file()), None):
            return str(f)
    for d in sorted((d for motif in DOSSIERS[genre] for d in glob.glob(motif)), key=_recent, reverse=True):
        if f := max(Path(d).glob(fichier), key=lambda x: _recent(x.name), default=None):
            return str(f)
    return shutil.which(programme)


def present(genre: str) -> bool:
    return all(trouver(genre, p) for p in PROGRAMMES[genre]) and (genre not in JAVA or shutil.which("java") is not None)


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _joue(*commande: str) -> None:
    r = subprocess.run(commande, capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode:
        raise BaseIndisponible(f"{Path(commande[0]).stem} a échoué : {(r.stderr or r.stdout).decode(errors='replace').strip()[-300:]}")


def _commande(genre: str, ici: Path, port: int, mdp: str) -> tuple[list[str], Path]:
    """Prépare les données, puis rend (commande du serveur, dossier où la lancer)."""
    donnees, prog = ici / "donnees", trouver(genre, PROGRAMMES[genre][-1])
    secret = ici / "secret"
    if genre == "postgresql":
        secret.write_text(mdp, encoding="ascii")
        _joue(trouver(genre, "initdb"), "-D", str(donnees), "-U", "postgres", "-A", "scram-sha-256", f"--pwfile={secret}", "-E", "UTF8", "--locale=C", "--no-sync")
        with open(donnees / "postgresql.conf", "a", encoding="ascii") as f:
            f.write(f"\nport = {port}\nlisten_addresses = '127.0.0.1'\nunix_socket_directories = ''\nfsync = off\n")
        return [prog, "start", "-W", "-D", str(donnees), "-l", str(ici / "journal")], ici        # il se retire lui-même les droits d'administrateur
    if genre == "mysql":
        _joue(prog, "--no-defaults", "--initialize-insecure", f"--datadir={donnees}")
        secret.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{mdp}';\n", encoding="ascii")
        return [prog, "--no-defaults", f"--datadir={donnees}", f"--port={port}", "--bind-address=127.0.0.1", f"--init-file={secret.as_posix()}", "--mysqlx=OFF",
                "--skip-log-bin", "--innodb-buffer-pool-size=64M", "--performance-schema=OFF", "--no-monitor" if os.name == "nt" else f"--socket={ici / 's'}"], ici     # sous Windows, un second processus survivrait à l'arrêt
    if genre == "mongodb":
        donnees.mkdir()
        return [prog, "--dbpath", str(donnees), "--port", str(port), "--bind_ip", "127.0.0.1", "--auth"], ici
    if genre == "firestore":    # en anglais : en français, l'émulateur s'arrête sur ses propres messages (constaté, 1.19.8)
        return [shutil.which("java"), "-Duser.language=en", "-Duser.country=US", "-jar", prog, "--host", "127.0.0.1", "--port", str(port)], ici
    return [shutil.which("java"), "-Djava.library.path=DynamoDBLocal_lib", "-jar", Path(prog).name, "-inMemory", "-disableTelemetry", "-port", str(port)], Path(prog).parent


def _utilisateur_mongodb(port: int, mdp: str) -> None:
    """Le premier compte se crée depuis la machine même, tant qu'il n'y en a aucun."""
    import pymongo
    with pymongo.MongoClient("127.0.0.1", port, serverSelectionTimeoutMS=3000) as x:
        x.admin.command("createUser", "root", pwd=mdp, roles=["root"])


def demarrer(genre: str, essai: Callable[[int, str], None]) -> tuple[int, str]:
    """(port, mot de passe) du serveur prêt. `essai` ouvre et ferme une connexion ; toute exception veut dire « pas encore prêt »."""
    ici, port, mdp = Path(tempfile.mkdtemp(prefix=f"sddm-{genre}-")), _port(), secrets.token_hex(12)
    serveur: list[subprocess.Popen] = []

    def finir() -> None:
        if genre == "postgresql" and serveur:
            subprocess.run([commande[0], "stop", "-D", str(ici / "donnees"), "-m", "immediate"], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
        for p in serveur:
            p.terminate()
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()
        for _ in range(20):     # Windows garde un instant les fichiers d'un programme qui vient de s'arrêter
            shutil.rmtree(ici, ignore_errors=True)
            if not ici.exists():
                return
            time.sleep(0.25)

    atexit.register(finir)
    commande, dossier = _commande(genre, ici, port, mdp)
    with open(ici / ("lanceur" if genre == "postgresql" else "journal"), "wb") as journal:
        serveur.append(subprocess.Popen(commande, cwd=dossier, stdin=subprocess.DEVNULL, stdout=journal, stderr=subprocess.STDOUT))
    fin, compte, derniere = time.monotonic() + DELAI, genre != "mongodb", None
    while time.monotonic() < fin and not serveur[0].poll():     # pg_ctl rend la main, avec 0, dès que le serveur est lancé
        try:
            if not compte:
                _utilisateur_mongodb(port, mdp)
                compte = True
            essai(port, mdp)
            return port, mdp
        except Exception as exc:  # noqa: BLE001 : le serveur démarre encore
            derniere = exc
            time.sleep(0.3)
    dit = " ".join(f.read_text(encoding="utf-8", errors="replace").strip()[-300:] for f in (ici / "lanceur", ici / "journal") if f.is_file())
    raise BaseIndisponible(f"le serveur d'essai {genre} ne démarre pas : {dit or derniere}")
