"""Contrôles sans IA des fichiers du modèle. Chaque fonction rend une liste de problèmes."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, ValidationError
from jsonschema.validators import extend

from moteur import calcul, exemples as cas_neutres
from moteur import coherence, conversion, dialectes, documents, droits, ecrans, hypotheses, lectures, legacy, liens, mld, phrases, refus, relectures, valeurs
from moteur.commun import DOCUMENTS, DOSSIERS, SCHEMAS, charger, famille, sha_fichier


def _motif(v, motif: str, x: Any, _):
    """Le `$` de Python accepte un saut de ligne final, pas celui de JSON Schema."""
    if v.is_type(x, "string") and not re.search(re.sub(r"\$$", r"\\Z", motif), x):
        yield ValidationError(f"{x!r} does not match {motif!r}")


VALIDATEUR = extend(Draft202012Validator, {"pattern": _motif})

SUJETS_METIER = ("identification", "cycle_de_vie", "historisation", "suppression", "droits",
                 "donnees_personnelles", "formats", "synonymes", "acces_simultanes", "tracabilite",
                 "acteurs", "restitutions", "sous_types", "valeurs_multiples", "referentiels")
SUJETS_PAR_CONCEPT = hypotheses.PAR_CONCEPT
# Ce qui fixe les entités d'abord, puis leurs identifiants et leurs liens ; le reste ensuite.
ORDRE = ("contradiction", "perimetre", "acteurs", "synonymes", "identification", "sous_types", "cardinalite", "valeurs_multiples",
         "historisation", "cycle_de_vie", "suppression", "referentiels", "reprise_existant")
SUJETS_TECHNIQUES = ("cle_primaire", "nommage", "transactions", "volumes",
                     "moteur", "version", "exports")
# NoSQL : le moteur d'abord, car ses limites jugent le plan des documents.
SUJETS_NOSQL = ("moteur", "version", "imbrication", "cle_primaire", "nommage", "transactions", "volumes", "exports")
FACULTATIFS_NOSQL = ("type_base", "recherche")
# Fichiers posés par le système ou par un logiciel ouvert : ce ne sont pas des sources.
PARASITES = re.compile(r"^(~\$|\.)|^(thumbs\.db|desktop\.ini)$", re.I)
LOT = 4                 # questions posées à la fois
SANS_TRACE = ("aucune relecture scellée ni validation ne le connaît : corrige l'identifiant s'il est faux ; s'il a été abandonné avant, retire-le "
              "et ajoute-le à la `raison` de la question")
ECHELLE_MAX = 30        # la plus stricte : MySQL
PRECISION_MAX = 38      # la plus stricte des quatre bases : SQL Server et Oracle
# Types qui ont un ordre, et leur famille : deux données se comparent dans la même famille.
ORDONNES = {"entier": "nombre", "grand_entier": "nombre", "decimal": "nombre", "flottant": "nombre", "texte": "texte", "date": "date", "date_heure": "date_heure",
            "date_heure_fuseau": "date_heure_fuseau", "heure": "heure"}


def schema(nom: str, donnees: Any) -> list[str]:
    s = json.loads((SCHEMAS / f"{nom}.schema.json").read_text(encoding="utf-8"))
    return [f"{nom}.json, {'/'.join(map(str, e.absolute_path)) or 'racine'} : {e.message[:200]}"
            for e in sorted(VALIDATEUR(s).iter_errors(donnees), key=lambda e: list(map(str, e.absolute_path)))]


def fichiers_entrees(projet: Path) -> list[dict[str, str]]:
    out = []
    for dossier, nature in DOSSIERS.items():
        base = projet / "entrees" / dossier
        for f in sorted(p for p in base.rglob("*") if p.is_file() and not PARASITES.search(p.name)) if base.is_dir() else []:
            out.append({"chemin": f.relative_to(projet).as_posix(), "nature": nature,
                        "sha256": sha_fichier(f)})
    return out


def non_classes(projet: Path) -> list[str]:
    """Un fichier déposé hors des quatre sous-dossiers serait ignoré : le dire, et demander ce qu'il est."""
    base = projet / "entrees"
    return [f"fichier non classé : {f.relative_to(projet).as_posix()} ; range-le dans {', '.join(DOSSIERS)}"
            for f in sorted(base.rglob("*")) if f.is_file() and not PARASITES.search(f.name)
            and f.relative_to(base).parts[0] not in DOSSIERS] if base.is_dir() else []


def cadrage(projet: Path) -> list[str]:
    c = charger(projet, "cadrage")
    pb = schema("cadrage", c)
    if pb:
        return pb
    if "famille" in c and c["type_base"] != "nosql":
        return ["cadrage.json, famille : seulement pour une base NoSQL ; retire-la, ou change `type_base`"]
    if pb := non_classes(projet):
        return pb
    reels = {f["chemin"]: f for f in fichiers_entrees(projet)}
    declares = {s["chemin"]: s for s in c["sources"]}
    pb += [f"source non inventoriée : {k}" for k in reels.keys() - declares.keys()]
    pb += [f"source introuvable : {k}" for k in declares.keys() - reels.keys()]
    for k in reels.keys() & declares.keys():
        if declares[k]["sha256"] != reels[k]["sha256"]:
            pb.append(f"source modifiée depuis le cadrage : {k}")
        if declares[k]["nature"] != reels[k]["nature"]:
            pb.append(f"nature incohérente avec le dossier : {k}")
    return sorted(pb) + _doublons("sources", c["sources"]) + legacy.declarations(c["sources"])


def _doublons(titre: str, elements: list[dict]) -> list[str]:
    return [f"{titre} : identifiant en double {i}"
            for i, n in Counter(e["id"] for e in elements).items() if n > 1]


def _normal(texte: str) -> str:
    texte = unicodedata.normalize("NFKC", texte)        # « é » en un ou deux caractères, espace insécable, ligature
    return re.sub(r"\s+", " ", texte.replace("\\|", "|").replace("’", "'")).strip().lower()


class Texte(str):
    """Texte vérifiable. `partiel` : des pages scannées manquent, une citation s'y repère par son `lieu`."""
    partiel = False


def _pages(lieu: str) -> set[int]:
    """Pages citées par un `lieu` : « page 2 », « p. 2, en bas », « pages 2 et 4 », « pages 2 à 4 »."""
    out: set[int] = set()
    for m in re.finditer(r"\b(?:pages|pp)\.?\s*(\d+(?:\s*(?:,|et|ou|à|-|–)\s*\d+)*)|\b(?:page|p)\.?\s*(?:n°\s*)?(\d+)", _normal(lieu)):
        for x in re.finditer(r"(\d+)(?:\s*(?:à|-|–)\s*(\d+))?", m[1] or m[2]):
            debut, fin = int(x[1]), int(x[2] or x[1])
            out |= {debut, fin} | set(range(debut, min(fin, debut + 1000)))
    return out


