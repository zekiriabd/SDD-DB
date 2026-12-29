"""Dossier de conception lisible, pour le métier et les chefs de projet. Sans IA, et sans rien décider.

Il se produit à toute étape : ce qui n'existe pas encore est annoncé comme tel. Il relit les fichiers du modèle
et ne sert jamais d'entrée au moteur.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from moteur import calcul, coherence, controles, dessin, dialectes, dossier_documents, droits, ecrans, generation, hypotheses, index, lectures, lectures_sql, liens, mld, notation, preuves, valeurs
from moteur.commun import DOCUMENTS, FONCTIONS, ErreurProjet, a_approuver, charger, empreintes, methode

NON_ETABLI = "Pas encore établi."
A_DECIDER = "à décider"
ID = re.compile(r"\b(?:ATT|ENT|REL|RG|CTR|CPT|LIE|ECR|SPE|Q|SRC|REM|CAS|LEC)-\d{3,}\b")
COURT = 70      # au-delà, un libellé rappelé à côté d'un identifiant est coupé ; le texte entier est dans sa section
FICHIERS = ("cadrage", "dictionnaire", "ecrans", "regles", "questions", "relecture", "mcd", "exemples", "decisions")
NATURES = {"regle": "règles de gestion", "document": "document", "ecran-cible": "maquette de la future application",
           "ecran-legacy": "application actuelle", "base-legacy": "base de données actuelle"}
TYPES = {"texte": "texte", "entier": "nombre entier", "grand_entier": "grand nombre entier", "flottant": "nombre approché", "json": "document JSON",
         "date_heure_fuseau": "date et heure avec fuseau", "decimal": "nombre décimal", "booleen": "oui ou non", "date": "date",
         "date_heure": "date et heure", "heure": "heure", "uuid": "identifiant universel (UUID)", "binaire": "fichier"}
DESTINATIONS = {"cardinalite": "par les liens du modèle", "not_null": "donnée obligatoire", "unique": "valeur unique",
                "check": "valeurs contrôlées par la base", "cle_etrangere": "lien vérifié par la base",
                "trigger": "contrôle automatique de la base", "application": "dans l'application, pas dans la base"}
CLES = {"int_auto": "numéro automatique (INT)", "bigint_auto": "grand numéro automatique (BIGINT)",
        "uuid": "identifiant universel (UUID)", "mixte": "grand numéro automatique, et un UUID visible à l'extérieur",
        "natif": "identifiant créé par la base", "metier": "l'identifiant du métier, qui ne change jamais"}
NOMS = {"snake_case": "ligne_commande", "PascalCase": "LigneCommande", "camelCase": "ligneCommande"}
CLASSEMENTS = {"sensible": "seulement s'ils sont identiques", "insensible_casse": "majuscules et minuscules confondues",
               "insensible_casse_accents": "majuscules, minuscules et accents confondus"}
MOTEURS = {"sqlserver": "SQL Server", "postgresql": "PostgreSQL", "mysql": "MySQL", "oracle": "Oracle", **dialectes.NOSQL}
CRITERES = {"volumes": "Volumes", "acces_simultanes": "Accès simultanés", "hebergement": "Hébergement",
            "competences": "Compétences de l'équipe", "autre": "Autre critère"}
OPERATEURS = {"<": "inférieur à", "<=": "inférieur ou égal à", "=": "égal à", "<>": "différent de",
              ">=": "supérieur ou égal à", ">": "supérieur à"}


# --- mise en forme -------------------------------------------------------------
def cellule(x: Any) -> str:
    """Texte libre rendu tel quel par un lecteur Markdown, sur une ligne."""
    return re.sub(r"([|<*`])", r"\\\1", " ".join(str(x).split()))


def tableau(titres: tuple[str, ...], lignes: list[tuple]) -> list[str]:
    return ["| " + " | ".join(titres) + " |", "|" + "---|" * len(titres),
            *("| " + " | ".join(cellule(c) for c in ligne) + " |" for ligne in lignes), ""]


def jour(iso: str | None) -> str:
    """Date en français ; un texte qui n'est pas une date est rendu tel quel."""
    try:
        d = datetime.fromisoformat(iso or "")
    except ValueError:
        return iso or "date non enregistrée"
    return d.strftime("%d/%m/%Y" + (" à %H:%M" if len(iso) > 10 else ""))


def valeur(v: Any) -> str:
    if isinstance(v, dict):
        return FONCTIONS[v["fonction"]]
    if isinstance(v, bool):
        return "oui" if v else "non"
    return str(v).replace(".", ",") if isinstance(v, float) else str(v)


def type_lisible(a: dict) -> str:
    if a["type"] is None:
        return A_DECIDER
    t, n, pr, ec = TYPES[a["type"]], a.get("longueur"), a.get("precision"), a.get("echelle")
    if a["type"] == "texte" and n:
        return f"{t} ({n} caractères au plus)"
    return f"{t} ({pr} chiffres dont {ec or 0} après la virgule)" if a["type"] == "decimal" and pr else t


def nature(a: dict) -> list[str]:
    """Ce qui caractérise une donnée, en clair. Montré ici et au moment de valider le dictionnaire."""
    notes = []
    if a["calculee"]:
        notes.append("calculée" + (f" : {a['formule']}" if a.get("formule") else "")
                     + (f" ; calcul : {calcul.lisible(a['calcul'])}" if a.get("calcul") else ""))
    if a["figee"]:
        notes.append("figée" + (f" : {a['fige_quand']}" if a.get("fige_quand") else ""))
    if a["donnee_personnelle"]:
        notes.append("donnée personnelle")
    return notes + [f"{mot} : {a[k]}" for k, mot in (("format", "format"), ("unite", "unité"), ("exemple", "exemple")) if a.get(k)]


