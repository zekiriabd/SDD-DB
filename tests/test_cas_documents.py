"""Cas du modèle en écritures de documents, rejoués sur une petite base simulée qui contrôle chaque règle du plan."""
import copy
import json
import random
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest

from moteur import cas_documents as cd, coherence_documents, controles, dialectes, documents, generation, valeurs
from moteur.dialectes_documents import base as contrat
from test_contraintes import att, ctr, ent, rel
from test_documents import MONGO, commandes, copie, decisions, lien
from test_specialisations import CAS, MONDES, herite, spe

RACINE = Path(__file__).parents[1]
TOUT = {k: "base" for k in (*contrat.GENERALES, *contrat.REGLES, *contrat.UNIQUES, "cle") if k not in (
    "reference", "suppression", "defaut", "copie", "transitions", "verrou", "unique_si_vide", "unique_si_liste", "unique_absents_liste")}


# --- la petite base ---------------------------------------------------------------------
class Base:
    """Refuse ce que les garanties « base » du plan interdisent ; rend le nom des règles enfreintes. N'emprunte rien à `cas_documents`."""

    def __init__(self, mpd, table):
        self.mpd, self.table, self.par_nom = mpd, table, {c["nom"]: c for c in mpd["collections"]}
        self.docs = {c["nom"]: {} for c in mpd["collections"]}

    def jouer(self, op):
        docs = self.docs[op.collection]
        if op.genre == "supprimer":
            assert op.cle in docs, "suppression d'un document absent"
            del docs[op.cle]
            return set()
        if op.genre == "inserer":
            if op.cle in docs and self.table.get("cle") == "base":
                return {"cle"}
            neuf = op.document
        else:
            assert op.cle in docs and (op.poser or op.retirer), "modification sans document ou sans effet"
            neuf = {k: v for k, v in docs[op.cle].items() if k not in op.retirer} | op.poser
            assert neuf == op.document, "`poser` et `retirer` ne mènent pas à `document`"
        pb = self.controler(self.par_nom[op.collection], op.cle, neuf)
        if not pb:
            docs[op.cle] = copy.deepcopy(neuf)
        return pb

    def controler(self, c, cle, doc):
        pb, g = set(), self.mpd["garanties"]

        def objet(champs, data, devant):
            assert set(data) <= {x["nom"] for x in champs} and None not in data.values(), (devant, data)
            for x in champs:
                ici, v = devant + x["nom"], data.get(x["nom"])
                if v is None:
                    if x["obligatoire"]:
                        genre = "minimum_imbrique" if x["nature"] == "objets" or x.get("multiple") else "obligation"
                        pb.update({genre + ":" + ici} if g[genre] == "base" else ())
                    continue
                elements = v if x.get("multiple") else [v]
                assert elements, f"{ici} : liste vide"
                if x.get("multiple") and len(elements) > x["max"]:
                    pb.add("maximum_imbrique:" + ici)
                for e in elements:
                    if x["nature"] == "objets":
                        objet(x["champs"], e, ici + ".")
                    elif not self.type(x["type"], e):
                        pb.update({"type:" + ici} if g["type"] == "base" else ())
                    elif x["type"]["base"] == "texte" and x["type"]["longueur"] and len(e) > x["type"]["longueur"]:
                        pb.update({"longueur:" + ici} if g["longueur"] == "base" else ())
        objet(c["champs"], doc, "")
        t = c["cle"].get("type")
        if t and not self.type(t, cle):
            pb.update({"type:id"} if g["type"] == "base" else ())
        elif t and t["base"] == "texte" and t["longueur"] and len(cle) > t["longueur"]:
            pb.update({"longueur:id"} if g["longueur"] == "base" else ())
        doc = {**doc, "id": cle}
        for r in (r for r in c["regles"] if r["garantie"] == "base"):
            if not self.tient(r, doc):
                pb.add(r["nom"])
        for u in (u for u in c["uniques"] if u["garantie"] == "base"):
            siens = self.lignes(doc, cle, u)
            if any(x in self.lignes(d, k, u) for k, d in self.docs[c["nom"]].items() if k != cle for x in siens):
                pb.add(u["nom"])
        return pb

    @staticmethod
    def type(t, v):
        b = t["base"]
        if b == "decimal":
            try:
                return isinstance(v, str) and Decimal(v) is not None
            except InvalidOperation:
                return False
        if b in ("entier", "grand_entier"):
            return isinstance(v, int) and not isinstance(v, bool)
        if b in ("booleen", "flottant"):
            return isinstance(v, bool if b == "booleen" else (int, float))
        try:
            return isinstance(v, str) and valeurs.lire(v, b) is not None
        except ValueError:
            return False

    @staticmethod
    def elements(doc, chemin):
        """[(élément qui porte le champ, nom)]"""
        *boites, nom = chemin.split(".")
        ici = [doc]
        for b in boites:
            ici = [y for d in ici for x in ([d[b]] if b in d else []) for y in (x if isinstance(x, list) else [x])]
        return [(d, nom) for d in ici]

    def lignes(self, doc, cle, u):
        out, si = [], u.get("si")
        for d, _ in self.elements(doc, u["champs"][0]):
            if si:
                v = d.get(si["chemin"].rpartition(".")[2])
                if not ((v is None) == si["vide"] if "vide" in si else v is not None and str(v) in map(str, si["valeurs"])):
                    continue
            vals = [cle if p == "id" else d.get(p.rpartition(".")[2]) for p in u["champs"]]
            if None not in vals:
                out += [[*vals[:k], y, *vals[k + 1:]] for k, v in enumerate(vals) if isinstance(v, list) for y in v] or [vals]
        return out

    def tient(self, r, doc):
        t = r["type"]
        nombre = lambda v: Decimal(str(v))      # noqa: E731
        if t == "valeurs":
            return all(d.get(n) is None or str(d[n]) in map(str, r["valeurs"]) for d, n in self.elements(doc, r["chemin"]))
        if t == "intervalle":
            def dedans(v):
                try:
                    x, bas, haut = (None if y is None else nombre(y) for y in (v, r["min"], r["max"]))
                except InvalidOperation:
                    x, bas, haut = str(v), r["min"], r["max"]
                return (bas is None or (x > bas if r["min_exclu"] else x >= bas)) and (haut is None or (x < haut if r["max_exclu"] else x <= haut))
            return all(d.get(n) is None or dedans(d[n]) for d, n in self.elements(doc, r["chemin"]))
        if t == "comparaison":
            def lire(v):
                try:
                    return nombre(v)
                except InvalidOperation:
                    return v
            noms = [r[k].rpartition(".")[2] for k in ("gauche", "droite")]
            ops = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, "=": lambda a, b: a == b, "<>": lambda a, b: a != b, ">=": lambda a, b: a >= b, ">": lambda a, b: a > b}
            return all(None in (a, b) or ops[r["operateur"]](lire(a), lire(b)) for d, _ in self.elements(doc, r["gauche"]) for a, b in [[d.get(n) for n in noms]])
        if t == "condition":
            s = r["si"]
            for d, n in self.elements(doc, s["chemin"]):
                v = d.get(n)
                if ((v is None) == s["vide"]) if "vide" in s else v is not None and str(v) in map(str, s["valeurs"]):
                    if any(d.get(p.rpartition(".")[2]) is None for p in r["obligatoires"]) or any(d.get(p.rpartition(".")[2]) is not None for p in r["vides"]):
                        return False
            return True
        if t == "exclusion":
            n = [sum(d.get(p.rpartition(".")[2]) is not None for p in r["elements"]) for d, _ in self.elements(doc, r["elements"][0])]
            return all({"au_plus_un": x <= 1, "au_moins_un": x >= 1, "exactement_un": x == 1}[r["mode"]] for x in n)
        if t == "cle_tableau":
            for d, n in self.elements(doc, r["chemin"]):
                vals = [[e] if not r["champs"] else [e.get(p) for p in r["champs"]] for e in d.get(n, [])]
                if any(v in vals[:k] for k, v in enumerate(vals) if None not in v):
                    return False
            return True
        if t == "sous_type":
            n = sum(self.elements(doc, x["chemin"])[0][0].get(x["chemin"].rpartition(".")[2]) is not None for x in r["enfants"])
            if d := r["discriminant"]:      # le sous-type présent est celui que dit la donnée
                dit = self.elements(doc, d)[0][0].get(d.rpartition(".")[2])
                if any(self.elements(doc, x["chemin"])[0][0].get(x["chemin"].rpartition(".")[2]) is not None and str(dit) != str(x["valeur"]) for x in r["enfants"]):
                    return False
            return not (r["exclusif"] and n > 1 or r["total"] and not n)
        if t == "format":
            motifs = [valeurs._motif(m) for m in r["modeles"]]
            return all(d.get(n) is None or any(m.fullmatch(str(d[n])) for m in motifs) for d, n in self.elements(doc, r["chemin"]))
        return True


