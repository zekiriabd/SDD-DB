"""Cas neutres confirmés par l'utilisateur -> instructions SQL d'une base donnée, puis essai de chaque cas."""
from __future__ import annotations

from types import ModuleType

from moteur.dialectes.base import AUCUNE_LIGNE
from moteur.mld import simple
from moteur.refus import Raisons, decrire


class Traducteur:
    """Une ligne insérée est retrouvée par une clé connue, sans dépendre des numéros automatiques."""

    def __init__(self, d: ModuleType, mpd: dict) -> None:
        self.d = d
        self.tables = {t["origine"]: t for t in mpd["tables"]}
        # alias -> (table, {colonne: SQL, ou (alias du parent, colonne lue)}). Le lien est résolu au dernier
        # moment : si le parent change de clé, ses enfants le retrouvent encore.
        self.lignes: dict[str, tuple[dict, dict]] = {}
        self.table_lue = getattr(d, "table_lue", None)

    def _table(self, t: dict) -> str:
        return (f"{self.d.citer(t['schema'])}." if t.get("schema") else "") + self.d.citer(t["nom"])

    def _sql(self, v) -> str:
        return v if isinstance(v, str) else self._ref(*v)

    def _filtre(self, alias: str) -> str:
        t, vals = self.lignes[alias]
        json = {c["nom"] for c in t["colonnes"] if c["type"]["base"] == "json"}     # sans égalité commune aux bases
        toutes = [x for x in vals if x not in json]
        cles = [t["cle_primaire"]["colonnes"]] + [u["colonnes"] for u in t["uniques"] if not u.get("condition")] + [toutes]
        cols = next((c for c in cles if c and all(vals.get(x, "NULL") != "NULL" for x in c)), toutes)
        if not cols:
            raise ValueError(f"{alias} : ligne sans valeur, impossible à retrouver")
        return " AND ".join(f"{self.d.citer(c)} " + ("IS NULL" if vals[c] == "NULL" else f"= {self._sql(vals[c])}")
                            for c in cols)

    def _ref(self, alias: str, colonne: str) -> str:
        t, _ = self.lignes[alias]
        lue = self.table_lue(t["nom"]) if self.table_lue else self._table(t)
        return f"(SELECT {self.d.citer(colonne)} FROM {lue} WHERE {self._filtre(alias)})"

    def _valeurs(self, t: dict, valeurs: dict) -> dict:
        out = {}
        for cle, v in valeurs.items():
            if cle.startswith("ATT-"):
                c = next((c for c in t["colonnes"] if c["origine"] == cle), None)
                if c is None:
                    raise ValueError(f"{cle} absent de {t['nom']}")
                if c.get("calcul"):
                    raise ValueError(f"{cle} : {t['nom']}.{c['nom']} est calculée par la base, ne donne pas sa valeur")
                out[c["nom"]] = "NULL" if v is None else self.d.litteral(v, c["type"]["base"])
                continue
            if cle.startswith("SPE-"):
                out |= self._sous_type(t, cle, v)
                continue
            # REL-nnn (clé étrangère d'une entité), ENT-nnn ou rôle (table d'association) -> alias
            if cle.startswith("REL-"):
                fks = [f for f in t["cles_etrangeres"] if f["origine"] == cle]
            elif cle in self.tables:
                fks = [f for f in t["cles_etrangeres"] if f["table"] == self.tables[cle]["nom"]]
            else:
                # Le rôle exact, à la casse et aux accents près : « chef » n'est pas « chef adjoint ».
                fks = [f for f in t["cles_etrangeres"] if f.get("patte") and simple(f["patte"]) == simple(cle)]
            if len(fks) != 1:
                raise ValueError(f"{cle} : lien introuvable ou ambigu dans {t['nom']}")
            if v in self.lignes:
                self._verifier_table(cle, v, fks[0]["table"])
            for c, cible in zip(fks[0]["colonnes"], fks[0]["colonnes_cibles"]):
                if v is not None and v not in self.lignes:
                    raise ValueError(f"alias inconnu : {v}")
                out[c] = "NULL" if v is None else (v, cible)
        return out

    def _verifier_table(self, ref: str, alias: str, attendue: str) -> None:
        """L'alias est une ligne de la table visée, ou d'un de ses sous-types, qui a la même clé. Sinon, le lien pointerait au hasard."""
        t = self.lignes[alias][0]
        while t is not None and t["nom"] != attendue:
            haut = next((f["table"] for f in t["cles_etrangeres"] if f["origine"].startswith("SPE-")), None)
            t = next((x for x in self.tables.values() if x["nom"] == haut), None)
        if t is None:
            raise ValueError(f"{alias} est une ligne de {self.lignes[alias][0]['nom']}, alors que {ref} attend une ligne de {attendue}")

    def _sous_type(self, t: dict, spe: str, v: str | None) -> dict:
        """Dans un sous-type : la ligne du parent, par son alias. Dans le parent : le sous-type, par son entité."""
        if f := next((f for f in t["cles_etrangeres"] if f["origine"] == spe), None):
            if v not in self.lignes:
                raise ValueError(f"{spe} : alias inconnu : {v}")
            self._verifier_table(spe, v, f["table"])
            return {f["colonnes"][0]: (v, f["colonnes_cibles"][0])}
        c = next((c for c in t["colonnes"] if c["origine"] == spe), None)
        if c is None:
            raise ValueError(f"{spe} : {t['nom']} n'a pas de colonne de type ; si une donnée dit le sous-type, renseigne-la")
        if v is None:
            return {c["nom"]: "NULL"}
        ici = next((x for x in self.tables[v]["colonnes"] if x["origine"] == f"{spe}/type"), None) if v in self.tables else None
        if ici is None:
            raise ValueError(f"{spe} : {v} n'est pas un sous-type de {t['nom']}")
        return {c["nom"]: self.d.litteral(ici["defaut"]["valeur"], "texte")}

    def inserer(self, alias: str, t: dict, vals: dict) -> str:
        q = self.d.citer
        self.lignes[alias] = (t, vals)
        return f"INSERT INTO {self._table(t)} ({', '.join(map(q, vals))}) VALUES ({', '.join(map(self._sql, vals.values()))})"

    def modifier(self, alias: str, neuf: dict) -> str:
        q, (t, vals), ou = self.d.citer, self.lignes[alias], self._filtre(alias)
        sql = f"UPDATE {self._table(t)} SET {', '.join(f'{q(c)} = {self._sql(v)}' for c, v in neuf.items())} WHERE {ou}"
        self.lignes[alias] = (t, {**vals, **neuf})
        return sql

    def etape(self, e: dict) -> str:
        if "inserer" in e:
            t = self.tables[e["inserer"]]
            return self.inserer(e["alias"], t, self._valeurs(t, e["valeurs"]))
        alias = e.get("modifier") or e["supprimer"]
        t, _ = self.lignes[alias]
        if "supprimer" in e:
            return f"DELETE FROM {self._table(t)} WHERE {self._filtre(alias)}"
        return self.modifier(alias, self._valeurs(t, e["valeurs"]))


