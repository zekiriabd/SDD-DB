"""Un livre a au moins un exemplaire : trigger différé, comme la fiche PostgreSQL le demande. Contrôle de sécurité, comparaison, puis vraie base."""
import json
import shutil
from pathlib import Path

import pytest

from moteur import livraison, neutre, securite, traduction
from moteur.commun import charger
from moteur.dialectes import postgresql
from moteur.dialectes.base import BaseIndisponible

AJOUT = """-- RÈGLE RG-006
CREATE FUNCTION f_livre_rg006() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE v_livre livre.LA_CLE%TYPE;
BEGIN
  IF TG_TABLE_NAME = 'livre' THEN v_livre := NEW.LA_CLE; ELSE v_livre := OLD.LE_LIEN; END IF;
  IF EXISTS (SELECT 1 FROM livre WHERE LA_CLE = v_livre) AND NOT EXISTS (SELECT 1 FROM exemplaire WHERE LE_LIEN = v_livre) THEN
    RAISE EXCEPTION 'tr_livre_rg006 : un livre a au moins un exemplaire';
  END IF;
  RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER tr_livre_rg006 AFTER INSERT ON livre DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION f_livre_rg006();
CREATE CONSTRAINT TRIGGER tr_exemplaire_rg006 AFTER DELETE OR UPDATE ON exemplaire DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION f_livre_rg006();
"""


@pytest.fixture
def prepare(tmp_path):
    p = tmp_path / "projets" / "exemple"
    shutil.copytree(Path(__file__).parents[1] / "donnees" / "exemple", p)

    def changer(nom, f):
        x = charger(p, nom)
        f(x)
        (p / "modele" / f"{nom}.json").write_text(json.dumps(x, ensure_ascii=False), encoding="utf-8")
    changer("cadrage", lambda c: c.update(bases=["postgresql"]))
    changer("mcd", lambda m: m["associations"][0]["pattes"][0].update(min=1))
    changer("regles", lambda r: next(x for x in r["regles"] if x["id"] == "RG-006").update(destination=["cardinalite", "trigger"], explication="au moins un exemplaire"))
    mpd = neutre.construire(p)[0]
    fk = next(f for t in mpd["tables"] if t["nom"] == "exemplaire" for f in t["cles_etrangeres"])
    return mpd, AJOUT.replace("LA_CLE", fk["colonnes_cibles"][0]).replace("LE_LIEN", fk["colonnes"][0]), fk


def test_le_trigger_differe_passe_les_controles_de_livraison(prepare):
    mpd, ajout, _ = prepare
    moteur = "\n".join(traduction.ecrire(mpd, "postgresql").values())
    assert not securite.controler(ajout, "postgresql", "ajout", moteur)
    pb = livraison.comparer_sql(mpd, moteur + "\n" + ajout, "postgresql", [])
    assert not [x for x in pb if "rg006" in x.lower() or "RG-006" in x], pb


def test_le_trigger_differe_joue_sur_une_vraie_base(prepare):
    mpd, ajout, fk = prepare
    debut = traduction.ecrire(mpd, "postgresql")
    try:
        with postgresql.base_jetable() as b:
            assert b.executer(traduction.assembler("\n".join(debut.values()), ajout, "postgresql")) == []
            livre = next(t for t in mpd["tables"] if t["nom"] == "livre")
            exemplaire = next(t for t in mpd["tables"] if t["nom"] == "exemplaire")

            def ligne(t, **fixes):
                vals = {c["nom"]: fixes.get(c["nom"], "'bon'" if c["nom"] == "etat" else "'1'") for c in t["colonnes"] if c["nom"] not in t["cle_primaire"]["colonnes"]}
                return f"INSERT INTO {t['nom']} ({', '.join(vals)}) VALUES ({', '.join(vals.values())})"
            un_livre = ligne(livre)
            un_exemplaire = ligne(exemplaire, **{fk["colonnes"][0]: f"(SELECT {fk['colonnes_cibles'][0]} FROM livre)"})
            assert "au moins un exemplaire" in b.executer(f"{un_livre};")[0]
            assert b.executer(f"BEGIN; {un_livre}; {un_exemplaire}; COMMIT;") == []
            assert "au moins un exemplaire" in b.executer("DELETE FROM exemplaire;")[0]
            assert b.executer("BEGIN; DELETE FROM exemplaire; DELETE FROM livre; COMMIT;") == []
    except BaseIndisponible as exc:
        pytest.skip(str(exc))
