"""Droits décidés par l'utilisateur (`decisions.droits`) : contrôle, essai rôle par rôle, et ce qu'il faut en dire.

Rien n'est supposé : une action non écrite est refusée. L'écriture en SQL est dans `droits_sql.py`. Les droits ne sont pas dans
le schéma neutre : ils changent sans que les tables changent, et ont leur propre script, `sortie/droits.<moteur>.sql`.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import ModuleType
from typing import Any

from moteur import dialectes, droits_sql, preuves, valeurs
from moteur.commun import charger, famille
from moteur.dialectes.reserves import bases_reservant
from moteur.mld import mots

ACTIONS = ("lire", "ajouter", "modifier", "supprimer")
COMPARABLES = ("texte", "entier", "grand_entier", "uuid")
SYSTEME = frozenset("public none root postgres sa dbo guest sys system dba connect resource session_user current_user system_user "
                    "current_role information_schema".split())
# Jugés ici en entier : le `$` d'un motif de schéma laisse passer un saut de ligne final.
ROLE, CONTEXTE = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,29}"), re.compile(r"[a-z][a-z0-9_]{0,29}")
PREFIXES = ("pg_", "db_", "sddm_", "mysql", "sys")
_GESTE = r"(li(re|t)|voi(r|t)|consult\w+|cre(er|ation)|ajout\w*|saisi\w*|modifi\w+|corrig\w+|supprim\w+|suppression|valid\w+|lecture|acces)"
# Une règle qui parle de personnes et de ce qu'elles font. « Seul un livre disponible peut être prêté » n'en est pas une.
PARLE_DE_DROITS = re.compile(
    rf"\bseule?s?\b[^.;]{{0,80}}\bpeu(t|vent) (?!etre)|\b(a|ont|sans) (le |les |aucun )?droits? (de|d)\b|\bdroits? (d )?acces\b|\bhabilit\w+|"
    rf"\bautorise[es]* a {_GESTE}\b|\b{_GESTE} [^.;]{{0,40}}\breserve[es]* (a|aux?)\b|\b(n a|n ont) pas acces\b|\bne (voit|voient|peu(t|vent) (voir|consulter)) que\b|"
    r"\bconfidentiel\w*")


# --- décision -> tables et colonnes ----------------------------------------------------
def _colonne(t: dict, ref: str, tables: list[dict]) -> str | None:
    """Colonne désignée par ATT-nnn, REL-nnn, REL-nnn/patte, « societe » ou « cree_par »."""
    if ref in ("societe", "cree_par"):
        origine = {"societe": "decision:societe", "cree_par": "decision:creation"}[ref]
        return next((c["nom"] for c in t["colonnes"] if c["origine"] == origine and c["type"]["base"] == "texte"), None)
    if ref.startswith("ATT-"):
        return next((c["nom"] for c in t["colonnes"] if c["origine"] == ref), None)
    rel, _, patte = ref.partition("/")
    cible = next((x["nom"] for x in tables if x["origine"] == patte), None)
    trouvees = [f for f in t["cles_etrangeres"] if f["origine"] == rel and (not patte or patte == f.get("patte") or f["table"] == cible)]
    return trouvees[0]["colonnes"][0] if len(trouvees) == 1 else None


def _nom(role: str) -> list[str]:
    if not ROLE.fullmatch(role):
        return [f"droits, {role!r} : nom invalide, des lettres sans accent, des chiffres et « _ », 30 au plus, une lettre d'abord"]
    n = role.lower()
    bases = bases_reservant(role) or (["rôle ou compte du système"] if n in SYSTEME or n.startswith(PREFIXES) else [])
    return [f"droits, {role} : nom réservé ({', '.join(bases)}) ; choisis-en un autre"] if bases else []


def resoudre(droits: list[dict], tables: list[dict], moteur: str) -> tuple[list[dict], list[str]]:
    """(rôles, défauts). Rôle : nom, description, sources, acces {table: {action: {colonnes, lignes}}}."""
    par_origine, roles, pb, vus = {t["origine"]: t for t in tables}, [], [], set()
    for r in droits:
        ici, acces = f"droits, {r['role']}", {}
        pb += _nom(r["role"])
        if r["role"].lower() in vus:
            pb.append(f"{ici} : rôle écrit deux fois, réunis ses droits")
        vus.add(r["role"].lower())
        for x in r["tables"]:
            t = par_origine.get(x["table"])
            if t is None:
                pb.append(f"{ici} : {x['table']} ne donne pas de table")
                continue
            ou, cols = f"{ici} sur {t['nom']}", {c["nom"]: c for c in t["colonnes"]}
            colonnes = lignes = None
            if "colonnes" in x:
                if "modifier" not in x["actions"]:
                    pb.append(f"{ou} : `colonnes` ne limite que « modifier », absent de ces actions")
                colonnes = []
                for a in x["colonnes"]:
                    if (c := _colonne(t, a, tables)) is None:
                        pb.append(f"{ou} : {a} n'est pas une colonne de cette table")
                    elif cols[c].get("calcul") or cols[c]["auto"]:
                        pb.append(f"{ou} : {c} est remplie par la base, personne ne la modifie")
                    else:
                        colonnes.append(c)
                # Comme pour un verrou : une modification permise laisse sa trace.
                colonnes += [c["nom"] for c in t["colonnes"] if c["origine"] in ("decision:modification", "decision:version") and c["nom"] not in colonnes]
            if "lignes" in x:
                egale, c = x["lignes"]["egale"], _colonne(t, x["lignes"]["colonne"], tables)
                if egale != "utilisateur" and not CONTEXTE.fullmatch(egale["contexte"]):
                    pb.append(f"{ou} : valeur de session {egale['contexte']!r} invalide, des minuscules sans accent, des chiffres et « _ », 30 au plus")
                elif c is None:
                    pb.append(f"{ou} : {x['lignes']['colonne']} n'est pas une colonne de cette table ; une condition ne regarde que la ligne elle-même")
                elif cols[c]["type"]["base"] not in (("texte",) if egale == "utilisateur" else COMPARABLES):
                    pb.append(f"{ou} : {c} ne se compare pas à {'un nom d’utilisateur' if egale == 'utilisateur' else 'une valeur de session'}, "
                              f"son type est {cols[c]['type']['base']}")
                else:
                    lignes = {"colonne": c, "contexte": None if egale == "utilisateur" else egale["contexte"]}
            ici_ = acces.setdefault(t["nom"], {})
            for a in x["actions"]:
                if a in ici_:
                    pb.append(f"{ou} : « {a} » est décidé deux fois")
                ici_[a] = {"colonnes": colonnes if a == "modifier" else None, "lignes": lignes}
        if not r["tables"]:
            pb.append(f"{ici} : aucun droit ; donne-lui une table, ou retire ce rôle")
        for t, a in acces.items():
            for k in ("modifier", "supprimer"):
                if k in a and "lire" not in a:
                    pb.append(f"{ici} sur {t} : « {k} » sans « lire », la base doit lire la ligne pour la trouver ; ajoute « lire »")
                elif k in a and a["lire"]["lignes"] and a[k]["lignes"] != a["lire"]["lignes"]:
                    pb.append(f"{ici} sur {t} : « {k} » doit porter la même condition que « lire » : on ne change pas une ligne qu'on ne voit pas")
        roles.append({"nom": r["role"], "description": r["description"], "sources": r["sources"], "acces": acces})
    cles = sorted({x["lignes"]["contexte"] for r in roles for a in r["acces"].values() for x in a.values() if x["lignes"] and x["lignes"]["contexte"]})
    if moteur == "oracle" and len(cles) > 1:
        pb.append(f"droits : sur Oracle, une seule valeur de session est prise en charge, et il y en a {len(cles)} ({', '.join(cles)})")
    return roles, pb


def defauts(dec: dict, tables: list[dict], connus: set[str]) -> list[str]:
    """Contrôle de la décision, un message par défaut. `connus` : règles et questions qui existent."""
    if not (droits := dec.get("droits")):
        return []
    moteur = dec["moteur"]["nom"]
    if moteur not in dialectes.RELATIONNELS:
        return [f"droits : aucun traducteur pour {dec['moteur']['saisi'] or moteur} ; retire `droits` et garde le besoin dans `notes.droits`"]
    return resoudre(droits, tables, moteur)[1] + [
        f"droits, {r['role']} : source inconnue {s}" for r in droits for s in r["sources"] if s not in connus]


def regles_oubliees(projet: Path) -> list[str]:
    """Règles qui parlent de droits et qu'aucun rôle ne cite. Signalées, jamais transformées d'office."""
    dec, regles = charger(projet, "decisions"), charger(projet, "regles")
    if not dec or not regles or famille(projet) or dec.get("moteur", {}).get("nom") not in dialectes.RELATIONNELS:
        return []
    citees = {s for r in dec.get("droits") or [] for s in r["sources"]}
    return [f"{r['id']} « {' '.join(r['enonce'].split())} » semble parler de droits et n'est reprise par aucun rôle de `droits` : à décider avec "
            "l'utilisateur, ou à laisser à l'application" for r in regles["regles"]
            if r["id"] not in citees and PARLE_DE_DROITS.search(" ".join(mots(r["enonce"])).lower())]


# --- ce qu'il faut savoir ----------------------------------------------------------------
def _conditions(roles: list[dict]) -> list[tuple[dict, str, str, dict]]:
    return [(r, t, a, x["lignes"]) for r in roles for t, acces in r["acces"].items() for a, x in acces.items() if x["lignes"]]


def en_clair(l: dict) -> str:
    return f"{l['colonne']} = " + (f"« {l['contexte']} » de la session" if l["contexte"] else "l'utilisateur connecté")


def _sans_lignes(roles: list[dict]) -> list[dict]:
    return [{**r, "acces": {t: {a: {**x, "lignes": None} for a, x in acces.items()} for t, acces in r["acces"].items()}} for r in roles]


def _groupes(roles: list[dict]) -> list[tuple[str, str, str, list[str]]]:
    out: dict[tuple[str, str, str], list[str]] = {}
    for r, t, a, l in _conditions(roles):
        out.setdefault((r["nom"], t, en_clair(l)), []).append(a)
    return [(*k, v) for k, v in out.items()]


def _liens_aveugles(mpd: dict, roles: list[dict], moteur: str) -> list[str]:
    """Une clé étrangère vérifie que la ligne liée existe, pas que le rôle la voit : la base ne le refuse pas, il faut le dire."""
    out = []
    for r in roles:
        liens = []
        for t in mpd["tables"]:
            a = r["acces"].get(t["nom"], {})
            for f in t["cles_etrangeres"]:
                libres = a["modifier"]["colonnes"] if "modifier" in a else []
                ecrit = "ajouter" in a or libres is None or f["colonnes"][0] in libres
                lit = r["acces"].get(f["table"], {}).get("lire")
                if ecrit and (lit is None or lit["lignes"] and moteur != "mysql"):
                    liens.append(f"{t['nom']} vers {f['table']}")
        if liens:
            out.append(f"{r['nom']} peut lier une ligne à une autre qu'il ne lit pas ({', '.join(dict.fromkeys(liens))}) : la base vérifie qu'elle existe, pas qu'il la voit. "
                       "Il apprend ainsi si un identifiant existe, et sa ligne compte pour l'autre (nombre maximum, suppression refusée) ; si ce n'est pas "
                       "voulu, l'application vérifie le lien avant d'écrire")
    return out


def a_savoir(mpd: dict, roles: list[dict], moteur: str) -> list[str]:
    out = ["le script de droits se joue après celui du schéma, et de nouveau en entier après chaque évolution des tables : un script de migration "
           "ne contient aucun droit", "il ne crée ni utilisateur ni mot de passe : l'administrateur rattache chaque compte à son rôle"]
    out += _liens_aveugles(mpd, roles, moteur)
    if moteur == "oracle":
        out.append("Oracle : rien de ce script n'a été essayé, faute de base Oracle")
    conditions = _conditions(roles)
    if not conditions or moteur == "mysql":
        return out
    out.append("tables à lignes filtrées : qui n'a aucun de ces rôles n'y voit aucune ligne, même le propriétaire des tables, sauf un superutilisateur PostgreSQL ou le compte SYS d'Oracle ; suspends le filtre avant une "
               "migration ou une reprise de données (commande en tête du script), sinon elle passerait à côté des lignes sans le dire")
    if any(l["contexte"] for *_, l in conditions):
        quand = ("au début de chaque transaction (set_config avec true), sinon celle d'un autre utilisateur peut servir dans un pool" if moteur == "postgresql" else
                 "à chaque connexion prise, sinon celle de l'utilisateur précédent peut rester")
        out.append(f"la valeur de session vient de l'application, qui la pose {quand} : un utilisateur qui lance lui-même du SQL peut la choisir ; ne lui donne pas d'accès direct"
                   + (", et pose-la avec @read_only = 1" if moteur == "sqlserver" else ""))
    for r in roles:
        for t, a in r["acces"].items():
            if siennes := [k for k in ("modifier", "supprimer") if k in a and a[k]["lignes"] and not a["lire"]["lignes"]]:
                out.append(f"{r['nom']} lit toutes les lignes de {t}, mais ne peut {' ou '.join(siennes)} que les siennes : une instruction qui touche aussi celle d'autrui "
                           + ("est refusée en entier (sur PostgreSQL et Oracle, elle l'ignorerait sans rien dire) ; l'application vise ses seules lignes"
                              if moteur == "sqlserver" else "l'ignore sans rien dire (sur SQL Server, elle serait refusée en entier) ; l'application vérifie le nombre de lignes atteintes"))
    filtrees = {(r["nom"], t) for r, t, a, _ in conditions if a == "lire"}
    for t in mpd["tables"]:
        for c in t["colonnes"]:
            if c["nullable"] and (qui := [r["nom"] for r in roles if any(x is r and y == t["nom"] and a == "lire" and l["colonne"] == c["nom"]
                                                                       for x, y, a, l in conditions)]):
                out.append(f"{t['nom']}.{c['nom']} peut être vide : une ligne sans valeur est invisible pour {', '.join(qui)}")
        for r in roles:
            lit = r["acces"].get(t["nom"], {}).get("lire")
            for parent in sorted({f["table"] for f in t["cles_etrangeres"]}) if lit and not lit["lignes"] else []:
                if (r["nom"], parent) in filtrees:
                    out.append(f"{r['nom']} lit toutes les lignes de {t['nom']}, alors qu'il ne lit qu'une partie de {parent}, à quoi elles sont liées")
    if moteur == "oracle":
        out.append("Oracle : le filtre des lignes demande le droit EXECUTE sur DBMS_RLS, donné par un administrateur, et une édition qui a VPD "
                   "(Enterprise ou Free). Une procédure du propriétaire, et peut-être une vue, voit toutes les lignes (en tête du script : comment l'éviter)")
    return out


# --- génération et essai -------------------------------------------------------------------
def preparer(d: ModuleType, mpd: dict, dec: dict, projet: str) -> tuple[list[dict], str, dict]:
    """(rôles à essayer, script, bilan). Lève ValueError si la décision est fausse."""
    roles, pb = resoudre(dec["droits"], mpd["tables"], d.NOM)
    if pb:
        raise ValueError(pb[0])
    # MySQL ne filtre pas les lignes : la règle n'est pas perdue, elle revient à l'application.
    application = [f"{r} sur {t} : {', '.join(actions)} seulement les lignes où {l}. MySQL ne sait pas le garantir : l'application ajoute cette "
                   "condition à chaque requête" for r, t, l, actions in _groupes(roles)] if d.NOM == "mysql" else []
    bilan = {"verdict": "non_teste", "raison": "le schéma a un problème, à corriger d'abord", "essais": 0, "non_prouves": [], "application": application,
             "a_savoir": a_savoir(mpd, roles, d.NOM)}
    if d.NOM == "mysql":
        roles = _sans_lignes(roles)
    return roles, droits_sql.script(d, mpd, roles, projet, application), bilan


class _Essai:
    """Chaque droit donné doit passer, chaque droit non donné doit être refusé, et une ligne d'autrui rester hors d'atteinte."""

    def __init__(self, d: ModuleType, mpd: dict, roles: list[dict], acteur) -> None:
        self.d, self.mpd, self.roles, self.acteur = d, mpd, roles, acteur
        self.n, self.pb, self.non_prouves = 0, [], []

    def _impossible(self, phrase: str) -> None:
        """Compté comme un essai : le rapport ne dit pas concluant ce qui n'a pas eu lieu."""
        self.n += 1
        self.non_prouves.append(phrase)

    def _litteral(self, v: Any) -> str:
        if isinstance(v, (bytes, bytearray)):
            return f"X'{bytes(v).hex()}'"
        return str(v) if isinstance(v, int) else self.d.litteral(str(v), "texte")

    def _scene(self, t: dict, l: dict | None, compte: str) -> tuple[preuves.Scene, str, str | None]:
        """Une ligne ; avec une condition, une ligne permise puis une ligne d'autrui."""
        s = preuves.Scene(self.d, self.mpd)
        if l is None:
            return s, s.creer(t["nom"], {}), None
        col = l["colonne"]
        if l["contexte"] is None:
            place = next(c for c in t["colonnes"] if c["nom"] == col)["type"].get("longueur")
            if place and place < len(compte):
                raise preuves.Impossible(f"{t['nom']}.{col} ({place} caractères) ne peut pas contenir le nom du compte d'essai ({len(compte)})")
            return s, s.creer(t["nom"], {}, {col: compte}), s.creer(t["nom"], {}, {col: "autre"})
        a = s.creer(t["nom"], {}, remplis={col})
        lue = s.par_alias[a][1][col]
        garde = len(s.sql)
        b = s.creer(t["nom"], {}, remplis={col})
        if s.par_alias[b][1][col] != lue:
            return s, a, b
        del s.sql[garde:], s.lignes[t["nom"]][-1]
        c = next(c for c in t["colonnes"] if c["nom"] == col)
        seuls = [k["expression"] for k in t["checks"] if valeurs.colonnes_de(k["expression"]) == [col]]
        autre = next((v for v in valeurs.candidats(c, seuls) if v != lue), None)
        if autre is None or isinstance(lue, preuves.Lien):
            raise preuves.Impossible(f"aucune seconde valeur trouvée pour {t['nom']}.{col}")
        return s, a, s.creer(t["nom"], {}, {col: autre})

    def _valeur(self, s: preuves.Scene, alias: str, col: str):
        """Valeur d'une colonne ; un lien n'est connu qu'une fois ses lignes écrites, l'administrateur la lit."""
        v, ecrit = s.par_alias[alias][1][col], s.trad.lignes[alias][1][col]
        if not isinstance(v, preuves.Lien):
            return lambda lire: v
        return lambda lire: lire(ecrit if isinstance(ecrit, str) else s.trad._ref(*ecrit))

    def _insertion(self, s: preuves.Scene, alias: str):
        """L'ajout, avec ses liens en valeurs : le rôle n'a pas toujours le droit de lire les tables liées."""
        t, vals = s.trad.lignes[alias]
        q = self.d.citer
        return lambda lire: (f"INSERT INTO {s.trad._table(t)} ({', '.join(map(q, vals))}) VALUES ("
                             + ", ".join(v if isinstance(v, str) else self._litteral(lire(s.trad._ref(*v))) for v in vals.values()) + ")")

    @staticmethod
    def _sans(s: preuves.Scene, alias: str) -> list[str]:
        """Les autres lignes : celle-ci s'ajoute sous le rôle, pas dans la préparation."""
        ajout = s.trad.inserer(alias, *s.trad.lignes[alias])
        return [x for x in s.sql if x != ajout]

    def _essayer(self, phrase: str, role: dict, attendu: int | str | None, sql, prep: list[str] = (), contexte=None) -> None:
        """`attendu` : « refus », un nombre de lignes, ou None si seul le droit compte."""
        self.n += 1
        code, message, n = self.acteur.essayer(list(prep), role["nom"], contexte or {}, sql if callable(sql) else lambda lire: sql)
        phrase = f"{role['affiche']} : {phrase}"
        if attendu == "refus":
            if code is None:
                self.pb.append(f"{phrase} devait être refusé, la base l'accepte")
            elif code not in self.acteur.REFUS:
                self.non_prouves.append(f"{phrase} : refusé, mais pour une autre raison : {message}")
        elif code in self.acteur.REFUS:
            self.pb.append(f"{phrase} devait passer, la base le refuse : {message}")
        elif code is not None:
            self.non_prouves.append(f"{phrase} : la base refuse pour une autre raison : {message}")
        elif attendu is not None and n != attendu:
            self.pb.append(f"{phrase} : {n} ligne(s) atteinte(s), {attendu} attendue(s)")

    def table(self, role: dict, t: dict) -> None:
        nom, q, acces = preuves.Traducteur(self.d, self.mpd)._table(t), self.d.citer, role["acces"].get(t["nom"], {})
        ecrites = [c["nom"] for c in t["colonnes"] if not c["auto"] and not c.get("calcul") and c["nom"] not in t["cle_primaire"]["colonnes"]]
        ecrites = ecrites or [c["nom"] for c in t["colonnes"] if not c["auto"] and not c.get("calcul")]
        ordres = {"lire": f"SELECT COUNT(*) FROM {nom}", "supprimer": f"DELETE FROM {nom}"}

        def meme(c: str) -> str:
            return f"UPDATE {nom} SET {q(c)} = {q(c)}"
        for action in ACTIONS:
            ici, x = f"{action} dans {t['nom']}", acces.get(action)
            permises = [c for c in ecrites if x is None or x["colonnes"] is None or c in x["colonnes"]]
            if action == "modifier" and not permises:
                self._impossible(f"{role['affiche']} : {ici} : aucune colonne à modifier")
                continue
            sql = ordres.get(action) or (meme(permises[0]) if action == "modifier" else None)
            if x is None and sql:
                self._essayer(ici, role, "refus", sql)
                continue
            l = x and x["lignes"]
            try:
                s, a, b = self._scene(t, l, self.acteur.compte(role["nom"]))
                contexte = {l["contexte"]: self._valeur(s, a, l["colonne"])} if l and l["contexte"] else {}
            except (preuves.Impossible, ValueError) as exc:
                self._impossible(f"{role['affiche']} : {ici} : {exc}")
                continue
            if action == "ajouter":
                self._essayer(ici, role, "refus" if x is None else 1, self._insertion(s, a), self._sans(s, a), contexte)
                if l:
                    self._essayer(f"{ici} une ligne d'autrui", role, "refus", self._insertion(s, b), self._sans(s, b), contexte)
                continue
            lignes = s.lignes[t["nom"]]
            miennes = sum(y[l["colonne"]] == s.par_alias[a][1][l["colonne"]] for y in lignes) if l else len(lignes)
            viser = lambda alias, ordre: lambda lire: ordre  # noqa: E731
            if l and action != "lire" and not acces["lire"]["lignes"]:
                # Il lit la ligne d'autrui : selon la base, un ordre sans condition serait refusé en entier. Chaque ligne s'essaie à part.
                def viser(alias, ordre):
                    v = self._valeur(s, alias, l["colonne"])
                    return lambda lire: f"{ordre} WHERE {q(l['colonne'])} = {self._litteral(v(lire))}"
                self._essayer(f"{ici} une ligne d'autrui", role, self.acteur.AUTRUI, viser(b, sql), s.sql, contexte)
            self._essayer(ici, role, miennes, viser(a, sql), s.sql, contexte)
            if l and action == "lire" and l["contexte"]:
                self._essayer(f"{ici} sans valeur de session", role, 0, sql, s.sql)
            if action == "modifier":
                if hors := next((c for c in ecrites if c not in permises), None):
                    self._essayer(f"modifier {t['nom']}.{hors}", role, "refus", meme(hors))
                if l and l["colonne"] in permises:
                    vers = self._valeur(s, b, l["colonne"])
                    self._essayer(f"{ici} pour donner sa ligne à autrui", role, "refus", lambda lire: viser(a, (
                        f"UPDATE {nom} SET {q(l['colonne'])} = {self._litteral(vers(lire))}"))(lire), s.sql, contexte)