def joue(mpd, cas, table):
    """Chaque cas se comporte comme annoncé, et le dit."""
    for c in cas:
        assert c.prevu in contrat.ISSUES and c.prevu != "echec"
        assert bool(c.raison) == (c.prevu in ("application", "sans_objet", "non_joue")), c
        if c.prevu in ("sans_objet", "non_joue"):
            assert not c.operations
            continue
        assert c.operations, c.id
        b, ops = Base(mpd, table), c.preparation + c.operations
        for k, op in enumerate(ops):
            pb = b.jouer(op)
            if c.prevu == "refuse" and op is ops[-1]:
                assert pb & {v.nom or ("cle" if v.genre == "cle" else f"{v.genre}:{v.chemin}") for v in c.vise}, (c, pb)
            else:
                assert not pb, (c.id, c.phrase, c.prevu, k, op, pb)
        if c.prevu == "application":
            assert c.vise == () or all(v.garantie not in ("base", "client") for v in c.vise)


def plan(monkeypatch, mcd, dico, dec, exemples, table, regles=None):
    monkeypatch.setattr(dialectes, "garanties", lambda nom: table)
    mpd = documents.construire(dico, regles or {"regles": []}, mcd, exemples, dec)
    assert controles.schema("mpd-documents", mpd) == []
    assert coherence_documents.fidelite(mcd, dico, mpd, dec, exemples, "document", table) == []
    return mpd


