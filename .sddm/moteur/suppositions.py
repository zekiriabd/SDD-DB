"""Ce que l'agent a supposé sans le dire, et ce que les documents ne disent pas jusqu'au bout. Sans IA.

Quatre façons de supposer en silence, vues dans de vrais projets : une règle de forme tirée d'un seul exemple (« V-0231 » devient « V- et quatre
chiffres »), un lien facultatif que personne n'a dit facultatif, une lecture NoSQL attribuée à un document qui n'en parle pas, et un tarif dont il
manque des lignes. Chacune se ferme par une citation ou par une question, que l'utilisateur voit. Ces contrôles ne portent que sur un modèle pas encore validé.
"""
from __future__ import annotations

import csv
import io
import re
from itertools import product
from pathlib import Path

from moteur import controles, conversion
from moteur.commun import DOCUMENTS, charger, famille, parcours

# Une règle qui dit une forme emploie l'un de ces mots. Un exemple entre parenthèses n'en est pas une.
FORME = re.compile(r"\b(chiffres?|lettres?|caract[eè]res?|formats?|pr[eé]fixes?|commen(ce|cent|çant) par|"
                   r"alphanum[eé]riques?|norme|iso|A{4}|N{3,}|X{3,}|9{3,}|#{3,})\b", re.I)
# Ce qui dit qu'un lien peut manquer. « Ne peut pas », « peut avoir plusieurs » et « peut être différent » ne le disent pas : retirés avant de chercher.
SANS_LIEN = r"[eé]ventuel\w*|facultati\w*|optionnel\w*|z[eé]ro|0(?=\s*(?:à|ou|,|\.\.))|aucune?|sans|jamais|pas encore|pas toujours|parfois|le cas [eé]ch[eé]ant|ou non|s['’]il"
FACULTATIF = re.compile(rf"\b(peut|peuvent|{SANS_LIEN})\b", re.I)
# Dans une question, « peut-il » ne dit rien : il y en a partout.
QUESTION_FACULTATIF = re.compile(rf"\b({SANS_LIEN})\b", re.I)
AUTRE_SENS = re.compile(r"\bne\s+(peut|peuvent)\b(\s+jamais\b)?|\b(peut|peuvent)\s+((avoir|contenir|comporter|comprendre|porter)\s+(plusieurs|une? ou plusieurs)|[eê]tre\s+diff[eé]rent\w*)", re.I)
RIEN_DIT = ("incoherence", "contradiction")
# Un tableau croisé : deux à quatre colonnes de quelques valeurs chacune.
VALEURS_MAX, COLONNES_MAX, CASES_MAX, LIGNES_MIN, COUVERT_MIN = 12, 4, 200, 4, 0.2
NOMBRE = re.compile(r"[-+]?[\d\s\u00a0\u202f.,]+\s*[€$%]?")
DATE = re.compile(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}([ T]\d{1,2}[:h]\d{2}.*)?")


def controler(projet: Path) -> list[str]:
    if parcours(projet) != 2:
        return []
    return _formes(projet) + _liens_facultatifs(projet) + _demandes(projet) + _croisements_sans_suite(projet)


# --- une forme tirée d'un exemple ---------------------------------------------------------------------
def _formes(projet: Path) -> list[str]:
    m, regles = charger(projet, "mcd"), {r["id"]: r for r in charger(projet, "regles")["regles"]}
    noms = {a["id"]: a["nom"] for a in charger(projet, "dictionnaire")["donnees"]}

    def dite(c: dict, ref: str) -> bool:
        """Une question, ou une règle dont le texte ou la citation décrit la forme, ou nomme ses lettres (« un fichier PDF »)."""
        r, lettres = regles.get(ref), [x.lower() for m_ in c["modeles"] for x in re.findall(r"[A-Za-z]{3,}", re.sub(r"\{[^}]*\}", " ", m_))]
        dits = [] if r is None else [r["enonce"], *(s.get("citation") or "" for s in r["sources"])]
        return r is None or any(FORME.search(t) or any(x in t.lower() for x in lettres) for t in dits)
    return [f"{c['id']} : aucune règle ne dit que « {noms.get(c['attribut'], c['attribut'])} » a la forme {' ou '.join(c['modeles'])} ; un exemple ne suffit pas, et "
            "la base refuserait tout le reste. Écris une hypothèse, sujet `formats`, dont la question dit ce qui serait refusé, et ajoute-la "
            "à `justifie_par` ; ou retire la contrainte"
            for c in m["contraintes"] if c["type"] == "format" and not any(dite(c, j) for j in c["justifie_par"])]


