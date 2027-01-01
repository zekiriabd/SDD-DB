"""Schéma physique neutre, le même pour toutes les bases, calculé depuis le modèle. Sans IA.

Il reprend `mld.Constructeur`, vérifié par `coherence.fidelite`, puis le complète : secrets comparés au caractère près, compteurs jamais négatifs,
textes interdits, liens qui doivent rester égaux, vues tirées des données calculées, et règles que le format ne sait pas dire, écrites en clair.
Les noms viennent d'ici, jamais de l'agent : c'est ce qui permet de comparer un script, puis de faire évoluer la base.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from moteur import bases, coherence, dialectes, documents, ecrans, mld, versions
from moteur.commun import DOCUMENTS, ErreurProjet, charger, famille, parcours
from moteur.dialectes.reserves import bases_reservant
from moteur.mld import ARTICLES, VIDES

LONGUEUR = 55           # PostgreSQL en accepte 63 et MySQL 64 : reste de quoi ajouter _upd ou _rg006
ANCIENNE = 30           # projets commencés avant : leurs contraintes gardent leur nom
NEUVES = ("exclut", "meme_lien")        # contraintes que `mld` ne connaît pas
COMPTEUR = re.compile(r"(^|_)(nb|nbre|nombre|quantite|qte|compteur|effectif|stock|tentatives|occurrences)(_|$)")
# Un prix ou un coût négatif n'existe pas ; un montant, si : un avoir.
PRIX = re.compile(r"(^|_)(prix|cout|tarif|caution)(_|$)")
DECISIONS = {"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}, "nommage": "snake_case", "moteur": {"nom": "autre", "saisi": "schéma neutre", "version": None},
             "exports": [], "suppressions": [], "index": [],
             "choix_par_defaut": ["clé technique : numéro automatique", "noms en minuscules, séparés par « _ »",
                                  "supprimer un élément encore utilisé est refusé"]}
# La question du départ -> la stratégie, et ce que le dossier en dit.
CLES = {"numero": "bigint_auto", "uuid": "uuid", "mixte": "mixte"}
ENTIERES = ("transitions", "verrou", "maximum", "exclut", "meme_lien")      # une contrainte de ce type tient toute la règle qu'elle cite
IMMUABLE = re.compile(r"\bne (se )?(change|modifie|changent|modifient)(nt)? (jamais|plus)|\bimmuables?\b|\bne (peut|peuvent|doit|doivent) (plus|jamais) (être )?(modifi|chang)", re.I)
EXEMPLES = {"preparation": [], "cas": []}


def designation(patte: dict, cible: dict) -> tuple[str, ...]:
    """La table visée, puis le rôle : `agent_retour_id`. Le rôle seul ferait croire à une autre table, `contrat_id` pour un agent."""
    role, table = patte.get("role"), {m.lower() for m in mld.mots(cible["nom"])}
    return (cible["nom"],) if not role else (role,) if table <= {m.lower() for m in mld.mots(role)} else (cible["nom"], role)


class Neutre(mld.Constructeur):
    longueur_max = LONGUEUR

    def nom(self, *parties: str) -> str:
        """`longueur_max` caractères au plus : d'abord les petits mots, puis des mots plus courts, puis une empreinte."""
        maximum = self.longueur_max
        entiers = mld.mots("_".join(parties))
        n = self._assembler(liste := [m for i, m in enumerate(entiers, 1) if m.lower() not in ARTICLES or i == len(entiers)])      # le dernier mot compte : « valable du »
        if len(n) <= maximum:
            return n
        utiles = [m for i, m in enumerate(liste) if not i or m.lower() not in VIDES]
        for taille in (12, 9, 7, 6, 5, 4):
            if len(court := self._assembler([m[:taille] for m in utiles])) <= maximum:
                return court
        return f"{self._assembler([m[:4] for m in utiles])[:maximum - 5].rstrip('_')}_{hashlib.sha256(n.encode()).hexdigest()[:4]}"

    def designation(self, patte: dict, cible: dict) -> tuple[str, ...]:
        return designation(patte, cible)

    def _assembler(self, liste: list[str]) -> str:
        return "_".join(m.lower() for m in liste) if self.dec["nommage"] == "snake_case" else "".join(
            m[:1].upper() + (m[1:].lower() if m.isupper() else m[1:]) for m in liste)

    def attribut(self, t: dict, att: str) -> None:
        """Le nom de la table n'est pas répété dans celui de la colonne, sauf si ce qui reste est un mot réservé ou déjà pris."""
        a, avant = self.dico[att], self.dico[att]["nom"]
        mots, reste = mld.mots(avant), mld.sans_element(avant, t["nom"])
        court = self.nom("_".join(reste)) if reste else ""
        autres = {self.nom(self.dico[x]["nom"]).lower() for x in self._attributs_de(t["origine"]) if x != att} | {c["nom"].lower() for c in t["colonnes"]}
        if reste != mots and court and court.lower() not in autres | {"id"} and not bases_reservant(court):
            self.dico[att] = {**a, "nom": "_".join(reste)}
        super().attribut(t, att)
        self.dico[att] = a

    def _attributs_de(self, origine: str) -> list[str]:
        x = self.ents.get(origine) or self.rels.get(origine) or {"attributs": []}
        return [i for i in x["attributs"] if i in self.dico]


