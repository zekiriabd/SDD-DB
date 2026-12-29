"""Validation HUMAINE du dictionnaire, du modèle ou du schéma physique. À lancer par l'utilisateur, dans son terminal.

    approuver.py <projet>              valide ce qui est en attente
    approuver.py <projet> --adopter    déclare siennes des validations sans signature ou venues d'un autre poste
"""
from __future__ import annotations

import getpass
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moteur.commun import (DOCUMENTS, FONCTIONS, ErreurProjet, a_approuver, charger, console_utf8,  # noqa: E402
                           contenus, dossier_projet, empreinte, empreintes, famille, methode)
from moteur import (authenticite, coherence, documents, dossier, dossier_documents, ecrans, generation, hypotheses, lectures, liens,  # noqa: E402
                    modification, notation, phrases, preuves, versions)
from moteur.projet import dessiner, statut  # noqa: E402


def presenter(projet: Path, element: str) -> None:
    if element == "dictionnaire":
        d = charger(projet, "dictionnaire")
        print("\n=== Dictionnaire et règles ===")
        for c in d["concepts"]:
            syn = f" (aussi : {', '.join(c['synonymes'])})" if c["synonymes"] else ""
            print(f"\n{c['nom']}{syn} : {c['definition']}")
            for a in (a for a in d["donnees"] if a["concept"] == c["id"]):
                notes = (["obligatoire"] if a["obligatoire"] else []) + dossier.nature(a)
                if a["obligatoire"] is None:
                    notes.append("OBLIGATION NON DÉCIDÉE")
                if a["defaut"] is not None:
                    f = a["defaut"]["fonction"] if isinstance(a["defaut"], dict) else None
                    notes.append(f"défaut {FONCTIONS[f] if f else a['defaut']}")
                print(f"  - {a['nom']} [{dossier.type_lisible(a) if a['type'] else 'TYPE NON DÉCIDÉ'}] {', '.join(notes)}")
        noms = {a["id"]: a["nom"] for a in d["donnees"]}
        for x in d.get("dependances", []):
            connu, donne = (" et ".join(noms[a] for a in x[k]) for k in ("determinant", "determine"))
            print(f"  {x['id']} connaître {connu} suffit à connaître {donne}")
        print()
        donnees = {a["id"]: a for a in d["donnees"]}
        natures = {s["id"]: s for s in charger(projet, "cadrage")["sources"]}
        for e in ecrans.tous(projet):
            s = natures[e["source"]]
            lu = "" if s["chemin"].lower().endswith((".html", ".htm")) else "  >>> lu sur une image : comparez avec l'original"
            print(f"\nÉcran {e['id']} {e['titre']} ({s['chemin']}){lu}")
            for c in e["champs"]:
                print(f"  - {c['libelle']}{' *' if c['obligatoire'] else ''} -> {ecrans.destination(c, donnees)}"
                      + (f" [{c['reprise']}]" if c.get("reprise") else ""))
            print(f"  actions : {', '.join(a['libelle'] for a in e['actions'])}")
        if d.get("liens"):
            print("Liens entre ces éléments :")
        for l in d.get("liens", []):
            print("\n".join(f"  {l['id']} {x}" for x in liens.phrases(d, l)))
        print()
        for r in charger(projet, "regles")["regles"]:
            print(f"  {r['id']} {r['enonce']}\n         compris : {r['compris']}")
        tranchees = [q for q in charger(projet, "questions")["questions"] if q["sujet"] == "contradiction"]
        if tranchees:
            print("\nContradictions, et votre décision :")
        for q in tranchees:
            print(f"  {q['id']} {q['question']}\n         décidé : {q.get('reponse')}")
        _reponses(projet, "Vos réponses", lambda q: q["serie"] == "metier" and not q.get("alerte")
                  and q["sujet"] != "contradiction" and not hypotheses.acceptee(q))
        _hypotheses(projet, "metier")
        _ecartees(projet, ("extraction", "reponses"))
        _reponses(projet, "Réponses sur des choix de modélisation, à valider plus tard avec le modèle",
                  lambda q: q["serie"] == "metier" and q.get("alerte"))
        for q in charger(projet, "questions")["questions"]:
            if q["statut"] in ("ouverte", "differee"):
                qui = f", attendue de {q['attend_de']}" if q.get("attend_de") else ""
                print(f"  ! {q['id']} sans réponse{qui}, jugée non bloquante par l'agent : {q['question']}")
        hyp = [q for q in charger(projet, "questions")["questions"] if q["statut"] in ("hypothese", "non_applicable") and not hypotheses.ecartee(q)]
        for q in hyp:
            print(f"  ! {q['id']} {q['statut']} : {q['question']} -> {q.get('reponse') or q.get('justification')}")
    elif element == "mpd":
        if famille(projet) in DOCUMENTS:
            return _plan_documents(projet)
        page = projet / "sortie" / "mpd.svg"
        mpd = charger(projet, "mpd-relationnel")
        print("\n=== Schéma physique ===")
        print(f"Dessin ouvert : {page}")
        print(f"Repère, à comparer avec celui affiché en haut du dessin : {empreintes(projet)['mpd'][:8]}")
        for t in mpd["tables"]:
            print(f"  {t['nom']} : {', '.join(c['nom'] for c in t['colonnes'])}")
        if defauts := (charger(projet, "decisions") or {}).get("choix_par_defaut"):
            print("\nChoisi pour vous, sans question :\n" + "\n".join(f"  ! {x}" for x in defauts))
        r = generation.resultat(projet)
        if reserve := preuves.reserve(r):
            print(f"\nLe test du script a une réserve : {reserve}.")
            if seuls := r["cas_generes"].get("sans_autre_preuve"):
                print("Prouvés par rien :\n" + "\n".join(f"  ! {x}" for x in seuls))
        for titre, cle in (("À savoir avant de valider", "avertissements"), ("Laissé à l'application", "hors_base")):
            if mpd.get(cle):
                print(f"\n{titre} :\n" + "\n".join(f"  ! {x}" for x in mpd[cle]))
        if pourquoi := dossier.choix_techniques(projet):
            print("", *pourquoi, sep="\n")
        _reponses(projet, "Vos réponses techniques", lambda q: q["serie"] == "technique" and not hypotheses.acceptee(q))
        _hypotheses(projet, "technique")
        webbrowser.open(page.as_uri())
    else:
        m = charger(projet, "mcd")
        mots = notation.MOTS[methode(projet)]
        dessiner(projet, methode(projet))
        image = projet / "sortie" / f"mcd.{methode(projet)}.svg"
        print(f"\nDessin ouvert : {image}")
        webbrowser.open(image.as_uri())
        att = {a["id"]: a["nom"] for a in charger(projet, "dictionnaire")["donnees"]}
        print(f"\n=== {mots['modele']} ===")
        for e in m["entites"]:
            i = e["identifiant"]
            print(f"\n{e['nom']} ({mots['identifiant']}, {i['nature']} : {', '.join(att[a] for a in i['attributs']) or '-'})")
            print("  " + ", ".join(att[a] for a in e["attributs"]))
        print()
        for r in m["associations"]:
            for ligne in notation.lecture({**m, "associations": [r], "specialisations": []}):
                print(ligne)
            for phrase in r.get("phrases", []):
                print(f"  - {phrase}")
        for ligne in notation.lecture({**m, "associations": []}):       # les sous-types, une seule fois
            print(ligne)
        for attendu, titre in (("accepte", "La base ACCEPTERA"), ("refuse", "La base REFUSERA")):
            print(f"\n{titre} :")
            for c in charger(projet, "exemples")["cas"]:
                if c["attendu"] == attendu:
                    print(f"  - {c['phrase']}")
        if sans := phrases.laissees(projet):
            print("\nPhrases du testeur laissées à l'application, sans essai :", *sans, sep="\n  - ")
        if lues := lectures.a_montrer(projet):
            print("\nCe que la base devra savoir relire :", *lues, sep="\n  - ")
        print("\nRègles laissées à l'application :")
        for r in charger(projet, "regles")["regles"]:
            if "application" in r["destination"]:
                print(f"  - {r['id']} {r['enonce']} ({r.get('explication') or 'sans précision'})")
        _ecartees(projet, ("modele",))
        _reponses(projet, "Choix de modélisation confirmés", lambda q: q["serie"] == "metier" and q.get("alerte"))


