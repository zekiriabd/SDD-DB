"""Du modèle validé au script testé. Le rapport ne dit « testé » que si le test a réellement eu lieu."""
from __future__ import annotations

import json
from pathlib import Path

from moteur import (coherence, controles, dessin, dialectes, donnees, droits, ecrans, exemples, exports, generation_documents, index, lectures,
                    lectures_sql, mld, notation, preuves, refus)
from moteur.commun import DOCUMENTS, ErreurProjet, charger, empreinte, empreintes, famille, methode, reponses
from moteur.dialectes.base import BaseIndisponible, attendu, ecarts

ENTREES = ("dictionnaire", "regles", "mcd", "exemples", "decisions")


def empreinte_entrees(projet: Path) -> str:
    """Le résultat se périme aussi quand une réponse technique change : le schéma approuvé reposait sur elle. Sa raison ne change rien au schéma."""
    demo = charger(projet, "donnees")
    return empreinte([charger(projet, n) for n in ENTREES] + [reponses(projet, lambda q: q["serie"] == "technique", raison=False)]
                     + ([] if demo is None else [demo]) + ([{"famille": famille(projet)}] if famille(projet) else []))


def resultat(projet: Path) -> dict | None:
    """Dernier résultat, s'il correspond encore au modèle."""
    f = projet / "sortie" / "resultat.json"
    if not f.is_file():
        return None
    r = json.loads(f.read_text(encoding="utf-8"))
    return r if r["entrees"] == empreinte_entrees(projet) and not (r.get("type") == "documents" and generation_documents.depasse(r)) else None


def pourquoi_regenerer(projet: Path) -> str | None:
    """Ce qui périme un résultat dont le modèle n'a pourtant pas changé ; None sinon."""
    f = projet / "sortie" / "resultat.json"
    r = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    return generation_documents.depasse(r) if r.get("type") == "documents" and r["entrees"] == empreinte_entrees(projet) else None


def _ecrire(f: Path, texte: str) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(texte, encoding="utf-8", newline="\n")


