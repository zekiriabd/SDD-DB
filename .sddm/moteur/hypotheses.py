"""Ce qui se demande, ce qui se propose dans le tableau d'hypothèses, et ce qui s'écarte. Sans IA.

Aucun statut nouveau, c'est `auteur` qui parle : une `hypothese` sans auteur est proposée par l'outil, et attend l'accord de
l'utilisateur ; avec un auteur, c'est un « je ne sais pas » déjà reçu. De même, une question `non_applicable` sans auteur est
écartée par l'outil. L'outil ne propose ni n'écarte n'importe quoi : ce module dit pourquoi il refuse. Un auteur ne lève aucun
refus : l'agent l'écrit lui-même, il ne prouve rien.

Limites : une contradiction se reconnaît à ses mots, et une citation exacte ne dit pas forcément ce qu'on lui fait dire. Le relecteur
cherche les deux. Une hypothèse changée en réponse directement dans questions.json, sans passer par `enregistrer` ni avoir été
présentée, ne laisse pas de trace.
"""
from __future__ import annotations

import re
from pathlib import Path

from moteur import alertes
from moteur.commun import ErreurProjet, charger

# Ce que la réponse change, et le sujet dont la question prend alors le rang.
CHANGE = {"structure": "perimetre", "identifiant": "identification", "cardinalite": "cardinalite", "historique": "historisation",
          "regle": "cycle_de_vie"}
MOTS = {"structure": "la structure", "identifiant": "un identifiant", "cardinalite": "un nombre de liens", "historique": "ce qui est gardé dans le temps",
        "regle": "ce que la base refuse"}
TOUJOURS = {"cardinalite", "sous_types", "valeurs_multiples", "reprise_existant", "moteur", "cle_primaire", "imbrication", "type_base"}
# Proposés seulement si un document ou une réponse le dit déjà ; sinon, ils se demandent.
AVEC_PREUVE = {"perimetre", "identification", "historisation", "cycle_de_vie", "suppression", "referentiels", "synonymes"}
CONFLIT = re.compile(r"contredi|contradic|incompatib|desaccord|discord|fait foi|ne (vont|va) pas ensemble|ne concorde|ne correspond(ent)? pas|"
                     r"pas la meme chose|s oppose(nt)?\b")
# Dans la question elle-même : une opposition entre deux passages.
OPPOSE = re.compile(r"\b(or|mais|alors qu\w*|tandis qu\w*|pourtant|cependant)\b")
PASSE_PARTOUT = set("""a ai au aucun aucune aux avec besoin bon bonne ca car ce cela ces cet cette choix clair concept concerne concernee conseille conseillee courant d dans de
    defaut des du elle en est et evident evidente faut general habituel habituelle hypothese ici il inutile je l la le les leur logique n na ne necessaire neant non normal
    normale nous objet on ou outil par pas pertinent pertinente plus pour pratique pris projet proposition propose proposee qu que question qui raisonnable rien s sa
    sans se sera si simple standard sujet sur tout toujours un une usage usuel utile valeur y ainsi applicable applique prevu prevue raison meme""".split())
STATUTS = {"statut", "etat", "etape", "phase", "situation", "actif", "active", "archive", "archivee", "bloque", "valide", "cloture", "brouillon"}
TEMPS = {"fin", "debut", "validite", "expiration", "historique", "ancien", "ancienne", "precedent", "precedente", "depuis", "jusqu", "prix", "tarif",
         "taux", "cout", "salaire"}
