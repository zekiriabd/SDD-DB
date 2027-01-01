"""Pilote d'un projet, sans IA ; sortie JSON. `statut` dit l'étape et la casquette ; chaque autre action rend la suite.

    projet.py statut [projet]                    étape en cours ; sans projet, la liste des projets
    projet.py preparer <projet> --methode merise|uml --bases sqlserver,bigquery --objectif "…" [--exigence forte] [--cle uuid] [--essai oui] --anonymise
                                                 départ, ou documents ajoutés ou changés : inventaire et conversion en Markdown
    projet.py enregistrer <projet>               reporte modele/lot.json, tout ou rien, puis rend le statut
    projet.py accepter <projet> <repère>         l'utilisateur a répondu au tableau d'hypothèses : les lignes non corrigées sont acceptées
    projet.py presenter <projet>                 ce qui est à valider, avec ses dessins, la question à poser et son repère
    projet.py valider <projet> <repère>          après un « Oui » de l'utilisateur à cette question, et seulement après
    projet.py schema <projet>                    le schéma neutre en court, à convertir pour chaque base
    projet.py livrer <projet> <base>             tables écrites par le moteur quand il sait, plus scripts/<base>.* ; compare, puis copie dans sortie/
    projet.py verifier <projet>                  avant de lancer un script à la main : est-ce bien le fichier contrôlé, sans danger ?
    projet.py essayer <projet> [base]            avec --essai oui : joue les scripts livrés sur une base temporaire, créée puis supprimée
    projet.py evolution <projet> [version]       du schéma validé avant à l'actuel : changements et alertes
    projet.py livrer-evolution <projet> [repère] [version]
    projet.py format tout [exemples] | <fichier> format court : tout le premier lot, avec `exemples` pour un projet NoSQL, ou un fichier
    projet.py dossier | questionnaire <projet>   écrit sortie/dossier.md, ou sortie/questionnaire.md et .csv, à faire remplir
    projet.py importer-reponses <projet> <fichier.csv> --auteur "Prénom Nom"    montre ce qui sera importé, avec un repère
    projet.py importer-reponses <projet> <repère>                               après un « Oui »
    projet.py adopter <projet> [repère]          reconnaître des validations venues d'ailleurs
    projet.py versions <projet> ; comparer <projet> <n> [m] ; restaurer <projet> <n>
    projet.py diagramme | methode <projet> merise|uml
    projet.py verifier-modification <projet>     compare ce qui a changé à modele/modification.json
    projet.py resume <projet> [page]             tout le projet en court
    projet.py a-relire <projet>                  pour le relecteur : le modèle en phrases, et les passages que rien ne reprend

Projets commencés avant le parcours unique : generer, migration, type-base et reprendre-base restent disponibles.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moteur import (alertes, authenticite, bases, coherence, controles, conversion, dependances, dessin, dialectes, documents, dossier,  # noqa: E402
                    ecrans, evolution, fiche_documents, generation, generation_documents, hypotheses, lectures, legacy, lot, migration, modification,
                    neutre, notation, preparation, questionnaire, relecture, remise, resume, securite, sens, suppositions, validation, versions)
from moteur.commun import (DOCUMENTS, RACINE, VERSION, ErreurProjet, a_approuver, charger, console_utf8, dossier_projet, famille,  # noqa: E402
                           methode, parcours)

COMMANDE = "python .sddm/moteur/projet.py"
CORRIGER = ("le lot est enregistré et effacé : le prochain ne contient que les éléments à corriger, avec leur id et les champs changés ; "
            '"retirer": ["champ"] enlève un champ, "supprimer": true un élément')
# Actions sur l'historique : leurs options sont des numéros de version.
VERSIONS = ("versions", "comparer", "restaurer", "migration", "evolution")
# Actions qui avancent d'après les validations, ou les montrent : aucune ne part d'une validation fausse.
VERIFIEES = ("statut", "controler", "generer", "migration", "enregistrer", "dossier", "questionnaire", "accepter", "presenter", "valider", "schema", "livrer", "verifier", "essayer",
             "evolution", "livrer-evolution")
ACTIONS = ("preparer", "inventaire", "convertir", "reprendre-base", "diagramme", "methode", "type-base", "format", "resume", "a-relire","importer-reponses", "adopter",
           "verifier-modification", *dict.fromkeys(VERIFIEES + VERSIONS))


def _etape(etape: str, type_: str, nom: str | None, message: str, problemes: list[str] | None = None, **plus) -> dict:
    """`type` : skill (prendre cette casquette), script (lancer cette commande), utilisateur, agent ou fin."""
    return {"etape": etape, "type": type_, "nom": nom, "message": message, **({"problemes": problemes} if problemes else {}), **plus}


# --- où en est le projet ------------------------------------------------------------------------------------
def statut(projet: Path) -> dict:
    """Première étape non terminée. Une correction ne fait jamais refaire ce qui est déjà juste."""
    ici = f"{COMMANDE} preparer {projet.name}"
    if charger(projet, "cadrage") is None:
        return _etape("preparer", "skill", "analyste", "Projet à préparer : deux écrans de questions, tout au début", **preparation.a_demander(projet))
    if pb := controles.cadrage(projet):
        return _etape("preparer", "script", None, ici, pb)
    sources = charger(projet, "cadrage")["sources"]
    if conversion.reste_a_convertir(projet, sources):
        return _etape("preparer", "script", None, ici)
    if pb := conversion.refus(projet):
        return _etape("preparer", "utilisateur", None, f"Documents illisibles : l'utilisateur les remplace ou les retire de entrees/, puis {ici}", pb)
    ancien = parcours(projet) == 1
    if ancien and (pb := legacy.reste(projet, sources) or legacy.refus(projet)):
        return _etape("preparer", "script", None, f"{COMMANDE} reprendre-base {projet.name}", pb)
    if pb := controles.extraction(projet):
        if not ancien and charger(projet, "mcd") is not None:
            pb = list(dict.fromkeys(pb + _sans_casser(_modele, projet, ancien)))      # tout dire en une fois : chaque aller-retour coûte
        return _etape("brouillon", "skill", "analyste", "Dictionnaire, dépendances et règles à écrire ou à corriger", pb)
    if pb := _modele(projet, ancien):
        return _etape("brouillon", "skill", "modelisateur", f"{notation.MOTS[methode(projet)]['modele']} à écrire ou à corriger", pb)
    if e := _relire(projet):        # avant les questions : ce que le relecteur trouve peut en devenir une
        return e
    if e := hypotheses.etape(projet):
        return _etape("decider", "skill", "controleur", "Questions à poser" if "a_poser" in e else "Tableau d'hypothèses à montrer", **e)
    if ancien:
        return _suite_ancienne(projet)
    if a_approuver(projet):
        return _presenter(projet)
    if reste := remise.livrer_seul(projet):
        return _etape("convertir", "skill", "dba", f"Script à terminer depuis le schéma validé : {', '.join(map(bases.nom, reste))}",
                      bases=[{"base": b, **remise.part_agent(projet, b), "ecrire": f"projets/{projet.name}/scripts/{bases.fichier(b)}.{'sql' if bases.est_sql(b) else 'js'}, ou l'extension de cette base",
                              "puis": f"{COMMANDE} livrer {projet.name} {b}"} for b in reste], schema=f"{COMMANDE} schema {projet.name}")
    f = remise.rapport(projet)
    return _etape("fin", "fin", None, f"Terminé. {remise.bilan(projet)}", **({"essayer": f"{COMMANDE} essayer {projet.name}"} if remise.a_essayer(projet) else {}),
                  **({"ne_pas_lancer": x} if (x := {b: v["raisons"] for b, v in remise.verifier(projet).items() if not v["pret"]}) else {}),
                  **({"a_signaler": {"dire": "le modèle validé reste valable, mais ces points méritent une relecture ; rien ne change sans une demande de l'utilisateur", "points": x[:10],
                                     **({"autres": len(x) - 10} if len(x) > 10 else {})}} if (x := _rappels(projet)) else {}),
                  rapport=f.relative_to(projet.parents[1]).as_posix())


def _modele(projet: Path, ancien: bool) -> list[str]:
    """Tout ce qui empêche de présenter le modèle, en une fois quand c'est possible."""
    if charger(projet, "mcd") is None:
        return ["mcd.json : à écrire"]
    if not ancien and neutre.schema(projet) and not a_approuver(projet):
        return []       # tout est validé et rien n'a changé : une mise à jour de l'outil ne défait pas une validation
    pb = controles.mcd(projet)
    if pb and (ancien or controles.schema("mcd", charger(projet, "mcd"))):
        return pb
    if pb:
        return pb + _sans_casser(_alertes, projet)
    return _alertes(projet) + ([] if ancien else neutre.calculer(projet))


