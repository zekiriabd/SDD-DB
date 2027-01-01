"""Conteneurs Docker jetables pour les tests. Ne touche qu'aux conteneurs étiquetés `sddm=1`.

Les données restent en mémoire (tmpfs) : rien ne s'accumule sur le disque. Aucune image n'est
téléchargée ici : sans Docker ou sans l'image, un serveur installé sur la machine prête ses programmes
(`local`) ; sinon, la base est déclarée indisponible.
"""
from __future__ import annotations

import json
import secrets
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass

from moteur.dialectes import local
from moteur.dialectes.base import BaseIndisponible

LOCAL = "local"      # nom d'un « conteneur » qui est en fait un serveur privé

@dataclass(frozen=True)
class Conteneur:
    nom: str
    port: int
    mot_de_passe: str


_PRETS: dict[str, Conteneur] = {}      # serveurs privés déjà lancés par cette commande


def _docker(*args: str, delai: int = 60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=delai)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise BaseIndisponible(f"Docker ne répond pas ({type(exc).__name__})") from exc


def manque(image: str) -> str:
    """Ce qui empêche un essai dans Docker, ou une chaîne vide."""
    try:
        if _docker("info", "--format", "{{.ServerVersion}}", delai=20).returncode != 0:
            return "Docker n'est pas démarré"
        return "" if _docker("image", "inspect", image, delai=20).returncode == 0 else f"image Docker absente : docker pull {image}"
    except BaseIndisponible as exc:
        return str(exc)


def demarrer(nom: str, image: str, port: int, variable: str, essai: Callable[[Conteneur], None], **options) -> Conteneur:
    """Docker d'abord ; à défaut, les programmes installés sur la machine."""
    if nom in local.PROGRAMMES and (pb := manque(image)):
        if not local.present(nom):
            raise BaseIndisponible(f"{pb} ; et aucun serveur {nom} n'est installé sur cette machine")
        if c := _PRETS.get(nom):        # un seul serveur par commande, comme avec Docker : chaque essai y crée sa propre base
            try:
                essai(c)
                return c
            except Exception:  # noqa: BLE001 : il s'est arrêté, un autre le remplace
                del _PRETS[nom]
        ici, mdp = local.demarrer(nom, lambda p, m: essai(Conteneur(LOCAL, p, m)))
        _PRETS[nom] = Conteneur(LOCAL, ici, mdp)
        return _PRETS[nom]
    return _conteneur(nom, image, port, variable, essai, **options)


def _conteneur(nom: str, image: str, port: int, variable: str, essai: Callable[[Conteneur], None], *,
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