def _plan_documents(projet: Path) -> None:
    """Le plan d'une base NoSQL : ses collections, puis ce que la base tient et ce qu'elle laisse à l'application."""
    mpd, page = charger(projet, "mpd-documents"), projet / "sortie" / "mpd.svg"
    print("\n=== Plan des documents ===\nRepère :", empreintes(projet)["mpd"][:8])
    r = generation.resultat(projet) or {"verdict": "non_teste", "raison": "aucun résultat à jour"}
    print("Résultat : " + {"teste": dossier_documents.essai(r), "echec": "EN ÉCHEC, ne pas utiliser ce plan"}.get(r["verdict"], f"NON TESTÉ, {r['raison']}"))
    for c in mpd["collections"]:
        print("\n" + "\n".join(f"  {x}" for x in documents.arbre(c)))
    tenus = [f"{x['nom']} : {en_clair(c, x)} ({documents.niveau_en_clair(x['garantie'], r)})" for c in mpd["collections"] for cle, en_clair in (
        ("uniques", documents.unicite_en_clair), ("regles", documents.regle_en_clair)) for x in c[cle] if x["garantie"] in documents.TENUS]
    copies = [f"{c['nom']}.{chemin} recopie {x['copie']['collection']}.{x['copie']['champ']}" for c in mpd["collections"]
              for chemin, x in documents.parcourir(c["champs"]) if x["nature"] == "copie"]
    phrases = {l["id"]: l["phrase"] for l in (charger(projet, "exemples") or {}).get("lectures", [])}
    lues = [f"{l['id']} {phrases.get(l['id'], '')} : {l['collection']}, {dossier_documents.acces(l)}, {l['requetes']} requête(s)" for l in mpd["lectures"]]
    for titre, lignes in (("Lectures", lues), ("Garanti par la base ou par la forme du document", tenus or ["rien d'établi"]), ("À programmer dans l'application", mpd["hors_base"]),
                          ("Fichiers validés avec ce plan", r.get("fichiers")), ("Ce que ces fichiers ne posent pas", r.get("non_traduits")),
                          ("Ce que l'essai ne prouve pas", r.get("raisons_non_verifiees")),
                          ("Données recopiées à tenir à jour", copies), ("À savoir avant de valider", mpd["avertissements"]),
                          ("Choisi pour vous, sans question", (charger(projet, "decisions") or {}).get("choix_par_defaut"))):
        if lignes:
            print(f"\n{titre} :\n" + "\n".join(f"  ! {x}" for x in lignes))
    if pourquoi := dossier.choix_techniques(projet):
        print("", *pourquoi, sep="\n")
    _reponses(projet, "Vos réponses techniques", lambda q: q["serie"] == "technique" and not hypotheses.acceptee(q))
    _hypotheses(projet, "technique")
    if page.is_file():
        print(f"\nDessin ouvert : {page}")
        webbrowser.open(page.as_uri())