# --- les commandes de la conception, copies comprises --------------------------------------
def ins(i, alias, **v):
    return {"inserer": i, "alias": alias, "valeurs": {k.replace("_", "-"): x for k, x in v.items()}}


def un(i, attendu, *etapes, **viole):
    return {"id": f"CAS-{i:03}", "phrase": f"cas {i}", "attendu": attendu, "justifie_par": ["RG-001"], "etapes": list(etapes), **({"viole": viole} if viole else {})}


def jeu(monkeypatch, *cas, table=TOUT, **k):
    mcd, dico, dec, _ = commandes()
    noms = {a["nom"]: a for a in dico["donnees"]}
    v = {n: {"texte": f"v{n[4:]}", "entier": 1, "decimal": 5, "date": "2026-01-02", "date_heure": "2026-01-02T10:00:00", "booleen": True}[a["type"]]
         for a in noms.values() for n in [a["id"]] if a["obligatoire"] and a["defaut"] is None}

    def plein(i, alias, **autres):
        attributs = next(e for e in mcd["entites"] if e["id"] == i)["attributs"]
        return ins(i, alias, **{a.replace("-", "_"): v[a] for a in attributs if a in v} | autres)
    prep = [plein("ENT-001", "C"), plein("ENT-004", "P"), plein("ENT-002", "CMD", REL_001="C", ATT_010="brouillon"),
            plein("ENT-003", "L", REL_002="CMD", REL_003="P")]
    exemples = {"preparation": prep, "cas": [x(plein) if callable(x) else x for x in cas], "lectures": []}
    mpd = plan(monkeypatch, mcd, dico, {**dec, **k}, exemples, table)
    avant = copy.deepcopy((mpd, exemples))
    out = cd.traduire(mpd, exemples, table)
    assert (mpd, exemples) == avant and out == cd.traduire(mpd, exemples, table), "rien n'est modifié, et deux traductions sont identiques"
    joue(mpd, out, table)
    return mpd, out