# --- lecture du projet -----------------------------------------------------------
class Projet:
    """Fichiers du modèle, libellé de chaque identifiant, et ce que chaque réponse ou règle justifie."""

    def __init__(self, projet: Path) -> None:
        self.chemin, self.defauts, self.image = projet, {}, None
        self.f = {n: self._lire(n) for n in FICHIERS}
        self.approbations = self._lire("approbations") or {}
        dico, mcd = self.f["dictionnaire"] or {}, self.f["mcd"] or {}
        self.concepts, self.donnees = dico.get("concepts", []), dico.get("donnees", [])
        self.regles = (self.f["regles"] or {}).get("regles", [])
        self.questions = (self.f["questions"] or {}).get("questions", [])
        self.remarques = (self.f["relecture"] or {}).get("remarques", [])
        self.entites, self.associations = mcd.get("entites", []), mcd.get("associations", [])
        self.contraintes, self.specialisations = mcd.get("contraintes", []), mcd.get("specialisations", [])
        self.cas = (self.f["exemples"] or {}).get("cas", [])
        self.lectures = (self.f["exemples"] or {}).get("lectures", [])
        self.att = {a["id"]: a for a in self.donnees}
        self.porteurs = {a: x["id"] for x in self.entites + self.associations for a in x["attributs"]}
        self.noms = {x["id"]: x["nom"] for x in self.concepts + self.donnees + self.entites + self.associations}
        self.noms |= {s["id"]: s["chemin"].removeprefix("entrees/") for s in (self.f["cadrage"] or {}).get("sources", [])}
        self.noms |= {r["id"]: r["enonce"] for r in self.regles} | {q["id"]: q["question"] for q in self.questions}
        self.noms |= {c["id"]: c["phrase"] for c in self.cas} | {r["id"]: r["constat"] for r in self.remarques}
        self.noms |= {s["id"]: s.get("nom") or f"sous-types de {self.noms.get(s['parent'], s['parent'])}" for s in self.specialisations}
        self.noms |= {c["id"]: self.contrainte(c) for c in self.contraintes} | {l["id"]: l["phrase"] for l in self.lectures}
        self.ecrans = (self.f["ecrans"] or {}).get("ecrans", [])
        self.noms |= {e["id"]: e["titre"] for e in self.ecrans}
        liens_ = dico.get("liens", [])
        self.noms |= {l["id"]: liens.phrases(dico, l)[0] for l in liens_}
        # Règle ou question -> éléments qui la citent comme preuve.
        self.cite_par: dict[str, list[str]] = {}
        for x in (self.concepts + self.donnees + liens_ + self.regles + self.entites + self.associations + self.specialisations + self.contraintes + self.cas + self.lectures):
            preuves = [s["ref"] for y in (x, *x.get("pattes", []), *x.get("cotes", [])) for s in y.get("sources") or []] + x.get("justifie_par", [])
            preuves += [x["source"]] if isinstance(x.get("source"), str) else []
            for ref in dict.fromkeys(preuves):
                self.cite_par.setdefault(ref, []).append(x["id"])
        self.nosql = (self.f["cadrage"] or {}).get("type_base") == "nosql"
        self.famille = (self.f["cadrage"] or {}).get("famille")
        self.documents = self.nosql and self.famille in DOCUMENTS
        self.resultat, self.mpd, self.perime = self._schema_physique()

    def _lire(self, nom: str) -> Any:
        """Contenu utilisable, ou None. Un fichier en cours de correction est signalé, jamais montré à moitié."""
        try:
            contenu = charger(self.chemin, nom)
        except ErreurProjet as exc:
            self.defauts[nom] = str(exc)
            return None
        if contenu is not None and nom in FICHIERS and (pb := controles.schema(nom, contenu)):
            self.defauts[nom] = pb[0]
            return None
        return contenu

    def _schema_physique(self) -> tuple[dict | None, dict | None, bool]:
        """(résultat, schéma, périmé ?). Un schéma d'un ancien modèle n'est pas montré : il tromperait."""
        fichier = self.chemin / "sortie" / "resultat.json"
        if self.defauts or not fichier.is_file():
            return None, None, fichier.is_file()
        r = generation.resultat(self.chemin)
        mpd = charger(self.chemin, "mpd-documents" if self.documents else "mpd-relationnel") if r else None
        return r, mpd, mpd is None

    def dessinable(self) -> bool:
        return not self.defauts and all(self.f[n] for n in ("cadrage", "dictionnaire", "regles", "questions", "mcd")) \
            and not controles.mcd(self.chemin)

    def absent(self, *fichiers: str) -> str | None:
        """Pourquoi une section n'a pas de matière, ou None si elle en a."""
        for n in fichiers:
            if n in self.defauts:
                return f"Contenu à corriger avant de pouvoir être présenté : {cellule(self.defauts[n])}"
            if self.f[n] is None:
                return NON_ETABLI
        return None

    # --- libellés ---
    def court(self, i: str) -> str:
        t = " ".join(self.noms[i].split())
        return t if len(t) <= COURT else t[:COURT - 1].rstrip() + "…"

    def ref(self, i: str) -> str:
        i, _, cote = i.partition("/")       # REL-001/rôle : un seul côté du lien
        return (f"{i} « {self.court(i)} »" if i in self.noms else f"{i} (introuvable)") + (f", côté {self.noms.get(cote, cote)}" if cote else "")

    def plein(self, i: str) -> str:
        """Identifiant et texte entier, là où l'élément est présenté."""
        return f"{i} : {self.libre(self.noms[i])}"

    def refs(self, ids: list[str], vide: str = "—") -> str:
        return ", ".join(self.ref(i) for i in dict.fromkeys(ids)) or vide

    def libre(self, texte: str | None, vide: str = "—") -> str:
        """Texte libre : chaque identifiant cité y reçoit son libellé, sauf si l'auteur l'a déjà écrit."""
        def nommer(m: re.Match) -> str:
            i = m[0]
            suite = texte[m.end():].lstrip(" :«(\u00a0").casefold()
            deja = i in self.noms and suite.startswith((self.noms[i].casefold(), self.court(i).casefold()))
            return i if deja or i not in self.noms else self.ref(i)
        return ID.sub(nommer, texte) if texte else vide

    def preuves(self, x: dict) -> str:
        return self.refs([s["ref"] for s in x.get("sources") or []])

    def _vise(self, c: dict) -> str:
        """Côté dont un maximum chiffré compte les liens."""
        r = next((r for r in self.associations if r["id"] == c["association"]), None)
        cotes = [x for x in (mld.visees(r) if r else []) if not c.get("patte") or mld.designe(x, c["patte"])]
        return (cotes[0].get("role") or cotes[0]["entite"]) if len(cotes) == 1 else c.get("patte") or "élément"

    def contrainte(self, c: dict) -> str:
        """Une contrainte du modèle, en une phrase."""
        def nom(i: str) -> str:
            return self.noms.get(i, i)

        def liste(v: list) -> str:
            return ", ".join(f"« {valeur(x)} »" for x in v)

        def element(ref: str) -> str:
            rel, _, patte = ref.partition("/")
            return nom(rel) + (f" ({nom(patte)})" if patte else "")

        def si(x: dict) -> str:
            suite = f"vaut {liste(x['valeurs'])}" if "valeurs" in x else "est vide" if x["vide"] else "est rempli"
            return f"quand {nom(x['attribut'])} {suite}"

        def situe(i: str) -> str:
            return nom(i) + (f" ({nom(self.porteurs[i])})" if i in self.porteurs else "")
        t = c["type"]
        if t == "valeurs":
            return f"{nom(c['attribut'])} : une valeur parmi {liste(c['valeurs'])}"
        if t == "intervalle":
            bornes = []
            if c["min"] is not None:
                bornes.append(("plus de " if c.get("min_exclu") else "au moins ") + valeur(c["min"]))
            if c["max"] is not None:
                bornes.append(("moins de " if c.get("max_exclu") else "au plus ") + valeur(c["max"]))
            return f"{nom(c['attribut'])} : {' et '.join(bornes) or 'sans limite'}"
        if t == "comparaison":
            return f"{nom(c['gauche'])} {OPERATEURS[c['operateur']]} {nom(c['droite'])}"
        if t == "unique":
            return f"jamais deux fois la même valeur pour {' + '.join(map(element, c['attributs']))}" + (
                f", {si(c['si'])}" if "si" in c else "")
        if t == "condition":
            return f"{si(c['si'])} : " + " ; ".join(f"{', '.join(map(nom, c[k]))} {mot}" for k, mot in (
                ("obligatoires", "obligatoire"), ("vides", "sans valeur")) if k in c)
        if t == "exclusion":
            return f"{', '.join(map(nom, c['elements']))} : " + {
                "au_plus_un": "jamais deux à la fois", "au_moins_un": "au moins un des deux" if len(c["elements"]) == 2 else "au moins un",
                "exactement_un": "un et un seul"}[c["mode"]]
        if t == "format":
            return f"{nom(c['attribut'])} : de la forme {' ou '.join(c['modeles'])}"
        if t == "maximum":
            return f"{nom(c['association'])} : au plus {c['max']} liens par {nom(self._vise(c))}" + (f", {si(c['si'])}" if "si" in c else "")
        if t == "transitions":
            interdits = "".join(f" ; passage à « {x['vers']} » interdit si {situe(x['attribut'])} vaut {liste(x['valeurs'])}"
                                for x in c.get("interdit_si", []))
            return (f"{nom(c['attribut'])} : commence à {liste(c['initiales'])}, puis "
                    + (", ".join(f"« {a} » → « {b} »" for a, b in c["transitions"]) or "ne change plus") + interdits)
        sauf = f", sauf {', '.join(map(nom, c['sauf']))}" if c.get("sauf") else ""
        return f"{nom(c['cible'])} n'est plus modifiable quand {situe(c['attribut'])} vaut {liste(c['valeurs'])}{sauf}"

    # --- questions ---
    def concepts_de(self, q: dict) -> list[str]:
        """Concepts d'une question : ceux qu'elle déclare, sinon ceux des éléments qui citent sa réponse."""
        def des(ids: list[str]) -> set[str]:
            return {self.att[i]["concept"] if i in self.att else i for i in ids}
        ids = des(q.get("concerne", []))
        connus = [c["id"] for c in self.concepts]
        return [i for i in connus if i in ids] or [i for i in connus if i in des(self.cite_par.get(q["id"], []))]

    def par_concept(self, questions: list[dict]) -> dict[str, list[dict]]:
        """{titre du groupe: questions}, dans l'ordre des concepts, puis ce qui est commun."""
        groupes: dict[str, list[dict]] = {c["id"]: [] for c in self.concepts} | {"plusieurs": [], "": []}
        for q in questions:
            ids = self.concepts_de(q)
            groupes[ids[0] if len(ids) == 1 else "plusieurs" if ids else ""].append(q)
        titres = {"plusieurs": "Plusieurs concepts", "": "Tout le projet"}
        out: dict[str, list[dict]] = {}
        for i, l in groupes.items():
            if l:
                out.setdefault(titres.get(i) or self.noms[i], []).extend(l)
        return out