# Sujet -> (mots d'un nom de donnée, texte d'une règle) qui montrent qu'il a un objet.
INDICES = {
    "cycle_de_vie": (STATUTS, r"\b(statuts?|etats?|brouillon|archiv\w+|annul\w+|en cours)\b"),
    "historisation": (TEMPS, r"histori|\bancien|gard\w+ (leur|son|sa|ses)\b|conserv|ne (doit|doivent) plus changer|\bfige"),
    "suppression": (set(), r"supprim|archiv|efface"),
    "droits": ({"societe", "agence", "site", "magasin", "filiale", "role", "profil", "utilisateur"},
               r"\b(droits?|profils?|habilit\w+|autorise[es]*|reserve[es]* (a|aux)|agences?|societes|filiales?|confidentiel\w*)\b"),
    "synonymes": (set(), r"aussi appele|synonyme|autrement dit"),
    "acces_simultanes": ({"stock", "solde", "disponible", "disponibilite", "places", "reserve", "reservee", "compteur"},
                         r"en meme temps|simultane|\b(stock|solde|places?)\b|disponib|reserv"),
    "tracabilite": ({"creation", "modification", "auteur", "cree", "modifie", "utilisateur"}, r"\bqui a\b|\btrace|journal|histori"),
    "referentiels": ({"type", "categorie", "famille", "unite", "pays", "devise", "nature"}, r"\bliste (fixe|de choix|deroulante)"),
}
# Exigés pour chaque concept ; les autres valent pour tout le projet, et se jugent sur lui.
PAR_CONCEPT = ("identification", "cycle_de_vie", "suppression", "historisation")
NE_S_ECARTENT_PAS = {"identification": "chaque élément a un identifiant", "formats": "toute donnée a un type et une longueur",
                     "acteurs": "toute application a des utilisateurs", "restitutions": "une base se relit toujours",
                     **{s: "sa réponse change le modèle ou le choix de la base" for s in TOUJOURS}}


def plat(texte: str | None) -> str:
    """Sans accent, en minuscules, un seul espace entre les mots."""
    return alertes._simple(" ".join((texte or "").lower().split())).replace("_", " ")


class Contexte:
    """Les fichiers du modèle, lus une fois. `questions` remplace celles du projet, pour un essai sans rien écrire."""

    def __init__(self, projet: Path, questions: list[dict] | None = None, lire=charger) -> None:
        self.questions = questions if questions is not None else (lire(projet, "questions") or {"questions": []})["questions"]
        self.par_id = {q["id"]: q for q in self.questions}
        dico = lire(projet, "dictionnaire") or {}
        self.concepts, self.donnees, self.liens = (dico.get(k, []) for k in ("concepts", "donnees", "liens"))
        self.ignores = dico.get("ignores", [])
        self.regles = {r["id"]: r for r in (lire(projet, "regles") or {"regles": []})["regles"]}
        self.ecrans = (lire(projet, "ecrans") or {"ecrans": []})["ecrans"]
        self.remarques = (lire(projet, "relecture") or {"remarques": []})["remarques"]
        self.mcd = lire(projet, "mcd") or {}
        self.presentees = (lire(projet, "sceaux") or {}).get("hypotheses", {})

    def appui(self, s: dict, sauf: str) -> bool:
        """La source prouve par elle-même : un document, ou une réponse qui n'est pas une hypothèse acceptée en bloc."""
        if s["type"] == "source":
            return True
        if s["type"] == "regle":
            return any(x["type"] != "regle" and self.appui(x, sauf) for x in self.regles.get(s["ref"], {"sources": []})["sources"])
        q = self.par_id.get(s["ref"], {})
        return s["ref"] != sauf and q.get("statut") == "repondue" and "sources" not in q


def proposee(q: dict) -> bool:
    """Hypothèse de l'outil, que l'utilisateur n'a pas encore acceptée."""
    return q["statut"] == "hypothese" and not q.get("auteur")


def ecartee(q: dict) -> bool:
    return q["statut"] == "non_applicable" and not q.get("auteur")


def acceptee(q: dict) -> bool:
    """Passée par le tableau, puis acceptée ou corrigée : ses `sources` restent."""
    return q["statut"] == "repondue" and "sources" in q


