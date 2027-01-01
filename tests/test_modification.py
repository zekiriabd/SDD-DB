"""F-06 : une modification est déclarée, puis comparée à ce qui a vraiment changé."""
import copy
import json

import pytest

from moteur import commun, controles, modification, projet as pilote
from test_parcours import (DECISIONS, DICO, EXEMPLES, MCD, METIER, REGLES, TECHNIQUE, cadrer, ecrire, extraire, p, poser_mcd,  # noqa: F401
                           question)
from test_versions import valider  # noqa: F401


@pytest.fixture
def valide(p, valider):  # noqa: F811
    cadrer(p), extraire(p)
    valider(), poser_mcd(p), valider()
    return p


def declarer(p, *changements, version=2):  # noqa: F811
    ecrire(p, "modification", {"version": version, "demandes": [{"demande": "le nom fait 80 caractères", "changements": [
        {"type": t, "vises": v, "raison": "demandé", **k} for t, v, k in changements]}]})


def dico(p, f):  # noqa: F811
    d = copy.deepcopy(DICO)
    f(d["donnees"])
    ecrire(p, "dictionnaire", d)


def test_modification_conforme(valide):
    declarer(valide, ("modifier", ["ATT-001"], {"champs": ["longueur"]}))
    dico(valide, lambda x: x[0].update(longueur=80))
    r = modification.verifier(valide)
    assert r["conforme"] and r["debordements"] == [] and r["non_faits"] == []


@pytest.mark.parametrize("fait, attendu", [
    (lambda x: (x[0].update(longueur=80), x[1].update(obligatoire=False)), "ATT-002 isbn modifié (obligatoire) sans avoir été déclaré"),
    (lambda x: (x[0].update(longueur=80), x.pop(2)), "ATT-003 pages supprimé sans avoir été déclaré"),
    (lambda x: x[0].update(longueur=80, obligatoire=False), "ATT-001 nom : champ obligatoire modifié"),
], ids=["autre", "suppression", "champ"])
def test_debordement_signale(valide, fait, attendu):
    declarer(valide, ("modifier", ["ATT-001"], {"champs": ["longueur"]}))
    dico(valide, fait)
    r = modification.verifier(valide)
    assert not r["conforme"] and any(attendu in x for x in r["debordements"]), r


def test_supprimer_n_est_pas_modifier(valide):
    declarer(valide, ("modifier", ["ATT-003"], {}))
    dico(valide, lambda x: x.pop(2))
    assert "supprimé, alors que « modifier » était déclaré" in modification.verifier(valide)["debordements"][0]


def test_renommer_ne_change_que_le_nom(valide):
    declarer(valide, ("renommer", ["ATT-001"], {}))
    dico(valide, lambda x: x[0].update(nom="patronyme"))
    assert modification.verifier(valide)["conforme"]
    dico(valide, lambda x: x[0].update(nom="patronyme", type="entier"))
    assert "champ type" in modification.verifier(valide)["debordements"][0]


def test_annonce_non_faite_et_reponse_ajoutee(valide):
    declarer(valide, ("modifier", ["ATT-001", "ATT-002"], {}), ("ajouter", ["Q-060"], {}))
    dico(valide, lambda x: x[0].update(longueur=80))
    ecrire(valide, "questions", {"questions": [*METIER, question(60, "metier", "autre")]})
    r = modification.verifier(valide)
    assert not r["conforme"] and r["debordements"] == [] and r["non_faits"] == ["ATT-002 : « modifier » déclaré, rien n'a changé"]


def test_partie_sans_identifiant(valide):
    """La préparation des cas n'a pas d'identifiant : son changement se voit quand même."""
    x = copy.deepcopy(EXEMPLES)
    x["preparation"][0]["valeurs"]["ATT-001"] = "Zola"
    declarer(valide, ("modifier", ["ATT-001"], {}))
    dico(valide, lambda y: y[0].update(longueur=80))
    ecrire(valide, "exemples", x)
    assert "preparation modifié sans avoir été déclaré" in modification.verifier(valide)["debordements"][0]
    declarer(valide, ("modifier", ["ATT-001", "preparation"], {}))
    assert modification.verifier(valide)["conforme"]