# --- sections --------------------------------------------------------------------
def _objectif(p: Projet) -> list[str]:
    c = p.f["cadrage"]
    base = {"relationnelle": "relationnelle (tables)", "nosql": "NoSQL"}[c["type_base"]]
    L = [f"- **Objectif** : {cellule(p.libre(c['objectif']))}",
         f"- **Hors périmètre** : {cellule(p.libre(c['hors_perimetre'], 'non précisé'))}",
         f"- **Type de base** : {base}" + (f", famille : {dossier_documents.FAMILLES[c['famille']]}" if c.get("famille") else ""), f"- **Méthode** : {notation.MOTS[c['methode']]['nom']}"]
    if c["moteur_evoque"]:
        L.append(f"- **Moteur évoqué au départ** : {cellule(c['moteur_evoque'])}")
    L += ["", "Documents étudiés :", ""] + tableau(
        ("Document", "Nature"), [(p.ref(s["id"]), NATURES[s["nature"]]) for s in c["sources"]])
    if ignores := (p.f["dictionnaire"] or {}).get("ignores"):
        L += ["Vu dans les documents, mais volontairement laissé de côté :", ""] + tableau(
            ("Élément", "Document", "Raison"), [(p.libre(i["element"]), p.ref(i["source"]), p.libre(i["raison"])) for i in ignores])
    return L


def _glossaire(p: Projet) -> list[str]:
    return tableau(("Concept", "Définition", "Autres mots employés", "D'après"),
                   [(p.ref(c["id"]), p.libre(c["definition"]), ", ".join(c["synonymes"]) or "—", p.preuves(c)) for c in p.concepts]) + _liens(p)


def _liens(p: Projet) -> list[str]:
    d = p.f["dictionnaire"] or {}
    return ["", "### Liens entre ces éléments", "", *(f"- {l['id']} : {x}" for l in d["liens"] for x in liens.phrases(d, l))
            ] if d.get("liens") else []