# --- ce qui se demande ---------------------------------------------------------------
def conflit(q: dict, c: Contexte) -> str | None:
    """Une contradiction, même rangée sous un autre sujet."""
    if q["sujet"] == "contradiction":
        return "c'est une contradiction"
    for r in c.remarques:
        posees = (r.get("suite") or {}).get("question", [])
        posees = [posees] if isinstance(posees, str) else posees
        # Une remarque qui a aussi sa question « contradiction » est déjà traitée par elle.
        if r["nature"] == "contradiction" and q["id"] in posees and not any(c.par_id.get(i, {}).get("sujet") == "contradiction" for i in posees):
            return f"le relecteur y voit une contradiction ({r['id']})"
    texte = " ".join(q.get(k) or "" for k in ("question", "raison", "enjeu", "justification"))
    if CONFLIT.search(plat(texte)):
        return "son texte parle d'une contradiction"
    # Large exprès : une question de trop vaut mieux qu'une contradiction avalée.
    if q["question"].count("«") > 1 or len(set(re.findall(r"\b(?:SRC|RG|Q)-\d{3,}", q["question"]))) > 1 or OPPOSE.search(plat(q["question"])):
        return "elle met deux passages face à face"
    return None


def a_poser(q: dict, c: Contexte) -> str | None:
    """Pourquoi cette question se pose à l'utilisateur ; None si elle va dans le tableau d'hypothèses."""
    if x := conflit(q, c):
        return x
    if q.get("alerte"):
        return "c'est un piège de modélisation"
    if q["sujet"] in TOUJOURS or any(i.startswith("LIE-") for i in q.get("concerne", [])):
        return "sa réponse change le modèle ou le choix de la base"
    if q.get("change"):
        return f"sa réponse change {MOTS[q['change']]}"
    if x := _porte_seule(q["id"], c):
        return x
    if q["sujet"] in AVEC_PREUVE and not any(c.appui(s, q["id"]) for s in q.get("sources", [])):
        return f"aucun document ni aucune réponse ne le dit déjà (sujet « {q['sujet']} »)"
    return None


def _porte_seule(i: str, c: Contexte) -> str | None:
    """Une hypothèse n'ajoute rien au modèle à elle seule, et n'en retire rien qu'une source montre."""
    pattes = [{"id": r["id"], **p} for r in c.mcd.get("associations", []) for p in r.get("pattes", [])]
    contraintes = [{"id": x["id"], "sources": [{"type": "regle" if y.startswith("RG-") else "question", "ref": y} for y in x["justifie_par"]]}
                   for x in c.mcd.get("contraintes", [])]
    for x in [*c.concepts, *c.donnees, *c.liens, *(y for l in c.liens for y in l["cotes"]), *c.regles.values(),
              *(y for k in ("entites", "associations", "specialisations") for y in c.mcd.get(k, [])), *pattes, *contraintes]:
        sources = x.get("sources") or []
        if any(s["ref"] == i for s in sources) and not any(c.appui(s, i) for s in sources):
            return f"rien d'autre ne justifie {x.get('id') or x['concept']}"
    cite = re.compile(rf"\b{i}\b")
    for x in c.ignores:
        if cite.search(x["raison"]):
            return f"elle écarte « {x['element']} », vu dans {x['source']}"
    for e in c.ecrans:
        for x in e["champs"]:
            d = x["destination"]
            if d["type"] == "ignore" and cite.search(d["raison"]) or d["type"] == "question" and d["ref"] == i:
                return f"elle décide du sort du champ « {x['libelle']} » ({e['id']})"
    return None


def rang(q: dict, c: Contexte, ordre: tuple[str, ...]) -> tuple[int, int]:
    """Contradictions, puis ce qui change le modèle, puis le reste."""
    sujets = [s for s in (q["sujet"], CHANGE.get(q.get("change", ""))) if s in ordre]
    return (0 if q["sujet"] == "contradiction" else 1 if a_poser(q, c) else 2), min(map(ordre.index, sujets), default=len(ordre))


# --- ce qui se propose ou s'écarte ------------------------------------------------------
def vague(texte: str | None, *connus: str) -> bool:
    """Une raison qui irait à n'importe quel sujet : il lui faut trois mots qui parlent du projet."""
    banals = PASSE_PARTOUT | {m for x in connus for m in plat(x).split()}
    return len({m for m in plat(texte).split() if len(m) > 1 or m.isdigit()} - banals) < 3