def test_declaration_perimee_ou_absente(valide, valider):  # noqa: F811
    with pytest.raises(commun.ErreurProjet, match="aucune modification déclarée"):
        modification.verifier(valide)
    declarer(valide, ("modifier", ["ATT-001"], {}), version=3)
    with pytest.raises(commun.ErreurProjet, match="version 3.*version 2"):
        modification.verifier(valide)
    ecrire(valide, "modification", {"version": 2, "demandes": []})
    with pytest.raises(commun.ErreurProjet, match="modification.json"):
        modification.verifier(valide)
    declarer(valide, ("modifier", ["ATT-001"], {}))
    dico(valide, lambda x: x[0].update(longueur=80))
    valider()
    assert modification.pour_statut(valide) == {}, "une fois validée, la déclaration ne sert plus"
    with pytest.raises(commun.ErreurProjet, match="terminée"):
        modification.verifier(valide)


def test_declaration_valable_apres_une_validation_intermediaire(valide, valider):  # noqa: F811
    """Le dictionnaire se valide avant le modèle : la déclaration couvre encore le modèle, et ses débordements se voient."""
    declarer(valide, ("modifier", ["ATT-001"], {"champs": ["longueur"]}), ("modifier", ["ENT-001"], {"champs": ["nom"]}))
    dico(valide, lambda x: x[0].update(longueur=80))
    assert valider() == 0
    r = modification.pour_statut(valide)["modification"]
    assert r["debordements"] == [] and r["non_faits"] == ["ENT-001 : « modifier » déclaré, rien n'a changé"], "ATT-001 est fait, et déjà validé"
    m = copy.deepcopy(MCD)
    m["entites"][0]["nom"] = "ECRIVAIN"
    ecrire(valide, "mcd", m)
    assert modification.verifier(valide)["conforme"]
    m["contraintes"][0]["min"] = 5
    ecrire(valide, "mcd", m)
    assert "CTR-001" in modification.verifier(valide)["debordements"][0]
    assert "CTR-001" in str(modification.pour_statut(valide)["modification"]["debordements"])


def test_declaration_consommee_par_la_validation_de_son_element(valide, valider):  # noqa: F811
    """Une fois le dictionnaire validé, l'ancienne déclaration n'autorise plus à le changer."""
    declarer(valide, ("modifier", ["ATT-001"], {}), ("modifier", ["ENT-001"], {}))
    dico(valide, lambda x: x[0].update(longueur=80))
    valider()
    dico(valide, lambda x: x[0].update(longueur=90))
    r = modification.verifier(valide)
    assert any("ATT-001" in x and "version 3" in x for x in r["debordements"]), r


@pytest.fixture
def physique(p, valider, monkeypatch):  # noqa: F811
    """Schéma physique validé, sans base disponible."""
    from moteur import dialectes
    from moteur.dialectes.base import BaseIndisponible

    def absente():
        raise BaseIndisponible("Docker n'est pas démarré")
    monkeypatch.setattr(dialectes.charger("postgresql"), "base_jetable", absente)
    cadrer(p, "rapide"), extraire(p), poser_mcd(p), valider()
    ecrire(p, "questions", {"questions": METIER + TECHNIQUE})
    ecrire(p, "decisions", {**DECISIONS, "moteur": {"nom": "postgresql", "saisi": None, "version": "16"}, "exports": []})
    assert pilote.main(["generer", "livres"]) == 0 and valider() == 0
    return p