def generer(projet: Path) -> dict:
    for f in (projet / "sortie").glob("droits.*.sql"):      # jamais les droits d'un ancien choix, NoSQL compris
        f.unlink()
    if famille(projet) in DOCUMENTS:
        return generation_documents.generer(projet, empreinte_entrees(projet))
    (projet / "modele" / "mpd-documents.json").unlink(missing_ok=True)      # plan d'un ancien choix NoSQL
    generation_documents.effacer(projet)
    dico, regles, mcd, cas_neutres, dec = (charger(projet, n) for n in ENTREES)
    moteur = dec["moteur"]["nom"]
    if pb := coherence.contradictions(mcd, dico, cas_neutres):
        raise ErreurProjet(f"le modèle se contredit : {pb[0]}")
    try:
        mpd = mld.construire(dico, regles, mcd, dec)
    except ValueError as exc:
        raise ErreurProjet(f"schéma impossible à construire : {exc}") from exc
    if pb := controles.schema("mpd-relationnel", mpd):
        raise ErreurProjet(f"schéma neutre invalide : {pb[0]}")
    _ecrire(projet / "modele" / "mpd-relationnel.json", json.dumps(mpd, ensure_ascii=False, indent=2) + "\n")
    r = {"entrees": empreinte_entrees(projet), "moteur": moteur, "verdict": "non_teste", "raison": None,
         "problemes": [f"conversion : {e}" for e in coherence.fidelite(mcd, dico, mpd, dec)], "cas_joues": 0,
         "raisons_non_verifiees": [], "cas_generes": None, "donnees": None,
         "lectures": lectures_sql.bilan(cas_neutres, lectures.ecrans_sans_lecture(
             ecrans.tous(projet), cas_neutres.get("lectures", []), dico))}
    # Pour le rapport et la page : le schéma neutre approuvé, déjà écrit, ne change pas.
    mpd["avertissements"] += index.avertissements(mpd, mcd, dico, dec, cas_neutres.get("lectures", []), moteur,
                                                  charger(projet, "questions")["questions"])
    for motif in ("donnees.*.sql", "lectures.*.sql"):       # jamais un fichier d'une génération précédente
        for f in (projet / "sortie").glob(motif):
            f.unlink()
    demo = charger(projet, "donnees")
    if demo is not None:
        r["donnees"] = {"verdict": "non_livrees", "problemes": controles.schema("donnees", demo) or donnees.controler(mpd, mcd, demo)}
    if r["problemes"]:
        r["verdict"] = "echec"
        return _livrer(projet, mpd, mcd, dico, regles, r)
    if moteur not in dialectes.RELATIONNELS:
        r["raison"] = f"aucun traducteur pour {dec['moteur']['saisi'] or moteur} : le schéma neutre est livré seul"
        return _livrer(projet, mpd, mcd, dico, regles, r)
    d = dialectes.charger(moteur)
    cles = dec["cle_primaire"]
    if moteur == "oracle" and "mixte" in (cles["strategie"], *cles["exceptions"].values()):
        mpd["avertissements"].append("public_id : généré par SYS_GUID(), qui peut être prévisible")
    try:
        script = d.generer(mpd)
        cas = exemples.instructions(d, mpd, cas_neutres)
        generes = preuves.generer(d, mpd, mcd, dico)
        lues = lectures_sql.traduire(d, mpd, mcd, cas_neutres)
        roles, script_droits, bilan_droits = droits.preparer(d, mpd, dec, projet.name) if dec.get("droits") else ([], "", None)
    except ValueError as exc:
        raise ErreurProjet(f"script {moteur} impossible : {exc}") from exc
    if script != d.generer(json.loads(json.dumps(mpd))):
        r["problemes"].append("le script change d'une génération à l'autre")
    _ecrire(projet / "sortie" / f"schema.{moteur}.sql", script)
    _ecrire(projet / "sortie" / f"tests.{moteur}.sql", exemples.script(d, cas))
    _ecrire(projet / "sortie" / f"tests-generes.{moteur}.sql",
            exemples.script(d, generes.cas, "Cas générés par le moteur, non validés par l'utilisateur, à jouer sur des tables vides,"))
    if lues:
        _ecrire(projet / "sortie" / f"lectures.{moteur}.sql", lectures_sql.script(d, lues))
    if roles:
        r["droits"] = bilan_droits
        _ecrire(projet / "sortie" / f"droits.{moteur}.sql", script_droits)
    g = r["cas_generes"] = {"construits": len(generes.cas), "joues": 0, "prouves": 0, "non_prouves": generes.non_prouves,
                            "garantis_par_structure": generes.structure}
    raisons = refus.Raisons(d, mpd, mcd)
    restes = list(generes.restes)
    g["sans_autre_preuve"] = preuves.sans_autre_preuve(d, mpd, cas_neutres, raisons, restes)
    if n := sum(c["attendu"] == "accepte" for c in generes.cas):
        g["calculs"] = n
    try:
        with d.base_jetable() as base:
            r["problemes"] += [f"exécution : {e}" for e in base.executer(script)]
            if not r["problemes"]:
                r["problemes"] += [f"structure : {e}" for e in ecarts(attendu(d, mpd), base.lire())]
                pb, r["raisons_non_verifiees"] = exemples.verifier(base, cas, raisons)
                r["problemes"] += [f"cas : {e}" for e in pb]
                pb, sans_preuve = preuves.jouer(base, generes.cas, raisons)
                r["problemes"] += [f"cas généré : {e}" for e in pb]
                g.update(joues=len(generes.cas), prouves=len(generes.cas) - len(pb) - len(sans_preuve),
                         non_prouves=g["non_prouves"] + sans_preuve)
                par_id = {c["id"]: c for c in generes.cas}
                restes += [{"texte": x, "defaut": None, **{k: v for k, v in par_id[x.split()[0]].items() if k in ("attendues", "defaut", "si", "passage")}}
                           for x in sans_preuve]
                g["sans_autre_preuve"] = preuves.sans_autre_preuve(d, mpd, cas_neutres, raisons, restes, {
                    x.split()[0] for x in r["raisons_non_verifiees"]})
                if lues:
                    r["problemes"] += [f"lecture : {e}" for e in lectures_sql.jouer(base, d, mpd, cas_neutres, lues, r["lectures"])]
                if not r["problemes"]:
                    _demonstration(projet, d, mpd, demo, r, base)
                if roles and not r["problemes"]:
                    r["problemes"] += [f"droits : {e}" for e in droits.essayer(base, d, mpd, roles, bilan_droits)]
                r["cas_joues"] = len(cas)
        r["verdict"] = "echec" if r["problemes"] else "teste"
    except BaseIndisponible as exc:
        r["raison"] = str(exc)
        if roles:
            bilan_droits["raison"] = str(exc)
        if r["problemes"]:
            r["verdict"] = "echec"
        else:
            _demonstration(projet, d, mpd, demo, r, None)
    return _livrer(projet, mpd, mcd, dico, regles, r)