def objet(sujet: str, concept: str | None, c: Contexte) -> str | None:
    """Ce qui, dans le dictionnaire, les règles ou les écrans, montre que le sujet a un objet. `concept` vide : tout le projet."""
    if sujet in NE_S_ECARTENT_PAS:
        return NE_S_ECARTENT_PAS[sujet]
    ici = [a for a in c.donnees if concept in (None, a["concept"])]
    lies = [x for x in c.concepts if concept in (None, x["id"])]
    if sujet == "donnees_personnelles":
        return next((f"{a['id']} ({a['nom']}) est une donnée personnelle" for a in ici if a["donnee_personnelle"]), None)
    if sujet == "synonymes" and (x := next((x for x in lies if x["synonymes"]), None)):
        return f"{x['id']} ({x['nom']}) a un synonyme : {', '.join(x['synonymes'])}"
    if sujet == "historisation" and (a := next((a for a in ici if a["figee"]), None)):
        return f"{a['id']} ({a['nom']}) est figée"
    if sujet == "referentiels" and (a := next((a for a in ici if a.get("valeurs")), None)):
        return f"{a['id']} ({a['nom']}) a une liste de valeurs"
    if sujet == "suppression" and (l := next((l for l in c.liens if concept in (None, *(y["concept"] for y in l["cotes"]))), None)):
        return f"il est relié à un autre élément ({l['id']}), dont il faut dire le sort"
    concept_de = {a["id"]: a["concept"] for a in c.donnees}
    genre = {"suppression": "supprimer", "cycle_de_vie": "transition"}.get(sujet)
    for e in c.ecrans:
        for x in e["actions"]:
            if x["type"] == genre and concept in (None, x.get("concept") or concept_de.get(x.get("donnee"))):
                return f"le bouton « {x['libelle']} » de {e['id']} le permet"
    mots, texte = INDICES.get(sujet, (set(), None))
    for a in ici:
        if mots & set(plat(a["nom"]).split()):
            return f"{a['id']} ({a['nom']}) existe"
    cites = {s["ref"] for x in [*lies, *ici] for s in x["sources"]}
    for r in c.regles.values():
        if texte and (concept is None or r["id"] in cites) and re.search(texte, plat(r["enonce"])):
            return f"{r['id']} en parle : « {r['enonce'][:80]} »"
    return None


def refus(c: Contexte, serie: str, sujets: tuple[str, ...]) -> list[str]:
    """Hypothèses que l'outil n'a pas le droit de proposer, sujets qu'il n'a pas le droit d'écarter. `sujets` : les obligatoires."""
    pb, ecarts, justifies = [], [], {}
    noms = {x["id"]: x["nom"] for x in c.concepts}
    for q in (q for q in c.questions if q["serie"] == serie):
        if q["statut"] == "hypothese":
            if x := a_poser(q, c):
                pb.append(f"{q['id']} : ne peut pas être une hypothèse, {x} ; repasse-la en `ouverte`, retire `sources`, et pose-la : {q['question']}")
                continue
            if "sources" not in q and proposee(q):
                pb.append(f"{q['id']} : hypothèse sans `sources` ; cite ce qui l'appuie, ou écris [] pour dire qu'aucune source ne le dit")
            if vague(q.get("raison"), q["sujet"]):
                pb.append(f"{q['id']} : hypothèse sans vraie raison (« {q.get('raison') or ''} ») ; dis pourquoi cette valeur, avec un fait du projet")
        elif q["statut"] == "non_applicable":
            ecarts += _ecart(q, c, sujets, noms, justifies, serie)
        if x := _pas_vue(q, c):
            pb.append(f"{q['id']} : {x}")
    return pb + ecarts + (["sujets écartés à tort, ci-dessus : pose ces questions. Si l'utilisateur l'a déjà dit lui-même, même dans un ancien projet, "
                           "enregistre sa réponse en `repondue`"] if ecarts else [])


