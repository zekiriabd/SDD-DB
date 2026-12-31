"""MCD validé + décisions -> schéma relationnel neutre (mpd-relationnel.json). Déterministe, sans IA."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any

from moteur import calcul
from moteur.dialectes.reserves import bases_reservant

LONGUEUR_MAX_NOM = 60  # la plus stricte des quatre bases est PostgreSQL : 63
CLE = {"int_auto": "entier", "bigint_auto": "grand_entier", "uuid": "uuid", "mixte": "grand_entier"}


MAINTENANT = {"fonction": "maintenant"}
# Colonnes ajoutées par décision : (nom, type, longueur, vide permis, défaut, commentaire, seulement si l'auteur est voulu)
TECHNIQUES = {
    "creation": [("cree_le", "date_heure", None, False, MAINTENANT, "Date de création", False),
                 ("cree_par", "texte", 100, True, None, "Auteur de la création", True)],
    "modification": [("modifie_le", "date_heure", None, True, None, "Date de la dernière modification", False),
                     ("modifie_par", "texte", 100, True, None, "Auteur de la dernière modification", True)],
    "suppression_logique": [("supprime_le", "date_heure", None, True, None, "Date de suppression logique", False),
                            ("supprime_par", "texte", 100, True, None, "Auteur de la suppression logique", True)],
    "version": [("version", "entier", None, False, {"valeur": 1}, "Version de la ligne", False)],
    "societe": [("societe", "texte", 50, True, None, "Société à qui appartient la ligne", False)],
}
# Ce que la base ne fera pas à la place de l'application, pour chacune.
A_FAIRE = {
    "creation": "{0} est rempli par la base, en UTC",
    "modification": "{0} : à écrire par l'application à chaque modification, en UTC pour la date",
    "suppression_logique": "{0} : une ligne supprimée ainsi reste en base ; l'application l'écarte de ses lectures, et ses valeurs "
                           "uniques restent prises",
    "version": "{0} : l'application l'augmente de 1 à chaque modification, et refuse d'écrire si elle a changé depuis la lecture",
    "societe": "{0} : la base n'oblige pas à la remplir ; l'application la renseigne et filtre dessus. Les unicités valent toutes "
               "sociétés confondues",
}


def _type(base: str, longueur=None, precision=None, echelle=None) -> dict:
    return {"base": base, "longueur": longueur, "precision": precision, "echelle": echelle}


def mots(texte: str) -> list[str]:
    """Ce qu'il reste d'un nom dans une table ou une colonne : ses mots en lettres sans accent et en chiffres."""
    brut = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return [m for m in re.split(r"[^A-Za-z0-9]+", brut) if m]


ARTICLES = {"de", "du", "des", "d", "l", "la", "le", "les"}       # « nom de l'accessoire » : jamais utiles dans un nom de table ou de colonne
VIDES = ARTICLES | {"et", "a", "au", "aux", "en", "par", "pour", "sur", "un", "une"}


def sans_element(nom: str, element: str) -> list[str]:
    """Les mots d'une donnée, sans le nom de l'élément qui la porte : « nom de l'accessoire » donne « nom » dans accessoire."""
    entiers, table = mots(nom), [m.lower() for m in mots(element)]
    k, bas = len(table), [m.lower() for m in entiers]
    reste = entiers[k:] if bas[:k] == table else entiers[:-k] if bas[-k:] == table else entiers
    while reste != entiers and reste and reste[-1].lower() in VIDES:
        reste = reste[:-1]
    return reste


def simple(texte: str) -> str:
    """Forme d'un nom qui sert à comparer : deux noms de même forme donnent la même colonne."""
    return "_".join(mots(texte)).lower()


def porteur(pattes: list[dict]) -> tuple[dict, dict] | None:
    """Association à deux pattes dont une à maximum 1 : (patte dont la table porte la clé étrangère, patte visée).

    None dans les autres cas : l'association devient une table.
    """
    un = [x for x in pattes if x["max"] == "1"]
    if len(pattes) != 2 or not un:
        return None
    # La clé étrangère va du côté max 1 ; pour une 1-1, du côté obligatoire.
    ici = max(un, key=lambda x: x["min"])
    return ici, pattes[1] if ici is pattes[0] else pattes[0]


def visees(rel: dict) -> list[dict]:
    """Pattes visées par une clé étrangère : ce sont les côtés dont la suppression se décide."""
    pa = porteur(rel["pattes"])
    return [pa[1]] if pa else rel["pattes"]


def designe(patte: dict, nom: str | None) -> bool:
    """Une patte se désigne par son rôle, ou par l'identifiant de son entité."""
    return nom is not None and nom in (patte.get("role"), patte["entite"])


def defauts_decisions(mcd: dict, decisions: dict) -> list[str]:
    """Décisions qui ne désignent pas un élément du modèle : entité d'une exception de clé, côté d'une suppression.

    Les index se contrôlent une fois les tables construites : voir `Constructeur.index`.
    """
    rels = {r["id"]: r for r in mcd["associations"]}
    noms = {e["id"]: e["nom"] for e in mcd["entites"]}
    pb = [f"cle_primaire : exception pour une entité inconnue {i}"
          for i in decisions["cle_primaire"]["exceptions"] if i not in noms]
    pb += [f"cle_primaire : {i} ({noms[i]}) est un sous-type, sa clé est celle de {noms.get(s['parent'], s['parent'])}"
           for s in mcd.get("specialisations", []) for i in s["enfants"] if i in decisions["cle_primaire"]["exceptions"] and i in noms]
    avec_table = noms.keys() | {i for i, r in rels.items() if porteur(r["pattes"]) is None}
    pb += [f"colonnes_techniques, {cle} : {i} ne donne pas de table"
           for cle, choix in (decisions.get("colonnes_techniques") or {}).items() if choix["tables"] != "toutes"
           for i in choix["tables"] if i not in avec_table]
    if s := decisions.get("schema"):
        nom = (decisions.get("moteur") or {}).get("nom")
        if ailleurs := {"mysql": "une base de données : crée-la et joue le script dedans",
                        "oracle": "un utilisateur : crée-le et joue le script avec son compte"}.get(nom):
            pb.append(f"schema : sur {'MySQL' if nom == 'mysql' else 'Oracle'}, un schéma est {ailleurs} ; retire cette décision")
        if s.lower() in ("sys", "guest", "information_schema") or s.lower().startswith("pg_"):
            pb.append(f"schema : {s} est un nom réservé par la base")
    decidees: set[tuple[str, int]] = set()
    for s in decisions["suppressions"]:
        r = rels.get(s["association"])
        if r is None:
            pb.append(f"suppressions : association inconnue {s['association']}")
            continue
        cotes, qui = visees(r), s.get("patte")
        attendu = " ou ".join(f"{x.get('role') or x['entite']} ({noms.get(x['entite'], '?')})" for x in cotes)
        if qui is None:
            # Sans patte : sans ambiguïté s'il n'y a qu'un côté, ou si rien n'est supprimé en cascade.
            trouvees = cotes if len(cotes) == 1 or s["action"] != "cascade" else []
            if not trouvees:
                pb.append(f"{r['id']} {r['nom']} : la cascade se décide côté par côté, précise `patte` : {attendu}")
        else:
            trouvees = [x for x in cotes if designe(x, qui)]
            if len(trouvees) > 1:
                pb.append(f"{r['id']} {r['nom']} : `patte` {qui} désigne plusieurs côtés, donne le rôle : {attendu}")
            elif not trouvees:
                pb.append(f"{r['id']} {r['nom']} : `patte` {qui} n'est visée par aucune clé étrangère ; attendu : {attendu}")
        pa = porteur(r["pattes"])
        if s["action"] == "annuler" and trouvees and (pa is None or pa[0]["min"] == 1):
            pb.append(f"{r['id']} {r['nom']} : « annuler » vide le lien, ce que seul un lien facultatif permet ; "
                      "choisis « interdire » ou « cascade »")
        for x in trouvees[:1] if qui is not None else trouvees:
            if (r["id"], id(x)) in decidees:
                pb.append(f"{r['id']} {r['nom']} : deux décisions de suppression pour le même côté")
            decidees.add((r["id"], id(x)))
    return pb