def _demonstration(projet: Path, d, mpd: dict, demo: dict | None, r: dict, base) -> None:
    """Un jeu refusé n'est pas livré, mais il ne met pas le schéma en cause."""
    if demo is None or r["donnees"]["problemes"]:
        return
    try:
        sql = donnees.instructions(d, mpd, demo)
    except ValueError as exc:
        r["donnees"]["problemes"].append(str(exc))
        return
    if base is not None and (e := base.jouer(sql)):
        r["donnees"]["problemes"].append(f"ligne {e[0] + 1} refusée par la base : {e[1]}")
        return
    r["donnees"]["verdict"] = "teste" if base is not None else "non_teste"
    _ecrire(projet / "sortie" / f"donnees.{d.NOM}.sql", donnees.script(d, sql))


def _livrer(projet: Path, mpd: dict, mcd: dict, dico: dict, regles: dict, r: dict) -> dict:
    _ecrire(projet / "sortie" / "resultat.json", json.dumps(r, ensure_ascii=False, indent=2) + "\n")
    _ecrire(projet / "sortie" / "rapport.md", rapport(projet, mpd, mcd, dico, regles, r))
    # Le repère affiché est celui que l'utilisateur approuve : il lie le dessin au script.
    _ecrire(projet / "sortie" / "mpd.svg", dessin.physique(projet.name, mpd, charger(projet, "decisions"), r,
                                                         empreintes(projet)["mpd"][:8]))
    script = projet / "sortie" / f"schema.{r['moteur']}.sql"
    dec = charger(projet, "decisions")
    r["exports"] = exports.ecrire(projet / "sortie", dec["exports"], projet.name, mpd, mcd, dico, dec, r, charger(projet, "exemples")["cas"],
                                  script.read_text(encoding="utf-8") if script.is_file() else None,
                                  empreintes(projet)["mpd"][:8], coherence.impact(projet).get("mpd", []))
    for m in notation.METHODES:
        _ecrire(projet / "sortie" / f"mcd.{m}.svg", dessin.conceptuel(projet.name, mcd, dico, m))
    return r


def _cellule(x: str) -> str:
    return x.replace("|", "\\|").replace("\n", " ")


def _cas_generes(g: dict | None) -> list[str]:
    """Compte à part : ces cas ne viennent pas de l'utilisateur."""
    if g is None:
        return []
    total = g["construits"] + sum(not x.startswith("GEN-") for x in g["non_prouves"])
    L = ["", "## Cas générés par le moteur", "", "En plus des cas que tu as validés, le moteur essaie d'enfreindre chaque donnée "
         "obligatoire, chaque lien, chaque maximum de 1 et chaque cycle de vie du modèle.", "",
         f"**{g['prouves']} prouvés sur {total}**, chacun refusé par la base pour la bonne raison"
         + (f", sauf {g['calculs']} qui vérifient la valeur d'une donnée calculée." if g.get("calculs") else ".") if g["joues"] else
         f"**Aucun n'a été joué** : {g['construits']} cas construits sur {total}, sans base pour les essayer."]
    if g["non_prouves"]:
        L += ["", f"{len(g['non_prouves'])} non prouvés :", ""] + [f"- {_cellule(x)}" for x in g["non_prouves"]]
        if (seuls := g.get("sans_autre_preuve")) and g["joues"]:
            L += ["", f"**Prouvés par rien**, ni cas généré ni cas validé ({len(seuls)}) :", ""] + [f"- {_cellule(x)}" for x in seuls]
        elif g["joues"] and "sans_autre_preuve" in g:
            L += ["", "Chacun est prouvé par un cas que tu as validé."]
    if g["garantis_par_structure"]:
        L += ["", "Garantis par la forme des tables, sans cas possible :", ""] + [f"- {x}" for x in g["garantis_par_structure"]]
    return L


