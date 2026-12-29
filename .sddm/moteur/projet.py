"""Pilote d'un projet, sans IA ; sortie JSON.

    projet.py creer | inventaire | statut | controler | generer <projet>
    projet.py convertir <projet>                 documents déposés -> Markdown, dans markdown/
    projet.py reprendre-base <projet>            script SQL de entrees/bases-legacy -> brouillon/, sur une base jetable
    projet.py enregistrer <projet>               reporte modele/lot.json dans les fichiers du modèle, tout ou rien, puis rend le statut
    projet.py reprise <projet> [page]            le projet en court, pour une session neuve
    projet.py format <fichier>                   format court d'un fichier du modèle (questions, dictionnaire, mcd…)
    projet.py sceller <projet>                   enregistre la relecture qui vient d'être faite
    projet.py dossier <projet>                   écrit sortie/dossier.md, à toute étape
    projet.py questionnaire <projet>             écrit sortie/questionnaire.md et .csv, à faire remplir, et présente le tableau d'hypothèses
    projet.py importer-reponses <projet> <fichier.csv> --auteur "Prénom Nom"    par l'UTILISATEUR, dans son terminal
    projet.py diagramme <projet> [merise|uml]    dessine le modèle en SVG
    projet.py methode <projet> merise|uml        change la notation du projet, sans toucher au modèle
    projet.py type-base <projet> relationnelle | nosql document|cle_valeur|recherche|autre
                                                 change le type de base, sans toucher au modèle ; les décisions techniques se revoient
    projet.py versions <projet>                  liste les validations, de la première à la dernière
    projet.py comparer <projet> <n> [m]          ce qui change de la version n à la version m, ou à l'état actuel
    projet.py restaurer <projet> <n>             remet le modèle comme à la version n, à revalider par l'utilisateur
    projet.py migration <projet> [n]             script d'évolution, du schéma physique validé avant (ou de la version n) à l'actuel ;
                                                 signale ACCORD, REMPLIR, CONTROLE, et VERROU : ce qu'il bloque sur une base en service
    projet.py verifier-modification <projet>     compare ce qui a changé à modele/modification.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from moteur import (alertes, authenticite, coherence, controles, conversion, dessin, dialectes, documents, dossier, dossier_documents, droits, ecrans, generation, generation_documents, hypotheses, lectures, legacy, lot,  # noqa: E402
                    migration, mld, modification, notation, phrases, preuves, questionnaire, relectures, reprise, versions)
from moteur.commun import (DOCUMENTS, DOSSIERS, RACINE, ErreurProjet, a_approuver, charger,  # noqa: E402
                           console_utf8, dossier_projet, famille, methode)


# Étapes couvertes par /analyser ; les suivantes le sont par /generer.
ANALYSE = ("cadrer", "convertir", "reprendre-base", "extraire", "relire", "reprendre-source", "questionner-metier", "relire-reponses", "valider-dictionnaire")


# Étapes qui passent avant le modèle, une fois l'extraction lisible : « controler » montre quand même l'état du modèle.
AVANT_MODELE = ("relire", "retablir-relecture", "enregistrer-relecture", "reprendre-source", "questionner-metier", "relire-reponses", "valider-dictionnaire",
                "retablir-phrases", "ecrire-phrases")


def _etape(etape: str, type_: str, nom: str | None, message: str, problemes: list[str] | None = None) -> dict:
    return {"etape": etape, "type": type_, "nom": nom, "message": message, "problemes": problemes or []}


# Actions sur l'historique : leurs options sont des numéros de version.
VERSIONS = ("versions", "comparer", "restaurer", "migration")

# Actions qui avancent d'après les validations, ou les montrent : aucune ne part d'une validation fausse. Les autres restent
# permises, « versions » et « comparer » surtout : l'utilisateur relit avec elles ce qu'il va adopter.
VERIFIEES = ("statut", "controler", "generer", "migration", "enregistrer", "sceller", "dossier", "questionnaire")

# Étape de relecture -> phase que « sceller » enregistre.
A_SCELLER = {"relire": "extraction", "reprendre-source": "extraction", "relire-reponses": "reponses", "relire-modele": "modele",
             "ecrire-phrases": "phrases"}


def _relire(projet: Path, etape: str, quoi: str, problemes: list[str] | None = None) -> dict:
    return _etape(etape, "agent", "relecteur", f"Relecture isolée {quoi}, phase « {A_SCELLER[etape]} ». Quand l'agent a fini : "
                  f"python .sddm/moteur/projet.py sceller {projet.name}. Ce qui est à relire reste affiché tant que « sceller » "
                  "n'est pas lancé, même si la relecture est faite.", problemes)


def statut(projet: Path) -> dict:
    """Première étape non terminée, dans l'ordre du parcours."""
    if charger(projet, "cadrage") is None:
        return _etape("cadrer", "skill", "cadrer", "Cadrage à faire")
    if pb := controles.cadrage(projet):
        return _etape("cadrer", "skill", "cadrer", "Cadrage à corriger", pb)
    sources = charger(projet, "cadrage")["sources"]
    if pb := conversion.reste_a_convertir(projet, sources):
        return _etape("convertir", "script", None, f"python .sddm/moteur/projet.py convertir {projet.name}", pb)
    if pb := conversion.refus(projet):
        return _etape("cadrer", "skill", "cadrer", "Documents impossibles à lire, à remplacer par l'utilisateur", pb)
    if pb := legacy.reste(projet, sources):
        return _etape("reprendre-base", "script", None, f"python .sddm/moteur/projet.py reprendre-base {projet.name}", pb)
    if pb := legacy.refus(projet):
        return _etape("cadrer", "skill", "cadrer", "Base existante impossible à reprendre : l'utilisateur corrige, puis "
                      f"python .sddm/moteur/projet.py reprendre-base {projet.name}", pb)
    if pb := controles.extraction(projet):
        return _etape("extraire", "skill", "extraire", "Extraction à faire ou à corriger", pb)
    relecture = charger(projet, "relecture")
    # Seul l'agent principal écrit dans ce fichier, pour les suites : le relecteur n'y peut rien.
    if relecture is not None and (pb := controles.schema("relecture", relecture)):
        return _etape("retablir-relecture", "skill", "questionner", "modele/relecture.json est mal écrit, souvent dans une `suite` : corrige-le "
                      "toi-même, sans relancer le relecteur ni toucher au reste des remarques", pb)
    if pb := relectures.alterees(projet):
        return _etape("retablir-relecture", "skill", "questionner", "Une remarque du relecteur a disparu ou changé", pb)
    if ajout := relectures.en_attente(projet):
        phase, pb = ajout
        if pb:
            return _etape("enregistrer-relecture", "agent", "relecteur", f"Relecture à compléter, phase « {phase or 'à préciser'} » : le relecteur garde "
                          "ce qu'il a écrit dans modele/relecture-ajout.json et le complète. Quand il a fini : "
                          f"python .sddm/moteur/projet.py sceller {projet.name}", [pb])
        return _etape("enregistrer-relecture", "script", None, f"python .sddm/moteur/projet.py sceller {projet.name}",
                      [f"relecture faite, phase « {phase} », pas encore enregistrée : ses remarques sont dans modele/relecture-ajout.json"])
    if relecture is None or not relectures.faite(projet, "extraction"):
        return _relire(projet, "relire", "de l'extraction")
    # Une remarque s'enregistre avant de se traiter : ensuite, elle ne peut plus disparaître.
    if x := relectures.non_scellees(projet):
        etape = next(e for e, phase in A_SCELLER.items() if phase == x[0].get("phase", "extraction"))
        return _relire(projet, etape, "à enregistrer", [f"{r['id']} : remarque à enregistrer par « sceller »" for r in x])
    if pb := relectures.sources_changees(projet):
        return _etape("reprendre-source", "skill", "extraire", "Des documents ont changé : reprendre ce qui en dépend, "
                      f"relire, puis python .sddm/moteur/projet.py sceller {projet.name}", pb)
    if pb := controles.questionnaire(projet, "metier"):
        return _etape("questionner-metier", "skill", "questionner", "Questions métier à poser", pb)
    attente = [x for x in a_approuver(projet) if x != "mpd"]
    mots = notation.MOTS[methode(projet)]
    commande = f"python .sddm/moteur/approuver.py {projet.name}"
    if "dictionnaire" in attente and (not relectures.faite(projet, "reponses") or relectures.changes(projet, "reponses")):
        return _relire(projet, "relire-reponses", "des réponses", relectures.a_relire(projet, "reponses"))
    # Mode rapide : une seule validation, avec le MCD.
    if "dictionnaire" in attente and charger(projet, "cadrage")["mode"] == "complet":
        return _etape("valider-dictionnaire", "utilisateur", None,
                      f"Validation du dictionnaire et des règles, dans votre terminal : {commande}")
    if pb := phrases.alterees(projet):
        return _etape("retablir-phrases", "skill", "proposer-mcd", "Une phrase du testeur a disparu ou changé", pb)
    if pb := phrases.a_ecrire(projet):
        return _etape("ecrire-phrases", "agent", "testeur", "Phrases de cas, écrites sans voir le modèle, phase « phrases ». Quand l'agent a "
                      f"fini : python .sddm/moteur/projet.py sceller {projet.name}", pb)
    if charger(projet, "mcd") is None:
        return _etape("proposer-mcd", "skill", "proposer-mcd", f"{mots['modele']} à construire")
    if pb := controles.mcd(projet):
        return _etape("proposer-mcd", "skill", "proposer-mcd", f"{mots['modele']} à corriger", pb)
    if pb := coherence.contradictions(charger(projet, "mcd"), charger(projet, "dictionnaire"), charger(projet, "exemples")):
        return _etape("trancher-contradiction", "skill", "questionner",
                      "BLOQUÉ : le modèle se contredit, l'utilisateur doit trancher", pb)
    if pb := alertes.a_confirmer(charger(projet, "mcd"), charger(projet, "dictionnaire"), charger(projet, "questions")["questions"]):
        return _etape("confirmer-modele", "skill", "questionner", "Choix de modélisation à confirmer par l'utilisateur", pb)
    if pb := coherence.relecture_traitee(projet, ("modele",)):
        return _etape("suivre-relecture", "skill", "questionner", "Remarques du relecteur sur le modèle à traiter", pb)
    if attente and (not relectures.faite(projet, "modele") or relectures.changes(projet, "modele")):
        return _relire(projet, "relire-modele", "du modèle", relectures.a_relire(projet, "modele"))
    if attente:
        return _etape("valider-mcd", "utilisateur", None, f"Validation {mots['du']}, dans votre terminal : {commande}")
    if pb := controles.questionnaire(projet, "technique"):
        return _etape("questionner-technique", "skill", "questionner", "Questions techniques à poser", pb)
    if pb := controles.decisions(projet):
        return _etape("questionner-technique", "skill", "questionner", "Décisions techniques à enregistrer", pb)
    if pb := controles.questions_en_attente(projet):
        return _etape("questionner-reste", "skill", "questionner", "Dernières questions à poser avant la génération", pb)
    nosql = charger(projet, "cadrage")["type_base"] == "nosql"
    if nosql and famille(projet) not in DOCUMENTS:
        return _etape("fin", "fin", None, "Étude terminée. Génération NoSQL non disponible " + (
            f"pour la famille « {famille(projet)} »." if famille(projet) else "tant que la famille n'est pas précisée : "
            f"python .sddm/moteur/projet.py type-base {projet.name} nosql document"))
    r = generation.resultat(projet)
    if r is None:
        dit = generation.pourquoi_regenerer(projet)
        return _etape("generer", "script", None, f"python .sddm/moteur/projet.py generer {projet.name}", [dit] if dit else None)
    if r["verdict"] == "echec":
        return _etape("fin", "fin", None, f"{'Plan des documents' if nosql else 'Script'} généré mais EN ÉCHEC : ne pas l'utiliser.", r["problemes"])
    essai = "testé sur une base jetable" if r["verdict"] == "teste" else f"NON TESTÉ : {r['raison']}"
    if nosql:
        essai = dossier_documents.essai(r)
        reste = f"{r['a_programmer']} point(s) à programmer dans l'application"
        if "mpd" not in a_approuver(projet):
            return _etape("fin", "fin", None, f"Terminé : plan des documents validé, {essai} ; {reste}.")
        dessin_ = f" Dessin à ouvrir : projets/{projet.name}/sortie/mpd.svg." if (projet / "sortie" / "mpd.svg").is_file() else ""
        return _etape("valider-mpd", "utilisateur", None, f"Validation du plan des documents ({essai} ; {reste}).{dessin_} À lire : "
                      f"projets/{projet.name}/sortie/rapport.md. Puis, dans votre terminal : {commande}")
    reserve = preuves.reserve(r)
    if reserve:
        essai += f", avec une réserve : {reserve}"
    # Pas un problème qui bloque : ce que le test ne prouve pas, à dire à l'utilisateur.
    seuls = {"sans_preuve": r["cas_generes"]["sans_autre_preuve"]} if reserve and r["cas_generes"].get("sans_autre_preuve") else {}
    if r["verdict"] == "teste" and (reste := droits.reserve(r.get("droits"))):
        essai += f" ; {reste}"
        seuls = {**seuls, "droits_non_prouves": r["droits"]["non_prouves"]}
    if "mpd" in a_approuver(projet):
        return _etape("valider-mpd", "utilisateur", None,
                      f"Validation visuelle du schéma physique (script {essai}). Dessin à ouvrir : "
                      f"projets/{projet.name}/sortie/mpd.svg. Puis, dans votre terminal : {commande}") | seuls
    return _etape("fin", "fin", None, f"Terminé : schéma physique validé, script {essai}.") | seuls