def _alertes(projet: Path) -> list[str]:
    m, d, q = (charger(projet, n) for n in ("mcd", "dictionnaire", "questions"))
    return (coherence.contradictions(m, d, charger(projet, "exemples") or neutre.EXEMPLES) + alertes.a_confirmer(m, d, q["questions"])
            + hypotheses.non_reportees(projet) + suppositions.controler(projet) + sens.controler(projet)
            + (dependances.orphelines(d, m) + legacy.tables_oubliees(projet) if parcours(projet) == 2 else []))


def _rappels(projet: Path) -> list[str]:
    """Ce que l'outil d'aujourd'hui dirait d'un modèle validé hier. La validation tient : l'utilisateur est prévenu, et décide."""
    return _sans_casser(controles.mcd, projet) + _sans_casser(_alertes, projet) + _sans_casser(neutre.non_tenues, projet)


def _sans_casser(controle, *args) -> list[str]:
    """Contrôle lancé en avance, sur un modèle encore fautif : s'il ne peut pas conclure, il sera refait après la correction."""
    try:
        return controle(*args)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, StopIteration, ErreurProjet):
        return []


def _relire(projet: Path) -> dict | None:
    """Un agent neuf juge le sens du modèle, puis chacune de ses remarques reçoit une suite."""
    if not a_approuver(projet):
        return None
    if relecture.due(projet):
        return _etape("relire", "agent", "general-purpose", f"Confie à un agent neuf, sans rien lui raconter : « lis .sddm/skills/controleur/relecture.md et applique-le au projet "
                      f"{projet.name} ». Sans agent disponible, fais-le toi-même, les documents d'abord. Une seule fois")
    if not relecture.rendue(projet):
        return None
    if pb := relecture.defauts(projet):
        return _etape("relire", "agent", "general-purpose", "Le fichier du relecteur est mal formé : fais-le corriger par le même agent", pb)
    if x := relecture.a_traiter(projet):
        return _etape("relire", "skill", "controleur", "Vérifie chaque remarque dans le document, puis écris un seul lot : les corrections, et `relecture` : [{id, suite, raison}]. "
                      "`corrigee` si elle est juste, `question` si l'utilisateur doit trancher, `ecartee` avec sa raison si elle est fausse", remarques=x)
    return None


