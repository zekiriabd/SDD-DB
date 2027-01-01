"""Questionnaire à remplir hors de l'agent : export lisible et CSV, puis import. Sans IA.

L'import montre d'abord ce qu'il enregistrerait, avec un repère, et n'écrit qu'après le « Oui » de l'utilisateur. Il n'interprète rien d'autre que la lettre d'un choix proposé. À la moindre erreur, il n'écrit rien.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from pathlib import Path

from moteur import controles, dossier, hypotheses, validation, versions
from moteur.commun import ErreurProjet, charger, empreinte

DESTINATAIRES = {"metier": "Métier", "technique": "Technique", "dba": "DBA"}
PROPOSE = "Choix conseillé"
COLONNES = ("Identifiant", "Destinataire", "Concerne", "Question", "Pourquoi cette question", "Choix possibles",
            PROPOSE, "Bloquante", "État", "Réponse")
LUES = ("Identifiant", "Question", "Réponse")
EN_ATTENTE = ("ouverte", "differee", "hypothese")
FORMULE = ("=", "+", "-", "@")


def destinataire(q: dict) -> str:
    """Sans `destinataire`, une question va à ceux de sa série."""
    return q.get("destinataire") or q["serie"]


def _choix(q: dict) -> dict[str, str]:
    return dict(zip("ABCD", q.get("choix", [])))


def _est_autre(texte: str) -> bool:
    return texte.strip(" .…").casefold() == "autre"


def _plat(texte: str) -> str:
    return " ".join(texte.split())


def _etat(p: dossier.Projet, q: dict, attente: set[str]) -> str:
    etat = {"ouverte": lambda: "à répondre", "differee": lambda: f"attendue de {q['attend_de']}",
            "hypothese": lambda: ("proposée par l'outil, " if hypotheses.proposee(q) else "") + f"hypothèse à confirmer ou à corriger : {q['reponse']}"}[q["statut"]]()
    avant = [x for x in q.get("depend_de", []) if x in attente]
    return etat + (f" ; à répondre après {p.refs(avant)}" if avant else "")


def _questions(projet: Path) -> list[dict]:
    contenu = charger(projet, "questions")
    if contenu is None:
        raise ErreurProjet("aucun questionnaire : questions.json n'existe pas encore")
    if pb := controles.schema("questions", contenu):
        raise ErreurProjet(f"questionnaire à corriger d'abord : {pb[0]}")
    return contenu["questions"]


# --- export ----------------------------------------------------------------------
def exporter(projet: Path) -> dict:
    """Écrit sortie/questionnaire.md et sortie/questionnaire.csv : seulement ce qui attend une réponse.

    Les hypothèses de l'outil y forment un seul tableau. Une contradiction, ou ce qui change le modèle, n'y entre pas : l'export s'arrête.
    """
    toutes = _questions(projet)
    ctx = hypotheses.Contexte(projet, toutes)
    if refusees := hypotheses.refus(toutes):
        raise ErreurProjet(f"à corriger avant de présenter le questionnaire : {' | '.join(refusees)}")
    _proteger_le_travail(projet, {q["id"]: q for q in toutes})
    p = dossier.Projet(projet)
    restantes = [q for q in toutes if q["statut"] in EN_ATTENTE]
    attente = {q["id"] for q in restantes}
    restantes.sort(key=lambda q: (not q["bloquante"], hypotheses.rang(q)))
    groupes = [(titre, concept, qs) for d, titre in DESTINATAIRES.items()
               for concept, qs in p.par_concept([q for q in restantes if destinataire(q) == d]).items()]
    a_demander = [(t, n, l) for t, n, qs in groupes if (l := [q for q in qs if not hypotheses.proposee(q)])]
    sortie = projet / "sortie"
    try:
        sortie.mkdir(exist_ok=True)
        (sortie / "questionnaire.csv").write_text(_csv(p, groupes, attente), encoding="utf-8-sig", newline="")
        (sortie / "questionnaire.md").write_text(_markdown(p, a_demander, attente, len(toutes) - len(restantes) - sum(map(hypotheses.ecartee, toutes)), ctx),
                                                 encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ErreurProjet(f"questionnaire impossible à écrire ({exc.strerror}) : ferme-le dans Excel, puis relance") from exc
    hypotheses.montrer(projet, restantes)
    ici = f"projets/{projet.name}/sortie"
    return {"questions": len(restantes), "sujets_ecartes": hypotheses.ecartes(ctx), "a_lire": f"{ici}/questionnaire.md", "a_remplir": f"{ici}/questionnaire.csv",
            "import": f"python .sddm/moteur/projet.py importer-reponses {projet.name} <fichier.csv> --auteur \"Prénom Nom\""}


def _proteger_le_travail(projet: Path, questions: dict[str, dict]) -> None:
    """Un nouvel export n'efface pas des réponses écrites dans le fichier et pas encore importées."""
    f = projet / "sortie" / "questionnaire.csv"
    if not f.is_file():
        return
    remede = ("importe-les ; si elles ne valent plus, c'est à l'utilisateur de déplacer ou de supprimer lui-même "
              "sortie/questionnaire.csv avant un nouvel export")
    try:
        lignes, _ = _lire(f)
    except ErreurProjet as exc:
        raise ErreurProjet(f"sortie/questionnaire.csv a été modifié et ne se relit pas ({exc}) ; {remede}") from exc
    perdues = [x["Identifiant"] for _, x in lignes if x["Réponse"]
               and (questions.get(x["Identifiant"]) or {}).get("statut") != "repondue"]
    if perdues:
        raise ErreurProjet(f"sortie/questionnaire.csv contient des réponses qui ne sont pas dans questions.json ({', '.join(perdues)}) ; {remede}")