def _ecrans(p: Projet) -> list[str]:
    if not p.ecrans:
        return ["Aucun écran fourni."]
    dico = p.f["dictionnaire"]
    m = ecrans.matrice(p.ecrans, dico)
    L = ["C : créer, L : lire, M : modifier, S : supprimer.", "",
         *tableau(("Écran", *(cellule(c["nom"]) for c in p.concepts)),
                  [(p.ref(e["id"]), *(m.get((e["id"], c["id"]), "") for c in p.concepts)) for e in p.ecrans])]
    if absents := ecrans.jamais_crees(p.ecrans, dico):
        L += ["", f"Créés par aucun écran fourni : {p.refs(absents)}. Référentiel, reprise de données, ou écran manquant ?"]
    for e in p.ecrans:
        L += ["", f"### {cellule(e['titre'])}", "", f"{e['role']} Utilisé par : {', '.join(e['acteurs']) or 'non précisé'}. D'après {p.ref(e['source'])}.", "",
              *tableau(("Champ", "Contrôle", "Obligatoire", "Devient", "Reprise"), [
                  (cellule(c["libelle"]), c["controle"], {True: "oui", False: "non", None: A_DECIDER}[c["obligatoire"]],
                   cellule(ecrans.destination(c, p.att)), c.get("reprise") or "—") for c in e["champs"]])]
    return L


def _notes(a: dict) -> str:
    notes = [f"valeurs possibles : {', '.join(a['valeurs'])}"] if a.get("valeurs") else []
    return " ; ".join(notes + nature(a)) or "—"


def _dictionnaire(p: Projet) -> list[str]:
    L, connus = [], {c["id"] for c in p.concepts}
    groupes = [(c["nom"], [a for a in p.donnees if a["concept"] == c["id"]]) for c in p.concepts]
    groupes += [("Concept introuvable", x)] if (x := [a for a in p.donnees if a["concept"] not in connus]) else []
    for nom, donnees in groupes:
        L += [f"### {cellule(nom)}", ""]
        L += tableau(("Donnée", "Définition", "Type", "Obligatoire", "Valeur par défaut", "Précisions", "D'après"), [
            (p.ref(a["id"]), p.libre(a["definition"]), type_lisible(a),
             {None: A_DECIDER, True: "oui", False: "non"}[a["obligatoire"]],
             "aucune" if a["defaut"] is None else valeur(a["defaut"]), p.libre(_notes(a)), p.preuves(a))
            for a in donnees]) if donnees else ["Aucune donnée.", ""]
    if deps := (p.f["dictionnaire"] or {}).get("dependances"):
        L += ["### Ce qu'une donnée permet de connaître", ""] + [
            f"- {x['id']} : {p.refs(x['determinant'])} suffit à connaître {p.refs(x['determine'])}" for x in deps] + [""]
    return L


def _modele(p: Projet) -> list[str]:
    L = [f"![Dessin du modèle]({p.image})", ""] if p.image else []

    def identifie(e: dict) -> str:
        i = e["identifiant"]
        noms = [p.noms.get(a, a) for a in i["attributs"]]
        if parents := i.get("relatif_a"):
            return " + ".join([*noms, *(f"son {p.noms.get(x, x)}" for x in parents)])
        if i["nature"] == "herite":
            return "l'identifiant de " + ", ".join(p.noms.get(s["parent"], s["parent"]) for s in p.specialisations if e["id"] in s["enfants"])
        return " + ".join(noms) or "un numéro technique"
    L += tableau(("Élément", "Définition", "Identifié par", "Données"), [
        (p.ref(e["id"]), p.libre(e["definition"]), identifie(e), ", ".join(p.noms.get(a, a) for a in e["attributs"]) or "—")
        for e in p.entites])
    noms = {e["id"] for e in p.entites}
    if any(x["entite"] not in noms for r in p.associations for x in r["pattes"]) or any(
            i not in noms for s in p.specialisations for i in (s["parent"], *s["enfants"])):
        return L + ["Liens à corriger : l'un d'eux désigne un élément qui n'existe pas.", ""]
    lignes = [(p.ref(r["id"]), " ".join(f"{x[:1].upper()}{x[1:]}." for x in (s.removeprefix(f"{r['nom']} : ") for s in notation.lecture(
        {"entites": p.entites, "associations": [r]}))), " ; ".join(r.get("phrases") or ["—"]), ", ".join(
        p.noms.get(a, a) for a in r["attributs"]) or "—") for r in p.associations]
    if p.specialisations:
        L += ["Sous-types :", ""] + [f"- {p.ref(s['id'])} : {cellule(x)}." for s, x in zip(p.specialisations, notation.lecture(
            {"entites": p.entites, "associations": [], "specialisations": p.specialisations}))] + [""]
    return L + (["Liens entre ces éléments :", ""] + tableau(("Lien", "Combien", "En clair", "Données du lien"), lignes)
                if lignes else [])


def _lectures(p: Projet) -> list[str]:
    """Ce que la base doit savoir relire, et par quel chemin."""
    L = [f"- {cellule(p.libre(x))}" for x in lectures.ecrans_sans_lecture(p.ecrans, p.lectures, p.f["dictionnaire"])]
    if not p.lectures:
        return ["Aucune lecture demandée.", "", *L]
    faites = {x["id"]: lectures_sql.resultat_en_clair(x) for x in ((p.resultat or {}).get("lectures") or {}).get("details", [])}
    lignes = []
    for l in p.lectures:
        try:
            m = lectures.en_clair(l, p.f["dictionnaire"], p.f["mcd"])
        except (KeyError, lectures.Probleme):       # modèle en cours de correction : le contrôle dit quoi
            m = dict.fromkeys(("depuis", "donnees", "filtre", "tri", "chemin"), "à corriger")
        pour = p.refs([l[k] for k in ("ecran", "source") if l.get(k)])
        lignes.append((p.plein(l["id"]), pour, m["depuis"], m["donnees"], m["filtre"], m["tri"], m["chemin"],
                       faites.get(l["id"], "pas encore jouée")))
    return tableau(("Lecture", "Pour", "Part de", "Données", "Filtre", "Tri", "Chemin", "Résultat"), lignes) + L + (
        dossier_documents.lectures(p) if p.documents else [])


