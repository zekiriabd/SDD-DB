"""Conteneurs Docker jetables pour les tests. Ne touche qu'aux conteneurs étiquetés `sddm=1`.

Les données restent en mémoire (tmpfs) : rien ne s'accumule sur le disque. Aucune image n'est
téléchargée ici : sans l'image, la base est déclarée indisponible.
"""
from __future__ import annotations

import json
import secrets
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from moteur.dialectes.base import BaseIndisponible


@dataclass(frozen=True)
class Conteneur:
    nom: str
    port: int
    mot_de_passe: str


def _docker(*args: str, delai: int = 60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=delai)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise BaseIndisponible(f"Docker ne répond pas ({type(exc).__name__})") from exc


def demarrer(nom: str, image: str, port: int, variable: str, essai: Callable[[Conteneur], None], *,
             env: dict[str, str] | None = None, tmpfs: str | None = None, memoire: str = "1g",
             commande: tuple[str, ...] = (), delai: int = 90) -> Conteneur:
    """Démarre ou réutilise le conteneur `sddm-<nom>`.

    `variable` : variable d'environnement qui porte le mot de passe, tiré au hasard à la création.
    `essai` : ouvre et ferme une connexion ; toute exception veut dire « pas encore prêt ».
    """
    complet = f"sddm-{nom}"
    r = _docker("inspect", complet)
    if r.returncode == 0:
        infos = json.loads(r.stdout)[0]
        if infos["Config"]["Labels"].get("sddm") != "1":
            raise BaseIndisponible(f"un conteneur {complet} existe sans l'étiquette sddm=1 : je n'y touche pas")
        if not infos["State"]["Running"]:
            _docker("rm", "-f", complet)
            r = None
    else:
        r = None
    if r is None:
        if _docker("info", "--format", "{{.ServerVersion}}").returncode != 0:
            raise BaseIndisponible("Docker n'est pas démarré")
        if _docker("image", "inspect", image).returncode != 0:
            raise BaseIndisponible(f"image Docker absente : docker pull {image}")
        args = ["run", "-d", "--rm", "--name", complet, "--label", "sddm=1", "--memory", memoire,
                "-p", f"127.0.0.1::{port}", "-e", f"{variable}={secrets.token_hex(12)}Aa1"]
        for k, v in (env or {}).items():
            args += ["-e", f"{k}={v}"]
        if tmpfs:
            args += ["--tmpfs", tmpfs]
        lance = _docker(*args, image, *commande)
        if lance.returncode != 0:
            raise BaseIndisponible(f"{complet} ne démarre pas : {lance.stderr.strip()[:300]}")
        infos = json.loads(_docker("inspect", complet).stdout)[0]
    mdp = next(e.split("=", 1)[1] for e in infos["Config"]["Env"] if e.startswith(variable + "="))
    c = Conteneur(complet, int(infos["NetworkSettings"]["Ports"][f"{port}/tcp"][0]["HostPort"]), mdp)
    fin, derniere = time.monotonic() + delai, None
    while time.monotonic() < fin:
        try:
            essai(c)
            return c
        except Exception as exc:  # noqa: BLE001 : la base démarre encore
            derniere = exc
            time.sleep(0.5)
    raise BaseIndisponible(f"{complet} n'est pas prêt après {delai} s : {derniere}")


def arreter(nom: str) -> None:
    r = _docker("inspect", "-f", '{{index .Config.Labels "sddm"}}', f"sddm-{nom}")
    if r.stdout.strip() == "1":
        _docker("rm", "-f", f"sddm-{nom}")
