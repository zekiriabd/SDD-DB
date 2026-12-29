"""Index : chacun se justifie, une lecture filtrée sans index utile est signalée, et rien ne s'ajoute en silence."""
import pytest

from moteur import commun, dossier, index, mld
from test_dialectes import lire, schema_neutre
from test_lectures import LIVRES, filtre, lec, preparer
from test_parcours import DECISIONS, ecrire, p  # noqa: F401


def avertir(*liste, demandes=(), moteur="postgresql"):
    dec = {**lire("decisions"), "index": list(demandes)}
    return index.avertissements(schema_neutre(index=list(demandes)), lire("mcd"), lire("dictionnaire"), dec, list(liste), moteur)


def demande(table, *attributs):
    return {"table": table, "attributs": list(attributs), "justification": "liste du matin"}


PAR_DATE = lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-011", ">=", "2026-01-01")])


def test_lecture_filtree_sans_index_utile():
    (a,) = avertir(PAR_DATE)
    assert "sans index utile" in a and "pret (date_pret)" in a
    assert avertir(PAR_DATE, demandes=[demande("ENT-002", "ATT-011")]) == []
    assert avertir(PAR_DATE, demandes=[demande("ENT-002", "ATT-012", "ATT-011")]), "la date en second ne sert pas à chercher par date"


@pytest.mark.parametrize("l", [
    lec("ENT-002", ["ATT-010"]),                                                  # aucun filtre
    lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-010", "=", "P1")]),           # l'identifiant est déjà indexé
    lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-001", "=", "A1"), filtre("ATT-012", "=", "rendu")])])
def test_pas_d_avertissement_inutile(l):
    assert avertir(l) == []


def test_colonne_a_peu_de_valeurs():
    (a,) = avertir(lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-012", "=", "rendu")]))
    assert "très peu de valeurs" in a and "à proposer" not in a
    (a,) = avertir(lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-012", "=", "rendu")], tri=[{"donnee": "ATT-011", "sens": "decroissant"}]))
    assert "pret (statut, date_pret)" in a, "l'égalité d'abord, puis le tri"
    (a,) = avertir(demandes=[demande("ENT-002", "ATT-012")])
    assert "pret (statut)" in a and "rarement seul" in a


def test_filtre_qu_un_index_ne_sert_pas():
    (a,) = avertir(lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-010", "<>", "P1")]))
    assert "profitent rarement" in a


def test_justifications():
    demandes = [demande("ENT-002", "ATT-011"), demande("ENT-002", "ATT-010")]
    lignes = {x["index"]: x for x in index.justifications(schema_neutre(index=demandes), lire("mcd"), {"index": demandes}, [PAR_DATE], "postgresql")}
    assert lignes["pret (date_pret)"]["pourquoi"] == "liste du matin" and lignes["pret (date_pret)"]["lectures"] == ["LEC-001"]
    assert "couvre déjà" in lignes["pret (reference)"]["note"]
    assert lignes["pret (adherent_id)"]["pourquoi"].startswith("ajouté par le moteur : clé étrangère")


def test_index_sur_un_lien_puis_une_date():
    """Un index (adhérent, date) sert les prêts d'un adhérent, qu'on parte du prêt ou de l'adhérent."""
    demandes = [demande("ENT-002", "REL-002", "ATT-011")]
    depuis_le_pret = lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-001", "=", "A1"), filtre("ATT-011", ">=", "2026-01-01")])
    depuis_l_adherent = {**lec("ENT-001", ["ATT-001", "ATT-010"], filtre=[filtre("ATT-011", ">=", "2026-01-01")]), "id": "LEC-002"}
    ailleurs = {**lec("ENT-002", ["ATT-010", "ATT-002"], filtre=[filtre("ATT-010", "=", "P1")]), "id": "LEC-003"}
    lignes = index.justifications(schema_neutre(index=demandes), lire("mcd"), {"index": demandes}, [depuis_le_pret, depuis_l_adherent, ailleurs], "postgresql")
    assert next(x for x in lignes if x["index"] == "pret (adherent_id, date_pret)")["lectures"] == ["LEC-001", "LEC-002"]


def test_conseil_qui_ne_sert_pas_le_tri():
    parrain = [{"association": "REL-001", "vers": "parrain"}]
    sur_le_parrain = [{"donnee": "ATT-002", "chemin": parrain, "sens": "croissant"}]
    (a,) = avertir(lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-003", "=", "a@b.fr")], tri=sur_le_parrain))
    assert "adherent (email)" in a, "le nom trié est celui d'une autre ligne"
    (a,) = avertir(lec("ENT-001", ["ATT-001"], filtre=[filtre("ATT-003", "=", "a@b.fr")], tri=[{"donnee": "ATT-002", "sens": "croissant"}]))
    assert "adherent (email, nom)" in a
    (a,) = avertir(lec("ENT-002", ["ATT-010"], filtre=[filtre("ATT-002", "=", "Zoé")], tri=[{"donnee": "ATT-003", "sens": "croissant"}]))
    assert "adherent (nom)" in a, "l'adhérent est lié au prêt : ses colonnes ne rangent pas les prêts"


@pytest.mark.parametrize("moteur, longueur, propose", [
    ("sqlserver", 850, True), ("sqlserver", 851, False), ("postgresql", 675, True), ("postgresql", 676, False), ("mysql", 768, True),
    ("mysql", 769, False), ("oracle", 1500, True), ("oracle", 1501, False), ("autre", 3000, False)])
def test_texte_trop_long_jamais_conseille(moteur, longueur, propose):
    dico = lire("dictionnaire")
    next(a for a in dico["donnees"] if a["id"] == "ATT-021")["longueur"] = longueur
    l = lec("ENT-003", ["ATT-020"], filtre=[filtre("ATT-021", "=", "Livre 1")])
    (a,) = index.avertissements(mld.construire(dico, lire("regles"), lire("mcd"), lire("decisions")), lire("mcd"), dico, {"index": []}, [l], moteur)
    assert ("à proposer" in a) is propose and ("trop long" in a) is not propose, a


def test_borne_sur_un_texte_sans_conseil():
    (a,) = avertir(lec("ENT-003", ["ATT-020"], filtre=[filtre("ATT-021", ">", "M")]))
    assert "à proposer" not in a


def test_visible_dans_le_rapport_et_le_dossier_sans_rien_ajouter(p):  # noqa: F811
    l = {**LIVRES, "depuis": "ENT-002", "donnees": ["ATT-002"], "filtre": [filtre("ATT-003", ">", 100)]}
    _, rapport = preparer(p, "autre", l)
    t = dossier.texte(p, None)
    script = {t["nom"]: t["index"] for t in commun.charger(p, "mpd-relationnel")["tables"]}
    assert [[i["colonnes"] for i in x] for x in script.values()] == [[], [["auteur_id"]]], "seul le lien est indexé, rien n'est ajouté"
    assert "## Index" in rapport and "livre (auteur_id)" in rapport and "livre (pages)" in rapport.split("## Avertissements")[1]
    assert "livre (pages)" in t.split("### Index")[1], "le dossier le dit aussi"
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "autre", "saisi": "MariaDB", "version": None}, "index": [
        {"table": "ENT-002", "attributs": ["ATT-003"], "justification": "gros livres | affiche"}]})
    from moteur import generation
    generation.generer(p)
    rapport = (p / "sortie" / "rapport.md").read_text(encoding="utf-8")
    assert "| livre (pages) | gros livres \\| affiche | LEC-001 |" in rapport and "sans index utile" not in rapport
    assert "LEC-001 « Les auteurs et leurs livres »" in dossier.texte(p, None).split("### Index")[1]
