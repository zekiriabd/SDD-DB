"""Le jeu d'exemple sert de référence à tous les tests de dialecte : il respecte lui-même les schémas."""
import json
from pathlib import Path

import pytest

from moteur import controles

EXEMPLE = Path(__file__).parent / "exemple"


@pytest.mark.parametrize("nom", ["dictionnaire", "regles", "mcd", "exemples", "decisions"])
def test_jeu_d_exemple_conforme_au_schema(nom):
    assert controles.schema(nom, json.loads((EXEMPLE / f"{nom}.json").read_text(encoding="utf-8"))) == []
