"""Grand entier, flottant, JSON et date-heure avec fuseau : du dictionnaire à la vraie base."""
import pytest

from moteur import coherence, controles, dialectes, exemples, mld
from moteur.dialectes.base import attendu, ecarts
from test_defauts import refus
from test_dialectes import base, d  # noqa: F401
from test_mld import modele
from test_parcours import DICO, p, donnee  # noqa: F401
from test_types import BORNE, contrainte, dico, probleme_mcd

NEUFS = ("grand_entier", "flottant", "json", "date_heure_fuseau")
INSTANT = "2026-01-31T10:00:00+02:00"


def mesures(contraintes=(), **decisions):
    m = modele(["MESURE", "LIEU"], [("MESURE", "0,1"), ("LIEU", "0,n")])
    m["entites"][0]["attributs"] = [f"ATT-{i:03}" for i in range(1, 8)]
    m["contraintes"] = list(contraintes)
    champs = [("compteur", {"type": "grand_entier", "defaut": 5_000_000_000}), ("valeur", {"type": "flottant", "defaut": 1.5e-7}),
              ("details", {"type": "json", "obligatoire": False}), ("mesure le", {"type": "date_heure_fuseau", "defaut": INSTANT}),
              ("recu le", {"type": "date_heure_fuseau", "defaut": {"fonction": "maintenant"}}), ("code", {"type": "texte", "longueur": 9}),
              ("plafond", {"type": "flottant", "obligatoire": False})]
    dic = {"donnees": [{**donnee(i, n, "CPT-001"), **k} for i, (n, k) in enumerate(champs, 1)]}
    return m, dic, mld.construire(dic, {"regles": []}, m, {**controles.ESSAI, **decisions})


def test_types_dans_les_schemas():
    m, dic, mpd = mesures()
    assert controles.schema("dictionnaire", {**DICO, "donnees": dic["donnees"]}) == []
    assert controles.schema("mpd-relationnel", mpd) == [] and coherence.fidelite(m, dic, mpd) == []
    assert coherence.contradictions(m, dic) == []


@pytest.mark.parametrize("type_, defaut, attendu", [
    ("grand_entier", 2**63 - 1, None), ("grand_entier", 2**63, "64 bits"), ("grand_entier", 1.5, "nombre entier"),
    ("flottant", 1e300, None), ("flottant", "-2.5", None), ("flottant", "NaN", "nombre"), ("flottant", "1e999", "nombre"),
    ("json", "{}", "json"), ("date_heure_fuseau", INSTANT, None), ("date_heure_fuseau", "2026-01-31T10:00:00Z", None),
    ("date_heure_fuseau", "2026-01-31T10:00:00", "fuseau"), ("date_heure_fuseau", {"fonction": "maintenant"}, None),
    ("date_heure_fuseau", {"fonction": "aujourd_hui"}, "maintenant")])
def test_defauts(type_, defaut, attendu):
    pb = refus(type_, defaut)
    assert (len(pb) == 1 and attendu in pb[0]) if attendu else pb == [], pb


@pytest.mark.parametrize("type_, accepte", [("grand_entier", True), ("flottant", True), ("json", False), ("date_heure_fuseau", False)])
def test_intervalle(p, type_, accepte):  # noqa: F811
    assert any("intervalle" in x for x in probleme_mcd(p, dico(pages={"type": type_}), BORNE)) != accepte


@pytest.mark.parametrize("gauche, droite, operateur, refuse", [
    ("grand_entier", "entier", "<=", False), ("flottant", "decimal", "<", False), ("date_heure_fuseau", "date_heure_fuseau", "<", False),
    ("date_heure_fuseau", "date_heure", "<", True), ("json", "json", "=", True)])
def test_comparaison(p, gauche, droite, operateur, refuse):  # noqa: F811
    c = contrainte("comparaison", gauche="ATT-002", operateur=operateur, droite="ATT-003")
    pb = probleme_mcd(p, dico(isbn={"type": gauche}, pages={"type": droite}), c)
    assert any("CTR-001" in x and "compar" in x for x in pb) == refuse, pb


JSON = {"id": "CTR-001", "justifie_par": ["RG-001"]}


@pytest.mark.parametrize("contraintes, decisions", [
    ([{**JSON, "type": "unique", "attributs": ["ATT-003"]}], {}),
    ([{**JSON, "type": "valeurs", "attribut": "ATT-003", "valeurs": ["{}"]}], {}),
    ([{**JSON, "type": "verrou", "attribut": "ATT-003", "valeurs": ["{}"], "cible": "ENT-001"}], {}),
    ([], {"index": [{"table": "ENT-001", "attributs": ["ATT-003"], "justification": "x"}]})])
