"""Parties du dossier de conception propres à une base NoSQL. Sans IA, et sans rien décider."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from moteur import dialectes

if TYPE_CHECKING:
    from moteur.dossier import Projet

FAMILLES = {"document": "fiches complètes, lues en une fois", "cle_valeur": "éléments retrouvés par leur clé",
            "recherche": "recherche par mots", "autre": "autre famille"}
ACCES = {"cle": "par la clé", "index": "par un index", "parcours": "toute la collection est lue",
         "index_manquant": "refusée par la base : index composite manquant"}
FORMES = {"imbriquer": "imbriqué", "referencer": "référence", "collection": "collection à part"}
RETARD = {"immediate": "dans la même opération", "differee": "après coup, un retard est accepté"}


def essai(r: dict) -> str:
    """Ce que l'essai prouve vraiment. Un émulateur n'est pas la base, un cas non joué n'est pas prouvé."""
    if r["verdict"] != "teste":
        return f"NON TESTÉ : {r['raison']}"
    ou = f"testé sur l'émulateur officiel de {dialectes.NOSQL[r['moteur']]}, pas sur le service" if r.get("support") == "emulateur" else (
        "testé sur une base jetable")
    n = (r.get("cas") or {}).get("non_joue", 0)
    return ou + (f", sauf {n} cas non joué(s)" if n else "")


def cellule(x: Any) -> str:
    """Texte libre rendu tel quel par un lecteur Markdown, sur une ligne."""
    return re.sub(r"([|<*`])", r"\\\1", " ".join(str(x).split()))


def acces(l: dict) -> str:
    """Comment une lecture trouve ses documents ; `par` manque quand la base crée elle-même l'index."""
    return ACCES[l["acces"]] + (f" ({l['par']})" if l["par"] else " automatique de la base" if l["acces"] == "index" else "")


def tableau(titres: tuple[str, ...], lignes: list[tuple]) -> list[str]:
    return ["| " + " | ".join(titres) + " |", "|" + "---|" * len(titres),
            *("| " + " | ".join(cellule(c) for c in ligne) + " |" for ligne in lignes), ""]


def indisponible(famille: str | None) -> str:
    """Pourquoi un projet NoSQL n'a pas de schéma."""
    return "génération NoSQL non disponible" + {
        None: " tant que la famille n'est pas précisée", "recherche": " pour la famille « recherche »", "autre": " pour cette famille de base"}[famille]


def decisions(p: "Projet", selon) -> list[str]:
    """Plan des documents et données recopiées, tels que l'utilisateur les a tranchés."""
    d = p.f["decisions"].get("documents") or {}
    L = ["### Plan des documents", ""]
    L += tableau(("Lien", "Forme", "Contenu dans", "Maximum", "Décidé par"), [
        (p.ref(l["association"]), FORMES[l["forme"]], p.ref(l["dans"]) if l.get("dans", "").startswith("ENT-") else l.get("dans", "—"), l.get("max", "—"),
         selon("imbrication")) for l in d["liens"]]) if d.get("liens") else ["Pas encore établi.", ""]
    if d.get("copies"):
        L += ["### Données recopiées", "", "Une copie évite une lecture, et se met à jour quand l'original change.", ""] + tableau(
            ("Donnée", "Recopiée dans", "Par le lien", "Mise à jour", "Pourquoi"), [
                (p.ref(c["donnee"]), p.ref(c["dans"]), p.ref(c["par"]), RETARD[c["mise_a_jour"]], p.libre(c["justification"])) for c in d["copies"]])
    return L


def index(p: "Projet") -> list[str]:
    lignes = [(f"{c['nom']} ({', '.join(f['chemin'] for f in i['champs'])})", p.libre(i["justification"]), p.refs(i["lectures"], "aucune"))
              for c in p.mpd["collections"] for i in c["index"]]
    return tableau(("Index", "Justification", "Lectures servies"), lignes) if lignes else ["Aucun index en plus des clés et des unicités.", ""]


def lectures(p: "Projet") -> list[str]:
    """Comment le plan des documents sert chaque lecture."""
    from moteur.fiche_documents import cout
    if p.mpd is None or not p.mpd["lectures"]:
        return []
    return ["### Comment elles sont servies", ""] + tableau(("Lecture", "Collection", "Accès", "Coût", "Remarque"), [
        (p.ref(l["id"]), l["collection"], acces(l), cout(p.mpd, l)[0], l["remarque"] or "—")
        for l in p.mpd["lectures"]])


