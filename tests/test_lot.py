"""Enregistrement groupé : tout ou rien, et sans contourner les protections."""
import json

import pytest

from moteur import commun, controles, lot, projet as pilote
from test_parcours import DICO, METIER, REGLES, cadrer, ecrire, p  # noqa: F401


def test_un_lot_cree_les_fichiers(p):  # noqa: F811
    cadrer(p)
    contenu = {"dictionnaire": DICO, "regles": REGLES, "questions": {"questions": [{**q, "origine": "utilisateur"} for q in METIER]}}
    ecrire(p, "lot", contenu)
    r = lot.enregistrer(p)
    assert r["crees"] == ["dictionnaire.json", "regles.json", "questions.json"] and r["ajoutes"] > 12, "un compte, pas une longue liste"
    contenu["dictionnaire"] = {**DICO, "dependances": []}
    assert {n: commun.charger(p, n) for n in contenu} == contenu and controles.extraction(p) == []


@pytest.mark.parametrize("contenu, attendu", [
    ({"regles": REGLES, "dictionnaire": {"concepts": DICO["concepts"]}}, "donnees"), ({"regles": REGLES, "questions": {"questions": [{"id": "Q-001"}]}}, "sujet"),
    ({"regles": REGLES, "relecture": {"remarques": []}}, "fichier inconnu")])
def test_creation_refusee_sans_rien_laisser(p, contenu, attendu):  # noqa: F811
    cadrer(p), ecrire(p, "lot", contenu)
    with pytest.raises(commun.ErreurProjet, match=attendu):
        lot.enregistrer(p)
    assert sorted(f.name for f in (p / "modele").iterdir()) == ["cadrage.json", "lot.json"]


@pytest.mark.parametrize("schema", sorted(f.name.removesuffix(".schema.json") for f in commun.SCHEMAS.glob("*.schema.json") if not f.name.startswith("cadrage")))     # lui, `preparer` l'écrit
def test_format_court_cite_chaque_champ(schema, capsys):
    assert pilote.main(["format", schema]) == 0
    texte, brut = capsys.readouterr().out, (commun.SCHEMAS / f"{schema}.schema.json").read_text(encoding="utf-8")

    def champs(s):
        if isinstance(s, dict):
            yield from s.get("properties", {}) if isinstance(s.get("properties"), dict) else ()
            for k, v in s.items():
                if k not in lot.TUS.get(schema, ()) and k not in ("if", "then", "else", "not", "allOf"):
                    yield from champs(v)
        elif isinstance(s, list):
            for x in s:
                yield from champs(x)
    # Une source s'écrit « SRC-001 (page 2): citation » : ses champs ne se citent pas. Le reste est tu exprès, dans `lot.TUS`.
    tus = {*lot.TUS.get(schema, ()), "type", "ref", "lieu", "citation"}
    assert {c for c in champs(json.loads(brut)) if c not in texte} <= tus and len(texte) < len(brut)


def test_un_identifiant_suivi_d_un_saut_de_ligne_est_refuse():
    """`$` seul accepterait « RG-001\\n », qui sortirait d'un commentaire dans un script livré."""
    from moteur import controles
    regle = {"regles": [{"id": "RG-001\n", "texte": "x", "source": "SRC-001"}]}
    assert any("does not match" in x or "RG-001" in x for x in controles.schema("regles", regle) if "id" in x)