# --- calcul ------------------------------------------------------------------------------------------
def par_defaut(projet: Path) -> dict:
    """Les décisions de départ, avec la clé choisie par l'utilisateur. Sans réponse, ou sans table : celles d'avant cette question, à l'identique."""
    cle = CLES.get((charger(projet, "cadrage") or {}).get("cle"))
    if cle is None or famille(projet):
        return DECISIONS
    return {**DECISIONS, "cle_primaire": {"strategie": cle, "exceptions": {}}, "choix_par_defaut": DECISIONS["choix_par_defaut"][1:]}


def decisions(projet: Path, base: str | None = None) -> dict:
    """Les choix physiques ont tous une valeur par défaut ; `decisions.json` ne dit que ce qui en diffère, puis reçoit le reste."""
    d = _decidees({**par_defaut(projet), **(charger(projet, "decisions") or {})})
    f, cadrage = famille(projet), charger(projet, "cadrage")
    if f in DOCUMENTS:
        seule = base or (cadrage["bases"][0] if len(cadrage["bases"]) == 1 else "")
        nom = seule if seule in ("mongodb", "firestore", "dynamodb") else "autre"
        d["moteur"] = {"nom": nom, "saisi": None if nom != "autre" else ", ".join(cadrage["bases"]), "version": None}
        if d["cle_primaire"]["strategie"] not in ("uuid", "natif", "metier"):
            d["cle_primaire"] = {**d["cle_primaire"], "strategie": "uuid"}
        if d["choix_par_defaut"] in (DECISIONS["choix_par_defaut"], DECISIONS["choix_par_defaut"][1:]):
            d["choix_par_defaut"] = ["identifiant technique : UUID", "forme des documents conseillée d'après les lectures"]
    return d


def _decidees(d: dict) -> dict:
    """Sans ce que le moteur avait conseillé : un conseil se recalcule à chaque fois, sinon il passerait pour une décision."""
    conseils = d.pop("conseils", None) or {}
    if conseils.get("liens") and d.get("documents"):
        d["documents"] = {**d["documents"], "liens": [x for x in d["documents"].get("liens", []) if x not in conseils["liens"]]}
    d["index"] = [x for x in d["index"] if x not in conseils.get("index", [])]
    if conseils.get("cles"):
        d["cle_primaire"] = {**d["cle_primaire"], "exceptions": {k: v for k, v in d["cle_primaire"]["exceptions"].items() if k not in conseils["cles"]}}
    return d


def _famille(projet: Path, dec: dict) -> str | None:
    """Celle de la base dont on écrit le plan : MongoDB et DynamoDB, choisies ensemble, ne se lisent pas de la même façon."""
    return next((f for f, bases in dialectes.FAMILLES.items() if dec["moteur"]["nom"] in bases), famille(projet))


def _entrees(projet: Path) -> tuple[dict, dict, dict, dict]:
    m = charger(projet, "mcd")
    return charger(projet, "dictionnaire"), charger(projet, "regles"), m, charger(projet, "exemples") or EXEMPLES


def construire(projet: Path, base: str | None = None) -> tuple[dict, dict]:
    """(schéma neutre, décisions complètes). ValueError dit ce que le modèle ne permet pas. `base` : le plan d'une seule des bases NoSQL choisies."""
    dico, regles, mcd, ex = _entrees(projet)
    connues = {**mcd, "contraintes": [c for c in mcd["contraintes"] if c["type"] not in NEUVES]}
    dec = decisions(projet, base)
    if famille(projet) in DOCUMENTS:
        connues = {**connues, "contraintes": connues["contraintes"] + _jamais_negatifs(dico, connues)}
        dec = _index(projet, dico, regles, connues, ex, _cles_composees(dico, connues, _formes(projet, dico, regles, connues, ex, dec)))
        genre = _famille(projet, dec)
        mpd = documents.construire(dico, regles, connues, ex, dec, genre, designation)
        pb = coherence.fidelite_documents(connues, dico, mpd, dec, ex, genre, dialectes.garanties(dec["moteur"]["nom"]), regles)
        mpd["regles"] = _regles_en_clair(regles, mcd, sans_table=True, tenues=_tenues(dico, regles, mcd, [
            ("unique" if genre == "uniques" or x["type"] == "cle_tableau" else "check", x) for c in mpd["collections"] for genre in ("uniques", "regles") for x in c[genre]]))
        mpd["avertissements"] = [x for x in mpd["avertissements"] if not x.startswith("Aucun traducteur")]
    else:
        c = Neutre(dico, regles, connues, dec)
        c.longueur_max = LONGUEUR if charger(projet, "cadrage").get("noms_longs") else ANCIENNE
        mpd = json.loads(json.dumps(c.construire()))
        pb = coherence.fidelite(connues, dico, mpd, dec)
        _completer(mpd, c, dico, regles, mcd)
        mpd["hors_base"] = _minimums_dits(mpd, regles, mcd, charger(projet, "cadrage").get("bases") or [])
    if mpd["type"] == "documents":
        mpd["avertissements"] = _regrouper(mpd["avertissements"])
    if pb:
        raise ValueError(f"le schéma ne suit pas le modèle : {pb[0]}")
    return mpd, dec