def _lieu_accepte(lieu: str | None, texte: Texte | None, scannees: list[int] | None) -> bool:
    """`lieu` remplace la citation seulement là où il n'y a pas de texte : une image, ou une page scannée."""
    if not lieu or texte is not None and not texte.partiel:
        return False
    if not scannees:        # image, ou document converti avant que les numéros soient gardés
        return True
    pages = _pages(lieu)
    return pages <= set(scannees) if pages else texte is None and len(scannees) == 1


def texte_source(projet: Path, source: str) -> Texte | None:
    """Texte vérifiable d'une source, ou None (image, document entièrement scanné)."""
    chemin = projet / source
    if conversion.a_convertir(chemin):
        fiches = conversion.registre(projet)
        if conversion.etat(projet, source, fiches) or fiches[source]["refus"]:
            return Texte("")        # Markdown absent ou périmé : aucune citation n'est prouvée
        if fiches[source]["vide"]:
            return None
        md = conversion.texte_converti(projet, source)
        if chemin.suffix.lower() == ".csv":
            md += " " + conversion.texte_brut(chemin)
        t = Texte(_normal(md))
        t.partiel = any(x.startswith(conversion.SCANNEES) for x in fiches[source]["pertes"])
        return t
    ext = chemin.suffix.lower()
    if ext in (".html", ".htm"):
        from lxml import html
        brut = conversion.texte_brut(chemin)
        # Texte affiché, puis code brut : libellés et attributs (placeholder, value…).
        return Texte(_normal(" ".join(html.fromstring(brut).itertext()) + " " + brut) if brut.strip() else "")
    return Texte(_normal(conversion.texte_brut(chemin))) if ext in conversion.TEXTES else None


def _sources(projet: Path, elements: list[dict], connus: dict[str, set[str]],
             textes: dict[str, str | None]) -> list[str]:
    pb = []
    scannees = {s["id"]: conversion.pages_scannees(projet, s["chemin"]) for s in charger(projet, "cadrage")["sources"]}
    for e in elements:
        for s in e["sources"]:
            if s["ref"] not in connus[s["type"]]:
                pb.append(f"{e['id']} : source inconnue {s['ref']}")
            elif s["type"] == "source":
                t, pages = textes[s["ref"]], scannees[s["ref"]]
                if _lieu_accepte(s.get("lieu"), t, pages):
                    continue
                liste = f" ; page(s) scannée(s), à nommer dans `lieu` : {', '.join(map(str, pages))}" if pages else ""
                if t is None:
                    pb.append(f"{e['id']} : précise le lieu dans {s['ref']} (image ou PDF){liste}")
                elif _normal(s["citation"]) not in t:
                    pb.append(f"{e['id']} : citation introuvable dans {s['ref']} : « {s['citation'][:80]} »{liste}")
    return pb


def _references(projet: Path) -> tuple[dict[str, set[str]], dict[str, str | None]]:
    c = charger(projet, "cadrage")
    connus = {"source": {s["id"] for s in c["sources"]},
              "regle": {r["id"] for r in (charger(projet, "regles") or {"regles": []})["regles"]},
              "question": {q["id"] for q in (charger(projet, "questions") or {"questions": []})["questions"]}}
    return connus, {s["id"]: texte_source(projet, s["chemin"]) for s in c["sources"]}


def extraction(projet: Path) -> list[str]:
    noms = ("dictionnaire", "regles", "questions")
    contenu = {n: charger(projet, n) for n in noms}
    pb = [f"{n}.json manquant" for n in noms if contenu[n] is None]
    for n in noms:
        if contenu[n] is not None:
            pb += schema(n, contenu[n])
    if (e := charger(projet, "ecrans")) is not None:
        pb += schema("ecrans", e)
    if pb:
        return pb
    d, r, q = contenu["dictionnaire"], contenu["regles"]["regles"], contenu["questions"]["questions"]
    for titre, liste in (("concepts", d["concepts"]), ("donnees", d["donnees"]), ("regles", r), ("questions", q),
                         ("dependances", d.get("dependances", [])), ("liens", d.get("liens", [])), ("ecrans", ecrans.tous(projet))):
        pb += _doublons(titre, liste)
    connus, textes = _references(projet)
    pb += _sources(projet, d["concepts"] + d["donnees"] + r + d.get("dependances", []) + liens.sourcables(d)
                   + [x for x in q if x.get("sources")], connus, textes)
    pb += liens.inventaire(d, q) + ecrans.inventaire(
        projet, textes, _normal, lambda lieu, ref: _lieu_accepte(lieu, textes[ref], conversion.pages_scannees(
            projet, next(s["chemin"] for s in charger(projet, "cadrage")["sources"] if s["id"] == ref))))
    pb += coherence.contradictions_tranchees(q) + _dependances(q) + _series(q)
    concepts = {c["id"] for c in d["concepts"]}
    elements = concepts | connus["source"] | connus["regle"] | {a["id"] for a in d["donnees"]} | {l["id"] for l in d.get("liens", [])}
    elements |= {x["id"] for x in ecrans.tous(projet)}
    perdus = [(x["id"], i) for x in q for i in x.get("concerne", [])
              if i not in elements and i.split("-")[0] in ("CPT", "ATT", "RG", "SRC", "LIE", "ECR")]
    anciens = [(x["id"], a["id"]) for x in q for a in x.get("concernait", [])]
    if perdus or anciens:
        existe = relectures.ayant_existe(projet)
        pb += [f"{x} : concerne un élément inconnu {i} ; " + ("s'il a été abandonné, déplace-le dans `concernait`, avec la raison"
                                                             if i in existe else SANS_TRACE) for x, i in perdus]
        pb += [f"{x} : `concernait` cite {i}, toujours présent : mets-le dans `concerne`" for x, i in anciens if i in elements]
        pb += [f"{x} : `concernait` cite {i}, que le moteur n'a jamais vu dans ce projet ; {SANS_TRACE}" for x, i in anciens if i not in elements | existe]
    pb += [f"{a['id']} : concept inconnu {a['concept']}" for a in d["donnees"] if a["concept"] not in concepts]
    pb += [x for a in d["donnees"] for x in _precision(a)]
    for x in d.get("dependances", []):
        pb += [f"{x['id']} : donnée inconnue {a}" for a in x["determinant"] + x["determine"] if a not in elements]
        pb += [f"{x['id']} : {a} est déjà dans `determinant`, retire-le de `determine`"
               for a in x["determine"] if a in x["determinant"]]
    pb += [f"{a['id']} ({a['nom']}) : une formule est donnée, mais la donnée n'est pas calculée" for a in d["donnees"]
           if a.get("formule") and not a["calculee"]]
    par_id = {a["id"]: a for a in d["donnees"]}
    pb += [x for a in d["donnees"] for x in calcul.defauts(a, par_id)]
    pb += [f"{a['id']} ({a['nom']}) : `fige_quand` est rempli, mais la donnée n'est pas figée" for a in d["donnees"]
           if a.get("fige_quand") and not a["figee"]]
    citees = {s["ref"] for e in d["concepts"] + d["donnees"] + r + d.get("dependances", []) + liens.sourcables(d) for s in e["sources"]}
    # Un écran est suivi par son inventaire : l'ignorer en bloc, ou ne pas le citer, n'y change rien.
    citees |= {i["source"] for i in d["ignores"]} | {e["source"] for e in ecrans.tous(projet)}
    pb += [f"source jamais utilisée : {s}" for s in sorted(connus["source"] - citees)] + legacy.oublis(projet, d)
    return pb