def test_un_contenant_et_ses_elements_font_une_ecriture(monkeypatch):
    mpd, (c,) = jeu(monkeypatch, un(1, "accepte", {"modifier": "C", "valeurs": {"ATT-002": "Neuf"}}))
    assert [(o.genre, o.collection) for o in c.preparation] == [("inserer", "client"), ("inserer", "produit"), ("inserer", "commande")]
    client, produit, commande = c.preparation
    ligne, = commande.document["lignes"]
    assert commande.document["client_id"] == client.cle and ligne["produit_id"] == produit.cle
    nom = next(x["nom"] for col in mpd["collections"] if col["nom"] == "client" for x in col["champs"] if x["origine"] == "ATT-002")
    copie_ = next(x["nom"] for col in mpd["collections"] if col["nom"] == "commande" for x in col["champs"] if x["nature"] == "copie")
    assert commande.document[copie_] == client.document[nom]
    # L'original change : l'application met la copie à jour.
    assert [(o.collection, o.poser) for o in c.operations] == [("client", {nom: "Neuf"}), ("commande", {copie_: "Neuf"})]


def test_chaque_sort_d_un_cas(monkeypatch):
    _, cas = jeu(
        monkeypatch,
        lambda p: un(1, "refuse", p("ENT-002", "D", REL_001="C", ATT_014="autre", ATT_010="brouillon"), p("ENT-003", "M", REL_002="D", REL_003="P", ATT_012=0),
                     nature="contrainte", element="CTR-005"),
        un(2, "refuse", {"modifier": "CMD", "valeurs": {"ATT-010": "expédiée"}}, nature="contrainte", element="CTR-003"),
        un(3, "refuse", {"modifier": "CMD", "valeurs": {"ATT-010": "perdue"}}, nature="contrainte", element="CTR-003"),
        lambda p: un(4, "refuse", p("ENT-003", "M", REL_002="CMD", REL_003="P"), nature="identifiant", element="ENT-003"),
        lambda p: un(5, "refuse", p("ENT-001", "D"), nature="identifiant", element="ENT-001"),
        un(6, "refuse", {"supprimer": "L"}, nature="obligation", element="REL-002"),
        lambda p: un(7, "refuse", p("ENT-003", "M", REL_002=None, REL_003="P"), nature="obligation", element="REL-002"),
        un(8, "refuse", {"supprimer": "C"}, nature="lien", element="REL-001"),
        un(9, "refuse", {"modifier": "CMD", "valeurs": {"REL-001": None}}, nature="obligation", element="REL-001"),
        un(10, "refuse", {"modifier": "C", "valeurs": {"ATT-002": "x" * 5000}}, nature="format", element="ATT-002"),
        un(11, "refuse", {"modifier": "C", "valeurs": {"ATT-002": "x"}}),
        un(12, "accepte", {"modifier": "INCONNU", "valeurs": {"ATT-002": "x"}}),
        lambda p: un(13, "accepte", p("ENT-002", "D", REL_001="C", ATT_014="autre", ATT_010="brouillon")))
    vus = [(c.prevu, c.vise[0].genre if c.vise else None) for c in cas]
    assert vus == [("refuse", "intervalle"), ("application", "transitions"), ("refuse", "valeurs"), ("refuse", "cle_tableau"), ("refuse", "unique"),
                   ("refuse", "minimum_imbrique"), ("sans_objet", None), ("application", "suppression"), ("refuse", "obligation"), ("refuse", "longueur"),
                   ("non_joue", None), ("non_joue", None), ("non_joue", None)]
    assert len(cas[0].operations) == 1 and cas[3].operations[0].genre == "modifier" and len(cas[3].operations[0].poser["lignes"]) == 2
    assert "sans lui, il ne peut pas s'écrire" in cas[6].raison and "`viole` absent" in cas[10].raison and "alias inconnu : INCONNU" in cas[11].raison
    assert "la base refuse ce que le cas suppose" in cas[12].raison


