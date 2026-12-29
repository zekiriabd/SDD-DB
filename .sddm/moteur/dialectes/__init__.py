"""Un module par base relationnelle. Contrat commun : voir base.py. Bases NoSQL : voir ../dialectes_documents."""
from __future__ import annotations

import importlib
from types import ModuleType

RELATIONNELS = ("sqlserver", "postgresql", "mysql", "oracle")
NOSQL = {"mongodb": "MongoDB", "firestore": "Firestore", "dynamodb": "DynamoDB", "elasticsearch": "Elasticsearch"}
# Bases connues de chaque famille. « autre » : graphe, colonnes larges, séries temporelles, cache…
FAMILLES = {"document": ("mongodb", "firestore"), "cle_valeur": ("dynamodb",), "recherche": ("elasticsearch",), "autre": ()}


def charger(nom: str) -> ModuleType:
    if nom not in RELATIONNELS:
        raise ValueError(f"base relationnelle non prise en charge : {nom}")
    return importlib.import_module(f"moteur.dialectes.{nom}")


def garanties(nom: str | None) -> dict[str, str] | None:
    """Table `GARANTIES` du traducteur : ce que la base tient elle-même. None sans traducteur : rien n'est établi."""
    from moteur import dialectes_documents      # il se sert de `dialectes.base`
    module = dialectes_documents.charger(nom)
    return None if module is None else getattr(module, "GARANTIES", {})