def _hypotheses(projet: Path, serie: str) -> None:
    """Ce que l'outil a proposé ou écarté lui-même se relit à part de ce que l'utilisateur a répondu."""
    c = hypotheses.Contexte(projet)
    siennes = [q for q in c.questions if q["serie"] == serie]
    if vues := [q for q in siennes if hypotheses.acceptee(q)]:
        print("\nHypothèses de l'outil, que vous avez acceptées ou corrigées :")
    for q in vues:
        propose = hypotheses.corrigee(q, c)
        print(f"  {q['id']} {q['question']}\n         retenu : {q['reponse']}" + (f" (l'outil proposait : {propose})" if propose else "")
              + f"\n         raison : {q.get('raison')} ; source : {hypotheses.source_lisible(q)}")
        if q.get("sans_effet"):
            print(f"         SANS EFFET sur le modèle : {q['sans_effet']}")
    if x := hypotheses.ecartes(hypotheses.Contexte(projet, siennes)):
        print("\nSujets écartés par l'outil, sans vous poser la question :", *x, sep="\n  ! ")


def _ecartees(projet: Path, phases: tuple[str, ...]) -> None:
    for r in (charger(projet, "relecture") or {"remarques": []})["remarques"]:
        if r.get("phase", "extraction") in phases and (r.get("suite") or {}).get("action") == "rejete":
            print(f"  ! {r['id']} remarque du relecteur écartée : {r['constat']} -> {r['suite'].get('explication')}")