def test_une_cle_metier_en_double_depend_de_la_base(monkeypatch):
    cle = {"cle_primaire": {"strategie": "natif", "exceptions": {"ENT-001": "metier"}}}
    for table, attendu in ((TOUT, "refuse"), ({**TOUT, "cle": "application"}, "application")):
        mpd, (a, b) = jeu(monkeypatch, lambda p: un(1, "refuse", p("ENT-001", "D"), nature="identifiant", element="ENT-001"),
                          un(2, "accepte", {"modifier": "C", "valeurs": {"ATT-001": "autre"}}), table=table, **cle)
        assert (a.prevu, a.vise[0].genre, b.prevu) == (attendu, "cle", "non_joue") and "ne se modifie pas" in b.raison
        assert len(a.preparation[1].cle) == 24 and cd.type_cle(mpd, "produit")["base"] == "natif"


def test_convertir_suit_les_types_du_plan(monkeypatch):
    mpd, (c,) = jeu(monkeypatch, un(1, "accepte", {"modifier": "L", "valeurs": {"ATT-016": 7.5}}))
    op, vus = c.operations[0], []
    out = cd.convertir(mpd, op.collection, op.poser, lambda t, v: vus.append(t["base"]) or (Decimal(v) if t["base"] == "decimal" else v))
    ligne = out["lignes"][0]
    assert Decimal("7.5") in ligne.values() and "decimal" in vus and "uuid" in vus and op.poser["lignes"][0] != ligne
    faux = {**op.document, "client_id": "pas un uuid"}
    assert cd.convertir(mpd, "commande", faux, lambda t, v: int(v))["client_id"] == "pas un uuid"


# --- listes de références, cascade, sous-types --------------------------------------------
def test_liste_de_references_et_suppressions(monkeypatch):
    dico = {"donnees": [att(1, "nom x"), att(2, "nom y"), att(3, "nom z")]}
    mcd = {"entites": [ent(1, "X", "ATT-001"), ent(2, "Y", "ATT-002"), ent(3, "Z", "ATT-003")],
           "associations": [rel(1, "VOIR", ("ENT-001", "0,n"), ("ENT-002", "0,n")), rel(2, "AVOIR", ("ENT-003", "1,1"), ("ENT-002", "0,n"))], "contraintes": []}
    x, y, z = ins("ENT-001", "X", ATT_001="a"), ins("ENT-002", "Y", ATT_002="b"), ins("ENT-003", "Z", ATT_003="c", REL_002="Y")
    ex = {"preparation": [x, y, z, ins("REL-001", "V", ENT_001="X", ENT_002="Y")], "lectures": [], "cas": [
        un(1, "refuse", ins("REL-001", "W", ENT_001="X", ENT_002="Y"), nature="identifiant", element="REL-001"),
        un(2, "accepte", {"supprimer": "V"}), un(3, "accepte", {"supprimer": "Y"})]}
    dec = decisions(lien("REL-001", "referencer", dans="ENT-001", max=5), lien("REL-002", "referencer"),
                    suppressions=[{"association": "REL-001", "patte": "ENT-002", "action": "annuler"}, {"association": "REL-002", "action": "cascade"}])
    mpd = plan(monkeypatch, mcd, dico, dec, ex, TOUT)
    a, b, c = cas = cd.traduire(mpd, ex, TOUT)
    joue(mpd, cas, TOUT)
    assert (a.prevu, a.vise[0].genre) == ("refuse", "cle_tableau") and a.preparation[0].document == {"nom_x": "a"}
    assert b.operations[0].retirer == ["y_id"] and b.operations[0].poser == {}
    assert [(o.genre, o.collection) for o in c.operations] == [("modifier", "x"), ("supprimer", "z"), ("supprimer", "y")]