GROUPES = ((re.compile(r"(\w+) : la clé est « (.+?) » : sa valeur"), "{} : la clé vient du métier, sa valeur ne pourra plus changer. La corriger demande de recréer "
            "le document et chaque référence vers lui"),
           (re.compile(r"([\w.]+) : supprimer un document de \w+ supprime aussi"), "{} : rangés dans leur parent, ils sont supprimés avec lui"))


def _regrouper(avertissements: list[str]) -> list[str]:
    """Une même remarque sur cinq collections se dit une fois."""
    out = list(avertissements)
    for motif, phrase in GROUPES:
        if len(vus := [m[1] for x in out if (m := motif.match(x))]) > 1:
            out = [phrase.format(", ".join(vus)), *(x for x in out if not motif.match(x))]
    return out


def _formes(projet: Path, dico: dict, regles: dict, mcd: dict, ex: dict, dec: dict) -> dict:
    """Forme des documents : ce que le moteur conseille d'après les lectures, partout où rien n'est décidé."""
    from moteur.plan_documents import Plan, en_decision, proposer
    plan = Plan(dico, mcd, dec)
    if not plan.sans_forme:
        return dec
    rels = {r["id"]: r for r in mcd["associations"]}
    conseils = {x["association"]: x for x in proposer(plan, ex.get("lectures", []), ecrans.tous(projet))}
    # Un maximum inventé finirait dans le script : c'est au modélisateur d'en écrire un, en hypothèse.
    if sans := [i for i in plan.sans_forme if "max" in conseils.get(i, {}).get("a_donner", [])]:
        raise ValueError(" ; ".join(f"{i} ({rels[i]['nom']}) : liste dans un document, écris combien d'éléments au plus dans `decisions.documents.liens` : "
                                    + json.dumps({k: conseils[i][k] for k in ("association", "forme", "dans") if k in conseils[i]} | {"max": "?"}, ensure_ascii=False) for i in sans)
                         + " ; et une hypothèse, sujet `imbrication`")
    liens = (dec.get("documents") or {}).get("liens", [])
    neufs = [en_decision(conseils[i], rels[i]["pattes"]) for i in plan.sans_forme if i in conseils]
    return {**dec, "documents": {**(dec.get("documents") or {}), "liens": liens + neufs}, "conseils": {"liens": neufs}}


def _cles_composees(dico: dict, mcd: dict, dec: dict) -> dict:
    """Firestore n'a pas d'unicité : « un rapport par contrat et par jour » se tient par la clé du document, sans rien réserver ailleurs."""
    from moteur.plan_documents import Plan
    exceptions = dec["cle_primaire"]["exceptions"]
    neuves = [i for i in Plan(dico, mcd, dec).composables(dec["moteur"]["nom"]) if i not in exceptions]
    if not neuves:
        return dec
    return {**dec, "cle_primaire": {**dec["cle_primaire"], "exceptions": {**exceptions, **dict.fromkeys(neuves, "composee")}}, "conseils": {**dec.get("conseils", {}), "cles": neuves}}