def _presenter(projet: Path) -> dict:
    """Une seule étape de validation : les dessins, ce qui a changé, les avertissements, la question et son repère."""
    r = validation.presenter(projet)
    fichiers, notions = {}, dessiner(projet, methode(projet))["fichier"]
    mpd, dico = neutre.schema(projet) if parcours(projet) == 2 else None, charger(projet, "dictionnaire")
    if not mpd or mpd["type"] == "relationnel":
        fichiers["modele"] = notions
    if mpd and mpd["type"] == "relationnel":
        f = projet / "sortie" / "mpd.svg"
        f.write_text(dessin.physique(projet.name, mpd, charger(projet, "decisions"), {"moteur": "autre", "verdict": "neutre"}, r["repere"]), encoding="utf-8", newline="\n")
        fichiers["schema"] = f"projets/{projet.name}/sortie/mpd.svg"
        if mpd["hors_base"]:        # dit avant l'accord, et pas seulement dans le rapport de fin
            r["laisse_a_l_application"] = mpd["hors_base"]
    if mpd and mpd["type"] != "relationnel":        # l'utilisateur valide aussi la forme des documents, et ce que la base ne tiendra pas
        ex, ici = charger(projet, "exemples") or neutre.EXEMPLES, f"projets/{projet.name}/sortie"
        for nom, contenu in (("documents.svg", fiche_documents.dessiner(projet.name, mpd, ex, r["repere"])),
                             ("documents.md", fiche_documents.fiche(projet.name, mpd, ex, Path(notions).name))):
            (projet / "sortie" / nom).write_text(contenu, encoding="utf-8", newline="\n")
        # Le dessin des documents d'abord : c'est la forme de la base. Celui des notions ne sert qu'à s'accorder sur les mots.
        fichiers |= {"modele_de_documents": f"{ici}/documents.svg", "fiche_du_developpeur": f"{ici}/documents.md", "annexe_notions_du_metier": notions}
        r["lectures"] = fiche_documents.lectures(mpd, ex)
        if copies := [f"{x['nom']}.{c} : copie de {y['copie']['collection']}.{y['copie']['champ']}" for x in mpd["collections"]
                      for c, y in documents.parcourir(x["champs"]) if y["nature"] == "copie"]:
            r["copies"] = copies
        r["collections"] = [x["nom"] + (f" (contient {', '.join(dedans)})" if (dedans := [c for c, y in documents.parcourir(x["champs"]) if y["nature"] == "objets"]) else "")
                            for x in mpd["collections"]]
        r["laisse_a_l_application"] = f"{len(mpd['hors_base'])} points, partie 5 de documents.md : cite ceux qui comptent pour le métier"
    if dico.get("dependances"):
        (projet / "sortie" / "dependances.md").write_text(dependances.matrice(dico), encoding="utf-8", newline="\n")
        fichiers["dependances"] = f"projets/{projet.name}/sortie/dependances.md"
    a_voir = lectures.avertissements(projet) + controles.avertissements(projet)
    a_voir += [f"{x['fichier']}, ligne {x['ligne']} : passage qui semble s'adresser à une IA, non suivi : « {x['extrait']} »"
               for x in securite.consignes(projet, charger(projet, "cadrage")["sources"])[:10]]
    a_voir += suppositions.rien_releve(projet) + sens.choix_discrets(projet) + relecture.ecartees(projet)
    a_voir += hypotheses.alertes_ecartees((charger(projet, "questions") or {"questions": []})["questions"])
    if mpd:
        a_voir += mpd["avertissements"]
    return _etape("valider", "utilisateur", "controleur", "Montre les dessins et un résumé court, puis pose la question avec AskUserQuestion, texte et repère compris",
                  montrer=fichiers, **({"avertissements": a_voir} if a_voir else {}), **r)