def _precision(a: dict) -> list[str]:
    """Un décimal tient dans les quatre bases : 38 chiffres au plus, et pas plus de décimales que de chiffres."""
    pr, ec, ici = a.get("precision"), a.get("echelle"), f"{a['id']} ({a['nom']})"
    if a["type"] != "decimal" or (pr is None and ec is None):
        return []
    if pr is None:
        return [f"{ici} : {ec} décimales sans précision ; donne aussi le nombre total de chiffres"]
    if not 1 <= pr <= PRECISION_MAX:
        return [f"{ici} : précision {pr} refusée, de 1 à {PRECISION_MAX} chiffres"]
    if ec is not None and ec > ECHELLE_MAX:
        return [f"{ici} : échelle {ec} refusée, {ECHELLE_MAX} décimales au plus"]
    if ec is not None and ec > pr:
        return [f"{ici} : échelle {ec} supérieure à la précision {pr}"]
    return []


def _types_des_contraintes(contraintes: list[dict], donnees: dict[str, dict]) -> list[str]:
    """Une contrainte ne s'écrit que sur des types qui lui donnent un sens, quelle que soit la base."""
    pb = []

    def decrit(a: str) -> str:
        return f"{a} ({donnees[a]['nom']}, {donnees[a]['type']})"
    for c in contraintes:
        if "valeurs" in c.get("si", {}) and (a := c["si"]["attribut"]) in donnees and donnees[a]["type"] is not None:
            pb += [f"{c['id']} : condition impossible sur {decrit(a)}, {faux}" for v in c["si"]["valeurs"]
                   if (faux := coherence.defaut_invalide({**donnees[a], "defaut": v}))]
        if c["type"] == "intervalle":
            a = c["attribut"]
            famille = ORDONNES.get(donnees[a]["type"]) if a in donnees and donnees[a]["type"] is not None else None
            if a not in donnees or donnees[a]["type"] is None:
                continue
            if famille in (None, "texte"):
                pb.append(f"{c['id']} : un intervalle ne borne qu'un nombre, une date ou une heure, pas {decrit(a)}")
                continue
            for x in (c["min"], c["max"]):
                if famille == "nombre" and isinstance(x, str):
                    pb.append(f"{c['id']} : la borne « {x} » doit être un nombre, comme {decrit(a)}")
                elif famille != "nombre" and x is not None and (
                        faux := coherence.defaut_invalide({**donnees[a], "defaut": str(x)})):
                    pb.append(f"{c['id']} : borne d'intervalle impossible pour {decrit(a)}, {faux.split(', ou la fonction')[0]}")
        elif c["type"] == "format":
            a = c["attribut"]
            if a in donnees and donnees[a]["type"] not in (None, "texte"):
                pb.append(f"{c['id']} : un format ne contrôle qu'un texte, pas {decrit(a)}")
            elif a in donnees and (n := donnees[a].get("longueur")):
                pb += [f"{c['id']} : la forme « {m} » dépasse les {n} caractères de {decrit(a)}"
                       for m in c["modeles"] if valeurs.longueur_minimale(m) > n]
        elif c["type"] == "comparaison":
            g, d = c["gauche"], c["droite"]
            if g not in donnees or d not in donnees or None in (donnees[g]["type"], donnees[d]["type"]):
                continue
            tg, td = donnees[g]["type"], donnees[d]["type"]
            if "json" in (tg, td):
                pb.append(f"{c['id']} : un contenu JSON ne se compare pas, {decrit(g)} et {decrit(d)}")
                continue
            if ORDONNES.get(tg, tg) != ORDONNES.get(td, td):
                pb.append(f"{c['id']} : comparaison entre deux types incompatibles, {decrit(g)} et {decrit(d)}")
            elif c["operateur"] not in ("=", "<>") and tg not in ORDONNES:
                pb.append(f"{c['id']} : comparaison « {c['operateur']} » impossible, {decrit(g)} n'a pas d'ordre")
    return pb


def _series(questions: list[dict]) -> list[str]:
    """Un sujet se pose dans sa série. `suppression` se précise côté par côté dans la série technique."""
    pb = []
    for q in questions:
        interdits = {*SUJETS_TECHNIQUES, *SUJETS_NOSQL, *FACULTATIFS_NOSQL} if q["serie"] == "metier" else {*SUJETS_METIER, "reprise_existant"} - {"suppression"}
        if q["sujet"] in interdits:
            autre = "technique" if q["serie"] == "metier" else "metier"
            pb.append(f"{q['id']} : le sujet « {q['sujet']} » se pose dans la série {autre}")
    return pb


def _dependances(questions: list[dict]) -> list[str]:
    """Une dépendance désigne une question qui existe, et l'on peut toujours commencer quelque part."""
    dep = {q["id"]: q.get("depend_de", []) for q in questions}
    pb = [f"{i} : dépend d'une question inconnue {x}" for i, l in dep.items() for x in l if x not in dep]
    faites: set[str] = set()
    while neuves := {i for i, l in dep.items() if i not in faites and all(x in faites or x not in dep for x in l)}:
        faites |= neuves
    boucle = sorted(dep.keys() - faites)
    return pb + ([f"dépendances en boucle entre questions : {', '.join(boucle)}"] if boucle else [])


def _fiches(dico: dict) -> list[str]:
    """Une ligne par concept dont une donnée stockée n'a pas encore son type ou son caractère obligatoire."""
    pb = []
    for c in dico["concepts"]:
        manque = [f"{a['nom']} : {' et '.join(x for x, vide in (('type', a['type'] is None), ('obligatoire ou non', a['obligatoire'] is None)) if vide)}"
                  for a in dico["donnees"] if a["concept"] == c["id"] and not a["calculee"] and None in (a["type"], a["obligatoire"])]
        if manque:
            pb.append(f"fiche à confirmer, {c['id']} ({c['nom']}) : {' ; '.join(manque)}")
    return pb