def _copies(projet: Path, dec: dict) -> list[str]:
    """Recopier une donnée évite des lectures et ajoute des écritures : l'outil dit où cela sert, l'utilisateur tranche, et rien n'est copié sans raison."""
    from moteur import acces_documents
    dico, regles, mcd, ex = _entrees(projet)
    connues = {**mcd, "contraintes": [c for c in mcd["contraintes"] if c["type"] not in NEUVES]}
    c = documents.Constructeur(dico, regles, connues, ex, dec, _famille(projet, dec), designation)
    c.construire()
    noms = {x["id"]: x["nom"] for x in mcd["entites"] + mcd["associations"]}
    if inutiles := acces_documents.copies_inutiles(c):
        return [f"{', '.join(inutiles)} : copie qu'aucune lecture n'emploie ; retire-la de `decisions.documents.copies`"]
    fermees = {q.get("alerte") for q in (charger(projet, "questions") or {"questions": []})["questions"]}
    pb, personnelles = [], {a["id"] for a in dico["donnees"] if a["donnee_personnelle"]}
    for i, x in acces_documents.copies_utiles(c).items():
        if f"COPIE:{i}" in fermees:
            continue
        gains = " ; ".join(f"{l} ouvre " + (f"{len(y['collections'])} documents de plus ({', '.join(y['collections'])})" if y["une_fiche"] else
                                            f"{', '.join(dict.fromkeys(y['collections']))} pour chaque {noms[i]}") for l, y in x["lectures"].items())
        pb.append(f"COPIE:{i} : {gains}. Recopier ces données dans {noms[i]} l'évite, mais chaque changement de l'original devra suivre dans toutes les copies"
                  + (", et une donnée personnelle sera à effacer partout" if any(y["donnee"] in personnelles for y in x["copies"]) else "")
                  + f". Écris la question, sujet `imbrication`, `alerte` COPIE:{i} : recopier (avec le retard accepté) ou relire. Si tu retiens la copie, garde seulement ce qui s'affiche, "
                  f"dans `decisions.documents.copies`, `mise_a_jour` « immediate » pour ce qui touche à la santé, à la sécurité ou à l'argent : {json.dumps(x['copies'], ensure_ascii=False)}")
    for i in dict.fromkeys(y["dans"] for y in (dec.get("documents") or {}).get("copies", [])):
        if f"COPIE:{i}" not in fermees and not any(x.startswith(f"COPIE:{i} ") for x in pb):
            pb.append(f"COPIE:{i} : {noms[i]} garde des données recopiées, et personne n'a dit quel retard est accepté. Écris la question, sujet `imbrication`, `alerte` COPIE:{i}")
    return pb


def _index(projet: Path, dico: dict, regles: dict, mcd: dict, ex: dict, dec: dict) -> dict:
    """Les index que les lectures demandent, ajoutés à ceux déjà décidés : sans eux, chaque lecture parcourt toute la collection."""
    conseils = documents.propositions(dico, regles, mcd, ex, ecrans.tous(projet), dec, _famille(projet, dec), designation)["index"]
    neufs = [{k: x[k] for k in ("table", "attributs", "justification")} for x in conseils]
    return {**dec, "index": dec["index"] + neufs, "conseils": {**dec.get("conseils", {}), "index": neufs}} if neufs else dec


def _compte(a: dict) -> bool:
    """Un nombre d'éléments, un prix : jamais négatif, même si personne n'a pensé à l'écrire."""
    if a.get("calcul") or a["type"] not in ("entier", "grand_entier", "decimal"):
        return False
    nom = mld.simple(a["nom"])
    return bool(COMPTEUR.search(nom) or a["type"] == "decimal" and PRIX.search(nom))


def _jamais_negatifs(dico: dict, mcd: dict) -> list[dict]:
    """La même protection que pour les tables, dans un plan de documents."""
    places = {a for x in mcd["entites"] + mcd["associations"] for a in x["attributs"]}
    bornees = {c.get("attribut") for c in mcd["contraintes"] if c["type"] in ("intervalle", "valeurs")} | {a["id"] for a in dico["donnees"] if a.get("valeurs")}
    return [{"id": a["id"], "type": "intervalle", "attribut": a["id"], "min": 0, "max": None, "min_exclu": False, "max_exclu": False, "justifie_par": [a["id"]]}
            for a in dico["donnees"] if a["id"] in places - bornees and _compte(a)]