def _suite_ancienne(projet: Path) -> dict:
    """Projet d'avant le parcours unique : ses décisions, son script généré par le moteur, puis la même validation dans le chat."""
    if pb := controles.decisions(projet):
        if "mpd" in a_approuver(projet) or not a_approuver(projet):
            return _etape("decider", "skill", "dba", "Décisions techniques à enregistrer", pb, **({"propositions": x} if (x := propositions(projet)) else {}))
        return _presenter(projet)
    nosql = charger(projet, "cadrage")["type_base"] == "nosql"
    if nosql and famille(projet) not in DOCUMENTS:
        return _presenter(projet) if a_approuver(projet) else _etape("fin", "fin", None, "Modèle validé. Aucun script n'existe pour cette famille de base.")
    if [x for x in a_approuver(projet) if x != "mpd"]:
        return _presenter(projet)
    r = generation.resultat(projet)
    if r is None:
        dit = generation.pourquoi_regenerer(projet)
        return _etape("convertir", "script", None, f"{COMMANDE} generer {projet.name}", [dit] if dit else None)
    if r["verdict"] == "echec":
        return _etape("fin", "fin", None, "Script généré mais EN ÉCHEC : ne pas l'utiliser.", r["problemes"])
    if a_approuver(projet):
        return _presenter(projet)
    essai = "essayé sur une base jetable" if r["verdict"] == "teste" else f"non exécuté : {r.get('raison')}"
    return _etape("fin", "fin", None, f"Terminé : schéma physique validé, script {essai}.")