def essayer(base, d: ModuleType, mpd: dict, roles: list[dict], bilan: dict) -> list[str]:
    """Joue le script avec des rôles d'essai au nom unique, puis chaque droit. Les rôles sont supprimés dans tous les cas."""
    if d.NOM not in droits_sql.ACTEURS:
        bilan["raison"] = f"essai des droits non disponible pour {d.LIBELLE}"
        return []
    marque = droits_sql.marque_essai()
    faux = [{**r, "nom": f"{marque}_{i}", "affiche": r["nom"]} for i, r in enumerate(roles)]
    acteur = droits_sql.ACTEURS[d.NOM](base, mpd, [r["nom"] for r in faux])
    try:
        acteur.balayer()
        if pb := base.executer(droits_sql.script(d, mpd, faux, marque, [])):
            pb = [f"script : {x}" for x in pb]
        else:
            acteur.ouvrir()
            e = _Essai(d, mpd, faux, acteur)
            for r in faux:
                for t in mpd["tables"]:
                    e.table(r, t)
            pb = e.pb
            bilan.update(raison=None, essais=e.n, non_prouves=e.non_prouves)
    finally:
        acteur.fermer()
    bilan["verdict"] = "echec" if pb else "teste"
    return pb


# --- ce qu'on en montre ----------------------------------------------------------------------
def reserve(bilan: dict | None) -> str | None:
    """Ce que l'essai des droits ne prouve pas, en une phrase ; None sans droits, ou si tout est prouvé."""
    if not bilan or bilan["verdict"] == "teste" and not bilan["non_prouves"]:
        return None
    return {"teste": f"droits testés, {len(bilan['non_prouves'])} point(s) non prouvé(s)", "echec": "droits EN ÉCHEC : ne pas utiliser ce script",
            "non_teste": f"droits NON TESTÉS : {bilan['raison']}"}[bilan["verdict"]]