def _sans_effet(projet: Path, tout: bool) -> list[str]:
    """Réponses qu'aucun élément ne cite. Avant le modèle (`tout` faux), les cardinalités attendent encore leur place."""
    citees: set[str] = set()
    for nom in ("dictionnaire", "regles", "mcd", "exemples", "ecrans"):
        if (c := charger(projet, nom)) is not None:
            citees |= set(re.findall(r'"(Q-\d{3,})"', json.dumps(c)))
    return [f"{q['id']} : réponse reportée dans aucun élément ; cite-la comme source là où elle joue, ou explique dans "
            f"`sans_effet` pourquoi elle ne change rien : {q['question']}"
            for q in charger(projet, "questions")["questions"]
            if q["serie"] == "metier" and q["statut"] == "repondue" and q["id"] not in citees and not q.get("sans_effet")
            and not q.get("alerte") and (tout or q["sujet"] != "cardinalite")]


def _a_poser(projet: Path, serie: str) -> tuple[list[dict], list[dict], set[str]]:
    """(questions à poser maintenant, questions qui attendent une autre réponse, identifiants ouverts)."""
    qs = [q for q in charger(projet, "questions")["questions"] if q["serie"] == serie]
    ouvertes = {q["id"] for q in qs if q["statut"] in ("ouverte", "differee")}
    # Ce qui change le modèle se demande avant la validation, même si l'agent l'a dit non bloquant.
    c = hypotheses.Contexte(projet)
    voulues = {q["id"] for q in qs if q["id"] in ouvertes and (q["bloquante"] or hypotheses.a_poser(q, c))}
    while plus := {x for q in qs if q["id"] in voulues for x in q.get("depend_de", []) if x in ouvertes} - voulues:
        voulues |= plus
    a_poser = sorted((q for q in qs if q["id"] in voulues),
                     key=lambda q: hypotheses.rang(q, c, ORDRE))
    pretes = [q for q in a_poser if not ouvertes & set(q.get("depend_de", []))]
    return pretes, [q for q in a_poser if q not in pretes], ouvertes


def questionnaire(projet: Path, serie: str) -> list[str]:
    """Ce qui reste à demander pour clore une série. Une question non bloquante attend : `questions_en_attente`."""
    pretes, attendent, ouvertes = _a_poser(projet, serie)
    c = hypotheses.Contexte(projet)
    pb = [f"{q['id']} {_attente(q)} ({'bloquante' if q['bloquante'] else hypotheses.a_poser(q, c) or 'une question bloquante en dépend'}) : {q['question']}"
          for q in pretes]
    pb += [f"{q['id']} attend la réponse à {', '.join(x for x in q['depend_de'] if x in ouvertes)}, ne la pose pas encore"
           for q in attendent]
    return pb + _autres_points(projet, serie)


def resume(projet: Path) -> dict[str, Any]:
    """La série métier en bref, pour le statut : le prochain lot, sur un même sujet, et le nombre de ce qui reste."""
    pretes, attendent, ouvertes = _a_poser(projet, "metier")
    c = hypotheses.Contexte(projet)
    # Un détail encore ouvert rejoint le tableau d'hypothèses, sauf s'il attend déjà quelqu'un. Une question bloquante, jamais d'office.
    n, voulues = len(pretes) + len(attendent), {q["id"] for q in pretes + attendent}
    details = [q["id"] for q in c.questions if q["serie"] == "metier" and q["statut"] == "ouverte" and q["id"] not in voulues]
    # Une contradiction se tranche seule : la réponse à l'une peut changer les suivantes.
    lot = [q for q in pretes if q["sujet"] == pretes[0]["sujet"]][:1 if pretes and pretes[0]["sujet"] == "contradiction" else LOT]
    points = _autres_points(projet, "metier")
    if len(points) > LOT:
        points = points[:LOT] + [f"et encore {len(points) - LOT} : python .sddm/moteur/projet.py controler {projet.name}"]
    out = {"problemes": points, "reste": {"a_poser": n - len(lot),
                                          "non_bloquantes": len(ouvertes) - n}}
    if lot:
        out["prochain_lot"] = {"sujet": lot[0]["sujet"], "questions": [_a_montrer(q) for q in lot]}
    if details:
        out["a_passer_en_hypothese"] = details
    if (h := sum(map(len, hypotheses.restantes(c, "metier")))):
        out["hypotheses"] = {"nombre": h, "quand": "après les questions" if pretes or attendent or details else "maintenant : un seul tableau, à accepter en bloc ou à corriger ligne par ligne"}
    if x := hypotheses.ecartes(c):
        out["sujets_ecartes"] = x
    return out


def _a_montrer(q: dict) -> str:
    """La question avec ses choix et le choix conseillé : rien à relire dans questions.json."""
    conseil = q.get("recommandation") and f" | conseillé : {q['recommandation']}" + (f" ({q['raison']})" if q.get("raison") else "")
    return f"{q['id']} {_attente(q)} : {q['question']}" + (f" | choix : {' / '.join(q['choix'])}" if q.get("choix") else "") + (conseil or "")


def _autres_points(projet: Path, serie: str) -> list[str]:
    """Ce qui empêche de clore une série, en dehors des questions ouvertes."""
    c = hypotheses.Contexte(projet)
    qs, pb = [q for q in c.questions if q["serie"] == serie], []
    vus = {q["sujet"] for q in qs}
    sujets = SUJETS_METIER if serie == "metier" else SUJETS_NOSQL if famille(projet) in DOCUMENTS else SUJETS_TECHNIQUES
    if serie == "metier":
        if any(s["nature"] in ("ecran-legacy", "base-legacy") for s in charger(projet, "cadrage")["sources"]):
            sujets += ("reprise_existant",)
    pb += hypotheses.refus(c, serie, sujets) + hypotheses.a_accepter(projet, c, serie)
    if serie == "metier":
        pb += coherence.relecture_traitee(projet) + _sans_effet(projet, tout=False)
        pb += _fiches(charger(projet, "dictionnaire")) + liens.a_etablir(charger(projet, "dictionnaire"), _repondues(projet))
        pb += ecrans.a_trancher(projet)
        for s in SUJETS_PAR_CONCEPT:
            couverts = {i for q in qs if q["sujet"] == s for i in q.get("concerne", [])}
            manque = [f"{c['id']} ({c['nom']})" for c in charger(projet, "dictionnaire")["concepts"] if c["id"] not in couverts]
            if s in vus and manque:
                pb.append(f"sujet « {s} » à aborder aussi pour : {', '.join(manque)}")
    return pb + [f"sujet obligatoire non abordé : {s}" for s in sujets if s not in vus]


def _attente(q: dict) -> str:
    return f"différée, réponse attendue de {q['attend_de']}" if q["statut"] == "differee" else "ouverte"


def _repondues(projet: Path) -> set[str]:
    return {q["id"] for q in charger(projet, "questions")["questions"] if q["statut"] in ("repondue", "hypothese")}