def _regles(p: Projet) -> list[str]:
    def ou(r: dict) -> str:
        if not r["destination"]:
            return "pas encore établi"
        return ", ".join(DESTINATIONS[d] for d in r["destination"]) + (
            f" : {p.libre(r['explication'])}" if r.get("explication") else "")
    # La destination est écrite avant le choix de la base : une base NoSQL tient souvent moins que prévu.
    return tableau(("Règle", "Ce qui a été compris", "Où elle devait être garantie" if p.documents else "Où elle est garantie", "D'après"), [
        (p.plein(r["id"]), p.libre(r["compris"]), ou(r), p.preuves(r))
        for r in p.regles]) + ([*("Phrases du testeur laissées à l'application, sans essai dans la base :", ""), *(f"- {p.libre(x)}" for x in sans), ""]
                               if (sans := controles.sans_essai(p.chemin)) else []) if p.regles else ["Aucune règle.", ""]


def reponse(p: Projet, q: dict) -> tuple[str, str]:
    """(réponse, qui et quand) d'une question, quel que soit son statut."""
    qui = f"{q['auteur']}, le {jour(q.get('date'))}" if q.get("auteur") else "—"
    return {"ouverte": lambda: ("sans réponse", "—"),
            "differee": lambda: (f"sans réponse, attendue de {q['attend_de']}", "—"),
            "hypothese": lambda: (f"hypothèse, à confirmer : {p.libre(q['reponse'])}", qui),
            "non_applicable": lambda: (f"sans objet : {p.libre(q['justification'])}", qui),
            "repondue": lambda: (p.libre(q["reponse"]), qui)}[q["statut"]]()


def _questions(p: Projet) -> list[str]:
    groupes = p.par_concept([q for q in p.questions if q["serie"] == "metier"])
    if technique := [q for q in p.questions if q["serie"] == "technique"]:
        groupes["Questions techniques"] = technique
    L = []
    for titre, qs in groupes.items():
        L += [f"### {cellule(titre)}", ""] + tableau(("Question", "Réponse", "Par qui"), [
            (p.plein(q["id"]) + (f" (raison : {cellule(q['raison'])})" if q.get("raison") else "") + "".join(f" (portait aussi sur {x['id']}, abandonné : {cellule(x['raison'])})" for x in q.get("concernait", [])), (r := reponse(p, q))[0] + (f" (sans effet sur le modèle : {cellule(q['sans_effet'])})" if q.get("sans_effet") else ""),
             *r[1:]) for q in qs])
    return L or ["Aucune question.", ""]


def _hypotheses(p: Projet) -> list[str]:
    valide = "mpd" in p.approbations and p.mpd is not None and "mpd" not in a_approuver(p.chemin)
    ouvert = "non : schéma physique validé" if valide else "oui : à vérifier avant la validation du schéma physique"
    lignes = [(f"{p.ref(q['id'])} : {p.libre(q['reponse'])}", p.libre(q.get("raison") or q.get("justification") or q.get("enjeu"),
                                                                         "raison non enregistrée"),
               p.refs([*q.get("concerne", []), *p.cite_par.get(q["id"], [])]), "oui : réponse à confirmer")
              for q in p.questions if q["statut"] == "hypothese"]
    ctx = hypotheses.Contexte(p.chemin, p.questions, lambda _, n: p.f[n] if n in p.f else p._lire(n))
    for q in filter(hypotheses.acceptee, p.questions):
        propose = hypotheses.corrigee(q, ctx)
        lignes.append((f"{p.ref(q['id'])} : {p.libre(q['reponse'])}", f"{p.libre(q.get('raison'))} (source : {hypotheses.source_lisible(q, p.ref)})",
                       p.refs([*q.get("concerne", []), *p.cite_par.get(q["id"], [])]),
                       (f"non : corrigée, l'outil proposait « {p.libre(propose)} »" if propose else "non : hypothèse de l'outil, acceptée") + f" par {q['auteur']}, le {jour(q['date'])}"))
    if p.documents:
        lignes += dossier_documents.hypotheses(p, ouvert) if p.f["decisions"] else []
    colonnes = {} if p.documents else {c["origine"]: c["type"] for t in (p.mpd or {"tables": []})["tables"] for c in t["colonnes"]}
    for a in p.donnees:
        if p.documents or (a["calculee"] and a["id"] not in p.porteurs) or not (a["type"] == "texte" and not a.get("longueur") or a["type"] == "decimal" and not a.get("precision")):
            continue
        t = colonnes.get(a["id"])
        choix = f"le moteur a pris {type_lisible({**t, 'type': t['base']})}" if t else "le moteur prendra une valeur par défaut"
        lignes.append((f"{'Longueur' if a['type'] == 'texte' else 'Précision'} non décidée, {choix}",
                       "aucune source ni réponse ne la donne", p.ref(a["id"]), ouvert))
    if d := p.f["decisions"]:
        lignes += [(p.libre(x), "non demandé pendant le questionnaire", p.refs(ID.findall(x), "tout le schéma"), ouvert)
                   for x in d["choix_par_defaut"]]
        for r in p.associations if not p.documents else []:
            choisis = [s for s in d["suppressions"] if s["association"] == r["id"]]
            lignes += [(f"Suppression refusée tant qu'il reste des éléments liés, côté {p.ref(x['entite'])}",
                        "aucune décision enregistrée : le choix le plus prudent s'applique", p.ref(r["id"]), ouvert)
                       for x in mld.visees(r)
                       if not any(s.get("patte") is None or mld.designe(x, s["patte"]) for s in choisis)]
    ecartes = [f"- {cellule(p.libre(x))}" for x in hypotheses.ecartes(ctx)]
    return (tableau(("Quoi", "Pourquoi", "Éléments touchés", "Encore ouvert ?"), lignes) if lignes else ["Aucun.", ""]) + (
        ["Sujets écartés par l'outil, sans question :", "", *ecartes, ""] if ecartes else [])