def _completer(mpd: dict, c: Neutre, dico: dict, regles: dict, mcd: dict) -> None:
    tables = {t["origine"]: t for t in mpd["tables"]}
    donnees = {a["id"]: a for a in dico["donnees"]}
    pris = {o["nom"].lower() for t in mpd["tables"] for k in ("uniques", "cles_etrangeres", "checks", "index", "transitions", "verrous") for o in t[k]}

    def nommer(*parties: str) -> str:
        base = nom = c.nom(*parties)
        n = 2
        while nom.lower() in pris:
            nom, n = f"{base[:c.longueur_max - 3]}_{n}", n + 1
        pris.add(nom.lower())
        return nom
    for t in mpd["tables"]:
        bornees = {k["expression"].get("colonne") for k in t["checks"] if k["expression"]["type"] in ("intervalle", "valeurs")}
        for col in t["colonnes"]:
            a = donnees.get(col["origine"] or "", {})
            if a.get("secret") and col["type"]["base"] == "texte":
                col["type"]["classement"] = "sensible"
            if a and col["nom"] not in bornees and _compte(a):
                t["checks"].append({"nom": nommer("ck", t["nom"], col["nom"]), "justifie_par": [a["id"]],
                                    "expression": {"type": "intervalle", "colonne": col["nom"], "min": 0, "max": None, "min_exclu": False, "max_exclu": False}})
    for x in mcd["contraintes"]:
        if x["type"] == "exclut":
            origine, (col,) = _place(c, x["id"], x["attribut"])
            tables[origine]["checks"].append({"nom": nommer("ck", tables[origine]["nom"], col, "exclut"), "justifie_par": x["justifie_par"],
                                              "expression": {"type": "exclut", "colonne": col, "textes": x["textes"]}})
        elif x["type"] == "meme_lien":
            _meme_lien(c, tables, x, nommer)
    mpd["vues"] = _vues(dico, mcd, tables, c, nommer)
    mpd["regles"] = _regles_en_clair(regles, mcd, tenues=_tenues(dico, regles, mcd, [
        (genre, x) for t in mpd["tables"] for genre, k in (("unique", "uniques"), ("check", "checks")) for x in t[k]]))
    mpd["avertissements"] = [x for x in mpd["avertissements"] if "clé technique" not in x]
    if cycles := [f"{t['nom']}.{x['colonne']}" for t in mpd["tables"] for x in t["transitions"]]:
        mpd["avertissements"].append(f"{', '.join(cycles)} : une ligne se crée à l'état de départ. Pour reprendre des données existantes, déjà plus avancées, "
                                     "désactive ces triggers le temps du chargement, puis réactive-les")


def _place(c: Neutre, qui: str, ref: str) -> tuple[str, list[str]]:
    if ref not in c.places:
        raise ValueError(f"{qui} : {ref} ne correspond à aucune colonne")
    return c.places[ref]


def _meme_lien(c: Neutre, tables: dict, x: dict, nommer) -> None:
    """« Toujours le même » : la décision et sa demande visent le même contact. Une clé étrangère composée le garantit."""
    direct, via, au_dela = x["lien"], *x["via"]
    (ici, cd), (ici2, cv), (parent, cp) = (_place(c, x["id"], i) for i in (direct, via, au_dela))
    t, p = tables[ici], tables[parent]
    fk = {f["origine"]: f for y in (t, p) for f in y["cles_etrangeres"]}
    if ici != ici2 or fk[via]["table"] != p["nom"] or fk[direct]["table"] != fk[au_dela]["table"]:
        raise ValueError(f"{x['id']} : `lien` et le premier de `via` partent de la même entité, le second de `via` part de l'entité intermédiaire, et "
                         "les deux chemins finissent au même endroit ; sinon, écris la règle avec la destination « trigger »")
    cle = p["cle_primaire"]["colonnes"]
    if not any(u["colonnes"] == [*cle, *cp] for u in p["uniques"]):
        p["uniques"].append({"nom": nommer("uq", p["nom"], *cle, *cp), "colonnes": [*cle, *cp], "ignore_nuls": False, "justifie_par": x["justifie_par"]})
    t["cles_etrangeres"].append({"nom": nommer("fk", t["nom"], *cv, *cd), "colonnes": [*cv, *cd], "table": p["nom"], "colonnes_cibles": [*cle, *cp],
                                 "suppression": "interdire", "origine": x["id"]})


def _vues(dico: dict, mcd: dict, tables: dict, c: Neutre, nommer) -> list[dict]:
    """Une vue par entité qui a des données calculées mais non stockées : total, statut, âge."""
    entite = {e.get("concept"): e["id"] for e in mcd["entites"] if e.get("concept")}
    concept_de = {a["id"]: a["concept"] for a in dico["donnees"]}
    for e in mcd["entites"]:
        for a in e["attributs"]:
            entite.setdefault(concept_de.get(a), e["id"])
    par: dict[str, list[dict]] = {}
    for a in dico["donnees"]:
        if a["calculee"] and a["id"] not in c.places and a["concept"] in entite:
            par.setdefault(entite[a["concept"]], []).append(a)
    return [{"nom": nommer("v", tables[e]["nom"]), "table": tables[e]["nom"],
             "colonnes": [{"nom": c.nom(a["nom"]), "origine": a["id"], "formule": a.get("formule") or a["definition"]} for a in l]} for e, l in par.items()]


def _tenues(dico: dict, regles: dict, mcd: dict, objets: list[tuple[str, dict]]) -> set[str]:
    """Règles qu'un contrôle ou une unicité tient déjà : il les cite, ou l'élément qu'il contrôle vient du même passage du document."""
    def passages(x: dict) -> set[tuple]:
        return {(s["ref"], s.get("citation")) for s in x.get("sources") or []}
    elements = {x["id"]: passages(x) for x in dico["donnees"] + mcd["entites"] + mcd["associations"]}
    cites = {j for _, x in objets for j in x["justifie_par"] if j.startswith("RG")}
    par_genre: dict[str, set[tuple]] = {"unique": set(), "check": set()}
    for genre, x in objets:
        par_genre[genre] |= {s for j in x["justifie_par"] for s in elements.get(j, ())}

    def tenue(r: dict) -> bool:
        voulus = {"unique", "check"} & set(r["destination"] or [])
        siens = {(ref, c) for ref, c in passages(r) if c} | {(r["id"], None)}
        return bool(voulus) and "trigger" not in (r["destination"] or []) and all(siens & par_genre[g] for g in voulus)
    return cites | {r["id"] for r in regles["regles"] if tenue(r)}