def _ecart(q: dict, c: Contexte, sujets: tuple[str, ...], noms: dict[str, str], justifies: dict[str, dict], serie: str) -> list[str]:
    if x := conflit(q, c):
        return [f"{q['id']} : ne s'écarte pas, {x} : {q['question']}"]
    pb, concernes = [], [i for i in q.get("concerne", []) if i in noms]
    if vague(q["justification"], q["sujet"], *(noms[i] for i in concernes)):
        pb.append(f"{q['id']} : sujet « {q['sujet']} » écarté sans vraie raison (« {q['justification']} ») ; dis ce qui, dans ce projet, le rend sans objet")
    autre = justifies.setdefault(plat(q["justification"]), q)
    if autre["sujet"] != q["sujet"]:
        pb.append(f"{q['id']} : même raison que {autre['id']} pour un autre sujet ; donne à chacun la sienne")
    if q["sujet"] in sujets:
        pb += [f"{q['id']} : le sujet « {q['sujet']} » ne s'écarte pas" + (f" pour {i} ({noms[i]})" if i else "") + f", {x}"
               for i in (concernes if q["sujet"] in PAR_CONCEPT and concernes else [None]) if (x := objet(q["sujet"], i, c))]
    elif q["sujet"] in TOUJOURS and (q.get("concerne") or not q.get("concernait")):     # sauf si tout ce qu'elle visait est abandonné
        pb.append(f"{q['id']} : le sujet « {q['sujet']} » ne s'écarte pas, {NE_S_ECARTENT_PAS[q['sujet']]}")
    elif q.get("concerne") and serie == "metier":
        pb.append(f"{q['id']} : seul un sujet obligatoire s'écarte ; « {q['sujet']} » porte sur {', '.join(q['concerne'])}")
    return pb


def _pas_vue(q: dict, c: Contexte) -> str | None:
    """Pourquoi une ligne acceptée, corrigée ou « je ne sais pas » n'est pas celle que l'utilisateur a vue."""
    if q["statut"] not in ("repondue", "hypothese") or not q.get("auteur"):
        return None
    vu, encore = c.presentees.get(q["id"]), "remets-la en `hypothese`, sans auteur, puis montre le tableau"
    if "sources" not in q:
        # Reposée autrement, c'est une autre question : la réponse est bien la sienne.
        return "c'était une hypothèse de l'outil, remets ses `sources` : l'utilisateur doit pouvoir le lire" if (
            vu and vu["question"] == q["question"] and q["sujet"] != "contradiction") else None
    if vu is None:
        return "retire `sources`, réservé aux hypothèses" if q["sujet"] == "contradiction" else (
            f"hypothèse acceptée sans avoir été présentée ; {encore}. Si tu l'as posée et que c'est sa réponse, retire `sources`")
    if any(vu.get(k) != q.get(k) for k in ("question", "raison", "sources")):
        return f"la question, sa raison ou ses sources ont changé depuis que l'utilisateur l'a vue ; {encore}"
    if changees := _changees(q, vu, c):
        return f"{', '.join(changees)} : changé depuis l'accord ; si l'utilisateur l'a demandé, nomme-le dans `reponse`, sinon {encore}"
    return None


def _changees(q: dict, vu: dict, c: Contexte) -> list[str]:
    """Données de la fiche qui n'ont plus la valeur montrée, sans correction de l'utilisateur ni preuve nouvelle."""
    corrections = plat(" ".join(x["reponse"] for x in c.questions if acceptee(x) and corrigee(x, c)))
    montrees, actuelles, out = vu.get("fiche", {}), _fiche(q, c), []
    for a in c.donnees:
        if a["id"] not in montrees and a["id"] not in actuelles:
            continue
        avant, preuves = montrees.get(a["id"], [None, []])
        neuves = [s for s in a["sources"] if s["ref"] not in (*preuves, q["id"])]
        if avant == _valeur(a) or any(c.par_id.get(s["ref"], {}).get("statut") == "repondue" if s["type"] == "question" else c.appui(s, q["id"]) for s in neuves):
            continue
        if not any(re.search(rf"\b{re.escape(plat(x))}\b", corrections) for x in (a["id"], a["nom"])):
            out.append(f"{a['id']} ({a['nom']})")
    return out


