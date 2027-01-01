"""Le texte cité dit-il la même chose que le modèle ? Sans IA, et seulement ce qui se compare sans juger.

`controles` prouve qu'une citation existe ; ici on regarde de quoi elle parle. Une quantité écrite noir sur blanc (« un seul client ») et contraire au
modèle, une preuve qui ne nomme aucun des objets reliés, une donnée rangée loin de l'objet qu'elle décrit. Tout le reste demande un jugement, et revient
au relecteur (`relecture`), à qui ce module donne aussi les phrases que rien ne reprend.
"""
from __future__ import annotations

import re
from pathlib import Path

from moteur import conversion, controles
from moteur.commun import charger, parcours

# « Un seul prêt en cours », « un seul vélo par jour » : la limite ne vaut pas pour toute la vie de l'élément.
PASSAGER = re.compile(r"\b(en cours|a la fois|en meme temps|simultane\w*|au meme moment|actuel\w*|actifs?|actives?|ouverte?s?|par (jour|mois|an|annee|semaine|trimestre|saison|date|periode)|"
                      r"a une date|a un instant|le meme jour|non rendue?s?)\b")
NEGATION = re.compile(r"\b(ne|n'\w*|jamais|aucune?|interdit\w*|impossible|pas)\b")
UN_SEUL = r"(?:une? (?:et )?(?:une? )?seule?(?: et meme| et unique)?|au plus une?|au maximum une?|exactement une?|une? et une? seule?)"
PLUSIEURS = r"(?:plusieurs|une? ou plusieurs|au moins (?:deux|trois|2|3))"
AU_MOINS_UN = r"(?:au moins (?:une?|deux|trois|[1-9]\d*)|une? ou plusieurs)"
MOTS_MIN = 4
TECHNIQUE = re.compile(r"cl[eé] (technique|[eé]trang[eè]re)|num[eé]ro technique", re.I)
VIDES = {"de", "du", "des", "la", "le", "les", "un", "une", "et", "ou", "en", "au", "aux", "par", "pour", "sur", "dans", "l", "d", "a"}


def controler(projet: Path) -> list[str]:
    if parcours(projet) != 2:
        return []
    l = Lecteur(projet)
    return l.cardinalites() + l.preuves() + l.places()


def _plat(texte: str) -> str:
    return re.sub(r"\s+", " ", controles.sans_accents(texte).replace("’", "'")).strip().lower()