def _reponses(projet: Path, titre: str, garder) -> None:
    """Les réponses sont approuvées avec le reste : elles sont donc montrées."""
    repondues = [q for q in charger(projet, "questions")["questions"] if q["statut"] == "repondue" and garder(q)]
    if repondues:
        print(f"\n{titre} :")
    for q in repondues:
        print(f"  {q['id']} {q['question']}\n         réponse : {q['reponse']}")
        if q.get("sans_effet"):
            print(f"         SANS EFFET sur le modèle : {q['sans_effet']}")


def montrer_dossier(projet: Path) -> None:
    """Dossier de conception à jour, à lire avant de valider ; réécrit ensuite avec la validation."""
    r = dossier.livrer(projet, statut(projet))
    print(f"\nDossier de conception : projets/{projet.name}/sortie/dossier.md" if "dossier" in r else f"\nAttention : {r['avertissement']}")


def montrer_modification(projet: Path) -> None:
    """Ce que l'agent a changé sans l'avoir annoncé se lit avant de valider."""
    m = modification.pour_statut(projet).get("modification")
    if m is None:
        return
    print("\n>>> Modification demandée : " + " ; ".join(m.get("demandes", [])))
    for x in m.get("declares", []):
        print(f"  annoncé : {x}")
    for x in [m["erreur"]] if "erreur" in m else m["debordements"] + m["non_faits"]:
        print(f"  ! {x}")
    if m["conforme"]:
        print(f"  Rien d'autre n'a changé dans : {' ; '.join(m['compares'])}.")
    if m.get("non_compares"):
        print(f"  Non comparé : {' ; '.join(m['non_compares'])}.")


def archiver(projet: Path, valides: dict[str, dict]) -> int:
    """Ajoute une version à l'historique, sans jamais en réécrire une. Rend son numéro."""
    (projet / "versions").mkdir(exist_ok=True)
    connues = versions.toutes(projet)
    if connues and not (projet / "versions" / "0001.json").exists():
        for n, v in enumerate(connues):       # validations d'avant l'historique
            connues[n] = _deposer(projet, v, connues[:n])
    x = next(iter(valides.values()))
    fichiers = {n: c for n in versions.ARCHIVES if (c := charger(projet, n)) is not None}
    n = len(connues) + 1
    _deposer(projet, {"version": n, "date": x["date"], "auteur": x["auteur"], "fichiers": fichiers,
                      "elements": {k: {c: v[c] for c in ("sha256", "contenu")} for k, v in valides.items()}}, connues)
    return n


def _deposer(projet: Path, v: dict, precedentes: list[dict]) -> dict:
    f = projet / "versions" / f"{v['version']:04}.json"
    if f.exists():
        raise ErreurProjet(f"versions/{f.name} existe déjà : relance la commande")
    v = versions.sceller(v, precedentes)
    if not v.get("reprise"):     # reprise d'avant l'historique : la signer ferait croire à une validation d'aujourd'hui
        v = authenticite.signer(v)
    # Le registre d'abord : après une coupure, il cite une version jamais écrite, ce qui n'approuve rien.
    authenticite.inscrire(projet, {v["sceau"]})
    versions.deposer(f, v)
    return {k: x for k, x in v.items() if k not in ("sceau", "signature")}


def _citer(projet: Path, fiche: dict) -> dict:
    """Les approbations d'avant l'historique citent désormais la version qui les garde : elles restent valables après une validation partielle."""
    connues = versions.toutes(projet)
    out = {}
    for k, x in fiche.items():
        n = next((v["version"] for v in reversed(connues) if v["elements"].get(k, {}).get("sha256") == x.get("sha256")), None)
        out[k] = x if "version" in x or n is None else {**x, "version": n}
    return out