class Constructeur:
    longueur_max = LONGUEUR_MAX_NOM

    def __init__(self, dico: dict, regles: dict, mcd: dict, decisions: dict) -> None:
        self.dico = {a["id"]: a for a in dico["donnees"]}
        self.regles, self.mcd, self.dec = regles["regles"], mcd, decisions
        self.ents = {e["id"]: e for e in mcd["entites"]}
        self.rels = {r["id"]: r for r in mcd["associations"]}
        self.parent_de = {i: s for s in mcd.get("specialisations", []) for i in s["enfants"]}
        self.tables: dict[str, dict] = {}
        # Origine (ATT, ou REL porteuse d'une clé étrangère) -> (table, colonnes)
        self.places: dict[str, tuple[str, list[str]]] = {}
        self.cles: dict[str, dict] = {}     # ENT -> colonne de clé primaire
        self.moteur = (decisions.get("moteur") or {}).get("nom")    # absent des décisions neutres d'un essai
        self.avert: list[str] = []
        self.hors: list[str] = []

    # --- noms -----------------------------------------------------------
    def nom(self, *parties: str) -> str:
        liste = mots("_".join(parties))
        n = ("_".join(m.lower() for m in liste) if self.dec["nommage"] == "snake_case"
             else "".join(m[:1].upper() + (m[1:].lower() if m.isupper() else m[1:]) for m in liste))
        if len(n) > self.longueur_max:
            n = f"{n[:self.longueur_max - 9]}_{hashlib.sha256(n.encode()).hexdigest()[:8]}"
        return n

    def unique_dans(self, table: dict, nom: str) -> str:
        if any(c["nom"].lower() == nom.lower() for c in table["colonnes"]):
            raise ValueError(f"colonne en double dans {table['nom']} : {nom} ; renomme l'attribut")
        return nom

    # --- tables ---------------------------------------------------------
    def table(self, origine: str, nom: str, commentaire: str) -> dict:
        t = {"nom": self.nom(nom), "origine": origine, "commentaire": commentaire, "colonnes": [],
             "cle_primaire": None, "uniques": [], "cles_etrangeres": [], "checks": [], "index": [],
             "transitions": [], "verrous": []}
        if self.dec.get("schema"):
            t["schema"] = self.dec["schema"]
        self.tables[origine] = t
        return t

    def colonne(self, t: dict, nom: str, origine: str | None, type_: dict, nullable: bool,
                auto=False, defaut=None, commentaire=None) -> dict:
        if type_["base"] == "texte" and self.dec.get("classement"):
            type_ = {**type_, "classement": self.dec["classement"]}
        c = {"nom": self.unique_dans(t, nom), "origine": origine, "type": type_, "nullable": nullable,
             "auto": auto, "defaut": defaut, "commentaire": commentaire}
        if auto and self.dec.get("reprise_existant"):
            c["numero_fourni"] = True
        t["colonnes"].append(c)
        return c

    def attribut(self, t: dict, att: str) -> None:
        a = self.dico[att]
        if a["type"] is None or a["obligatoire"] is None:
            raise ValueError(f"{att} ({a['nom']}) : type ou caractère obligatoire non décidé")
        type_ = _type(a["type"], a.get("longueur"), a.get("precision"), a.get("echelle"))
        if a["type"] == "texte" and not type_["longueur"]:
            type_["longueur"] = 255
            self.avert.append(f"{t['nom']}.{a['nom']} : longueur non précisée, 255 par défaut")
        if a["type"] == "decimal" and not type_["precision"]:
            type_.update(precision=18, echelle=2)
            self.avert.append(f"{t['nom']}.{a['nom']} : précision non précisée, 18,2 par défaut")
        defaut = a["defaut"] if a["defaut"] is None or isinstance(a["defaut"], dict) else {"valeur": a["defaut"]}
        if a["type"] == "flottant":
            self.avert.append(f"{t['nom']}.{a['nom']} : valeur approchée ; pour un montant ou un compte exact, utilise un décimal")
        elif a["type"] == "date_heure_fuseau" and self.moteur == "mysql":
            self.avert.append(f"{t['nom']}.{a['nom']} : MySQL n'a pas de type avec fuseau ; l'instant est gardé en UTC, à convertir à "
                              "l'écriture et à l'affichage")
        elif a["type"] == "date_heure_fuseau" and self.moteur in ("postgresql", "oracle"):
            self.avert.append(f"{t['nom']}.{a['nom']} : l'instant est gardé, pas le décalage horaire saisi ; ajoute une donnée si le "
                              "fuseau d'origine compte")
        if defaut == {"fonction": "maintenant"} and a["type"] == "date_heure":
            self.avert.append(f"{t['nom']}.{a['nom']} : « maintenant » est enregistré en UTC, à convertir à l'affichage")
        elif defaut == {"fonction": "aujourd_hui"}:
            self.avert.append(f"{t['nom']}.{a['nom']} : « aujourd'hui » est le jour vu par la base, selon son fuseau horaire")
        c = self.colonne(t, self.nom(a["nom"]), att, type_, not a["obligatoire"], defaut=defaut,
                         commentaire=a["definition"])
        self.places[att] = (t["origine"], [c["nom"]])

    @staticmethod
    def sans_json(t: dict, cols: list[str]) -> None:
        """Un contenu JSON n'a pas d'égalité commune aux quatre bases."""
        for c in t["colonnes"]:
            if c["nom"] in cols and c["type"]["base"] == "json":
                raise ValueError(f"{t['nom']}.{c['nom']} : un contenu JSON ne porte ni clé, ni index, ni règle ; "
                                 "sors la valeur à contrôler dans sa propre donnée")

    def unique(self, t: dict, cols: list[str], justifie: list[str], condition: dict | None = None) -> None:
        self.sans_json(t, cols)
        if any(set(u["colonnes"]) == set(cols) and u.get("condition") == condition for u in t["uniques"]):
            return
        nuls = any(c["nullable"] for c in t["colonnes"] if c["nom"] in cols)
        t["uniques"].append({"nom": self.nom("uq", t["nom"], *cols), "colonnes": cols, "ignore_nuls": nuls,
                             **({"condition": condition} if condition else {}), "justifie_par": justifie})

    def sous_type(self, t: dict, spe: dict) -> None:
        """La clé d'un sous-type est celle de son parent. Exclusif : le parent porte le type, et la clé étrangère compare
        aussi le type ; un même élément ne peut donc pas être dans deux tables."""
        parent, enfant = self.tables[spe["parent"]], t["origine"]
        cible = parent["cle_primaire"]["colonnes"][0]
        cle = self.colonne(t, self.nom("id"), spe["id"], dict(self.cles[spe["parent"]]["type"]), False,
                           commentaire=f"Même clé que {parent['nom']}")
        t["cle_primaire"] = {"nom": self.nom("pk", t["nom"]), "colonnes": [cle["nom"]]}
        self.cles[enfant] = cle
        ici, la = [cle["nom"]], [cible]
        if spe["exclusif"]:
            genre, valeurs = self.genre(parent, spe)
            col = self.colonne(t, self.nom("type", spe.get("nom") or parent["nom"]), f"{spe['id']}/type", dict(genre["type"]), False,
                               defaut={"valeur": valeurs[enfant]}, commentaire=f"Type repris de {parent['nom']}, toujours le même ici")
            self._check(t, col["nom"], {"type": "valeurs", "colonne": col["nom"], "valeurs": [valeurs[enfant]]}, [spe["id"]])
            ici, la = [*ici, col["nom"]], [*la, genre["nom"]]
        t["cles_etrangeres"].append({"nom": self.nom("fk", t["nom"], *ici), "colonnes": ici, "table": parent["nom"], "colonnes_cibles": la,
                                     "suppression": "cascade", "origine": spe["id"], "patte": spe["parent"]})

    def genre(self, parent: dict, spe: dict) -> tuple[dict, dict[str, str]]:
        """Colonne du parent qui dit le sous-type, et sa valeur pour chacun. Créée une fois, au premier sous-type."""
        d = spe.get("discriminant")
        valeurs = d["valeurs"] if d else {i: simple(self.ents[i]["nom"]) for i in spe["enfants"]}
        if d:
            if self.places.get(d["attribut"], (None,))[0] != spe["parent"]:
                raise ValueError(f"{spe['id']} : le discriminant {d['attribut']} n'est pas une donnée de {parent['nom']}")
            col = next(c for c in parent["colonnes"] if c["origine"] == d["attribut"])
        elif not (col := next((c for c in parent["colonnes"] if c["origine"] == spe["id"]), None)):
            nom = self.nom("type", spe.get("nom") or parent["nom"])
            if any(c["nom"].lower() == nom.lower() for c in parent["colonnes"]):
                raise ValueError(f"{spe['id']} : la colonne {nom} existe déjà dans {parent['nom']} ; donne un autre `nom` à la "
                                 "spécialisation, ou désigne cette donnée comme `discriminant`")
            col = self.colonne(parent, nom, spe["id"], _type("texte", max(map(len, valeurs.values()))), not spe["total"],
                               commentaire="Sous-type : " + ", ".join(self.ents[i]["nom"] for i in spe["enfants"]))
            self._check(parent, nom, {"type": "valeurs", "colonne": nom, "valeurs": list(valeurs.values())}, [spe["id"]])
        cols = [parent["cle_primaire"]["colonnes"][0], col["nom"]]
        if not any(u["colonnes"] == cols for u in parent["uniques"]):
            # Visée par la clé étrangère des sous-types : une vraie contrainte, même si le type peut être vide.
            parent["uniques"].append({"nom": self.nom("uq", parent["nom"], *cols), "colonnes": cols, "ignore_nuls": False,
                                      "justifie_par": [spe["id"]]})
        return col, valeurs

    def dire_specialisations(self) -> None:
        for s in self.mcd.get("specialisations", []):
            parent, enfants = self.tables[s["parent"]]["nom"], ", ".join(self.tables[i]["nom"] for i in s["enfants"])
            self.avert.append(f"{s['id']} : supprimer une ligne de {parent} supprime aussi sa ligne de {enfants}, car c'est le même élément")
            if s["total"]:
                self.hors.append(f"{s['id']} : chaque ligne de {parent} doit avoir sa ligne dans {enfants} ; la base ne le garantit pas, "
                                 "à écrire par l'application dans la même transaction")
        for t in self.tables.values():
            for v in t["verrous"]:
                self.dire_verrou_du_parent(t, v)

    def dire_verrou_du_parent(self, t: dict, v: dict) -> None:
        """Un verrou ne protège que sa table : les lignes des sous-types, dans d'autres tables, restent modifiables."""
        def meme(x: dict) -> bool:
            return all(x["condition"][k] == v["condition"][k] for k in ("table", "colonne")) and \
                set(v["condition"]["valeurs"]) <= set(x["condition"]["valeurs"])

        def dessous(parent: str) -> list[str]:
            directs = [i for i, s in self.parent_de.items() if s["parent"] == parent]
            return directs + [j for i in directs for j in dessous(i)]
        libres = [i for i in dessous(t["origine"]) if not any(map(meme, self.tables[i]["verrous"]))]
        # La base ne suit que le lien direct vers la table qui porte la donnée du verrou.
        directs = [i for i in libres if v["condition"]["table"] == t["nom"] and self.parent_de[i]["parent"] == t["origine"]]
        for ids, remede in ((directs, "ajoute un verrou par sous-type, avec la même donnée et les mêmes valeurs ("
                             + ", ".join(f"`cible` {i}" for i in directs) + ")"),
                            ([i for i in libres if i not in directs], "à contrôler dans l'application")):
            if ids:
                noms = ", ".join(self.tables[i]["nom"] for i in ids)
                self.hors.append(f"{', '.join(v['justifie_par'])} : le verrou de {t['nom']} ne fige pas ses sous-types ; les lignes de {noms} "
                                 f"restent modifiables et supprimables ; {remede}")

    def parents_d_abord(self) -> list[dict]:
        """Un sous-type se construit après son parent, dont il reprend la clé."""
        reste, faits, out = list(self.mcd["entites"]), set(), []
        while reste:
            e = next((e for e in reste if e["id"] not in self.parent_de or self.parent_de[e["id"]]["parent"] in faits), None)
            if e is None:
                raise ValueError(f"spécialisations en boucle, ou parent inconnu : {', '.join(x['nom'] for x in reste)}")
            reste.remove(e)
            faits.add(e["id"])
            out.append(e)
        return out

    def entites(self) -> None:
        for e in self.parents_d_abord():
            t = self.table(e["id"], e["nom"], e["definition"])
            if spe := self.parent_de.get(e["id"]):
                self.sous_type(t, spe)
                for a in e["attributs"]:
                    self.attribut(t, a)
                continue
            strat = self.dec["cle_primaire"]["exceptions"].get(e["id"], self.dec["cle_primaire"]["strategie"])
            uuid = strat == "uuid"
            cle = self.colonne(t, self.nom("id"), None, _type(CLE[strat]), False, auto=not uuid,
                               defaut={"fonction": "uuid"} if uuid else None, commentaire="Clé technique")
            t["cle_primaire"] = {"nom": self.nom("pk", t["nom"]), "colonnes": [cle["nom"]]}
            self.cles[e["id"]] = cle
            if strat == "mixte":
                pub = self.colonne(t, self.nom("public_id"), None, _type("uuid"), False,
                                   defaut={"fonction": "uuid_aleatoire"}, commentaire="Identifiant visible à l'extérieur")
                self.unique(t, [pub["nom"]], [])
            for a in e["attributs"]:
                self.attribut(t, a)

    def designation(self, patte: dict, cible: dict) -> tuple[str, ...]:
        """Ce qui nomme une clé étrangère : le rôle, ou la table visée."""
        return (patte.get("role") or cible["nom"],)

    def cle_etrangere(self, t: dict, rel: dict, patte: dict, nullable: bool) -> list[str]:
        cible = self.tables[patte["entite"]]
        cle = self.cles[patte["entite"]]
        nom = self.nom(*self.designation(patte, cible), cle["nom"])
        if any(c["nom"].lower() == nom.lower() for c in t["colonnes"]):
            raise ValueError(f"{rel['nom']} : la colonne {nom} existe déjà dans {t['nom']} ; donne un rôle à la patte "
                             f"{self.ents[patte['entite']]['nom']}, ou renomme la donnée du même nom")
        self.colonne(t, nom, rel["id"], dict(cle["type"]), nullable, commentaire=f"Association {rel['nom']}")
        # La suppression se décide côté par côté : `construire` a vérifié qu'une seule décision vise cette patte.
        action = next((s["action"] for s in self.dec["suppressions"] if s["association"] == rel["id"]
                       and (s.get("patte") is None or designe(patte, s["patte"]))), "interdire")
        if action == "cascade" and t["origine"] == rel["id"]:
            for autre in rel["pattes"]:
                if autre is not patte and autre["min"] == 1:
                    self.avert.append(
                        f"{rel['nom']} : supprimer un élément de {cible['nom']} supprime ses liens ; un élément de "
                        f"{self.tables[autre['entite']]['nom']} peut alors rester sans lien, alors que le modèle en exige un")
        t["cles_etrangeres"].append({"nom": self.nom("fk", t["nom"], nom), "colonnes": [nom], "table": cible["nom"],
                                     "colonnes_cibles": [cle["nom"]], "suppression": action, "origine": rel["id"],
                                     "patte": patte.get("role") or patte["entite"]})
        return [nom]

    def associations(self) -> None:
        for r in self.mcd["associations"]:
            p = r["pattes"]
            un = [x for x in p if x["max"] == "1"]
            if cotes := porteur(p):
                ici, autre = cotes
                if len(un) == 2:
                    self.avert.append(f"{r['nom']} : association 1-1, clé étrangère placée dans "
                                      f"{self.tables[ici['entite']]['nom']}" + (
                                          "" if ici["min"] else " et vide pour chaque élément non lié ; si peu d'éléments "
                                          "sont liés, préfère une entité à part, reliée aux deux"))
                t = self.tables[ici["entite"]]
                cols = self.cle_etrangere(t, r, autre, ici["min"] == 0)
                self.places[r["id"]] = (ici["entite"], cols)
                if autre["max"] == "1":
                    self.unique(t, cols, [r["id"]])
                if autre["min"] == 1:
                    self.hors.append(f"{r['nom']} : le minimum de 1 côté {self.tables[autre['entite']]['nom']} "
                                     "n'est pas garanti par la base, à contrôler dans l'application")
                continue
            t = self.table(r["id"], r["nom"], f"Association {r['nom']}")
            # Un élément qui participe au plus une fois identifie le lien à lui seul : la première patte à
            # maximum 1 donne la clé, les autres sont uniques. Sans patte à maximum 1, il faut toutes les pattes.
            cles, seules = [], []
            for x in p:
                cols = self.cle_etrangere(t, r, x, False)
                self.places[f"{r['id']}/{x.get('role') or x['entite']}"] = (r["id"], cols)
                if not un:
                    cles += cols
                elif x["max"] == "1":
                    seules.append(cols)
                if x["min"] == 1:
                    self.hors.append(f"{r['nom']} : le minimum de 1 côté {self.tables[x['entite']]['nom']} "
                                     "n'est pas garanti par la base, à contrôler dans l'application")
            t["cle_primaire"] = {"nom": self.nom("pk", t["nom"]), "colonnes": cles or seules[0]}
            for cols in seules[1:]:
                self.unique(t, cols, [r["id"]])
            for a in r["attributs"]:
                self.attribut(t, a)

    def techniques(self) -> None:
        """Traçabilité, suppression logique, version et société : une décision, pas une donnée du modèle."""
        choix = self.dec.get("colonnes_techniques") or {}
        for cle in (k for k in TECHNIQUES if k in choix):
            cols = [c for c in TECHNIQUES[cle] if choix[cle].get("auteur") or not c[-1]]
            for t in self.tables.values():
                if choix[cle]["tables"] != "toutes" and t["origine"] not in choix[cle]["tables"]:
                    continue
                for nom, base, longueur, vide, defaut, commentaire, _ in cols:
                    if any(c["nom"].lower() == self.nom(nom).lower() for c in t["colonnes"]):
                        raise ValueError(f"colonnes_techniques, {cle} : {t['nom']} a déjà une colonne {self.nom(nom)} ; "
                                         f"retire {t['origine']} de la portée, ou renomme la donnée")
                    self.colonne(t, self.nom(nom), f"decision:{cle}", _type(base, longueur), vide,
                                 defaut=defaut and dict(defaut), commentaire=commentaire)
            self.hors.append(A_FAIRE[cle].format(", ".join(self.nom(c[0]) for c in cols if cle != "creation" or not c[-1])))
            if cle == "creation" and choix[cle].get("auteur"):
                self.hors.append(f"{self.nom('cree_par')} : à renseigner par l'application, la base ne connaît pas l'utilisateur")

    def defauts_personnelles(self) -> list[str]:
        """La durée de conservation se décide pour une donnée personnelle du dictionnaire. Tables construites."""
        pb = []
        for x in self.dec.get("donnees_personnelles") or []:
            a = self.dico.get(x["attribut"])
            if a is None or x["attribut"] not in self.places:
                pb.append(f"donnees_personnelles : {x['attribut']} ne correspond à aucune colonne")
            elif not a["donnee_personnelle"]:
                pb.append(f"donnees_personnelles : {x['attribut']} ({a['nom']}) n'est pas une donnée personnelle dans le dictionnaire")
        return pb

    def reponses(self) -> None:
        """Réponses techniques sans effet sur les tables : elles vont à l'application, jamais à l'oubli."""
        if pb := self.defauts_personnelles():
            raise ValueError(pb[0])
        if (durees := self.dec.get("donnees_personnelles")) is not None:
            decidees = {x["attribut"]: x["conservation"] for x in durees}
            for i, a in self.dico.items():
                if a["donnee_personnelle"] and i in self.places:
                    t, (col,) = self.place(i)
                    if i in decidees:
                        self.hors.append(f"{t['nom']}.{col} : donnée personnelle, conservation : {' '.join(decidees[i].split())}")
                    else:
                        self.avert.append(f"{t['nom']}.{col} : donnée personnelle sans durée de conservation décidée")
        self.hors += [f"{sujet} : {' '.join(note.split())}" for sujet, note in (self.dec.get("notes") or {}).items()]

    # --- données calculées ----------------------------------------------
    def calculs(self) -> None:
        """Une donnée placée dans le modèle, avec un `calcul`, est calculée par la base."""
        for a in (a for a in self.dico.values() if a.get("calcul")):
            if pb := calcul.defauts(a, self.dico):
                raise ValueError(pb[0])
            if a["id"] not in self.places:
                self.hors.append(f"{a['id']} {a['nom']} : donnée calculée, non stockée ; l'application calcule {self._formule(a)}. Placée "
                                 "dans son entité, la base la calculerait")
                continue
            t, (col,) = self.place(a["id"])
            for i in calcul.donnees(a["calcul"]):
                if self.places.get(i, (None,))[0] != t["origine"]:
                    raise ValueError(f"{a['id']} ({a['nom']}) : {i} ({self.dico[i]['nom']}) n'est pas dans la table {t['nom']} ; la base ne "
                                     "calcule qu'avec les données de la même ligne. Retire la donnée du modèle : l'application la calcule")
            c = next(c for c in t["colonnes"] if c["nom"] == col)
            c["calcul"] = calcul.remplacer(a["calcul"], lambda i: {"colonne": self.places[i][1][0], "base": self.dico[i]["type"]})
            texte = f"{t['nom']}.{col} : calculée par la base, {calcul.lisible(c['calcul'])} ; elle suit ses données, même sur une ancienne ligne"
            if c["nullable"] and any(not self.dico[i]["obligatoire"] for i in calcul.donnees(a["calcul"])):
                texte += ", et reste vide dès qu'une donnée manque"
            if a["type"] == "decimal" and calcul.decimales(a, self.dico) > (c["type"]["echelle"] or 0):
                texte += f", arrondie à {c['type']['echelle'] or 0} décimales"
            self.avert.append(texte)

    def _formule(self, a: dict) -> str:
        return calcul.lisible(calcul.remplacer(a["calcul"], lambda i: {"colonne": self.dico[i]["nom"]}))

    def verifier_calculs(self) -> None:
        """Hors des contrôles d'une valeur, une donnée calculée ne porte rien : ni clé, ni index, ni condition, ni état."""
        for t in self.tables.values():
            calculees = {c["nom"] for c in t["colonnes"] if c.get("calcul")}
            usages = [c for k in [t["cle_primaire"], *t["uniques"], *t["index"]] for c in k["colonnes"]]
            usages += [x["condition"]["colonne"] for x in t["uniques"] + t.get("maximums", []) if x.get("condition")]
            usages += [x["colonne"] for x in t["transitions"]]
            for e in (k["expression"] for k in t["checks"] if k["expression"]["type"] in ("condition", "presence")):
                usages += e.get("colonnes", []) + e.get("obligatoires", []) + e.get("vides", []) + ([e["si"]["colonne"]] if "si" in e else [])
            usages += [v["condition"]["colonne"] for autre in self.tables.values() for v in autre["verrous"] if v["condition"]["table"] == t["nom"]]
            usages += [i["colonne"] for autre in self.tables.values() for x in autre["transitions"] for i in x["interdit_si"] if i["table"] == t["nom"]]
            if faux := next((c for c in usages if c in calculees), None):
                raise ValueError(f"{t['nom']}.{faux} : une donnée calculée n'accepte qu'une liste de valeurs, un intervalle ou une "
                                 "comparaison ; ni identifiant, ni unicité, ni index, ni condition, ni état")

    # --- contraintes ----------------------------------------------------
    def place(self, origine: str) -> tuple[dict, list[str]]:
        if origine not in self.places:
            raise ValueError(f"{origine} : ne correspond à aucune colonne")
        t, cols = self.places[origine]
        return self.tables[t], cols

    def lieu(self, ref: str) -> tuple[dict, list[str]]:
        """Colonnes d'une donnée, d'un lien, ou d'une patte : REL-001/ENT-002, REL-001/rôle."""
        rel, _, patte = ref.partition("/")
        r = self.rels.get(rel)
        if r is None:
            return self.place(ref)
        pa = porteur(r["pattes"])
        cotes = [x for x in ([pa[1]] if pa else r["pattes"]) if not patte or designe(x, patte)]
        if len(cotes) != 1:
            attendu = " ou ".join(f"{rel}/{x.get('role') or x['entite']}" for x in visees(r))
            raise ValueError(f"{ref} : ne désigne pas un seul lien ; attendu : {attendu}")
        return self.place(rel if pa else f"{rel}/{cotes[0].get('role') or cotes[0]['entite']}")

    def meme_table(self, c: dict, refs: list[str], t: dict | None = None) -> tuple[dict, list[str]]:
        """La seule table qui porte ces éléments, et leurs colonnes. Une contrainte de la base ne regarde qu'une ligne."""
        lieux = [self.lieu(x) for x in refs]
        t = t or lieux[0][0]
        if dehors := [x for x, (autre, _) in zip(refs, lieux) if autre is not t]:
            raise ValueError(f"{c['id']} ({c['type']}) : {', '.join(dehors)} n'est pas dans la table {t['nom']}, la base ne peut pas "
                             "le garantir ; donne à la règle la destination `application`")
        return t, [x for _, cols in lieux for x in cols]

    def condition(self, c: dict, t: dict) -> dict | None:
        """Condition `si` d'une contrainte, sur une donnée de la même table."""
        if "si" not in c:
            return None
        _, (col,) = self.meme_table(c, [c["si"]["attribut"]], t)
        if "valeurs" in c["si"]:
            self.sans_json(t, [col])
        return {"colonne": col, **{k: v for k, v in c["si"].items() if k != "attribut"}}

    def liens(self, enfant: dict, parent: dict) -> list[list[str]]:
        """Colonnes [enfant, parent] de l'unique clé étrangère qui relie deux tables."""
        fk = [f for f in enfant["cles_etrangeres"] if f["table"] == parent["nom"]]
        if len(fk) != 1:
            raise ValueError(f"{enfant['nom']} et {parent['nom']} : une seule association directe attendue")
        return [list(x) for x in zip(fk[0]["colonnes"], fk[0]["colonnes_cibles"])]

    def contraintes(self) -> None:
        for e in self.mcd["entites"]:
            i, t = e["identifiant"], self.tables[e["id"]]
            cols = [c for a in i["attributs"] for c in self.place(a)[1]]
            for parent in i.get("relatif_a") or []:
                cols = [x[0] for x in self.liens(t, self.tables[parent])] + cols
            if cols:
                self.unique(t, cols, [e["id"]])
        for a in self.dico.values():
            if a.get("valeurs") and a["id"] in self.places and not any(
                    c["type"] == "valeurs" and c["attribut"] == a["id"] for c in self.mcd["contraintes"]):
                self.check(a["id"], {"type": "valeurs", "valeurs": a["valeurs"]}, [a["id"]])
        for c in self.mcd["contraintes"]:
            getattr(self, f"c_{c['type']}")(c)

    def check(self, att: str, expr: dict, justifie: list[str], suffixe: str = "") -> None:
        t, (col,) = self.place(att)
        expr = {"type": expr["type"], "colonne": col, **{k: v for k, v in expr.items() if k != "type"}}
        self._check(t, col + suffixe, expr, justifie)

    def _check(self, t: dict, base: str, expr: dict, justifie: list[str]) -> None:
        self.sans_json(t, [expr[k] for k in ("colonne", "gauche", "droite") if k in expr])     # vide ou rempli : permis
        nom = self.nom("ck", t["nom"], base)
        n = sum(k["nom"] == nom or re.fullmatch(re.escape(nom) + r"_?\d+", k["nom"]) is not None for k in t["checks"])
        t["checks"].append({"nom": nom if not n else self.nom("ck", t["nom"], base, str(n + 1)),
                            "expression": expr, "justifie_par": justifie})

    def c_valeurs(self, c: dict) -> None:
        self.check(c["attribut"], {"type": "valeurs", "valeurs": c["valeurs"]}, c["justifie_par"])

    def c_intervalle(self, c: dict) -> None:
        self.check(c["attribut"], {"type": "intervalle", "min": c["min"], "max": c["max"],
                                   "min_exclu": c.get("min_exclu", False), "max_exclu": c.get("max_exclu", False)},
                   c["justifie_par"])

    def c_comparaison(self, c: dict) -> None:
        (t, (g,)), (t2, (d,)) = self.place(c["gauche"]), self.place(c["droite"])
        if t is not t2:
            raise ValueError(f"{c['id']} : comparaison entre deux tables, à traiter dans l'application")
        self._check(t, f"{g}_{d}", {"type": "comparaison", "gauche": g, "operateur": c["operateur"], "droite": d},
                    c["justifie_par"])

    def c_unique(self, c: dict) -> None:
        t, cols = self.meme_table(c, c["attributs"])
        if "valeurs" in c.get("si", {}):
            a = c["si"]["attribut"]
            # L'index filtré de SQL Server compare selon le classement de la colonne : une liste fermée lève le doute.
            if a in self.dico and self.dico[a]["type"] == "texte" and not self.dico[a].get("valeurs") and not any(
                    x["type"] in ("valeurs", "transitions") and x["attribut"] == a for x in self.mcd["contraintes"]):
                raise ValueError(f"{c['id']} : {a} ({self.dico[a]['nom']}) est un texte libre ; donne sa liste de valeurs avant d'en "
                                 "faire la condition d'une unicité")
        self.unique(t, cols, c["justifie_par"], self.condition(c, t))

    def c_condition(self, c: dict) -> None:
        refs = c.get("obligatoires", []) + c.get("vides", [])
        t, _ = self.meme_table(c, [c["si"]["attribut"], *refs])
        remplies, vides = ([x for r in c.get(k, []) for x in self.lieu(r)[1]] for k in ("obligatoires", "vides"))
        si = self.condition(c, t)
        self._check(t, "_".join([si["colonne"], *remplies, *vides]), {"type": "condition", "si": si, "obligatoires": remplies,
                                                                      "vides": vides}, c["justifie_par"])

    def c_exclusion(self, c: dict) -> None:
        t, cols = self.meme_table(c, c["elements"])
        self._check(t, "_".join(cols), {"type": "presence", "colonnes": cols, "mode": c["mode"]}, c["justifie_par"])

    def c_format(self, c: dict) -> None:
        self.check(c["attribut"], {"type": "format", "modeles": c["modeles"]}, c["justifie_par"], "_format")

    def c_maximum(self, c: dict) -> None:
        t, (col,) = self.lieu(c["association"] + (f"/{c['patte']}" if c.get("patte") else ""))
        if any(u["colonnes"] == [col] and not u.get("condition") for u in t["uniques"]) or t["cle_primaire"]["colonnes"] == [col]:
            raise ValueError(f"{c['id']} : le modèle ne permet déjà qu'un seul lien par élément, ce maximum est sans effet")
        f = next(f for f in t["cles_etrangeres"] if f["colonnes"] == [col])
        si = self.condition(c, t)
        t.setdefault("maximums", []).append({
            "nom": self.nom("tr", t["nom"], "maximum", col), "colonne": col, "table": f["table"], "cible": f["colonnes_cibles"][0],
            "max": c["max"], **({"condition": si} if si else {}), "justifie_par": c["justifie_par"]})

    def c_transitions(self, c: dict) -> None:
        t, (col,) = self.place(c["attribut"])
        if any(x["colonne"] == col for x in t["transitions"]):
            raise ValueError(f"{c['id']} : ce cycle de vie est déjà décrit par une autre contrainte")
        interdits = []
        for i in c.get("interdit_si", []):
            autre, (acol,) = self.place(i["attribut"])
            if any(f["origine"] == i["association"] and f["table"] == t["nom"] for f in autre["cles_etrangeres"]):
                liens = [[p, e] for e, p in self.liens(autre, t)]
            else:
                liens = self.liens(t, autre)
            # liens : [colonne de cette table, colonne de l'autre table]
            interdits.append({"vers": i["vers"], "table": autre["nom"], "liens": liens, "colonne": acol,
                              "valeurs": i["valeurs"]})
        t["transitions"].append({"nom": self.nom("tr", t["nom"], col), "colonne": col, "initiales": c["initiales"],
                                 "transitions": c["transitions"], "interdit_si": interdits,
                                 "justifie_par": c["justifie_par"]})
        if not any(k["expression"].get("colonne") == col and k["expression"]["type"] == "valeurs" for k in t["checks"]):
            etats = list(dict.fromkeys(c["initiales"] + [x for p in c["transitions"] for x in p]))
            self._check(t, col, {"type": "valeurs", "colonne": col, "valeurs": etats}, c["justifie_par"])

    def c_verrou(self, c: dict) -> None:
        source, (col,) = self.place(c["attribut"])
        self.sans_json(source, [col])
        cible = self.tables.get(c["cible"])
        if cible is None:
            raise ValueError(f"{c['id']} : {c['cible']} n'est pas une table")
        liens = [] if cible is source else self.liens(cible, source)
        libres = [x for a in c.get("sauf", []) for x in self.place(a)[1]]
        if libres:      # une modification permise laisse sa trace
            libres += [x["nom"] for x in cible["colonnes"] if x["origine"] in ("decision:modification", "decision:version")]
        # Une valeur calculée ne change qu'avec ses données : ce sont elles que le verrou compare.
        libres += [x["nom"] for x in cible["colonnes"] if x.get("calcul")]
        cible["verrous"].append({"nom": self.nom("tr", cible["nom"], "verrou", str(len(cible["verrous"]) + 1)),
                                 "condition": {"table": source["nom"], "liens": liens, "colonne": col,
                                               "valeurs": c["valeurs"]},
                                 "colonnes_libres": libres, "justifie_par": c["justifie_par"]})

    def defauts_index(self, d: dict) -> list[str]:
        """Un index désigne une table, et des colonnes de cette table. À appeler une fois les tables construites."""
        t = self.tables.get(d["table"])
        if t is None:
            return [f"index : {d['table']} ne donne pas de table"]
        pb = []
        for a in d["attributs"]:
            if a not in self.places:
                pb.append(f"index sur {t['nom']} : {a} ne correspond à aucune colonne")
            elif self.places[a][0] != d["table"]:
                pb.append(f"index sur {t['nom']} : {a} est une colonne de {self.tables[self.places[a][0]]['nom']}")
            elif a in self.dico and self.dico[a]["type"] == "json":
                pb.append(f"index sur {t['nom']} : {self.places[a][1][0]} est un contenu JSON, il ne s'indexe pas")
        return pb

    def index(self) -> None:
        def couvert(t: dict, cols: list[str]) -> bool:
            autres = [t["cle_primaire"]["colonnes"]] + [u["colonnes"] for u in t["uniques"] if not u["ignore_nuls"] and not u.get("condition")] \
                + [i["colonnes"] for i in t["index"]]
            exactes = [u["colonnes"] for u in t["uniques"] if u["ignore_nuls"] and not u.get("condition")]
            return any(a[:len(cols)] == cols for a in autres) or cols in exactes

        def ajouter(t: dict, cols: list[str]) -> None:
            if not couvert(t, cols):
                t["index"].append({"nom": self.nom("ix", t["nom"], *cols), "colonnes": cols})

        for d in self.dec["index"]:
            if pb := self.defauts_index(d):
                raise ValueError(pb[0])
            ajouter(self.tables[d["table"]], [x for a in d["attributs"] for x in self.place(a)[1]])
        for t in self.tables.values():
            for f in t["cles_etrangeres"]:
                if f["colonnes"][:1] != t["cle_primaire"]["colonnes"]:      # la clé d'un sous-type est déjà un index
                    ajouter(t, f["colonnes"])

    def avertir_noms(self) -> None:
        """Noms permis parce que le script les cite, mais que toute requête devra citer aussi."""
        for t in self.tables.values():
            for quoi, nom in [(f"table {t['nom']}", t["nom"])] + [(f"{t['nom']}.{c['nom']}", c["nom"]) for c in t["colonnes"]]:
                if bases := bases_reservant(nom):
                    self.avert.append(f"{quoi} : mot réservé ({', '.join(bases)}), à citer dans chaque requête ; un autre nom serait plus simple")
        if self.dec["nommage"] == "PascalCase" and self.moteur in ("postgresql", "oracle"):
            self.avert.append({"postgresql": "PascalCase : sur PostgreSQL, chaque nom devra être écrit entre guillemets dans les requêtes",
                               "oracle": "PascalCase : Oracle met les noms en majuscules, DateDebut devient DATEDEBUT"}[self.moteur]
                              + " ; snake_case est conseillé")

    def avertir_oracle(self) -> None:
        if self.moteur == "oracle" and (any(v["condition"]["liens"] for t in self.tables.values() for v in t["verrous"]) or any(
                x["interdit_si"] for t in self.tables.values() for x in t["transitions"])):
            self.avert.append("accès simultanés sur Oracle : les triggers verrouillent les lignes liées avant de décider, mais ce "
                              "comportement n'est pas prouvé, faute de base Oracle pour l'essayer ; à tester avec deux sessions "
                              "avant la mise en service")

    def avertir_maximums(self) -> None:
        """Compter des lignes à deux en même temps : chaque base attend, mais pas de la même façon."""
        if not any(t.get("maximums") for t in self.tables.values()):
            return
        rejouer = "deux ajouts simultanés pour le même élément peuvent s'attendre l'un l'autre : la base annule alors l'un d'eux (erreur {}), que l'application rejoue"
        suite = {"sqlserver": rejouer.format(1205), "mysql": rejouer.format(1213) + " ; et chaque ligne est jugée dès qu'elle est écrite : "
                 "un échange entre deux éléments déjà au maximum, en un seul UPDATE, est refusé même si le résultat est juste ; libère "
                 "d'abord une place, en plusieurs instructions",
                 "postgresql": "garanti au niveau d'isolation habituel, READ COMMITTED ; en REPEATABLE READ, deux ajouts simultanés "
                               "pourraient le dépasser",
                 "oracle": "non prouvé, faute de base Oracle pour l'essayer ; à tester avec deux sessions avant la mise en service"}
        if self.moteur in suite:
            self.avert.append(f"nombre maximum de liens : {suite[self.moteur]}")

    def avertir_schema(self) -> None:
        if (s := self.dec.get("schema")) and self.moteur in ("sqlserver", "postgresql"):
            self.avert.append(f"schéma {s} : l'application écrit {s}.table, ou règle " + (
                "le schéma par défaut de son utilisateur" if self.moteur == "sqlserver" else "search_path") + ("" if self.dec.get("droits") else " ; ses droits restent à donner"))

    def avertir_reprise(self) -> None:
        """Ce qui reste à faire autour d'une reprise de données, selon la base choisie."""
        if not self.dec.get("reprise_existant") or not any(c["auto"] for t in self.tables.values() for c in t["colonnes"]):
            return
        suite = {"postgresql": "une fois les lignes reprises, recaler chaque numéro automatique avec setval, au-dessus du plus "
                               "grand numéro repris",
                 "oracle": "une fois les lignes reprises, recaler chaque numéro automatique : ALTER TABLE … MODIFY … GENERATED BY "
                           "DEFAULT AS IDENTITY (START WITH LIMIT VALUE)",
                 "sqlserver": "entourer les insertions de chaque table de SET IDENTITY_INSERT … ON et OFF ; une ligne refusée par un "
                              "trigger annule toute la transaction, donc reprendre par petits lots"}.get(self.moteur)
        if suite:
            self.avert.append(f"reprise de l'existant : {suite}")

    def avertir_classement(self) -> None:
        """Ce que la base choisie ne sait pas faire d'un classement insensible."""
        if self.dec.get("classement") in (None, "sensible"):
            return
        if self.moteur == "postgresql":
            self.avert.append("classement insensible : avant PostgreSQL 18, LIKE est refusé sur ces textes ; "
                              "pour une recherche partielle, écrire COLLATE \"C\" dans la requête")
        elif self.moteur == "oracle":
            self.avert.append("classement insensible : sur Oracle, il s'applique aux unicités et aux comparaisons du schéma ; une "
                              "recherche de l'application reste sensible, sauf avec NLSSORT ou NLS_COMP=LINGUISTIC")

    def construire(self) -> dict[str, Any]:
        if pb := defauts_decisions(self.mcd, self.dec):
            raise ValueError(pb[0])
        self.entites(), self.associations(), self.techniques(), self.calculs(), self.contraintes(), self.index(), self.verifier_calculs()
        self.avertir_noms(), self.avertir_schema(), self.avertir_oracle(), self.avertir_maximums(), self.avertir_classement(), self.avertir_reprise()
        noms = [t["nom"].lower() for t in self.tables.values()]
        if len(set(noms)) < len(noms):
            raise ValueError("deux tables portent le même nom : renomme une entité ou une association")
        for r in self.regles:
            if "application" in (r["destination"] or []):
                self.hors.append(f"{r['id']} {r['enonce']}" + (f" : {r['explication']}" if r.get("explication") else ""))
        self.dire_specialisations(), self.reponses()
        tables = _ordonner(list(self.tables.values()))
        _dedoublonner(tables, self.longueur_max)
        return {"type": "relationnel", "tables": tables,
                "avertissements": self.avert, "hors_base": self.hors}