def _decisions(p: Projet) -> list[str]:
    d = p.f["decisions"]

    def selon(sujet: str) -> str:
        qs = [q for q in p.questions if q["serie"] == "technique" and q["sujet"] == sujet]
        return " ; ".join(f"{p.ref(q['id'])} : {reponse(p, q)[0]}" for q in qs) or "non précisée"
    m, cles = d["moteur"], d["cle_primaire"]
    lignes = [("Base de données", f"{MOTEURS.get(m['nom']) or m['saisi'] or 'autre'}{' ' + m['version'] if m['version'] else ''}",
               selon("moteur")),
              (f"Clé de chaque {'collection' if p.documents else 'table'}", CLES[cles["strategie"]], selon("cle_primaire"))]
    lignes += [(f"Clé de {p.ref(e)}", CLES[s], selon("cle_primaire")) for e, s in cles["exceptions"].items()]
    lignes += [("Écriture des noms", f"{d['nommage']} (exemple : {NOMS[d['nommage']]})",
                selon("nommage")),
               ("Exports, en plus des fichiers de la base" if p.documents else "Fichiers livrés en plus du script", ", ".join(d["exports"]) or "aucun", selon("exports"))]
    for s in d["suppressions"]:
        r = next((r for r in p.associations if r["id"] == s["association"]), None)
        cotes = [x for x in mld.visees(r) if s.get("patte") is None or mld.designe(x, s["patte"])] if r else []
        qui = ", ".join(p.ref(x["entite"]) + (f" ({x['role']})" if x.get("role") else "") for x in cotes) or s.get("patte") or "—"
        lignes.append((f"Suppression de {qui}, lien {p.ref(s['association'])}",
                       {"cascade": "les éléments liés sont supprimés avec", "annuler": "les éléments liés restent, sans ce lien"}.get(
                           s["action"], "refusée tant qu'il reste des éléments liés"),
                       selon("suppression")))
    if d.get("schema"):
        lignes.append(("Schéma des tables", d["schema"], selon("schema")))
    if d.get("classement"):
        lignes.append(("Textes considérés comme égaux", CLASSEMENTS[d["classement"]], selon("classement")))
    if d.get("reprise_existant"):
        lignes.append(("Reprise de lignes existantes", "avec leurs numéros", selon("cle_primaire")))
    for nom, x in (d.get("colonnes_techniques") or {}).items():
        ou = f"toutes les {'collections' if p.documents else 'tables'}" if x["tables"] == "toutes" else p.refs(x["tables"])
        lignes.append((f"Colonnes techniques : {nom.replace('_', ' ')}", ou + (", avec l'auteur" if x.get("auteur") else ""), "voir Traçabilité"))
    lignes += [(f"Conservation de {p.ref(x['attribut'])}", x["conservation"], "donnée personnelle") for x in d.get("donnees_personnelles") or []]
    lignes += [(f"Rôle {qui}", peut, sources) for qui, peut, sources in droits.resume(d.get("droits") or [], p.ref, m["nom"])]
    lignes += [(f"À la charge de l'application : {k.replace('_', ' ')}", x, "note technique") for k, x in (d.get("notes") or {}).items()]
    L = tableau(("Décision", "Choix", "Justification"), lignes)
    autres = [q for q in p.questions if q["serie"] == "technique" and q["sujet"] in ("transactions", "tracabilite", "volumes", "version")]
    if autres:
        L += ["Autres réponses techniques :", ""] + [f"- {cellule(p.ref(q['id']))} : {cellule(reponse(p, q)[0])}" for q in autres] + [""]
    if p.documents:
        L += dossier_documents.decisions(p, selon) + dossier_documents.collections(p)
    return L + _choix_du_moteur(p, m) + ["### Index", "", "Un index accélère une recherche, et ralentit un peu les écritures.", ""] + _index(p, d)


def _choix_du_moteur(p: Projet, m: dict) -> list[str]:
    """Vide si rien n'est argumenté : la réponse au questionnaire est déjà dans le tableau."""
    lignes = [("Raison du choix", p.libre(m["justification"]))] if m.get("justification") else []
    lignes += [(titre, p.libre(m["criteres"][k])) for k, titre in CRITERES.items() if m.get("criteres", {}).get(k)]
    lignes += [(f"{x['nom']}, écarté", p.libre(x["raison"])) for x in m.get("ecartes", [])]
    return ["### Pourquoi cette base", "", *tableau(("Critère", "Constat"), lignes)] if lignes else []


def choix_techniques(projet: Path) -> list[str]:
    """Pourquoi cette base et ces index, à lire avant de valider le schéma."""
    p = Projet(projet)
    d = p.f["decisions"] or {"moteur": {}, "index": []}
    m, L = d["moteur"], []
    if any(m.get(k) for k in ("justification", "criteres", "ecartes")):
        L += ["Pourquoi cette base :", *([f"  - {m['justification']}"] if m.get("justification") else [])]
        L += [f"  - {titre} : {m['criteres'][k]}" for k, titre in CRITERES.items() if m.get("criteres", {}).get(k)]
        L += [f"  - {x['nom']}, écarté : {x['raison']}" for x in m.get("ecartes", [])]
    if d.get("index"):
        L += ["Index demandés, et pourquoi :"]
        L += [f"  - {p.noms.get(i['table'], i['table'])} ({', '.join(p.noms[a] if a in p.noms else p.ref(a) for a in i['attributs'])}) : {i['justification']}"
              for i in d["index"]]
    if d.get("index_ecartes"):
        L += ["Index écartés, et pourquoi :"] + [f"  - {x['lecture']} : {x['justification']}" for x in d["index_ecartes"]]
    if d.get("droits"):
        L += [f"Rôles et droits, dans droits.{m['nom']}.sql ; {droits.refuse(d['droits'], m['nom'])} :"]
        L += [f"  - {qui} : {peut} (décidé par {sources})" for qui, peut, sources in droits.resume(d["droits"], lambda i: p.noms.get(i, i), m["nom"])]
        bilan = (p.resultat or {}).get("droits") or {}
        L += [f"  - {x}"] if (x := droits.reserve(bilan)) else []
        L += [f"  - {titre} : {x}" for titre, cle in (("non prouvé", "non_prouves"), ("laissé à l'application", "application"), ("à savoir", "a_savoir"))
              for x in bilan.get(cle, [])]
    return L