def _sans_reponse(projet: Path, elements: list[dict]) -> list[str]:
    """Dans le modèle, une question encore ouverte ne prouve rien."""
    closes = _repondues(projet)
    return [f"{e['id']} : {s['ref']} n'a pas de réponse, elle ne prouve rien" for e in elements for s in e["sources"]
            if s["type"] == "question" and s["ref"].startswith("Q-") and s["ref"] not in closes]


def questions_bloquantes(projet: Path) -> list[str]:
    """Celles qui arrêtent le parcours tant qu'elles n'ont pas de réponse."""
    qs = (charger(projet, "questions") or {"questions": []})["questions"]
    return [f"{q['id']} {_attente(q)} : {q['question']}" for q in qs if q["statut"] in ("ouverte", "differee") and q["bloquante"]]


def questions_en_attente(projet: Path) -> list[str]:
    """Ce qui n'arrête pas une série, mais doit être clos avant la génération : questions non bloquantes, hypothèses."""
    qs = (charger(projet, "questions") or {"questions": []})["questions"]
    return [f"{q['id']} {_attente(q)} : {q['question']}" for q in qs
            if q["statut"] in ("ouverte", "differee") and not q["bloquante"]] + [
            f"{q['id']} hypothèse à confirmer : {q['question']} -> {q['reponse']}" for q in qs if q["statut"] == "hypothese"]


def mcd(projet: Path) -> list[str]:
    m = charger(projet, "mcd")
    pb = schema("mcd", m)
    if pb:
        return pb
    ents, rels = m["entites"], m["associations"]
    pb += _doublons("entites", ents) + _doublons("associations", rels)
    pb += [f"nom en double : {n}" for n, k in Counter(e["nom"].casefold() for e in ents + rels).items() if k > 1]
    connus, textes = _references(projet)
    spes = m.get("specialisations", [])
    pb += _doublons("specialisations", spes) + _sources(projet, spes, connus, textes)
    pb += _sources(projet, ents + rels, connus, textes) + _sans_reponse(projet, ents + rels) + liens.places(m, charger(projet, "dictionnaire"))
    donnees = {a["id"]: a for a in charger(projet, "dictionnaire")["donnees"]}
    usage = Counter(a for e in ents + rels for a in e["attributs"])
    pb += [f"attribut inconnu du dictionnaire : {a}" for a in usage if a not in donnees]
    pb += [f"{a} placé {n} fois" for a, n in usage.items() if n > 1]
    pb += [f"donnée non placée dans le MCD : {a} ({d['nom']})" for a, d in donnees.items()
           if a not in usage and not d["calculee"]]
    ids = {e["id"] for e in ents}
    for e in ents:
        i = e["identifiant"]
        pb += [f"{e['id']} : identifiant {a} absent de ses attributs" for a in i["attributs"] if a not in e["attributs"]]
        if i["nature"] == "metier" and not i["attributs"]:
            pb.append(f"{e['id']} : identifiant métier vide")
        if i["nature"] == "technique" and i["attributs"]:
            pb.append(f"{e['id']} : un identifiant technique ne porte pas d'attribut")
        if i["nature"] == "relatif":
            parents = i.get("relatif_a") or []
            if not parents:
                pb.append(f"{e['id']} : identifiant relatif sans entité de rattachement")
            # Sans attribut propre, un seul parent ne distingue pas deux éléments : il n'y en aurait qu'un par parent.
            if not i["attributs"] and len(parents) == 1 and any(
                    {x["entite"] for x in r["pattes"]} == {parents[0], e["id"]} and len(r["pattes"]) == 2
                    and any(x["entite"] == parents[0] and x["max"] == "n" for x in r["pattes"]) for r in rels):
                pb.append(f"{e['id']} : identifiant relatif sans attribut propre ; ajoute ce qui distingue deux "
                          f"{e['nom']} du même parent")
            for p in parents:
                if not any({p, e["id"]} <= {x["entite"] for x in r["pattes"]}
                           and any(x["entite"] == e["id"] and (x["min"], x["max"]) == (1, "1") for x in r["pattes"])
                           for r in rels):
                    pb.append(f"{e['id']} : rattachement à {p} sans association 1,1")
    pb += _noms(ents, rels, donnees) + _specialisations(ents, spes, donnees)
    relies = {i for s in spes for i in (s["parent"], *s["enfants"])}
    noms = {e["id"]: e["nom"] for e in ents}
    for r in rels:
        pattes = [{"id": f"{r['id']}, patte {x.get('role') or noms.get(x['entite'], x['entite'])}", "sources": x.get("sources") or []}
                  for x in r["pattes"]]
        pb += [f"{x['id']} : minimum et maximum sans preuve, cite une règle, un document ou une réponse"
               for x in pattes if not x["sources"]]
        pb += _sources(projet, pattes, connus, textes) + _sans_reponse(projet, pattes)
    portees: dict[tuple[str, str], dict] = {}       # (table qui porte la clé, nom de la colonne) -> association
    for r in rels:
        for p in r["pattes"]:
            relies.add(p["entite"])
            if p["entite"] not in ids:
                pb.append(f"{r['id']} : entité inconnue {p['entite']}")
        cotes = [p["entite"] for p in r["pattes"]]
        roles = [mld.simple(p["role"]) for p in r["pattes"] if p.get("role")]
        if len(set(cotes)) < len(cotes) and not all(p.get("role") for p in r["pattes"]):
            pb.append(f"{r['id']} : association réflexive, donne un rôle à chaque patte")
        elif len(set(roles)) < len(roles):
            pb.append(f"{r['id']} : deux pattes portent le même rôle, donne un rôle différent à chacune")
        if all(c in ids for c in cotes) and (deux := mld.porteur(r["pattes"])):
            # Deux clés étrangères de même nom dans la même table : le remède est un rôle, pas un renommage.
            ici, autre = deux
            cle = (ici["entite"], mld.simple(autre.get("role") or noms[autre["entite"]]))
            if (deja := portees.setdefault(cle, r)) is not r:
                pb.append(f"{deja['id']} et {r['id']} relient toutes deux {noms[ici['entite']]} à {noms[autre['entite']]} : "
                          f"donne un rôle à la patte {noms[autre['entite']]} de chacune")
        if r["attributs"] and any(p["max"] == "1" for p in r["pattes"]):
            pb.append(f"{r['id']} : porte des attributs alors qu'un côté est à 1, place-les dans l'entité")
    pb += _verbes(rels, noms) + _boucles(ents, rels, spes)
    pb += _types_des_contraintes(m["contraintes"], donnees) + _unicites_d_un_lien(m["contraintes"], rels) + _sans_effet(projet, tout=True)
    pb += [f"{e['id']} : entité isolée non justifiée" for e in ents
           if e["id"] not in relies and not e.get("isolement_justifie")]
    pb += [f"{x['id']} : règle sans destination" for x in charger(projet, "regles")["regles"] if not x["destination"]]
    pb += [f"{q['id']} : question bloquante ouverte" for q in charger(projet, "questions")["questions"]
           if q["serie"] == "metier" and q["bloquante"] and q["statut"] in ("ouverte", "differee")]
    return pb or _exemples(projet, m) or phrases.sans_cas(projet)


