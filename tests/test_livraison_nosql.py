"""Du cadrage aux fichiers livrés, avec les vrais traducteurs : ce que l'utilisateur trouve dans `sortie/`."""
import json

import pytest

from moteur import coherence, commun, dialectes_documents, projet as pilote
from moteur.dialectes_documents import base
from test_parcours import etape, p  # noqa: F401
from test_parcours_nosql import CHOIX, approuver, nosql
from test_versions import valider  # noqa: F401
from moteur import generation

LIVRES = {"mongodb": ("document", ["schema.mongodb.js"]), "firestore": ("document", ["firestore.indexes.json", "firestore.rules"]),
          "dynamodb": ("cle_valeur", ["lectures.dynamodb.json", "schema.dynamodb"])}


@pytest.mark.parametrize("moteur", LIVRES)
def test_les_fichiers_de_la_base_arrivent_dans_sortie(p, monkeypatch, moteur):  # noqa: F811
    module = dialectes_documents.charger(moteur)
    monkeypatch.setattr(module, "essayer", lambda *_: (_ for _ in ()).throw(base.BaseIndisponible("base d'essai absente")))
    famille, attendus = LIVRES[moteur]
    nosql(p, famille, {**CHOIX, "moteur": {"nom": moteur, "saisi": None, "version": "8.0" if moteur == "mongodb" else None}})
    etape(p), approuver(p), etape(p), approuver(p)
    assert etape(p) == "generer"
    r = generation.generer(p)
    assert (r["verdict"], r["problemes"]) == ("non_teste", []), r
    sortie = p / "sortie"
    assert set(attendus) <= {f.name for f in sortie.iterdir()}
    for f in attendus:
        assert (sortie / f).is_dir() and any((sortie / f).glob("*.json")) or (sortie / f).read_text(encoding="utf-8").strip()
    rapport = (sortie / "rapport.md").read_text(encoding="utf-8")
    assert "Non testé" in rapport or "NON TESTÉ" in rapport
    assert etape(p) == "valider-mpd"


def test_un_projet_valide_avant_les_traducteurs(p, monkeypatch, valider):  # noqa: F811
    """Un ancien résultat ne dit ni son type ni ses fichiers : le projet se lit, demande une génération, puis dit pourquoi tout est à relire."""
    with monkeypatch.context() as m:
        m.setattr(dialectes_documents, "charger", lambda nom: None)
        nosql(p, "document", CHOIX)
        etape(p), approuver(p), etape(p), approuver(p), generation.generer(p), valider()
        assert etape(p) == "fin"
    f = p / "sortie" / "resultat.json"
    ancien = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps({k: v for k, v in ancien.items() if k not in ("type", "fichiers")}), encoding="utf-8")
    assert commun.contenus(p)["mpd"][1]["type"] == "documents"
    f.write_text(json.dumps(ancien), encoding="utf-8")
    e = pilote.statut(p)
    assert e["etape"] == "generer" and e["problemes"], e
    module = dialectes_documents.charger("mongodb")
    monkeypatch.setattr(module, "essayer", lambda *_: (_ for _ in ()).throw(base.BaseIndisponible("base d'essai absente")))
    generation.generer(p)
    assert etape(p) == "valider-mpd" and "existent désormais" in coherence.impact(p)["mpd"][0]