def _index(p: Projet, d: dict) -> list[str]:
    if p.mpd is None:
        lignes = [(f"{p.ref(i['table'])} : {p.refs(i['attributs'])}", p.libre(i["justification"])) for i in d["index"]]
        return tableau(("Index", "Justification"), lignes) if lignes else ["Aucun index demandé.", ""]
    if p.documents:
        return dossier_documents.index(p)
    moteur = d["moteur"]["nom"]
    lignes = [(x["index"], p.libre(x["pourquoi"]) + (f" ({x['note']})" if x["note"] else ""), p.refs(x["lectures"]))
              for x in index.justifications(p.mpd, p.f["mcd"], d, p.lectures, moteur)]
    L = tableau(("Index", "Justification", "Lectures servies"), lignes) if lignes else ["Aucun index.", ""]
    avis = index.avertissements(p.mpd, p.f["mcd"], p.f["dictionnaire"], d, p.lectures, moteur, p.questions)
    return L + [f"- {cellule(p.libre(x))}" for x in avis] + ([""] if avis else [])


def _matrice(p: Projet) -> list[str]:
    """Règle -> élément du modèle -> colonne -> contrainte -> cas de test."""
    if p.documents:
        return dossier_documents.matrice(p)
    porteurs = p.porteurs
    vide = f"aucune : {dossier_documents.indisponible(p.famille)}" if p.nosql else "pas encore établi"
    tables = p.mpd["tables"] if p.mpd else []

    def colonnes(origines: list[str]) -> list[tuple[dict, str]]:
        return [(t, c["nom"]) for t in tables for c in t["colonnes"] if c["origine"] in origines]

    def garde(ou: list[tuple[dict, str]], preuve: str, contrainte: dict | None) -> list[str]:
        """Objets de la base, par leur nom : ceux qui portent sur ces colonnes, ou la seule contrainte donnée."""
        genre, out = contrainte and contrainte["type"], []
        if genre == "verrou":
            return [f"verrou ({v['nom']})" for t in tables if t["origine"] == contrainte["cible"] for v in t["verrous"]
                    if (v["condition"]["table"], v["condition"]["colonne"]) in {(t["nom"], c) for t, c in ou}
                    and v["condition"]["valeurs"] == contrainte["valeurs"]]
        # Un cycle de vie donne aussi la liste des états permis.
        controles_ = {"transitions": ("valeurs",), "exclusion": ("presence",)}.get(genre, (genre,)) if genre else (
            "valeurs", "intervalle", "comparaison", "condition", "presence", "format")
        for t in {t["nom"]: t for t, _ in ou}.values():
            cols = {c for x, c in ou if x is t}
            out += [f"valeur unique ({u['nom']})" for u in t["uniques"]
                    if ((set(u["colonnes"]) >= cols or preuve in u["justifie_par"]) if genre == "unique" else not genre and cols & set(u["colonnes"]))]
            for k in t["checks"]:
                e = k["expression"]
                visees = set(valeurs.colonnes_de(e))
                if e["type"] in controles_ and (visees == cols and preuve in k["justifie_par"] if genre else visees & cols):
                    out.append(f"contrôle ({k['nom']})")
            out += [f"nombre maximum ({m['nom']})" for m in t.get("maximums", []) if m["colonne"] in cols and (
                not genre or genre == "maximum" and preuve in m["justifie_par"])]
            out += [f"suivi des états ({x['nom']})" for x in t["transitions"]
                    if x["colonne"] in cols and genre in (None, "transitions")]
        return out

    def ligne(i: str, preuve: str) -> tuple[str, str, str] | None:
        """(élément du modèle, colonnes, contrainte) pour un élément que la règle justifie."""
        if i in p.att:
            if i not in porteurs:
                return p.ref(i), "donnée calculée, non stockée" if p.att[i]["calculee"] else vide, "—"
            ou = colonnes([i])
            oblige = ["obligatoire"] if p.att[i]["obligatoire"] else []
            return (f"{p.ref(porteurs[i])} : {p.ref(i)}", ", ".join(f"{t['nom']}.{c}" for t, c in ou) or vide,
                    ", ".join(oblige + garde(ou, preuve, None)) or "aucune")
        if c := next((c for c in p.contraintes if c["id"] == i), None):
            atts = [c[k] for k in ("attribut", "gauche", "droite", "association") if k in c] + [
                x.partition("/")[0] for k in ("attributs", "elements", "obligatoires", "vides") for x in c.get(k, [])]
            if c["type"] == "condition":
                atts.append(c["si"]["attribut"])
            ou = colonnes(atts)
            qui = p.refs([porteurs.get(a, a) for a in atts])
            return qui, ", ".join(f"{t['nom']}.{x}" for t, x in ou) or vide, ", ".join(
                [f"{c['id']} « {p.noms[c['id']]} »"] + garde(ou, preuve, c))
        if r := next((r for r in p.associations if r["id"] == i), None):
            fks = [(t, f) for t in tables for f in t["cles_etrangeres"] if f["origine"] == i]
            return (f"{p.ref(i)}, entre {p.refs([x['entite'] for x in r['pattes']])}",
                    ", ".join(f"{t['nom']}.{c}" for t, f in fks for c in f["colonnes"]) or vide,
                    ", ".join(f"lien vérifié ({f['nom']})" for _, f in fks) or "lien")
        if s := next((s for s in p.specialisations if s["id"] == i), None):
            fks = [(t, f) for t in tables for f in t["cles_etrangeres"] if f["origine"] == i]
            return (f"{p.ref(i)} : {p.refs(s['enfants'])}", ", ".join(f"{t['nom']}.{c}" for t, f in fks for c in f["colonnes"]) or vide,
                    ", ".join(f"lien vérifié ({f['nom']})" for _, f in fks) or "sous-types")
        if t := next((t for t in tables if t["origine"] == i), None):
            return p.ref(i), t["nom"], "—"
        return (p.ref(i), vide, "—") if i.startswith("ENT-") else None

    # Une question peut justifier directement une contrainte ou un cas, sans passer par une règle.
    directes = {j for x in p.contraintes + p.cas for j in x["justifie_par"]} - {r["id"] for r in p.regles}
    lignes = []
    for preuve in [r["id"] for r in p.regles] + sorted(directes):
        cas = p.refs([c["id"] for c in p.cas if preuve in c["justifie_par"]], "aucun")
        trouvees = [x for i in p.cite_par.get(preuve, []) if (x := ligne(i, preuve))]
        if not trouvees:
            regle = next((r for r in p.regles if r["id"] == preuve), {})
            trouvees = [("—", "—", DESTINATIONS["application"] if "application" in (regle.get("destination") or [])
                         else "aucun élément du modèle ne la cite")]
        lignes += [(p.ref(preuve), *x, cas if n == 0 else "idem") for n, x in enumerate(trouvees)]
    return tableau(("Règle", "Élément du modèle", "Colonne", "Contrainte", "Cas de test"), lignes) if lignes else ["Aucune règle.", ""]