def matrice(p: "Projet") -> list[str]:
    """Règle -> élément du modèle -> champ -> garantie -> cas de test."""
    from moteur import documents
    vide = "pas encore établi"
    champs: dict[str, list[str]] = {}
    gardes: dict[str, list[tuple[str, str]]] = {}
    unicites: dict[str, list[tuple[str, str]]] = {}
    for c in (p.mpd or {"collections": []})["collections"]:
        champs.setdefault(c["origine"], []).append(c["nom"])
        for a in c["cle"]["origines"]:
            champs.setdefault(a, []).append(f"{c['nom']}.id")
        for chemin, x in documents.parcourir(c["champs"]):
            if x["nature"] != "copie":
                for i in {x["origine"], x.get("via", x["origine"])}:
                    champs.setdefault(i, []).append(f"{c['nom']}.{chemin}")
        for u in c["uniques"]:
            for i in u["justifie_par"]:
                unicites.setdefault(i, []).append((u["nom"], documents.niveau_en_clair(u["garantie"], p.resultat)))
        for r in c["uniques"] + c["regles"]:
            for i in dict.fromkeys([*([r["origine"]] if "origine" in r else []), *r["justifie_par"]]):
                gardes.setdefault(i, []).append((r["nom"], documents.niveau_en_clair(r["garantie"], p.resultat)))
    general = documents.niveau_en_clair(p.mpd["garanties"]["obligation"], p.resultat) if p.mpd else vide

    def ligne(i: str) -> tuple[str, str, str]:
        if c := next((c for c in p.contraintes if c["id"] == i), None):
            atts = [x.partition("/")[0] for k in ("attribut", "gauche", "droite", "association") if k in c for x in [c[k]]]
            atts += [x.partition("/")[0] for k in ("attributs", "elements", "obligatoires", "vides") for x in c.get(k, [])]
            # Une unicité peut porter la preuve de la contrainte sans porter son identifiant.
            siennes = gardes.get(i) or [g for j in c["justifie_par"] for g in unicites.get(j, [])]
            ou = ", ".join(dict.fromkeys(y for a in atts for y in champs.get(a, [])))
            return p.ref(i), ou or vide, " ; ".join(f"{n} : {g}" for n, g in dict.fromkeys(siennes)) or vide
        ou = ", ".join(champs.get(i, []))
        if i in p.att:
            if i not in p.porteurs:
                return p.ref(i), "donnée calculée, non stockée" if p.att[i]["calculee"] else vide, "—"
            siennes = [f"{n} : {g}" for n, g in gardes.get(i, [])] + ([f"obligatoire : {general}"] if p.att[i]["obligatoire"] else [])
            return f"{p.ref(p.porteurs[i])} : {p.ref(i)}", ou or vide, " ; ".join(siennes) or "aucune"
        return p.ref(i), ou or vide, " ; ".join(f"{n} : {g}" for n, g in gardes.get(i, [])) or "—"

    directes = {j for x in p.contraintes + p.cas for j in x["justifie_par"]} - {r["id"] for r in p.regles}
    elements = {*p.att, *(x["id"] for x in p.contraintes + p.associations + p.entites + p.specialisations)}
    lignes = []
    for preuve in [r["id"] for r in p.regles] + sorted(directes):
        cas = p.refs([c["id"] for c in p.cas if preuve in c["justifie_par"]], "aucun")
        trouvees = [ligne(i) for i in p.cite_par.get(preuve, []) if i in elements]
        if not trouvees:
            regle = next((r for r in p.regles if r["id"] == preuve), {})
            trouvees = [("—", "—", documents.NIVEAUX["application"] if "application" in (regle.get("destination") or [])
                         else "aucun élément du modèle ne la cite")]
        lignes += [(p.ref(preuve), *x, cas if n == 0 else "idem") for n, x in enumerate(trouvees)]
    return tableau(("Règle", "Élément du modèle", "Collection et champ", "Garantie", "Cas de test"), lignes) if lignes else ["Aucune règle.", ""]


def collections(p: "Projet") -> list[str]:
    """Le plan obtenu, champ par champ."""
    from moteur import documents
    if p.mpd is None:
        return []
    L = ["### Collections", "", "`*` : obligatoire. Un champ facultatif sans valeur est absent du document.", ""]
    for c in p.mpd["collections"]:
        L += ["```", *documents.arbre(c), "```", ""]
    r = p.resultat or {}
    if r.get("fichiers"):
        L += ["### Fichiers de la base", "", f"Livrés dans `sortie/`. État : {'en échec, à ne pas utiliser' if r['verdict'] == 'echec' else cellule(essai(r))}.", "",
              *(f"- `{f}`" for f in r["fichiers"]), ""]
    if r.get("non_traduits"):
        L += ["### Ce que ces fichiers ne posent pas", "", *(f"- {cellule(p.libre(x))}" for x in r["non_traduits"]), ""]
    return L + (["### À programmer dans l'application", "", *(f"- {cellule(p.libre(h))}" for h in p.mpd["hors_base"]), ""] if p.mpd["hors_base"] else [])


def hypotheses(p: "Projet", ouvert: str) -> list[tuple]:
    """Choix par défaut propres aux documents : textes sans longueur, suppressions sans décision."""
    from moteur import mld
    lignes = []
    for a in p.donnees:
        if not a["calculee"] and (a["type"] == "texte" and not a.get("longueur") or a["type"] == "decimal" and not a.get("precision")):
            quoi = "Longueur non décidée : aucun maximum contrôlé, et taille du document inconnue" if a["type"] == "texte" else \
                "Précision non décidée : le nombre de chiffres n'est pas contrôlé"
            lignes.append((quoi, "aucune source ni réponse ne la donne", p.ref(a["id"]), ouvert))
    formes = {l["association"]: l for l in (p.f["decisions"].get("documents") or {}).get("liens", [])}
    for r in p.associations:
        l, choisis = formes.get(r["id"]), [s for s in p.f["decisions"]["suppressions"] if s["association"] == r["id"]]
        if l is None:
            continue
        # Côtés désignés par une référence ; l'élément qui contient emporte ce qu'il contient.
        cotes = [x for x in mld.visees(r) if not (l["forme"] != "collection" and "dans" in l and mld.designe(x, l["dans"]))]
        lignes += [(f"Suppression refusée tant qu'il reste des éléments liés, côté {p.ref(x['entite'])}, à programmer dans l'application",
                    "aucune décision enregistrée : le choix le plus prudent s'applique", p.ref(r["id"]), ouvert)
                   for x in cotes if not any(s.get("patte") is None or mld.designe(x, s["patte"]) for s in choisis)]
    lignes.append(("Structure fermée : un champ inconnu est refusé", "choix du moteur, à tenir par l'application si la base ne le fait pas", "tout le plan",
                   ouvert))
    return lignes
