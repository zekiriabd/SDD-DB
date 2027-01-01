"""Ce qui se demande, et ce qui se propose dans un tableau. Sans IA.

L'agent choisit toujours une réponse et l'écrit : une `hypothese` sans auteur est proposée par l'outil, et attend l'accord de l'utilisateur.
Le moteur classe ces hypothèses. Les huit premières au plus se posent, en deux lots de quatre ; le reste va dans un seul tableau, que
l'utilisateur accepte ou corrige. Un détail (longueur, format, nom) ne se demande pas, ni une alerte à laquelle une source répond. Une autre
hypothèse qui cite une source se demande quand même : la source l'appuie, elle ne la dit pas, sinon il n'y aurait pas de question.
Rien ne devient une réponse sans avoir été posé ou montré : `sceaux.json` garde ce qui l'a été.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from moteur.commun import ErreurProjet, charger, empreinte

MAX = 8         # questions au plus avant une validation
LOT = 4         # questions posées à la fois
CONTRADICTION, DETAIL = 0, 5
RANGS = {"structure": 1, "identifiant": 1, "cardinalite": 2, "historique": 3, "regle": 4}
# Sans `change`, le sujet dit ce que la réponse change. Tout autre sujet est un détail.
SUJETS = {"sous_types": 1, "valeurs_multiples": 1, "perimetre": 1, "identification": 1, "reprise_existant": 1, "imbrication": 1, "cardinalite": 2,
          "historisation": 3, "cycle_de_vie": 4, "suppression": 4, "calcul": 4, "incoherence": 4}
DECOUPES = ("COMPOSE:", "LISTE:")       # alertes tirées d'un seul nom de donnée : faut-il la découper ?
# L'utilisateur parle de son métier, pas de l'outil.
OUTIL = re.compile(r"\b(sdd-?db|le moteur (de contrôle|python)|lot\.json|\w+\.json|projet\.py|schéma neutre|casquette|skill)\b", re.I)

# « Faut-il garder le tarif appliqué ? Non » : suivre ce conseil perd les anciens prix, et cela ne se rattrape pas.
PRIX = re.compile(r"\b(prix|tarifs?|taux|montants?|co[uû]ts?|remises?)\b", re.I)
GARDER = re.compile(r"\b(gard\w+|conserv\w+|fig(er|é\w*)|copi\w+|retrouv\w+|m[eé]moris\w+|historis\w+)\b", re.I)

# Une raison qui invoque un document le cite : sinon, personne ne peut la vérifier.
DIT_PAR = re.compile(r"\b(r[eè]gles?|documents?|sp[eé]cifications?|cahier des charges|[eé]crans?|ancienne base|notes?)\b[^.]{0,30}\b(dit|disent|dis(ai|aient)|[eé]crit\w*|montre\w*|exige\w*|impose\w*|pr[eé]cise\w*|demande\w*)\b", re.I)


class Contexte:
    """Les fichiers du modèle, lus une fois. `questions` remplace celles du projet, pour un essai sans rien écrire."""

    def __init__(self, projet: Path, questions: list[dict] | None = None, lire=charger) -> None:
        self.questions = questions if questions is not None else (lire(projet, "questions") or {"questions": []})["questions"]
        self.par_id = {q["id"]: q for q in self.questions}
        self.fichiers = {n: lire(projet, n) or {} for n in ("dictionnaire", "regles", "mcd")}
        self.decisions = lire(projet, "decisions") or {}
        self.concepts = self.fichiers["dictionnaire"].get("concepts", [])
        self.sceaux = lire(projet, "sceaux") or {}
        self.presentees = self.sceaux.get("hypotheses", {})
        self.cycle = len(list((projet / "versions").glob("[0-9]*.json")))        # un nouveau quota après chaque validation
        self.posees = {i: n for i, n in self.sceaux.get("posees", {}).items() if n == self.cycle}

    def citent(self, i: str) -> list[dict]:
        """Éléments du modèle que cette réponse justifie."""
        cite = f'"{i}"'
        listes = [x for f in self.fichiers.values() for l in f.values() if isinstance(l, list) for x in l]
        return [x for x in listes if isinstance(x, dict) and cite in json.dumps(x)]

    def touche(self, q: dict) -> str:
        return _touche(q, self.citent(q["id"]), self.decisions)


def _touche(q: dict, touches: list[dict], decisions: dict) -> str:
    """Ce que la réponse a produit. En NoSQL, une taille de liste ou une imbrication ne vit que dans les décisions, qui ne citent rien."""
    formes = decisions.get("documents") if not touches or q["sujet"] == "imbrication" else None
    return empreinte([touches, formes] if formes else touches)


def proposee(q: dict) -> bool:
    """Hypothèse de l'outil, que l'utilisateur n'a pas encore acceptée."""
    return q["statut"] == "hypothese" and not q.get("auteur")