def _relecteur(p: Projet) -> list[str]:
    def suite(r: dict) -> str:
        s = r.get("suite")
        if not s:
            return "aucune suite pour l'instant"
        mot = {"question": "question posée", "corrige": "corrigé", "rejete": "remarque écartée"}[s["action"]]
        return " : ".join([mot + ("".join(f", {p.ref(q)}" for q in coherence.questions_de(r)))]
                          + ([p.libre(s["explication"])] if s.get("explication") else []))
    return tableau(("Remarque", "Nature", "À propos de", "Suite donnée"), [
        (p.plein(r["id"]), r["nature"] + (f", {coherence.GRAVITES[r['gravite']]}" if r.get("gravite") else ""), p.libre(r["element"]), suite(r)) for r in p.remarques]
    ) if p.remarques else ["Aucune remarque.", ""]


def _validations(p: Projet) -> list[str]:
    titres = {"dictionnaire": "Dictionnaire, règles et réponses métier", "mcd": "Modèle et cas concrets", "mpd": "Plan des documents" if p.documents else "Schéma physique et script"}
    try:
        actuelles = empreintes(p.chemin)
    except ErreurProjet:
        actuelles = {}
    lignes = []
    for k, titre in titres.items():
        a = p.approbations.get(k)
        if not a:
            lignes.append((titre, dossier_documents.indisponible(p.famille) if k == "mpd" and p.nosql and not p.documents else "pas encore validé", "—", "—", "—"))
            continue
        etat = "validé" if actuelles.get(k) == a["sha256"] else "modifié depuis : à valider de nouveau"
        lignes.append((titre, etat, a.get("auteur") or "non enregistré", jour(a.get("date")), a["sha256"][:8]))
    return tableau(("Quoi", "État", "Par qui", "Quand", "Empreinte"), lignes) + [
        "L'empreinte identifie le contenu exact qui a été validé : la moindre modification la change.", ""]


# Les liens du dictionnaire (D-01) et les écrans (C-01) auront leur section quand leur format existera.
SECTIONS = (("Objectif et périmètre", _objectif, ("cadrage",)), ("Glossaire", _glossaire, ("dictionnaire",)),
            ("Dictionnaire", _dictionnaire, ("dictionnaire",)), ("Écrans", _ecrans, ("dictionnaire",)),
            ("Modèle", _modele, ("mcd",)), ("Lectures", _lectures, ("dictionnaire", "mcd", "exemples")), ("Règles", _regles, ("regles",)),
            ("Questions et réponses", _questions, ("questions",)),
            ("Hypothèses et choix par défaut", _hypotheses, ("questions",)),
            ("Décisions techniques", _decisions, ("decisions",)), ("De la règle au test", _matrice, ("regles", "mcd")),
            ("Remarques du relecteur", _relecteur, ("relecture",)), ("Validations", _validations, ()))


def texte(projet: Path, etape: dict | None) -> str:
    """Le dossier en Markdown. `etape` est celle que rend le pilote, ou None si elle ne se calcule pas."""
    return _rediger(Projet(projet), etape)


def _rediger(p: Projet, etape: dict | None) -> str:
    attente = sum(q["statut"] in ("ouverte", "differee") for q in p.questions)
    hypotheses = sum(q["statut"] == "hypothese" for q in p.questions)
    L = [f"# Dossier de conception : {p.chemin.name}", "",
         "Ce document est produit automatiquement à partir du projet. Il ne se modifie pas à la main : il est réécrit à chaque étape.", "",
         f"- **Étape en cours** : {cellule(etape['message']) if etape else 'un fichier du projet est à corriger'}",
         f"- **Questions sans réponse** : {attente}", f"- **Hypothèses à confirmer** : {hypotheses}"]
    if p.resultat:
        L.append("- **Script** : " + {"teste": dossier_documents.essai(p.resultat), "echec": "en échec, à ne pas utiliser",
                                      "non_teste": f"non testé, {cellule(p.resultat['raison'])}"}[p.resultat["verdict"]]
                 + (f", avec une réserve : {x} (voir le rapport)" if (x := preuves.reserve(p.resultat)) else ""))
    elif p.perime:
        L.append("- **Script** : le schéma physique déjà produit ne correspond plus au modèle, il est à générer de nouveau")
    L.append("")
    for n, (titre, contenu, besoins) in enumerate(SECTIONS, 1):
        manque = p.absent(*besoins)
        L += [f"## {n}. {titre}", ""] + ([manque, ""] if manque else contenu(p))
    return "\n".join(L).rstrip() + "\n"


def ecrire(projet: Path, etape: dict | None) -> Path:
    """Écrit sortie/dossier.md, avec le dessin du modèle s'il passe les contrôles."""
    f, p = projet / "sortie" / "dossier.md", Projet(projet)
    f.parent.mkdir(exist_ok=True)
    if p.dessinable():
        choix = methode(projet)
        p.image = f"mcd.{choix}.svg"
        (f.parent / p.image).write_text(dessin.conceptuel(projet.name, p.f["mcd"], p.f["dictionnaire"], choix),
                                        encoding="utf-8", newline="\n")
    f.write_text(_rediger(p, etape), encoding="utf-8", newline="\n")
    return f


def livrer(projet: Path, etape: dict | None) -> dict[str, str]:
    """Pour le pilote : {"dossier": chemin}, ou un avertissement. Un dossier impossible à écrire n'arrête pas le parcours."""
    try:
        return {"dossier": ecrire(projet, etape).relative_to(projet.parents[1]).as_posix()}
    except OSError as exc:
        return {"avertissement": f"le dossier de conception n'a pas pu être écrit ({exc.strerror}) : ferme sortie/dossier.md "
                                 "s'il est ouvert, puis relance"}