# --- un lien que personne n'a dit facultatif -----------------------------------------------------------
def _liens_facultatifs(projet: Path) -> list[str]:
    """« Une commande est passée par un client » ne dit pas qu'un client sans commande existe. Une seule question suffit pour tous ces liens."""
    m, regles = charger(projet, "mcd"), {r["id"]: r for r in charger(projet, "regles")["regles"]}
    noms, questions = {e["id"]: e["nom"] for e in m["entites"]}, {q["id"]: q for q in charger(projet, "questions")["questions"]}

    def dit(s: dict, directe: bool = True) -> bool:
        """Une question ne compte que si elle parle de ce lien ; et l'énoncé d'une règle, écrit par l'agent, que si aucun passage n'est cité."""
        if q := questions.get(s["ref"]):
            return directe and q["sujet"] == "cardinalite" or bool(QUESTION_FACULTATIF.search(q["question"]))
        r = regles.get(s["ref"])
        siennes = r["sources"] if r else []
        textes = [x["citation"] for x in (s, *siennes) if x.get("citation")] or ([r["enonce"]] if r else [])
        return any(FACULTATIF.search(AUTRE_SENS.sub(" ", t)) for t in textes) or any(dit(x, False) for x in siennes if x["ref"] in questions)
    sans = [f"{noms.get(p['entite'], p['entite'])} sans {r['nom']} ({r['id']})" for r in m["associations"] for p in r["pattes"]
            if p["min"] == 0 and not any(dit(s) for s in p.get("sources") or [])]
    return [f"minimum 0 que rien ne dit : {_liste(sans, 12)}. Écris une seule hypothèse pour tous, sujet `cardinalite`, qui les nomme avec les mots du métier "
            "(« Peut-on enregistrer un client sans commande, un produit jamais vendu ? »), et ajoute-la aux `sources` de ces pattes ; ou cite le passage qui le dit"] if sans else []


# --- une lecture que rien ne demande -------------------------------------------------------------------
def _demandes(projet: Path) -> list[str]:
    """En NoSQL, les lectures décident de la forme des documents : chacune vient d'un écran, d'une règle, d'un passage cité, ou d'une hypothèse."""
    x = charger(projet, "exemples") or {}
    if famille(projet) not in DOCUMENTS:
        return []
    sources, textes, pb, sans = {s["id"]: s["chemin"] for s in charger(projet, "cadrage")["sources"]}, {}, [], []
    for l in [*x.get("lectures", []), *x.get("ecritures", [])]:
        ref, cite = l.get("source", ""), l.get("citation")
        if l.get("ecran") or not ref.startswith("SRC-") or ref not in sources:
            continue
        if not cite:
            sans.append(l["id"])
            continue
        if ref not in textes:
            textes[ref] = controles.texte_source(projet, sources[ref])
        # Une image ou un scan n'a pas de texte à comparer : la citation se lit à l'œil.
        if textes[ref] is not None and not textes[ref].partiel and controles.sans_accents(cite) not in controles.sans_accents(textes[ref]):
            pb.append(f"{l['id']} : citation introuvable dans {ref} : « {cite[:80]} »")
    if sans:
        pb.append(f"{', '.join(sans)} : rien ne prouve que le document les demande. Cite le passage (`\"source\": \"SRC-001: passage exact\"`). S'il n'y en a pas, c'est toi qui "
                  "les supposes : écris une seule hypothèse pour toutes, sujet `restitutions`, `change` : `structure`, qui les nomme avec les mots du métier, et mets son "
                  "numéro dans leur `source`")
    return pb


