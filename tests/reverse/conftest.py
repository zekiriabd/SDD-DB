"""Rend importables le pilote du reverse et ses deux paquets, et tient les tests loin du vrai dossier personnel."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".sddm" / "reverse"))


@pytest.fixture(autouse=True)
def connexions_d_essai(monkeypatch, tmp_path_factory):
    import reverse_base as rb
    monkeypatch.setattr(rb, "CONNEXIONS", tmp_path_factory.mktemp("personnel") / "connexions.env")