def refuse(droits: list[dict], moteur: str) -> str:
    """Ce que la base refuse vraiment."""
    return "tout le reste est refusé" + (", sauf le choix des lignes, que MySQL ne garantit pas" if moteur == "mysql" and any(
        "lignes" in x for r in droits for x in r["tables"]) else "")


def resume(droits: list[dict], nom=str, moteur: str | None = None) -> list[tuple[str, str, str]]:
    """(rôle, ce qu'il peut faire, sources), depuis la décision. `nom` rend le libellé d'un identifiant."""
    out = []
    for r in droits:
        peut = []
        for x in r["tables"]:
            texte = f"{nom(x['table'])} : {', '.join(x['actions'])}"
            texte += f" (modifie seulement {', '.join(map(nom, x['colonnes']))})" if "colonnes" in x else ""
            if l := x.get("lignes"):
                qui = "l'utilisateur connecté" if l["egale"] == "utilisateur" else f"« {l['egale']['contexte']} » de la session"
                texte += f", seulement les lignes où {nom(l['colonne'])} est {qui}" + (
                    " (non garanti par MySQL, à la charge de l'application)" if moteur == "mysql" else "")
            peut.append(texte)
        out.append((f"{r['role']}, {r['description']}", " ; ".join(peut), ", ".join(map(nom, r["sources"]))))
    return out