def instructions(d: ModuleType, mpd: dict, exemples: dict) -> list[dict]:
    out = []
    for cas in exemples["cas"]:
        t = Traducteur(d, mpd)
        prep = [t.etape(e) for e in exemples["preparation"]]
        out.append({**{k: cas[k] for k in ("id", "phrase", "attendu", "etapes", "viole") if k in cas},
                    "sql": prep + [t.etape(e) for e in cas["etapes"]]})
    return out


def jouer(base, cas: list[dict]) -> list[str]:
    return verifier(base, cas)[0]


def verifier(base, cas: list[dict], raisons: Raisons | None = None) -> tuple[list[str], list[str]]:
    """(problèmes, refus dont la raison n'est pas vérifiée).

    Un cas refusé doit échouer sur sa DERNIÈRE étape, et pour la raison qu'il annonce : sinon c'est un faux succès.
    """
    pb, sans_raison = [], []
    for c in cas:
        r = base.jouer(c["sql"])
        if r and r[1] == AUCUNE_LIGNE:
            pb.append(f"{c['id']} : une étape ne touche aucune ligne, le cas ne prouve rien : {c['phrase']}")
        elif c["attendu"] == "accepte" and r:
            pb.append(f"{c['id']} devait passer : {c['phrase']} -> {r[1]}")
        elif c["attendu"] == "refuse" and r is None:
            pb.append(f"{c['id']} devait être refusé : {c['phrase']}")
        elif c["attendu"] == "refuse" and r[0] != len(c["sql"]) - 1:
            pb.append(f"{c['id']} a échoué avant l'étape testée : {r[1]}")
        elif c["attendu"] == "refuse":
            voulues = raisons.attendues(c) if raisons else set()
            if not voulues:
                sans_raison.append(f"{c['id']} : `viole` absent, la base a répondu : {r[1]}")
                continue
            lues = raisons.lue(c["sql"][-1], r[1])
            if not lues & voulues:
                pb.append(f"{c['id']} est refusé, mais pas pour la raison prévue : {c['phrase']} -> attendu {decrire(voulues)}, "
                          f"la base a répondu : {r[1]}")
            elif not lues <= voulues:
                sans_raison.append(f"{c['id']} : la base ne dit pas laquelle, entre {decrire(lues)} : {r[1]}")
    return pb, sans_raison


def script(d: ModuleType, cas: list[dict], titre: str = "Cas de test") -> str:
    lignes = [d.ENTETE_TESTS, f"-- {titre} pour {d.LIBELLE}. Chaque cas se joue dans une transaction annulée."]
    for c in cas:
        fin = "doit passer" if c["attendu"] == "accepte" else "la dernière instruction doit être refusée"
        phrase = " ".join(c["phrase"].split())
        lignes += ["", f"-- {c['id']} ({fin}) : {phrase}", d.DEBUT_CAS, *(s + ";" for s in c["sql"]), d.FIN_CAS]
    return "\n".join(x for x in lignes) + "\n"