def _verbes(rels: list[dict], noms: dict[str, str]) -> list[str]:
    """Chaque association se lit dans les deux sens : un verbe par patte, ou les phrases saisies des anciens fichiers."""
    pb = []
    for r in rels:
        sans = [x.get("role") or noms.get(x["entite"], x["entite"]) for x in r["pattes"] if not x.get("verbe")]
        if len(sans) == len(r["pattes"]):
            if not r.get("phrases"):
                pb.append(f"{r['id']} : donne le verbe de chaque patte, pour lire l'association dans chaque sens")
        elif sans:
            pb.append(f"{r['id']} : verbe manquant pour {', '.join(sans)}")
        elif r.get("phrases"):
            pb.append(f"{r['id']} : les phrases sont générées à partir des verbes, retire `phrases`")
    return pb


def _sans_nuance(texte: str) -> str:
    """Forme commune à deux textes que certaines bases confondent, selon leur classement."""
    sans_accent = "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))
    return "".join(sans_accent.casefold().split())


def _specialisations(ents: list[dict], spes: list[dict], donnees: dict[str, dict]) -> list[str]:
    """Chaque sous-type existe, a un seul parent, et son identité vient de lui."""
    par_id, pb = {e["id"]: e for e in ents}, []
    vus: dict[str, str] = {}
    for s in spes:
        pb += [f"{s['id']} : entité inconnue {i}" for i in (s["parent"], *s["enfants"]) if i not in par_id]
        for i in s["enfants"]:
            if i in vus:
                pb.append(f"{i} : sous-type dans {vus[i]} et {s['id']} ; un sous-type a un seul parent")
            vus.setdefault(i, s["id"])
        if d := s.get("discriminant"):
            a = d["attribut"]
            if a not in par_id.get(s["parent"], {"attributs": []})["attributs"]:
                pb.append(f"{s['id']} : le discriminant {a} n'est pas une donnée du parent")
            elif donnees.get(a, {}).get("type") not in (None, "texte"):
                pb.append(f"{s['id']} : le discriminant {a} ({donnees[a]['nom']}) doit être un texte")
            if set(d["valeurs"]) != set(s["enfants"]) or len(set(d["valeurs"].values())) < len(d["valeurs"]):
                pb.append(f"{s['id']} : le discriminant donne une valeur différente à chaque sous-type, et à eux seuls")
            proches: dict[str, str] = {}
            for v in dict.fromkeys(d["valeurs"].values()):
                if (autre := proches.setdefault(_sans_nuance(v), v)) != v:
                    pb.append(f"{s['id']} : « {autre} » et « {v} » ne diffèrent que par la casse, les accents ou les espaces ; certaines bases "
                              "y voient la même valeur, et un élément pourrait avoir les deux sous-types : choisis deux valeurs distinctes")
            if not s["exclusif"]:
                pb.append(f"{s['id']} : une seule valeur de {a} ne peut pas dire plusieurs sous-types ; retire le discriminant, ou `exclusif` est vrai")
        elif s["exclusif"] and len({mld.simple(par_id[i]["nom"]) for i in s["enfants"] if i in par_id}) < len([i for i in s["enfants"] if i in par_id]):
            pb.append(f"{s['id']} : deux sous-types ont le même nom")
    for e in ents:
        nature = e["identifiant"]["nature"]
        if nature == "herite" and e["id"] not in vus:
            pb.append(f"{e['id']} : identifiant hérité, mais aucune spécialisation ne lui donne de parent")
        elif nature == "herite" and e["identifiant"]["attributs"]:
            pb.append(f"{e['id']} : un identifiant hérité ne porte pas d'attribut")
        elif e["id"] in vus and nature not in ("herite", "metier"):
            pb.append(f"{e['id']} : ce sous-type a l'identité de son parent, sa nature d'identifiant est « herite », ou « metier » s'il a aussi le sien")
    return pb


def _boucles(ents: list[dict], rels: list[dict], spes: list[dict] = ()) -> list[str]:
    """Des liens obligatoires qui se suivent en rond : chaque ligne en attend une autre, aucune n'entre la première."""
    noms = {e["id"]: e["nom"] for e in ents}
    exige: dict[str, list[tuple[str, str]]] = {i: [] for i in noms}       # entité -> [(entité exigée, association)]
    for r in rels:
        if all(x["entite"] in noms for x in r["pattes"]) and (deux := mld.porteur(r["pattes"])) and deux[0]["min"] == 1:
            exige[deux[0]["entite"]].append((deux[1]["entite"], r["nom"]))
    for s in spes:
        for i in s["enfants"]:
            if i in noms and s["parent"] in noms:
                exige[i].append((s["parent"], "sous-type"))
    pb = []
    while True:
        # Ce qui n'exige plus rien se remplit : il ne reste à la fin que les boucles et ce qui y mène.
        while libres := [i for i, l in exige.items() if not any(c in exige for c, _ in l)]:
            for i in libres:
                del exige[i]
        if not exige:
            return pb
        i, chemin = min(exige), []
        while i not in [x for x, _, _ in chemin]:
            cible, lien = next((c, n) for c, n in exige[i] if c in exige)
            chemin.append((i, cible, lien))
            i = cible
        boucle = chemin[[x for x, _, _ in chemin].index(i):]
        relatifs = {(e["id"], p) for e in ents for p in e["identifiant"].get("relatif_a") or []}
        # Un sous-type a toujours son parent : ce lien-là n'a pas de minimum à changer.
        autres = [n for _, _, n in boucle if n != "sous-type"]
        remede = ("ces identifiants dépendent les uns des autres, donne à l'une des entités un identifiant propre et un lien facultatif"
                  if all((a, b) in relatifs for a, b, _ in boucle) else
                  "fais préciser quel lien peut manquer au départ, et mets son minimum à 0" if len(autres) == len(boucle) else
                  f"un sous-type a toujours son parent : fais préciser si {' ou '.join(autres)} peut manquer au départ, et mets son minimum à 0"
                  if autres else "une entité ne peut pas être, même de loin, son propre sous-type : retire une de ces spécialisations")
        pb.append(f"{', '.join(f'{noms[a]} exige {noms[b]} ({n})' for a, b, n in boucle)} : "
                  f"aucune première ligne ne pourrait être enregistrée ; {remede}")
        for a, _, _ in boucle:
            del exige[a]