def rendre_statut(projet: Path, bilan: dict | None = None) -> dict:
    """Le statut, avec ce qu'il faut dire à cette étape et rien de plus."""
    r = {**({"enregistre": bilan} if bilan is not None else {}), **statut(projet), "methode": methode(projet)}
    if r["type"] != "fin":
        r |= modification.pour_statut(projet)
    if r["etape"] in ("valider", "fin"):
        if dits := authenticite.verifier(projet)[1]:
            r["validations"] = dits
        r |= dossier.livrer(projet, r)
    return r


# --- actions --------------------------------------------------------------------------------------------------
def propositions(projet: Path) -> dict | None:
    """Plan des documents conseillé. None pour une base relationnelle."""
    if famille(projet) not in DOCUMENTS:
        return None
    d = charger(projet, "decisions")
    return documents.propositions(*(charger(projet, n) for n in ("dictionnaire", "regles", "mcd", "exemples")), ecrans.tous(projet),
                                  None if d is None or controles.schema("decisions", d) else d, famille(projet))


def dessiner(projet: Path, choix: str) -> dict:
    mcd, dico = charger(projet, "mcd"), charger(projet, "dictionnaire")
    if mcd is None or dico is None:
        raise ErreurProjet("le modèle n'est pas encore construit")
    if pb := controles.mcd(projet):
        raise ErreurProjet(f"modèle à corriger avant de le dessiner : {pb[0]}")
    f = projet / "sortie" / f"mcd.{choix}.svg"
    f.parent.mkdir(exist_ok=True)
    f.write_text(dessin.conceptuel(projet.name, mcd, dico, choix), encoding="utf-8", newline="\n")
    return {"methode": choix, "fichier": f.relative_to(projet.parents[1]).as_posix(), "lecture": notation.lecture(mcd)}


def changer_methode(projet: Path, choix: str | None) -> dict:
    c = charger(projet, "cadrage")
    if choix is None or c is None:
        raise ErreurProjet("précise merise ou uml" if c else "projet à préparer d'abord")
    versions.deposer(projet / "modele" / "cadrage.json", {**c, "methode": choix})
    return {"methode": choix, "modele": "inchangé"}


