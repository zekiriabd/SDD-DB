"""Un module par base de documents. Contrat commun : voir base.py.

Déposer `<nom>.py` ici suffit : aucun fichier commun n'est à modifier.
"""
from __future__ import annotations

import importlib
from importlib.util import find_spec
from types import ModuleType

CONNUS = ("mongodb", "dynamodb", "firestore")


def charger(nom: str | None) -> ModuleType | None:
    """Le traducteur de cette base, ou None s'il n'est pas écrit."""
    if nom not in CONNUS or find_spec(f"{__name__}.{nom}") is None:
        return None
    return importlib.import_module(f"{__name__}.{nom}")