def _noms(ents: list[dict], rels: list[dict], donnees: dict[str, dict]) -> list[str]:
    """Chaque nom doit donner un nom de table ou de colonne, sans heurter la clé technique."""
    pb = [f"{x['id']} : le nom « {x['nom']} » ne contient ni lettre ni chiffre, impossible d'en tirer un nom de table"
          for x in ents + rels if not mld.mots(x["nom"])]
    pb += [f"{r['id']} : le rôle « {p['role']} » ne contient ni lettre ni chiffre, impossible d'en tirer un nom de colonne"
           for r in rels for p in r["pattes"] if p.get("role") and not mld.mots(p["role"])]
    for x in ents + rels:
        for a in x["attributs"]:
            if a not in donnees:
                continue
            nom = donnees[a]["nom"]
            if not mld.mots(nom):
                pb.append(f"{a} : le nom « {nom} » ne contient ni lettre ni chiffre, impossible d'en tirer un nom de colonne")
            elif mld.simple(nom) == "id" and x in ents:
                pb.append(f"{a} ({nom}) dans {x['nom']} : « id » est déjà le nom de la clé technique de chaque table ; "
                          "renomme la donnée, par exemple « identifiant »")
    return pb


# Décisions neutres : elles servent seulement à vérifier que le MCD donne un schéma.
ESSAI = {"cle_primaire": {"strategie": "bigint_auto", "exceptions": {}}, "nommage": "snake_case",
         "suppressions": [], "index": []}


def _unicites_d_un_lien(contraintes: list[dict], rels: list[dict]) -> list[str]:
    """« Ce lien une seule fois » est une cardinalité : dite par une contrainte, elle contredirait un maximum « n »."""
    par_id, pb = {r["id"]: r for r in rels}, []
    for c in contraintes:
        if c["type"] != "unique" or "si" in c or len(c["attributs"]) != 1:
            continue
        rel, _, patte = c["attributs"][0].partition("/")
        r = par_id.get(rel)
        cotes = [x for x in (mld.visees(r) if r else []) if not patte or mld.designe(x, patte)]
        if len(cotes) == 1 and cotes[0]["max"] != "1":
            pb.append(f"{c['id']} : une unicité sur le seul lien {rel} dit que {cotes[0].get('role') or cotes[0]['entite']} n'a qu'un lien, alors que "
                      "son maximum est « n » ; mets le maximum de cette patte à 1 et retire la contrainte, ou ajoute `si` pour la limiter à un cas")
    return pb


def contraintes_sans_cas(contraintes: list[dict], cas: list[dict]) -> list[str]:
    """Une règle portée par plusieurs contraintes peut avoir son cas refusé sans que toutes soient vérifiées. Signalé, pas bloquant."""
    refuses = [c for c in cas if c["attendu"] == "refuse"]
    vises = {c["viole"]["element"] for c in refuses if c.get("viole", {}).get("nature") == "contrainte"}
    # Sans `viole`, on sait seulement quelle règle est enfreinte : cela suffit si une seule contrainte la porte.
    regles = {j for c in refuses if "viole" not in c for j in c["justifie_par"]}
    porteuses = Counter(j for c in contraintes for j in c["justifie_par"])
    return [f"{c['id']} ({c['type']}) : aucun cas refusé ne vise cette contrainte ; ajoute-le, avec `viole`" for c in contraintes
            if c["id"] not in vises and not any(porteuses[j] == 1 and j in regles for j in c["justifie_par"])]


def avertissements(projet: Path) -> list[str]:
    """Ce que le contrôle signale sans bloquer, une fois le modèle écrit."""
    m, x = charger(projet, "mcd"), charger(projet, "exemples")
    if m is None or x is None or schema("mcd", m) or schema("exemples", x):
        return []
    return contraintes_sans_cas(m["contraintes"], x["cas"]) + sans_essai(projet) + droits.regles_oubliees(projet)


def sans_essai(projet: Path) -> list[str]:
    """Phrases du testeur que la base n'essaie pas, quand le modèle se lit."""
    if any((x := charger(projet, n)) is None or schema(n, x) for n in ("mcd", "exemples", "regles", "phrases")):
        return []
    return phrases.laissees(projet)


class _Neutre:
    """Traducteur minimal, pour vérifier que les cas désignent des éléments qui existent."""
    citer = staticmethod(str)
    litteral = staticmethod(lambda v, base: repr(v))


def _exemples(projet: Path, m: dict) -> list[str]:
    """Contraintes et cas concrets : ils se traduisent, et chaque règle vérifiable a son cas refusé."""
    regles = charger(projet, "regles")
    connus = {r["id"] for r in regles["regles"]} | {q["id"] for q in charger(projet, "questions")["questions"]}
    pb = _doublons("contraintes", m["contraintes"])
    x = charger(projet, "exemples")
    if x is None:
        return pb + ["exemples.json manquant"]
    pb += schema("exemples", x)
    if pb:
        return pb
    if famille(projet) in DOCUMENTS and not x.get("lectures"):
        pb.append("aucune lecture : en NoSQL, ce sont elles qui décident de la forme des documents ; écris dans `lectures` ce que l'application doit relire")
    if famille(projet) in DOCUMENTS:
        pb += [f"{l['id']} : la comparaison de deux données n'est pas prise en charge en NoSQL ; retire ce filtre, et laisse-le à l'application"
               for l in x.get("lectures", []) if any("autre" in f for f in l.get("filtre", []))]
    pb += _doublons("cas", x["cas"]) + _doublons("lectures", x.get("lectures", []))
    pb += lectures.controler(x.get("lectures", []), m, charger(projet, "dictionnaire"), {e["id"] for e in ecrans.tous(projet)},
                             connus | {s["id"] for s in charger(projet, "cadrage")["sources"]})
    pb += [f"{e['id']} : justification inconnue {j}" for e in m["contraintes"] + x["cas"]
           for j in e["justifie_par"] if j not in connus]
    try:
        mpd = mld.construire(charger(projet, "dictionnaire"), regles, m, ESSAI)
        for c in cas_neutres.instructions(_Neutre, mpd, x):
            if "viole" in c and not refus.Raisons(_Neutre, mpd, m).attendues(c):
                raise ValueError(f"{c['id']} : `viole` ne correspond à rien dans le schéma")
    except (ValueError, KeyError, StopIteration) as exc:
        pb.append(f"contrainte ou cas impossible à traduire : {type(exc).__name__} {exc}")
    refuses = {j for c in x["cas"] if c["attendu"] == "refuse" for j in c["justifie_par"]}
    contraintes = {j for c in m["contraintes"] for j in c["justifie_par"]}
    for r in regles["regles"]:
        d = set(r["destination"])
        if d & {"check", "trigger"} and r["id"] not in contraintes:
            pb.append(f"{r['id']} : destinée à la base, mais aucune contrainte du MCD ne la porte")
        if d == {"application"} and r["id"] in contraintes:
            porte = ", ".join(c["id"] for c in m["contraintes"] if r["id"] in c["justifie_par"])
            pb.append(f"{r['id']} : laissée à la seule application, mais {porte} la porte : ajoute sa destination dans la base, ou retire-la de la contrainte")
        if d & {"check", "trigger", "unique"} and r["id"] not in refuses:
            pb.append(f"{r['id']} : aucun cas refusé ne la vérifie")
    if not any(c["attendu"] == "accepte" for c in x["cas"]):
        pb.append("aucun cas accepté")
    return pb