def avertissements(projet: Path) -> list[str]:
    """Ce que les décisions entraînent, dit avant la génération : cascade qui laisse un élément sans lien, longueur par défaut…"""
    try:
        if famille(projet) in DOCUMENTS:
            return documents.construire(*(charger(projet, n) for n in generation.ENTREES), famille(projet))["avertissements"]
        return mld.construire(*(charger(projet, n) for n in ("dictionnaire", "regles", "mcd", "decisions")))["avertissements"]
    except ValueError:
        return []       # la génération donnera la raison


def propositions(projet: Path) -> dict | None:
    """Plan des documents conseillé, à montrer avec les questions techniques. None pour une base relationnelle."""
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
        raise ErreurProjet("précise merise ou uml" if c else "cadrage à faire d'abord")
    (projet / "modele" / "cadrage.json").write_text(
        json.dumps({**c, "methode": choix}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"methode": choix, "modele": "inchangé"}


def changer_type(projet: Path, type_: str | None, choix: str | None) -> dict:
    """Le dictionnaire et le modèle restent validés ; les décisions techniques, elles, changent de monde."""
    c = charger(projet, "cadrage")
    if c is None:
        raise ErreurProjet("cadrage à faire d'abord")
    if type_ not in ("relationnelle", "nosql") or (type_ == "relationnelle") != (choix is None) or choix and choix not in dialectes.FAMILLES:
        raise ErreurProjet(f"précise « relationnelle », ou « nosql » suivi de la famille : {', '.join(dialectes.FAMILLES)}")
    # Les autres familles NoSQL n'ont pas de génération : rien n'y sera supprimé.
    perdus = _bientot_perdus(projet, choix in DOCUMENTS) if (type_, choix) != (c["type_base"], c.get("famille")) and choix in (None, *DOCUMENTS) else {}
    neuf = {k: v for k, v in c.items() if k != "famille"} | {"type_base": type_} | ({"famille": choix} if choix else {})
    (projet / "modele" / "cadrage.json").write_text(json.dumps(neuf, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"type_base": type_, "famille": choix, "modele": "inchangé",
            "a_revoir": "les questions et les décisions techniques : relance « statut », il dit ce qui manque",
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


def main(argv: list[str] | None = None) -> int:
    console_utf8()
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("creer", "inventaire", "statut", "controler", "generer", "convertir", "reprendre-base", "sceller", "dossier", "questionnaire",
                                      "importer-reponses", "diagramme", "methode", "type-base", "verifier-modification", "enregistrer", "reprise", "format", *VERSIONS))
    p.add_argument("projet", nargs="?")
    p.add_argument("option", nargs="?", metavar="merise|uml|fichier|version|type de base")
    p.add_argument("option2", nargs="?", metavar="version|famille")
    p.add_argument("--auteur")
    a = p.parse_args(argv)
    if a.action not in ("importer-reponses", "type-base", "reprise", *VERSIONS) and a.option not in (None, *notation.METHODES):
        p.error(f"valeur inconnue : {a.option} (merise ou uml)")
    try:
        if a.action == "format":
            print(lot.format_court(a.projet))
            return 0
        if not a.projet:
            base = RACINE / "projets"
            dossiers = sorted(d for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
            reprises = [d.name for d in dossiers if (d / ".sys").is_dir()]
            res = {"projets": [d.name for d in dossiers if d.name not in reprises], **({"bases_reprises": reprises} if reprises else {})}
        else:
            projet = dossier_projet(a.projet)
            if a.action == "creer":
                if (projet / ".sys").is_dir():
                    raise ErreurProjet(f"{a.projet} est déjà une base reprise : choisis un autre nom pour le projet de modélisation")
                for d in [f"entrees/{x}" for x in DOSSIERS] + ["modele", "sortie"]:
                    (projet / d).mkdir(parents=True, exist_ok=True)
                res = {"projet": a.projet, "dossier": projet.relative_to(RACINE).as_posix()}
            elif not projet.is_dir():
                raise ErreurProjet(f"projet inconnu : {a.projet}")
            elif (projet / ".sys").is_dir():
                raise ErreurProjet(f"{a.projet} est une base reprise, pas un projet de modélisation : python .sddm/reverse/reverse_base.py avancer {a.projet}")
            elif a.action in VERIFIEES and (faux := authenticite.verifier(projet)[0]):
                raise ErreurProjet(" ; ".join(faux))
            elif a.action == "reprise":
                print(reprise.resume(projet, numero(a.option) if a.option else 1))
                return 0
            elif a.action == "inventaire":
                res = {"sources": [{"id": f"SRC-{i:03}", **f}
                                   for i, f in enumerate(controles.fichiers_entrees(projet), 1)]}
            elif a.action == "generer":
                e = statut(projet)
                if e["etape"] not in ("generer", "valider-mpd", "fin") or charger(projet, "cadrage")["type_base"] == "nosql" and famille(projet) not in DOCUMENTS:
                    raise ErreurProjet(f"génération impossible, étape en cours : {e['message']}")
                migration.oublier(projet)
                res = generation.generer(projet)
                res |= dossier.livrer(projet, statut(projet))
            elif a.action == "convertir":
                # Jamais avant le cadrage : il confirme que les documents ne contiennent pas de vraies données.
                if charger(projet, "cadrage") is None or (pb := controles.cadrage(projet)):
                    raise ErreurProjet("conversion impossible avant un cadrage complet, anonymisation confirmée")
                res = conversion.convertir_projet(projet, charger(projet, "cadrage")["sources"])
            elif a.action == "reprendre-base":
                if charger(projet, "cadrage") is None or (pb := controles.cadrage(projet)):
                    raise ErreurProjet("reprise impossible avant un cadrage complet, anonymisation confirmée")
                res = legacy.reprendre(projet, charger(projet, "cadrage")["sources"])
            elif a.action == "sceller":
                e = statut(projet)
                if e["etape"] == "enregistrer-relecture":
                    phase, pb = relectures.en_attente(projet)
                    if pb:
                        raise ErreurProjet(pb)
                elif (phase := A_SCELLER.get(e["etape"])) is None:
                    raise ErreurProjet(f"aucune relecture à enregistrer, étape en cours : {e['message']}")
                res = relectures.enregistrer(projet, phase)
                if dit := reprise.pause(projet, statut(projet)["etape"]):
                    res["pause"] = dit
            elif a.action == "dossier":
                try:
                    e = statut(projet)
                except ErreurProjet:
                    e = None        # fichier illisible : le dossier dit lequel
                res = dossier.livrer(projet, e)
                if "dossier" not in res:
                    raise ErreurProjet(res["avertissement"])
            elif a.action == "questionnaire":
                res = questionnaire.exporter(projet)
            elif a.action == "importer-reponses":
                if not sys.stdin.isatty():
                    raise ErreurProjet("l'import des réponses se fait par une personne, dans un terminal interactif")
                if not a.option:
                    raise ErreurProjet("précise le fichier CSV rempli")
                res = questionnaire.importer_reponses(projet, Path(a.option), a.auteur)
            elif a.action == "diagramme":
                res = dessiner(projet, a.option or methode(projet))
            elif a.action == "versions":
                res = {"versions": versions.lister(projet)}
            elif a.action == "comparer":
                res = {"differences": versions.comparer(projet, numero(a.option), numero(a.option2) if a.option2 else None)}
            elif a.action == "restaurer":
                res = versions.restaurer(projet, numero(a.option))
                migration.oublier(projet)       # elle menait au schéma d'avant la restauration
            elif a.action == "migration":
                res = migration.migrer(projet, numero(a.option) if a.option else None)
            elif a.action == "verifier-modification":
                res = modification.verifier(projet)
            elif a.action == "methode":
                res = changer_methode(projet, a.option)
            elif a.action == "type-base":
                res = changer_type(projet, a.option, a.option2)
            else:
                bilan = lot.enregistrer(projet) if a.action == "enregistrer" else None
                if bilan is not None:
                    a.action = "statut"     # un seul appel : reporter, puis savoir quoi faire
                res = {**({"enregistre": bilan} if bilan is not None else {}), **statut(projet), "methode": methode(projet)}
                avant = res["etape"] in ("retablir-relecture", "enregistrer-relecture") and charger(projet, "mcd") is None
                res["phase"] = "analyse" if res["etape"] in ANALYSE or avant else "generation"
                if res["etape"] in ("questionner-reste", "generer") and (a_savoir := avertissements(projet)):
                    res["avertissements"] = a_savoir
                if a.action == "statut" and res["etape"] == "questionner-technique" and (conseils := propositions(projet)):
                    res["propositions"] = conseils
                if bref := a.action == "statut" and res["etape"] == "questionner-metier":
                    res |= controles.resume(projet)
                if bilan is not None and (dit := reprise.pause(projet, res["etape"])):
                    res["pause"] = dit
                    res.pop("prochain_lot", None)       # la session neuve le posera
                if not bref and (bloquent := controles.questions_bloquantes(projet)):
                    res["questions_bloquantes"] = bloquent
                if not bref and (attente := controles.questions_en_attente(projet)):
                    res["questions_en_attente"] = attente
                if a.action == "statut" and not bref and (sans := controles.sans_essai(projet)):
                    res["phrases_sans_essai"] = sans
                if res["type"] == "utilisateur" and (sans := hypotheses.ecartes(hypotheses.Contexte(projet))):
                    res["sujets_ecartes"] = sans
                if vieux := conversion.anciens(projet):
                    res["conversion_ancienne"] = (
                        f"{len(vieux)} document(s) convertis par une version précédente, qui taisait des pertes ({', '.join(vieux[:5])}"
                        f"{'…' if len(vieux) > 5 else ''}). L'étude reste valable. Pour en profiter : python .sddm/moteur/projet.py "
                        f"convertir {projet.name}, puis relire les Markdown listés dans `a_relire`.")
                if res["type"] == "utilisateur" and (i := coherence.impact(projet)):
                    res["impact"] = i
                if res["type"] != "fin":
                    res |= modification.pour_statut(projet)
                if a.action == "statut" and res["type"] in ("utilisateur", "fin") and (dits := authenticite.verifier(projet)[1]):
                    res["validations"] = dits
                if a.action == "statut" and res["type"] in ("utilisateur", "fin"):
                    res |= dossier.livrer(projet, res)
                if a.action == "controler":
                    res = {"etape": res["etape"], "problemes": res["problemes"]}
                    if res["etape"] in AVANT_MODELE and charger(projet, "mcd") is not None:
                        res["problemes_du_modele"] = controles.mcd(projet) or coherence.contradictions(
                            *(charger(projet, n) for n in ("mcd", "dictionnaire", "exemples")))
                    if a_voir := lectures.avertissements(projet) + controles.avertissements(projet):
                        res["avertissements"] = a_voir
    except ErreurProjet as exc:
        print(json.dumps({"erreur": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