def _regles_en_clair(regles: dict, mcd: dict, sans_table: bool = False, tenues: set[str] = frozenset()) -> list[dict]:
    """Règles que la base doit tenir et qu'aucune contrainte ne porte : l'agent choisit trigger, contrainte ou vue."""
    entieres = {j for x in mcd["contraintes"] if x["type"] in ENTIERES for j in x["justifie_par"]}
    portees = set(tenues) | {j for x in mcd["contraintes"] if not (sans_table and x["type"] in NEUVES) for j in x["justifie_par"]}
    cles = {s["ref"] for e in mcd["entites"] if e["identifiant"]["attributs"] for s in e.get("sources") or []}

    def a_tenir(r: dict) -> bool:
        """Être citée par une entité ne suffit pas : pour un contrôle, il faut une contrainte ; pour une unicité, un identifiant."""
        voulu = set(r["destination"] or [])
        return bool(voulu & {"trigger", "check"}) or "unique" in voulu and r["id"] not in cles
    return [{"id": r["id"], "enonce": r["enonce"], **({"precision": r["explication"]} if r.get("explication") else {})} for r in regles["regles"]
            if a_tenir(r) and (r["id"] not in portees or not sans_table and r["id"] not in entieres and r.get("explication") and "trigger" in (r["destination"] or []))]


def immuables(regles: dict, mcd: dict, figees: set[str] = frozenset()) -> list[str]:
    """« Ne change jamais » : ni un type ni un contrôle ne le garantit. Dit au modélisateur, sinon la règle se perd sans bruit."""
    tenues = {j for x in mcd["contraintes"] if x["type"] == "verrou" for j in x["justifie_par"]} | figees
    return [f"{r['id']} (« {r['enonce'][:90]} ») interdit une modification : aucun contrôle ne le garantit seul. Ajoute la destination `trigger`, avec une `explication` qui dit "
            "ce qui est figé, ou `application`, ou une contrainte `verrou`" for r in regles["regles"]
            if IMMUABLE.search(r["enonce"]) and r["id"] not in tenues and not {"trigger", "application"} & set(r["destination"] or [])]


def _minimums(mcd: dict) -> list[tuple[dict, dict]]:
    """(association, patte) des « au moins un » qu'aucune clé ne garantit : l'élément se crée avant ses liens."""
    out = []
    for r in mcd["associations"]:
        cotes = mld.porteur(r["pattes"])
        out += [(r, x) for x in ([cotes[1]] if cotes else r["pattes"]) if x["min"] == 1]
    return out


def _regles_du_minimum(r: dict, patte: dict, regles: dict) -> list[dict]:
    """Les règles que la patte cite, ou à défaut celles de l'association."""
    de_cardinalite = {x["id"]: x for x in regles["regles"] if "cardinalite" in (x["destination"] or [])}
    for porteur in (patte, r):
        if siennes := [de_cardinalite[s["ref"]] for s in porteur.get("sources") or [] if s["ref"] in de_cardinalite]:
            return siennes
    return []


def _minimums_dits(mpd: dict, regles: dict, mcd: dict, choisies: list[str]) -> list[str]:
    """Seul PostgreSQL vérifie « au moins un » à la fin d'une transaction. Le schéma ne dit pas à la fois « trigger » et « non garanti »."""
    hors, noms = list(mpd["hors_base"]), {t["origine"]: t["nom"] for t in mpd["tables"]}
    if "postgresql" not in choisies:
        return hors
    autres = ", ".join(bases.nom(b) for b in choisies if b != "postgresql")
    for r, x in _minimums(mcd):
        if any("trigger" in y["destination"] for y in _regles_du_minimum(r, x, regles)):
            debut = f"{r['nom']} : le minimum de 1 côté {noms.get(x['entite'])} "
            hors = [f"{debut}est vérifié par PostgreSQL, mais pas par {autres} : à contrôler aussi dans l'application" if h.startswith(debut) else h
                    for h in hors if autres or not h.startswith(debut)]
    return hors


