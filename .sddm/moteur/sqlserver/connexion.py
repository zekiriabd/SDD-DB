"""Bases jetables sur l'instance LocalDB du projet, et exécution de scripts.

L'instance est une constante : aucune fonction ne permet d'en choisir une autre.

    with base_jetable() as base:
        erreurs = executer_script(base, script)
        structure = lire_structure(base)        # voir lecture.py
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pyodbc

from moteur.dialectes.base import AUCUNE_LIGNE, sans_effet

INSTANCE = r"(localdb)\SddModelisation"
PREFIXE = "jetable_"

_NOM_JETABLE = re.compile(re.escape(PREFIXE) + r"[0-9a-f]{32}")
_PILOTES = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server")

# Sans pool, fermer une connexion libère vraiment la base et l'état de session.
pyodbc.pooling = False


def _ouvrir(base: str) -> pyodbc.Connection:
    pilote = next((p for p in _PILOTES if p in pyodbc.drivers()), None)
    if pilote is None:
        raise RuntimeError("Pilote ODBC 17 ou 18 pour SQL Server introuvable")
    return pyodbc.connect(
        f"DRIVER={{{pilote}}};SERVER={INSTANCE};DATABASE={base};"
        "Trusted_Connection=yes;TrustServerCertificate=yes",
        autocommit=True,
        timeout=60,  # LocalDB peut devoir démarrer
    )


def connecter(base: str) -> pyodbc.Connection:
    """Ouvre une base jetable. Tout autre nom est refusé, donc aussi toute
    tentative d'injecter un autre SERVER dans la chaîne de connexion."""
    if not _NOM_JETABLE.fullmatch(base):
        raise ValueError(f"Base refusée, seules les bases jetables sont admises : {base!r}")
    return _ouvrir(base)


@contextmanager
def base_jetable() -> Iterator[str]:
    """Crée une base au nom unique, rend ce nom, et la supprime dans tous les cas."""
    base = PREFIXE + uuid.uuid4().hex
    try:
        _executer_sur_master(f"CREATE DATABASE [{base}]")
        yield base
    finally:
        # SINGLE_USER coupe les connexions que l'appelant aurait laissées ouvertes.
        _executer_sur_master(
            f"IF DB_ID('{base}') IS NOT NULL BEGIN "
            f"ALTER DATABASE [{base}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
            f"DROP DATABASE [{base}]; END"
        )


def _executer_sur_master(sql: str) -> None:
    connexion = _ouvrir("master")
    try:
        _executer_lot(connexion, sql)
    finally:
        connexion.close()


def _executer_lot(connexion: pyodbc.Connection, sql: str) -> None:
    curseur = connexion.cursor()
    curseur.execute(sql)
    # Une erreur après la première instruction n'apparaît qu'en avançant.
    while curseur.nextset():
        pass


def executer_script(base: str, script: str) -> list[dict[str, Any]]:
    """Exécute le script lot par lot et rend les erreurs SQL (liste vide si tout passe).

    Comme sqlcmd, un lot en erreur n'empêche pas les suivants. Seule la première
    erreur d'un lot est rendue. `ligne` est la première ligne du lot.
    """
    erreurs: list[dict[str, Any]] = []
    numero = ligne = 0

    def signaler(sqlstate: str | None, message: str) -> None:
        erreurs.append({"lot": numero, "ligne": ligne,
                        "sqlstate": sqlstate, "message": message})

    connexion = connecter(base)
    try:
        for numero, (ligne, lot) in enumerate(decouper_lots(script), start=1):
            try:
                _executer_lot(connexion, lot)
            except pyodbc.Error as exc:
                signaler(str(exc.args[0]), str(exc.args[-1]))
            # Information tenue par le pilote : pas de requête, donc fiable après NOEXEC.
            if connexion.getinfo(pyodbc.SQL_DATABASE_NAME) != base:
                signaler(None, "Le script a changé de base (USE) : exécution arrêtée")
                return erreurs
        # Une transaction non validée serait annulée à la fermeture, sans bruit.
        curseur = connexion.cursor()
        curseur.execute("SET NOEXEC OFF")
        if curseur.execute("SELECT @@TRANCOUNT").fetchval():
            signaler(None, "Le script laisse une transaction ouverte : elle est annulée")
        return erreurs
    finally:
        connexion.close()


def jouer(base: str, instructions: list[str]) -> tuple[int, str] | None:
    """Joue les instructions dans une transaction toujours annulée. Rend
    (indice, message) de la première en échec, sinon None."""
    connexion = connecter(base)
    try:
        connexion.autocommit = False
        for indice, sql in enumerate(instructions):
            try:
                curseur = connexion.cursor()
                lignes = curseur.execute(sql).rowcount
                while curseur.nextset():
                    pass
            except pyodbc.Error as exc:
                return indice, str(exc.args[-1])
            if sans_effet(sql, lignes):
                return indice, AUCUNE_LIGNE
        return None
    finally:
        connexion.rollback()
        connexion.close()


def decouper_lots(script: str) -> list[tuple[int, str]]:
    """Découpe sur les GO seuls sur leur ligne, hors chaînes, identifiants
    délimités et commentaires. Rend (première ligne, texte) par lot non vide."""
    lots: list[tuple[int, str]] = []
    courant: list[str] = []
    debut = 1
    fermant = ""      # délimiteur attendu : ', " ou ]
    profondeur = 0    # les commentaires /* */ s'imbriquent en T-SQL

    def clore() -> None:
        texte = "\n".join(courant)
        if texte.strip():
            lots.append((debut, texte))

    for numero, ligne in enumerate(script.split("\n"), start=1):
        if not fermant and not profondeur and ligne.strip().upper() == "GO":
            clore()
            courant, debut = [], numero + 1
            continue
        courant.append(ligne)
        position = 0
        while True:
            if profondeur:
                motif = r"/\*|\*/"
            elif fermant:
                f = re.escape(fermant)
                motif = f"{f}{f}|{f}"
            else:
                motif = r"/\*|--|['\"\[]"
            trouve = re.compile(motif).search(ligne, position)
            if trouve is None:
                break
            position = trouve.end()
            jeton = trouve.group()
            if jeton == "/*":
                profondeur += 1
            elif jeton == "*/":
                profondeur -= 1
            elif jeton == "--":
                break
            elif not fermant:
                fermant = "]" if jeton == "[" else jeton
            elif jeton == fermant:    # un délimiteur doublé est un échappement
                fermant = ""
    clore()
    return lots