def changer_type(projet: Path, type_: str | None, choix: str | None) -> dict:
    """Projets d'avant le parcours unique. Le dictionnaire et le modèle restent validés ; les décisions techniques changent de monde."""
    c = charger(projet, "cadrage")
    if c is None:
        raise ErreurProjet("projet à préparer d'abord")
    if parcours(projet) == 2:
        raise ErreurProjet(f"les bases de ce projet se changent par : {COMMANDE} preparer {projet.name} --bases sqlserver,mongodb")
    if type_ not in ("relationnelle", "nosql") or (type_ == "relationnelle") != (choix is None) or choix and choix not in dialectes.FAMILLES:
        raise ErreurProjet(f"précise « relationnelle », ou « nosql » suivi de la famille : {', '.join(dialectes.FAMILLES)}")
    # Les autres familles NoSQL n'ont pas de génération : rien n'y sera supprimé.
    perdus = _bientot_perdus(projet, choix in DOCUMENTS) if (type_, choix) != (c["type_base"], c.get("famille")) and choix in (None, *DOCUMENTS) else {}
    neuf = {k: v for k, v in c.items() if k != "famille"} | {"type_base": type_} | ({"famille": choix} if choix else {})
    versions.deposer(projet / "modele" / "cadrage.json", neuf)
    return {"type_base": type_, "famille": choix, "modele": "inchangé",
            "a_revoir": "les décisions techniques : relance « statut », il dit ce qui manque",
            **({"a_completer": "le modèle n'a aucune lecture. En NoSQL, ce sont elles qui décident de la forme des documents : il faudra les écrire, "
                               "puis revalider le modèle"} if choix in DOCUMENTS and not (charger(projet, "exemples") or {}).get("lectures") else {}), **perdus}


def _bientot_perdus(projet: Path, documents_: bool) -> dict:
    """Fichiers de l'ancien choix, que la prochaine génération effacera ou réécrira : à dire avant."""
    relationnel, plan = (projet / "modele" / f"mpd-{x}.json" for x in ("relationnel", "documents"))
    supprimes = [relationnel if documents_ else plan, *generation_documents.anciens(projet)]
    if documents_:
        supprimes += sorted(f for motif in generation_documents.RELATIONNEL for f in (projet / "sortie").glob(motif))
    remplaces = [plan if documents_ else relationnel, projet / "sortie" / "rapport.md", projet / "sortie" / "resultat.json"]
    dits = {k: [f.relative_to(projet).as_posix() for f in l if f.is_file()] for k, l in (("seront_supprimes", supprimes), ("seront_remplaces", remplaces))}
    if not any(dits.values()):
        return {}
    return {**{k: l for k, l in dits.items() if l}, "attention": "la prochaine génération supprime ou remplace ces fichiers ; à copier ailleurs pour les garder" + (
        ". Ce schéma n'a pas été validé : aucune version ne le garde" if (relationnel.is_file() or plan.is_file()) and "mpd" in a_approuver(projet) else "")}


def numero(texte: str | None) -> int:
    if not re.fullmatch(r"[0-9]+", texte or ""):
        raise ErreurProjet("précise un numéro : celui d'une version, donné par l'action « versions », ou une page du résumé")
    return int(texte)


def _repere(texte: str | None) -> str:
    if not re.fullmatch(r"[0-9a-f]{8}", texte or ""):
        raise ErreurProjet("donne le repère de huit caractères rendu avec la question")
    return texte


def _schema_valide(projet: Path) -> dict:
    if parcours(projet) == 1:
        raise ErreurProjet(f"projet d'avant le parcours unique : {COMMANDE} generer {projet.name}")
    if a_approuver(projet) or (mpd := neutre.schema(projet)) is None:
        raise ErreurProjet("le modèle se valide avant d'écrire un script")
    return mpd


def _livrer_evolution(projet: Path, a: argparse.Namespace) -> dict:
    """Le repère d'abord, puis la version ; sans alerte à accepter, il n'y a pas de repère."""
    options = [x for x in (a.option, a.option2) if x]
    repere = options.pop(0) if options and re.fullmatch(r"[0-9a-f]{8}", options[0]) else None
    return evolution.livrer(projet, repere, numero(options[0]) if options else None)