def _minimums_oublies(projet: Path) -> list[str]:
    """PostgreSQL sait tenir « au moins un » : ne pas le faire est un choix, il s'écrit."""
    c, regles, mcd = charger(projet, "cadrage"), charger(projet, "regles"), charger(projet, "mcd")
    if parcours(projet) != 2 or famille(projet) in DOCUMENTS or "postgresql" not in (c.get("bases") or []):
        return []
    noms, oublies = {e["id"]: e["nom"] for e in mcd["entites"]}, []
    for r, x in _minimums(mcd):
        siennes = _regles_du_minimum(r, x, regles)
        if not any({"trigger", "application"} & set(y["destination"]) for y in siennes):
            oublies.append(f"{r['id']} {r['nom']} côté {noms.get(x['entite'], x['entite'])} ("
                           + (", ".join(y["id"] for y in siennes) or "aucune règle `cardinalite` citée par cette patte : écris-la") + ")")
    return [f"« au moins un » que rien ne garantit : {' ; '.join(oublies)}. PostgreSQL sait le vérifier à la fin de la transaction : ajoute `trigger` à la destination de la règle, "
            "à côté de `cardinalite`, avec son `explication` ; ou `application`, et l'`explication` dit pourquoi la base ne le vérifie pas"] if oublies else []


def non_tenues(projet: Path) -> list[str]:
    mcd, exceptions = charger(projet, "mcd"), decisions(projet)["cle_primaire"]["exceptions"]
    # Dans un document, une clé tirée du métier ne change jamais : la base le garantit.
    figees = {s["ref"] for e in mcd["entites"] if famille(projet) in DOCUMENTS and exceptions.get(e["id"]) == "metier" for s in e.get("sources") or []}
    return immuables(charger(projet, "regles"), mcd, figees) + _minimums_oublies(projet)


def calculer(projet: Path) -> list[str]:
    """Écrit le schéma neutre et les décisions complètes si quelque chose a changé. Rend ce qui empêche de le calculer."""
    from moteur import controles, traduction
    if pb := non_tenues(projet):
        return pb
    try:
        mpd, dec = construire(projet)
    except (ValueError, KeyError, StopIteration) as exc:
        return [str(exc) if isinstance(exc, ValueError) else f"schéma impossible à construire : {type(exc).__name__} {exc}"]
    voulu, autre = ("mpd-documents", "mpd-relationnel") if famille(projet) in DOCUMENTS else ("mpd-relationnel", "mpd-documents")
    if pb := controles.schema(voulu, mpd) + controles.schema("decisions", dec):
        raise ErreurProjet(f"schéma neutre invalide : {pb[0]}")
    if pb := traduction.refus(projet, mpd) + (_copies(projet, dec) if mpd["type"] == "documents" else []):
        return pb
    (projet / "modele" / f"{autre}.json").unlink(missing_ok=True)
    for nom, neuf in ((voulu, mpd), ("decisions", dec)):
        if charger(projet, nom) != neuf:
            versions.deposer(projet / "modele" / f"{nom}.json", neuf)
    return []


def schema(projet: Path) -> dict | None:
    return charger(projet, "mpd-documents" if famille(projet) in DOCUMENTS else "mpd-relationnel")


# --- le schéma en court, pour l'agent qui le convertit ----------------------------------------------------
def _type(t: dict) -> str:
    n = f"({t['longueur']})" if t.get("longueur") else f"({t['precision']},{t['echelle'] or 0})" if t.get("precision") else ""
    return t["base"] + n + (" SENSIBLE À LA CASSE" if t.get("classement") == "sensible" else f" {t['classement']}" if t.get("classement") else "")


def _si(x: dict | None) -> str:
    if not x:
        return ""
    return f" si {x['colonne']} " + (f"parmi {_liste(x['valeurs'])}" if "valeurs" in x else "vide" if x["vide"] else "rempli")


def _liste(v: list[Any]) -> str:
    return "(" + ", ".join(json.dumps(x, ensure_ascii=False) for x in v) + ")"


def _regle(e: dict) -> str:
    c = e.get("colonne")
    return {"valeurs": lambda: f"{c} parmi {_liste(e['valeurs'])}",
            "intervalle": lambda: " et ".join(x for x in (f"{c} {'>' if e['min_exclu'] else '>='} {e['min']}" if e["min"] is not None else "",
                                                          f"{c} {'<' if e['max_exclu'] else '<='} {e['max']}" if e["max"] is not None else "") if x),
            "comparaison": lambda: f"{e['gauche']} {e['operateur']} {e['droite']}",
            "condition": lambda: f"{_si(e['si']).strip()} : " + " ; ".join(x for x in (
                f"rempli {', '.join(e['obligatoires'])}" if e["obligatoires"] else "", f"vide {', '.join(e['vides'])}" if e["vides"] else "") if x),
            "presence": lambda: f"{e['mode']} rempli parmi {', '.join(e['colonnes'])}",
            "format": lambda: f"{c} a la forme {' ou '.join(e['modeles'])}",
            "exclut": lambda: f"{c} ne contient aucun de {_liste(e['textes'])}"}[e["type"]]()


