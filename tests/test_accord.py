"""Le « Oui » : le garde-fou le lit dans la conversation, puis remet au moteur un jeton qui sert une fois."""
import importlib.util
import json
from pathlib import Path

import pytest

from moteur import authenticite, validation
from moteur.commun import ErreurProjet

REPERE = "ab12cd34"
spec = importlib.util.spec_from_file_location("proteger", Path(__file__).resolve().parents[1] / ".sddm" / "hooks" / "proteger.py")
proteger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proteger)
COMMANDE = f"python .sddm/moteur/projet.py valider demo {REPERE}"


@pytest.fixture
def projet(tmp_path):
    (tmp_path / "modele").mkdir()
    (tmp_path / "modele" / "sceaux.json").write_text(json.dumps({"presentation": {"action": "valider", "sujet": "s", "repere": REPERE}}), encoding="utf-8")
    return tmp_path


def conversation(tmp_path, reponse):
    f = tmp_path / "conversation.jsonl"
    f.write_text("\n".join(json.dumps(x) for x in (
        {"type": "assistant", "message": {"content": [{"type": "text", "text": f"Validez-vous ce modèle (repère {REPERE}) ?"}]}},
        {"type": "user", "origin": {"kind": "human"}, "message": {"content": reponse}})), encoding="utf-8")
    return str(f)


def test_sans_jeton_claude_code_ne_valide_rien(projet, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    with pytest.raises(ErreurProjet, match="garde-fou"):
        validation.confirmer(projet, "valider", "s", REPERE)


def test_un_vrai_oui_sert_une_seule_fois(projet, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    c = conversation(tmp_path, "Oui")
    assert proteger.refus_accord(COMMANDE, c) is None
    proteger.transmettre_accord(COMMANDE, c)
    assert validation.confirmer(projet, "valider", "s", REPERE) is True
    with pytest.raises(ErreurProjet, match="garde-fou"):
        validation.confirmer(projet, "valider", "s", REPERE)


def test_un_non_est_refuse(tmp_path):
    assert proteger.refus_accord(COMMANDE, conversation(tmp_path, "Non, corrige le nom"))


@pytest.mark.parametrize("commande", [COMMANDE + ".", COMMANDE + " ; echo ok", "echo " + COMMANDE, f"X=1 {COMMANDE} && ls", COMMANDE.replace("valider", "statut")])
def test_une_commande_mal_formee_ne_recoit_pas_de_jeton(tmp_path, commande):
    proteger.transmettre_accord(commande, conversation(tmp_path, "Oui"))
    assert not authenticite.prendre_accord(REPERE)


def test_un_jeton_faux_ou_vieux_ne_vaut_rien(monkeypatch):
    authenticite.deposer_accord(REPERE)
    f = authenticite._jeton(REPERE)
    x = json.loads(f.read_text())
    f.write_text(json.dumps({**x, "quand": x["quand"] - 1}))
    assert not authenticite.prendre_accord(REPERE)
    authenticite.deposer_accord(REPERE)
    vrai = authenticite.time.time
    monkeypatch.setattr(authenticite.time, "time", lambda: vrai() + 700)
    assert not authenticite.prendre_accord(REPERE)


def test_sans_garde_fou_l_accord_est_note_non_verifie(projet, monkeypatch):
    monkeypatch.delenv("CLAUDECODE", raising=False)
    assert validation.confirmer(projet, "valider", "s", REPERE) is False