def agir(projet: Path, a: argparse.Namespace) -> dict | str:
    """Une action sur un projet qui existe. Un texte est rendu tel quel."""
    match a.action:
        case "statut":
            return rendre_statut(projet)
        case "controler":
            e = statut(projet)
            return {"etape": e["etape"], "problemes": e.get("problemes", [])}
        case "enregistrer":
            r = rendre_statut(projet, lot.enregistrer(projet))
            return {**r, "corriger": CORRIGER} if r.get("problemes") else r
        case "accepter":
            return {**hypotheses.accepter(projet, validation.getpass.getuser(), _repere(a.option)), **rendre_statut(projet)}
        case "presenter":
            e = rendre_statut(projet)
            if e["etape"] != "valider":
                raise ErreurProjet(f"rien à valider maintenant, étape en cours : {e['message']}")
            return e
        case "valider":
            return {**validation.valider(projet, _repere(a.option)), "suite": rendre_statut(projet)}
        case "adopter":
            return validation.adopter(projet, _repere(a.option) if a.option else None)
        case "schema":
            return neutre.texte(_schema_valide(projet))
        case "livrer":
            _schema_valide(projet)
            r = remise.livrer(projet, a.option or "")
            return {**r, "suite": rendre_statut(projet)} if r["conforme"] else r
        case "verifier":
            _schema_valide(projet)
            return {"scripts": remise.verifier(projet)}
        case "essayer":
            if neutre.schema(projet) is None:
                raise ErreurProjet("le modèle n'est pas encore écrit : rien à essayer")
            if a.option and a.option not in charger(projet, "cadrage")["bases"]:
                raise ErreurProjet(f"{a.option} n'est pas une base choisie pour ce projet")
            return (remise.essayer_avant if a_approuver(projet) else remise.essayer)(projet, a.option)
        case "evolution":
            _schema_valide(projet)
            return evolution.preparer(projet, numero(a.option) if a.option else None)
        case "livrer-evolution":
            _schema_valide(projet)
            return _livrer_evolution(projet, a)
        case "resume":
            return resume.resume(projet, numero(a.option) if a.option else 1)
        case "a-relire":
            return relecture.a_fournir(projet)
        case "inventaire":
            return {"sources": [{"id": f"SRC-{i:03}", **f} for i, f in enumerate(controles.fichiers_entrees(projet), 1)]}
        case "convertir" | "reprendre-base":
            if charger(projet, "cadrage") is None or controles.cadrage(projet):
                raise ErreurProjet(f"projet à préparer d'abord : {COMMANDE} preparer {projet.name}")
            sources = charger(projet, "cadrage")["sources"]
            return conversion.convertir_projet(projet, sources) if a.action == "convertir" else legacy.reprendre(projet, sources)
        case "generer":
            if parcours(projet) == 2:
                raise ErreurProjet(f"dans ce parcours, le script s'écrit depuis le schéma : {COMMANDE} schema {projet.name}")
            e = statut(projet)
            if e["etape"] not in ("convertir", "valider", "fin") or controles.decisions(projet) or [x for x in a_approuver(projet) if x != "mpd"]:
                raise ErreurProjet(f"génération impossible, étape en cours : {e['message']}")
            migration.oublier(projet)
            return {**generation.generer(projet), **dossier.livrer(projet, statut(projet))}
        case "migration":
            if parcours(projet) == 2:
                return agir(projet, argparse.Namespace(**{**vars(a), "action": "evolution"}))
            return migration.migrer(projet, numero(a.option) if a.option else None)
        case "dossier":
            try:
                e = statut(projet)
            except ErreurProjet:
                e = None        # fichier illisible : le dossier dit lequel
            res = dossier.livrer(projet, e)
            if "dossier" not in res:
                raise ErreurProjet(res["avertissement"])
            return res
        case "questionnaire":
            return questionnaire.exporter(projet)
        case "importer-reponses":
            if re.fullmatch(r"[0-9a-f]{8}", a.option or ""):
                return {**questionnaire.importer(projet, a.option), "suite": rendre_statut(projet)}
            if not a.option:
                raise ErreurProjet("précise le fichier CSV rempli")
            return questionnaire.lire_reponses(projet, Path(a.option), a.auteur)
        case "diagramme":
            return dessiner(projet, a.option or methode(projet))
        case "versions":
            return {"versions": versions.lister(projet)}
        case "comparer":
            return {"differences": versions.comparer(projet, numero(a.option), numero(a.option2) if a.option2 else None)}
        case "restaurer":
            res = versions.restaurer(projet, numero(a.option))
            migration.oublier(projet)       # elle menait au schéma d'avant la restauration
            return res
        case "verifier-modification":
            return modification.verifier(projet)
        case "methode":
            return changer_methode(projet, a.option)
        case "type-base":
            return changer_type(projet, a.option, a.option2)
    raise ErreurProjet(f"action inconnue : {a.action}")