# --- un tableau auquel il manque des lignes --------------------------------------------------------------
def croisements(projet: Path, sources: list[dict]) -> list[dict]:
    """Les tableaux croisés incomplets : « catégorie × durée × saison », 8 lignes sur 24."""
    out = []
    for s in sources:
        if s["chemin"].lower().endswith(".csv") and (projet / s["chemin"]).is_file() and (x := _croisement(projet / s["chemin"])):
            out.append({"source": s["id"], **x})
    return out


def _croisement(f: Path) -> dict | None:
    texte = conversion.texte_brut(f)
    try:
        lignes = [[c.strip() for c in l] for l in csv.reader(io.StringIO(texte, newline=""), csv.Sniffer().sniff(texte[:5000], delimiters=";,\t|")) if any(c.strip() for c in l)]
    except csv.Error:
        return None
    if len(lignes) <= LIGNES_MIN or len({len(l) for l in lignes}) != 1:
        return None
    titres, corps = lignes[0], lignes[1:]
    colonnes = {t: [l[i] for l in corps] for i, t in enumerate(titres)}
    mots = {t: v for t, v in colonnes.items() if all(v) and not all(NOMBRE.fullmatch(x) or DATE.fullmatch(x) for x in v)}
    # Une colonne de mots sans répétition nomme chaque ligne : c'est une liste d'objets, pas un tableau croisé.
    if len(colonnes) != len(titres) or any(len(set(v)) == len(v) for v in mots.values()):
        return None
    axes: dict[str, list[str]] = {}
    for t, v in mots.items():
        # Le libellé à côté de son code n'est pas un axe de plus.
        if 2 <= len(set(v)) <= VALEURS_MAX and not any(len(set(zip(v, w))) in (len(set(v)), len(set(w))) for w in axes.values()):
            axes[t] = v
    if not 2 <= len(axes) <= COLONNES_MAX:
        return None
    vues = list(zip(*axes.values()))
    cases = list(product(*(dict.fromkeys(v) for v in axes.values())))
    if len(set(vues)) != len(vues) or len(cases) > CASES_MAX or not COUVERT_MIN <= len(vues) / len(cases) < 1:
        return None
    return {"axes": list(axes), "lignes": len(vues), "possibles": len(cases), "manquent": [" / ".join(c) for c in cases if c not in set(vues)]}


def a_verifier(projet: Path, sources: list[dict]) -> list[str]:
    """Pour l'agent, avant qu'il n'écrive."""
    return [f"{x['source']} : {x['lignes']} lignes {' × '.join(x['axes'])} sur {x['possibles']} possibles. Il manque {_liste(x['manquent'])}. Oubli, ou cas impossibles ? "
            f"Une question, sujet `incoherence`, qui cite {x['source']}" for x in croisements(projet, sources)]


def _liste(l: list[str], n: int = 6) -> str:
    return ", ".join(l[:n]) + (f", et {len(l) - n} autres" if len(l) > n else "")


def _croisements_sans_suite(projet: Path) -> list[str]:
    dites = {s["ref"] for q in charger(projet, "questions")["questions"] if q["sujet"] in RIEN_DIT for s in q.get("sources") or []}
    manquants = [x for x in croisements(projet, charger(projet, "cadrage")["sources"]) if x["source"] not in dites]
    return [f"{x['source']} : il manque {len(x['manquent'])} combinaisons {' × '.join(x['axes'])} sur {x['possibles']} ({_liste(x['manquent'], 3)}), et aucune question ne le dit ; "
            f"écris-en une, sujet `incoherence`, qui cite {x['source']}" for x in manquants]


def rien_releve(projet: Path) -> list[str]:
    """Avant la validation : plusieurs documents sans un seul désaccord, c'est possible, mais l'utilisateur doit le savoir."""
    sources = charger(projet, "cadrage")["sources"]
    if parcours(projet) != 2 or len(sources) < 3 or any(q["sujet"] in RIEN_DIT for q in (charger(projet, "questions") or {"questions": []})["questions"]):
        return []
    return [f"aucune contradiction ni incohérence relevée entre les {len(sources)} documents : l'outil a pu en manquer"]
