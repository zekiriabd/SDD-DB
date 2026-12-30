"""Bases proposées au départ. Toutes suivent le même chemin : l'agent écrit le script, le moteur le compare au schéma neutre."""
from __future__ import annotations

import re

from moteur.commun import ErreurProjet

SQL = {"sqlserver": "SQL Server", "postgresql": "PostgreSQL", "mysql": "MySQL", "mariadb": "MariaDB", "oracle": "Oracle", "sqlite": "SQLite",
       "bigquery": "BigQuery", "snowflake": "Snowflake", "redshift": "Redshift", "databricks": "Databricks"}
NOSQL = {"mongodb": "MongoDB", "firestore": "Firestore", "dynamodb": "DynamoDB", "cassandra": "Cassandra"}
FAMILLES = {"mongodb": "document", "firestore": "document", "dynamodb": "cle_valeur", "cassandra": "cle_valeur"}
# Déclarées mais pas appliquées : la base accepte une ligne qui les enfreint.
NON_APPLIQUE = {"bigquery": ("clés primaires", "clés étrangères", "unicités", "contrôles"), "snowflake": ("clés primaires", "clés étrangères", "unicités", "contrôles"),
                "redshift": ("clés primaires", "clés étrangères", "unicités", "contrôles"), "databricks": ("clés primaires", "clés étrangères", "unicités")}
AUTRE = re.compile(r"autre-(sql|nosql):([a-z0-9][a-z0-9-]*)")


def liste() -> list[str]:
    noms = [f"{k} ({v})" for k, v in {**SQL, **NOSQL}.items()]
    return noms + ["autre-sql:<nom>", "autre-nosql:<nom>"]


def nom(base: str) -> str:
    m = AUTRE.fullmatch(base)
    return m[2] if m else {**SQL, **NOSQL}[base]


def fichier(base: str) -> str:
    """Nom du script, sans extension."""
    m = AUTRE.fullmatch(base)
    return m[2] if m else base


def est_sql(base: str) -> bool:
    m = AUTRE.fullmatch(base)
    return m[1] == "sql" if m else base in SQL


def lire(choix: str) -> list[str]:
    out = list(dict.fromkeys(x.strip().lower() for x in choix.split(",") if x.strip()))
    if faux := [x for x in out if x not in SQL and x not in NOSQL and not AUTRE.fullmatch(x)]:
        raise ErreurProjet(f"base inconnue : {', '.join(faux)} ; possibles : {', '.join(liste())}")
    if not out:
        raise ErreurProjet("choisis au moins une base")
    if len({fichier(x) for x in out}) < len(out):
        raise ErreurProjet("deux bases auraient le même nom de script")
    return out


def cadrer(choix: str) -> dict:
    """Ce que le choix change au cadrage. Dès qu'une base est SQL, le schéma neutre est fait de tables ; sinon, de documents."""
    voulues = lire(choix)
    if any(map(est_sql, voulues)):
        return {"bases": voulues, "type_base": "relationnelle"}
    return {"bases": voulues, "type_base": "nosql", "famille": next((FAMILLES[x] for x in voulues if x in FAMILLES), "document")}