def adopter(projet: Path) -> int:
    """L'utilisateur reconnaît des validations que rien ne prouve. Seul le registre change, jamais le projet."""
    faux, _, postes = authenticite.examiner(projet)
    if not faux:
        print("Rien à adopter : toutes les validations de ce projet sont reconnues.")
        return 0
    print(f"\n=== Validations non reconnues de {projet.name} ===\n" + "\n".join(f"  ! {x}" for x in faux) + "\n\nHistorique présent :")
    vues = versions.toutes(projet)
    for v in vues:
        print(f"  version {v['version']} : {', '.join(v['elements'])}, le {v['date']}, par {v['auteur']}")
    if postes:
        print(f"\nPoste(s) à déclarer : {', '.join(sorted(postes))}. Leurs prochaines versions passeront aussi, sans pouvoir être vérifiées ici.")
    print("\nN'acceptez que si vous avez fait ces validations, ou une personne de confiance. Pour les relire d'abord : "
          f"python .sddm/moteur/projet.py comparer {projet.name} <version>")
    if input("\nTapez « adopter » pour les déclarer vôtres : ").strip().lower() != "adopter":
        print("Rien n'a été adopté.")
        return 1
    if versions.toutes(projet) != vues or authenticite.examiner(projet)[0] != faux:
        print("Rien n'a été adopté : l'historique a changé pendant la lecture. Relancez la commande.")
        return 1
    authenticite.inscrire(projet, postes=postes)
    print(f"Adopté. Aucun fichier du projet n'a changé. Relancez /modeliser {projet.name}")
    return 0


def main(argv: list[str]) -> int:
    console_utf8()
    adoption = "--adopter" in argv
    argv = [x for x in argv if x != "--adopter"]
    if len(argv) != 1:
        print("Usage : python .sddm/moteur/approuver.py <projet> [--adopter]")
        return 2
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Refusé : la validation se fait par une personne, dans un terminal interactif.", file=sys.stderr)
        return 2
    try:
        projet = dossier_projet(argv[0])
        if adoption:
            if not projet.is_dir():
                raise ErreurProjet(f"projet inconnu : {argv[0]}")
            return adopter(projet)
        faux, _ = authenticite.verifier(projet)
        if faux:
            raise ErreurProjet(" ; ".join(faux))
        etape = statut(projet)
        if etape["type"] != "utilisateur":
            print(f"Rien à valider pour l'instant. Étape en cours : {etape['message']}")
            return 1
        permis = {"valider-dictionnaire": ("dictionnaire",), "valider-mcd": ("dictionnaire", "mcd"),
                  "valider-mpd": ("mpd",)}[etape["etape"]]
        elements = [e for e in a_approuver(projet) if e in permis]
        contenu = contenus(projet)
        vues = {k: empreinte(v) for k, v in contenu.items()}
        changements = coherence.impact(projet)
        montrer_dossier(projet)
        for e in elements:
            presenter(projet, e)
        for e in elements:
            if e in changements:
                print("\n>>> Changé depuis votre dernière validation :")
                for ligne in changements[e]:
                    print(f"  * {ligne}")
        montrer_modification(projet)
        if input("\nTapez « oui » pour valider : ").strip().lower() != "oui":
            print("Non validé. Dites à l'agent ce qu'il faut corriger.")
            return 1
        if empreintes(projet) != vues:
            print("Non validé : le modèle a changé pendant la lecture. Relancez la commande.")
            return 1
        quand = datetime.now().isoformat(timespec="seconds")
        valides = {e: {"sha256": vues[e], "contenu": contenu[e], "auteur": getpass.getuser(), "date": quand} for e in elements}
        # L'archive d'abord : après une coupure entre les deux, rien n'est approuvé et la validation se refait.
        numero = archiver(projet, valides)
        fiche = (charger(projet, "approbations") or {}) | {e: {**x, "version": numero} for e, x in valides.items()}
        versions.deposer(projet / "modele" / "approbations.json", _citer(projet, fiche))
        montrer_dossier(projet)
    except ErreurProjet as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    print(f"Validé, version {numero}. Relancez /modeliser {projet.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