def test_sous_type(monkeypatch):
    dico = {"donnees": [att(1, "nom"), att(2, "siret"), att(3, "prenom"), att(4, "note")]}
    mcd = {"entites": [ent(1, "Personne", "ATT-001"), herite(2, "Societe", "ATT-002"), herite(3, "Particulier", "ATT-003"), ent(4, "Avis", "ATT-004")],
           "associations": [rel(1, "DONNER", ("ENT-004", "1,1"), ("ENT-002", "0,n"))], "contraintes": [], "specialisations": [spe(total=True)]}
    p, s = ins("ENT-001", "P", ATT_001="a", SPE_001="ENT-002"), ins("ENT-002", "S", ATT_002="1", SPE_001="P")
    ex = {"preparation": [p, s, ins("ENT-004", "A", ATT_004="bien", REL_001="S")], "lectures": [], "cas": [
        un(1, "refuse", ins("ENT-003", "Q", ATT_003="z", SPE_001="P"), nature="contrainte", element="SPE-001"),
        un(2, "accepte", {"modifier": "S", "valeurs": {"ATT-002": "2"}})]}
    mpd = plan(monkeypatch, mcd, dico, decisions(lien("REL-001", "referencer")), ex, TOUT)
    a, b = cas = cd.traduire(mpd, ex, TOUT)
    joue(mpd, cas, TOUT)
    assert [o.collection for o in a.preparation] == ["personne", "avis"] and a.preparation[1].document["societe_id"] == a.preparation[0].cle
    assert (a.prevu, a.vise[0].genre) == ("refuse", "sous_type") and b.operations[0].poser == {"societe": {"siret": "2"}}


@pytest.mark.parametrize("nom", ["deux niveaux", "XT", "donnee facultative"])
def test_un_sous_type_annonce_mais_non_ecrit_n_est_pas_un_refus(monkeypatch, nom):
    """Le document n'a que le sous-objet : annoncer un autre sous-type que celui qu'il porte ne s'y voit pas."""
    mcd, dico = MONDES[nom]
    ex = {"lectures": [], **copy.deepcopy(CAS), "cas": [c for c in CAS["cas"] if c["id"] in ("CAS-002", "CAS-003", "CAS-005")]}
    ex["preparation"][0]["valeurs"]["ATT-007"] = "cli"
    mpd = plan(monkeypatch, mcd, dico, decisions(lien("REL-001", "referencer")), ex, TOUT)
    cas = cd.traduire(mpd, ex, TOUT)
    joue(mpd, cas, TOUT)            # tout cas annoncé « refuse » doit l'être vraiment
    if nom == "deux niveaux":
        assert {c.id: c.prevu for c in cas} == {"CAS-002": "sans_objet", "CAS-003": "sans_objet", "CAS-005": "sans_objet"}
    if nom == "XT":         # « lea » n'a aucun sous-type, alors qu'il en faut un : le scénario ne se joue pas, la base n'est pas en faute
        ex["cas"] = [c for c in CAS["cas"] if c["id"] == "CAS-001"]
        seul, = cd.traduire(mpd, ex, TOUT)
        assert seul.prevu == "non_joue" and "sans aucun de ses sous-types" in seul.raison
    if nom == "donnee facultative":     # la donnée « sorte » dit client, le sous-objet dit enseignant : là, c'est un vrai refus
        assert cas[0].prevu == "refuse" and cas[0].vise[0].genre == "sous_type"