def en_attente(q: dict) -> bool:
    return proposee(q) or q["statut"] in ("ouverte", "differee")


def ecartee(q: dict) -> bool:
    return q["statut"] == "non_applicable" and not q.get("auteur")


def acceptee(q: dict) -> bool:
    """Passée par le tableau, puis acceptée ou corrigée : ses `sources` restent."""
    return q["statut"] == "repondue" and "sources" in q


def corrigee(q: dict, c: Contexte) -> str | None:
    """Ce que l'outil proposait, si l'utilisateur a répondu autre chose."""
    vu = c.presentees.get(q["id"])
    return vu["reponse"] if vu and vu["reponse"] and vu["reponse"] != q.get("reponse") else None


def raison_du_choix(avant: str) -> str:
    return f"Choisi par l'utilisateur, au lieu de « {avant} »."


def raisons_a_jour(avant: list[dict], neuves: list[dict]) -> None:
    """Une réponse qui change perd la raison de l'ancienne : elle justifierait le contraire de ce qui est décidé. Une raison neuve, écrite avec la réponse, reste."""
    connues = {q["id"]: q for q in avant}
    for q in neuves:
        a = connues.get(q["id"])
        if a and q["statut"] == "repondue" and a.get("reponse") and a["reponse"] != q.get("reponse") and a.get("raison") and q.get("raison") == a["raison"]:
            q["raison"] = raison_du_choix(a["reponse"])


def raison_lisible(q: dict, c: Contexte) -> str | None:
    """Un projet validé avant ce contrôle garde son fichier : seule la raison périmée ne s'affiche plus."""
    propose = corrigee(q, c) if q["statut"] == "repondue" else None
    perimee = propose is not None and q.get("raison") and q["raison"] == c.presentees[q["id"]].get("raison")
    return raison_du_choix(propose) if perimee else q.get("raison")


# --- classement -------------------------------------------------------------------------------------
def rang(q: dict) -> int:
    if q["sujet"] == "contradiction":
        return CONTRADICTION
    return RANGS.get(q.get("change", ""), 1 if q.get("alerte") else SUJETS.get(q["sujet"], DETAIL))


def tranchee(q: dict) -> bool:
    """Une alerte à laquelle un document ou une règle répond : elle se montre, et ne se demande pas. Seule une alerte oblige à écrire une
    question dont on a déjà la réponse. Jamais vrai d'une contradiction, d'une question `bloquante`, ni de ce que l'agent dit `change`r le modèle."""
    return bool(q.get("alerte")) and rang(q) != CONTRADICTION and not q["bloquante"] and not q.get("change") and appuyee(q)


def appuyee(q: dict) -> bool:
    return any(s["type"] in ("source", "regle") for s in q.get("sources") or [])


def sans_porteur(projet: Path) -> list[str]:
    """Réponses de l'utilisateur qu'aucun élément du modèle ne cite : la base n'en garde rien, l'application doit le savoir."""
    c = Contexte(projet)
    return [f"{q['question']} {q['reponse']}" + (f" ({q['sans_effet']})" if q.get("sans_effet") else "") for q in c.questions
            if q["statut"] == "repondue" and q.get("reponse") and not q.get("alerte") and rang(q) != CONTRADICTION and not c.citent(q["id"])]


def _ordre(q: dict) -> tuple:
    """Contradictions, puis ce que l'agent dit changer le modèle, puis ce que seul le sujet ou une alerte laisse penser. À rang égal : ce que rien
    n'appuie d'abord, et une donnée à découper en dernier."""
    groupe = 0 if rang(q) == CONTRADICTION else 1 if q["bloquante"] or q.get("change") else 2
    return groupe, rang(q), (q.get("alerte") or "").startswith(DECOUPES), appuyee(q), not q["bloquante"], q["id"]


def a_poser(c: Contexte) -> list[dict]:
    """Le prochain lot, quatre questions au plus. Celles déjà posées et sans réponse reviennent d'abord."""
    attente = sorted((q for q in c.questions if en_attente(q) and rang(q) != DETAIL and not tranchee(q)), key=_ordre)
    encore = [q for q in attente if q["id"] in c.posees]
    neuves = [q for q in attente if q["id"] not in c.posees]
    ouvertes = {q["id"] for q in attente}
    pretes = [q for q in neuves if not ouvertes & set(q.get("depend_de", []))] or neuves
    return encore[:LOT] or pretes[:min(LOT, max(0, MAX - len(c.posees)))]


def au_tableau(c: Contexte) -> list[dict]:
    """Tout ce qui attend encore un accord, une fois les questions posées. Une contradiction en trop vient en tête."""
    return sorted((q for q in c.questions if en_attente(q)), key=_ordre)