def _propose(q: dict) -> str:
    """Ce qu'un « ok » accepte. L'import le compare : il ne vaut que pour ce qui a été lu."""
    if q["statut"] != "hypothese":
        return " : ".join(x for x in (q.get("recommandation"), q.get("raison")) if x)
    return " : ".join(x for x in (q["reponse"], q.get("raison")) if x) + (f" ({hypotheses.source_lisible(q)})" if hypotheses.proposee(q) else "")


def _csv(p: dossier.Projet, groupes: list[tuple], attente: set[str]) -> str:
    def sur(x: str) -> str:
        return f"'{x}" if x.startswith(FORMULE) else x      # sinon Excel y lit une formule
    tampon = io.StringIO()
    w = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    w.writerow(COLONNES)
    for titre, concept, qs in groupes:
        for q in qs:
            w.writerow(map(sur, (
                q["id"], titre, concept, q["question"], q.get("enjeu") or "",
                "\n".join(f"{k}) {v}" for k, v in _choix(q).items()),
                _propose(q),
                "oui" if q["bloquante"] else "non", _etat(p, q, attente), "")))
    return tampon.getvalue()


def _markdown(p: dossier.Projet, groupes: list[tuple], attente: set[str], faites: int, ctx: hypotheses.Contexte) -> str:
    c = dossier.cellule
    L = [f"# Questionnaire : {p.chemin.name}", "",
         "Les réponses s'écrivent dans la colonne « Réponse » de `questionnaire.csv`, qui s'ouvre avec Excel : la lettre d'un "
         "choix, ou votre réponse en toutes lettres. Laissez la case vide si vous ne savez pas, et ne changez pas les autres "
         "colonnes. Enregistrez au format « CSV UTF-8 ».", ""]
    if faites:
        L += [f"{faites} question{'s ont' if faites > 1 else ' a'} déjà une réponse : voir le dossier de conception.", ""]
    tableau = _hypotheses(p, ctx)
    if not groupes and not tableau:
        L += ["Aucune question n'attend de réponse.", ""]
    precedent = None
    for titre, concept, qs in groupes:
        L += ([f"## {titre}", ""] if titre != precedent else []) + [f"### {c(concept)}", ""]
        precedent = titre
        for q in qs:
            L += [f"**{q['id']}** : {c(p.libre(q['question']))}", ""]
            L += [f"- {k}) {c(p.libre(v))}" for k, v in _choix(q).items()]
            if q.get("recommandation"):
                L.append(f"- Choix conseillé : {c(p.libre(q['recommandation']))}"
                         + (f" ({c(p.libre(q['raison']))})" if q.get("raison") else ""))
            if q.get("enjeu"):
                L.append(f"- Ce que la réponse change : {c(p.libre(q['enjeu']))}")
            L += [f"- État : {c(_etat(p, q, attente))}{', bloquante' if q['bloquante'] else ''}", ""]
    return "\n".join(L + tableau).rstrip() + "\n"