def _qui(x: dict) -> str:
    return "" if x["garantie"] in (None, *documents.TENUS) else "   [dans l'application]"


def texte(mpd: dict) -> str:
    """Tout ce que le script doit contenir, avec ses noms, et rien d'autre."""
    if mpd["type"] == "documents":
        L = ["* = obligatoire." + ("" if mpd["garanties"]["moteur"] != "autre" else " Ce que chaque base garantit elle-même est dit dans le rapport.")]
        for col in mpd["collections"]:
            L += ["", *(f"COLLECTION {y}" if not i else y for i, y in enumerate(documents.arbre(col)))]
            L += [f"  UNIQUE {u['nom']} : {documents.unicite_en_clair(col, u)}{' ; les documents sans valeur ne comptent pas' if u['ignore_absents'] else ''}{_qui(u)}" for u in col["uniques"]]
            L += [f"  RÈGLE {r['nom']} : {documents.regle_en_clair(col, r)}{_qui(r)}" for r in col["regles"]]
            L += [f"  INDEX {i['nom']} ({', '.join(f['chemin'] + (' décroissant' if f['sens'] != 'croissant' else '') for f in i['champs'])})" for i in col["index"]]
        L += ["", "À TENIR DANS L'APPLICATION" + (", OU PAR LA BASE SI ELLE LE PEUT" if mpd["garanties"]["moteur"] == "autre" else ""), *(f"  {x}" for x in mpd["hors_base"])]
        return "\n".join(L + [f"RÈGLE {r['id']} : {r['enonce']}" for r in mpd.get("regles", [])])
    L = ["Colonnes : nom type, * = obligatoire. FK : -> table(colonnes)."]
    for t in mpd["tables"]:
        L += ["", f"TABLE {t.get('schema', '') + '.' if t.get('schema') else ''}{t['nom']}  -- {' '.join((t['commentaire'] or '').split())[:120]}"]
        for c in t["colonnes"]:
            d = c["defaut"]
            L.append(f"  {c['nom']} {_type(c['type'])}{'' if c['nullable'] else ' *'}{' AUTO' if c['auto'] else ''}"
                     + (f" défaut {json.dumps(d.get('valeur', d.get('fonction')), ensure_ascii=False)}" if d else "")
                     + (f" CALCULÉE {json.dumps(c['calcul'], ensure_ascii=False)}" if c.get("calcul") else ""))
        L.append(f"  PK {t['cle_primaire']['nom']} ({', '.join(t['cle_primaire']['colonnes'])})")
        L += [f"  UNIQUE {u['nom']} ({', '.join(u['colonnes'])}){_si(u.get('condition'))}{' ; plusieurs vides permis' if u['ignore_nuls'] else ''}" for u in t["uniques"]]
        L += [f"  FK {f['nom']} ({', '.join(f['colonnes'])}) -> {f['table']}({', '.join(f['colonnes_cibles'])}) suppression {f['suppression']}" for f in t["cles_etrangeres"]]
        L += [f"  CHECK {k['nom']} : {_regle(k['expression'])}" for k in t["checks"]]
        L += [f"  INDEX {i['nom']} ({', '.join(i['colonnes'])})" for i in t["index"]]
        for x in t["transitions"]:
            L.append(f"  CYCLE {x['nom']} : {x['colonne']} commence par {_liste(x['initiales'])} ; passages {' ; '.join(' -> '.join(p) for p in x['transitions'])}"
                     + "".join(f" ; {i['vers']} interdit si {i['table']}.{i['colonne']} parmi {_liste(i['valeurs'])} (lien {i['liens']})" for i in x["interdit_si"]))
        for v in t["verrous"]:
            d = v["condition"]
            L.append(f"  VERROU {v['nom']} : ligne figée (ni modifiée ni supprimée) si {d['table']}.{d['colonne']} parmi {_liste(d['valeurs'])}"
                     + (f" (lien {d['liens']})" if d["liens"] else "") + (f" ; restent libres {', '.join(v['colonnes_libres'])}" if v["colonnes_libres"] else ""))
        L += [f"  MAXIMUM {m['nom']} : {m['max']} lignes au plus par {m['colonne']}{_si(m.get('condition'))}" for m in t.get("maximums", [])]
    L += [""] + [f"VUE {v['nom']} sur {v['table']} : " + " ; ".join(f"{c['nom']} = {c['formule']}" for c in v["colonnes"]) for v in mpd.get("vues", [])]
    L += [f"RÈGLE {r['id']} : {r['enonce']}" + (f" ({r['precision']})" if r.get("precision") else "") for r in mpd.get("regles", [])]
    return "\n".join(L).rstrip()