def test_json_ni_cle_ni_index_ni_regle(contraintes, decisions):
    with pytest.raises(ValueError, match="details.*JSON"):
        mesures(contraintes, **decisions)


def test_limites_annoncees():
    def avert(nom):
        return "\n".join(mesures(moteur={"nom": nom, "saisi": None, "version": None})[2]["avertissements"])
    assert all("approchée" in avert(n) for n in dialectes.RELATIONNELS)
    assert "UTC" in avert("mysql") and "décalage" in avert("postgresql") and "décalage" in avert("oracle")
    assert "décalage" not in avert("sqlserver")


@pytest.mark.parametrize("nom, types", [
    ("sqlserver", ["bigint", "float", "nvarchar(max)", "datetimeoffset(7)"]),
    ("postgresql", ["bigint", "double precision", "jsonb", "timestamp with time zone"]),
    ("mysql", ["bigint", "double", "json", "datetime(6)"]),
    ("oracle", ["NUMBER(19,0)", "BINARY_DOUBLE", "CLOB", "TIMESTAMP(6) WITH LOCAL TIME ZONE"])])
def test_traduction(nom, types):
    t = dialectes.charger(nom)
    cols = [{"nom": "x", "type": mld._type(b)} for b in NEUFS]
    assert [getattr(t, "type_affiche", t.type_catalogue)(c) for c in cols] == types


def test_litteral_sans_fuseau_ou_infini_refuse(d):  # noqa: F811
    for valeur, type_ in (("2026-01-31T10:00:00", "date_heure_fuseau"), ("NaN", "flottant"), ("1e999", "flottant")):
        with pytest.raises(ValueError):
            d.litteral(valeur, type_)


def test_sur_une_vraie_base(d, base):  # noqa: F811
    borne = {"id": "CTR-002", "justifie_par": ["RG-001"], "type": "intervalle", "attribut": "ATT-007", "min": 0.5, "max": None}
    verrou = {"id": "CTR-003", "justifie_par": ["RG-001"], "type": "verrou", "attribut": "ATT-006", "valeurs": ["clos"], "cible": "ENT-001"}
    mpd = mesures([borne, verrou])[2]
    assert base.executer(d.generer(mpd)) == [] and ecarts(attendu(d, mpd), base.lire()) == []

    def cas(n, permis, modifier=None, **v):
        etapes = [{"inserer": "ENT-001", "alias": "m", "valeurs": {"ATT-006": "a", **{k.replace("_", "-"): x for k, x in v.items()}}}]
        return {"id": f"CAS-{n:03}", "phrase": str(n), "attendu": "accepte" if permis else "refuse",
                "etapes": etapes + ([{"modifier": "m", "valeurs": modifier}] if modifier else [])}
    x = {"preparation": [], "cas": [
        cas(1, True), cas(2, True, ATT_001=2**63 - 1, ATT_002=-1e300, ATT_003='{"a": [1, "é"]}', ATT_004="2026-07-01T00:00:00Z"),
        cas(3, False, ATT_003="pas du json"), cas(4, False, ATT_007=0.4), cas(5, True, ATT_007=0.5),
        cas(6, False, {"ATT-003": '{"a": 2}'}, ATT_006="clos", ATT_003='{"a": 1}'),
        cas(7, False, {"ATT-004": "2026-07-01T00:00:01Z"}, ATT_006="clos", ATT_004="2026-07-01T00:00:00Z"),
        cas(8, False, {"ATT-002": 2.5}, ATT_006="clos", ATT_002=2.25)]}
    assert exemples.jouer(base, exemples.instructions(d, mpd, x)) == []
    # Deux écritures du même instant se valent, quel que soit le décalage.
    insertion = exemples.instructions(d, mpd, {"preparation": [], "cas": [cas(9, True)]})[0]["sql"]
    q = d.citer
    assert base.jouer(insertion + [f"UPDATE {q('mesure')} SET {q('valeur')} = 1 WHERE {q('mesure_le')} = "
                                   f"{d.litteral('2026-01-31T08:00:00Z', 'date_heure_fuseau')} AND {q('valeur')} = "
                                   f"{d.litteral(1.5e-7, 'flottant')}"]) is None