# --- présentation et accord ----------------------------------------------------------------
def fiche(q: dict, c: Contexte) -> list[dict]:
    """Données dont l'hypothèse fixe le type, la longueur, l'obligation ou la valeur par défaut : une ligne chacune.

    Celles qui citent la question, et celles du concept qu'aucune question de format ne couvre : sans cela, personne ne les verrait."""
    if q["sujet"] != "formats":
        return []
    formats = {x["id"] for x in c.questions if x["sujet"] == "formats"}
    return [a for a in c.donnees if not a["calculee"] and (q["id"] in (refs := {s["ref"] for s in a["sources"]})
                                                           or a["concept"] in q.get("concerne", []) and not refs & formats)]


def _valeur(a: dict) -> list:
    return [a.get(k) for k in ("nom", "type", "longueur", "precision", "echelle", "obligatoire", "defaut", "valeurs")]


def _fiche(q: dict, c: Contexte) -> dict[str, list]:
    """{donnée: [ce que sa ligne montre, ce qui la prouvait]}."""
    return {a["id"]: [_valeur(a), sorted({s["ref"] for s in a["sources"]})] for a in fiche(q, c)}


def _vue(q: dict, c: Contexte) -> dict:
    return {"question": q["question"], "reponse": q["reponse"], "raison": q.get("raison"), "sources": q.get("sources"), "fiche": _fiche(q, c)}


def presentee(q: dict, c: Contexte) -> bool:
    """L'utilisateur a eu cette ligne sous les yeux, telle quelle."""
    return c.presentees.get(q["id"]) == _vue(q, c)


def restantes(c: Contexte, serie: str) -> tuple[list[str], list[str]]:
    """(à présenter, déjà présentées et sans réponse)."""
    ids = [q for q in c.questions if q["serie"] == serie and proposee(q)]
    vues = [q["id"] for q in ids if presentee(q, c)]
    return [q["id"] for q in ids if q["id"] not in vues], vues


def a_accepter(projet: Path, c: Contexte, serie: str) -> list[str]:
    neuves, vues = restantes(c, serie)
    pb = [f"{len(neuves)} hypothèse(s) à présenter en un seul tableau, après les questions : python .sddm/moteur/projet.py questionnaire {projet.name} "
          f"({', '.join(neuves)})"] if neuves else []
    return pb + ([f"{len(vues)} hypothèse(s) présentées, en attente de l'accord ou de la correction de l'utilisateur : {', '.join(vues)}"] if vues else [])


def ecartes(c: Contexte) -> list[str]:
    noms = {x["id"]: x["nom"] for x in c.concepts}
    return [f"{q['id']} {q['sujet']}" + (f" ({', '.join(noms[i] for i in q['concerne'] if i in noms)})" if any(i in noms for i in q.get("concerne", [])) else "")
            + f" : {q['justification']}" for q in c.questions if ecartee(q)]


def noter(projet: Path, c: Contexte) -> list[str]:
    """Garde dans sceaux.json ce que le tableau montre : une ligne changée ensuite se présente de nouveau."""
    from moteur.versions import deposer
    vues = {q["id"]: _vue(q, c) for q in c.questions if proposee(q)}
    if vues and {**c.presentees, **vues} != c.presentees:
        s = charger(projet, "sceaux") or {"remarques": [], "vu": {}}
        try:
            deposer(projet / "modele" / "sceaux.json", {**s, "hypotheses": {**c.presentees, **vues}})
        except OSError as exc:
            raise ErreurProjet(f"présentation non enregistrée ({exc.strerror}) : relance la commande") from exc
    return list(vues)


def corrigee(q: dict, c: Contexte) -> str | None:
    """Ce que l'outil proposait, si l'utilisateur a répondu autre chose."""
    vu = c.presentees.get(q["id"])
    return vu["reponse"] if vu and vu["reponse"] != q["reponse"] else None


def source_lisible(q: dict, ref=str) -> str:
    return " ; ".join(ref(s["ref"]) + (f" : « {s['citation']} »" if s.get("citation") else "") for s in q.get("sources") or []) or "aucune source"