def rapport(projet: Path, mpd: dict, mcd: dict, dico: dict, regles: dict, r: dict) -> str:
    verdict = {"teste": f"**Testé** sur une base {r['moteur']} jetable : structure conforme, {r['cas_joues']} cas conformes.",
               "echec": "**En échec** : ce script ne doit pas être utilisé.",
               "non_teste": f"**Non testé** : {r['raison']}."}[r["verdict"]]
    if reserve := preuves.reserve(r):
        verdict += f" **Avec une réserve** : {reserve} ; voir « Cas générés par le moteur »."
    L = [f"# Rapport : {projet.name}", "", "## Résultat", "", verdict, ""] + [f"- {p}" for p in r["problemes"]]
    if sans := r.get("raisons_non_verifiees"):
        L += ["", f"**Raison du refus non vérifiée** pour {len(sans)} cas : la base refuse, mais rien ne prouve que ce soit "
              "pour la bonne raison.", ""] + [f"- {_cellule(x)}" for x in sans]
    L += _cas_generes(r.get("cas_generes"))
    L += lectures_sql.section(r.get("lectures"), charger(projet, "exemples"), mcd, dico, r["moteur"],
                              (projet / "sortie" / f"lectures.{r['moteur']}.sql").is_file())
    if demo := r.get("donnees"):
        L += ["", "## Données de démonstration", "", {
            "teste": f"Fichier `donnees.{r['moteur']}.sql`, à part du schéma. **Testé** sur la base jetable ; données fictives.",
            "non_teste": f"Fichier `donnees.{r['moteur']}.sql`, à part du schéma. Vérifié par script, **non testé** sur une base.",
            "non_livrees": "**Non livrées.** Le schéma n'est pas en cause." if demo["problemes"] else
                           "**Non livrées**, car le script du schéma n'est pas disponible ou est en échec."}[demo["verdict"]], ""]
        L += [f"- {_cellule(x)}" for x in demo["problemes"]]
    choisie = methode(projet)
    L += ["", "## Schéma physique", "", "![MPD](mpd.svg)", "",
          "Pour l'ouvrir dans PowerAMC (PowerDesigner), Erwin, MySQL Workbench ou DBeaver : importer le script SQL (rétro-ingénierie).", "", f"## {notation.MOTS[choisie]['modele']}", "",
          f"![{notation.MOTS[choisie]['modele']}](mcd.{choisie}.svg)", ""]
    L += [f"- {x}" for x in notation.lecture(mcd)] + [""]
    L += [f"- {p}" for a in mcd["associations"] for p in a.get("phrases", [])]
    L += index.section(mpd, mcd, charger(projet, "decisions"), charger(projet, "exemples").get("lectures", []), r["moteur"])
    L += droits.section(projet, r.get("droits"), {x["id"]: x["nom"] for x in dico["donnees"] + mcd["entites"] + mcd["associations"]}, r["moteur"])
    L += ["", "## Règles", "", "| Règle | Énoncé | Où elle est garantie |", "|---|---|---|"]
    for x in regles["regles"]:
        L.append(f"| {x['id']} | {_cellule(x['enonce'])} | {', '.join(x['destination'] or [])}"
                 f"{' : ' + _cellule(x['explication']) if x.get('explication') else ''} |")
    L += ["", "## À traiter dans l'application", ""] + ([f"- {h}" for h in mpd["hors_base"]] or ["Rien."])
    L += ["", "## Avertissements", ""] + ([f"- {a}" for a in mpd["avertissements"]] or ["Aucun."])
    sources = {e["id"]: e["sources"] for e in dico["donnees"] + mcd["entites"] + mcd["associations"]
               + mcd.get("specialisations", [])}
    L += ["", "## Traçabilité", "", "| Colonne | Élément | Source |", "|---|---|---|"]
    for t in mpd["tables"]:
        for c in t["colonnes"]:
            s = ", ".join(x["ref"] for x in sources.get((c["origine"] or "").partition("/")[0], [])) or "décision technique"
            L.append(f"| {t['nom']}.{c['nom']} | {c['origine'] or t['origine']} | {s} |")
    return "\n".join(L) + "\n"