def section(projet: Path, bilan: dict | None, noms: dict[str, str], moteur: str) -> list[str]:
    """Section du rapport ; vide sans décision de droits."""
    dec = charger(projet, "decisions") or {}
    if bilan is None or not dec.get("droits"):
        return []

    def cellule(x: str) -> str:
        return " ".join(x.split()).replace("|", "\\|")
    etat = {"teste": f"**Testé** sur la base jetable : {bilan['essais'] - len(bilan['non_prouves'])} essais concluants sur {bilan['essais']}, droits donnés et droits refusés.",
            "echec": "**En échec** : ne pas utiliser ce script.", "non_teste": f"**Non testé** : {bilan['raison']}."}[bilan["verdict"]]
    livre = (projet / "sortie" / f"droits.{moteur}.sql").is_file()
    L = ["", "## Droits", "", (f"Fichier `droits.{moteur}.sql`, à part du schéma. " if livre else "") + etat, "",
         "| Rôle | Peut | Décidé par |", "|---|---|---|"]
    L += [f"| {' | '.join(map(cellule, x))} |" for x in resume(dec["droits"], lambda i: noms.get(i, i), moteur)]
    L += ["", f"Dans la base, {refuse(dec['droits'], moteur)}."]
    for titre, cle in (("Laissé à l'application", "application"), ("À savoir", "a_savoir"), ("Non prouvés", "non_prouves")):
        if bilan[cle]:
            L += ["", f"{titre} :", ""] + [f"- {cellule(x)}" for x in bilan[cle]]
    if oubliees := regles_oubliees(projet):
        L += ["", "Règles non reprises :", ""] + [f"- {cellule(x)}" for x in oubliees]
    return L