def projets() -> dict:
    base = RACINE / "projets"
    dossiers = sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
    reprises = [d.name for d in dossiers if (d / ".sys").is_dir()]
    return {"projets": [d.name for d in dossiers if d.name not in reprises], **({"bases_reprises": reprises} if reprises else {})}


def executer(a: argparse.Namespace) -> dict | str:
    if a.action == "format":
        return lot.format_court([x for x in (a.projet, a.option, a.option2) if x])
    if not a.projet:
        return projets()
    projet = dossier_projet(a.projet)
    if (projet / ".sys").is_dir():
        raise ErreurProjet(f"{a.projet} est une base reprise, pas un projet de modélisation : python .sddm/reverse/reverse_base.py avancer {a.projet}")
    if a.action == "preparer":
        if projet.is_dir() and (faux := authenticite.verifier(projet)[0]):
            raise ErreurProjet(" ; ".join(faux))
        r = preparation.preparer(projet, a.methode, a.bases, a.objectif, a.exigence, a.anonymise, a.essai, a.cle)
        return {**r, "suite": rendre_statut(projet)}
    if not projet.is_dir():
        if a.action != "statut":
            raise ErreurProjet(f"projet inconnu : {a.projet}")
        preparation.creer(projet)
    if a.action in VERIFIEES and (faux := authenticite.verifier(projet)[0]):
        raise ErreurProjet(" ; ".join(faux))
    return agir(projet, a)


def main(argv: list[str] | None = None) -> int:
    console_utf8()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"SDD-DB {VERSION}")
    p.add_argument("action", choices=ACTIONS)
    p.add_argument("projet", nargs="?")
    p.add_argument("option", nargs="?", metavar="merise|uml|fichier|version|base|repère")
    p.add_argument("option2", nargs="?", metavar="version|famille")
    p.add_argument("--methode", choices=notation.METHODES)
    p.add_argument("--bases")
    p.add_argument("--objectif")
    p.add_argument("--exigence", choices=("rapide", "normale", "forte"), help="rapide : sans relecture du modèle par un agent neuf")
    p.add_argument("--cle", choices=("numero", "uuid", "mixte"), help="clé primaire des tables : numéro automatique, UUID, ou les deux")
    p.add_argument("--essai", choices=("non", "oui"), help="oui : l'utilisateur veut que l'outil joue les scripts sur une base temporaire")
    p.add_argument("--anonymise", action="store_true", help="l'utilisateur confirme qu'aucun document ne contient de donnée réelle de client")
    p.add_argument("--auteur")
    a = p.parse_args(argv)
    if a.action in ("diagramme", "methode") and a.option not in (None, *notation.METHODES):
        p.error(f"valeur inconnue : {a.option} (merise ou uml)")
    try:
        res = executer(a)
    except ErreurProjet as exc:
        print(json.dumps({"erreur": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except ModuleNotFoundError as exc:
        paquet = {"docx": "python-docx"}.get(exc.name, exc.name)
        print(json.dumps({"erreur": f"il manque le paquet Python « {paquet} » pour lire ces documents ; propose à l'utilisateur de l'installer, et fais-le "
                                    f"s'il accepte : {Path(sys.executable).as_posix()} -m pip install {paquet}"}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(res if isinstance(res, str) else json.dumps(res, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