# --- projets entiers, plans au hasard --------------------------------------------------------
def au_hasard(alea, dico, mcd, dec):
    """Une forme, une clé et des copies tirées au sort ; None si le plan est impossible."""
    liens, suppressions, copies = [], list(dec["suppressions"]), []
    for r in mcd["associations"]:
        p, n = r["pattes"], alea.randrange(len(r["pattes"]))
        forme = alea.choice(("imbriquer", "referencer") if any(x["max"] == "1" for x in p) and len(p) == 2 else ("imbriquer", "collection", "referencer"))
        if forme == "imbriquer" and any(x["max"] == "1" for x in p):
            n = next((k for k, x in enumerate(p) if x["max"] != "1"), n)
        k = {"dans": p[n].get("role") or p[n]["entite"], "max": alea.choice((30, 60))} if forme != "collection" else {}
        if forme == "referencer" and any(x["max"] == "1" for x in p) or p[n]["max"] == "1":
            k.pop("max", None)
        if forme == "referencer" and any(x["max"] == "1" for x in p):
            k = {}
        if forme == "imbriquer":
            suppressions = [s for s in suppressions if s["association"] != r["id"] or s["action"] != "interdire"]
            suppressions = [s for s in suppressions if s["association"] != r["id"]] + [{"association": r["id"], "patte": p[n].get("role") or p[n]["entite"], "action": "cascade"}] * (len(p) == 2)
        elif forme == "referencer" and not any(x["max"] == "1" for x in p) or alea.random() < .3:
            suppressions = [s for s in suppressions if s["association"] != r["id"]]
        for a in next(e for e in mcd["entites"] if e["id"] == p[1 - n if len(p) == 2 else 0]["entite"])["attributs"][:2]:
            if alea.random() < .3:
                copies.append(copie(a, p[n]["entite"] if forme == "referencer" else r["id"], r["id"]))
        liens.append(lien(r["id"], forme, **k))
    exceptions = {e["id"]: "metier" for e in mcd["entites"] if len(e["identifiant"]["attributs"]) == 1 and not e["identifiant"].get("relatif_a") and alea.random() < .3}
    return {**{k: v for k, v in dec.items() if k not in ("schema", "index_ecartes")}, "index": [], "moteur": MONGO, "suppressions": suppressions, "exports": [],
            "cle_primaire": {"strategie": alea.choice(("uuid", "natif")), "exceptions": exceptions}, "documents": {"liens": liens, "copies": copies}}


@pytest.mark.parametrize("projet", ["tests/exemple", "projets/gestion-stock/modele"])
def test_un_projet_entier_sur_des_plans_au_hasard(projet, monkeypatch):
    if not (RACINE / projet / "exemples.json").is_file():
        pytest.skip("projet absent de ce poste")
    dico, regles, mcd, exemples, dec = (json.loads((RACINE / projet / f"{n}.json").read_text(encoding="utf-8")) for n in generation.ENTREES)
    alea, joues, sorts, formes = random.Random(7), 0, set(), set()
    for _ in range(400):
        choix, table = au_hasard(alea, dico, mcd, dec), {k: v for k, v in TOUT.items() if alea.random() < .9}
        for sans_copie in (False, True):
            if sans_copie:
                choix["documents"]["copies"] = []
            try:
                mpd = plan(monkeypatch, mcd, dico, choix, exemples, table, regles)
                break
            except ValueError:
                mpd = None
        if mpd is None:
            continue
        cas = cd.traduire(mpd, exemples, table)
        assert [c.id for c in cas] == [c["id"] for c in exemples["cas"]] and not any("interrompue" in c.raison for c in cas)
        joue(mpd, cas, table)
        joues, sorts = joues + 1, sorts | {(c.attendu, c.prevu) for c in cas}
        formes |= {(l["forme"], bool(choix["documents"]["copies"])) for l in choix["documents"]["liens"]}
        if joues == 150:
            break
    print(joues, sorted(sorts), sorted(formes))
    assert joues >= 10 and {("accepte", "accepte"), ("refuse", "refuse"), ("refuse", "application")} <= sorts
    assert {f for f, _ in formes} >= {"imbriquer", "referencer"}