def _dedoublonner(tables: list[dict], longueur: int = LONGUEUR_MAX_NOM) -> None:
    """Un nom de contrainte, d'index ou de trigger est unique dans tout le schéma (exigé par plusieurs bases)."""
    vus = {t["nom"].lower() for t in tables}
    for t in tables:
        for o in [t["cle_primaire"], *(o for k in ("uniques", "cles_etrangeres", "checks", "index", "transitions",
                                                    "verrous", "maximums") for o in t.get(k, []))]:
            base, n = o["nom"], 2
            while o["nom"].lower() in vus:
                o["nom"] = f"{base[:longueur - 4]}_{n}"
                n += 1
            vus.add(o["nom"].lower())


def _ordonner(tables: list[dict]) -> list[dict]:
    """Tables référencées d'abord ; à égalité, ordre alphabétique. Un cycle garde l'ordre alphabétique."""
    reste, out, faits = sorted(tables, key=lambda t: t["nom"]), [], set()
    while reste:
        t = next((t for t in reste if {f["table"] for f in t["cles_etrangeres"]} <= faits | {t["nom"]}), reste[0])
        reste.remove(t)
        out.append(t)
        faits.add(t["nom"])
    return out


def construire(dico: dict, regles: dict, mcd: dict, decisions: dict) -> dict:
    return Constructeur(dico, regles, mcd, decisions).construire()
