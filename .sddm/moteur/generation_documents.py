"""Du modèle validé au plan des documents, pour une base NoSQL. Le rapport ne dit « testé » que si une base l'a joué."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from types import ModuleType

from moteur import coherence, controles, dessin, dialectes, dialectes_documents, documents, ecrans, exports, lectures, lectures_sql, notation
from moteur.commun import ErreurProjet, charger, famille, methode
from moteur.dialectes_documents import base
from moteur.dossier_documents import FAMILLES, RETARD, acces, cellule, essai as essai_en_clair, tableau

# Fichiers d'un ancien choix relationnel : les laisser ferait croire qu'ils correspondent au modèle.
RELATIONNEL = ("schema.*.sql", "tests.*.sql", "tests-generes.*.sql", "lectures.*.sql", "donnees.*.sql", "mpd.svg", *exports.FICHIERS.values())


def dessiner(projet: Path, mpd: dict, r: dict) -> None:
    """Dessin du plan des documents et exports : lot 2."""


SANS_TRADUCTEUR = "aucun traducteur pour "


def depasse(r: dict) -> str | None:
    """Résultat d'avant le traducteur de cette base : ce qu'il faut dire pour inviter à régénérer. None s'il est à jour."""
    if not (r.get("raison") or "").startswith(SANS_TRADUCTEUR) or dialectes_documents.charger(r["moteur"]) is None:
        return None
    return (f"le moteur sait maintenant écrire les fichiers {dialectes.NOSQL[r['moteur']]}, ce qu'il ne savait pas faire lors de cette génération. Le modèle ne change pas ; "
            "ces fichiers, et ce que la base garantit elle-même, seront à relire et à valider")


def anciens(projet: Path) -> list[Path]:
    """Fichiers de base NoSQL déjà livrés, de quelque base qu'ils soient."""
    return sorted(f for motifs in base.FICHIERS.values() for motif in motifs for f in (projet / "sortie").glob(motif))


def effacer(projet: Path) -> None:
    """Ceux d'une génération précédente feraient croire qu'ils correspondent au plan."""
    dossiers = {f.parent for f in anciens(projet)} - {projet / "sortie"}
    for f in anciens(projet):
        f.unlink()
    for d in dossiers:
        if not any(d.iterdir()):
            d.rmdir()


def livrer(projet: Path, mpd: dict, exemples: dict, module: ModuleType, r: dict) -> None:
    """Fichiers de la base, puis essai. Remplit `fichiers`, `non_traduits`, `verdict` et ce que l'essai a montré."""
    from moteur.generation import _ecrire
    nom, r["non_traduits"] = r["moteur"], []
    copie = copy.deepcopy(mpd)
    try:
        rendu, encore, r["non_traduits"] = module.fichiers(copie), module.fichiers(copie), module.non_traduits(copie)
    except ValueError as exc:
        r.update(verdict="echec", problemes=[f"{dialectes.NOSQL[nom]} : {exc}"])
        return
    r["a_programmer"] += len(r["non_traduits"])
    tenus = [x["nom"] for c in mpd["collections"] for x in c["uniques"] + c["regles"] if x["garantie"] in ("base", "client")]
    pb = base.mal_nommes(nom, list(rendu)) + ([] if rendu else [f"traducteur {nom} : aucun fichier rendu"])
    pb += [f"traducteur {nom} : le rendu change d'une fois à l'autre"] * (rendu != encore or list(rendu) != list(encore))
    pb += [f"traducteur {nom} : il modifie le plan des documents"] * (copie != mpd)
    pb += [f"{x} : dite garantie par la base, et non traduite" for x in tenus if any(re.search(rf"(?<!\w){re.escape(x)}(?!\w)", p) for p in r["non_traduits"])]
    if pb:
        r.update(verdict="echec", problemes=pb)
        return
    for f, contenu in sorted(rendu.items()):
        _ecrire(projet / "sortie" / f, contenu)
    r["fichiers"] = sorted(rendu)
    possible, raison = module.disponible()
    if not possible:
        r["raison"] = raison or "aucune base d'essai disponible"
        return
    try:
        essai = module.essayer(dict(rendu), copy.deepcopy(mpd), copy.deepcopy(exemples))
    except base.BaseIndisponible as exc:
        r["raison"] = str(exc)
        return
    except Exception as exc:        # un essai interrompu ne prouve rien, et ne doit pas laisser l'ancien résultat en place
        r.update(verdict="echec", problemes=[f"essai interrompu : {type(exc).__name__} {exc}"])
        return
    r["problemes"] = essai.controler(exemples)
    if nom in base.EMULEES and essai.support != "emulateur":
        r["problemes"].append(f"traducteur {nom} : un essai sur émulateur doit être dit comme tel")
    r["support"], r["cas"] = essai.support, essai.nombres()
    r["cas_joues"] = sum(r["cas"][k] for k in ("accepte", "refuse", "application"))
    r["raisons_non_verifiees"] = [f"{i} : {base.ISSUES[x]} ; {detail}" for i, (x, detail) in essai.cas.items() if x in ("non_joue", "sans_objet")] + essai.non_verifies
    if r["problemes"]:
        r["verdict"] = "echec"
    elif exemples["cas"] and not r["cas_joues"]:
        r["raison"] = "les fichiers passent, mais aucun cas n'a été joué"
    else:
        r["verdict"] = "teste"