def _terme(nom: str) -> str | None:
    """« Vélo loué » -> un motif qui reconnaît « vélos loués ». Les mots courts et les liaisons ne comptent pas."""
    mots = [m for m in re.findall(r"[a-z0-9]+", _plat(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", nom).replace("_", " "))) if m not in VIDES]
    if not mots:
        return None
    return r"\b" + r"[\s'-]+(?:(?:de|du|des|d|la|le|l|a|au|en)[\s'-]+)*".join(re.escape(re.sub(r"(?:aux|eaux|s|x|e|es)$", "", m) if len(m) > 4 else m) + FIN for m in mots) + r"\b"


FIN = r"(?:s|x|e|es|ux|aux)?"


def phrases(texte: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.!?;:])\s+|\n+|\s;\s", texte) if x.strip()]


class Lecteur:
    def __init__(self, projet: Path) -> None:
        f = {n: charger(projet, n) for n in ("dictionnaire", "regles", "mcd", "questions")}
        self.mcd, self.dico = f["mcd"], f["dictionnaire"]
        self.regles = {r["id"]: r for r in f["regles"]["regles"]}
        self.questions = {q["id"]: q for q in f["questions"]["questions"]}
        self.fermees = {q.get("alerte") for q in f["questions"]["questions"] if q["statut"] != "ouverte"}
        self.ents = {e["id"]: e for e in self.mcd["entites"]}
        concepts = {c["id"]: c for c in self.dico["concepts"]}
        self.termes = {}
        for i, e in self.ents.items():
            c = concepts.get(e.get("concept"), {})
            self.termes[i] = [t for n in dict.fromkeys([e["nom"], c.get("nom", ""), *c.get("synonymes", [])]) if n and (t := _terme(n))]

    def parle(self, i: str, texte: str) -> bool:
        return any(re.search(t, texte) for t in self.termes[i])

    def dits(self, sources: list[dict]) -> tuple[list[str], bool]:
        """(passages cités, directement ou par une règle ; une décision de l'utilisateur est-elle dans le lot ?)."""
        textes, decide = [], False
        for s in sources:
            r = self.regles.get(s["ref"])
            siennes = [s, *(r["sources"] if r else [])]
            decide = decide or any(x["ref"] in self.questions for x in siennes)
            textes += [x["citation"] for x in siennes if x.get("citation")] + ([r["enonce"]] if r else [])
        return list(dict.fromkeys(textes)), decide

    def cardinalites(self) -> list[str]:
        """« Un contrat est signé par un seul client » contre une patte CONTRAT à « n »."""
        out = []
        for r in self.mcd["associations"]:
            p = r["pattes"]
            if len(p) != 2 or p[0]["entite"] == p[1]["entite"]:
                continue
            textes, decide = self.dits([*(r.get("sources") or []), *(s for x in p for s in x.get("sources") or [])])
            if decide:          # l'utilisateur a pu changer la règle écrite
                continue
            for ici, autre in (p, p[::-1]):
                code = f"LECTURE:{r['id']}:{ici['entite']}"
                if code in self.fermees:
                    continue
                for phrase in (y for t in textes for y in phrases(t)):
                    if faux := self._contraire(ici, autre, _plat(phrase)):
                        out.append(f"{code} : {r['nom']}, côté {self.ents[ici['entite']]['nom']}, le modèle dit {ici['min']},{ici['max']}, et le texte cité dit {faux} : « {phrase[:140]} ». "
                                   f"Corrige la patte, ou écris une question, sujet `cardinalite`, `alerte` {code}")
                        break
        return out

    def _contraire(self, ici: dict, autre: dict, t: str) -> str | None:
        if PASSAGER.search(t):
            return None
        sujets, objets = ([x.removeprefix(r"\b") for x in self.termes[i["entite"]]] for i in (ici, autre))
        for s in sujets:
            for o in objets:
                if s == o:
                    continue
                if ici["max"] == "n" and re.search(rf"\b{UN_SEUL} {o}", t) and re.search(rf"\b{s}", t):
                    return "un seul"
                m = re.search(rf"\b(?:une?|chaque|tout|toute|le|la|l') ?{s}(?P<suite>.*)", t)
                suite = re.split(r"\b(?:chaque|pas|jamais|sans|aucune?|ne|sauf)\b", m["suite"])[0] if m else ""
                if ici["max"] == "1" and re.search(rf"\b{PLUSIEURS} {o}", suite) and not re.search(r"\bpar plusieurs\b", suite):
                    return "plusieurs"
                if ici["min"] == 0 and re.search(rf"\b{AU_MOINS_UN} {o}", suite):
                    return "au moins un"
        return None

    def preuves(self) -> list[str]:
        """Une preuve qui ne nomme aucun des objets reliés prouve autre chose."""
        out = []
        for r in self.mcd["associations"]:
            for x in r["pattes"]:
                textes, decide = self.dits(x.get("sources") or [])
                if textes and not decide and not any(self.parle(y["entite"], _plat(t)) for y in r["pattes"] for t in textes):
                    noms = ", ".join(self.ents[y["entite"]]["nom"] for y in r["pattes"])
                    out.append(f"{r['id']} {r['nom']}, côté {self.ents[x['entite']]['nom']} : la preuve citée ne parle ni de l'un ni de l'autre ({noms}) : « {textes[0][:100]} ». "
                               "Cite le passage qui parle de ce lien, ou une hypothèse ; si le document emploie un autre mot, ajoute-le aux `synonymes` du concept")
        return out

    def places(self) -> list[str]:
        """Une donnée que le dictionnaire décrit comme celle d'un objet, et que le modèle range dans un autre."""
        entite = {e["concept"]: e["id"] for e in self.mcd["entites"] if e.get("concept")}
        noms = {c["id"]: c["nom"] for c in self.dico["concepts"]}
        out, donnees = [], {a["id"]: a for a in self.dico["donnees"]}
        for e in self.mcd["entites"]:
            for i in e["attributs"]:
                a = donnees.get(i)
                if a and not a["figee"] and a["concept"] in entite and entite[a["concept"]] != e["id"]:
                    out.append(f"{i} ({a['nom']}) : le dictionnaire en fait une donnée de « {noms.get(a['concept'], a['concept'])} », et le modèle la range dans {e['nom']}. "
                               "Corrige son `concept` et sa dépendance, ou sa place")
        return out


# --- ce que l'agent a décidé sans poser de question ------------------------------------------------------
def choix_discrets(projet: Path) -> list[str]:
    """À dire avant l'accord : une règle interprétée, une table abandonnée, une réponse que l'agent attribue à l'utilisateur."""
    if parcours(projet) != 2:
        return []
    regles, dico, questions = (charger(projet, n) for n in ("regles", "dictionnaire", "questions"))
    out = [f"{r['id']} comprise ainsi, à confirmer : {r['compris']} (le document dit : {r['enonce']})" for r in regles["regles"]
           if r.get("compris") and _plat(r["compris"]).rstrip(".") != _plat(r["enonce"]).rstrip(".")]
    legacy = {s["id"] for s in charger(projet, "cadrage")["sources"] if s["nature"].endswith("legacy")}
    out += [f"non repris de l'existant : {i['element']} ({i['raison']})" for i in dico.get("ignores", []) if i["source"] in legacy and not TECHNIQUE.search(i["raison"])]
    return out + [f"noté comme dit par vous, sans question posée : {q['question']} → {q['reponse']}" for q in questions["questions"]
                  if q.get("origine") == "utilisateur" and q["statut"] == "repondue" and q.get("reponse")]


# --- ce que les documents disent et que rien ne reprend ------------------------------------------------
def _citations(x: object) -> list[str]:
    if isinstance(x, list):
        return [c for y in x for c in _citations(y)]
    if not isinstance(x, dict):
        return []
    return [x[k] for k in ("citation", "element") if isinstance(x.get(k), str)] + [c for y in x.values() for c in _citations(y)]


def _triees(x: list) -> list[str]:
    """Les plus longues d'abord : une courte ne coupe pas celle qui la contient."""
    return sorted({y for c in _citations(x) if len(y := _plat(c)) > 3}, key=len, reverse=True)


def _reste(phrase: str, cites: list[str]) -> list[str]:
    """Ce qu'aucune citation ne couvre, morceau par morceau."""
    reste = entier = _plat(re.sub(r"~~.*?~~", " ", phrase))
    for c in cites:
        if c in reste:
            reste = reste.replace(c, " | ")
        elif len(entier) > 20 and entier.strip(" .;:-*#") in c:
            return []
    return re.split(r"\||,", reste)


def sans_reprise(projet: Path) -> list[str]:
    """Chaque phrase d'un document que rien ne reprend, en tout ou en partie. Une donnée qui la cite ne garde pas l'exigence : « le numéro ne change jamais »
    se perdrait derrière « numéro ». Laquelle compte ? C'est un jugement : le relecteur trie, le moteur n'en oublie aucune."""
    lus = {n: charger(projet, n) or {} for n in ("dictionnaire", "regles", "questions")}
    cites, out = _triees([lus["regles"], lus["questions"], lus["dictionnaire"].get("ignores", []), lus["dictionnaire"].get("dependances", [])]), []
    for s in charger(projet, "cadrage")["sources"]:
        if s["nature"] not in ("regle", "document") or (texte := _prose(projet, s["chemin"])) is None:
            continue
        for phrase in phrases(texte):
            if len(re.findall(r"[a-z]{2,}", " ".join(_reste(phrase, cites)))) >= MOTS_MIN:
                out.append(f"{s['id']} « {' '.join(phrase.strip(' -*#').split())} »")
    return out


def _prose(projet: Path, chemin: str) -> str | None:
    """Le texte d'un document écrit. Un tableau, un script ou un écran ne sont pas des phrases."""
    ext = Path(chemin).suffix.lower()
    if ext in (".csv", ".xlsx", ".sql", ".html", ".htm", ".json", ".xml"):
        return None
    if conversion.a_convertir(projet / chemin):
        try:
            texte = conversion.texte_converti(projet, chemin)
        except (OSError, KeyError):
            return None
    elif ext in conversion.TEXTES:
        texte = conversion.texte_brut(projet / chemin)
    else:
        return None
    return "\n".join(l for l in texte.splitlines() if not l.lstrip().startswith(("|", "#", "<!--", "```")))