def refus(questions: list[dict]) -> list[str]:
    """Questions que l'outil n'a pas le droit d'écrire."""
    pb = []
    for q in questions:
        if ecartee(q) and rang(q) == CONTRADICTION:
            pb.append(f"{q['id']} : une contradiction ne s'écarte pas, l'utilisateur la tranche")
        if not en_attente(q):
            continue
        if x := OUTIL.search(q["question"]):
            pb.append(f"{q['id']} : la question parle de l'outil (« {x[0]} »), pas du métier ; reformule-la ou retire-la en `non_applicable`")
        if not q.get("reponse"):
            pb.append(f"{q['id']} : choisis toi-même la `reponse` la plus probable, avec sa `raison` et le statut `hypothese` ; l'utilisateur la corrigera")
        elif PRIX.search(q["question"]) and GARDER.search(q["question"]) and re.match(r"non\b", q["reponse"], re.I):
            pb.append(f"{q['id']} : ne conseille pas de perdre un prix déjà appliqué, il ne se retrouverait plus. Conseille de le garder sur l'opération, donnée `figee`, "
                      "et adapte le modèle ; l'utilisateur peut répondre non")
        elif DIT_PAR.search(q.get("raison") or "") and not appuyee(q):
            pb.append(f"{q['id']} : la raison s'appuie sur un document ou une règle (« {DIT_PAR.search(q['raison'])[0]} »), et `sources` n'en cite aucun ; cite le passage, ou donne la vraie raison")
        elif not q.get("raison"):
            pb.append(f"{q['id']} : dis pourquoi cette réponse, dans `raison`")
    return pb


# --- présentation et accord --------------------------------------------------------------------------
def _vue(q: dict, c: Contexte) -> dict:
    return {"question": q["question"], "reponse": q.get("reponse"), "raison": q.get("raison"), "sources": q.get("sources"),
            "touche": c.touche(q)}


def _garder(projet: Path, **champs) -> None:
    from moteur.versions import deposer
    s = charger(projet, "sceaux") or {}
    try:
        deposer(projet / "modele" / "sceaux.json", {**s, **{k: {**s.get(k, {}), **v} for k, v in champs.items()}})
    except OSError as exc:
        raise ErreurProjet(f"présentation non enregistrée ({exc.strerror}) : relance la commande") from exc


def _montrer(q: dict) -> dict:
    choix = q.get("choix") or []
    return {"id": q["id"], "question": q["question"], "applique" if rang(q) == CONTRADICTION else "conseille": q.get("reponse"), "raison": q.get("raison"),
            **({"choix": choix} if choix else {}), **({"enjeu": q["enjeu"]} if q.get("enjeu") else {}),
            **({"contradiction": source_lisible(q)} if rang(q) == CONTRADICTION else {})}


def etape(projet: Path) -> dict | None:
    """Ce qu'il faut montrer maintenant : un lot de questions, ou le tableau. None : plus rien n'attend l'utilisateur."""
    c = Contexte(projet)
    if lot := a_poser(c):
        _garder(projet, posees={q["id"]: c.cycle for q in lot}, hypotheses={q["id"]: _vue(q, c) for q in lot})
        return {"a_poser": [_montrer(q) for q in lot], "posees": len(c.posees.keys() | {q["id"] for q in lot}), "au_plus": MAX}
    if reste := au_tableau(c):
        avant = c.sceaux.get("tableau") or {}
        # Des lignes corrigées : les autres ont déjà été montrées, et n'ont pas bougé. Le même accord vaut pour elles, rien n'est à revalider.
        deja = bool(avant.get("lignes")) and {q["id"] for q in reste} < set(avant["lignes"]) and all(presentee(q, c) for q in reste)
        repere = avant["repere"] if deja else empreinte([_vue(q, c) for q in reste])[:8]
        _garder(projet, hypotheses={q["id"]: _vue(q, c) for q in reste}, **({} if deja else {"tableau": {"repere": repere, "lignes": [q["id"] for q in reste]}}))
        return {**({"deja_montre": "lignes inchangées : si l'utilisateur vient de corriger les autres, lance `accord` sans remontrer le tableau ni reposer la question"} if deja else {}), "question": f"Ces choix vous conviennent-ils (repère {repere}) ?", "choix": ["Tout est bon", "Je corrige des lignes"], "tableau": [{"id": q["id"], **({"a_trancher": True} if rang(q) == CONTRADICTION else {}), "point": q["question"],
                             "hypothese": q.get("reponse"), "raison": q.get("raison"), "source": source_lisible(q)} for q in reste],
                "accord": f"python .sddm/moteur/projet.py accepter {projet.name} {repere}"}
    return None


def montrer(projet: Path, questions: list[dict]) -> None:
    """Ce qu'un questionnaire exporté présente : on peut y répondre."""
    c = Contexte(projet)
    _garder(projet, hypotheses={q["id"]: _vue(q, c) for q in questions})