def generer(projet: Path, entrees: str) -> dict:
    from moteur.generation import ENTREES, _ecrire
    dico, regles, mcd, cas, dec = (charger(projet, n) for n in ENTREES)
    if pb := coherence.contradictions(mcd, dico, cas):
        raise ErreurProjet(f"le modèle se contredit : {pb[0]}")
    moteur = dec["moteur"]["nom"]
    if (module := dialectes_documents.charger(moteur)) and (pb := base.defauts(moteur, module)):
        raise ErreurProjet(pb[0])
    try:
        mpd, encore = (documents.construire(dico, regles, mcd, cas, dec, famille(projet)) for _ in range(2))
    except ValueError as exc:
        raise ErreurProjet(f"plan des documents impossible à construire : {exc}") from exc
    if pb := controles.schema("mpd-documents", mpd):
        raise ErreurProjet(f"schéma neutre invalide : {pb[0]}")
    for motif in RELATIONNEL:
        for f in (projet / "sortie").glob(motif):
            f.unlink()
    effacer(projet)
    (projet / "modele" / "mpd-relationnel.json").unlink(missing_ok=True)
    _ecrire(projet / "modele" / "mpd-documents.json", json.dumps(mpd, ensure_ascii=False, indent=2) + "\n")
    r = {"type": "documents", "entrees": entrees, "moteur": moteur, "verdict": "non_teste", "raison": None,
         "problemes": [f"conversion : {e}" for e in coherence.fidelite_documents(
             mcd, dico, mpd, dec, cas, famille(projet), dialectes.garanties(dec["moteur"]["nom"]), regles)],
         "cas_joues": 0, "raisons_non_verifiees": [], "cas_generes": None, "donnees": None, "fichiers": [], "exports": [],
         "a_programmer": documents.a_programmer(mpd),
         "lectures": lectures_sql.bilan(cas, lectures.ecrans_sans_lecture(ecrans.tous(projet), cas.get("lectures", []), dico))}
    if json.dumps(mpd) != json.dumps(encore):
        r["problemes"].append("le plan des documents change d'une génération à l'autre")
    if charger(projet, "donnees") is not None:
        r["donnees"] = {"verdict": "non_livrees", "problemes": ["les données de démonstration ne sont pas encore disponibles pour une base NoSQL"]}
    if r["problemes"]:
        r["verdict"] = "echec"
    elif module is None:
        r["raison"] = f"{SANS_TRADUCTEUR}{dialectes.NOSQL.get(moteur) or dec['moteur']['saisi'] or moteur}, le plan des documents est livré seul"
    else:
        livrer(projet, mpd, cas, module, r)
    _ecrire(projet / "sortie" / "resultat.json", json.dumps(r, ensure_ascii=False, indent=2) + "\n")
    dessiner(projet, mpd, r)
    for m in notation.METHODES:
        _ecrire(projet / "sortie" / f"mcd.{m}.svg", dessin.conceptuel(projet.name, mcd, dico, m))
    _ecrire(projet / "sortie" / "rapport.md", rapport(projet, mpd, mcd, dico, cas, regles, r))
    return r