def _hypotheses(p: dossier.Projet, ctx: hypotheses.Contexte) -> list[str]:
    """Le tableau à accepter en bloc ou à corriger ligne par ligne, puis les sujets écartés."""
    lignes = [(q["id"], p.libre(q["question"]), p.libre(q["reponse"]), p.libre(q.get("raison")), hypotheses.source_lisible(q, p.ref))
              for q in filter(hypotheses.proposee, p.questions)]
    L = []
    if lignes:
        L += ["## Hypothèses à accepter ou à corriger", "", "Rien ici n'est acquis : ce sont des propositions de l'outil, pas des réponses. « ok » les accepte toutes. Sinon, "
              "donnez le numéro d'une ligne et la bonne valeur ; les autres peuvent être acceptées en même temps.", "",
              *dossier.tableau(("Ligne", "Point", "Hypothèse", "Raison", "Source"), lignes)]
    if x := hypotheses.ecartes(ctx):
        L += ["## Sujets écartés, sans question", "", "Si l'un d'eux vous concerne, dites-le : la question sera posée.", "", *(f"- {dossier.cellule(p.libre(y))}" for y in x), ""]
    return L


# --- import ----------------------------------------------------------------------
def _lire(fichier: Path) -> tuple[list[tuple[int, dict[str, str]]], str]:
    """([(numéro de ligne, colonnes utiles)], encodage). Accepte les variantes qu'Excel enregistre."""
    try:
        brut = fichier.read_bytes()
    except FileNotFoundError:
        raise ErreurProjet(f"fichier introuvable : {fichier}") from None
    except OSError as exc:
        raise ErreurProjet(f"fichier illisible ({exc.strerror}) : ferme-le dans Excel, puis relance") from exc
    if brut.startswith(b"PK") or b"\0" in brut:
        raise ErreurProjet("ce n'est pas un fichier CSV : dans Excel, « Enregistrer sous », format « CSV UTF-8 »")
    try:
        texte, encodage = brut.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        try:
            texte, encodage = brut.decode("cp1252"), "cp1252"
        except UnicodeDecodeError as exc:
            raise ErreurProjet("caractères illisibles : enregistre le fichier au format « CSV UTF-8 »") from exc
    entete = texte.split("\n", 1)[0]
    for separateur in ";,\t":
        noms = [x.strip() for x in next(csv.reader([entete], delimiter=separateur), [])]
        if all(noms.count(n) == 1 for n in LUES):
            break
    else:
        raise ErreurProjet(f"colonnes attendues : {', '.join(LUES)} ; repars du fichier exporté")
    lignes, lecteur, debut = [], csv.reader(io.StringIO(texte, newline=""), delimiter=separateur), 1
    try:
        for champs in lecteur:
            ligne, debut = debut, lecteur.line_num + 1
            if ligne == 1 or not any(x.strip() for x in champs):
                continue
            if any(x.strip() for x in champs[len(noms):]):
                raise ErreurProjet(f"ligne {ligne} : colonnes en trop, un texte contient sans doute le séparateur sans guillemets")
            # Excel retire parfois les cases vides en fin de ligne.
            x = dict(zip(noms, champs + [""] * len(noms)))
            lignes.append((ligne, {n: x.get(n, "").strip() for n in (*LUES, PROPOSE)}))
    except csv.Error as exc:
        raise ErreurProjet(f"ligne {lecteur.line_num} illisible : {exc}") from exc
    return lignes, encodage


ACCORDS = {"ok", "d'accord", "confirme", "confirmé", "je confirme"}