def presentee(q: dict, c: Contexte) -> bool:
    vu = c.presentees.get(q["id"])
    return vu is not None and all(vu[k] == q.get(k) for k in ("question", "reponse", "raison"))


def non_montrees(projet: Path, neuves: list[dict]) -> list[str]:
    """Une réponse de l'utilisateur suppose que la question lui a été posée ou montrée, sauf s'il a parlé de lui-même."""
    c, pb = Contexte(projet), []
    for q in neuves:
        avant = c.par_id.get(q["id"])
        signee = q["statut"] == "repondue" or bool(q.get("auteur"))
        if not signee or avant and (avant["statut"] == "repondue" or avant.get("auteur")) or q.get("origine") == "utilisateur":
            continue
        if q["id"] not in c.presentees:
            pb.append(f"{q['id']} : réponse à une question jamais posée ; {MAX} au plus se posent, les autres se montrent dans le tableau. "
                      "Si l'utilisateur l'a dit de lui-même, écris `origine` : utilisateur")
        elif avant and c.presentees[q["id"]]["question"] != q["question"]:
            pb.append(f"{q['id']} : la question a changé depuis qu'elle a été montrée")
    return pb


def accepter(projet: Path, auteur: str, repere: str | None = None) -> dict:
    """L'utilisateur a dit « ok » : toutes les lignes montrées, et inchangées depuis, deviennent ses réponses."""
    from moteur.versions import deposer
    if repere is not None and repere != ((charger(projet, "sceaux") or {}).get("tableau") or {}).get("repere"):
        raise ErreurProjet("ce repère n'est pas celui du dernier tableau : relance statut, montre-le, puis repose la question")
    contenu = charger(projet, "questions") or {"questions": []}
    c = Contexte(projet, contenu["questions"])
    attente = [q for q in contenu["questions"] if en_attente(q)]
    changees = [q["id"] for q in attente if not presentee(q, c)]
    if changees:
        raise ErreurProjet(f"à montrer d'abord, relance statut : {', '.join(changees)}")
    for q in attente:
        q.update(statut="repondue", auteur=auteur, date=date.today().isoformat())
        q.setdefault("sources", [])
    deposer(projet / "modele" / "questions.json", contenu)
    return {"acceptees": len(attente)}


def non_reportees(projet: Path) -> list[str]:
    """L'utilisateur a corrigé une hypothèse, et les éléments qui la citaient n'ont pas bougé."""
    c, pb = Contexte(projet), []
    for q in c.questions:
        if q["statut"] == "repondue" and not q.get("sans_effet") and (avant := corrigee(q, c)) is not None:
            touches = c.citent(q["id"])
            if c.presentees[q["id"]].get("touche") == c.touche(q):
                ou = ", ".join(x.get("id", "?") for x in touches) or "aucun élément ne la cite encore"
                pb.append(f"{q['id']} : l'utilisateur répond « {q['reponse']} » au lieu de « {avant} » ; corrige {ou}, ou dis pourquoi rien ne change dans `sans_effet`")
    return pb + _regles_perdantes(c)


def _regles_perdantes(c: Contexte) -> list[str]:
    """Une contradiction tranchée ne laisse pas les deux règles contraires côte à côte : le dossier dirait tout et son contraire."""
    pb = []
    for q in c.questions:
        if q["statut"] != "repondue" or rang(q) != CONTRADICTION:
            continue
        passages = {(s["ref"], s["citation"]) for s in q.get("sources") or [] if s.get("citation")}
        dites = [r for r in c.fichiers["regles"].get("regles", []) if passages & {(s["ref"], s.get("citation")) for s in r["sources"]}]
        if len(dites) > 1 and not any(s["ref"] == q["id"] for r in dites for s in r["sources"]):
            pb.append(f"{q['id']} est tranchée (« {q['reponse']} »), mais {' et '.join(r['id'] for r in dites)} disent encore le contraire l'une de l'autre : "
                      f"supprime celle qui a perdu, ou corrige-la, et ajoute \"{q['id']}\" aux `sources` de celle qui reste")
    return pb


def alertes_ecartees(questions: list[dict]) -> list[str]:
    """Pièges que l'outil a jugés sans objet : l'utilisateur les voit avant de valider."""
    return [f"écarté par l'outil, à confirmer : {q['question']} ({q['justification']})" for q in questions if ecartee(q) and q.get("alerte")]


def ecartes(c: Contexte) -> list[str]:
    return [f"{q['id']} {q['sujet']} : {q['justification']}" for q in c.questions if ecartee(q)]


def source_lisible(q: dict, ref=str) -> str:
    return " ; ".join(ref(s["ref"]) + (f" : « {s['citation']} »" if s.get("citation") else "") for s in q.get("sources") or []) or "aucune source"