def rapport(projet: Path, mpd: dict, mcd: dict, dico: dict, exemples: dict, regles: dict, r: dict) -> str:
    verdict = {"teste": f"**Résultat** : {essai_en_clair(r)}.",
               "echec": "**En échec** : ce plan ne doit pas être utilisé.", "non_teste": f"**Non testé** : {r['raison']}."}[r["verdict"]]
    n = len(exemples["cas"])
    L = [f"# Rapport : {projet.name}", "", "## Résultat", "", verdict, "", f"Base NoSQL, famille : {FAMILLES[mpd['famille']]}.", ""]
    L += [f"- {cellule(p)}" for p in r["problemes"]]
    if not r["cas_joues"]:
        L += [f"Aucun des {n} cas validés n'a été joué sur une base : ils restent à essayer avec l'application.", ""]
    else:
        L += [f"- {r['cas'][k]} cas {base.ISSUES[k]}" for k in ("accepte", "refuse", "application")] + [""]
    if r["raisons_non_verifiees"]:
        L += ["Ce que l'essai ne prouve pas :", "", *(f"- {cellule(x)}" for x in r["raisons_non_verifiees"]), ""]
    if r["fichiers"]:
        L += ["## Fichiers de la base", "", *(f"- `{f}`" for f in r["fichiers"]), ""]
    if r.get("non_traduits"):
        L += ["## Ce que ces fichiers ne posent pas", "", *(f"- {cellule(x)}" for x in r["non_traduits"]), ""]
    L += ["## Ce que la base garantit", "", *_garanties(mpd, r)]
    L += ["", "## À programmer dans l'application", ""] + ([f"- {cellule(h)}" for h in mpd["hors_base"]] or ["Rien."])
    L += ["", "## Collections", "", "`*` : obligatoire.", ""]
    for c in mpd["collections"]:
        t = c["taille"]
        L += ["```", *documents.arbre(c), "```", "", f"Taille : {documents.taille_en_clair(c)}" + (f" ; limite de la base : {t['limite']}" if t["limite"] else "") + ".", ""]
    L += ["## Lectures", ""]
    phrases = {l["id"]: l["phrase"] for l in exemples.get("lectures", [])}
    L += tableau(("Lecture", "Collection", "Accès", "Requêtes", "Documents suivis", "Remarque"), [
        (f"{l['id']} : {phrases[l['id']]}", l["collection"], acces(l), l["requetes"],
         ", ".join(f"{s['collection']} par {s['reference']}" for s in l["suit"]) or "—", l["remarque"] or "—") for l in mpd["lectures"]])
    if r["lectures"]:
        L += [f"- {cellule(x)}" for x in r["lectures"]["avertissements"]] + [""]
    copies = [(f"{c['nom']}.{chemin}", f"{x['copie']['collection']}.{x['copie']['champ']}", RETARD[x["copie"]["mise_a_jour"]])
              for c in mpd["collections"] for chemin, x in documents.parcourir(c["champs"]) if x["nature"] == "copie"]
    L += ["## Données recopiées", ""] + (tableau(("Copie", "Original", "Mise à jour"), copies) if copies else ["Aucune.", ""])
    lignes = [(i["nom"], ", ".join(f"{f['chemin']} ({f['sens'].replace('decroissant', 'décroissant')})" for f in i["champs"]), i["justification"],
               ", ".join(i["lectures"]) or "aucune") for c in mpd["collections"] for i in c["index"]]
    L += ["## Index", ""] + (tableau(("Index", "Champs", "Justification", "Lectures servies"), lignes) if lignes
                            else ["Aucun index en plus des clés et des unicités.", ""])
    if r["donnees"]:
        L += ["## Données de démonstration", "", "**Non livrées.** " + " ; ".join(r["donnees"]["problemes"]) + ".", ""]
    choisie = methode(projet)
    L += [f"## {notation.MOTS[choisie]['modele']}", "", f"![{notation.MOTS[choisie]['modele']}](mcd.{choisie}.svg)", ""]
    L += [f"- {x}" for x in notation.lecture(mcd)] + ["", "## Règles", ""]
    L += tableau(("Règle", "Énoncé", "Où elle devait être garantie"), [
        (x["id"], x["enonce"], ", ".join(x["destination"] or []) + (f" : {x['explication']}" if x.get("explication") else "")) for x in regles["regles"]])
    L += ["## Avertissements", ""] + ([f"- {cellule(a)}" for a in mpd["avertissements"]] or ["Aucun."])
    sources = {e["id"]: e["sources"] for e in dico["donnees"] + mcd["entites"] + mcd["associations"]}
    L += ["", "## Traçabilité", ""] + tableau(("Champ", "Élément", "Source"), [
        (f"{c['nom']}.{chemin}", x["origine"], ", ".join(s["ref"] for s in sources.get(x["origine"], [])) or "décision technique")
        for c in mpd["collections"] for chemin, x in documents.parcourir(c["champs"])])
    return "\n".join(L).rstrip() + "\n"


def _garanties(mpd: dict, r: dict) -> list[str]:
    """Règle par règle, le niveau tenu, et si un essai l'a montré. Sans traducteur, rien n'est affirmé."""
    lignes = [("structure", mot, documents.niveau_en_clair(mpd["garanties"][k], r)) for k, mot in documents.GENERALES.items()]
    lignes += [(u["nom"], documents.unicite_en_clair(c, u), documents.niveau_en_clair(u["garantie"], r)) for c in mpd["collections"] for u in c["uniques"]]
    lignes += [(x["nom"], documents.regle_en_clair(c, x), documents.niveau_en_clair(x["garantie"], r)) for c in mpd["collections"] for x in c["regles"]]
    return tableau(("Règle", "Contenu", "Garantie"), lignes)[:-1]