def lire_reponses(projet: Path, fichier: Path, auteur: str | None) -> dict:
    """Ce que le fichier enregistrerait, et la question à poser. Rien n'est écrit dans le modèle."""
    auteur = (auteur or "").strip()
    if not auteur:
        raise ErreurProjet("indique l'auteur des réponses : --auteur \"Prénom Nom\"")
    questions = _questions(projet)
    par_id, ctx = {q["id"]: q for q in questions}, hypotheses.Contexte(projet, questions)
    lignes, encodage = _lire(fichier)
    erreurs, neuves, deja, vides, vues = [], {}, [], [], set()

    def meme(ecrite: str, actuelle: str) -> bool:
        if encodage == "cp1252":        # Excel y remplace par « ? » ce que cet encodage ne sait pas écrire
            actuelle = actuelle.encode("cp1252", "replace").decode("cp1252")
        ecrite, actuelle = ("".join(t.split()) for t in (ecrite, actuelle))      # Excel change parfois les retours à la ligne
        return ecrite in (actuelle, f"'{actuelle}")
    for n, x in lignes:
        i, r = x["Identifiant"], x["Réponse"]
        q = par_id.get(i)
        if q is None:
            erreurs.append(f"ligne {n} : question inconnue {i}" if i else f"ligne {n} : sans identifiant de question")
            continue
        if i in vues:
            erreurs.append(f"ligne {n} : {i} est présente deux fois")
            continue
        vues.add(i)
        if not meme(x["Question"], q["question"]):
            erreurs.append(f"ligne {n} : le texte de {i} a changé depuis l'export, refais un export")
            continue
        if not r:
            if q["statut"] in EN_ATTENTE:
                vides.append(i)
            continue
        # Un « ok » ne vaut que pour la valeur lue : celle du fichier, qui est aussi la dernière présentée.
        if q["statut"] == "hypothese" and (not meme(x[PROPOSE], _propose(q)) or hypotheses.proposee(q) and not hypotheses.presentee(q, ctx)):
            erreurs.append(f"ligne {n} : la proposition de {i} a changé depuis l'export, ou la colonne « {PROPOSE} » manque ; refais un export")
            continue
        choix = _choix(q)
        r = choix.get(r.rstrip(").").upper(), r) if len(r) <= 2 else r
        if q["statut"] == "hypothese" and _plat(r).casefold().rstrip(" .!") in ACCORDS:
            r = q["reponse"]
        if q["statut"] == "hypothese" and _plat(r).casefold().rstrip(" .!") in ("oui", "non") and _plat(q["reponse"]).casefold() not in ("oui", "non"):
            erreurs.append(f"ligne {n} : {i}, « {r} » est ambigu ; écris « ok » pour garder « {q['reponse']} », ou la bonne réponse")
        elif choix and re.fullmatch(r"[A-Za-z]\)?", r):
            erreurs.append(f"ligne {n} : {i}, « {r} » n'est pas l'un des choix ({', '.join(choix)})")
        elif choix and _est_autre(r):
            erreurs.append(f"ligne {n} : {i}, « Autre » ne suffit pas, précise la réponse")
        elif q["statut"] == "repondue" and _plat(q["reponse"]) == _plat(r):
            deja.append(i)
        elif q["statut"] not in EN_ATTENTE:
            erreurs.append(f"ligne {n} : {i} a déjà été tranchée (« {q.get('reponse') or q.get('justification')} »), "
                           "elle n'est pas remplacée ; pour la changer, demande-le à l'agent")
        else:
            neuves[i] = r
    if erreurs:
        raise ErreurProjet(f"{len(erreurs)} erreur(s), rien n'a été enregistré : {' | '.join(erreurs)}")
    ouvertes = {q["id"] for q in questions if q["statut"] in ("ouverte", "differee")} - neuves.keys()
    avertissements = [f"{i} dépend de {', '.join(avant)}, encore sans réponse : à vérifier ensuite"
                      for i in neuves if (avant := [d for d in par_id[i].get("depend_de", []) if d in ouvertes])]
    if encodage == "cp1252" and neuves:
        avertissements.append("fichier enregistré sans UTF-8 : des caractères rares ont pu devenir « ? », relis les réponses")
    resume = [{"id": i, "question": par_id[i]["question"], "reponse": r,
               **({"hypothese": par_id[i]["reponse"]} if par_id[i]["statut"] == "hypothese" else {})} for i, r in neuves.items()]
    r = {"auteur": auteur, "a_enregistrer": resume, "deja_enregistrees": deja, "sans_reponse": vides, "avertissements": avertissements}
    if not neuves:
        return {**r, "message": "rien de nouveau"}
    versions.deposer(projet / "modele" / "import.json", {"auteur": auteur, "reponses": neuves})
    return {**r, **validation.demander(projet, "importer-reponses", _sujet(projet), f"Enregistrer ces {len(neuves)} réponses de {auteur}")}


def _sujet(projet: Path) -> str:
    return empreinte([charger(projet, "import"), charger(projet, "questions")])


def importer(projet: Path, repere: str) -> dict:
    """Après le « Oui » : reporte les réponses dans questions.json, toutes ou aucune."""
    x = charger(projet, "import")
    if x is None:
        raise ErreurProjet("aucun import en attente : relis d'abord le fichier rempli")
    validation.confirmer(projet, "importer-reponses", _sujet(projet), repere)
    jour, neuves = date.today().isoformat(), x["reponses"]
    neuf = {"questions": [{**q, "statut": "repondue", "reponse": neuves[q["id"]], "auteur": x["auteur"], "date": jour}
                          if q["id"] in neuves else q for q in _questions(projet)]}
    hypotheses.raisons_a_jour(_questions(projet), neuf["questions"])
    if pb := controles.schema("questions", neuf):
        raise ErreurProjet(f"rien n'a été enregistré : {pb[0]}")
    versions.deposer(projet / "modele" / "questions.json", neuf)
    (projet / "modele" / "import.json").unlink()
    return {"enregistrees": len(neuves), "auteur": x["auteur"]}
