"""Exports : seulement ceux choisis, complets, lisibles, et jamais d'injection."""
import copy
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from moteur import controles, dessin, dialectes, exports, mld, page_mpd

EX = Path(__file__).parent / "exemple"
X = {n: json.loads((EX / f"{n}.json").read_text(encoding="utf-8")) for n in ("mcd", "dictionnaire", "regles", "exemples")}
MPD = mld.construire(X["dictionnaire"], X["regles"], X["mcd"], controles.ESSAI)
R = {"moteur": "postgresql", "verdict": "teste", "raison": None, "problemes": [], "cas_joues": 3}
DEC = {"moteur": {"nom": "postgresql", "saisi": None, "version": "18"}, "choix_par_defaut": []}


def ecrire(sortie, choix, mpd=MPD, mcd=X["mcd"]):
    return exports.ecrire(sortie, choix, "prets", mpd, mcd, X["dictionnaire"], DEC, R, X["exemples"]["cas"], "SELECT 1;", "abcd1234", [])


def test_seulement_les_exports_choisis(tmp_path):
    assert ecrire(tmp_path, ["html", "drawio"]) == ["mpd.html", "modele.drawio"]
    assert ecrire(tmp_path, ["dbml"]) == ["mpd.dbml"]
    assert [f.name for f in tmp_path.iterdir()] == ["mpd.dbml"]
    assert ecrire(tmp_path, []) == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("moteur", dialectes.RELATIONNELS)
def test_tout_y_est(moteur, tmp_path):
    ecrire(tmp_path, list(exports.FICHIERS))
    svg = dessin.physique("prets", MPD, DEC, {**R, "moteur": moteur}, "abcd1234")
    textes = [svg] + [f.read_text(encoding="utf-8") for f in tmp_path.iterdir()]
    liens = sum(len(t["cles_etrangeres"]) for t in MPD["tables"])
    assert svg.count("data-table=") == len(MPD["tables"]) and svg.count("data-lien=") == liens
    for t in MPD["tables"]:
        for c in t["colonnes"]:
            assert all(c["nom"] in x for x in textes), c["nom"]
    d = ET.parse(tmp_path / "modele.drawio").getroot()
    mpd = d.find("diagram[@name='MPD']")
    ids = {c.get("id") for c in mpd.iter("mxCell")}
    traits = [c for c in mpd.iter("mxCell") if c.get("edge")]
    assert len(traits) == liens and all({c.get("source"), c.get("target")} <= ids for c in traits)
    assert (tmp_path / "mpd.dbml").read_text(encoding="utf-8").count("\nRef ") == liens


def test_le_dessin_est_bien_forme_et_sans_chevauchement():
    boites = list(dessin.boites_physiques(MPD, dessin.type_de("postgresql")).values())
    for i, a in enumerate(boites):
        for b in boites[i + 1:]:
            assert a["x"] + a["l"] <= b["x"] or b["x"] + b["l"] <= a["x"] or a["y"] + a["h"] <= b["y"] or b["y"] + b["h"] <= a["y"]


def test_textes_dangereux(tmp_path):
    m = copy.deepcopy(MPD)
    m["tables"][0]["commentaire"] = m["avertissements"][:] and "" or "</script><img src=x onerror=alert(1)> l'été \"x\""
    ecrire(tmp_path, list(exports.FICHIERS), m)
    html = (tmp_path / "mpd.html").read_text(encoding="utf-8")
    assert html.count("</script>") == 1 and "<img" not in html
    assert not re.search(r"(src|href)=[\"']?https?:|@import|url\(", html), "la page ne charge rien sur le réseau"
    ET.parse(tmp_path / "modele.drawio")
    ET.fromstring(dessin.physique("prets", m, DEC, R, "abcd1234"))


def test_moteur_libre_montre_les_types_neutres():
    assert "texte(" in dessin.physique("x", MPD, {**DEC, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}},
                                       {**R, "moteur": "autre", "verdict": "non_teste", "raison": "aucun traducteur"}, "a")
    assert page_mpd.donnees("x", MPD, DEC, {**R, "moteur": "autre"}, [], None, "a", [])["script"] is None