def test_decisions_comparees(physique, valider):  # noqa: F811
    declarer(physique, ("modifier", ["ATT-001"], {"champs": ["longueur"]}))
    dico(physique, lambda x: x[0].update(longueur=80))
    dec = commun.charger(physique, "decisions")
    dec["cle_primaire"]["exceptions"] = {"ENT-002": "uuid"}
    dec["suppressions"] = [{"association": "REL-001", "action": "cascade"}]
    ecrire(physique, "decisions", dec)
    d = " ".join(modification.verifier(physique)["debordements"])
    assert "cle_primaire" in d and "suppressions" in d and "uuid" in d and "cascade" in d
    valider(), pilote.main(["generer", "livres"])
    assert "suppressions" in str(modification.pour_statut(physique)["modification"]["debordements"]), "la validation du dictionnaire n'efface pas le reste"
    declarer(physique, ("modifier", ["ATT-001", "cle_primaire", "suppressions"], {}))
    r = modification.verifier(physique)
    assert r["conforme"] and any("décisions" in x for x in r["compares"])


def test_ce_qui_n_est_pas_compare_est_dit(valide):
    declarer(valide, ("modifier", ["ATT-001"], {}))
    dico(valide, lambda x: x[0].update(longueur=80))
    r = modification.pour_statut(valide)["modification"]
    assert r["conforme"] and r["compares"][0].startswith("dictionnaire") and "décisions" in " ".join(r["non_compares"])


def test_schema_physique_retouche_signale(physique):
    declarer(physique, ("modifier", ["Q-050"], {}))
    m = commun.charger(physique, "mpd-relationnel")
    m["tables"][0]["colonnes"][-1]["nullable"] ^= True
    ecrire(physique, "mpd-relationnel", m)
    assert any("mpd-relationnel.json" in x for x in modification.verifier(physique)["debordements"])


def test_approbation_sans_contenu_incomparable(p):  # noqa: F811
    from test_parcours import approuver
    cadrer(p), extraire(p), approuver(p)
    declarer(p, ("modifier", ["ATT-001"], {}), version=1)
    with pytest.raises(commun.ErreurProjet, match="contenu non archivé"):
        modification.verifier(p)


def test_statut_et_commande(valide, monkeypatch, capsys):
    declarer(valide, ("modifier", ["ATT-001"], {}))
    dico(valide, lambda x: (x[0].update(longueur=80), x[1].update(longueur=13)))
    assert commun.a_approuver(valide) == ["dictionnaire"]
    capsys.readouterr()
    assert pilote.main(["statut", "livres"]) == 0
    assert "ATT-002" in json.loads(capsys.readouterr().out)["modification"]["debordements"][0]
    assert pilote.main(["verifier-modification", "livres"]) == 0
    assert not json.loads(capsys.readouterr().out)["conforme"]


def test_debordement_montre_avec_la_demande(valide):
    declarer(valide, ("modifier", ["ATT-001"], {}))
    dico(valide, lambda x: x[1].update(longueur=13))
    r = modification.pour_statut(valide)["modification"]
    assert r["declares"] == ["modifier ATT-001 : demandé"]
    assert "ATT-002" in r["debordements"][0] and "sans avoir été déclaré" in r["debordements"][0]


def test_exemple_du_skill_valide():
    """L'exemple donné à l'agent suit le schéma."""
    texte = (commun.SCHEMAS.parent / "skills/modifier/SKILL.md").read_text(encoding="utf-8")
    exemple = json.loads(texte.split("```json\n")[1].split("```")[0])
    assert controles.schema("modification", exemple) == []
    assert "verifier-modification" in texte
    assert all("sources" in c["champs"] for d in exemple["demandes"] for c in d["changements"] if c["type"] == "modifier"), \
        "la demande est citée dans les éléments touchés : leurs sources changent"


def test_la_casquette_fait_montrer_ce_qui_change_et_ce_qui_se_perd():
    texte = (commun.SCHEMAS.parent / "skills/dba/SKILL.md").read_text(encoding="utf-8")
    assert "`changements`" in texte and "`alertes`" in texte
