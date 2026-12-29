"""Barrière de vague : ce que l'appelant apprend des objets appelés, tiré de leurs user stories. Porté de SDD_Pro."""
import pytest
from outils_reverse import FONCTION, lecture, objet

from sdd_reverse import wave_barrier as wb
from sdd_reverse.db_context import build_context
from sdd_reverse.db_context_slice import build_pack, write_context_tree

VALIDER, RESERVER, TVA = "dbo.usp_Commande_Valider", "dbo.usp_Stock_Reserve", "dbo.fn_CalcTVA"
US_RESERVER = """---
ID: 1-2-Reserver-Stock
Module: 1-Stock
generated-by: sdd-db-reverse
source-proc: dbo.usp_Stock_Reserve
Confidence: high
Status: Draft
---

# US-2: Réserver le stock d'un produit pour une commande

## Story

En tant que **moteur de commande**, je veux **réserver la quantité demandée**,
afin de **garantir qu'elle ne sera pas vendue deux fois**.

## Acceptance Criteria

- AC-1: Given un stock suffisant, when la procédure est appelée, then la
  quantité réservée est décrémentée de dbo.Stock dans une transaction.
  <!-- evidence: .sys/proc-snapshot/dbo.usp_Stock_Reserve.sql:12-30 --> <!-- confidence: high -->
- AC-2: Given un stock insuffisant, when la procédure est appelée, then elle
  lève RAISERROR et n'écrit rien.
  <!-- evidence: .sys/proc-snapshot/dbo.usp_Stock_Reserve.sql:31-38 --> <!-- confidence: high -->

## Data Effects (plomberie démotée)

- Écrit : dbo.Stock
- Paramètres : @produitId INT, @qte INT
"""
US_TVA = """---
ID: 2-1-Calculer-TVA
Module: 2-Facturation
source-proc: dbo.fn_CalcTVA
Confidence: medium
---

# US-1: Calculer la TVA applicable à un montant

## Acceptance Criteria

- AC-1: Given un montant positif, when la fonction est appelée, then elle retourne la taxe. <!-- confidence: medium -->
"""


@pytest.fixture
def ctx():
    return build_context(lecture(
        objet(TVA, FONCTION, lignes=12, lit=["dbo.TauxTVA"]),
        objet(RESERVER, lignes=90, ecrit=["dbo.Stock"], verbes={"UPDATE": ["dbo.Stock"]}, branches=4, erreurs=["RAISERROR"]),
        objet(VALIDER, lignes=38, ecrit=["dbo.Commande"], verbes={"INSERT": ["dbo.Commande"]}, appelle=[RESERVER, TVA])), project="Ventes")


@pytest.fixture
def poser(tmp_path):
    def f(**us):
        (tmp_path / "us").mkdir(exist_ok=True)
        for nom, texte in us.items():
            (tmp_path / "us" / f"{nom}.md").write_text(texte, encoding="utf-8")
        return wb.index_us_by_object(tmp_path / "us")
    return f


# --- ce qu'on tire d'une user story --------------------------------------------------------------
def test_resume_regles_contrat_confiance():
    f = wb.finding_from_us(US_RESERVER)
    assert f == wb.finding_from_us(US_RESERVER) and f["summary"] == "Réserver le stock d'un produit pour une commande" and f["confidence"] == "high"
    assert len(f["businessRules"]) == 2 and "transaction" in f["businessRules"][0] and "RAISERROR" in f["businessRules"][1]
    assert "@produitId" in f["contract"] and not any(x in r for r in f["businessRules"] for x in ("evidence:", "confidence:", "<!--"))
    assert wb.finding_from_us(US_TVA)["confidence"] == "medium"


def test_resume_sans_titre_trop_long_ou_vide():
    assert wb.finding_from_us(US_RESERVER.replace("# US-2:", "Sans titre"))["summary"] == "réserver la quantité demandée"
    long = wb.finding_from_us("# US-9: " + "mot " * 200)["summary"]
    assert len(long) <= wb.SUMMARY_MAX and long.endswith("mot…")
    vide = wb.finding_from_us("---\nsource-proc: dbo.x\n---\n\nrien ici\n")
    assert vide["summary"] == "" and vide["businessRules"] == []      # rien trouvé, rien inventé


def test_index_par_objet_pas_par_nom_de_fichier(poser, tmp_path):
    i = poser(**{"1-2-Reserver-Stock": US_RESERVER, "1-9-Autre": "---\nID: 1-9-Autre\n---\n# US-9: sans objet\n"})
    assert {k: v.name for k, v in i.items()} == {"dbo.usp_stock_reserve": "1-2-Reserver-Stock.md"}
    assert wb.index_us_by_object(tmp_path / "absent") == {}


# --- fermer une vague ----------------------------------------------------------------------------
def test_vague_zero_les_feuilles(ctx):
    assert set(wb.wave_members(ctx, 0)) == {TVA, RESERVER} and wb.wave_members(ctx, 1) == [VALIDER] and wb.wave_members(ctx, 99) == []


def test_fermer_une_vague(ctx, poser):
    i = poser(a=US_TVA, b=US_RESERVER)
    c, r = wb.close_wave(ctx, 0, i)
    assert set(c["findings"]) == {TVA, RESERVER} and r["stats"] == {"members": 2, "recorded": 2, "skipped": 0, "empty": 0}
    assert wb.close_wave(c, 0, i)[0]["findings"] == c["findings"]
    c, r = wb.close_wave(ctx, 0, i, only=[TVA])
    assert r["recorded"] == list(c["findings"]) == [TVA]
    assert wb.close_wave(ctx, 99, i)[1]["stats"] == {"members": 0, "recorded": 0, "skipped": 0, "empty": 0}


def test_user_story_absente_ou_creuse(ctx, poser):
    c, r = wb.close_wave(ctx, 0, poser(a="---\nsource-proc: dbo.fn_CalcTVA\nConfidence: low\n---\n\nvide\n"))
    assert [s["object"] for s in r["skipped"]] == [RESERVER] and "aucune User Story" in r["skipped"][0]["reason"]
    assert r["empty"] == [TVA] and c["findings"][TVA]["summary"] == ""


def test_resume_dit_ce_que_l_objet_delegue(ctx, poser):
    c, _ = wb.close_wave(ctx, 1, poser(a=US_RESERVER.replace(RESERVER, VALIDER)))
    assert c["findings"][VALIDER]["callees"] == [TVA, RESERVER]


def test_l_appelant_apprend_la_regle_de_l_appele(ctx, poser, tmp_path):
    """La raison d'être des vagues : avant, « pas encore analysé » ; après, la règle, le refus et la confiance de l'appelé."""
    write_context_tree(tmp_path, ctx)
    pack = tmp_path / ".sys/db-context/packs" / f"{VALIDER}.md"
    assert "pas encore analysé" in pack.read_text(encoding="utf-8") and "RAISERROR" not in build_pack(ctx, VALIDER)[0]
    c, _ = wb.close_wave(ctx, 0, poser(a=US_TVA, b=US_RESERVER))
    r = wb.regenerate_wave_packs(tmp_path, c, 1, depth=1, budget=10 ** 6)
    texte = pack.read_text(encoding="utf-8")
    assert r["written"] == [VALIDER] and all(x in texte for x in ("Réserver le stock", "RAISERROR", "Calculer la TVA", "confidence: medium"))
    assert wb.regenerate_wave_packs(tmp_path, c, 2, depth=1, budget=10 ** 6)["written"] == []      # après la dernière vague, rien à refaire