def decisions(projet: Path) -> list[str]:
    d = charger(projet, "decisions")
    if d is None:
        return ["decisions.json manquant : reporte les réponses techniques"]
    pb = schema("decisions", d)
    if pb:
        return pb
    if (d["moteur"]["nom"] in ("mongodb", "firestore", "dynamodb", "elasticsearch")) != (
            charger(projet, "cadrage")["type_base"] == "nosql") and d["moteur"]["nom"] != "autre":
        pb.append("le moteur ne correspond pas au type de base du cadrage")
    f = famille(projet)
    if f and d["moteur"]["nom"] in dialectes.NOSQL and d["moteur"]["nom"] not in dialectes.FAMILLES[f]:
        pb.append(f"{dialectes.NOSQL[d['moteur']['nom']]} n'est pas une base de la famille « {f} » choisie au cadrage ; change de base, ou de famille : "
                  f"python .sddm/moteur/projet.py type-base {projet.name} nosql <famille>")
    pb += _moteurs_ecartes(d["moteur"])
    m = charger(projet, "mcd")
    if f in DOCUMENTS:
        return pb + (_decisions_documents(projet, d, m, f) if m else [])
    if reserves := _reserves_nosql(d):
        return pb + reserves
    pb += _index_ecartes(d, charger(projet, "exemples") or {})
    regles = charger(projet, "regles")
    connus = {x["id"] for x in regles["regles"] + (charger(projet, "questions") or {"questions": []})["questions"]} if d.get("droits") and m else set()
    return pb + (_decisions_modele(d, m, charger(projet, "dictionnaire"), regles, connus) if m else [])


# Autres noms d'un même moteur, écrits sans espace ni ponctuation. Un produit dérivé, comme Aurora, reste un autre moteur.
MEMES_MOTEURS = {"sqlserver": r"(microsoft|ms)?(sqlserver|sqlsrv)|mssql(server)?", "postgresql": r"postgres(ql)?|postgre(sql)?|pgsql|pg",
                 "mysql": r"(oracle)?mysql(server)?", "oracle": r"oracle(database|db|rdbms)?"}
VERSION = r"(version|v|\d+[a-z]*|r\d|lts|express|xe|standard|enterprise|entreprise|developer|community|edition|server)*"


def _moteur_designe(nom: str) -> str:
    """« Postgres », « MS SQL Server » et « SQL Server 2022 » désignent un moteur connu ; sinon, le nom sans sa version."""
    s = "".join(mld.mots(nom)).lower()
    for moteur, noms in MEMES_MOTEURS.items():
        if re.fullmatch(f"({noms}){VERSION}", s):
            return moteur
    return re.sub(r"(?<=[a-z])\d+$", "", s)


def _moteurs_ecartes(moteur: dict) -> list[str]:
    """Un moteur est choisi ou écarté, pas les deux, et n'est écarté que pour une raison."""
    simple = _moteur_designe
    ecartes = Counter(simple(x["nom"]) for x in moteur.get("ecartes", []))
    choisi = simple(moteur["saisi"] or "" if moteur["nom"] == "autre" else moteur["nom"])
    pb = [f"moteur {x['nom']} : à la fois choisi et écarté" for x in moteur.get("ecartes", []) if simple(x["nom"]) == choisi]
    return pb + [f"moteur {n} : écarté deux fois, réunis les raisons" for n, k in ecartes.items() if k > 1 and n != choisi]


def _decisions_documents(projet: Path, d: dict, m: dict, f: str) -> list[str]:
    """Décisions d'un projet NoSQL : jugées sur le plan des documents, sans passer par des tables."""
    pb = [f"exports : {', '.join(d['exports'])}, pas encore disponible pour une base NoSQL ; retire-le"] if d["exports"] else []
    if d.get("droits"):
        pb.append("droits : les rôles ne s'écrivent que pour une base relationnelle ; retire `droits` et garde le besoin dans `notes.droits`")
    if d.get("index_ecartes"):
        pb.append("index_ecartes : réservé à une base relationnelle ; retire-le")
    if d.get("recherche"):
        pb.append("recherche : un moteur de recherche à côté de la base n'est pas encore pris en charge ; retire ce bloc, la question « recherche » garde le besoin")
    if d["cle_primaire"]["strategie"] == "natif" and d["moteur"]["nom"] == "autre":
        return pb + ["cle_primaire : « natif » demande MongoDB ou Firestore ; choisis « uuid »"]
    return pb + documents.defauts(charger(projet, "dictionnaire"), charger(projet, "regles"), m, charger(projet, "exemples"), d, f, ecrans.tous(projet))


def _reserves_nosql(d: dict) -> list[str]:
    """Décisions qui n'ont de sens que pour un plan de documents."""
    cles = d["cle_primaire"]
    vues = [f"cle_primaire « {x} »" for x in ("natif", "metier") if x in (cles["strategie"], *cles["exceptions"].values())]
    vues += ["nommage « camelCase »"] if d["nommage"] == "camelCase" else []
    vues += [f"`{k}`" for k in ("documents", "recherche") if d.get(k)]
    vues += [f"index sur un seul côté d'un lien ({a})" for i in d["index"] for a in i["attributs"] if "/" in a]
    return [f"{x} : réservé à une base NoSQL de la famille « document » ou « cle_valeur »" for x in vues]


def _index_ecartes(d: dict, exemples: dict) -> list[str]:
    """Un index s'écarte pour une lecture connue, une seule fois."""
    connues, compte = {l["id"] for l in exemples.get("lectures", [])}, Counter(x["lecture"] for x in d.get("index_ecartes", []))
    return [f"index_ecartes : lecture inconnue {x}" for x in compte if x not in connues] + [
        f"index_ecartes : {x} écrit deux fois, réunis les raisons" for x, n in compte.items() if n > 1]


def _decisions_modele(d: dict, m: dict, dico: dict, regles: dict, connus: set[str] = frozenset()) -> list[str]:
    """Chaque décision désigne un élément qui existe dans le modèle : un message par décision fausse."""
    pb = mld.defauts_decisions(m, d)
    try:
        c = mld.Constructeur(dico, regles, m, {**d, "cle_primaire": {**d["cle_primaire"], "exceptions": {
            k: v for k, v in d["cle_primaire"]["exceptions"].items() if k in {e["id"] for e in m["entites"]}}},
            "suppressions": [], "index": []})
        c.entites(), c.associations(), c.techniques()
    except ValueError as exc:
        return pb + [f"décisions inapplicables au modèle : {exc}"]
    return pb + c.defauts_personnelles() + [x for i in d["index"] for x in c.defauts_index(i)] + droits.defauts(d, list(c.tables.values()), connus)
